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
                        date_alarm_choice=NS(value=f"relative_{offset}"),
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

    def save_day(self, *, saved=None, edited=False, alarm="default", memo="병원 14시"):
        key = "2026-12-25"
        pattern = {"value": "오전"}
        scope = dict(
            current={"selected_date": key}, USER_SCHEDULES=dict(saved or {}), DATE_MEMOS={},
            page=NS(run_task=lambda *args: None, update=lambda: None),
            save_all_to_client_storage=None, reconcile_alarms=None,
            popup_layer=NS(visible=True), rebuild_interface=lambda: None,
            memo_field=NS(value=memo),
            pending_status_state={"value": "오전", "edited": edited},
            selected_time_state={"hour": None, "minute": None},
            date_alarm_choice=NS(value=alarm),
            selected_date_route=lambda: {"id": "r1", "route_number": "76"},
            order_value_state={"value": ""}, date_route_state={"override": False},
            get_pattern_status=lambda _: pattern["value"],
        )
        handler("select_status_and_save", scope)("저장")
        return key, pattern, scope, handler("get_effective_day_info", scope)

    def test_memo_only_save_keeps_following_pattern(self):
        key, pattern, scope, getter = self.save_day()
        self.assertEqual(scope["USER_SCHEDULES"], {})
        self.assertFalse(scope["popup_layer"].visible)
        self.assertEqual(getter(key)["memo"], "병원 14시")  # 알람 화면에도 전달된다.
        pattern["value"] = "휴무"
        self.assertEqual(getter(key)["status"], "휴무")

    def test_explicit_choices_still_pin_the_day(self):
        saved = {"2026-12-25": {"status": "오전"}}
        for options in ({"edited": True}, {"alarm": "off"}, {"saved": saved}):
            with self.subTest(options=options):
                key, pattern, scope, getter = self.save_day(**options)
                pattern["value"] = "휴무"
                self.assertEqual(getter(key)["status"], "오전")
                self.assertIn("alarm_mode", scope["USER_SCHEDULES"][key])

    def test_user_choices_mark_day_as_edited_but_monthly_target_does_not(self):
        control = lambda: NS(content=NS(value="", color=""))
        for field, expected in (("hour", True), ("minute", True), ("order", True), ("mangeun", False)):
            state = {"value": "오전", "edited": False}
            scope = dict(
                pending_status_state=state, selected_time_state={}, order_value_state={},
                date_route_state={}, MANGEUN_TARGETS={}, current={"year": 2026, "month": 12},
                hour_display_box=control(), minute_display_box=control(),
                order_display_box=control(), mangeun_display_box=control(),
                value_picker_popup_layer=NS(), mangeun_popup_layer=NS(),
                page=NS(run_task=lambda *a: None, update=lambda: None),
                save_all_to_client_storage=None, rebuild_interface=lambda: None,
                refresh_date_first_trip=lambda **k: None, update_date_alarm_ui=lambda: None,
                TEXT="on_surface", TEXT_SOFT="on_surface_variant", BLUE="primary", TEXT_FAINT="outline",
            )
            handler("apply_value_selection", scope)(field, "20")
            self.assertEqual(state["edited"], expected, field)


    def test_calendar_is_drawn_without_waiting_for_alarm_module(self):
        # 알람 모듈이 없으면 응답 대기가 10초 걸린다. 그동안 달력이 비어 있으면 안 된다.
        source = Path("main.py").read_text(encoding="utf-8")
        draw = source.index('change_tab("달력"); rebuild_interface()')
        self.assertLess(draw, source.index("page.run_task(sync_alarms_on_start)"))
        self.assertNotIn("await sync_alarms_on_start()", source)
        resumed = source.split("async def handle_app_lifecycle(e):")[1]
        self.assertLess(resumed.index("rebuild_interface()"), resumed.index("await reconcile_alarms("))

    def test_settings_menus_share_one_row_style_in_order(self):
        source = Path("main.py").read_text(encoding="utf-8")
        view = source.split("def rebuild_settings_view():")[1].split("def open_contact_edit_dialog(")[0]
        titles = ["\"근무형태\"", "ROUTE_MENU_TITLE", "알람 설정", "구글 일정", "근무 내보내기", "화면 테마", "홈 화면 위젯", "연차계산", "백업 복원", "업데이트확인", "근무 초기화"]
        positions = [view.index(title) for title in titles]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(view.count("settings_menu_row("), len(titles))
        self.assertNotIn("입사일", view)
        # 뒤로가기를 누르면 메뉴 팝업이 먼저 닫혀야 한다.
        popups = source.split("open_popups = [")[1].split("]")[0]
        self.assertIn("settings_menu_popup_layer", popups)

    def test_neighbor_month_days_are_faded_but_not_counted(self):
        source = Path("main.py").read_text(encoding="utf-8")
        draw = source.split("    def rebuild_interface():")[1]
        self.assertIn("cal.monthdatescalendar(", draw)
        self.assertIn("opacity=1 if cell_date.month == current['month'] else", draw)
        # 근무·휴무 수는 이번 달 날짜만 센다.
        self.assertIn("for d in range(1, days_in_month + 1)]", draw)

    def test_nothing_returns_to_calendar_without_the_router(self):
        source = Path("main.py").read_text(encoding="utf-8")
        code = [line for line in source.splitlines() if not line.strip().startswith("#")]
        self.assertFalse([line for line in code if 'navigate_to("/")' in line])

    def test_settings_menu_accepts_text_summary(self):
        source = Path("main.py").read_text(encoding="utf-8")
        row = source.split("def settings_menu_row(")[1].split("def rebuild_settings_view")[0]
        self.assertIn("if isinstance(summary, str):", row)

    def test_web_never_promises_an_alarm(self):
        source = Path("main.py").read_text(encoding="utf-8")
        line = source.split("def refresh_next_work():")[1].split("def rebuild_interface")[0]
        self.assertIn("AlarmSettings() if page.web else", line)
        self.assertFalse(AlarmSettings().enabled)

    def test_reset_is_in_settings_and_saves_a_copy_first(self):
        source = Path("main.py").read_text(encoding="utf-8")
        guide = source.split("    guide_text = ft.Row([")[1].split("height=28)")[0]
        self.assertNotIn("open_reset_popup", guide)
        reset = source.split("async def do_reset(e):")[1].split("reset_confirm_popup_layer.content")[0]
        self.assertLess(reset.index("await remember_before_change("), reset.index("USER_SCHEDULES.clear()"))
        self.assertLess(reset.index("return"), reset.index("USER_SCHEDULES.clear()"))

    def test_personal_events_are_separate_from_work_records(self):
        source = Path("main.py").read_text(encoding="utf-8")
        # 근무 초기화와 근무 삭제가 개인 일정을 지우면 안 된다.
        reset = source.split("async def do_reset(e):")[1].split("reset_confirm_popup_layer.content")[0]
        work_delete = source.split("def select_status_and_save(action):")[1].split("memo_value =")[0]
        for block in (reset, work_delete):
            self.assertNotIn("EVENT_LIST", block)
        # 뒤로가기는 입력 중이던 일정 창을 날짜 창보다 먼저 처리한다.
        back = source.split("async def on_root_view_confirm_pop(e):")[1]
        self.assertLess(back.index("event_popup_back()"), back.index("open_popups = ["))
        # 일정 알람 안내에서 여는 알람 설정 창은 일정 창보다 위에 있어야 보인다.
        layers = source.split("driver_list_popup_layer,\n                event_popup_layer,")[1]
        self.assertTrue(layers.lstrip().startswith("alarm_settings_popup_layer"))


