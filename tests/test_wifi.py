"""仅用本地对象模拟系统命令、串口、HTTP 和 UDP，测试不读网络状态。"""

import json
import socket
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from urllib.parse import parse_qs

import pytest

from pcpartnerdesk import wifi

BASE = {"ssid": "测试 家庭", "psk": "sample+x&?", "confirmed": True}
PIN = "031426"
AP = "桌面伴侣-B0B0"
ACK = b'{"prv":"ack","cmd":"set_wifi","status":"connecting"}'


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    """真实外设和系统工具若被意外调用，立即中止。"""

    def blocked(*args, **kwargs):
        raise AssertionError("测试禁止使用真实硬件和网络")

    monkeypatch.setattr(wifi.subprocess, "run", blocked)
    monkeypatch.setattr(wifi.list_ports, "comports", blocked)
    monkeypatch.setattr(wifi.serial, "Serial", blocked)
    monkeypatch.setattr(wifi.http.client, "HTTPConnection", blocked)
    monkeypatch.setattr(wifi.socket, "socket", blocked)
    monkeypatch.setattr(wifi.psutil, "net_if_addrs", blocked)
    monkeypatch.setattr(wifi.time, "sleep", lambda _: None)


@pytest.mark.parametrize(
    "bad",
    [
        {"ssid": ""},
        {"ssid": "测" * 11},
        {"ssid": None},
        {"psk": None},
        {"psk": "short"},
        {"ssid": "foo\x00"},
        {"psk": "x" * 64},
        {"psk": "example\nsecret"},
    ],
)
def test_invalid_credentials(bad):
    with pytest.raises(ValueError):
        wifi.credentials({**BASE, **bad})
    assert wifi.credentials({"ssid": "a"}) == {"ssid": "a", "psk": ""}


@pytest.mark.parametrize(
    "values",
    [
        {"method": "et_ap", "ap": wifi._ET, "confirmed": 1},
        {"method": "et_ap", "ap": AP},
        {"method": "pico_ap", "ap": AP, "otp": "12"},
        {"method": "et_ap", "ap": wifi._ET, "psk": "a b c d e"},
    ],
)
def test_reject_before_touching_device(values):
    with pytest.raises(ValueError):
        wifi.provision({**BASE, **values})


def _ports(monkeypatch):
    monkeypatch.setattr(
        wifi.list_ports,
        "comports",
        lambda: [
            SimpleNamespace(vid=0x1A86, device="/dev/ttyACM0"),
            SimpleNamespace(vid=0x2E8A, device="COM8"),
            SimpleNamespace(vid=0xFEED, device="COM9"),
        ],
    )


def test_scan_and_serial_guard(monkeypatch):
    _ports(monkeypatch)
    monkeypatch.setattr(wifi, "_WINDOWS", False)
    monkeypatch.setattr(wifi, "_run", lambda *args: f"测试:家庭:WPA2\n{AP}:WPA2\n{wifi._ET}:\n")
    assert wifi.networks() == {"ssids": ["测试:家庭"], "aps": [wifi._ET, AP], "ports": ["COM8"]}
    for port in ("/dev/ttyACM0", "COM9"):
        with pytest.raises(ValueError):
            wifi.provision(dict(BASE, method="usb", port=port))


@pytest.mark.parametrize("cmdset", [None, False, 0, 1, 2, 3, 4])
def test_serial_checks_info(monkeypatch, cmdset):
    _ports(monkeypatch)
    serial = MagicMock()
    conn = serial.return_value.__enter__.return_value
    info = json.dumps({"prv": "info", "fw": "dummy", "cmdset": cmdset}).encode()
    conn.read_until.side_effect = [b"other\n", b"@PRV:" + info + b"\n", b"@PRV:" + ACK + b"\n"]
    monkeypatch.setattr(wifi.serial, "Serial", serial)
    req = dict(BASE, method="usb", port="COM8")
    if cmdset in (3, 4):
        assert "试连" in wifi.provision(req)
        assert json.loads(conn.write.call_args.args[0]) == dict(
            prv="set_wifi", **wifi.credentials(BASE)
        )
    else:
        with pytest.raises(ValueError, match="固件"):
            wifi.provision(req)
        conn.write.assert_called_once_with(b'{"prv":"info"}\n')


def _addresses(monkeypatch):
    monkeypatch.setattr(
        wifi.psutil,
        "net_if_addrs",
        lambda: {"wlan0": [SimpleNamespace(family=socket.AF_INET, address="192.168.4.42")]},
    )


