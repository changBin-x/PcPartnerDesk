"""单用户后台锁和回环 IPC。每次请求使用新挑战，拒绝跨连接回放。"""

import contextlib
import json
import os
import secrets
import socket
import socketserver
import struct
import threading

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import home, private_json


@contextlib.contextmanager
def lock(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / "service.lock").open("a+b") as f:
        if os.name == "nt":
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _read(conn, count):
    data = bytearray()
    while len(data) < count:
        chunk = conn.recv(count - len(data))
        if not chunk:
            raise ConnectionError
        data.extend(chunk)
    return bytes(data)


def _send(conn, cipher, aad, obj):
    nonce = os.urandom(12)
    data = nonce + cipher.encrypt(
        nonce, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode(), aad
    )
    conn.sendall(struct.pack(">I", len(data)) + data)


def _recv(conn, cipher, aad, limit):
    (size,) = struct.unpack(">I", _read(conn, 4))
    if size < 28 or size > limit:
        raise ValueError
    data = _read(conn, size)
    return json.loads(cipher.decrypt(data[:12], data[12:], aad))


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        conn = self.request
        conn.settimeout(5)
        challenge = os.urandom(32)
        try:
            conn.sendall(challenge)
            msg = _recv(conn, self.server.cipher, b"in" + challenge, 16384)
            if not isinstance(msg, dict):
                return
            response = self.server.dispatch(msg)
            _send(conn, self.server.cipher, b"out" + challenge, response)
        except (InvalidTag, ValueError, OSError, RecursionError):
            return


class Server(socketserver.ThreadingTCPServer):
    """随机端口和密钥仅写入当前用户配置目录。"""

    daemon_threads = False

    def __init__(self, root, dispatch):
        super().__init__(("127.0.0.1", 0), Handler)
        self.dispatch = dispatch
        token = secrets.token_bytes(32)
        self.cipher = AESGCM(token)
        self.endpoint = root / "service.json"
        private_json(self.endpoint, {"port": self.server_address[1], "token": token.hex()})
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.endpoint.unlink(missing_ok=True)
        self.shutdown()
        self.server_close()


def ask(msg, root=None):
    endpoint = json.loads(((root or home()) / "service.json").read_text(encoding="utf-8"))
    cipher = AESGCM(bytes.fromhex(endpoint["token"]))
    with socket.create_connection(("127.0.0.1", endpoint["port"]), timeout=3) as link:
        challenge = _read(link, 32)
        _send(link, cipher, b"in" + challenge, msg)
        link.settimeout(150 if msg["op"] == "provision" else 30)
        return _recv(link, cipher, b"out" + challenge, 2**21)
