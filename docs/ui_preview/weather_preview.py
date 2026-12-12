"""联网预览的天气适配。只查预览城市宁波，不发送设备地址、用户位置或配网数据。"""

import bisect
import datetime as dt
import gzip
import http.client
import io
import json
import os
import re
import urllib.parse

CHINA = dt.timezone(dt.timedelta(hours=8))
_MAX_BODY = 512 * 1024
_DIRECTIONS = ("北", "东北", "东", "东南", "南", "西南", "西", "西北")
_WIND_MPS = (0.3, 1.6, 3.4, 5.5, 8, 10.8, 13.9, 17.2, 20.8,
             24.5, 28.5, 32.7, 37, 41.5, 46.2, 51, 56.1, 61.3)
_WMO = {0: "晴", 1: "多云", 2: "多云", 3: "阴", 45: "雾", 48: "雾",
        51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨", 56: "雨", 57: "雨",
        61: "雨", 63: "雨", 65: "雨", 66: "雨", 67: "雨", 71: "雪",
        73: "雪", 75: "雪", 77: "雪", 80: "雨", 81: "雨", 82: "雨",
        85: "雪", 86: "雪", 95: "雷阵雨", 96: "雷阵雨", 99: "雷阵雨"}


def _get(host, path, headers):
    """固定 HTTPS 目标，禁止跟随重定向转发认证头。"""
    conn = http.client.HTTPSConnection(host, timeout=5)
    try:
        conn.request("GET", path, headers=headers)
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"天气响应 HTTP {response.status}")
            data = response.read(_MAX_BODY + 1)
            if len(data) > _MAX_BODY:
                raise ValueError("天气响应过大")
            if data[:2] == b"\x1f\x8b":
                with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                    data = stream.read(_MAX_BODY + 1)
            if len(data) > _MAX_BODY:
                raise ValueError("天气数据过大")
            return json.loads(data)
    finally:
        conn.close()


def _wind(direction, speed):
    """按气象来向与 10 米风速（米/秒）生成风向风力。"""
    if not (0 <= direction <= 360 and 0 <= speed <= 120):
        raise ValueError("风向或风速不在有效范围")
    level = bisect.bisect_right(_WIND_MPS, round(speed, 1))
    if not level:
        return "静风0级"
    name = _DIRECTIONS[int((direction + 22.5) / 45) % 8]
    return f"{name}风{level}级"


def _temp(value):
    if not -100 <= value <= 70:
        raise ValueError("气温超出范围")
    return f"{round(value)}℃"


def _open_meteo():
    """取上海时区的当前天气、逐小时预报和覆盖本周的逐日数据。"""
    query = urllib.parse.urlencode({
        "latitude": 29.87, "longitude": 121.55,
        "current": ("temperature_2m,relative_humidity_2m,wind_speed_10m,"
                    "wind_direction_10m,weather_code"),
        "hourly": "temperature_2m,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
        "timezone": "Asia/Shanghai", "past_days": 6, "forecast_days": 7,
    }, safe=",")
    obj = _get("api.open-meteo.com", "/v1/forecast?" + query, {})
    if obj["utc_offset_seconds"] != 28800:
        raise ValueError("时区不符")
    current, hourly, daily = obj["current"], obj["hourly"], obj["daily"]
    return {
        "source": "Open-Meteo",
        "observed": dt.datetime.fromisoformat(current["time"]).replace(
            tzinfo=CHINA),
        "sky": _WMO[current["weather_code"]],
        "now": _temp(current["temperature_2m"]),
        "humidity": current["relative_humidity_2m"],
        "wind": _wind(current["wind_direction_10m"],
                      current["wind_speed_10m"] / 3.6),
        "hourly": {
            stamp: (_WMO[code], _temp(temp))
            for stamp, code, temp in zip(
                hourly["time"], hourly["weather_code"],
                hourly["temperature_2m"], strict=True)
            if code in _WMO and temp is not None
        },
        "daily": {
            stamp: (_WMO[code], _temp(high), _temp(low))
            for stamp, code, high, low in zip(
                daily["time"], daily["weather_code"],
                daily["temperature_2m_max"], daily["temperature_2m_min"],
                strict=True)
            if code in _WMO and high is not None and low is not None
        },
    }


