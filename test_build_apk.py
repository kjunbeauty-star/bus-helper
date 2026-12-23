from pathlib import Path
import tempfile
import unittest

from build_apk import COMPANY_WORDS, add_build_number, clear_moved_cache, load_config, prepare_general, publish


class GeneralEditionTests(unittest.TestCase):
    def test_general_source_has_no_company_data_and_is_a_separate_app(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            (target / "build").mkdir()
            (target / "build" / "cache.txt").write_text("x")
            (target / "old.py").write_text("x")
            prepare_general(target)
            self.assertTrue((target / "build" / "cache.txt").exists())
            self.assertFalse((target / "old.py").exists())
            self.assertFalse(list(target.glob("test_*.py")) + list(target.glob("*.xlsx")) + list(target.glob("*.db")))
            self.assertTrue((target / "extensions" / "work_alarm" / "pyproject.toml").exists())
            for path in target.rglob("*"):
                if path.is_file():
                    data = path.read_bytes()
                    self.assertFalse(any(word.encode() in data for word in COMPANY_WORDS), path.name)
            schedule = {}
            exec((target / "route_schedule.py").read_text(encoding="utf-8"), schedule)
            self.assertEqual((schedule["DEPOT_ROUTES"], schedule["ROUTE_SCHEDULES"]), ({}, {}))
            self.assertIsNone(schedule["lookup_schedule"]("76", "weekday", "오전", "1"))
            company, general = load_config(), load_config(target)
            self.assertNotEqual(company["project"]["name"], general["project"]["name"])
            self.assertEqual(company["project"]["version"], general["project"]["version"])
            self.assertEqual(general["tool"]["flet"]["product"], "버스캘린더 공용")


class MovedProjectTests(unittest.TestCase):
    def test_cache_is_cleared_only_when_project_moved(self):
        with tempfile.TemporaryDirectory() as folder:
            build = Path(folder)

            def fill():
                for name in ("flutter", ".hash", "previous_apk", "diagnostics"):
                    (build / name).mkdir(exist_ok=True)
                    (build / name / "file.txt").write_text("x")

            fill()
            self.assertTrue(clear_moved_cache(build, r"C:\새 위치"))
            self.assertFalse((build / "flutter").exists())
            self.assertFalse((build / ".hash").exists())
            self.assertTrue((build / "previous_apk" / "file.txt").exists())
            self.assertTrue((build / "diagnostics" / "file.txt").exists())

            fill()
            self.assertFalse(clear_moved_cache(build, r"C:\새 위치"))
            self.assertTrue((build / "flutter").exists())
            self.assertTrue(clear_moved_cache(build, r"C:\또 다른 위치"))
            self.assertFalse((build / "flutter").exists())

    def test_locked_file_stops_the_build_and_is_retried_next_time(self):
        with tempfile.TemporaryDirectory() as folder:
            build = Path(folder)
            (build / "flutter").mkdir()
            locked = build / "flutter" / "tool.jar"
            locked.write_text("x")
            with locked.open(), self.assertRaises(OSError):
                clear_moved_cache(build, "A")
            self.assertFalse((build / ".project_path").exists())
            self.assertTrue(clear_moved_cache(build, "A"))
            self.assertFalse(locked.exists())

    def test_apk_name_shows_build_number(self):
        with tempfile.TemporaryDirectory() as folder:
            apk = Path(folder) / "Bus_V2.apk"
            apk.write_text("x")
            renamed = add_build_number(apk)
            self.assertEqual(renamed.name, f"Bus_V2_b{load_config()['tool']['flet']['build_number']}.apk")
            self.assertTrue(renamed.exists())
            self.assertFalse(apk.exists())

    def test_new_apk_is_published_even_if_old_one_is_in_use(self):
        with tempfile.TemporaryDirectory() as folder:
            apk_dir, previous, new = Path(folder) / "apk", Path(folder) / "previous", Path(folder) / "b3.apk"
            apk_dir.mkdir()
            for name in ("b1.apk", "b2.apk"):
                (apk_dir / name).write_text(name)
            new.write_text("new")
            with (apk_dir / "b2.apk").open():
                published = publish(new, apk_dir, previous)
            self.assertEqual(published.read_text(), "new")
            self.assertEqual({path.name for path in apk_dir.iterdir()}, {"b2.apk", "b3.apk"})
            self.assertEqual(len(list(previous.glob("b1_*.apk"))), 1)

    def test_flutter_lock_matches_pinned_jni_and_has_no_local_path(self):
        lock = Path("flutter_pubspec.lock").read_text(encoding="utf-8")
        self.assertRegex(lock, r'(?s)  jni:\n.*?version: "1\.0\.3"')
        self.assertRegex(lock, r'(?s)  jni_flutter:\n.*?version: "1\.0\.\d+"')
        self.assertNotIn("Users", lock)


if __name__ == "__main__":
    unittest.main()
