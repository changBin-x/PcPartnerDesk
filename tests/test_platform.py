"""主机采集、设备协议和本地配置的边界。"""

import datetime as dt
import json
import os
from types import SimpleNamespace

import pytest

from pcpartnerdesk import almanac, gpu, metrics, startup, win_gpu
from pcpartnerdesk.config import Config


def test_offline_moon():
    """12 月 13 日实机读回的两个时刻，以及主月相切换和历表边界。"""
    assert almanac.moon(dt.datetime(2026, 12, 13, 17, 49)) == {
        "phase": 1,
        "lit": 162,
        "waning": False,
    }
    assert almanac.moon(dt.datetime(2026, 12, 13, 18, 2))["lit"] == 163
    assert almanac.moon(dt.datetime(2026, 12, 16, 23, 59))["phase"] == 1
    assert almanac.moon(dt.datetime(2026, 12, 17))["phase"] == 2
    assert almanac.moon(dt.datetime(2026, 12, 24, 12))["waning"]
    assert almanac.moon(dt.datetime(2025, 1, 1))
    assert almanac.moon(dt.datetime(2035, 12, 31, 23, 59))
    assert almanac.moon(dt.datetime(2036, 1, 1)) is None


def test_dual_gpu():
    nvidia = gpu.nvidia_rows("00000000:01:00.0, NVIDIA Test, [N/A], 1536, 4096, 38")
    discrete = nvidia["0000:01:00.0"]
    integrated = gpu.card("intel", "HD 5500")
    integrated.update(load=0)
    assert gpu.select([integrated, discrete], "") is discrete
    assert discrete["load"] is None and discrete["used"] == 1536
    assert gpu.select([integrated, discrete], "intel")["load"] == 0
    assert gpu.select([discrete], "intel") is None
    assert gpu.engine_load({("a", "r"): 1}, {("a", "r"): 1}, 1) == 0
    assert gpu.engine_load({("a", "r"): 123}, {("a", "r"): 0}, 1) is None
    assert (
        gpu.engine_load(
            {("a", "r"): 0, ("b", "r"): 0}, {("a", "r"): 150000000, ("b", "r"): 50000000}, 1
        )
        == 20
    )


def test_linux_amd(tmp_path, monkeypatch):
    monkeypatch.setattr(gpu, "_run", lambda args: "")
    root = tmp_path / "card3" / "device"
    root.mkdir(parents=True)
    for field, value in {
        "vendor": "0x1002",
        "gpu_busy_percent": "0",
        "mem_info_vram_used": str(256 * gpu.MIB),
        "mem_info_vram_total": str(8 * 1024 * gpu.MIB),
    }.items():
        (root / field).write_text(value)
    reading = gpu.Graphics(tmp_path)._linux(1)[0]
    assert reading["load"] == 0 and reading["used"] == 256 and reading["discrete"]


def test_windows_adapter_types():
    """高预留显存核显、独显和借用独显名称的间接显示设备。"""
    amd = SimpleNamespace(vendor=0x1002, dedicated=4079 * gpu.MIB)
    nvidia = SimpleNamespace(vendor=0x10DE, dedicated=12113 * gpu.MIB)
    assert win_gpu._graphics_kind(amd, 0x2323) is False
    assert win_gpu._graphics_kind(nvidia, 0x31B) is True
    assert win_gpu._graphics_kind(nvidia, 0x342) is None
    assert win_gpu._graphics_kind(nvidia, 0x343) is None
    assert win_gpu._graphics_kind(nvidia, 0x05) is None
    assert win_gpu._graphics_kind(nvidia, None) is True
    assert win_gpu._graphics_kind(SimpleNamespace(vendor=0x8086, dedicated=0), 1) is False


def test_windows_counters():
    keys = ["luid_0x00000000_0x0000000" + str(i) for i in range(3)]
    devices = {k: gpu.card(k, name) for k, name in zip(keys, ["Intel", "AMD", "NVIDIA"])}

    def row(i, engine, pid, value):
        return f"pid_{pid}_{keys[i]}_phys_0_eng_{engine}_engtype_3D", value

    readings = win_gpu.aggregate(
        devices,
        [row(0, 1, 1, 0), row(1, 0, 2, 21), row(1, 0, 3, 41), row(1, 1, 2, 46)],
        [(keys[2] + "_phys_0", 2 * gpu.MIB)],
    )
    assert [g["load"] for g in readings] == [0, 62, None]
    assert [g["used"] for g in readings] == [None, None, 2]


def test_disk_usage_uses_native_string(monkeypatch):
    """Windows 的 psutil 磁盘接口只接受字符串路径。"""

    def disk_usage(path):
        assert isinstance(path, str)
        return SimpleNamespace(percent=41.5)

    monkeypatch.setattr(metrics.psutil, "disk_usage", disk_usage)
    assert metrics.Sampler().collect({})["disk"] == 42


