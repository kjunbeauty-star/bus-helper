"""앱 색을 한곳에 모은다. 화면에는 색 번호 대신 아래 이름을 쓴다.

이름은 Flet 테마의 색 자리(ColorScheme)라서, 테마가 바뀌면 화면을 다시 그리지 않아도 색이 바뀐다.
"""
import flet as ft

# 이름 = (색 자리, 밝은 테마, 어두운 테마)
_PALETTE = {
    "TEXT": ("on_surface", "#1F2937", "#E6EAF0"),
    "TEXT_MID": ("on_secondary_fixed_variant", "#3E4957", "#C3CBD6"),
    "TEXT_SOFT": ("on_surface_variant", "#6B7280", "#A7B1BE"),
    "TEXT_FAINT": ("on_primary_fixed_variant", "#A3ABB7", "#7A8594"),
    "BG": ("surface", "#FFFFFF", "#12161C"),
    "CARD": ("surface_container_high", "#FFFFFF", "#1E242D"),  # 팝업과 대화상자
    "PANEL": ("surface_container_lowest", "#F8F9FB", "#262D37"),
    "ROW": ("surface_dim", "#F3F5F8", "#29313C"),
    "SOFT_BG": ("surface_container_highest", "#EEF1F5", "#343D49"),  # 취소·닫기 같은 보조 버튼 바탕
    "DISABLED_BG": ("on_tertiary_fixed", "#CBD5E1", "#3A4450"),
    "LINE": ("outline_variant", "#E9ECF1", "#2C343F"),
    "BORDER": ("outline", "#CBD2DB", "#4A5563"),
    "COLUMN_LINE": ("surface_bright", "#F7F8FA", "#181D24"),
    "TODAY_BG": ("primary_fixed", "#F4F7FB", "#1B2736"),
    # *_BG는 흰 글자를 얹는 버튼 바탕이라 어두운 테마에서도 밝아지지 않는다.
    "BLUE": ("primary", "#3F6EA8", "#8DB7E8"),
    "BLUE_BG": ("primary_container", "#3F6EA8", "#3F6EA8"),
    "RED": ("error", "#C2574F", "#F0958D"),
    "RED_BG": ("error_container", "#C2574F", "#B04D46"),
    "GREEN": ("tertiary", "#4F7F5C", "#8CC79A"),
    "GREEN_BG": ("tertiary_container", "#4F7F5C", "#4A7A57"),
    "PURPLE": ("secondary", "#7B5EA7", "#BFA6E8"),
    "AMBER": ("tertiary_fixed", "#A17436", "#DDB273"),
    "AMBER_PANEL": ("tertiary_fixed_dim", "#FBF8F2", "#2B271F"),
    "TEAL": ("secondary_fixed", "#3B857D", "#7CCBC1"),
    "EVENT_TEXT": ("on_primary_fixed", "#96602F", "#EBB98A"),
    "EVENT_BG": ("primary_fixed_dim", "#FBF0E2", "#3B2D1F"),
    "GOOGLE_TEXT": ("on_secondary_fixed", "#41714F", "#9BD0A9"),
    "GOOGLE_BG": ("secondary_fixed_dim", "#E8F3EB", "#20342A"),
}

TEXT, TEXT_MID, TEXT_SOFT, TEXT_FAINT = (
    getattr(ft.Colors, _PALETTE[name][0].upper()) for name in ("TEXT", "TEXT_MID", "TEXT_SOFT", "TEXT_FAINT"))
BG, CARD, PANEL, ROW, SOFT_BG, DISABLED_BG = (
    getattr(ft.Colors, _PALETTE[name][0].upper())
    for name in ("BG", "CARD", "PANEL", "ROW", "SOFT_BG", "DISABLED_BG"))
LINE, BORDER, COLUMN_LINE, TODAY_BG = (
    getattr(ft.Colors, _PALETTE[name][0].upper()) for name in ("LINE", "BORDER", "COLUMN_LINE", "TODAY_BG"))
BLUE, BLUE_BG, RED, RED_BG, GREEN, GREEN_BG, PURPLE, TEAL = (
    getattr(ft.Colors, _PALETTE[name][0].upper())
    for name in ("BLUE", "BLUE_BG", "RED", "RED_BG", "GREEN", "GREEN_BG", "PURPLE", "TEAL"))
AMBER, AMBER_PANEL, EVENT_TEXT, EVENT_BG, GOOGLE_TEXT, GOOGLE_BG = (
    getattr(ft.Colors, _PALETTE[name][0].upper())
    for name in ("AMBER", "AMBER_PANEL", "EVENT_TEXT", "EVENT_BG", "GOOGLE_TEXT", "GOOGLE_BG"))

SCRIM = "#66111827"  # 팝업 뒤를 어둡게 덮는 색. 두 테마가 같다.

THEME_LABELS = {"light": "밝은 테마", "dark": "어두운 테마", "system": "시스템 따라"}


def normalize_theme_choice(value):
    """저장된 값이 없거나 잘못됐으면 전부터 쓰던 밝은 테마로 둔다."""
    return value if value in THEME_LABELS else "light"


def build_theme(dark):
    colors = {role: values[1 if dark else 0] for role, *values in _PALETTE.values()}
    card = colors["surface_container_high"]
    return ft.Theme(
        color_scheme_seed="#3F6EA8",
        color_scheme=ft.ColorScheme(
            **colors, surface_tint=card, surface_container=card, surface_container_low=card,
            on_primary="#12243A" if dark else "#FFFFFF", on_primary_container="#FFFFFF",
        ),
        button_theme=ft.ButtonTheme(style=ft.ButtonStyle(elevation=0)),
        dialog_theme=ft.DialogTheme(bgcolor=card, shape=ft.RoundedRectangleBorder(radius=18)),
        # 시계·배터리 아이콘 색은 테마의 밝기에 맞춰 Flet이 고른다.
        system_overlay_style=ft.SystemOverlayStyle(
            status_bar_color=ft.Colors.TRANSPARENT, system_navigation_bar_color=colors["surface"]),
    )
