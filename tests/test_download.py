import io
import zipfile

import pytest

from laudon_import.service import download_and_extract


def archive_bytes(filename):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(filename, b"test DICOM payload")
    return stream.getvalue()


@pytest.mark.parametrize(
    ("payload", "diagnostic"),
    [
        (b"", "resposta vazia"),
        (b"  <!DOCTYPE html><html>private response</html>", "HTML"),
        (b'{"error": "private response"}', "conteudo nao ZIP"),
    ],
)
def test_download_rejects_non_zip_response_without_exposing_its_body(tmp_path, monkeypatch, payload, diagnostic):
    monkeypatch.setattr("laudon_import.service.http_get_bytes", lambda *args: payload)
    item = {"study_uid": "1.2.3", "download_url": "https://example.test/study.zip"}

    with pytest.raises(ValueError, match="nao e um ZIP valido") as exc:
        download_and_extract(item, tmp_path)

    assert diagnostic in str(exc.value)
    assert f"{len(payload)} bytes" in str(exc.value)
    assert "private response" not in str(exc.value)


def test_repeated_download_does_not_include_previously_extracted_files(tmp_path, monkeypatch):
    responses = iter([archive_bytes("old.dcm"), archive_bytes("new.dcm")])
    monkeypatch.setattr("laudon_import.service.http_get_bytes", lambda *args: next(responses))
    item = {"study_uid": "1.2.3"}

    first_files = download_and_extract(item, tmp_path)
    second_files = download_and_extract(item, tmp_path)

    assert [path.name for path in first_files] == ["old.dcm"]
    assert [path.name for path in second_files] == ["new.dcm"]
    assert first_files[0].parent != second_files[0].parent
    assert second_files[0].read_bytes() == b"test DICOM payload"


def test_invalid_repeated_download_does_not_reuse_previous_files(tmp_path, monkeypatch):
    responses = iter([archive_bytes("image.dcm"), b"<html>server unavailable</html>"])
    monkeypatch.setattr("laudon_import.service.http_get_bytes", lambda *args: next(responses))
    item = {"study_uid": "1.2.3"}

    assert len(download_and_extract(item, tmp_path)) == 1
    with pytest.raises(ValueError, match="ZIP valido.*HTML"):
        download_and_extract(item, tmp_path)


def test_valid_zip_without_dicom_files_reports_extraction_result(tmp_path, monkeypatch):
    monkeypatch.setattr("laudon_import.service.http_get_bytes", lambda *args: archive_bytes("readme.txt"))

    with pytest.raises(ValueError, match="Nenhum arquivo DICOM encontrado apos extracao"):
        download_and_extract({"study_uid": "1.2.3"}, tmp_path)
