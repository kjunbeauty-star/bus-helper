"""APK에 개발용 파일이 섞여 들어가지 않는지 확인한다."""
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).parent
PACKAGED = {
    "alarm_logic.py", "alarm_models.py", "annual_leave.py", "app_theme.py", "app_update.py", "assets",
    "backup_utils.py", "device_calendar.py", "event_utils.py",
    "data_utils.py", "favicon.png", "holiday_sync.py", "lunar_utils.py", "main.py",
    "pattern_utils.py", "pyproject.toml", "requirements.txt", "route_models.py",
    "route_schedule.py", "widget_utils.py", "work_export.py",
}


class PackageContentsTests(unittest.TestCase):
    def setUp(self):
        with (ROOT / "pyproject.toml").open("rb") as stream:
            self.exclude = set(tomllib.load(stream)["tool"]["flet"]["app"]["exclude"])

    def test_every_top_level_item_is_packaged_or_excluded(self):
        # build 폴더는 flet이 항상 제외한다.
        actual = {item.name for item in ROOT.iterdir()} - {"build"}
        self.assertEqual(actual - PACKAGED - self.exclude, set())

    def test_runtime_files_exist_and_are_not_excluded(self):
        self.assertEqual(PACKAGED & self.exclude, set())
        for name in PACKAGED:
            self.assertTrue((ROOT / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
