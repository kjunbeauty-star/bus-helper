import ast
import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

import backup_utils as backup
from backup_utils import BackupError, build_backup, normalize_backup_data, parse_backup, summarize
from event_utils import make_event

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 22, 9, 30, tzinfo=KST)


def sample():
    return normalize_backup_data({
        "schedules": {"2026-12-23": {
            "status": "오전", "start_time": "05:10", "order_no": "3", "route_id": "r1",
            "route_number": "76", "start_time_override": True, "service_type": "weekday",
            "departure": "종점", "alarm_mode": "relative", "alarm_offset_minutes": 60, "alarm_time": "",
        }},
        "memos": {"2026-12-23": "병원 14시"},
        "mangeun_targets": {"2026_12": 22},
        "work_pattern": {"name": "격일제", "anchor_date": "2026-12-01", "anchor_index": 1, "history": []},
        "routes": {"default_route_id": "r1", "selected_company": "미추홀", "routes": [
            {"id": "r1", "route_number": "76", "fleet_counts": {"weekday": 20}, "first_trip_times": {}}]},
        "input_data": {"route": "76", "bus_no": "1234"},
        "phonebook": [{"name": "홍길동", "phone": "01012345678"}],
        "emergency": [{"name": "사무실", "phone": ""}],
        "alarm_settings": {"enabled": True, "morning_time": "04:20"},
        "join_date": "2020-05-01",
        "events": [make_event(event_id="e1", title="병원", start="20261223", time="1400",
                              repeat="weekly", alarm=30, exdates=["2026-12-30"])],
        "trip_times": {"76|weekday|오전|3": ["05:50", "08:55", "11:50"]},
    })


def empty():
    return normalize_backup_data({name: kind() for name, kind in backup.SECTION_TYPES.items()})


class BackupFileTests(unittest.TestCase):
    def test_round_trip_keeps_everything(self):
        data, created = parse_backup(build_backup(sample(), NOW, "1.1.5"))
        self.assertEqual(data, sample())
        self.assertEqual(created, NOW)
        self.assertEqual(parse_backup(build_backup(empty(), NOW))[0], empty())

    def test_bad_files_are_rejected(self):
        good = json.loads(build_backup(sample(), NOW))

        def changed(**top):
            return json.dumps({**good, **top}).encode()

        def data_changed(**sections):
            return changed(data={**good["data"], **sections})

        missing = dict(good["data"])
        del missing["memos"]
        cases = {
            "없음": None, "빈 파일": b"", "그림 파일": b"\x89PNG\r\n\xff", "잘린 파일": build_backup(sample(), NOW)[:-40],
            "다른 JSON": b"[]", "다른 형식": changed(format="x"), "버전 이상": changed(version="1"),
            "항목 누락": changed(data=missing), "항목 형식": data_changed(schedules=[]),
            "잘못된 날짜": data_changed(schedules={"내일": {"status": "오전"}}),
            "잘못된 연락처": data_changed(phonebook=[{"name": "홍길동"}]),
            "잘못된 알람": data_changed(alarm_settings={"morning_time": "99:99"}),
            "잘못된 입사일": data_changed(join_date="어제"),
            "잘못된 일정": data_changed(events=[{"id": "x"}]),
        }
        for name, raw in cases.items():
            with self.subTest(name), self.assertRaises(BackupError):
                parse_backup(raw)

    def test_backup_made_before_events_keeps_current_events(self):
        raw = json.loads(build_backup(sample(), NOW))
        raw["version"] = 1
        del raw["data"]["events"], raw["data"]["trip_times"]
        old = json.dumps(raw).encode()
        self.assertEqual(parse_backup(old)[0], {**sample(), "events": [], "trip_times": {}})
        current, trips = sample()["events"], sample()["trip_times"]
        self.assertEqual(parse_backup(old, current, trips)[0], sample())
        self.assertIsNot(parse_backup(old, current)[0]["events"], current)

    def test_backup_made_before_trip_times_keeps_current_ones(self):
        raw = json.loads(build_backup(sample(), NOW))
        raw["version"] = 2
        del raw["data"]["trip_times"]
        self.assertEqual(parse_backup(json.dumps(raw).encode(), [], sample()["trip_times"])[0], sample())

    def test_newer_backup_asks_for_update(self):
        raw = json.loads(build_backup(sample(), NOW))
        raw["version"] = backup.BACKUP_VERSION + 1
        with self.assertRaisesRegex(BackupError, "업데이트"):
            parse_backup(json.dumps(raw).encode())

    def test_summary(self):
        summary = dict(summarize(sample()))
        self.assertEqual(summary["근무 기록"], "1일")
        self.assertEqual(summary["근무 패턴"], "격일제")
        self.assertEqual(dict(summarize(empty()))["근무 패턴"], "없음")


