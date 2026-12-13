"""回环协议、配对和设备状态隔离。所有身份均临时生成。"""

import json
import secrets
import socket
import time
import urllib.error
import urllib.request

import pytest

from pcpartnerdesk import fleet, ipc, network
from pcpartnerdesk.config import Config
from pcpartnerdesk.service import Service


def test_discovery():
    ip = "127.0.0.1"
    for item in (
        b"{}",
        b"[1]",
        b"[" * 1000 + b"]" * 1000,
        b"\xff",
        b"a" * 2050,
        b'{"hb":1,"th":true}',
        b'{"hb":1,"th":6}',
        b'{"hb":1,"th":2,"cmdset":3}',
    ):
        assert fleet.candidate(item, ip) is None
    for old in (
        b'{"hb":1,"th":0}',
        b'{"hb":1,"th":0,"device":"PICO-0011223344556677","cmdset":2}',
    ):
        assert fleet.candidate(old, ip) is None
    for value, theme in enumerate("EABCD"):
        frame = {"hb": 1, "th": value, "device": "PICO-0011223344556677", "cmdset": 3}
        assert fleet.candidate(json.dumps(frame).encode(), ip)["theme"] == theme


def test_session(tmp_path, monkeypatch):
    cfg = Config(tmp_path)
    devices = fleet.Fleet(cfg)
    key = secrets.token_hex(32)
    secret = secrets.token_hex(32)
    code = str(secrets.randbelow(1000000)).zfill(6)
    node = {"id": key, "kind": "et", "ip": "127.0.0.1", "model": "ET700"}
    devices.notice(node)
    state = {
        "theme": "D",
        "revision": 1,
        "name": "书房",
        "caps": ["theme", "shot", "wifi", "revoke"],
    }
    calls = []

    def handler(ip, device, host, token, cmd):
        assert device == key and host == cfg.data["host"]
        calls.append(cmd["cmd"])
        if cmd["cmd"] == "pair":
            if cmd["code"] != code:
                raise ValueError("invalid")
            return dict(**state, token=secret)
        assert token == secret
        if ip == "127.0.0.3":
            raise ValueError("unauthorized")
        if cmd["cmd"] == "set":
            if cmd["revision"] != state["revision"]:
                raise ValueError("conflict")
            state.update(theme=cmd["theme"], revision=state["revision"] + 1)
        if cmd["cmd"] == "wifi":
            return {"pending": True}
        return state.copy()

    monkeypatch.setattr(fleet.et700, "request", handler)

    def command(op, **kw):
        return devices.command(dict(op=op, device=key, **kw))

    with pytest.raises(ValueError):
        command("set", values={"theme": "A"})
    with pytest.raises(ValueError):
        command("pair", code=str((int(code) + 1) % 1000000).zfill(6))
    command("pair", code=code)
    assert secret not in json.dumps(devices.view())
    assert calls == ["pair", "pair"]
    devices.notice(dict(node, id="f" * 64))
    assert not devices.view()[1]["paired"]
    devices._check(key, "127.0.0.3")
    assert devices.view()[0]["ip"] == node["ip"]
    devices._check(key, "127.0.0.2")
    assert devices.view()[0]["ip"] == "127.0.0.2"
    with pytest.raises(ValueError):
        command("set", revision=1, values={"brightness": 1})
    with pytest.raises(ValueError):
        command("set", revision=1, values={"theme": "E"})
    command("set", revision=1, values={"theme": "A"})
    assert calls[-2:] == ["set", "get"] and devices.view()[0]["theme"] == "A"
    state.update(revision=3, theme="B")
    with pytest.raises(ValueError):
        command("set", revision=2, values={"theme": "D"})
    assert devices.view()[0]["theme"] == "B"
    command("wifi", revision=3, ssid="fixture", psk="")
    assert not devices.view()[0]["online"]
    with pytest.raises(ValueError):
        command("set", revision=3, values={"theme": "D"})
    command("forget")
    assert key not in Config(tmp_path).data["devices"]
    devices.close()


def test_ipc_network(tmp_path, monkeypatch):
    monkeypatch.setattr(network, "broadcasts", lambda: set())
    service = Service(Config(tmp_path), bind="127.0.0.1", http=0, discovery=0)
    service.start()

    def request(op, **kw):
        return ipc.ask(dict(op=op, **kw), tmp_path)

    try:
        for i in range(60):
            if service.net.snapshot:
                break
            time.sleep(0.1)
        view = request("snapshot")["value"]
        assert view["metrics"]["seq"] > 0 and "devices" not in view["settings"]
        assert not request("prefs", values={"host": "f" * 32})["ok"]
        port = service.net.http.server_port
        get = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        url = f"http://127.0.0.1:{port}/api/v1/metrics"
        with pytest.raises(urllib.error.HTTPError) as rejected:
            get(url, timeout=3)
        assert rejected.value.code == 403
        assert not request("prefs", values={"legacy": True})["ok"]
        key = secrets.token_hex(32)
        node = {"id": key, "kind": "et", "ip": "127.0.0.1", "model": "ET700"}
        service.fleet.notice(node)
        assert not service.net.allow(node["ip"])
        service.fleet._accept(
            node, {"theme": "A", "revision": 1, "caps": []}, secrets.token_hex(32)
        )
        assert not service.net.allow("127.0.0.2")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(2)
            sock.sendto(b"USEFULPANEL_DISCOVER_V1", service.net.discovery.getsockname())
            info = json.loads(sock.recv(1024))
            assert info["id"] == view["settings"]["host"] and info["port"] == port
        with get(url, timeout=2) as reply:
            assert json.load(reply)["host"] == view["metrics"]["host"]
        assert request("prefs", values={"paused": True})["ok"]
        with pytest.raises(urllib.error.HTTPError) as paused:
            get(url, timeout=3)
        assert paused.value.code == 503
        assert request("show")["ok"] and service.show.is_set()
        assert request("stop")["ok"]
    finally:
        service.close()
    assert not (tmp_path / "service.json").exists()
    assert not service.worker.is_alive()


def test_process_lock(tmp_path):
    with ipc.lock(tmp_path), pytest.raises(OSError), ipc.lock(tmp_path):
        pytest.fail("第二个后台取得同一把锁")
