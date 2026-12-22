from datetime import date
from pathlib import Path
import unittest

from work_export import (
    build_entries, build_entry, change_count, export_window, normalize_export_settings, plan_changes,
    plan_delete_all,
)

FIRST, LAST = date(2026, 11, 1), date(2027, 3, 31)
MORNING = {"status": "오전", "start_time": "05:21", "order_no": "3", "route_number": "76", "memo": "비밀 메모"}


def stored(entry, event_id="1", **changes):
    return {"id": event_id, "title": entry["title"], "description": entry["description"],
            "begin": entry["begin"], "all_day": True, **changes}


class EntryTests(unittest.TestCase):
    def test_work_day_has_first_trip_but_never_the_memo(self):
        entry = build_entry("2026-12-24", MORNING, "송도차고지")
        self.assertEqual(entry["title"], "05:21")
        self.assertTrue(entry["description"].startswith("첫탕 05:21 · 송도차고지 · 76번 노선\n"))
        self.assertNotIn("3번", entry["description"])
        self.assertNotIn("비밀", str(entry))
        self.assertEqual(entry["end"] - entry["begin"], 86_400_000)

    def test_day_off_and_empty_day(self):
        entry = build_entry("2026-12-25", {"status": "휴무", "start_time": "05:21", "order_no": "3"}, "차고지")
        self.assertEqual(entry["title"], "휴무")
        self.assertNotIn("첫탕", entry["description"])
        self.assertIsNone(build_entry("2026-12-26", {"status": ""}))

    def test_name_stays_when_time_alone_is_not_enough(self):
        titles = [build_entry("2026-12-24", info)["title"] for info in (
            {"status": "오후"}, {**MORNING, "status": "대체근무"}, {"status": "연차"})]
        self.assertEqual(titles, ["오후", "대체근무 05:21", "연차"])

    def test_shifts_have_different_colors(self):
        colors = [build_entry("2026-12-24", {**MORNING, "status": status})["color"]
                  for status in ("오전", "오후", "휴무", "연차", "교육")]
        self.assertEqual(colors, ["9", "3", "11", "6", "7"])
        self.assertEqual(build_entry("2026-12-24", {"status": "기타"})["color"], "")

    def test_window_and_settings(self):
        self.assertEqual(export_window(date(2026, 12, 31)), (FIRST, LAST))
        self.assertEqual(export_window(date(2027, 1, 1)), (date(2026, 12, 1), date(2027, 4, 30)))
        self.assertFalse(normalize_export_settings({"enabled": True})["enabled"])
        self.assertTrue(normalize_export_settings({"enabled": True, "calendar_id": "7"})["enabled"])

    def test_build_entries_skips_days_without_work(self):
        entries = build_entries(FIRST, LAST, lambda key: MORNING if key == "2026-12-24" else {}, lambda *a: "")
        self.assertEqual(list(entries), ["2026-12-24"])


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.entry = build_entry("2026-12-24", MORNING, "송도차고지")
        self.entries = {"2026-12-24": self.entry}

    def plan(self, *existing, entries=None):
        return plan_changes(self.entries if entries is None else entries, list(existing), FIRST, LAST)

    def test_insert_then_nothing_to_do(self):
        self.assertEqual(self.plan()["inserts"], [self.entry])
        self.assertEqual(change_count(self.plan(stored(self.entry))), 0)

    def test_reformatted_description_does_not_cause_endless_updates(self):
        event = stored(self.entry, description=self.entry["description"].replace("\n", "<br>"))
        self.assertEqual(change_count(self.plan(event)), 0)

    def test_events_exported_before_colors_get_updated_once(self):
        old = stored(self.entry, description="[버스캘린더:2026-12-24:00000000]")
        self.assertEqual(self.plan(old)["updates"], [{**self.entry, "id": "1"}])

    def test_changed_work_or_edit_in_google_is_restored(self):
        changed = build_entry("2026-12-24", {**MORNING, "start_time": "05:30"}, "송도차고지")
        self.assertEqual(self.plan(stored(self.entry), entries={"2026-12-24": changed})["updates"],
                         [{**changed, "id": "1"}])
        for edit in ({"title": "바꾼 제목"}, {"begin": self.entry["begin"] + 86_400_000}):
            self.assertEqual(self.plan(stored(self.entry, **edit))["updates"], [{**self.entry, "id": "1"}])

    def test_removed_work_and_duplicates_are_deleted(self):
        self.assertEqual(self.plan(stored(self.entry), entries={})["deletes"], ["1"])
        plan = self.plan(stored(self.entry, title="옛 제목"), stored(self.entry, "2"))
        self.assertEqual(plan, {"inserts": [], "updates": [], "deletes": ["1"]})

    def test_events_without_marker_or_outside_window_are_never_touched(self):
        personal = stored(self.entry, "9", description="가족 모임")
        old = stored(build_entry("2026-10-05", MORNING), "8")
        plan = self.plan(personal, old, entries={})
        self.assertEqual(change_count(plan), 0)
        self.assertEqual(plan_delete_all([personal, old])["deletes"], ["8"])


class NativeSafetyTests(unittest.TestCase):
    SOURCE = Path(__file__).parent / (
        "extensions/work_alarm/src/flutter/work_alarm/android/src/main/kotlin/com/buscalendar/work_alarm/WorkCalendarWriter.kt")

    def test_native_side_only_writes_to_the_bus_calendar_and_own_events(self):
        source = self.SOURCE.read_text(encoding="utf-8")
        self.assertIn('CALENDAR_NAME = "버스근무"', source)
        self.assertIn('MARKER = "[버스캘린더:"', source)
        apply = source.split("fun apply(")[1]
        # 캘린더 확인과 앱 일정 확인을 마친 뒤에만 실제로 쓴다.
        self.assertLess(apply.index("requireNotNull(findCalendar())"), apply.index("applyBatch"))
        self.assertLess(apply.index("own.contains(id)"), apply.index("applyBatch"))


if __name__ == "__main__":
    unittest.main()
