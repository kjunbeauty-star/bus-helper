"""화면 테마 테스트: python -m unittest test_app_theme"""
import re
import unittest
from pathlib import Path

import app_theme
from app_theme import _PALETTE, build_theme, normalize_theme_choice


def luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(first, second):
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class ThemeTests(unittest.TestCase):
    def test_unknown_choice_stays_light(self):
        for value in (None, "", "blue", 3):
            self.assertEqual(normalize_theme_choice(value), "light")
        for value in ("light", "dark", "system"):
            self.assertEqual(normalize_theme_choice(value), value)

    def test_each_name_has_its_own_slot(self):
        roles = [role for role, *_ in _PALETTE.values()]
        self.assertEqual(len(roles), len(set(roles)))
        for name, (role, light, dark) in _PALETTE.items():
            self.assertEqual(getattr(app_theme, name).value.lower(), role.replace("_", ""), name)
            self.assertEqual(getattr(build_theme(False).color_scheme, role), light)
            self.assertEqual(getattr(build_theme(True).color_scheme, role), dark)

    def test_dark_text_is_readable(self):
        dark = {name: values[2] for name, values in _PALETTE.items()}
        for text in ("TEXT", "TEXT_MID", "TEXT_SOFT", "BLUE", "RED", "GREEN", "PURPLE", "AMBER", "TEAL"):
            for back in ("BG", "CARD", "PANEL", "ROW", "TODAY_BG"):
                self.assertGreaterEqual(contrast(dark[text], dark[back]), 4.5, (text, back))
        for text, back in (("EVENT_TEXT", "EVENT_BG"), ("GOOGLE_TEXT", "GOOGLE_BG"), ("TEXT", "SOFT_BG")):
            self.assertGreaterEqual(contrast(dark[text], dark[back]), 4.5, (text, back))
        for back in ("BLUE_BG", "RED_BG", "GREEN_BG"):
            self.assertGreaterEqual(contrast("#FFFFFF", dark[back]), 4.5, back)

    def test_screens_use_names_instead_of_color_numbers(self):
        # 색 번호를 직접 쓰면 어두운 테마에서 안 보인다. 홈 화면 위젯 색만 예외.
        source = Path("main.py").read_text(encoding="utf-8")
        start, end = source.index("WIDGET_STATUS_COLORS = {"), source.index("OFF_STATUSES = {")
        source = source[:start] + source[end:]
        start, end = source.index("    def widget_preview():"), source.index("    async def save_widget_style():")
        source = source[:start] + source[end:]
        found = [line.strip() for line in source.splitlines() if re.search(r'"#[0-9A-Fa-f]{6,8}"|"black"|"grey"', line)]
        self.assertEqual([line for line in found if "WIDGET_STATUS_COLORS.get" not in line], [])


if __name__ == "__main__":
    unittest.main()
