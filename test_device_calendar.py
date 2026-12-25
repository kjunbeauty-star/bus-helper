from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from device_calendar import (
    describe_device_event, index_events, is_selected, month_window, normalize_calendars,
    normalize_settings, query_range,
)

KST = timezone(timedelta(hours=9))
FIRST, LAST = date(2026, 11, 1), date(2027, 1, 31)
CALENDARS = normalize_calendars([
    {"id": "1", "name": "내 일정", "account": "a", "account_type": "com.google", "owner": "a", "visible": True},
    {"id": "2", "name": "대한민국 휴일", "account": "a", "account_type": "com.google",
     "owner": "ko.south_korea#holiday@group.v.calendar.google.com", "visible": True},
    {"id": "3", "name": "삼성", "account": "b", "account_type": "com.osp.app.signin", "owner": "", "visible": True},
])


def kst(*parts):
    return int(datetime(*parts, tzinfo=KST).timestamp() * 1000)


def utc(*parts):
    return int(datetime(*parts, tzinfo=timezone.utc).timestamp() * 1000)


def row(begin, end, **extra):
    return {"calendar_id": "1", "title": "일정", "begin": begin, "end": end, "all_day": False, **extra}


def index(*rows, choices=None):
    return index_events(list(rows), CALENDARS, choices or {}, FIRST, LAST, KST)


class WindowTests(unittest.TestCase):
    def test_window_covers_neighbouring_months(self):
        self.assertEqual(month_window(2026, 12), (date(2026, 11, 1), date(2027, 1, 31)))
        self.assertEqual(month_window(2027, 1), (date(2026, 12, 1), date(2027, 2, 28)))

    def test_query_range_includes_utc_all_day_events(self):
        begin, end = query_range(FIRST, LAST, KST)
        self.assertLess(begin, utc(2026, 11, 1))
        self.assertGreater(end, utc(2027, 2, 1))


class CalendarChoiceTests(unittest.TestCase):
    def test_only_google_non_holiday_calendars_are_on_by_default(self):
        self.assertEqual([c["id"] for c in CALENDARS if is_selected(c, {})], ["1"])
        self.assertEqual([c["id"] for c in CALENDARS if is_selected(c, {"1": False, "3": True})], ["3"])

    def test_exported_work_calendar_is_off_by_default(self):
        # 내보낸 근무를 다시 읽어 오면 달력에 근무가 두 번 보인다.
        work = normalize_calendars([{"id": "5", "name": "버스근무", "account_type": "com.google", "visible": True}])
        self.assertFalse(is_selected(work[0], {}))

    def test_broken_settings_fall_back_to_off(self):
        for raw in (None, [], {"enabled": "yes", "choices": ["1"]}):
            self.assertEqual(normalize_settings(raw), {"enabled": False, "choices": {}})
        self.assertEqual(normalize_settings({"enabled": True, "choices": {"1": False, "2": "x"}}),
                         {"enabled": True, "choices": {"1": False}})


class IndexTests(unittest.TestCase):
    def test_timed_event(self):
        event = index(row(kst(2026, 12, 24, 0, 30), kst(2026, 12, 24, 2), location="인천"))
        self.assertEqual(list(event), ["2026-12-24"])
        self.assertEqual((event["2026-12-24"][0]["time"], event["2026-12-24"][0]["end_time"]), ("00:30", "02:00"))
        self.assertEqual(describe_device_event(event["2026-12-24"][0]), "02:00까지 · 인천 · 내 일정")

    def test_all_day_event_uses_utc_dates_and_excludes_end_day(self):
        self.assertEqual(list(index(row(utc(2026, 12, 25), utc(2026, 12, 26), all_day=True))), ["2026-12-25"])
        self.assertEqual(list(index(row(utc(2026, 12, 25), utc(2026, 12, 28), all_day=True))),
                         ["2026-12-25", "2026-12-26", "2026-12-27"])

    def test_event_over_midnight_and_ending_at_midnight(self):
        days = index(row(kst(2026, 12, 24, 22), kst(2026, 12, 25, 1)))
        self.assertEqual([(d, e[0]["time"], e[0]["end_time"]) for d, e in days.items()],
                         [("2026-12-24", "22:00", ""), ("2026-12-25", "", "01:00")])
        self.assertEqual(list(index(row(kst(2026, 12, 24, 22), kst(2026, 12, 25)))), ["2026-12-24"])

    def test_zero_length_and_out_of_window_events(self):
        self.assertEqual(list(index(row(kst(2026, 12, 24, 0), kst(2026, 12, 24, 0)))), ["2026-12-24"])
        self.assertEqual(list(index(row(kst(2026, 10, 30, 9), kst(2026, 11, 2, 9)))), ["2026-11-01", "2026-11-02"])

    def test_unselected_and_broken_rows_are_skipped(self):
        good = row(kst(2026, 12, 24, 9), kst(2026, 12, 24, 10), title="", rrule="FREQ=DAILY;COUNT=3")
        result = index(good, {**good, "calendar_id": "2"}, {**good, "begin": None}, "x", {})
        self.assertEqual(len(result["2026-12-24"]), 1)
        self.assertEqual(result["2026-12-24"][0]["title"], "(제목 없음)")
        self.assertEqual(result["2026-12-24"][0]["repeat"], "daily")
        self.assertEqual(index(good, choices={"1": False}), {})


class NativeContractTests(unittest.TestCase):
    ROOT = Path(__file__).parent / "extensions/work_alarm/src"
    ANDROID = ROOT / "flutter/work_alarm/android/src/main"

    def test_viewing_code_never_writes(self):
        name = "{http://schemas.android.com/apk/res/android}name"
        root = ET.parse(self.ANDROID / "AndroidManifest.xml").getroot()
        permissions = {item.get(name) for item in root.iter("uses-permission")}
        self.assertIn("android.permission.READ_CALENDAR", permissions)
        reader = (self.ANDROID / "kotlin/com/buscalendar/work_alarm/DeviceCalendarReader.kt").read_text(encoding="utf-8")
        for word in (".insert(", ".update(", ".delete(", "applyBatch"):
            self.assertNotIn(word, reader)

    def test_method_names_match_between_layers(self):
        python = (self.ROOT / "work_alarm/service.py").read_text(encoding="utf-8")
        dart = (self.ROOT / "flutter/work_alarm/lib/src/work_alarm_service.dart").read_text(encoding="utf-8")
        kotlin = (self.ANDROID / "kotlin/com/buscalendar/work_alarm/WorkAlarmPlugin.kt").read_text(encoding="utf-8")
        for snake, camel in (("request_calendar_permission", "requestCalendarPermission"),
                             ("open_app_settings", "openAppSettings"),
                             ("read_device_calendar", "readDeviceCalendar"),
                             ("read_work_calendar", "readWorkCalendar"),
                             ("request_calendar_sync", "requestCalendarSync"),
                             ("save_backup_file", "saveBackupFile"),
                             ("count_backup_files", "countBackupFiles"),
                             ("install_update", "installUpdate"), ("set_work_widget", "setWorkWidget"), ("get_update_dir", "getUpdateDir"),
                             ("write_work_calendar", "writeWorkCalendar")):
            self.assertIn(f'"{snake}"', python)
            self.assertIn(f'case "{snake}"', dart)
            self.assertRegex(dart, rf'_invokeNativeMap\(\s*"{camel}"')
            self.assertIn(f'"{camel}" ->', kotlin)


if __name__ == "__main__":
    unittest.main()
