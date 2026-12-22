from pathlib import Path
import tempfile
import unittest

from build_apk import add_build_number, clear_moved_cache, load_config, publish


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
