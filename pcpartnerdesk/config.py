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
            "legacy": False,
            "devices": {},
        }
        if self.path.exists():
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        else:
            self._import_previous()
            self.save()

    def _import_previous(self):
        """首次启动只读取旧版偏好，原配置及设备凭据保持原样。"""
        base = self.root.parent
        if os.name == "nt" and os.getenv("APPDATA"):
            base = Path(os.environ["APPDATA"])
        old = base / "PcPartner/settings.json"
        try:
            raw = old.read_bytes()
            cfg = json.loads(raw)
        except (OSError, ValueError):
            return
        if not isinstance(cfg, dict):
            return
        if isinstance(cfg.get("nic"), str) and cfg["nic"] != "auto":
            self.data["nic"] = cfg["nic"]
        for target, key in (("paused", "pause"), ("autostart", "autostart")):
            if isinstance(cfg.get(key), bool):
                self.data[target] = cfg[key]
        self.data["imported"] = True

    def save(self):
        private_json(self.path, self.data)

    def public(self):
        return {k: v for k, v in self.data.items() if k != "devices"}
