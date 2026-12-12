"""联网预览的天气适配。按示例城市查询，不读取设备地址或配网数据。"""

import bisect
import datetime as dt
import gzip
import http.client
import io
import json
import urllib.parse

CHINA = dt.timezone(dt.timedelta(hours=8))
# 评审页面只允许选择固定坐标。未接入真实 IP 定位或读取任何凭据。
CITIES = {
    "ningbo": ("宁波", 29.87, 121.55), "hangzhou": ("杭州", 30.27, 120.15),
    "beijing": ("北京", 39.90, 116.41), "shanghai": ("上海", 31.23, 121.47),
    "guangzhou": ("广州", 23.13, 113.26), "shenzhen": ("深圳", 22.54, 114.06),
    "harbin": ("哈尔滨", 45.80, 126.53), "lhasa": ("拉萨", 29.65, 91.13),
    "urumqi": ("乌鲁木齐", 43.82, 87.62), "haikou": ("海口", 20.04, 110.20),
}
_MAX_BODY = 512 * 1024
_DIRECTIONS = ("北", "东北", "东", "东南", "南", "西南", "西", "西北")
_WIND_MPS = (0.3, 1.6, 3.4, 5.5, 8, 10.8, 13.9, 17.2, 20.8,
             24.5, 28.5, 32.7, 37, 41.5, 46.2, 51, 56.1, 61.3)
_WMO = {0: "晴", 1: "多云", 2: "多云", 3: "阴", 45: "雾", 48: "雾",
        51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨", 56: "雨", 57: "雨",
        61: "雨", 63: "雨", 65: "雨", 66: "雨", 67: "雨", 71: "雪",
        73: "雪", 75: "雪", 77: "雪", 80: "雨", 81: "雨", 82: "雨",
        85: "雪", 86: "雪", 95: "雷阵雨", 96: "雷阵雨", 99: "雷阵雨"}


def _get(host, path):
    """固定 HTTPS 目标，不跟随重定向。"""
    conn = http.client.HTTPSConnection(host, timeout=5)
    try:
        conn.request("GET", path)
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


def _open_meteo(city):
    """取上海时区的当前天气、逐小时预报和覆盖本周的逐日数据。"""
    _, latitude, longitude = CITIES[city]
    query = urllib.parse.urlencode({
        "latitude": latitude, "longitude": longitude,
        "forecast_hours": 9,  # 含当前整点，为缓存续用预留两小时。
        "current": ("temperature_2m,relative_humidity_2m,wind_speed_10m,"
                    "wind_direction_10m,weather_code"),
        "hourly": "temperature_2m,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
        "timezone": "Asia/Shanghai", "past_days": 6, "forecast_days": 7,
    }, safe=",")
    obj = _get("api.open-meteo.com", "/v1/forecast?" + query)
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


def _hour_key(now, offset):
    return (now + dt.timedelta(hours=offset)).strftime("%Y-%m-%dT%H:00")


def fetch_weather(now: dt.datetime, city: str) -> dict | None:
    """仅使用公开预报，拒绝过期、时区错误或缺少未来六小时的数据。"""
    try:
        wx = _open_meteo(city)
        age = (now - wx["observed"]).total_seconds()
        if not -900 <= age <= 7200 or not 0 <= wx["humidity"] <= 100:
            return None
        if now.date().isoformat() not in wx["daily"]:
            return None
        if all(_hour_key(now, i) in wx["hourly"] for i in range(1, 7)):
            return wx
    except (OSError, ValueError, TypeError, KeyError, EOFError,
            OverflowError, http.client.HTTPException):
        return None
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
