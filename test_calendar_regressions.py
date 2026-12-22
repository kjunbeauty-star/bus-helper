"""Execute the actual nested handlers with controlled page/IME events."""
import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

from alarm_logic import build_desired_alarms
from alarm_models import AlarmSettings


SOURCE = ast.parse(Path("main.py").read_text(encoding="utf-8"))
KST = timezone(timedelta(hours=9))


def handler(name, scope):
    node = next(n for n in ast.walk(SOURCE)
                if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), "main.py", "exec"), scope)
    return scope[name]


class CalendarRegressionTests(unittest.TestCase):
    def test_keyboard_animation_does_not_change_saved_calendar_height(self):
        redraws = []
        scope = dict(
            calendar_layout=dict(viewport_height=660, weekday_height=23,
                                 edit_height=660, edit_width=400),
            page=NS(width=400), popup_layer=NS(visible=True), current_tab="달력",
            rebuild_interface=lambda: redraws.append(True),
        )
        update = handler("update_calendar_height", scope)
        for height in (620, 530, 400, 360):
            update(NS(height=height), "viewport_height")
        scope["popup_layer"].visible = False  # Save while IME is still visible.
        for height in (360, 400, 530, 620, 660):
            update(NS(height=height), "viewport_height")
            self.assertEqual(scope["calendar_layout"]["viewport_height"], 660)
        self.assertEqual(redraws, [])
        self.assertIsNone(scope["calendar_layout"]["edit_height"])
        update(NS(height=600), "viewport_height")  # Normal resizing still works.
        self.assertEqual(scope["calendar_layout"]["viewport_height"], 600)
        self.assertEqual(len(redraws), 1)

    def test_rotation_releases_edit_height(self):
        scope = dict(
            calendar_layout=dict(viewport_height=660, weekday_height=23,
                                 edit_height=660, edit_width=400),
            page=NS(width=800), popup_layer=NS(visible=True), current_tab="달력",
            rebuild_interface=lambda: None,
        )
        handler("update_calendar_height", scope)(NS(height=320), "viewport_height")
        self.assertEqual(scope["calendar_layout"]["viewport_height"], 320)
        self.assertIsNone(scope["calendar_layout"]["edit_height"])

    def test_real_save_to_snapshot_two_minutes_before_relative_alarm(self):
        for shift in ("오전", "오후"):
            for offset in (30, 60, 90, 120):
                with self.subTest(shift=shift, offset=offset):
                    work_date = "2026-09-29"
                    first_trip = datetime(2026, 9, 29, 1, 0, tzinfo=KST)
                    expected = first_trip - timedelta(minutes=offset)
                    now = expected - timedelta(minutes=2)
                    tasks = []
                    scope = dict(
                        current={"selected_date": work_date}, USER_SCHEDULES={}, DATE_MEMOS={},
                        page=NS(run_task=lambda *args: tasks.append(args)),
                        save_all_to_client_storage=lambda: None, reconcile_alarms=lambda: None,
                        popup_layer=NS(visible=True), rebuild_interface=lambda: None,
                        memo_field=NS(value="테스트 메모"), pending_status_state={"value": shift},
                        selected_time_state={"hour": 1, "minute": 0},
                        date_alarm_dropdown=NS(value=f"relative_{offset}"),
                        selected_date_route=lambda: {"id": "r1", "route_number": "1"},
                        order_value_state={"value": "3"},
                        date_route_state={"override": False, "departure": "종점"},
                        get_pattern_status=lambda key: None,
                    )
                    handler("select_status_and_save", scope)("저장")
                    getter = handler("get_effective_day_info", scope)
                    alarms = build_desired_alarms(
                        start_date=now.date(), days=2, get_day_info=getter,
                        settings=AlarmSettings(enabled=True), timezone=KST, now=now,
                    )
                    self.assertEqual(len(alarms), 1)
                    entry = alarms[0].to_dict()
                    self.assertEqual(entry["trigger_at"], int(expected.timestamp() * 1000))
                    self.assertEqual(entry["trigger_at"] - int(now.timestamp() * 1000), 120000)
                    self.assertEqual(entry["first_trip"], "01:00")
                    self.assertEqual(entry["memo"], "테스트 메모")
                    self.assertEqual(entry["request_code"], 202609291 if shift == "오전" else 202609292)
                    self.assertTrue(any(args[-1] == "schedule_saved" for args in tasks))
                    self.assertFalse(scope["popup_layer"].visible)


if __name__ == "__main__":
    unittest.main()
