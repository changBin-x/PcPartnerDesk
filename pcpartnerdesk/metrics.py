"""主机快照和终端指标适配。网络速率在内部统一用字节每秒。"""

import functools
import json
import os
import platform
import socket
import time
from pathlib import Path

import psutil

from .gpu import Graphics, select


def _model():
    if os.name != "nt":
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    else:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        ) as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return platform.machine()


@functools.lru_cache(maxsize=1)
def _sensor(bucket):
    for hw in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if (hw / "name").read_text().strip() in (
                "coretemp",
                "k10temp",
                "cpu_thermal",
                "zenpower",
            ):
                return hw / "temp1_input"
        except OSError:
            continue
    return None


def _temperature():
    if os.name != "nt":
        path = _sensor(int(time.monotonic() // 60))
        if path:
            try:
                return round(int(path.read_text()) / 1000)
            except (ValueError, OSError):
                pass
    if not hasattr(psutil, "sensors_temperatures"):
        return None
    sensors = psutil.sensors_temperatures()
    for name in ("coretemp", "k10temp", "cpu_thermal", "zenpower"):
        if sensors.get(name):
            return round(sensors[name][0].current)
    return None


def available_nics():
    """排除环回、断开的接口以及常见的虚拟接口。"""
    stats = psutil.net_if_stats()
    return [
        n
        for n, addrs in psutil.net_if_addrs().items()
        if n in stats
        and stats[n].isup
        and not n.lower().startswith(("lo", "veth", "docker", "br-", "tun", "flclash"))
        and any(a.family == socket.AF_INET and not a.address.startswith("127.") for a in addrs)
    ]


class Sampler:
    """只由后台采集线程调用，不因设备请求次数增加采样。"""

    def __init__(self):
        self.gpus = Graphics()
        self.cpu_model = _model()
        self.previous = None
        self.seq = 0
        self.os = "windows" if os.name == "nt" else "ubuntu"
        self.host = socket.gethostname()[:48]
        self.boot = psutil.boot_time()
        psutil.cpu_percent()

    def collect(self, settings):
        now = time.monotonic()
        counters = psutil.net_io_counters(pernic=True)
        nics = available_nics()
        nic = settings.get("nic") or (nics[0] if nics else "")
        rx = tx = None
        if nic in counters and nic in nics:
            nic_stat = counters[nic]
            prev = self.previous
            if prev and prev[0] == nic and now > prev[1]:
                rx = max(0, round((nic_stat.bytes_recv - prev[2]) / (now - prev[1])))
                tx = max(0, round((nic_stat.bytes_sent - prev[3]) / (now - prev[1])))
            self.previous = nic, now, nic_stat.bytes_recv, nic_stat.bytes_sent
        else:
            self.previous = None
        cards = self.gpus.read()
        gpu = select(cards, settings.get("gpu"))
        mem = psutil.virtual_memory()
        self.seq += 1
        return {
            "host": self.host,
            "os": self.os,
            "cpu_model": self.cpu_model,
            "cpu": round(psutil.cpu_percent()),
            "cpuTemp": _temperature(),
            "gpu": gpu,
            "gpus": cards,
            "used": (mem.total - mem.available) // 1048576,
            "total": mem.total // 1048576,
            "ram": round(mem.percent),
            "disk": round(psutil.disk_usage(str(Path.home())).percent),
            "up": int(time.time() - self.boot),
            "nic": nic,
            "nics": nics,
            "rx": rx,
            "tx": tx,
            "ts": int(time.time()),
            "seq": self.seq,
        }


def et_metrics(m):
    """ET700 v1 使用 KiB/s、整数温度和 -1 缺失负载哨兵。"""
    gpu = m["gpu"] or {}
    vram_valid = (
        gpu.get("used") is not None
        and bool(gpu.get("total"))
        and 0 <= gpu["used"] <= gpu["total"]
    )
    return {
        "host": m["host"],
        "os": m["os"],
        "cpu_model": m["cpu_model"],
        "gpu_model": gpu.get("name", "N/A"),
        "cpu_pct": m["cpu"],
        "cpu_temp_c": m["cpuTemp"] or 0,
        "gpu_pct": gpu["load"] if gpu.get("load") is not None else -1,
        "gpu_temp_c": gpu.get("temp") or 0,
        "gpu_vram_used_mb": gpu["used"] if vram_valid else 0,
        "gpu_vram_total_mb": gpu["total"] if vram_valid else 0,
        "ram_used_mb": m["used"],
        "ram_total_mb": m["total"],
        "disk_pct": m["disk"],
        "net_rx_kbps": (m["rx"] or 0) // 1024,
        "net_tx_kbps": (m["tx"] or 0) // 1024,
        "uptime_sec": m["up"],
    }


def _label(value):
    return "".join(ch for ch in value if " " <= ch <= "~").strip()[:16] or "N/A"


def pico_packet(m):
    """适配 Pico W v3，使用十进制 MB/s。显存不完整时两项都置空。"""
    gpu = m["gpu"] or {}
    used, total = gpu.get("used"), gpu.get("total")
    if used is None or not total or used > total:
        used = total = None
    return json.dumps(
        {
            "v": 3,
            "seq": m["seq"] % 2147483648,
            "ts": m["ts"],
            "cpu": m["cpu"],
            "gpu": gpu.get("load"),
            "ram": m["ram"],
            "rx": round((m["rx"] or 0) / 1e6, 4),
            "tx": round((m["tx"] or 0) / 1e6, 4),
            "gpu_mem_used": used,
            "gpu_mem_total": total,
            "cpu_label": _label(m["cpu_model"]),
            "gpu_label": _label(gpu.get("name", "")),
            "ram_label": f"{m['total'] / 1024:.1f} GB",
        },
        separators=(",", ":"),
    ).encode()
