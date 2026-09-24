import json

from laudon_import.selectors import build_download_url, filter_new_entries, normalize_entries


def test_normalize_entries_accepts_common_payload_shapes():
    payload = {"data": [{"study_uid": "1.2.3", "download_url": "https://example.test/study.zip"}]}
    assert normalize_entries(payload) == payload["data"]

    payload = [{"study_uid": "1.2.4"}]
    assert normalize_entries(payload) == payload


def test_build_download_url_from_study_uid():
    item = {"study_uid": "1.2.3.4"}
    url = build_download_url(item)
    assert url == "https://oci01.onrad.com.br:8443/dcm4chee-arc/aets/AS_RECEIVED/rs/studies/1.2.3.4?accept=application/zip;transfer-syntax=*"


def test_filter_new_entries_ignores_already_downloaded():
    entries = [
        {"study_uid": "1.2.3.4"},
        {"study_uid": "1.2.3.5"},
    ]
    assert [e["study_uid"] for e in filter_new_entries(entries, {"1.2.3.4"})] == ["1.2.3.5"]


def test_build_download_url_accepts_explicit_url():
    item = {"download_url": "https://example.test/archive.zip"}
    assert build_download_url(item) == "https://example.test/archive.zip"
