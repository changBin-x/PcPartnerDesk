"""联网预览的离线回归检查。运行测试不联网、不接触设备。"""

import datetime as dt
import tempfile
import unittest
from unittest import mock

import sync_preview as preview
import weather_preview as weather


class CalendarTest(unittest.TestCase):
    """使用真实历法引擎验证跨月、跨年及闰日。"""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.exe = preview._calendar_tool(directory.name)

    def test_dates(self):
        cases = {
            "2026-12-09": "十一月初一", "2026-12-12": "十一月初四",
            "2025-07-25": "闰六月初一", "2027-02-06": "正月初一",
        }
        for value, expected in cases.items():
            day = dt.date.fromisoformat(value)
            cal = preview.calendar_view(self.exe, day)
            self.assertEqual(cal["almanac"]["date"], expected)
            self.assertEqual(cal["week"][day.weekday()][0], day.day)
            self.assertEqual(len(cal["almanac"]["luck"]), 12)

    def test_moon(self):
        """同名月相逐时增亮，主月相按北京时间日期切换。"""
        def moon(day, hour):
            return preview.calendar_view(
                self.exe, dt.date(2026, 12, day), hour * 60)["moon"]

        self.assertEqual(moon(13, 17), {"phase": 1, "lit": 160, "waning": False})
        self.assertLess(moon(13, 8)["lit"], moon(13, 17)["lit"])
        self.assertEqual([moon(d, 0)["phase"] for d in (15, 16, 17, 18)], [1, 1, 2, 3])
        self.assertFalse(moon(24, 6)["waning"])
        self.assertTrue(moon(24, 12)["waning"])

    def test_six_rows_and_leap_day(self):
        aug = preview.calendar_view(self.exe, dt.date(2026, 8, 31))
        self.assertEqual(aug["first"] + len(aug["lunarDates"]), 36)
        feb = preview.calendar_view(self.exe, dt.date(2028, 2, 29))
        self.assertEqual(len(feb["lunarDates"]), 29)

    def test_mainland_work_status(self):
        """以北京时间的公历日期为准，调休安排优先于周一至周五规则。"""
        cases = {
            "2026-12-11": "班", "2026-12-12": "休",  # 普通周五、周六
            "2026-10-01": "休", "2026-10-10": "班",  # 国庆放假及周六补班
            "2026-12-31": "班", "2027-01-01": "休",  # 跨年后切换
            "2027-01-31": "班", "2027-02-12": "休",  # 周日补班、春节假期
            "2027-02-14": "班", "2027-09-15": "休",  # 补班、周三中秋
            "2028-01-03": "—",  # 超出当前调休表，不猜测
        }
        for date, expected in cases.items():
            with self.subTest(date=date):
                view = preview.calendar_view(self.exe, dt.date.fromisoformat(date))
                self.assertEqual(view["workStatus"], expected)

    def test_cross_year(self):
        cal = preview.calendar_view(self.exe, dt.date(2027, 1, 1))
        self.assertEqual([day for day, _ in cal["week"]],
                         [28, 29, 30, 31, 1, 2, 3])


