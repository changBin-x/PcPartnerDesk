"""Windows 11 显卡。DXGI 枚举硬件，PDH 在同一个查询里采集各引擎。"""

import ctypes as c
import re
import uuid
from ctypes import wintypes as w

from .gpu import MIB, card


class _Desc(c.Structure):
    _fields_ = [
        ("name", c.c_wchar * 128),
        ("vendor", w.DWORD),
        ("device", w.DWORD),
        ("subsys", w.DWORD),
        ("revision", w.DWORD),
        ("dedicated", c.c_size_t),
        ("system", c.c_size_t),
        ("shared", c.c_size_t),
        ("low", w.DWORD),
        ("high", w.DWORD),
        ("flags", w.DWORD),
    ]


class _Item(c.Structure):
    _fields_ = [("name", w.LPWSTR), ("status", w.DWORD), ("value", c.c_double)]


def _method(ptr, index, *args):
    """调用 IDXGIFactory1 / IDXGIAdapter1 的原生虚表。"""
    table = c.cast(ptr, c.POINTER(c.POINTER(c.c_void_p))).contents
    return c.WINFUNCTYPE(c.c_long, c.c_void_p, *args)(table[index])


class _OpenAdapter(c.Structure):
    _fields_ = [("low", w.DWORD), ("high", w.DWORD), ("handle", w.UINT)]


class _QueryAdapter(c.Structure):
    _fields_ = [
        ("handle", w.UINT),
        ("kind", w.UINT),
        ("data", c.c_void_p),
        ("size", w.UINT),
    ]


def _adapter_flags(d):
    """按 DXGI 的 LUID 读取 D3DKMT_ADAPTERTYPE，只在初始化时查询一次。"""
    try:
        api = c.windll.gdi32
        query = api.D3DKMTQueryAdapterInfo
        close = api.D3DKMTCloseAdapter
        adapter = _OpenAdapter(d.low, d.high, 0)
        if api.D3DKMTOpenAdapterFromLuid(c.byref(adapter)):
            return None
    except AttributeError:
        return None
    try:
        flags = w.UINT()
        # KMTQAITYPE_ADAPTERTYPE = 15，返回一个 32 位标志字。
        info = _QueryAdapter(adapter.handle, 15, c.addressof(flags), c.sizeof(flags))
        if query(c.byref(info)) == 0:
            return flags.value
        return None
    finally:
        close(c.byref(w.UINT(adapter.handle)))


def _graphics_kind(d, flags):
    """None 表示不是可渲染的显卡。无法查询时保留 DXGI 的兼容判断。"""
    if flags is not None:
        render, software, discrete, integrated, indirect = 1, 4, 16, 32, 64
        if not flags & render or flags & (software | indirect):
            return None
        if flags & integrated:
            return False
        if flags & discrete:
            return True
    return d.dedicated >= 1024 * MIB or d.vendor == 0x10DE


def adapters():
    factory = c.c_void_p()
    guid = uuid.UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le
    if c.windll.dxgi.CreateDXGIFactory1(guid, c.byref(factory)):
        return {}
    results = {}
    try:
        for index in range(32):
            ptr = c.c_void_p()
            if _method(factory, 12, w.UINT, c.c_void_p)(factory, index, c.byref(ptr)):
                break
            try:
                d = _Desc()
                if _method(ptr, 10, c.c_void_p)(ptr, c.byref(d)) or d.flags & 2:
                    continue
                discrete = _graphics_kind(d, _adapter_flags(d))
                if discrete is None:
                    continue
                luid = f"luid_0x{d.high:08x}_0x{d.low:08x}"
                base = f"pci-{d.vendor:04x}-{d.device:04x}-{d.subsys:08x}"
                # 同型多卡需要区分。LUID 只在本次系统启动期间用于匹配计数器。
                ordinal = sum(g["id"].startswith(base) for g in results.values())
                g = card(f"{base}-{ordinal}", d.name, discrete)
                if d.dedicated:
                    g["total"] = d.dedicated // MIB
                results[luid] = g
            finally:
                _method(ptr, 2)(ptr)
    finally:
        _method(factory, 2)(factory)
    return results


def aggregate(devices, engine_rows, memory_rows):
    """按适配器和物理引擎合并各进程，使用最忙引擎代表适配器负载。"""
    output = {k: dict(v) for k, v in devices.items()}
    peaks = {}
    for name, value in engine_rows:
        match = re.search(r"(luid_0x[0-9a-f]+_0x[0-9a-f]+).*?_eng_(\d+)", name.lower())
        if not match or match[1] not in output or value < 0:
            continue
        k = match.groups()
        peaks[k] = peaks.get(k, 0) + value
    for (key, _), value in peaks.items():
        g = output[key]
        g["load"] = min(100, max(g["load"] or 0, round(value)))
        g["source"] = "Windows GPU Engine"
    for name, value in memory_rows:
        for key, g in output.items():
            if key in name.lower() and value >= 0:
                g["used"] = round(value / MIB)
    return list(output.values())


class WindowsGraphics:
    """使用语言无关计数器，避免每次采样启动 PowerShell。"""

    def __init__(self):
        self.devices = adapters()
        self.query = c.c_void_p()
        self.handles = []
        self.api = c.windll.pdh
        if self.api.PdhOpenQueryW(None, 0, c.byref(self.query)):
            return
        for path in (
            r"\GPU Engine(*)\Utilization Percentage",
            r"\GPU Adapter Memory(*)\Dedicated Usage",
        ):
            handle = c.c_void_p()
            rc = self.api.PdhAddEnglishCounterW(self.query, path, 0, c.byref(handle))
            self.handles.append(handle if not rc else None)
        self.api.PdhCollectQueryData(self.query)

    def rows(self, handle):
        if not handle:
            return []
        size, count = w.DWORD(), w.DWORD()

        def get(buf):
            return self.api.PdhGetFormattedCounterArrayW(
                handle, 0x200, c.byref(size), c.byref(count), buf
            )

        get(None)
        if not size.value:
            return []
        buf = c.create_string_buffer(size.value)
        if get(buf):
            return []
        rows = c.cast(buf, c.POINTER(_Item))
        return [
            (rows[i].name, rows[i].value)
            for i in range(count.value)
            if rows[i].status in (0, 1) and rows[i].name
        ]

    def read(self):
        if not self.handles or self.api.PdhCollectQueryData(self.query):
            return list(self.devices.values())
        return aggregate(self.devices, *(self.rows(h) for h in self.handles))

    def close(self):
        if self.query.value:
            self.api.PdhCloseQuery(self.query)
            self.query = c.c_void_p()