@pytest.mark.parametrize("load", [0, 100, None])
def test_device_packets(load):
    reading = metrics.Sampler().collect({})
    reading.update(
        gpu={"name": "测试显卡", "load": load, "temp": 0, "used": 65, "total": 1024},
        rx=1024000,
        tx=0,
    )
    payload = metrics.et_metrics(reading)
    assert payload["net_rx_kbps"] == 1000
    assert payload["gpu_pct"] == (-1 if load is None else load)
    packet = metrics.pico_packet(reading)
    assert json.loads(packet)["rx"] == 1.024
    assert set(payload) == {
        "host",
        "os",
        "cpu_model",
        "gpu_model",
        "cpu_pct",
        "cpu_temp_c",
        "gpu_pct",
        "gpu_temp_c",
        "gpu_vram_used_mb",
        "gpu_vram_total_mb",
        "ram_used_mb",
        "ram_total_mb",
        "disk_pct",
        "net_rx_kbps",
        "net_tx_kbps",
        "uptime_sec",
    }
    data = json.loads(packet)
    assert len(packet) <= 512 and data["v"] == 3 and data["gpu"] == load
    assert set(data) == {
        "v",
        "seq",
        "ts",
        "cpu",
        "gpu",
        "ram",
        "rx",
        "tx",
        "gpu_mem_used",
        "gpu_mem_total",
        "cpu_label",
        "gpu_label",
        "ram_label",
    }


def test_leap_year_and_holidays():
    assert almanac.view(dt.date(2026, 12, 12))["workStatus"] == "休"
    assert almanac.view(dt.date(2026, 1, 4))["workStatus"] == "班"
    assert almanac.view(dt.date(2026, 10, 1))["workStatus"] == "休"
    assert len(almanac.view(dt.date(2028, 2, 29))["lunarDates"]) == 29
    assert almanac.view(dt.date(2028, 2, 29))["workStatus"] == "—"
    assert almanac.view(dt.date(2036, 1, 1))["available"] is False


def test_old_client_settings_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    old = tmp_path / "PcPartner" / "settings.json"
    old.parent.mkdir()
    old.write_text('{"pause":true,"autostart":true,"nic":"eth0","theme":0,"devices":{"old":1}}')
    root = tmp_path / "PcPartnerDesk"
    config = Config(root)
    assert config.data["nic"] == ""
    assert not config.data["paused"] and not config.data["autostart"]
    assert "imported" not in config.data
    config.data.update(legacy=True, imported=True, startup_migrated=True, nic="wlan0")
    config.save()
    reloaded = Config(root)
    assert reloaded.data["nic"] == "wlan0"
    assert not {"legacy", "imported", "startup_migrated"} & reloaded.data.keys()
    assert config.data["devices"] == {} and "theme" not in config.data
    assert "devices" not in config.public()
    assert Config(root).data["host"] == config.data["host"] and old.exists()
    if os.name != "nt":
        assert (config.path.stat().st_mode & 0o077) == 0


@pytest.mark.skipif(os.name == "nt", reason="不写宿主注册表")
def test_autostart(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    startup.autostart(True)
    path = tmp_path / "autostart/PcPartnerDesk.desktop"
    assert '"--tray"' in path.read_text()
    startup.autostart(False)
    assert not path.exists()


def test_nvidia_graphics_by_pci(monkeypatch):
    rows = (
        "00000000:04:00.0, Test 1, [N/A], 300, 1000, 22\n"
        "00000000:08:00.0, Test 2, 0, 120, 2000, 23\n"
        "00000000:09:00.0, Test 3, N/A, 120, 2000, 26"
    )
    monkeypatch.setattr(gpu, "_run", lambda args: rows)
    monkeypatch.setattr(
        gpu,
        "_desktop_loads",
        lambda: {"0000:04:00.0": 37, "0000:08:00.0": 11, "0000:05:00.0": 62},
    )
    cards = gpu._nvidia()
    first = cards["0000:04:00.0"]
    assert first["load"] == 37
    assert first["used"] == 300 and first["temp"] == 22
    assert cards["0000:08:00.0"]["load"] == 0
    assert cards["0000:09:00.0"]["load"] is None


def test_nvidia_no_desktop_probe_if_smi_is_available(monkeypatch):
    monkeypatch.setattr(gpu, "_run", lambda args: "00000000:04:00.0, GPU, 0, 300, 1000, 22")
    monkeypatch.setattr(gpu, "_desktop_loads", lambda: pytest.fail("已有利用率，无需访问桌面"))
    assert gpu._nvidia()["0000:04:00.0"]["load"] == 0


def test_nvcontrol_graphics_only(monkeypatch):
    from pcpartnerdesk import nvcontrol

    assert nvcontrol._graphics(b"graphics=0, memory=98") == 0
    assert nvcontrol._graphics(b"video=5, graphics=100, memory=4") == 100
    for raw in (b"graphics=101", b"memory=54", b"graphics=N/A", b"graphics=4.1"):
        assert nvcontrol._graphics(raw) is None
    monkeypatch.delenv("DISPLAY", raising=False)
    assert nvcontrol.loads() == {}
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(nvcontrol, "_libraries", lambda: None)
    assert nvcontrol.loads() == {}
