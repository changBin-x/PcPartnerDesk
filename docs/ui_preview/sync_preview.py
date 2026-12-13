"""在远程主机回环地址展示联网评审页。只读联网，不修改系统时钟或设备。"""

import calendar
import datetime as dt
import functools
import http.server
import json
import os
import pathlib
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse

import weather_preview as weather

HERE = pathlib.Path(__file__).resolve().parent
ET_SRC = HERE.parents[2] / "UsefulPanel/device/src"
PAGES = {
    "/": HERE / "index.html", "/index.html": HERE / "index.html",
    "/et700.html": ET_SRC.parents[1] / "docs/ui_preview/et700_ui_preview.html",
}
NTP_SERVERS = ("ntp.aliyun.com", "ntp.tencent.com")
NTP_EPOCH = 2208988800
PORT = 18731


def _read_ntp(host):
    """只接收已查询服务器的回包，核对请求标记、同步状态和时间窗口。"""
    marker = os.urandom(8)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2)
        sock.connect((host, 123))
        start = time.monotonic()
        sock.send(b"\x23" + bytes(39) + marker)
        packet = sock.recv(512)
        elapsed = time.monotonic() - start
    if (len(packet) < 48 or packet[0] >> 6 == 3 or packet[0] & 7 != 4
            or not 1 <= packet[1] <= 15 or packet[24:32] != marker):
        raise ValueError("无效的授时回复")
    seconds, fraction = struct.unpack("!II", packet[40:48])
    epoch = seconds - NTP_EPOCH + fraction / 2**32 + elapsed / 2
    # 以主机时间定位 2036 年的 NTP 纪元回绕，不允许异常回包跳日。
    epoch += round((time.time() - epoch) / 2**32) * 2**32
    if abs(epoch - time.time()) > 86400:
        raise ValueError("授时偏差超过一天")
    return epoch


def _calendar_tool(directory):
    """仅编译主机查询工具，直接链接同级 UsefulPanel 的原版历法引擎。"""
    exe = pathlib.Path(directory) / "calendar"
    subprocess.run([
        "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", ET_SRC,
        HERE / "calendar_preview.c", ET_SRC / "core/calendar_engine.c",
        ET_SRC / "core/moon_phase.c", "-lm", "-o", exe,
    ], check=True)
    return exe


@functools.lru_cache(maxsize=2)
def calendar_view(exe: pathlib.Path, today: dt.date, minute: int = 0) -> dict:
    """按同一时刻生成月相和历法，缓存到北京时间下一分钟。"""
    midnight = dt.datetime.combine(today, dt.time(), weather.CHINA)
    utc = int(midnight.timestamp()) + minute * 60
    first, size = calendar.monthrange(today.year, today.month)
    month = [today.replace(day=i) for i in range(1, size + 1)]
    week = [today + dt.timedelta(days=i - today.weekday()) for i in range(7)]
    dates = sorted(set(month + week))
    result = subprocess.run(
        [exe], input=f"{utc}\n" + "".join(f"{date}\n" for date in dates),
        capture_output=True, encoding="utf-8", check=True, timeout=3)
    first_line, *rows = result.stdout.splitlines()
    phase, lit, waning = map(int, first_line.split("\t"))
    keys = ("year zodiac lunarMonth lunarDay month day yi ji nayin "
            "chongsha pengzu term daysUntil luck workStatus").split()
    items = {date: dict(zip(keys, line.split("\t"), strict=True))
             for date, line in zip(dates, rows, strict=True)}
    lunar = [items[d]["lunarMonth"] + items[d]["lunarDay"] for d in month]
    almanac = items[today]
    work_status = almanac.pop("workStatus")
    almanac["date"] = lunar[today.day - 1]
    almanac["yi"] = almanac["yi"] or "诸事皆宜"
    almanac["ji"] = almanac["ji"] or "诸事不忌"
    return {
        "year": today.year, "month": today.month, "day": today.day,
        "weekday": today.weekday(), "first": first, "lunarDates": lunar,
        "week": [[d.day, items[d]["lunarDay"]] for d in week],
        "almanac": almanac, "workStatus": work_status,
        "moon": {"phase": phase, "lit": lit, "waning": bool(waning)},
    }


