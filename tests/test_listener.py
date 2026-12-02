import builtins
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from laudon_import import dicom


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_local_ae_uses_horos_preferences(monkeypatch, host):
    monkeypatch.setattr(dicom.sys, "platform", "darwin")
    monkeypatch.setattr(dicom.socket, "gethostname", lambda: "Renamed-Mac.local")
    run = Mock(return_value=SimpleNamespace(returncode=0, stdout="CONFIGURED_HOROS\n"))
    monkeypatch.setattr(dicom.subprocess, "run", run)
    assert dicom.default_dicom_ae_title(host) == "CONFIGURED_HOROS"
    assert run.call_args.args[0] == ["/usr/bin/defaults", "read", "org.horosproject.horos", "AETITLE"]


def test_legacy_horos_preferences(monkeypatch):
    monkeypatch.setattr(dicom.sys, "platform", "darwin")
    run = Mock(side_effect=[SimpleNamespace(returncode=1, stdout=""), SimpleNamespace(returncode=0, stdout="OLD_HOROS\n")])
    monkeypatch.setattr(dicom.subprocess, "run", run)
    assert dicom.default_dicom_ae_title() == "OLD_HOROS"
    assert run.call_args.args[0][2] == "com.horosproject.horos"


def test_local_port_uses_horos_preferences(monkeypatch):
    monkeypatch.setattr(dicom.sys, "platform", "darwin")
    run = Mock(return_value=SimpleNamespace(returncode=0, stdout="1044\n"))
    monkeypatch.setattr(dicom.subprocess, "run", run)
    assert dicom.default_dicom_port() == 1044
    assert run.call_args.args[0] == ["/usr/bin/defaults", "read", "org.horosproject.horos", "AEPORT"]


@pytest.mark.parametrize("value", ["invalid", "0", "65536"])
def test_invalid_horos_port_uses_fallback(monkeypatch, value):
    monkeypatch.setattr(dicom.sys, "platform", "darwin")
    monkeypatch.setattr(
        dicom.subprocess,
        "run",
        Mock(return_value=SimpleNamespace(returncode=0, stdout=f"{value}\n")),
    )
    assert dicom.default_dicom_port() == 11112


@pytest.mark.parametrize("failure", [OSError(), subprocess.TimeoutExpired("defaults", 5)])
def test_missing_preferences_preserve_hostname_fallback(monkeypatch, failure):
    monkeypatch.setattr(dicom.sys, "platform", "darwin")
    monkeypatch.setattr(dicom.socket, "gethostname", lambda: "host-name-longer-than-sixteen.local")
    monkeypatch.setattr(dicom.subprocess, "run", Mock(side_effect=failure))
    assert dicom.default_dicom_ae_title() == "host-name-longer"


@pytest.mark.parametrize("platform,host", [("darwin", "192.0.2.1"), ("linux", "127.0.0.1")])
def test_remote_or_non_mac_listener_does_not_read_local_horos(monkeypatch, platform, host):
    monkeypatch.setattr(dicom.sys, "platform", platform)
    monkeypatch.setattr(dicom.socket, "gethostname", lambda: "sender.local")
    run = Mock(side_effect=AssertionError("Must not read local Horos preferences"))
    monkeypatch.setattr(dicom.subprocess, "run", run)
    assert dicom.default_dicom_ae_title(host) == "sender"


@pytest.mark.parametrize("established,status", [(False, None), (True, None), (True, 0xA700), (True, 0)])
def test_native_listener_check(monkeypatch, established, status):
    pynetdicom = pytest.importorskip("pynetdicom")
    association = Mock(is_established=established)
    association.send_c_echo.return_value = SimpleNamespace(Status=status)
    ae = Mock()
    ae.associate.return_value = association
    monkeypatch.setattr(pynetdicom, "AE", Mock(return_value=ae))
    if established and status == 0:
        dicom.check_dicom_listener("127.0.0.1", 11112, "HOROS", "IMPORTER")
    else:
        with pytest.raises(dicom.DicomListenerError, match="--dicom-port"):
            dicom.check_dicom_listener("127.0.0.1", 11112, "HOROS", "IMPORTER")
    ae.associate.assert_called_once_with("127.0.0.1", 11112, ae_title="HOROS")
    assert association.release.call_count == int(established)


@pytest.mark.parametrize("returncode", [0, 1])
def test_echoscu_listener_check(monkeypatch, returncode):
    original_import = builtins.__import__

    def no_pynetdicom(name, *args, **kwargs):
        if name == "pynetdicom":
            raise ModuleNotFoundError(name)
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_pynetdicom)
    monkeypatch.setattr(dicom.shutil, "which", lambda name: "/usr/bin/echoscu")
    run = Mock(return_value=SimpleNamespace(returncode=returncode, stderr="Called AE title not recognised", stdout=""))
    monkeypatch.setattr(dicom.subprocess, "run", run)
    if returncode:
        with pytest.raises(dicom.DicomListenerError, match="Called AE title not recognised"):
            dicom.check_dicom_listener("127.0.0.1", 11112, "HOROS", "IMPORTER")
    else:
        dicom.check_dicom_listener("127.0.0.1", 11112, "HOROS", "IMPORTER")
    assert "HOROS" in run.call_args.args[0]
    assert run.call_args.kwargs["timeout"] == 20
