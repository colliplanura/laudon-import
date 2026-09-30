from __future__ import annotations

import hashlib
import json
from typing import Any

DEFAULT_ONRAD_API_URL = "https://laudon.onrad.com.br/index.php"


def normalize_entries(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]

    if isinstance(payload, dict):
        for key in ("studies", "exames", "items", "results", "data", "rows", "records", "list"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]

        item_like_keys = {
            "study_uid",
            "studyUID",
            "StudyInstanceUID",
            "download_url",
            "downloadUrl",
            "url",
            "zip_url",
            "study_url",
            "href",
            "archive_url",
            "file_url",
            "description",
            "title",
        }
        if payload and any(key in payload for key in item_like_keys):
            return [payload]

        for value in payload.values():
            if isinstance(value, dict):
                nested = normalize_entries(value)
                if nested:
                    return nested
            elif isinstance(value, list):
                nested = normalize_entries(value)
                if nested:
                    return nested
        return []

    return []


def pick_first(mapping: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return value
    return None


def build_download_url(item: dict[str, Any]) -> str | None:
    url = pick_first(
        item,
        "download_url",
        "downloadUrl",
        "url",
        "zip_url",
        "study_url",
        "studyUrl",
        "href",
        "archive_url",
        "archiveUrl",
        "file_url",
        "fileUrl",
    )
    if isinstance(url, str) and url.strip():
        return url.strip()

    study_uid = pick_first(
        item,
        "studyUID",
        "study_uid",
        "studyUid",
        "StudyInstanceUID",
        "studyId",
        "study_id",
        "accessionNumber",
        "AccessionNumber",
    )
    if study_uid is not None:
        repository_public_path = pick_first(
            item,
            "repositoryPublicPath",
            "repository_public_path",
            "repositoryUrl",
            "repository_url",
        )
        if repository_public_path:
            base = str(repository_public_path).rstrip("/")
            if not base.startswith(("http://", "https://")):
                base = "https://" + base
            if ":8443" not in base and ":443" not in base and "dcm4chee" not in base:
                if base.endswith(".onrad.com.br"):
                    base = base + ":8443"
            if "/dcm4chee-arc" not in base:
                base = base.rstrip("/") + "/dcm4chee-arc/aets/AS_RECEIVED/rs/studies"
            return f"{base}/{study_uid}?accept=application/zip;transfer-syntax=*"

        return f"https://oci01.onrad.com.br:8443/dcm4chee-arc/aets/AS_RECEIVED/rs/studies/{study_uid}?accept=application/zip;transfer-syntax=*"

    return None


def item_auth(item: dict[str, Any], username: str | None, password: str | None) -> tuple[str | None, str | None]:
    resolved_user = pick_first(item, "username", "user", "login", "repositoryUser", "repository_user")
    resolved_pass = pick_first(item, "password", "pass", "token", "repositoryPassword", "repository_password")
    if resolved_user is None:
        resolved_user = username
    if resolved_pass is None:
        resolved_pass = password
    return str(resolved_user) if resolved_user else None, str(resolved_pass) if resolved_pass else None


def build_download_state_key(item: dict[str, Any]) -> str | None:
    study_uid = pick_first(
        item,
        "study_uid",
        "studyUID",
        "studyUid",
        "StudyInstanceUID",
        "studyId",
        "study_id",
        "accessionNumber",
        "AccessionNumber",
        "id",
    )
    if study_uid not in (None, ""):
        return str(study_uid)

    url = build_download_url(item)
    if url:
        return hashlib.sha256(url.encode("utf-8")).hexdigest()

    payload = json.dumps(item, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def filter_new_entries(entries: list[dict[str, Any]], downloaded: set[str]) -> list[dict[str, Any]]:
    filtered: list[dict[str, Any]] = []
    seen_keys = set(downloaded)
    seen_urls: set[str] = set()
    for item in entries:
        state_key = build_download_state_key(item)
        url = build_download_url(item)
        already_seen = state_key in seen_keys or (url is not None and url in seen_urls)
        if state_key is not None:
            seen_keys.add(state_key)
        if url is not None:
            seen_urls.add(url)
        if already_seen:
            continue
        filtered.append(item)
    return filtered


def load_json(path) -> Any:
    import pathlib

    path = pathlib.Path(path).expanduser()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"JSON invalido em {path}: {exc}") from exc


def read_downloaded_state(path) -> set[str]:
    from pathlib import Path

    state_path = Path(path).expanduser()
    if not state_path.exists():
        return set()
    try:
        raw = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()

    if isinstance(raw, dict):
        values = raw.get("downloaded") or raw.get("studies") or raw.get("items") or []
        if isinstance(values, list):
            return {str(value) for value in values}
        if isinstance(values, dict):
            return {str(key) for key in values.keys()}
        return set()

    if isinstance(raw, list):
        return {str(value) for value in raw}

    return set()


def write_downloaded_state(path, keys: set[str]) -> None:
    from pathlib import Path

    state_path = Path(path).expanduser()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"downloaded": sorted(keys)}
    state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
