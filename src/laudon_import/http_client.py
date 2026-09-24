from __future__ import annotations

import base64
import json
import ssl
from typing import Any
from urllib import error, request

from laudon_import.selectors import DEFAULT_ONRAD_API_URL, normalize_entries


def http_get_bytes(url: str, username: str | None, password: str | None, extra_headers: dict[str, str] | None = None) -> bytes:
    req = request.Request(url)
    if username or password:
        pair = f"{username or ''}:{password or ''}".encode("utf-8")
        req.add_header("Authorization", "Basic " + base64.b64encode(pair).decode("ascii"))
    if extra_headers:
        for key, value in extra_headers.items():
            req.add_header(key, value)
    req.add_header("User-Agent", "horos-import-json/1.0")
    ctx = ssl._create_unverified_context()
    with request.urlopen(req, timeout=120, context=ctx) as response:
        return response.read()


def http_post_json(url: str, body: str, cookie: str | None = None) -> Any:
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7,it;q=0.6",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
        "X-Requested-With": "XMLHttpRequest",
        "Origin": "https://laudon.onrad.com.br",
        "Referer": "https://laudon.onrad.com.br/index.php",
        "Connection": "keep-alive",
    }
    if cookie:
        headers["Cookie"] = cookie
    req = request.Request(url, data=body.encode("utf-8"), headers=headers, method="POST")
    ctx = ssl._create_unverified_context()
    with request.urlopen(req, timeout=120, context=ctx) as response:
        raw = response.read()
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return []
    lower = text.lower()
    if "<html" in lower or "<body" in lower or "login" in lower or "forgot" in lower:
        raise SystemExit(
            "A resposta do ONRAD foi a página de login/HTML em vez de JSON. Isso normalmente indica sessão expirada ou cookie inválido. "
            "Use um PHPSESSID válido da sessão aberta no Chrome ou repita o login no navegador."
        )
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        if text.startswith("[") or text.startswith("{"):
            raise
        prefix = text.split("(", 1)
        if len(prefix) == 2 and prefix[1].endswith(")"):
            inner = prefix[1][:-1]
            return json.loads(inner)
        raise


def fetch_entries_from_api(api_url: str = DEFAULT_ONRAD_API_URL, api_body: str = "action=getAttachedListPagination&module=Study", cookie: str | None = None) -> list[dict[str, Any]]:
    payload = http_post_json(api_url, api_body, cookie=cookie)
    entries = normalize_entries(payload)
    if not entries:
        print(f"Nenhum item valido encontrado na resposta da API: {api_url}. Continuando sem erro.")
        return []
    return entries
