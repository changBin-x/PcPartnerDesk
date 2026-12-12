"""一个采集线程、一份主机快照。命令处理不阻塞采样或界面。"""

import threading
import time
from collections import deque

from . import ipc, startup, wifi
from .fleet import ERRORS, Fleet
from .metrics import Sampler
from .network import Network


class Service:
    def __init__(self, config, **ports):
        self.config = config
        self.fleet = Fleet(config)
        self.net = Network(self.fleet, **ports)
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.show = threading.Event()
        self.activate = 0
        self.last_ui = 0
        self.history = deque(maxlen=60)
        self._series_id = None
        self.issue = ""
        self.wifi_lock = threading.Lock()
        self.worker = threading.Thread(target=self.run, name="sampler", daemon=True)

    def start(self):
        self.net.start()
        self.worker.start()
        self.ipc = ipc.Server(self.config.root, self.dispatch)

    def close(self):
        self.stop.set()
        self.wake.set()
        self.ipc.close()
        self.worker.join()
        self.net.close()
        self.fleet.close()

    def run(self):
        sampler = Sampler()
        while not self.stop.is_set():
            self.wake.clear()
            now = time.monotonic()
            with self.fleet.lock:
                prefs = self.config.public()
            active = now - max(self.last_ui, self.net.last_request) < 6 or (
                not prefs["paused"]
                and any(
                    n["online"] and (n["paired"] or prefs["legacy"]) for n in self.fleet.view()
                )
            )
            try:
                m = sampler.collect(prefs)
                identity = ((m["gpu"] or {}).get("id"), m["nic"])
                with self.fleet.lock:
                    if identity != self._series_id:
                        self.history.clear()
                        self._series_id = identity
                    self.history.append(
                        [m["cpu"], (m["gpu"] or {}).get("load"), m["ram"], m["rx"], m["tx"]]
                    )
                    self.net.snapshot = m
                    self.issue = ""
                self.net.publish(m)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                self.net.snapshot = None
                self.issue = "采集失败，等待下一周期重试"
            self.wake.wait(max(0.1, (1 if active else 6) - (time.monotonic() - now)))

    def snapshot(self):
        now = time.monotonic()
        if now - self.last_ui >= 6:
            self.wake.set()
        self.last_ui = now
        with self.fleet.lock:
            return {
                "settings": self.config.public(),
                "devices": self.fleet.view(),
                "metrics": self.net.snapshot or {},
                "history": list(self.history),
                "activate": self.activate,
                "issues": self.net.issues + ([self.issue] if self.issue else []),
            }

    def preferences(self, values):
        if (
            not isinstance(values, dict)
            or not values
            or not set(values)
            <= {"gpu", "nic", "appearance", "background", "autostart", "paused", "legacy"}
        ):
            raise ValueError("未知设置")
        with self.fleet.lock:
            old = self.config.public()
            for k, v in values.items():
                if type(v) is not type(old[k]) or (isinstance(v, str) and len(v) > 256):
                    raise ValueError("设置值无效")
            if values.get("appearance", "system") not in ("light", "dark", "system"):
                raise ValueError("窗口外观无效")
            if "autostart" in values:
                startup.autostart(values["autostart"])
            self.config.data.update(values)
            try:
                self.config.save()
            except OSError:
                self.config.data.update(old)
                if "autostart" in values:
                    startup.autostart(old["autostart"])
                raise
            if set(values) & {"gpu", "nic"}:
                self.history.clear()
                self.net.snapshot = None
            self.wake.set()
        return "本机设置已保存"

    def handle(self, msg):
        op = msg.get("op")
        if op == "snapshot":
            return self.snapshot()
        if op == "prefs":
            return self.preferences(msg.get("values"))
        if op == "show":
            self.activate += 1
            self.show.set()
            return "已请求显示窗口"
        if op == "stop":
            self.stop.set()
            return "正在退出"
        if op == "scan":
            self.net.scan.set()
            return "正在局域网查找设备"
        if op == "networks":
            return wifi.networks()
        if op == "provision":
            if not self.wifi_lock.acquire(False):
                raise ValueError("已有配网任务，请等待电脑网络恢复")
            try:
                return wifi.provision(msg)
            finally:
                self.wifi_lock.release()
                self.net.scan.set()
        return self.fleet.command(msg)

    def dispatch(self, msg):
        try:
            return {"ok": True, "value": self.handle(msg)}
        except ValueError as exc:
            reason = str(exc)
            # 仅转发受控提示，远端自由文本和协议载荷不进入前端。
            error = ERRORS.get(reason, "设备拒绝了请求，请核对临时码或重新读取")
            source = exc.__traceback__
            while source.tb_next:
                source = source.tb_next
            if source.tb_frame.f_globals.get("__name__") in (
                __name__,
                "pcpartnerdesk.fleet",
                "pcpartnerdesk.wifi",
            ) and any("\u4e00" <= c <= "\u9fff" for c in reason):
                error = reason[:150]
        except OSError:
            error = "未能连接、保存或读取，请检查权限和设备连接"
        except (TypeError, KeyError, IndexError, RuntimeError, OverflowError):
            error = "操作未完成，请重新发现设备并读取配置"
        return {"ok": False, "error": error}
