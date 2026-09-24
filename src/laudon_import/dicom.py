from __future__ import annotations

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


def default_dicom_ae_title() -> str:
    host = socket.gethostname().split(".")[0] or "HOROS_IMPORTER"
    return host[:16] if len(host) > 16 else host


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

    try:
        from pynetdicom import AE
        from pynetdicom import all_storage_sop_classes
        from pynetdicom.sop_class import VerificationPresentationContext
    except ModuleNotFoundError:
        storescu = shutil.which("storescu")
        if not storescu:
            raise RuntimeError(
                "Nenhuma implementacao DICOM disponivel. Instale pynetdicom (pip install pynetdicom) ou dcmtk (storescu)."
            )

        converted_files: list[Path] = []
        for path in files:
            converted = normalize_dicom_for_listener(path, Path(tempfile.gettempdir()))
            converted_files.append(converted)

        cmd = [
            storescu,
            "-v",
            "-xe",
            host,
            str(port),
            "-aec",
            called_ae,
            "-aet",
            calling_ae,
        ]
        cmd.extend(str(path) for path in converted_files)
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "storescu falhou")
        print(f"{len(converted_files)} arquivos DICOM enviados ao listener Horos via storescu (transfer syntax normalizada para Explicit VR Little Endian).")
        return len(converted_files)

    ae = AE(ae_title=calling_ae)
    for context in all_storage_sop_classes:
        ae.add_requested_context(context)
    ae.add_requested_context(VerificationPresentationContext)

    assoc = ae.associate(host, port, ae_title=called_ae)
    if not assoc.is_established:
        raise RuntimeError(f"Falha ao associar com o listener DICOM do Horos em {host}:{port} ({called_ae})")

    sent_count = 0
    try:
        normalized_files = [normalize_dicom_for_listener(path, Path(tempfile.gettempdir())) for path in files]
        for path in normalized_files:
            if pydicom is None:
                raise RuntimeError("pydicom nao esta instalado, nao foi possivel ler os arquivos DICOM para envio.")
            ds = pydicom.dcmread(str(path), force=True, stop_before_pixels=True)
            status = assoc.send_c_store(ds)
            if status is None:
                continue
            if getattr(status, "Status", None) in (0x0000, 0x0001):
                sent_count += 1
            else:
                print(f"[WARN] envio do arquivo {path.name} retornou status: {status}", file=sys.stderr)
    finally:
        assoc.release()

    print(f"{sent_count} arquivos DICOM enviados ao listener Horos via pynetdicom.")
    return sent_count