class SyncTest(unittest.TestCase):
    """固定北京时间验证失败切换、时间新鲜度和服务商字段。"""

    def setUp(self):
        self.now = dt.datetime(2026, 12, 12, 22, 45, tzinfo=weather.CHINA)

    def test_time_fallback(self):
        svc = preview.Preview(None)
        svc.next_weather["ningbo"] = float("inf")
        with mock.patch.object(preview, "_read_ntp",
                               side_effect=[TimeoutError(), self.now.timestamp()]):
            svc.lock.acquire()
            svc._refresh()
        self.assertEqual(svc.anchor[1], "ntp.tencent.com")
        self.assertEqual(svc.now().hour, 22)
        with mock.patch.object(preview, "_read_ntp", side_effect=OSError):
            svc.next_time = 0
            svc.lock.acquire()
            svc._refresh()
        self.assertEqual(svc.anchor[1], "上次校时续走")

    def test_unmatched_ntp_packet(self):
        sock = mock.MagicMock()
        sock.__enter__.return_value.recv.return_value = b"\x24\x02" + bytes(46)
        with mock.patch.object(preview.socket, "socket", return_value=sock):
            with self.assertRaises(ValueError):
                preview._read_ntp("ntp.aliyun.com")

    def test_units(self):
        self.assertEqual(weather._wind(46, 2.1), "东北风2级")
        self.assertEqual(weather._wind(359, 0), "静风0级")
        self.assertEqual(weather._wind(359, 3.4), "北风3级")
        self.assertEqual(weather._temp(-12.1), "-12℃")

    def test_city_forecast_and_midnight(self):
        times = [weather._hour_key(self.now, i) for i in range(9)]
        response = {
            "utc_offset_seconds": 28800,
            "current": {"time": "2026-12-12T22:30", "temperature_2m": 13,
                        "weather_code": 1, "relative_humidity_2m": 73,
                        "wind_direction_10m": 50, "wind_speed_10m": 7.2},
            "hourly": {"time": times, "temperature_2m": list(range(14, 23)),
                       "weather_code": [3] * 9},
            "daily": {"time": ["2026-12-12"], "weather_code": [61],
                      "temperature_2m_max": [17], "temperature_2m_min": [4]},
        }
        with mock.patch.object(weather, "_get", return_value=response) as get:
            wx = weather.fetch_weather(self.now, "lhasa")
            host, path = get.call_args.args
            self.assertEqual(host, "api.open-meteo.com")
            self.assertIn("latitude=29.65", path)
            self.assertIn("longitude=91.13", path)
            self.assertIn("forecast_hours=9", path)
            self.assertNotIn("key", path.lower())
            response["utc_offset_seconds"] = 0
            self.assertIsNone(weather.fetch_weather(self.now, "lhasa"))
        view = weather.weather_view(wx, self.now)
        self.assertEqual(view["humidity"], "湿度 73%")
        self.assertEqual(view["wind"], "东北风2级")
        self.assertEqual(view["hours"][1]["label"], "00时")
        self.assertEqual(view["hours"][1]["value"], "16℃")
        self.assertEqual(view["days"][5]["high"], "17℃")
        self.assertEqual(view["days"][4]["high"], "--℃")
        late = weather.weather_view(wx, self.now + dt.timedelta(hours=3))
        self.assertTrue(late["pending"])
        self.assertEqual(late["now"], "--℃")

    def test_expired_or_incomplete_forecast(self):
        wx = {"observed": self.now, "humidity": 95,
              "daily": {"2026-12-12": ("雨", "16℃", "11℃")},
              "hourly": {}}
        with mock.patch.object(weather, "_open_meteo", return_value=wx):
            self.assertIsNone(weather.fetch_weather(self.now, "ningbo"))
            wx["hourly"] = {weather._hour_key(self.now, i): ("雨", "13℃")
                            for i in range(1, 7)}
            wx["observed"] -= dt.timedelta(hours=3)
            self.assertIsNone(weather.fetch_weather(self.now, "ningbo"))

    @mock.patch.object(preview, "calendar_view", return_value={})
    def test_city_cache_isolation(self, _calendar):
        svc = preview.Preview(None)
        svc.next_time = float("inf")
        wx = {"observed": svc.now(), "sky": "晴", "now": "15℃",
              "humidity": 66, "wind": "东风2级", "source": "Open-Meteo"}
        with mock.patch.object(weather, "fetch_weather",
                               side_effect=[wx, None, None]):
            for city in ("ningbo", "lhasa", "ningbo"):
                svc.next_weather[city] = 0
                svc.lock.acquire()
                svc._refresh(city)
        sample = svc.snapshot()
        self.assertEqual(sample["location"]["source"], "示例城市")
        self.assertEqual(sample["weather"]["now"], "15℃")
        self.assertTrue(sample["cached"])
        other = svc.snapshot("lhasa")
        self.assertEqual(other["location"]["source"], "手动选城")
        self.assertEqual(other["weather"]["city"], "拉萨")
        self.assertTrue(other["weather"]["pending"])
        self.assertFalse(other["cached"])
        self.assertEqual(other["weather"]["now"], "--℃")

    def test_unknown_city_and_no_forecast(self):
        with mock.patch.object(weather, "_get") as request:
            with self.assertRaises(ValueError):
                preview.Preview(None).snapshot("unknown")
            request.assert_not_called()
        view = weather.weather_view(None, self.now)
        self.assertTrue(view["pending"])
        self.assertEqual(view["wind"], "风力 --")
        self.assertEqual(len(view["hours"]), 6)
        self.assertEqual(len(view["days"]), 7)


if __name__ == "__main__":
    unittest.main()
