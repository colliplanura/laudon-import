import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from laudon_import import dicom


def fake_python_sender(monkeypatch, datasets, status=0x0000, established=True):
    associations = []

    class FakeAE:
        def __init__(self, ae_title):
            self.contexts = []
            self.datasets = []
            self.released = False
            self.is_established = established
            self.acceptor = SimpleNamespace(primitive=SimpleNamespace(reason_str="Called AE title not recognised"))
            associations.append(self)

        def add_requested_context(self, sop_class, transfer_syntax):
            self.contexts.append((sop_class, transfer_syntax))
            assert len(self.contexts) <= 128

        def associate(self, host, port, ae_title):
            return self

        def send_c_store(self, dataset):
            self.datasets.append(dataset)
            return SimpleNamespace(Status=status) if status is not None else None

        def release(self):
            self.released = True

    def read(path, **kwargs):
        dataset = datasets[Path(path)]
        if kwargs.get("stop_before_pixels"):
            return SimpleNamespace(SOPClassUID=dataset.SOPClassUID, file_meta=dataset.file_meta)
        return dataset

    monkeypatch.setitem(sys.modules, "pynetdicom", SimpleNamespace(AE=FakeAE))
    monkeypatch.setattr(dicom, "pydicom", SimpleNamespace(dcmread=read))
    return associations


def dataset(sop_class="1.2.840.10008.5.1.4.1.1.2", syntax="1.2.840.10008.1.2.1"):
    return SimpleNamespace(SOPClassUID=sop_class, file_meta=SimpleNamespace(TransferSyntaxUID=syntax), PixelData=b"\x01\x02")


def test_python_sender_preserves_pixels_and_requests_only_file_contexts(monkeypatch):
    files = {Path("a.dcm"): dataset(), Path("b.dcm"): dataset(syntax="1.2.840.10008.1.2.4.50")}
    associations = fake_python_sender(monkeypatch, files)
    monkeypatch.setattr(dicom, "normalize_dicom_for_listener", lambda *args: pytest.fail("must preserve original encoding"))

    assert dicom.send_dicom_files_via_listener(list(files), "localhost", 11112, "HOROS", "IMPORTER") == 2
    assert associations[0].contexts == [(ds.SOPClassUID, ds.file_meta.TransferSyntaxUID) for ds in files.values()]
    assert [ds.PixelData for ds in associations[0].datasets] == [b"\x01\x02", b"\x01\x02"]
    assert associations[0].released


def test_python_sender_batches_more_than_128_contexts(monkeypatch):
    files = {Path(f"{i}.dcm"): dataset(sop_class=f"1.2.3.{i}") for i in range(129)}
    associations = fake_python_sender(monkeypatch, files)

    assert dicom.send_dicom_files_via_listener(list(files), "localhost", 11112, "HOROS", "IMPORTER") == 129
    assert [len(assoc.contexts) for assoc in associations] == [128, 1]
    assert all(assoc.released for assoc in associations)


@pytest.mark.parametrize("status", [0x0001, 0xB000, 0xA700, None])
def test_python_sender_does_not_count_unsuccessful_store(monkeypatch, status):
    files = {Path("image.dcm"): dataset()}
    associations = fake_python_sender(monkeypatch, files, status=status)

    with pytest.raises(RuntimeError, match="Falha ao enviar DICOM") as error:
        dicom.send_dicom_files_via_listener(list(files), "localhost", 11112, "HOROS", "IMPORTER")
    assert not isinstance(error.value, dicom.DicomListenerError)
    assert associations[0].released


def test_python_sender_rejection_identifies_listener_and_fix(monkeypatch):
    files = {Path("image.dcm"): dataset()}
    fake_python_sender(monkeypatch, files, established=False)

    with pytest.raises(dicom.DicomListenerError) as error:
        dicom.send_dicom_files_via_listener(list(files), "127.0.0.1", 11112, "WRONG_AE", "IMPORTER")
    message = str(error.value)
    assert "127.0.0.1:11112" in message
    assert "WRONG_AE" in message
    assert "--dicom-called-ae" in message
    assert "Called AE title not recognised" in message


@pytest.mark.parametrize("detail", ["Association Rejected: Called AE title not recognised", "Association Request Failed: Connection refused"])
def test_storescu_listener_errors_identify_configuration(monkeypatch, detail):
    monkeypatch.setitem(sys.modules, "pynetdicom", None)
    monkeypatch.setattr(dicom.shutil, "which", lambda command: "/usr/bin/storescu")
    monkeypatch.setattr(dicom, "normalize_dicom_for_listener", lambda path, tmp_dir: path)
    monkeypatch.setattr(dicom.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=1, stderr=detail, stdout=""))

    with pytest.raises(dicom.DicomListenerError) as error:
        dicom.send_dicom_files_via_listener([Path("image.dcm")], "127.0.0.1", 11112, "WRONG_AE", "IMPORTER")
    assert "127.0.0.1:11112" in str(error.value)
    assert "WRONG_AE" in str(error.value)
    assert "--dicom-called-ae" in str(error.value)


def test_storescu_storage_error_is_not_listener_configuration_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "pynetdicom", None)
    monkeypatch.setattr(dicom.shutil, "which", lambda command: "/usr/bin/storescu")
    monkeypatch.setattr(dicom, "normalize_dicom_for_listener", lambda path, tmp_dir: path)
    monkeypatch.setattr(dicom.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=1, stderr="DIMSE Failed: Out of resources", stdout=""))

    with pytest.raises(RuntimeError, match="Out of resources") as error:
        dicom.send_dicom_files_via_listener([Path("image.dcm")], "localhost", 11112, "HOROS", "IMPORTER")
    assert not isinstance(error.value, dicom.DicomListenerError)


def test_python_sender_delivers_pixels_to_local_scp(tmp_path):
    pydicom = pytest.importorskip("pydicom")
    pynetdicom = pytest.importorskip("pynetdicom")
    from pynetdicom.sop_class import SecondaryCaptureImageStorage

    path = tmp_path / "synthetic.dcm"
    meta = pydicom.dataset.FileMetaDataset()
    meta.TransferSyntaxUID = pydicom.uid.ExplicitVRLittleEndian
    meta.MediaStorageSOPClassUID = SecondaryCaptureImageStorage
    meta.MediaStorageSOPInstanceUID = pydicom.uid.generate_uid()
    ds = pydicom.dataset.FileDataset(str(path), {}, file_meta=meta, preamble=b"\0" * 128)
    ds.SOPClassUID = meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.Rows = 1
    ds.Columns = 2
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PixelData = b"\x01\x02"
    ds.save_as(path)
    received = []

    def receive(event):
        received.append(event.dataset.PixelData)
        return 0x0000

    ae = pynetdicom.AE(ae_title="TEST_SCP")
    ae.require_called_aet = True
    ae.add_supported_context(SecondaryCaptureImageStorage, pydicom.uid.ExplicitVRLittleEndian)
    server = ae.start_server(("127.0.0.1", 0), block=False, evt_handlers=[(pynetdicom.evt.EVT_C_STORE, receive)])
    try:
        port = server.server_address[1]
        assert dicom.send_dicom_files_via_listener([path], "127.0.0.1", port, "TEST_SCP", "TEST_SCU") == 1
        assert received == [b"\x01\x02"]
        with pytest.raises(dicom.DicomListenerError, match="--dicom-called-ae"):
            dicom.send_dicom_files_via_listener([path], "127.0.0.1", port, "WRONG_AE", "TEST_SCU")
    finally:
        server.shutdown()