class Preview:
    """共享同一份校时和气象快照。仅页面活跃时按需刷新。"""

    def __init__(self, exe: pathlib.Path):
        self.exe = exe
        self.anchor = None
        self.forecasts = {}
        self.next_weather = {}
        self.next_time = 0.0
        self.lock = threading.Lock()

    def now(self) -> dt.datetime:
        """NTP 偏移与单调时钟配合，首次不可达时标明主机时间。"""
        seconds = self.anchor[0] + time.monotonic() if self.anchor else time.time()
        return dt.datetime.fromtimestamp(seconds, weather.CHINA)

    def _refresh(self, city="ningbo"):
        try:
            if time.monotonic() >= self.next_time:
                for host in NTP_SERVERS:
                    try:
                        self.anchor = (_read_ntp(host) - time.monotonic(), host)
                    except (OSError, ValueError):
                        continue
                    self.next_time = time.monotonic() + 6 * 3600
                    break
                else:
                    self.next_time = time.monotonic() + 300
                    if self.anchor:
                        self.anchor = (self.anchor[0], "上次校时续走")
            if time.monotonic() >= self.next_weather.get(city, 0):
                data = weather.fetch_weather(self.now(), city)
                last, _ = self.forecasts.get(city, (None, False))
                self.forecasts[city] = (data or last, not data)
                self.next_weather[city] = time.monotonic() + (900 if data else 180)
        finally:
            self.lock.release()

    def snapshot(self, selected: str | None = None) -> dict:
        """各城市分别缓存，共用授时。上游请求在后台执行，切城后不复用异地天气。"""
        city = selected or "ningbo"
        if city not in weather.CITIES:
            raise ValueError("不支持的预览城市")
        due = min(self.next_time, self.next_weather.get(city, 0))
        if time.monotonic() >= due and self.lock.acquire(blocking=False):
            threading.Thread(target=self._refresh, args=(city,), daemon=True).start()
        now = self.now()
        forecast, cached = self.forecasts.get(city, (None, False))
        wx = weather.weather_view(forecast, now)
        wx["city"] = weather.CITIES[city][0]
        return {
            "location": {"id": city, "city": wx["city"],
                         "source": "手动选城" if selected else "示例城市"},
            "cities": {key: item[0] for key, item in weather.CITIES.items()},
            "epoch": round(now.timestamp() * 1000),
            "timeSource": self.anchor[1] if self.anchor else "主机时间 · 未校时",
            "calendar": calendar_view(self.exe, now.date(), now.hour * 60 + now.minute),
            "weather": wx, "cached": cached and not wx["pending"],
            "refreshing": self.lock.locked() or time.monotonic() >= due,
        }


class PreviewHandler(http.server.BaseHTTPRequestHandler):
    """仅提供网页和快照，不开放目录、文件下载或代发请求。"""

    def do_GET(self) -> None:
        """限制 Host，浏览器只读取回环地址，不直接请求天气服务商。"""
        if self.headers.get("Host") != f"127.0.0.1:{PORT}":
            self.send_error(403)
            return
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        if path != "/snapshot.json" and (path not in PAGES or not PAGES[path].is_file()):
            self.send_error(404)
            return
        try:
            query = urllib.parse.parse_qs(url.query, max_num_fields=32)
            state = self.server.preview.snapshot(query.get("city", [None])[0])
        except ValueError:
            self.send_error(400)
            return
        value = json.dumps(state, allow_nan=False).replace("<", "\\u003c")
        if path == "/snapshot.json":
            body, mime = value, "application/json"
        else:
            html = PAGES[path].read_text(encoding="utf-8")
            html = html.replace("default-src 'none';",
                                "default-src 'none'; connect-src 'self';")
            body = html.replace("let live=null;", f"let live={value};")
            mime = "text/html"
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        """不保存含查询参数的访问记录。"""


def main() -> None:
    """启动仅本机可访问的评审服务。"""
    with tempfile.TemporaryDirectory(prefix="pcdesk-calendar-") as temp:
        preview = Preview(_calendar_tool(temp))
        with http.server.ThreadingHTTPServer(
                ("127.0.0.1", PORT), PreviewHandler) as server:
            server.preview = preview
            print(f"http://127.0.0.1:{PORT}/", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    main()
