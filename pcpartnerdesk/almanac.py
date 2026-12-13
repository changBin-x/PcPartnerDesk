"""桌面窗口使用北京时间和 ET700 同源离线日历。"""

import calendar
import datetime as dt
import functools
import gzip
import struct
from pathlib import Path


@functools.lru_cache(maxsize=1)
def view(today):
    first, size = calendar.monthrange(today.year, today.month)
    month = [today.replace(day=i) for i in range(1, size + 1)]
    week = [today + dt.timedelta(days=i - today.weekday()) for i in range(7)]
    data = {}
    if 2025 <= today.year <= 2035:
        origin = dt.date(2024, 12, 25)
        lines = (
            gzip.decompress(Path(__file__).with_name("ui").joinpath("almanac.gz").read_bytes())
            .decode()
            .splitlines()
        )
        keys = [
            "year",
            "zodiac",
            "lunarMonth",
            "lunarDay",
            "month",
            "day",
            "yi",
            "ji",
            "nayin",
            "chongsha",
            "pengzu",
            "term",
            "daysUntil",
            "luck",
            "workStatus",
        ]
        for d in set(month + week):
            data[d] = dict(zip(keys, lines[(d - origin).days].split("\t"), strict=True))
    lunar = [data[d]["lunarMonth"] + data[d]["lunarDay"] if data else "—" for d in month]
    info = data.get(today, {})
    info["date"] = lunar[today.day - 1]
    info["yi"] = info.get("yi") or "诸事皆宜"
    info["ji"] = info.get("ji") or "诸事不忌"
    return {
        "year": today.year,
        "month": today.month,
        "day": today.day,
        "weekday": today.weekday(),
        "first": first,
        "lunarDates": lunar,
        "week": [[d.day, data.get(d, {}).get("lunarDay", "—")] for d in week],
        "almanac": info,
        "workStatus": info.pop("workStatus", "—"),
        "available": bool(data),
    }


@functools.lru_cache(maxsize=1)
def _moon_day(today):
    """每日只解压一次，常驻缓存只包含当天的 1440 个样本。"""
    offset = (today - dt.date(2025, 1, 1)).days
    size = 24 * 60 * 2
    with gzip.open(Path(__file__).with_name("ui") / "moon.gz") as stream:
        stream.seek(offset * size)
        return struct.unpack("<1440H", stream.read(size))


def moon(now):
    """解码 ET700 逐分钟离线表。调用方传入北京时间。"""
    if not 2025 <= now.year <= 2035:
        return None
    bits = _moon_day(now.date())[now.hour * 60 + now.minute]
    return {"phase": bits >> 11, "lit": bits & 1023, "waning": bool(bits & 1024)}


def clock():
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    return {
        "time": now.strftime("%H:%M:%S"),
        "calendar": {**view(now.date()), "moon": moon(now)},
    }
