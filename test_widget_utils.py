import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

from alarm_models import AlarmSettings
from widget_utils import WIDGET_DAYS, build_widget_data, normalize_widget_style, widget_light_text

KST = timezone(timedelta(hours=9))
RES = Path(__file__).parent / "extensions/work_alarm/src/flutter/work_alarm/android/src/main/res"
ANDROID = "{http://schemas.android.com/apk/res/android}"


class WidgetDataTests(unittest.TestCase):
    def build(self, schedules, settings=None):
        return build_widget_data(
            get_day_info=lambda key: schedules.get(key, {"status": ""}),
            work_statuses={"오전", "오후"}, status_color=lambda status: "#3F6EA8",
            settings=settings or AlarmSettings(), timezone=KST,
            now=datetime(2026, 12, 25, 20, 0, tzinfo=KST),
        )

    def test_days_carry_start_and_alarm(self):
        data = self.build({
            "2026-12-26": {"status": "오전", "start_time": "06:00", "order_no": "3",
                           "alarm_mode": "relative", "alarm_offset_minutes": 120},
            "2026-12-27": {"status": "휴무", "start_time": "06:00", "order_no": "3"},
        }, AlarmSettings(enabled=True))
        self.assertEqual(len(data["days"]), WIDGET_DAYS)
        self.assertTrue(data["alarms_enabled"])
        self.assertEqual(data["days"][0]["status"], "")
        work = data["days"][1]
        self.assertEqual((work["date"], work["weekday"], work["order"], work["start"], work["alarm"]),
                         ("2026-12-26", "토", "3", "06:00", "04:00"))
        self.assertEqual(work["start_at"], int(datetime(2026, 12, 26, 6, tzinfo=KST).timestamp() * 1000))
        off = data["days"][2]
        self.assertEqual((off["work"], off["order"], off["start"], off["alarm"]), (False, "", "", ""))

    def test_bad_time_and_alarms_off(self):
        data = self.build({"2026-12-26": {"status": "오후", "start_time": "잘못"}})
        self.assertEqual((data["days"][1]["start_at"], data["days"][1]["alarm"]), (0, ""))
        self.assertFalse(data["alarms_enabled"])

    def test_style_is_sent_and_bad_values_become_opaque_white(self):
        default = {"dark": False, "transparency": 0}
        self.assertEqual(self.build({})["style"], default)
        self.assertEqual(normalize_widget_style({"dark": True, "transparency": 70.0}),
                         {"dark": True, "transparency": 70})
        for bad in (None, [], {"dark": 1, "transparency": "50"}, {"transparency": 130},
                    {"transparency": float("nan")}, {"transparency": True}):
            self.assertEqual(normalize_widget_style(bad), default)

    def test_text_color_follows_what_shows_through(self):
        white, black, bright, dark = "#FFFFFF", "#1B2026", "#C9DCEB", "#201510"
        self.assertFalse(widget_light_text(white, 0, dark))  # 불투명하면 배경 사진과 무관하다.
        self.assertTrue(widget_light_text(black, 0, bright))
        self.assertTrue(widget_light_text(white, 70, dark))
        self.assertFalse(widget_light_text(white, 70, bright))
        self.assertFalse(widget_light_text(black, 100, bright))

    def test_light_text_layouts_differ_only_by_shadow(self):
        def shape(name):
            return [(node.tag, {key: value for key, value in node.attrib.items() if "shadow" not in key})
                    for node in ET.parse(RES / "layout" / name).iter()]
        for name in ("work_widget", "work_widget_day", "trip_widget", "trip_widget_item"):
            self.assertEqual(shape(f"{name}.xml"), shape(f"{name}_light_text.xml"))

    def test_layouts_use_only_views_home_screens_accept(self):
        # RemoteViews가 모르는 View가 있으면 위젯 대신 오류 문구가 나온다.
        for path in (RES / "layout").glob("*_widget*.xml"):
            for node in ET.parse(path).iter():
                self.assertIn(node.tag, {"LinearLayout", "FrameLayout", "TextView", "ImageView"}, path.name)
                size = node.get(ANDROID + "textSize")
                self.assertTrue(size is None or size.endswith("dp"), path.name)


if __name__ == "__main__":
    unittest.main()
