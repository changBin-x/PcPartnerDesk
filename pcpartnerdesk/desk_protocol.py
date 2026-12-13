"""Pico W 的 Desk 管理通道。无线发现只提供候选地址，以认证后的读回为准。

需要 cryptography。每次上电随机生成会话标识，控制和指标分开计序，
管理帧有应答并绑定请求序号。指标帧单向发送，无需每秒探测。
"""

import hashlib
import hmac
import json
import os
import re
import socket
import struct
import threading
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

_PORT = 8765
_IDENT = struct.Struct(">3sc8s16s")
_HEADER = struct.Struct(">3sc8s16s8sQ")
_sessions: dict[tuple, tuple[bytes, float]] = {}
_lock = threading.Lock()
_serial = 0


def _identity(device: str, host: str) -> tuple[bytes, bytes]:
    if not (
        re.fullmatch(r"PICO-[0-9a-fA-F]{16}", device) and re.fullmatch(r"[0-9a-fA-F]{32}", host)
    ):
        raise ValueError("无效的设备或主机标识")
    return bytes.fromhex(device[5:]), bytes.fromhex(host)


def _exchange(ip: str, payload: bytes, expect: bytes | None, timeout: float = 5) -> bytes:
    """对端和请求各自校验。写操作超时后，调用方先读回确认。"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.connect((ip, _PORT))
        sock.send(payload)
        if expect is None:
            return b""
        response = sock.recv(1024)
    if response.startswith(b"PD2!" + expect[4 : _IDENT.size]):
        raise ValueError("设备拒绝请求，请检查配对码、授权与会话")
    if not response.startswith(expect):
        raise ValueError("设备应答标识或序号不符")
    return response[len(expect) :]


def _hello(ip, device, host, begin=False):
    key = (ip, device, host)
    ident = _IDENT.pack(b"PD2", b"B" if begin else b"H", *_identity(device, host))
    expected = ident[:3] + ident[3:4].lower() + ident[4:]
    # 普通握手无副作用。配对窗口只能由用户显式开启一次。
    try:
        data = _exchange(ip, ident, expected, timeout=5 if begin else 1)
    except TimeoutError:
        if begin:
            raise
        data = _exchange(ip, ident, expected, timeout=4)
    if len(data) != (73 if begin else 8):
        raise ValueError("设备握手应答长度不符")
    with _lock:
        _sessions[key] = (data[:8], time.monotonic())
    return data


def begin_pair(ip: str, device: str, host: str) -> None:
    """请目标屏幕显示有效期 120 秒的六位码。重复请求不会更新或续期。"""
    _hello(ip, device, host, True)


def _seal(ip, device, host, boot, token, kind, data, public=b"", *, timeout=5):
    global _serial
    if len(token) != 32 or not (0 < len(data) <= 512):
        raise ValueError("密钥或报文长度不符")
    with _lock:
        _serial = seq = max(_serial + 1, time.time_ns())
    header = _HEADER.pack(b"PD2", kind, *_identity(device, host), boot, seq)
    nonce = os.urandom(12)
    aad = header + public
    cipher = AESGCM(token)
    packet = aad + nonce + cipher.encrypt(nonce, data, aad)
    if kind == b"M":
        _exchange(ip, packet, None)
        return None
    expected = b"PD2R" + header[4:]
    response = _exchange(ip, packet, expected, timeout=timeout)
    if len(response) < 28:
        raise ValueError("设备应答不完整")
    try:
        plain = cipher.decrypt(response[:12], response[12:], expected)
    except InvalidTag as exc:
        raise ValueError("设备应答认证失败") from exc
    result = json.loads(plain)
    if not isinstance(result, dict) or result.get("device") != device.upper():
        raise ValueError("设备应答身份不符")
    if "error" in result:
        raise ValueError(str(result["error"]))
    return result


def pair(ip: str, device: str, host: str, code: str, host_name: str) -> tuple[str, dict]:
    """一台主机一个令牌。须保存至本机受保护的凭据存储。"""
    if not re.fullmatch(r"[0-9]{6}", code):
        raise ValueError("请输入屏幕上的六位数字")
    challenge = _hello(ip, device, host, True)
    private = ec.generate_private_key(ec.SECP256R1())
    public = private.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), challenge[8:])
    shared = private.exchange(ec.ECDH(), peer)
    ident = _IDENT.pack(b"PD2", b"P", *_identity(device, host))
    token = hmac.digest(shared, ident + challenge + public + code.encode(), hashlib.sha256)
    name = host_name.encode()[:24].decode(errors="ignore").encode() or b"Desk"
    state = _seal(ip, device, host, challenge[:8], token, b"P", name, public)
    return token.hex(), state


def request(ip: str, device: str, host: str, token_hex: str, command_dict: dict) -> dict:
    """发送 get、set、wifi 或 revoke。修改配置时带最近读回的 revision。"""
    data = json.dumps(
        command_dict, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()
    boot = _hello(ip, device, host)
    token = bytes.fromhex(token_hex)
    if command_dict.get("cmd") != "get":
        return _seal(ip, device, host, boot, token, b"C", data)
    # 每次重新封装，避免终端将已处理但应答丢失的读取当作重复帧。
    try:
        return _seal(ip, device, host, boot, token, b"C", data, timeout=1)
    except TimeoutError:
        return _seal(ip, device, host, boot, token, b"C", data, timeout=4)


def send_metrics(ip: str, device: str, host: str, token_hex: str, packet: bytes) -> None:
    """只向已配对设备单播 v3 JSON。重启后的会话通过读回或定期探测刷新。"""
    with _lock:
        boot, stamp = _sessions.get((ip, device, host), (None, 0))
    if boot is None or time.monotonic() - stamp >= 15:
        boot = _hello(ip, device, host)
    _seal(ip, device, host, boot, bytes.fromhex(token_hex), b"M", packet)
