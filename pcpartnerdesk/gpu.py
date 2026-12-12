"""主机显卡枚举与独立计量，缺失的传感器保留为 None。"""

import functools
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

MIB = 1024**2


def number(value):
    """兼容驱动的 N/A、[N/A] 和数值。"""
    try:
        return int(float(value))
    except (ValueError, TypeError, OverflowError):
        return None


def card(key, name, discrete=False):
    """每个适配器拥有独立的显存、温度和负载。"""
    return {
        "id": key,
        "name": name,
        "discrete": discrete,
        "load": None,
        "temp": None,
        "used": None,
        "total": None,
        "source": "传感器不可用",
    }


def select(cards, preferred):
    """自动模式优先独显。指定设备丢失时不冒用另一张卡的数值。"""
    if preferred:
        return next((g for g in cards if g["id"] == preferred), None)
    return next((g for g in cards if g["discrete"]), cards[0] if cards else None)


def _text(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def _run(args):
    try:
        p = subprocess.run(
            args,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            errors="replace",
            timeout=2,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return p.stdout if p.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def nvidia_rows(data):
    """按 PCI 地址匹配 NVIDIA 驱动读数，避免把不同卡的值拼在一起。"""
    result = {}
    for line in data.splitlines():
        cols = [s.strip() for s in line.split(",")]
        if len(cols) != 6:
            continue
        slot, name, load, used, total, temp = cols
        g = card(slot.lower()[-12:], name, True)
        g.update(
            load=number(load),
            used=number(used),
            total=number(total),
            temp=number(temp),
            source="NVIDIA",
        )
        result[g["id"]] = g
    return result


def _desktop_loads():
    from . import nvcontrol

    return nvcontrol.loads()


def _nvidia():
    cards = nvidia_rows(
        _run(
            [
                "nvidia-smi",
                "--query-gpu=pci.bus_id,name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ]
        )
    )

    # 部分旧款独显的 SMI 只返回温度与显存，X11 驱动仍可提供图形负载。
    if any(g["load"] is None for g in cards.values()):
        loads = _desktop_loads()
        for slot, g in cards.items():
            if g["load"] is None and slot in loads:
                g.update(load=loads[slot], source="NVIDIA · NV-CONTROL")
    return cards


@functools.lru_cache(maxsize=1)
def _drm_clients(bucket):
    """低频枚举图形客户端。采样时只读这些 fdinfo，按槽位复核。"""
    clients = []
    uid = os.getuid()
    with os.scandir("/proc") as procs:
        for proc in procs:
            if not proc.name.isdecimal():
                continue
            try:
                if proc.stat().st_uid != uid:
                    continue
                with os.scandir(proc.path + "/fd") as fds:
                    for fd in fds:
                        try:
                            if os.readlink(fd.path).startswith("/dev/dri/"):
                                clients.append(Path(proc.path) / "fdinfo" / fd.name)
                        except OSError:
                            continue
            except OSError:
                continue
    return clients


def _driver_time(slot):
    """统计当前用户可读的 DRM 客户端，按设备和客户端去重。无数据时不猜利用率。"""
    totals = {}
    for client in _drm_clients(int(time.monotonic() // 20)):
        text = _text(client)
        if slot not in text:
            continue
        match = re.search(r"drm-client-id:\s*(\d+)", text)
        if not match:
            continue
        for kind, ns in re.findall(r"drm-engine-([\w-]+):\s*(\d+)\s*ns", text):
            totals[(match[1], kind)] = int(ns)
    return totals


def engine_load(previous, current, seconds):
    """并发引擎以最忙引擎为准，不把多条流水线的百分比直接相加。"""
    engines = {}
    if seconds <= 0:
        return None
    for key, value in current.items():
        if key in previous and value >= previous[key]:
            engines[key[1]] = engines.get(key[1], 0) + value - previous[key]
    return min(100, round(max(engines.values()) / seconds / 1e7)) if engines else None


class Graphics:
    """按约两秒刷新硬件，服务于所有订阅设备和窗口。"""

    def __init__(self, root=Path("/sys/class/drm")):
        self.root = root
        self._names = {}
        self._has_smi = bool(shutil.which("nvidia-smi"))
        self._stats = {}
        self._cards = []
        self._last = 0
        self._win = None
        if os.name == "nt":
            from .win_gpu import WindowsGraphics

            self._win = WindowsGraphics()

    def _linux(self, now):
        nodes = sorted(self.root.glob("card[0-9]*"))
        nodes = [
            p / "device" for p in nodes if p.name[4:].isdigit() and (p / "device").exists()
        ]
        nv = _nvidia() if self._has_smi else {}
        cards = []
        for dev in nodes:
            slot = dev.resolve().name
            vendor = _text(dev / "vendor")
            if slot in nv:
                cards.append(nv.pop(slot))
                continue
            if slot not in self._names:
                name = _run(["lspci", "-s", slot]) if ":" in slot else ""
                self._names[slot] = (
                    name.split(": ", 1)[-1].split(" (rev")[0].strip()
                    or {"0x8086": "Intel", "0x1002": "AMD", "0x10de": "NVIDIA"}.get(
                        vendor, "GPU"
                    )
                    + " "
                    + slot
                )
            total = number(_text(dev / "mem_info_vram_total"))
            used = number(_text(dev / "mem_info_vram_used"))
            g = card(slot, self._names[slot], vendor == "0x10de" or (total or 0) > 1024 * MIB)
            g["total"] = total // MIB if total else None
            g["used"] = used // MIB if used is not None else None
            temp = next(dev.glob("hwmon/hwmon*/temp1_input"), None)
            if temp:
                val = number(_text(temp))
                g["temp"] = round(val / 1000) if val is not None else None
            g["load"] = number(_text(dev / "gpu_busy_percent"))
            if g["load"] is not None:
                g["source"] = "DRM"
            elif vendor in ("0x8086", "0x1002"):
                cur = _driver_time(slot)
                t, prev = self._stats.get(slot, (now, {}))
                self._stats[slot] = (now, cur)
                g["load"] = engine_load(prev, cur, now - t)
                g["source"] = "DRM · 当前用户" if g["load"] is not None else "未提供引擎计数"
            cards.append(g)
        cards.extend(nv.values())
        for path in [
            Path("/sys/devices/gpu.0/load"),
            *Path("/sys/devices/platform").glob("*gpu*/load"),
        ]:
            value = number(_text(path))
            if value is not None and 0 <= value <= 1000:
                g = card("tegra", "NVIDIA Jetson")
                g.update(load=round(value / 10), source="Tegra")
                cards.append(g)
                break
        return cards

    def read(self):
        now = time.monotonic()
        if self._last and now - self._last < 1.9:
            return self._cards
        self._cards = self._win.read() if self._win else self._linux(now)
        self._last = now
        return self._cards