@pytest.mark.parametrize("failure", ["", "connect", "write", "restore", "wrong_network"])
def test_nmcli_pico_rollback(monkeypatch, failure):
    _addresses(monkeypatch)
    monkeypatch.setattr(wifi, "_WINDOWS", False)
    calls = []

    def run(*args, data=None):
        calls.append((args, data))
        if "SSID,SECURITY" in args:
            return f"{AP}:WPA2"
        if "status" in args:
            return "wlan0:wifi:connected:original-uuid"
        if "ACTIVE,SSID" in args:
            return "no:other" if failure == "wrong_network" else f"yes:{AP}"
        if ("passwd-file" in args and failure == "connect") or (
            "uuid" in args and failure == "restore"
        ):
            raise OSError(BASE["psk"])
        return ""

    monkeypatch.setattr(wifi, "_run", run)
    udp = MagicMock()
    conn = udp.return_value.__enter__.return_value
    if failure == "write":
        conn.send.side_effect = TimeoutError(BASE["psk"])
    conn.recv.return_value = ACK
    monkeypatch.setattr(wifi.socket, "socket", udp)
    req = dict(BASE, method="pico_ap", ap=AP, otp=PIN)
    if failure:
        with pytest.raises(ValueError) as err:
            wifi.provision(req)
        assert BASE["psk"] not in str(err.value)
        if failure == "wrong_network":
            conn.send.assert_not_called()
        if failure == "restore":
            assert "恢复" in str(err.value)
    else:
        assert "试连" in wifi.provision(req)
        conn.connect.assert_called_once_with(("192.168.4.1", 8765))
        assert json.loads(conn.send.call_args.args[0])["otp"] == PIN
    assert any("delete" in args for args, _ in calls)
    assert "original-uuid" in calls[-1][0]
    assert any(data and b"PW" + PIN.encode() in data for _, data in calls)
    for args, _ in calls:
        assert not any(PIN in arg or BASE["psk"] in arg for arg in args)


@pytest.mark.parametrize("status", [200, 400])
def test_windows_et_portal(monkeypatch, status):
    monkeypatch.setattr(wifi, "_WINDOWS", True)
    _addresses(monkeypatch)
    calls = []
    files = []

    def run(*args, **kwargs):
        calls.append(args)
        if "networks" in args:
            return f"SSID 1 : {wifi._ET}\n  身份验证 : 开放式"
        if "interfaces" in args:
            active = any("connect" in c for c in calls) and not any(
                "delete" in c for c in calls
            )
            return (
                f"名称 : wlan0\nSSID : {wifi._ET if active else 'old'}\n配置文件 : OldProfile"
            )
        if "add" in args:
            path = Path(next(a.split("=", 1)[1] for a in args if a.startswith("filename=")))
            files.append(path)
            assert "<authentication>open" in path.read_text()
        return ""

    monkeypatch.setattr(wifi, "_run", run)
    http = MagicMock()
    conn = http.return_value
    response = conn.getresponse.return_value
    response.status = status
    response.read.return_value = b"OK"
    monkeypatch.setattr(wifi.http.client, "HTTPConnection", http)
    req = dict(BASE, method="et_ap", ap=wifi._ET)
    if status == 200:
        assert "试连" in wifi.provision(req)
    else:
        with pytest.raises(ValueError):
            wifi.provision(req)
    assert files and not files[0].exists()
    assert any("delete" in args for args in calls)
    assert any("name=OldProfile" in args for args in calls)
    assert all(BASE["psk"] not in repr(args) for args in calls)
    assert conn.request.call_args.args == ("POST", "/connect")
    assert parse_qs(conn.request.call_args.kwargs["body"].decode())["psk"] == [BASE["psk"]]
    assert conn.request.call_args.kwargs["headers"]["X-Requested-With"] == "fetch"


@pytest.mark.parametrize(
    "case", ["ok", "rejected", "unexpected_body", "wrong_ap", "restore", "no_wifi"]
)
def test_linux_et_portal(monkeypatch, case):
    """ET700 开放热点必须核对当前连接，成功和失败时都要恢复原网络。"""
    _addresses(monkeypatch)
    monkeypatch.setattr(wifi, "_WINDOWS", False)
    calls = []

    def run(*args, data=None):
        calls.append(args)
        assert data is None
        if "SSID,SECURITY" in args:
            return f"{wifi._ET}:--"
        if "status" in args:
            return "" if case == "no_wifi" else "wlan0:wifi:connected:previous-uuid"
        if "ACTIVE,SSID" in args:
            return "yes:other" if case == "wrong_ap" else f"yes:{wifi._ET}"
        if "uuid" in args and case == "restore":
            raise OSError
        return ""

    monkeypatch.setattr(wifi, "_run", run)
    http = MagicMock()
    conn = http.return_value
    response = conn.getresponse.return_value
    response.status = 400 if case == "rejected" else 200
    response.read.return_value = b"not OK" if case == "unexpected_body" else b"OK"
    monkeypatch.setattr(wifi.http.client, "HTTPConnection", http)
    req = dict(BASE, method="et_ap", ap=wifi._ET)
    if case == "ok":
        assert "试连" in wifi.provision(req)
    else:
        with pytest.raises(ValueError) as error:
            wifi.provision(req)
        assert BASE["psk"] not in str(error.value)
        if case == "restore":
            assert "恢复" in str(error.value)

    assert all(BASE["psk"] not in repr(args) for args in calls)
    if case == "no_wifi":
        assert all("connection" not in args for args in calls)
    else:
        assert any("delete" in args for args in calls)
        assert "previous-uuid" in calls[-1]
    if case in ("wrong_ap", "no_wifi"):
        http.assert_not_called()
    else:
        assert http.call_args.kwargs["source_address"] == ("192.168.4.42", 0)
        assert conn.request.call_args.args == ("POST", "/connect")
        options = conn.request.call_args.kwargs
        assert options["headers"]["X-Requested-With"] == "fetch"
        assert parse_qs(options["body"].decode()) == {k: [BASE[k]] for k in ("ssid", "psk")}
        conn.close.assert_called_once()
