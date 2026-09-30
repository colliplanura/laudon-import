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


def test_filter_new_entries_deduplicates_studies_and_urls():
    first = {"study_uid": "1.2.3"}
    same_study = {"StudyInstanceUID": "1.2.3"}
    explicit_url = {"id": "first-row", "download_url": "https://example.test/archive.zip"}
    same_url = {"id": "second-row", "download_url": "https://example.test/archive.zip"}
    another_study = {"study_uid": "1.2.4"}
    downloaded = {"previous-study"}

    assert filter_new_entries([first, same_study, explicit_url, same_url, another_study], downloaded) == [
        first, explicit_url, another_study,
    ]
    assert downloaded == {"previous-study"}


def test_filter_new_entries_recognizes_study_uid_alias_in_saved_state():
    assert filter_new_entries([{"studyUid": "1.2.3", "id": "row-id"}], {"1.2.3"}) == []


def test_filter_new_entries_skips_repeated_url_of_saved_study():
    entries = [
        {"study_uid": "1.2.3", "download_url": "https://example.test/archive.zip"},
        {"id": "another-row", "download_url": "https://example.test/archive.zip"},
    ]
    assert filter_new_entries(entries, {"1.2.3"}) == []
