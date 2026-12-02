from __future__ import annotations

import ipaddress
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import pydicom
except ModuleNotFoundError:  # pragma: no cover
    pydicom = None


class DicomListenerError(RuntimeError):
    """The listener cannot accept an association with the configured destination."""


def _local_horos_preference(key: str, dicom_host: str) -> str | None:
    try:
        is_local = ipaddress.ip_address(dicom_host).is_loopback
    except ValueError:
        is_local = dicom_host.lower() == "localhost"

    if sys.platform != "darwin" or not is_local:
        return None

    for domain in ("org.horosproject.horos", "com.horosproject.horos"):
        try:
            result = subprocess.run(
                ["/usr/bin/defaults", "read", domain, key],
                capture_output=True, text=True, timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        value = result.stdout.strip()
        if result.returncode == 0 and value:
            return value
    return None


def default_dicom_ae_title(dicom_host: str = "127.0.0.1") -> str:
    configured = _local_horos_preference("AETITLE", dicom_host)
    if configured:
        return configured

    host = socket.gethostname().split(".")[0] or "HOROS_IMPORTER"
    return host[:16] if len(host) > 16 else host


def default_dicom_port(dicom_host: str = "127.0.0.1") -> int:
    configured = _local_horos_preference("AEPORT", dicom_host)
    if configured:
        try:
            port = int(configured)
        except ValueError:
            pass
        else:
            if 1 <= port <= 65535:
                return port
    return 11112


def check_dicom_listener(host: str, port: int, called_ae: str, calling_ae: str) -> None:
    """Check the configured listener before downloading any studies."""
    message = (
        f"Falha ao verificar o listener DICOM do Horos em {host}:{port} "
        f"(Called AE Title: {called_ae!r}). Confira o listener e use "
        "--dicom-port e --dicom-called-ae com os valores configurados no Horos."
    )
    try:
        from pynetdicom import AE
        from pynetdicom.sop_class import Verification
    except ImportError:
        echoscu = shutil.which("echoscu")
        if not echoscu:
            print("[WARN] C-ECHO indisponivel; o listener sera verificado no primeiro envio.")
            return
        try:
            result = subprocess.run(
                [echoscu, "-v", "-to", "5", "-ta", "5", "-td", "5",
                 "-aec", called_ae, "-aet", calling_ae, host, str(port)],
                capture_output=True, text=True, timeout=20,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DicomListenerError(message) from exc
        if result.returncode != 0:
            details = result.stderr.strip() or result.stdout.strip()
            raise DicomListenerError(f"{message}\n{details}")
        return

    ae = AE(ae_title=calling_ae)
    ae.connection_timeout = 5
    ae.acse_timeout = 5
    ae.dimse_timeout = 5
    ae.network_timeout = 5
    ae.add_requested_context(Verification)
    try:
        assoc = ae.associate(host, port, ae_title=called_ae)
    except OSError as exc:
        raise DicomListenerError(message) from exc
    if not assoc.is_established:
        raise DicomListenerError(message)
    try:
        status = assoc.send_c_echo()
        if getattr(status, "Status", None) != 0x0000:
            raise DicomListenerError(message)
    finally:
        assoc.release()


def require_listener_import_mode(dicom_listener: bool, database_dir: str | None = None) -> bool:
    if not dicom_listener:
        if database_dir:
            raise ValueError("Importação no Horos exige o listener DICOM. A cópia direta para o banco foi removida como fallback.")
        raise ValueError("Importação no Horos exige o listener DICOM do Horos. Não é permitido usar cópia direta para o banco como fallback.")
    return True


def detect_transfer_syntax_dicom(path: Path) -> str | None:
    dcmdump = shutil.which("dcmdump")
    if not dcmdump:
        return None

    result = subprocess.run([dcmdump, "+P", "0002,0010", str(path)], capture_output=True, text=True)
    if result.returncode != 0:
        return None

    for line in result.stdout.splitlines():
        if "TransferSyntaxUID" in line or "0002,0010" in line:
            if "JPEGLossless" in line or "JPEG" in line:
                return line.strip()
            if "LittleEndianExplicit" in line or "ImplicitVRLittleEndian" in line:
                return line.strip()
    return None


def normalize_dicom_for_listener(path: Path, tmp_dir: Path | None = None) -> Path:
    out_path = (tmp_dir or path.parent) / f"{path.stem}_normalized.dcm"

    transfer_syntax = detect_transfer_syntax_dicom(path)
    if transfer_syntax and ("JPEG" in transfer_syntax.upper() or "JPEGLS" in transfer_syntax.upper() or "JPEGLossless" in transfer_syntax.upper()):
        dcmdjpeg = shutil.which("dcmdjpeg")
        if not dcmdjpeg:
            raise RuntimeError(
                "O arquivo DICOM esta em sintaxe JPEG comprimida e o ambiente nao possui dcmdjpeg para descomprimir antes do envio ao Horos."
            )
        result = subprocess.run([dcmdjpeg, str(path), str(out_path)], capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "dcmdjpeg falhou ao descomprimir DICOM")
        return out_path

    dcmconv = shutil.which("dcmconv")
    if dcmconv:
        result = subprocess.run([dcmconv, "+te", str(path), str(out_path)], capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "dcmconv falhou ao normalizar DICOM")
        return out_path

    if pydicom is None:
        return path

    try:
        source = pydicom.dcmread(str(path), force=True)
    except Exception:
        return path

    if not hasattr(source, "file_meta") or source.file_meta is None:
        source.file_meta = pydicom.dataset.FileMetaDataset()

    original_ts = str(source.file_meta.get("TransferSyntaxUID", pydicom.uid.ImplicitVRLittleEndian))
    target_ts = pydicom.uid.ExplicitVRLittleEndian
    if original_ts == str(target_ts):
        return path

    converted = source.copy()
    try:
        converted.decompress()
    except Exception:
        pass
    converted.file_meta.TransferSyntaxUID = target_ts
    converted.is_undefined_length = False
    converted.save_as(str(out_path), write_like_original=False)
    return out_path


def send_dicom_files_via_listener(files: list[Path], host: str, port: int, called_ae: str, calling_ae: str) -> int:
    if not files:
        return 0

    listener_hint = (
        f"Listener DICOM do Horos em {host}:{port}, AE Title destino '{called_ae}'. "
        "Confira o listener e use --dicom-port e --dicom-called-ae com os valores configurados no Horos."
    )
    try:
        from pynetdicom import AE
    except ModuleNotFoundError:
        storescu = shutil.which("storescu")
        if not storescu:
            raise RuntimeError(
                "Nenhuma implementacao DICOM disponivel. Instale pynetdicom (pip install pynetdicom) ou dcmtk (storescu)."
            )

        # Isolate conversions so equal basenames from different series cannot
        # overwrite each other before storescu reads them.
        with tempfile.TemporaryDirectory(prefix="laudon-dicom-") as tmp_dir:
            converted_files: list[Path] = []
            for index, path in enumerate(files):
                output_dir = Path(tmp_dir) / str(index)
                output_dir.mkdir()
                converted_files.append(normalize_dicom_for_listener(path, output_dir))

            cmd = [storescu, "-v", "-xe", host, str(port), "-aec", called_ae, "-aet", calling_ae]
            cmd.extend(str(path) for path in converted_files)
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                detail = result.stderr.strip() or result.stdout.strip() or "storescu falhou"
                association_errors = (
                    "association rejected", "association request failed", "association failed",
                    "association failure", "called ae title", "tcp initialization",
                    "connection refused", "connection timed out",
                )
                if any(message in detail.lower() for message in association_errors):
                    raise DicomListenerError(f"{listener_hint}\n{detail}")
                raise RuntimeError(detail)
        print(f"{len(files)} arquivos DICOM enviados ao listener Horos via storescu (transfer syntax normalizada para Explicit VR Little Endian).")
        return len(files)

    if pydicom is None:
        raise RuntimeError("pydicom nao esta instalado, nao foi possivel ler os arquivos DICOM para envio.")

    # Request only the SOP Class/transfer syntax pairs present in the files.
    # Preserve the original encoding, including compressed Pixel Data.
    files_by_context: dict[tuple[str, str], list[Path]] = {}
    for path in files:
        try:
            header = pydicom.dcmread(str(path), force=True, stop_before_pixels=True)
            context = (str(header.SOPClassUID), str(header.file_meta.TransferSyntaxUID))
        except Exception as exc:
            raise RuntimeError(f"Nao foi possivel ler os metadados DICOM de {path.name}: {exc}") from exc
        files_by_context.setdefault(context, []).append(path)

    contexts = list(files_by_context)
    sent_count = 0
    # DICOM permits at most 128 presentation contexts per association.
    for offset in range(0, len(contexts), 128):
        batch = contexts[offset:offset + 128]
        ae = AE(ae_title=calling_ae)
        for sop_class, transfer_syntax in batch:
            ae.add_requested_context(sop_class, transfer_syntax)
        try:
            assoc = ae.associate(host, port, ae_title=called_ae)
        except OSError as exc:
            raise DicomListenerError(f"{listener_hint}\n{exc}") from exc
        if not assoc.is_established:
            primitive = getattr(getattr(assoc, "acceptor", None), "primitive", None)
            reason = getattr(primitive, "reason_str", None) or "Associacao nao estabelecida."
            raise DicomListenerError(f"{listener_hint}\n{reason}")

        try:
            for context in batch:
                for path in files_by_context[context]:
                    try:
                        # Read the complete dataset: stop_before_pixels would
                        # silently remove the image from the C-STORE request.
                        dataset = pydicom.dcmread(str(path), force=True)
                        status = assoc.send_c_store(dataset)
                    except Exception as exc:
                        raise RuntimeError(f"Falha ao enviar DICOM {path.name}: {exc}") from exc
                    code = getattr(status, "Status", None)
                    if code != 0x0000:
                        detail = f"0x{code:04X}" if isinstance(code, int) else "sem resposta C-STORE"
                        raise RuntimeError(f"Falha ao enviar DICOM {path.name}: {detail}")
                    sent_count += 1
        finally:
            assoc.release()

    print(f"{sent_count} arquivos DICOM enviados ao listener Horos via pynetdicom.")
    return sent_count
