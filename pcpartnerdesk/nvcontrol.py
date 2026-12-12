"""Linux 本地 X11 上读取 NV-CONTROL 图形引擎计数，按 PCI 地址归属。"""

import ctypes as c
import functools
import os
import re
from ctypes.util import find_library

# NVCtrl.h 中的只读属性，顺序对应 PCI domain:bus:device.function。
_GPU = 1
_PCI = (306, 239, 240, 241)
_UTILIZATION = 53


@functools.lru_cache(maxsize=1)
def _libraries():
    """只加载系统已有的可选驱动库。不要将驱动随安装包一起分发。"""
    try:
        names = [find_library(name) for name in ("X11", "XNVCtrl")]
        if not all(names):
            return None
        x, nv = (c.CDLL(name) for name in names)
        ptr, num, out = c.c_void_p, c.c_int, c.POINTER(c.c_int)
        query = [ptr, num, num, c.c_uint, c.c_uint]
        x.XOpenDisplay.argtypes = [c.c_char_p]
        x.XOpenDisplay.restype = ptr
        x.XCloseDisplay.argtypes = [ptr]
        x.XFree.argtypes = [ptr]
        nv.XNVCTRLQueryExtension.argtypes = [ptr, out, out]
        nv.XNVCTRLQueryTargetCount.argtypes = [ptr, num, out]
        nv.XNVCTRLQueryTargetAttribute.argtypes = [*query, out]
        nv.XNVCTRLQueryTargetStringAttribute.argtypes = [*query, c.POINTER(c.c_char_p)]
        return x, nv
    except (OSError, AttributeError):
        return None


def _graphics(raw):
    """不要将显存、视频或 PCIe 占用当作图形负载。"""
    match = re.search(rb"(?:^|,)\s*graphics=(\d{1,3})\s*(?:,|$)", raw)
    if match and int(match[1]) <= 100:
        return int(match[1])
    return None


def _slot(nv, display, index):
    address = []
    for attribute in _PCI:
        part = c.c_int()
        if not nv.XNVCTRLQueryTargetAttribute(
            display, _GPU, index, 0, attribute, c.byref(part)
        ):
            return None
        address.append(part.value)
    return "{:04x}:{:02x}:{:02x}.{:x}".format(*address)


def loads():
    """每轮只查询本地显示，独立连接不与 Qt 共享，失败保留缺值。"""
    if not os.getenv("DISPLAY", "").startswith(":"):
        return {}
    libs = _libraries()
    if not libs:
        return {}
    x, nv = libs
    display = x.XOpenDisplay(None)
    if not display:
        return {}
    try:
        event, error, count = c.c_int(), c.c_int(), c.c_int()
        if not nv.XNVCTRLQueryExtension(display, c.byref(event), c.byref(error)):
            return {}
        if not nv.XNVCTRLQueryTargetCount(display, _GPU, c.byref(count)):
            return {}
        result = {}
        for index in range(count.value):
            key = _slot(nv, display, index)
            raw = c.c_char_p()
            if key and nv.XNVCTRLQueryTargetStringAttribute(
                display, _GPU, index, 0, _UTILIZATION, c.byref(raw)
            ):
                try:
                    load = _graphics(raw.value or b"")
                    if load is not None:
                        result[key] = load
                finally:
                    x.XFree(raw)
        return result
    finally:
        x.XCloseDisplay(display)
