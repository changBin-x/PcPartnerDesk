"""桌面窗口使用北京时间和 ET700 同源离线日历。"""

import calendar
import datetime as dt
import functools
import gzip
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


def clock():
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    return {"time": now.strftime("%H:%M:%S"), "calendar": view(now.date())}
