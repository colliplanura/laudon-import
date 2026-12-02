import json
import zipfile
from pathlib import Path

import pytest

from laudon_import.dicom import DicomListenerError
from laudon_import.service import run_cycle


@pytest.fixture(autouse=True)
def mock_listener_check(monkeypatch):
    # Tests must never contact a real Horos listener.
    monkeypatch.setattr("laudon_import.service.check_dicom_listener", lambda *args: None)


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


def test_listener_rejection_prevents_downloads(tmp_path, monkeypatch, capsys):
    json_path = tmp_path / "studies.json"
    json_path.write_text(json.dumps([{"study_uid": "1.2.3"}]))

    def reject(*args):
        raise DicomListenerError("Called AE title not recognised")

    def unexpected_download(*args):
        pytest.fail("Download started despite rejected listener")

    monkeypatch.setattr("laudon_import.service.check_dicom_listener", reject)
    monkeypatch.setattr("laudon_import.service.download_and_extract", unexpected_download)
    state_file = tmp_path / "state.json"
    assert run_cycle(json_path=str(json_path), state_file=str(state_file)) == 1
    assert not state_file.exists()
    assert "Called AE title not recognised" in capsys.readouterr().err


@pytest.mark.parametrize("sent_count", [0, 1])
def test_incomplete_study_stays_pending(tmp_path, monkeypatch, sent_count):
    json_path = tmp_path / "studies.json"
    json_path.write_text(json.dumps([{"study_uid": "1.2.3"}, {"study_uid": "1.2.4"}]))
    monkeypatch.setattr("laudon_import.service.download_and_extract", lambda *args: [Path("a.dcm"), Path("b.dcm")])
    counts = iter([2, sent_count])
    monkeypatch.setattr("laudon_import.service.send_dicom_files_via_listener", lambda *args: next(counts))
    state_file = tmp_path / "state.json"
    assert run_cycle(json_path=str(json_path), state_file=str(state_file)) == 1
    assert json.loads(state_file.read_text())["downloaded"] == ["1.2.3"]


def test_listener_failure_mid_cycle_stops_downloads_and_keeps_progress(tmp_path, monkeypatch):
    json_path = tmp_path / "studies.json"
    json_path.write_text(json.dumps([{"study_uid": f"1.2.{i}"} for i in range(3)]))
    attempted = []

    def download(item, *args):
        attempted.append(item["study_uid"])
        return [Path("image.dcm")]

    def send(*args):
        if len(attempted) == 2:
            raise DicomListenerError("Association rejected")
        return 1

    monkeypatch.setattr("laudon_import.service.download_and_extract", download)
    monkeypatch.setattr("laudon_import.service.send_dicom_files_via_listener", send)
    state_file = tmp_path / "state.json"
    assert run_cycle(json_path=str(json_path), state_file=str(state_file)) == 1
    assert attempted == ["1.2.0", "1.2.1"]
    assert json.loads(state_file.read_text())["downloaded"] == ["1.2.0"]


def test_explicit_called_ae_takes_precedence_and_keep_temp_works(tmp_path, monkeypatch):
    json_path = tmp_path / "studies.json"
    json_path.write_text(json.dumps([{"study_uid": "1.2.3"}]))
    work_root = tmp_path / "work"
    work_root.mkdir()
    monkeypatch.setattr("laudon_import.service.tempfile.mkdtemp", lambda **kwargs: str(work_root))

    def unexpected_default(*args):
        pytest.fail("Explicit AE must bypass automatic detection")

    def download(item, root, *args):
        path = root / "image.dcm"
        path.write_bytes(b"synthetic")
        return [path]

    checked = []
    monkeypatch.setattr("laudon_import.service.default_dicom_ae_title", unexpected_default)
    monkeypatch.setattr("laudon_import.service.check_dicom_listener", lambda *args: checked.append(args))
    monkeypatch.setattr("laudon_import.service.download_and_extract", download)
    monkeypatch.setattr("laudon_import.service.send_dicom_files_via_listener", lambda *args: len(args[0]))
    assert run_cycle(json_path=str(json_path), state_file=str(tmp_path / "state.json"),
                     dicom_called_ae="CUSTOM_HOROS", keep_temp=True) == 0
    assert checked[0][2] == "CUSTOM_HOROS"
    assert (work_root / "image.dcm").exists()


def test_automatic_listener_settings_use_horos_preferences(tmp_path, monkeypatch):
    json_path = tmp_path / "studies.json"
    json_path.write_text(json.dumps([{"study_uid": "1.2.3"}]))
    monkeypatch.setattr("laudon_import.service.default_dicom_port", lambda host: 1044)
    monkeypatch.setattr("laudon_import.service.default_dicom_ae_title", lambda host: "OSIRIX_MEZO")
    checked = []
    monkeypatch.setattr("laudon_import.service.check_dicom_listener", lambda *args: checked.append(args))
    monkeypatch.setattr("laudon_import.service.download_and_extract", lambda *args: [Path("image.dcm")])
    monkeypatch.setattr("laudon_import.service.send_dicom_files_via_listener", lambda *args: 1)

    assert run_cycle(json_path=str(json_path), state_file=str(tmp_path / "state.json")) == 0
    assert checked == [("127.0.0.1", 1044, "OSIRIX_MEZO", "HOROS_IMPORTER")]


def test_dry_run_does_not_contact_listener(tmp_path, monkeypatch):
    json_path = tmp_path / "studies.json"
    json_path.write_text(json.dumps([{"study_uid": "1.2.3"}]))

    def unexpected_check(*args):
        pytest.fail("Dry run contacted listener")

    monkeypatch.setattr("laudon_import.service.check_dicom_listener", unexpected_check)
    assert run_cycle(json_path=str(json_path), state_file=str(tmp_path / "state.json"), dry_run=True) == 0
