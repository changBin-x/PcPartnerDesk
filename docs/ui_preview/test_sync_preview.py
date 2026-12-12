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

    def test_six_rows_and_leap_day(self):
        aug = preview.calendar_view(self.exe, dt.date(2026, 8, 31))
        self.assertEqual(aug["first"] + len(aug["lunarDates"]), 36)
        feb = preview.calendar_view(self.exe, dt.date(2028, 2, 29))
        self.assertEqual(len(feb["lunarDates"]), 29)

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
        svc.next_weather = float("inf")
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

    def test_domestic_adapter_and_midnight(self):
        # 按和风天气 v1 响应字段构造样例。绝不使用真实凭据。
        current = {"validTime": "2026-12-12T14:30Z",
                   "temperature": {"value": 13}, "humidity": 0.73,
                   "condition": {"code": "101"},
                   "wind": {"direction": {"degree": 50},
                            "speed": {"value": 2, "unit": "m/s"}}}
        hours = [{"forecastTime": f"2026-12-12T{h}:00Z",
                  "temperature": {"value": h}, "condition": {"code": "104"}}
                 for h in range(15, 21)]
        days = [{"daytime": {"forecastStartTime": "2026-12-11T22:00Z",
                             "condition": {"code": "305"}},
                 "temperatureMax": {"value": 17}, "temperatureMin": {"value": 4}}]
        responses = [current, {"hours": hours}, {"days": days}]
        with mock.patch.object(weather, "_get", side_effect=responses):
            wx = weather._qweather("sample.qweatherapi.com", "test")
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

    def test_provider_switch(self):
        data = {
            "observed": self.now, "humidity": 95,
            "daily": {"2026-12-12": ("雨", "16℃", "11℃")},
            "hourly": {weather._hour_key(self.now, i): ("雨", "13℃")
                       for i in range(1, 7)},
        }
        with (mock.patch.dict(weather.os.environ, {
                "QWEATHER_API_HOST": "sample.qweatherapi.com",
                "QWEATHER_API_KEY": "test"}),
              mock.patch.object(weather, "_qweather", side_effect=TimeoutError),
              mock.patch.object(weather, "_open_meteo", return_value=data)):
            self.assertIs(weather.fetch_weather(self.now), data)
            data["hourly"].clear()
            self.assertIsNone(weather.fetch_weather(self.now))

    def test_unknown_host_and_no_forecast(self):
        with mock.patch.object(weather, "_get") as request:
            with self.assertRaises(ValueError):
                weather._qweather("invalid.example.org", "test")
            request.assert_not_called()
        view = weather.weather_view(None, self.now)
        self.assertTrue(view["pending"])
        self.assertEqual(view["wind"], "风力 --")
        self.assertEqual(len(view["hours"]), 6)
        self.assertEqual(len(view["days"]), 7)


if __name__ == "__main__":
    unittest.main()
