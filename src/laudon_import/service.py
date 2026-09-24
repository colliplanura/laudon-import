from __future__ import annotations

import shutil
import tempfile
import time
import zipfile
from pathlib import Path

from laudon_import.dicom import default_dicom_ae_title, require_listener_import_mode, send_dicom_files_via_listener
from laudon_import.http_client import fetch_entries_from_api, http_get_bytes
from laudon_import.paths import detect_chrome_session_id, resolve_horos_root
from laudon_import.selectors import (
    DEFAULT_ONRAD_API_URL,
    build_download_state_key,
    build_download_url,
    filter_new_entries,
    item_auth,
    load_json,
    read_downloaded_state,
    write_downloaded_state,
)

DEFAULT_DB_SUBDIR = "DATABASE.noindex/60000"
DEFAULT_INCOMING_SUBDIR = "INCOMING.noindex"


def collect_dcm_files(root_dir: Path) -> list[Path]:
    if not root_dir.exists():
        return []
    files: list[Path] = []
    for path in sorted(root_dir.rglob("*.dcm")):
        if path.is_file():
            files.append(path)
    return files


def download_and_extract(item: dict, tmp_root: Path, username: str | None = None, password: str | None = None) -> list[Path]:
    download_url = build_download_url(item)
    if not download_url:
        raise ValueError(f"Item sem URL de download: {item}")

    item_name = str(
        item.get("study_uid")
        or item.get("StudyInstanceUID")
        or item.get("studyUID")
        or item.get("studyId")
        or item.get("accession_number")
        or item.get("AccessionNumber")
        or item.get("name")
        or "study"
    )
    safe_name = "".join(ch for ch in str(item_name) if ch.isalnum() or ch in ("-", "_", ".")) or "study"
    work_dir = tmp_root / safe_name
    work_dir.mkdir(parents=True, exist_ok=True)

    archive_path = work_dir / f"{safe_name}.zip"
    archive_bytes = http_get_bytes(download_url, username, password)
    archive_path.write_bytes(archive_bytes)

    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path) as zf:
            zf.extractall(work_dir)
    elif archive_path.suffix.lower() in {".dcm", ".dicom"}:
        archive_path.rename(work_dir / archive_path.name)
    else:
        extracted = collect_dcm_files(work_dir)
        if not extracted:
            raise ValueError(f"Nenhum arquivo DICOM encontrado para {download_url}")
        return extracted

    extracted = collect_dcm_files(work_dir)
    if not extracted:
        raise ValueError(f"Nenhum arquivo DICOM encontrado apos extracao de {download_url}")
    return extracted


def _build_api_cookie(session_id: str | None, api_cookie: str | None, worklist_lines: int, chrome_profile: str | None) -> str | None:
    api_cookie = api_cookie or os_environ_get("PHPSESSID")
    if not session_id and not api_cookie:
        detected_session = detect_chrome_session_id(chrome_profile)
        if detected_session:
            api_cookie = f"PHPSESSID={detected_session}; worklistLines={worklist_lines}"
            print(f"PHPSESSID detectado automaticamente no Chrome: {detected_session[:8]}...")

    if session_id:
        session_id = session_id.strip()
        api_cookie = f"PHPSESSID={session_id}; worklistLines={worklist_lines}"
    elif api_cookie and not api_cookie.lower().startswith("phpsessid="):
        if ";" not in api_cookie and not api_cookie.lower().startswith("php"):
            api_cookie = f"PHPSESSID={api_cookie}; worklistLines={worklist_lines}"
        elif ";" not in api_cookie and "worklist" not in api_cookie.lower():
            api_cookie = f"{api_cookie}; worklistLines={worklist_lines}"
    return api_cookie