class RestoreFlowTests(unittest.TestCase):
    """main.py의 실제 복원 함수를 저장소만 바꿔 실행한다."""

    def make_scope(self, fail_on_write=None):
        store, writes = {}, []

        class Preferences:
            async def set(self, key, value):
                writes.append(key)
                if fail_on_write == len(writes):
                    raise OSError("disk full")
                store[key] = value

            async def remove(self, key):
                store.pop(key, None)

        async def noop(*args):
            pass

        start = empty()
        scope = dict(
            json=json, datetime=datetime, KST=KST, build_backup=build_backup,
            normalize_backup_data=normalize_backup_data, get_current_app_version=lambda: "1.1.5",
            page=NS(shared_preferences=Preferences()),
            USER_SCHEDULES=start["schedules"], DATE_MEMOS=start["memos"],
            MANGEUN_TARGETS=start["mangeun_targets"], pattern_state=start["work_pattern"],
            routes_state=start["routes"], input_data_state=start["input_data"],
            alarm_settings_state=start["alarm_settings"], PHONEBOOK_LIST=start["phonebook"],
            EMERGENCY_LIST=start["emergency"], EVENT_LIST=start["events"], TRIP_TIMES=start["trip_times"], join_date_state={"value": ""},
            join_date_message=NS(value=""), restore_undo_state={"value": ""},
            reconcile_alarms=noop, rebuild_settings_view=lambda: None, rebuild_interface=lambda: None,
            messages=[],
        )
        scope["show_backup_message"] = lambda title, message: scope["messages"].append(title)
        tree = ast.parse(Path("main.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "").startswith("STORAGE_"):
                exec(compile(ast.Module([node], []), "main.py", "exec"), scope)
        names = {"collect_backup_data", "apply_backup_data", "store_backup_data", "remember_before_change", "run_restore",
                 "save_all_to_client_storage", "save_routes", "save_alarm_settings", "save_events", "save_trip_times"}
        nodes = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
        self.assertEqual(len(nodes), len(names))
        exec(compile(ast.Module(nodes, []), "main.py", "exec"), scope)
        return scope, store

    def test_restore_then_undo(self):
        scope, store = self.make_scope()
        before = scope["collect_backup_data"]()
        asyncio.run(scope["run_restore"](before, sample(), False))
        self.assertEqual(scope["collect_backup_data"](), sample())
        self.assertEqual(json.loads(store["bus_helper_schedules"]), sample()["schedules"])
        self.assertEqual(json.loads(store["bus_helper_routes"]), sample()["routes"])
        self.assertEqual(store["bus_helper_join_date"], "2020-05-01")
        self.assertEqual(json.loads(store["bus_helper_events"]), sample()["events"])
        self.assertEqual(json.loads(store["bus_helper_trip_times"]), sample()["trip_times"])

        undo, _ = parse_backup(store["bus_helper_before_restore"].encode())
        asyncio.run(scope["run_restore"](scope["collect_backup_data"](), undo, True))
        self.assertEqual(scope["collect_backup_data"](), before)
        self.assertNotIn("bus_helper_join_date", store)
        self.assertNotIn("bus_helper_before_restore", store)
        self.assertEqual(scope["messages"], ["복원 완료", "되돌리기 완료"])

    def test_write_failure_keeps_previous_data(self):
        for step in range(1, 14):
            with self.subTest(step=step):
                scope, store = self.make_scope(fail_on_write=step)
                before = scope["collect_backup_data"]()
                asyncio.run(scope["run_restore"](before, sample(), False))
                self.assertEqual(scope["messages"], ["복원 실패"])
                self.assertEqual(scope["collect_backup_data"](), before)
                self.assertEqual(json.loads(store["bus_helper_schedules"]), {})
                self.assertNotIn("bus_helper_join_date", store)



class AutoBackupTests(unittest.TestCase):
    def state(self, **values):
        return backup.normalize_auto_backup(values)

    def test_runs_weekly_but_never_with_empty_schedules(self):
        due = backup.auto_backup_due
        week = (NOW - timedelta(days=7)).isoformat()
        recent = (NOW - timedelta(days=6, hours=23)).isoformat()
        self.assertTrue(due(self.state(), sample(), NOW))
        self.assertTrue(due(self.state(last=week), sample(), NOW))
        self.assertFalse(due(self.state(last=recent), sample(), NOW))
        self.assertTrue(due(self.state(last=recent, failed=True), sample(), NOW))
        self.assertTrue(due(self.state(last=recent), sample(), NOW, kept=0))
        self.assertFalse(due(self.state(last=recent), sample(), NOW, kept=1))
        self.assertFalse(due(self.state(last=recent, enabled=False), sample(), NOW, kept=0))
        self.assertTrue(due(self.state(last=(NOW + timedelta(days=90)).isoformat()), sample(), NOW))
        self.assertFalse(due(self.state(), empty(), NOW))
        self.assertFalse(due(self.state(enabled=False), sample(), NOW))

    def test_broken_state_is_safe(self):
        for value in (None, [], {"last": "x"}, {"last": 3}, {"last": "2026-12-22"}):
            self.assertEqual(backup.normalize_auto_backup(value), {"enabled": True, "last": "", "failed": False})

    def run_once(self, reply, kept=1, **state):
        calls = []

        async def count_backup_files():
            return {"supported": True, "count": kept}

        async def save_backup_file(name, content, keep):
            calls.append((name, content, keep))
            if isinstance(reply, Exception):
                raise reply
            return reply

        async def noop():
            pass
        scope = dict(
            alarm_service=NS(save_backup_file=save_backup_file, count_backup_files=count_backup_files), auto_backup_state=self.state(**state),
            auto_backup_runtime={"busy": False, "supported": True}, datetime=datetime, KST=KST,
            collect_backup_data=sample, build_backup=build_backup, get_current_app_version=lambda: "2.0.0",
            auto_backup_due=backup.auto_backup_due, auto_backup_file_name=backup.auto_backup_file_name,
            AUTO_BACKUP_KEEP=5, store_auto_backup_state=noop, rebuild_settings_view=lambda: None,
            settings_menu_popup_layer=NS(visible=False), page=NS(update=lambda: None),
        )
        tree = ast.parse(Path("main.py").read_text(encoding="utf-8"))
        node = next(n for n in ast.walk(tree) if getattr(n, "name", "") == "run_auto_backup")
        exec(compile(ast.Module([node], []), "main.py", "exec"), scope)
        asyncio.run(scope["run_auto_backup"]())
        asyncio.run(scope["run_auto_backup"]())
        return calls, scope

    def test_saved_file_can_be_restored_and_is_not_repeated(self):
        calls, scope = self.run_once({"supported": True, "kept": 1})
        self.assertEqual(len(calls), 1)
        self.assertEqual(parse_backup(calls[0][1].encode("utf-8"))[0], sample())
        self.assertFalse(scope["auto_backup_state"]["failed"])

    def test_deleted_backup_is_made_again_at_once(self):
        recent = (datetime.now(KST) - timedelta(days=1)).isoformat()
        self.assertEqual(len(self.run_once({"supported": True}, kept=1, last=recent)[0]), 0)
        self.assertGreater(len(self.run_once({"supported": True}, kept=0, last=recent)[0]), 0)

    def test_failure_is_shown_and_retried(self):
        calls, scope = self.run_once(RuntimeError("disk full"))
        self.assertEqual(len(calls), 2)
        self.assertTrue(scope["auto_backup_state"]["failed"])
        self.assertEqual(scope["auto_backup_state"]["last"], "")

    def test_old_android_is_reported_as_unsupported(self):
        calls, scope = self.run_once({"supported": False})
        self.assertEqual(len(calls), 1)
        self.assertFalse(scope["auto_backup_runtime"]["supported"])

    def test_native_side_prunes_only_after_saving_and_logs_no_content(self):
        root = Path("extensions/work_alarm/src/flutter/work_alarm")
        kotlin = (root / "android/src/main/kotlin/com/buscalendar/work_alarm/BackupFileWriter.kt").read_text(encoding="utf-8")
        self.assertLess(kotlin.index("IS_PENDING, 0"), kotlin.index("files.drop(keep)"))
        self.assertIn('"버스캘린더_자동백업_"', kotlin)
        self.assertTrue(backup.auto_backup_file_name(NOW).startswith("버스캘린더_자동백업_"))
        self.assertFalse(backup.backup_file_name(NOW).startswith("버스캘린더_자동백업_"))
        dart = (root / "lib/src/work_alarm_service.dart").read_text(encoding="utf-8")
        self.assertNotIn("$args", dart)


if __name__ == "__main__":
    unittest.main()
