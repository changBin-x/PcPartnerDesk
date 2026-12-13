"""模拟 Pico W 管理帧丢失，验证配置读回和不重复写入。"""

import json
import secrets

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from pcpartnerdesk import desk_protocol as protocol
from pcpartnerdesk.config import Config
from pcpartnerdesk.fleet import Fleet

DEVICE = "PICO-0011223344556677"


@pytest.mark.parametrize("lost", ["hello", "get", "set", "both", "offline", "rejected"])
def test_pico_datagram_loss(monkeypatch, lost):
    key = secrets.token_bytes(32)
    host = secrets.token_hex(16)
    frames = []
    deadlines = []
    sent = []

    def exchange(ip, payload, expect, timeout=5):
        kind = payload[3:4]
        frames.append(kind)
        deadlines.append(timeout)
        if kind == b"H":
            if lost == "offline" or (lost in ("hello", "both") and len(frames) == 1):
                raise TimeoutError
            return b"boot1234"
        sent.append(protocol._HEADER.unpack_from(payload)[-1])
        if lost == "rejected":
            raise ValueError("设备拒绝请求")
        if lost in ("get", "set", "both") and len(sent) == 1:
            raise TimeoutError
        nonce = secrets.token_bytes(12)
        reply = json.dumps({"device": DEVICE, "theme": "C"}).encode()
        return nonce + AESGCM(key).encrypt(nonce, reply, expect)

    monkeypatch.setattr(protocol, "_exchange", exchange)
    monkeypatch.setattr(protocol, "_sessions", {})
    op = "set" if lost in ("set", "hello") else "get"

    def send():
        return protocol.request("127.0.0.1", DEVICE, host, key.hex(), {"cmd": op})

    if lost in ("offline", "set"):
        with pytest.raises(TimeoutError):
            send()
        if lost == "offline":
            assert 1 < len(frames) <= 3 and not sent and sum(deadlines) <= 5
        else:
            assert frames == [b"H", b"C"]
    elif lost == "rejected":
        with pytest.raises(ValueError, match="拒绝"):
            send()
        assert frames == [b"H", b"C"]
    else:
        assert send()["theme"] == "C"
        assert frames.count(b"H") == (1 if lost == "get" else 2)
        assert len(sent) == (1 if op == "set" else 2)
        assert sent == sorted(set(sent))
        assert sum(deadlines) <= 10


@pytest.mark.parametrize("outcome", ["saved", "unchanged", "superseded", "offline", "mismatch"])
def test_missing_pico_write_ack(tmp_path, monkeypatch, outcome):
    cfg = Config(tmp_path)
    fleet = Fleet(cfg)
    node = {"id": DEVICE, "kind": "pico", "ip": "127.0.0.1", "model": "Pico W"}
    state = {"revision": 6, "theme": "D", "caps": ["theme"]}
    fleet._accept(node, state, secrets.token_hex(32))
    calls = []

    def request(ip, device, host, token, cmd):
        calls.append(cmd["cmd"])
        if cmd["cmd"] == "set":
            if outcome in ("saved", "superseded"):
                state.update(revision=7 if outcome == "saved" else 8, theme="B")
            elif outcome == "mismatch":
                state.update(revision=7, theme="C")
            raise TimeoutError
        if outcome == "offline":
            raise TimeoutError
        return state.copy()

    monkeypatch.setattr(protocol, "request", request)
    msg = {"device": DEVICE, "op": "set", "revision": 6, "values": {"theme": "B"}}
    try:
        if outcome == "saved":
            assert "读回" in fleet.command(msg)
        else:
            with pytest.raises(ValueError, match="读回"):
                fleet.command(msg)
        assert calls == ["set", "get"]
        assert fleet.view()[0]["theme"] == state["theme"]
    finally:
        fleet.close()


def test_pair_window_not_reopened(monkeypatch):
    frames = []

    def timeout(ip, packet, expected, timeout=5):
        frames.append(packet[3:4])
        raise TimeoutError

    monkeypatch.setattr(protocol, "_exchange", timeout)
    with pytest.raises(TimeoutError):
        protocol.begin_pair("127.0.0.1", DEVICE, secrets.token_hex(16))
    assert frames == [b"B"]