def run_cycle(
    *,
    json_path: str | None = None,
    api_url: str = DEFAULT_ONRAD_API_URL,
    api_body: str = "action=getAttachedListPagination&module=Study",
    session_id: str | None = None,
    cookie: str | None = None,
    worklist_lines: int = 100,
    chrome_profile: str | None = None,
    horos_root: str | None = None,
    database_dir: str | None = None,
    incoming_dir: bool = False,
    username: str | None = None,
    password: str | None = None,
    dry_run: bool = False,
    keep_temp: bool = False,
    state_file: str = "~/.horos_import_state.json",
    reset_state: bool = False,
    dicom_listener: bool = True,
    dicom_host: str = "127.0.0.1",
    dicom_port: int = 11112,
    dicom_called_ae: str | None = None,
    dicom_calling_ae: str = "HOROS_IMPORTER",
    once: bool = False,
    skip_reindex: bool = False,
) -> int:
    api_cookie = _build_api_cookie(session_id, cookie, worklist_lines, chrome_profile)
    horos_root_path = resolve_horos_root(horos_root)

    if json_path:
        json_file = Path(json_path).expanduser()
        if not json_file.exists():
            raise SystemExit(f"Arquivo JSON nao encontrado: {json_file}")
        payload = load_json(json_file)
        entries = [entry for entry in payload if isinstance(entry, dict)] if isinstance(payload, list) else []
        if not entries:
            from laudon_import.selectors import normalize_entries

            entries = normalize_entries(payload)
    else:
        if not api_cookie:
            raise SystemExit("Necessario informar --session-id, --cookie ou a variavel de ambiente PHPSESSID.")
        print(f"Consultando API: {api_url}")
        entries = fetch_entries_from_api(api_url, api_body, api_cookie)

    if not entries:
        print("Nenhum item valido encontrado na entrada de dados. O ciclo continua normalmente sem falha.")
        return 0

    state_path = Path(state_file).expanduser()
    if reset_state:
        write_downloaded_state(state_path, set())
        print(f"Historico de exames baixados resetado em {state_path}")

    downloaded = read_downloaded_state(state_path)
    pending = filter_new_entries(entries, downloaded)
    skipped = len(entries) - len(pending)
    if skipped:
        print(f"Pulando {skipped} exame(s) ja baixados em {state_path}.")

    if not pending:
        print("Todos os exames ja foram processados. O loop aguardara o proximo ciclo sem downloads adicionais.")
        return 0

    if dry_run:
        for i, item in enumerate(pending, start=1):
            url = build_download_url(item)
            print(f"[{i}] {item.get('study_uid') or item.get('StudyInstanceUID') or item.get('studyUID') or item.get('name') or 'study'} -> {url}")
        return 0

    require_listener_import_mode(dicom_listener, database_dir)
    dicom_called_ae = dicom_called_ae or default_dicom_ae_title()
    processed_keys: set[str] = set(downloaded)
    tmp_dir = tempfile.TemporaryDirectory(prefix="horos_import_") if not keep_temp else tempfile.mkdtemp(prefix="horos_import_")
    try:
        total_sent = 0
        for index, item in enumerate(pending, start=1):
            state_key = build_download_state_key(item)
            try:
                url = build_download_url(item)
                if not url:
                    print(f"[SKIP] item {index} sem URL: {item}")
                    continue
                auth_user, auth_pass = item_auth(item, username, password)
                print(f"[DOWNLOAD {index}/{len(pending)}] {url}")
                files = download_and_extract(item, Path(tmp_dir.name), auth_user, auth_pass)
                sent = send_dicom_files_via_listener(files, dicom_host, dicom_port, dicom_called_ae, dicom_calling_ae)
                total_sent += sent
                if state_key is not None:
                    processed_keys.add(state_key)
                print(f"[LISTENER] {sent} arquivos enviados ao Horos via DICOM listener em {dicom_host}:{dicom_port}")
            except Exception as exc:  # pragma: no cover - intentionally broad for CLI workflow
                print(f"[ERROR] {index}: {exc}", file=__import__('sys').stderr)

        if total_sent == 0:
            print("Nenhum arquivo DICOM foi enviado ao listener do Horos.", file=__import__('sys').stderr)
            return 1

        write_downloaded_state(state_path, processed_keys)
        print(f"Arquivo(s) DICOM enviados ao Horos via listener: {total_sent}")
        print(f"Listener: {dicom_host}:{dicom_port}")
        return 0
    finally:
        if not keep_temp:
            shutil.rmtree(tmp_dir.name, ignore_errors=True)


def os_environ_get(name: str) -> str | None:
    import os

    return os.environ.get(name)