class TimeFieldTests(unittest.TestCase):
    """시간 칸을 누르고, 치고, 떠날 때의 함수를 그대로 실행한다."""

    def setUp(self):
        names = {"select_all_time", "format_time_input", "show_time_colon"}
        tree = ast.parse(Path("main.py").read_text(encoding="utf-8"))
        nodes = [node for node in tree.body if getattr(node, "name", "") in names]
        self.assertEqual(len(nodes), len(names))
        self.scope = {"ft": NS(TextSelection=lambda base_offset, extent_offset: (base_offset, extent_offset))}
        exec(compile(ast.Module(nodes, []), "main.py", "exec"), self.scope)

    def run_on(self, name, value):
        control = NS(value=value, selection=None, update=lambda: None)
        self.scope[name](NS(control=control))
        return control.value, control.selection

    def test_tap_type_and_leave(self):
        self.assertEqual(self.run_on("select_all_time", "05:30"), ("0530", (0, 4)))
        self.assertEqual(self.run_on("select_all_time", ""), ("", None))
        self.assertEqual(self.run_on("format_time_input", "051"), ("051", None))
        self.assertEqual(self.run_on("format_time_input", "0510"), ("05:10", (5, 5)))
        self.assertEqual(self.run_on("format_time_input", "05:1"), ("051", None))
        self.assertEqual(self.run_on("show_time_colon", "0530")[0], "05:30")
        self.assertEqual(self.run_on("show_time_colon", "05")[0], "05")

if __name__ == "__main__":
    unittest.main()
