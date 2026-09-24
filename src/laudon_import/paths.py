from __future__ import annotations

import os
import sqlite3
from pathlib import Path


def resolve_horos_root(path: str | None = None) -> Path:
    if path:
        return Path(path).expanduser().resolve()

    env = os.environ.get("HOROS_DATA_ROOT")
    if env:
        return Path(env).expanduser().resolve()

    home = Path.home()
    candidates = [
        home / "Documents" / "Horos Data",
        home / "Documents" / "HorosData",
        home / "Documents" / "Horos",
    ]

    documents = home / "Documents"
    if documents.exists():
        candidates.extend(sorted(documents.glob("Horos Data")))
        candidates.extend(sorted(documents.glob("Horos Data_*/Horos Data")))
        candidates.extend(sorted(documents.glob("Horos*/Horos Data")))
        candidates.extend(sorted(documents.glob("**/Horos Data")))
        candidates.extend(sorted(documents.glob("Horos Data_*.nosync/Horos Data")))
        candidates.extend(sorted(documents.glob("Horos Data/*.nosync")))

    for candidate in candidates:
        if candidate.exists() and not candidate.as_posix().endswith(".nosync"):
            return candidate

    for candidate in candidates:
        if candidate.exists():
            return candidate

    legacy = home / "Documents" / "Horos Data_20260917080231.nosync" / "Horos Data"
    if legacy.exists():
        return legacy

    raise FileNotFoundError("Nao foi possivel localizar a pasta do Horos. Use --horos-root ou HOROS_DATA_ROOT.")


def chrome_cookie_candidates() -> list[Path]:
    candidates: list[Path] = []
    home = Path.home()
    roots = [
        home / "Library" / "Application Support" / "Google" / "Chrome",
        home / "Library" / "Application Support" / "Chromium",
        home / "Library" / "Application Support" / "Google" / "Chrome Beta",
        home / "Library" / "Application Support" / "Google" / "Chrome Dev",
        home / "Library" / "Application Support" / "Google" / "Chrome SxS",
    ]
    for root in roots:
        if not root.exists():
            continue
        candidates.append(root / "Default" / "Cookies")
        candidates.extend(sorted(root.glob("*/Cookies")))
        candidates.extend(sorted(root.glob("Profile */Cookies")))
        candidates.extend(sorted(root.glob("*/*/Cookies")))

    deduped: list[Path] = []
    seen: set[Path] = set()
    for candidate in candidates:
        if not candidate.is_file():
            continue
        resolved = candidate.resolve(strict=False)
        if resolved in seen:
            continue
        seen.add(resolved)
        deduped.append(resolved)
    return deduped


def read_php_session_from_cookie_db(cookie_db_path: Path, domains: tuple[str, ...] = ("laudon.onrad.com.br", "onrad.com.br")) -> str | None:
    try:
        conn = sqlite3.connect(f"file:{cookie_db_path.as_posix()}?mode=ro", uri=True)
    except sqlite3.DatabaseError:
        return None

    try:
        rows = conn.execute(
            "SELECT name, value, host_key FROM cookies WHERE name = 'PHPSESSID' AND (host_key LIKE ? OR host_key LIKE ? OR host_key LIKE ?) ORDER BY last_accessed_time DESC LIMIT 5",
            (
                "%laudon.onrad.com.br%",
                "%onrad.com.br%",
                "%.onrad.com.br%",
            ),
        ).fetchall()
    except sqlite3.DatabaseError:
        return None
    finally:
        conn.close()

    for name, value, host_key in rows:
        if name == "PHPSESSID" and value:
            for domain in domains:
                if domain in (host_key or ""):
                    return value
    return None


def detect_chrome_session_id(profile_hint: str | None = None, domains: tuple[str, ...] = ("laudon.onrad.com.br", "onrad.com.br")) -> str | None:
    candidates = chrome_cookie_candidates()
    if profile_hint:
        profile_hint = profile_hint.strip()
        candidates = [path for path in candidates if profile_hint.lower() in str(path).lower()]

    for cookie_db_path in candidates:
        session_id = read_php_session_from_cookie_db(cookie_db_path, domains)
        if session_id:
            return session_id
    return None
