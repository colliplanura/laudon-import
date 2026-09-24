import json
import zipfile
from pathlib import Path

from laudon_import.service import run_cycle


def test_run_cycle_downloads_and_sends_to_horos(tmp_path, monkeypatch):
    payload = [{"study_uid": "1.2.3.4", "download_url": "https://example.test/study.zip"}]
    json_path = tmp_path / "studies.json"
    json_path.write_text(json.dumps(payload), encoding="utf-8")

    state_file = tmp_path / "state.json"

    def fake_download(item, tmp_root, username=None, password=None):
        archive_path = tmp_root / "study.zip"
        dcm_path = tmp_root / "image.dcm"
        dcm_path.write_bytes(b"DICM\x00\x00", encoding="utf-8") if False else None

        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("image.dcm", b"DICM\x00\x00")
        return [dcm_path]

    def fake_send(files, host, port, called_ae, calling_ae):
        return len(files)

    monkeypatch.setattr("laudon_import.service.download_and_extract", fake_download)
    monkeypatch.setattr("laudon_import.service.send_dicom_files_via_listener", fake_send)

    result = run_cycle(
        json_path=str(json_path),
        horos_root=str(tmp_path / "Horos Data"),
        dicom_listener=True,
        dicom_host="127.0.0.1",
        dicom_port=11112,
        state_file=str(state_file),
        once=True,
    )

    assert result == 0
    assert state_file.exists()
    assert json.loads(state_file.read_text(encoding="utf-8"))["downloaded"] == ["1.2.3.4"]