def _q_sky(obj):
    code = int(obj["condition"]["code"])
    if code in (100, 150):
        return "晴"
    if code == 104:
        return "阴"
    if 101 <= code <= 103 or 151 <= code <= 153:
        return "多云"
    if code in (302, 303, 304):
        return "雷阵雨"
    if 300 <= code < 400:
        return "雨"
    if 400 <= code < 500:
        return "雪"
    if 500 <= code < 600:
        return "雾"
    raise ValueError("未映射的天气代码")


def _local(iso_time):
    return dt.datetime.fromisoformat(
        iso_time.replace("Z", "+00:00")).astimezone(CHINA)


def _qweather(host, key):
    """按开发者的专属域名请求和风天气，凭据仅留在服务进程内。"""
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)+qweatherapi\.com", host):
        raise ValueError("和风天气域名不正确")

    def read(product):
        path = f"/weather/v1/{product}/29.87/121.55"
        return _get(host, path, {"X-QW-Api-Key": key,
                                "Accept-Encoding": "gzip"})

    current = read("current")
    wind = current["wind"]
    if wind["speed"]["unit"] != "m/s":
        raise ValueError("风速单位不符")
    return {
        "source": "和风天气", "observed": _local(current["validTime"]),
        "now": _temp(current["temperature"]["value"]),
        "sky": _q_sky(current), "humidity": current["humidity"] * 100,
        "wind": _wind(wind["direction"]["degree"], wind["speed"]["value"]),
        "hourly": {
            _local(h["forecastTime"]).strftime("%Y-%m-%dT%H:%M"):
                (_q_sky(h), _temp(h["temperature"]["value"]))
            for h in read("hourly")["hours"]
        },
        "daily": {
            _local(d["daytime"]["forecastStartTime"]).date().isoformat():
                (_q_sky(d["daytime"]), _temp(d["temperatureMax"]["value"]),
                 _temp(d["temperatureMin"]["value"]))
            for d in read("daily")["days"]
        },
    }


def _hour_key(now, offset):
    return (now + dt.timedelta(hours=offset)).strftime("%Y-%m-%dT%H:00")


def fetch_weather(now: dt.datetime) -> dict | None:
    """优先使用已配置的和风天气，数据不可用时切换到公开预报源。"""
    host = os.getenv("QWEATHER_API_HOST")
    key = os.getenv("QWEATHER_API_KEY")
    providers = [_open_meteo]
    if host and key:
        providers.insert(0, lambda: _qweather(host, key))
    for fetch in providers:
        try:
            wx = fetch()
            age = (now - wx["observed"]).total_seconds()
            if not -900 <= age <= 7200 or not 0 <= wx["humidity"] <= 100:
                continue
            if now.date().isoformat() not in wx["daily"]:
                continue
            if all(_hour_key(now, i) in wx["hourly"] for i in range(1, 7)):
                return wx
        except (OSError, ValueError, TypeError, KeyError, EOFError,
                OverflowError, http.client.HTTPException):
            # 不把响应内容、请求头或包含认证数据的异常写进终端和网页。
            continue
    return None


def weather_view(wx: dict | None, now: dt.datetime) -> dict:
    """按时间戳选取未来六个整点和本周七天，缺失时显示占位。"""
    if not wx or abs((now - wx["observed"]).total_seconds()) > 7200:
        wx = {}
    hours = []
    for i in range(1, 7):
        key = _hour_key(now, i)
        sky, temp = wx.get("hourly", {}).get(key, ("同步中", "--℃"))
        hours.append(dict(label=key[11:13] + "时", value=temp, sky=sky))
    days = []
    for i in range(7):
        date = now.date() + dt.timedelta(days=i - now.weekday())
        sky, high, low = wx.get("daily", {}).get(
            date.isoformat(), ("同步中", "--℃", "--℃"))
        days.append(dict(sky=sky, high=high, low=low))
    today = days[now.weekday()]
    return {
        "hours": hours, "days": days, "pending": not wx,
        "range": f"↑ {today['high']}   ↓ {today['low']}",
        "source": wx.get("source", "天气未同步"),
        "at": wx["observed"].strftime("%H:%M") if wx else "",
        "sky": wx.get("sky", "同步中"), "now": wx.get("now", "--℃"),
        "humidity": f"湿度 {round(wx['humidity'])}%" if wx else "湿度 --",
        "wind": wx.get("wind", "风力 --"),
    }
