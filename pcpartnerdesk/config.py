"""每个登录用户持有一份配置和稳定主机身份。凭据不进入界面快照。"""

import json
import os
import socket
import tempfile
import uuid
from pathlib import Path


def home():
    base = os.environ.get("LOCALAPPDATA" if os.name == "nt" else "XDG_CONFIG_HOME")
    return Path(base or Path.home() / ".config") / "PcPartnerDesk"


def private_json(path, obj):
    """只在用户配置目录新建私有临时文件，再原子替换，避免断电后配置截断。"""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, filename = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(obj, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(filename, path)
    finally:
        Path(filename).unlink(missing_ok=True)


class Config:
    """本机选项与终端配对凭据分开，设备状态以重新读取为准。"""

    def __init__(self, root=None):
        self.root = Path(root or home())
        self.path = self.root / "settings.json"
        self.data = {
            "host": uuid.uuid4().hex,
            "host_name": socket.gethostname().encode()[:24].decode(errors="ignore"),
            "gpu": "",
            "nic": "",
            "appearance": "system",
            "autostart": False,
            "background": True,
            "paused": False,
            "devices": {},
        }
        if self.path.exists():
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self.data.update((k, saved[k]) for k in self.data if k in saved)
        else:
            self.save()

    def save(self):
        private_json(self.path, self.data)

    def public(self):
        return {k: v for k, v in self.data.items() if k != "devices"}
