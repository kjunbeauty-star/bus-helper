# ==========================================
# [앱 이름: 버스캘린더]
# 버전은 pyproject.toml의 version 한 곳에서만 관리
# ==========================================

import os
import calendar
import asyncio
import unicodedata
from datetime import date, datetime, timedelta, timezone
import flet as ft
import flet.canvas as cv
import json
from annual_leave import calculate_annual_leave, calculate_pay_grade, parse_join_date
from app_update import check_for_update, get_current_app_version
from backup_utils import (
    AUTO_BACKUP_KEEP,
    BackupError,
    auto_backup_due,
    auto_backup_file_name,
    backup_file_name,
    build_backup,
    normalize_auto_backup,
    normalize_backup_data,
    parse_backup,
    summarize,
)

from route_models import (
    DAY_TYPES, day_type_for_date, default_route, empty_times, find_route,
    find_route_by_number, first_trip_time, fleet_count, normalize_routes_state,
    valid_time,
)
from route_schedule import (
    APP_NAME, APP_NOTICE, DEPOT_ROUTES, SERVICE_SATURDAY, SERVICE_SUNDAY_HOLIDAY, SERVICE_WEEKDAY,
    company_fleet_count, default_service_for_day_type, lookup_schedule, lookup_trips, refresh_company_times,
    service_for_date,
)

from event_utils import (
    ALARM_LABELS, NO_ALARM, REPEAT_LABELS, delete_occurrence, describe_event, edit_event,
    calendar_lines, events_on, make_event, normalize_events,
    without_work_duplicates,
)
from device_calendar import (
    describe_device_event, index_events, is_selected, month_window, normalize_calendars,
    normalize_settings, query_range,
)
from work_export import (
    CALENDAR_NAME, build_entries, change_count, export_window, normalize_export_settings,
    plan_changes, plan_delete_all,
)
from alarm_logic import add_event_alarms, add_trip_alarms, build_desired_alarms, is_expired_date_alarm, next_work_line
from alarm_models import AlarmSettings, SCHEMA_VERSION

try:
    from work_alarm import FixedTextScale, WorkAlarmService
except ImportError:
    WorkAlarmService = FixedTextScale = None

from app_theme import (
    AMBER, BG, BLUE, BLUE_BG, BORDER, CARD, COLUMN_LINE, DISABLED_BG, EVENT_BG, EVENT_TEXT, GOOGLE_BG,
    GOOGLE_TEXT, GREEN, GREEN_BG, LINE, PANEL, PURPLE, RED, RED_BG, ROW, SCRIM, SOFT_BG, TEAL, TEXT, TEXT_FAINT,
    TEXT_MID, TEXT_SOFT, THEME_LABELS, TODAY_BG, build_theme, normalize_theme_choice,
)
from widget_utils import build_widget_data, normalize_widget_style, widget_light_text
from data_utils import split_line_heights, format_phone, normalize_contacts, normalize_input_data, normalize_schedules
from lunar_utils import get_lunar_marker
from holiday_sync import download_holidays, should_check_holidays
from pattern_utils import (
    ALL_MONTHS,
    add_pattern_segment,
    get_pattern_segment,
    get_repeating_pattern_status,
    normalize_pattern_state,
)


def fit_text_size(text, available_width, default_size, min_size, step=0.5, bold=False):
    """Keep the default size unless text exceeds its actual available width."""
    if not text or not available_width or available_width <= 0:
        return default_size
    width_units = 0.0
    for char in str(text):
        if char.isspace():
            width_units += 0.34
        elif unicodedata.east_asian_width(char) in ("W", "F"):
            width_units += 1.0
        elif char.isdigit():
            width_units += 0.58
        elif char.isupper():
            width_units += 0.68
        elif char.islower():
            width_units += 0.55
        else:
            width_units += 0.5
    weight_factor = 1.04 if bold else 1.0
    size = float(default_size)
    while size > min_size and width_units * size * weight_factor > available_width:
        size = max(float(min_size), size - step)
    return size

try:
    import holidays as holidays_lib
except ImportError:
    holidays_lib = None

# 한국 표준시(KST) 및 데이터베이스/저장소 키 설정
KST = timezone(timedelta(hours=9))
STORAGE_SCHEDULES_KEY = "bus_helper_schedules"
STORAGE_MANGEUN_KEY = "bus_helper_mangeun_targets"
STORAGE_INPUT_DATA_KEY = "bus_helper_input_data"
STORAGE_PHONEBOOK_KEY = "bus_helper_phonebook"
STORAGE_EMERGENCY_KEY = "bus_helper_emergency"
STORAGE_PATTERN_KEY = "bus_helper_work_pattern"
STORAGE_MEMO_KEY = "bus_helper_date_memos"
STORAGE_ALARM_SETTINGS_KEY = "bus_helper_alarm_settings"
STORAGE_HOLIDAYS_KEY = "bus_helper_online_holidays"
STORAGE_HOLIDAY_CHECK_MONTH_KEY = "bus_helper_holiday_check_month"
STORAGE_ROUTES_KEY = "bus_helper_routes"
STORAGE_JOIN_DATE_KEY = "bus_helper_join_date"
STORAGE_EVENTS_KEY = "bus_helper_events"
STORAGE_DEVICE_CALENDAR_KEY = "bus_helper_device_calendar"
STORAGE_WORK_EXPORT_KEY = "bus_helper_work_export"
STORAGE_RESTORE_UNDO_KEY = "bus_helper_before_restore"
STORAGE_AUTO_BACKUP_KEY = "bus_helper_auto_backup"
STORAGE_WIDGET_STYLE_KEY = "bus_helper_widget_style"
STORAGE_THEME_KEY = "bus_helper_theme"
HOLIDAY_UPDATE_URL = os.environ.get(
    "HOLIDAY_UPDATE_URL", "https://bus-helper.onrender.com/api/holidays"
)

# 🔁 반복 근무 패턴 정의 (버스종사자 근무 유형별 순환 사이클)
WORK_PATTERNS = {
    "4일오전 4일오후": ["오전", "오전", "오전", "오전", "휴무", "오후", "오후", "오후", "오후", "휴무"],
    "5일오전 5일오후": ["오전", "오전", "오전", "오전", "오전", "휴무", "오후", "오후", "오후", "오후", "오후", "휴무"],
    # 요일 판정 보조 로직에 의존하지 않아도 월~금 근무, 토~일 휴무가
    # 그대로 유지되도록 1주 단위 패턴으로 저장한다.
    "평일근무": ["근무", "근무", "근무", "근무", "근무", "휴무", "휴무"],
    "격일제": ["근무", "휴무"],
    "복격일": ["근무", "근무", "휴무"],
}

# 🇰🇷 대한민국 법정공휴일 데이터 (인터넷 연결 없이도 앱 안에 내장되어 표시됨, 2025~2027년)
# 음력 기반 명절(설날/추석/부처님오신날)과 대체공휴일은 매년 날짜가 달라 몇 년 치를 직접 넣어두었음.
# 참고: 노동절(5/1)은 관공서 공휴일은 아니지만 버스회사 등 민간사업장에는 실질적으로 적용되어 포함함.
HOLIDAYS = {
    "2025-01-01": "신정", "2025-01-27": "임시공휴일", "2025-01-28": "설연휴", "2025-01-29": "설날", "2025-01-30": "설연휴",
    "2025-03-01": "삼일절", "2025-03-03": "대체휴", "2025-05-01": "노동절", "2025-05-05": "어린이날/부처님",
    "2025-06-03": "대선", "2025-06-06": "현충일", "2025-08-15": "광복절", "2025-10-03": "개천절",
    "2025-10-05": "추석연휴", "2025-10-06": "추석", "2025-10-07": "추석연휴", "2025-10-08": "대체휴",
    "2025-10-09": "한글날", "2025-12-25": "성탄절",
    "2026-01-01": "신정", "2026-02-16": "설연휴", "2026-02-17": "설날", "2026-02-18": "설연휴",
    "2026-03-01": "삼일절", "2026-03-02": "대체휴", "2026-05-01": "노동절", "2026-05-05": "어린이날",
    "2026-05-24": "부처님", "2026-05-25": "대체휴", "2026-06-03": "지방선거", "2026-06-06": "현충일",
    "2026-07-17": "제헌절", "2026-08-15": "광복절", "2026-08-17": "대체휴", "2026-09-24": "추석연휴",
    "2026-09-25": "추석", "2026-09-26": "추석연휴", "2026-10-03": "개천절", "2026-10-05": "대체휴",
    "2026-10-09": "한글날", "2026-12-25": "성탄절",
    "2027-01-01": "신정", "2027-02-06": "설연휴", "2027-02-07": "설날", "2027-02-08": "설연휴", "2027-02-09": "대체휴",
    "2027-03-01": "삼일절", "2027-05-01": "노동절", "2027-05-05": "어린이날", "2027-05-13": "부처님",
    "2027-06-06": "현충일", "2027-07-17": "제헌절", "2027-08-15": "광복절", "2027-08-16": "대체휴",
    "2027-09-14": "추석연휴", "2027-09-15": "추석", "2027-09-16": "추석연휴", "2027-10-03": "개천절",
    "2027-10-04": "대체휴", "2027-10-09": "한글날", "2027-10-11": "대체휴", "2027-12-25": "성탄절", "2027-12-27": "대체휴",
}

_HOLIDAY_YEAR_CACHE = {}
ONLINE_HOLIDAYS = {}


def get_holiday_name(date_key):
    """Return a Korean holiday name, including years outside the bundled table."""
    if date_key in ONLINE_HOLIDAYS:
        return ONLINE_HOLIDAYS[date_key]
    if date_key in HOLIDAYS:
        return HOLIDAYS[date_key]
    try:
        year = int(date_key[:4])
        datetime.strptime(date_key, "%Y-%m-%d")
    except (TypeError, ValueError):
        return None
    if holidays_lib is not None:
        try:
            year_holidays = _HOLIDAY_YEAR_CACHE.get(year)
            if year_holidays is None:
                # APK 빌드에서 번역 리소스가 제외될 수 있으므로 language를 강제하지 않는다.
                year_holidays = holidays_lib.country_holidays("KR", years=[year], observed=True)
                _HOLIDAY_YEAR_CACHE[year] = year_holidays
            name = year_holidays.get(date_key)
            if name:
                return str(name)
        except Exception as exc:
            # 선택적 라이브러리나 패키지 리소스에 문제가 있어도 달력 전체가 중단되면 안 된다.
            print(f"[WARN] holiday lookup failed for {year}: {exc}", flush=True)
    # The app remains useful if the optional holiday package is unavailable.
    return {
        f"{year}-01-01": "신정",
        f"{year}-03-01": "삼일절",
        f"{year}-05-05": "어린이날",
        f"{year}-06-06": "현충일",
        f"{year}-08-15": "광복절",
        f"{year}-10-03": "개천절",
        f"{year}-10-09": "한글날",
        f"{year}-12-25": "성탄절",
    }.get(date_key)

# 범용 버전: 회사 노선표가 없어 노선과 첫탕을 사용자가 직접 넣는다.
IS_GENERAL = not DEPOT_ROUTES
ROUTE_MENU_TITLE = "내 시간표" if IS_GENERAL else "노선지정"
MAX_FREE_ORDER = 30
DAY_LABELS = {"weekday": "평일", "saturday": "토요일", "sunday": "일요일·공휴일"}

# 🎨 근무상태별 색상 및 근무/휴무 분류 (근무변경 메뉴에서 고를 수 있는 항목들 포함)
STATUS_COLORS = {
    "오전": BLUE, "오후": PURPLE, "전일": GREEN, "근무": GREEN,
    "휴무": RED, "월차": AMBER, "연차": AMBER, "휴가": AMBER, "병가": AMBER,
    "교육": TEAL, "조퇴": TEAL, "대체근무": TEAL,
}
# 홈 화면 위젯은 앱의 테마 색을 읽을 수 없어 색 번호로 넘긴다. 밝기는 위젯이 배경에 맞춘다.
WIDGET_STATUS_COLORS = {
    "오전": "#3F6EA8", "오후": "#7B5EA7", "전일": "#4F7F5C", "근무": "#4F7F5C",
    "휴무": "#C2574F", "월차": "#A17436", "연차": "#A17436", "휴가": "#A17436", "병가": "#A17436",
    "교육": "#3B857D", "조퇴": "#3B857D", "대체근무": "#3B857D",
}
OFF_STATUSES = {"휴무", "월차", "연차", "휴가", "병가"}
WORK_STATUSES = {"오전", "오후", "전일", "근무", "교육", "조퇴", "대체근무"}

POPUP_HEIGHT, SHEET_ROW_HEIGHT = 418, 36  # 날짜 창의 높이와 창 안 한 줄의 높이
SOFT_BUTTON = SOFT_BG  # 취소·닫기 같은 보조 버튼 바탕

def flat_button(*args, **kwargs):
    """그림자 없는 납작한 버튼. 앱의 모든 버튼이 이 모양을 쓴다."""
    kwargs.setdefault("elevation", 0)
    return ft.ElevatedButton(*args, **kwargs)

def sheet_row(title, *controls, **kwargs):
    """날짜 창과 알람 설정 창의 한 줄. 이름은 왼쪽 끝, 값은 오른쪽 끝에 맞추고 아래에 옅은 선을 긋는다."""
    name = ft.Text(title, size=13, color=TEXT_SOFT, no_wrap=True) if isinstance(title, str) else title
    return ft.Container(
        content=ft.Row([name, *controls], alignment="spaceBetween", vertical_alignment="center", spacing=8),
        height=SHEET_ROW_HEIGHT, padding=ft.Padding.symmetric(horizontal=8),
        border=ft.Border(bottom=ft.BorderSide(1, LINE)), **kwargs,
    )

def sheet_link(text, on_click, **kwargs):
    """줄 오른쪽 끝에서 눌러 바꾸는 파란 글자."""
    return ft.Container(
        content=ft.Text(text, size=13, weight="w500", color=BLUE, no_wrap=True),
        height=SHEET_ROW_HEIGHT, alignment=ft.Alignment.CENTER_RIGHT, on_click=on_click, **kwargs,
    )

def status_color(s):
    return STATUS_COLORS.get(s, TEXT_MID)

def widget_status_color(s):
    return WIDGET_STATUS_COLORS.get(s, "#3E4957")

async def main(page: ft.Page):
    global ONLINE_HOLIDAYS
    page.title = APP_NAME
    saved_theme = await page.shared_preferences.get(STORAGE_THEME_KEY)
    theme_state = {"value": normalize_theme_choice(saved_theme)}
    page.theme, page.dark_theme = build_theme(dark=False), build_theme(dark=True)
    page.theme_mode = ft.ThemeMode(theme_state["value"])
    page.bgcolor = BG

    # 외부 앱(전화 다이얼러 등)을 여는 Flet 서비스
    # Service는 화면 레이어(overlay)가 아니라 page.services에 등록해야 한다.
    url_launcher = ft.UrlLauncher()
    page.services.append(url_launcher)
    file_picker = ft.FilePicker()
    page.services.append(file_picker)

    # 안드로이드 네이티브 앱에서만 상태바(시간/배터리/신호) 침범 방지용 상단 여백 추가
    # 웹(Render) 배포는 브라우저가 자체적으로 상태바를 처리하므로 영향 없어야 함
    is_native_android = (page.platform == ft.PagePlatform.ANDROID) and not page.web
    alarm_service = WorkAlarmService() if is_native_android and WorkAlarmService else None
    if alarm_service:
        page.services.append(alarm_service)
    top_inset = 30 if is_native_android else 4  # 30은 시작값 — 실기기 테스트하며 조정
    print(f"[DEBUG] platform={page.platform}, web={page.web}, is_native_android={is_native_android}, top_inset={top_inset}", flush=True)
    page.padding = ft.Padding.only(left=4, right=4, top=top_inset, bottom=0)

    # 긴급연락처 화면을 담을 메인 기둥 레이아웃
    setting_column = ft.Column(spacing=2, visible=False)

    # 메모리 상의 긴급연락처 리스트 변수
    EMERGENCY_LIST = []

    # 스마트폰 내부 저장소(Shared Preferences)에서 기존 데이터 불러오기
    # 🛡️ 예전 버전들을 거치며 저장된 값이 혹시 깨진 형태(dict가 아닌 문자열 등)로 남아있어도
    # 앱이 죽지 않고 조용히 기본값으로 초기화되도록 안전하게 불러오는 헬퍼
    def safe_json_load(raw, expected_type, default):
        try:
            val = json.loads(raw) if raw else default
        except Exception:
            return default
        return val if isinstance(val, expected_type) else default

    saved_schedules = await page.shared_preferences.get(STORAGE_SCHEDULES_KEY)
    saved_targets = await page.shared_preferences.get(STORAGE_MANGEUN_KEY)
    saved_input_data = await page.shared_preferences.get(STORAGE_INPUT_DATA_KEY)
    saved_phonebook = await page.shared_preferences.get(STORAGE_PHONEBOOK_KEY)
    saved_routes = await page.shared_preferences.get(STORAGE_ROUTES_KEY)

    saved_emergency = await page.shared_preferences.get(STORAGE_EMERGENCY_KEY)
    EMERGENCY_LIST = safe_json_load(saved_emergency, list, [])

    saved_pattern = await page.shared_preferences.get(STORAGE_PATTERN_KEY)
    # pattern_state: name(패턴명) / anchor_date(기준일 YYYY-MM-DD) / anchor_index(그날이 패턴의 몇 번째인지)
    pattern_state = normalize_pattern_state(
        safe_json_load(saved_pattern, dict, {"name": None, "anchor_date": None, "anchor_index": 0}))

    saved_memos = await page.shared_preferences.get(STORAGE_MEMO_KEY)
    DATE_MEMOS = safe_json_load(saved_memos, dict, {})
    EVENT_LIST = normalize_events(
        safe_json_load(await page.shared_preferences.get(STORAGE_EVENTS_KEY), list, []))
    device_calendar_settings = normalize_settings(
        safe_json_load(await page.shared_preferences.get(STORAGE_DEVICE_CALENDAR_KEY), dict, {}))
    # 구글 일정은 휴대폰 캘린더에서 그때그때 읽고 앱에 저장하지 않는다.
    device_calendar_state = {
        "window": None, "raw": [], "calendars": [], "days": {}, "granted": None, "message": "", "request": 0,
    }
    work_export_settings = normalize_export_settings(
        safe_json_load(await page.shared_preferences.get(STORAGE_WORK_EXPORT_KEY), dict, {}))
    # view: 설정 메뉴에서 보여줄 화면(""=기본, "confirm"=처음 내보내기 확인, "delete"=지우기 확인)
    work_export_state = {
        "view": "", "message": "", "error": False, "calendar": None, "count": 0, "waiting": 0,
        "synced_at": "", "running": False, "again": None, "preparing": False,
    }
    saved_alarm_settings = await page.shared_preferences.get(STORAGE_ALARM_SETTINGS_KEY)
    saved_online_holidays = await page.shared_preferences.get(STORAGE_HOLIDAYS_KEY)
    saved_holiday_check_month = await page.shared_preferences.get(
        STORAGE_HOLIDAY_CHECK_MONTH_KEY
    )
    saved_join_date = await page.shared_preferences.get(STORAGE_JOIN_DATE_KEY)
    try:
        join_date_state = {"value": parse_join_date(saved_join_date).isoformat()}
    except ValueError:
        join_date_state = {"value": ""}
    ONLINE_HOLIDAYS = safe_json_load(saved_online_holidays, dict, {})
    restore_undo_state = {"value": await page.shared_preferences.get(STORAGE_RESTORE_UNDO_KEY) or ""}
    auto_backup_state = normalize_auto_backup(
        safe_json_load(await page.shared_preferences.get(STORAGE_AUTO_BACKUP_KEY), dict, {})
    )
    widget_style_state = normalize_widget_style(
        safe_json_load(await page.shared_preferences.get(STORAGE_WIDGET_STYLE_KEY), dict, {}))
    auto_backup_runtime = {"busy": False, "supported": is_native_android}
    alarm_settings_state = AlarmSettings.from_dict(
        safe_json_load(saved_alarm_settings, dict, {})
    ).to_dict()
    alarm_runtime_state = {
        "notifications_granted": False,
        "exact_alarm_granted": False,
        "full_screen_granted": False,
        "last_sync_at": 0,
        "reserved_count": 0,
        "current_alarm_id": None,
        "message": "Android APK에서만 사용할 수 있습니다." if not is_native_android else "확인 중",
    }

    USER_SCHEDULES = normalize_schedules(safe_json_load(saved_schedules, dict, {}))
    refresh_company_times(USER_SCHEDULES, datetime.now(KST).strftime("%Y-%m-%d"))
    routes_state = normalize_routes_state(safe_json_load(saved_routes, dict, {}))
    if routes_state.get("selected_company") not in DEPOT_ROUTES:
        companies = {
            company
            for route in routes_state["routes"]
            for company, route_numbers in DEPOT_ROUTES.items()
            if str(route.get("route_number", "")).strip() in route_numbers
        }
        routes_state["selected_company"] = next(iter(companies)) if len(companies) == 1 else ""
    MANGEUN_TARGETS = safe_json_load(saved_targets, dict, {})
    PHONEBOOK_LIST = normalize_contacts(safe_json_load(saved_phonebook, list, []))
    EMERGENCY_LIST = normalize_contacts(EMERGENCY_LIST)

    # 운행정보(내차/앞차/뒷차) 초기값 세팅
    _loaded_input_data = safe_json_load(saved_input_data, dict, None)
    input_data_state = normalize_input_data(_loaded_input_data)

    # 데이터 변경 시 스마트폰 저장소에 즉시 통합 저장하는 함수
    # (shared_preferences는 비동기 API라서 함수 자체는 async로 두고,
    #  호출하는 쪽에서는 page.run_task(save_all_to_client_storage)로 실행해서
    #  기존의 수많은 버튼 클릭 함수들을 전부 async로 바꾸지 않아도 되게 함)
    async def save_all_to_client_storage():
        await page.shared_preferences.set(STORAGE_SCHEDULES_KEY, json.dumps(USER_SCHEDULES, ensure_ascii=False))
        await page.shared_preferences.set(STORAGE_MANGEUN_KEY, json.dumps(MANGEUN_TARGETS, ensure_ascii=False))
        await page.shared_preferences.set(STORAGE_INPUT_DATA_KEY, json.dumps(input_data_state, ensure_ascii=False))
        await page.shared_preferences.set(STORAGE_PHONEBOOK_KEY, json.dumps(PHONEBOOK_LIST, ensure_ascii=False))
        await page.shared_preferences.set(STORAGE_EMERGENCY_KEY, json.dumps(EMERGENCY_LIST, ensure_ascii=False))
        await page.shared_preferences.set(STORAGE_PATTERN_KEY, json.dumps(pattern_state, ensure_ascii=False))
        await page.shared_preferences.set(STORAGE_MEMO_KEY, json.dumps(DATE_MEMOS, ensure_ascii=False))

    async def save_events():
        await page.shared_preferences.set(STORAGE_EVENTS_KEY, json.dumps(EVENT_LIST, ensure_ascii=False))

    async def save_device_calendar_settings():
        await page.shared_preferences.set(
            STORAGE_DEVICE_CALENDAR_KEY, json.dumps(device_calendar_settings, ensure_ascii=False))

    def entries_on(day):
        """그날의 개인 일정과 구글 일정을 종일, 이른 시간 순으로 돌려준다."""
        return sorted(
            events_on(EVENT_LIST, day) + device_calendar_state["days"].get(day.isoformat(), []),
            key=lambda event: (event["time"], event["title"]),
        )

    async def save_routes():
        await page.shared_preferences.set(STORAGE_ROUTES_KEY, json.dumps(routes_state, ensure_ascii=False))

    def sync_input_route_from_default():
        active_route = default_route(routes_state)
        if active_route is None:
            return False
        route_number = str(active_route.get("route_number", "") or "").strip() or "미입력"
        if input_data_state.get("route") == route_number:
            return False
        input_data_state["route"] = route_number
        return True

    if sync_input_route_from_default():
        await save_all_to_client_storage()

    async def save_alarm_settings():
        await page.shared_preferences.set(
            STORAGE_ALARM_SETTINGS_KEY,
            json.dumps(alarm_settings_state, ensure_ascii=False),
        )


    # 앱 켜질 때 오늘 날짜 및 시간 제어용 초기값 설정
    now_kst = datetime.now(KST)
    current = {"year": now_kst.year, "month": now_kst.month, "selected_date": f"{now_kst.year}-{now_kst.month:02d}-{now_kst.day:02d}"}
    selected_time_state = {"hour": None, "minute": None}

    current_tab = "달력"

    async def sync_online_holidays():
        nonlocal saved_holiday_check_month
        check_time = datetime.now(KST)
        if not should_check_holidays(saved_holiday_check_month, check_time):
            return
        try:
            downloaded = await asyncio.to_thread(download_holidays, HOLIDAY_UPDATE_URL, [check_time.year, check_time.year + 1])
            if downloaded:
                ONLINE_HOLIDAYS.update(downloaded)
                saved_holiday_check_month = check_time.strftime("%Y-%m")
                await page.shared_preferences.set(STORAGE_HOLIDAYS_KEY, json.dumps(ONLINE_HOLIDAYS, ensure_ascii=False))
                await page.shared_preferences.set(STORAGE_HOLIDAY_CHECK_MONTH_KEY, saved_holiday_check_month)
                print(f"[HolidaySync] updated={len(downloaded)} month={saved_holiday_check_month}", flush=True)
                rebuild_interface()
        except Exception as exc:
            print(f"[HolidaySync] skipped: {exc}", flush=True)

    # 📱 팝업 카드를 "교대자다3"처럼 화면 좌우 꽉 채운 시트 형태로 만드는 공용 헬퍼
    # inner_content: 카드 안에 들어갈 ft.Column 등 / top: 화면 상단에서부터의 여백(px)
    def make_full_width_sheet(inner_content, top=60, bottom=None):
        # bottom이 지정되면 top 대신 화면 하단 기준으로 배치 (엄지손가락이 닿기 편한 위치)
        position_kwargs = {"bottom": bottom} if bottom is not None else {"top": top}
        card = ft.Container(content=inner_content, bgcolor=CARD, padding=16, border_radius=16, left=0, right=0, **position_kwargs)
        return ft.Stack([card], expand=True)

    # 메인 상단 텍스트 레이블 선언
    month_title = ft.Text("", size=18, weight="w600", text_align="center")
    stats_text = ft.Text("", size=13, weight="w500", color=TEXT)
    morning_count_text = ft.Text("", size=11, weight="normal", color=TEXT)
    afternoon_count_text = ft.Text("", size=11, weight="normal", color=TEXT)
    mangeun_text = ft.Text("", size=13, weight="w500", color=TEXT)
    mangeun_value_text = ft.Text("", size=13, weight="w500", color=TEXT)
    annual_used_text = ft.Text("", size=13, weight="w500", color=TEXT)
    annual_remaining_text = ft.Text("", size=13, weight="w500", color=TEXT)
    join_date_text = ft.Text(
        "", size=9.5, weight="w500", color=TEXT,
        no_wrap=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
    )

    calendar_grid = ft.Column(spacing=0)
    calendar_layout = {
        "viewport_height": None, "weekday_height": 23,
        "edit_height": None, "edit_width": None,
    }

    def update_calendar_height(e, key):
        if key == "viewport_height" and calendar_layout["edit_height"] is not None:
            # IME가 열리고 닫히는 동안 보고되는 중간 높이를 달력 높이로 저장하지 않는다.
            # 저장 직후 팝업이 숨겨져도 키보드 닫힘 애니메이션은 아직 진행 중이다.
            if page.width == calendar_layout["edit_width"]:
                if popup_layer.visible or e.height < calendar_layout["edit_height"] - 0.5:
                    return
            calendar_layout["edit_height"] = None
            calendar_layout["edit_width"] = None
        if e.height <= 0 or abs((calendar_layout[key] or 0) - e.height) < 0.5:
            return
        calendar_layout[key] = e.height
        if current_tab == "달력":
            rebuild_interface()

    input_zone_container = ft.Column(spacing=2, visible=False)
    settings_zone_container = ft.Column(spacing=2, visible=False)

    phonebook_items_column = ft.Column(spacing=2)

    # [화면 구역] 📞 전화번호부 관리 페이지 레이아웃
    phonebook_zone_container = ft.Container(
        content=ft.Column([
            ft.Row([ft.Text("기사 연락처", size=16, weight="w600", color=TEXT)]),
            ft.Divider(height=1),
            ft.Row([
                pb_name := ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="이름/직책", label_style=ft.TextStyle(size=11), width=100, height=38, text_size=13, content_padding=8),
                pb_phone := ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="전화번호(숫자만)", label_style=ft.TextStyle(size=11), expand=True, height=38, text_size=13, content_padding=8, keyboard_type=ft.KeyboardType.PHONE),
                flat_button(content=ft.Text("추가", size=12, weight="w500", color="white"), bgcolor=BLUE_BG, width=60, height=38, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4), padding=0), on_click=lambda e: add_phonebook_item())
            ], spacing=4),
            ft.Column(
                [
                    ft.Divider(height=1, color=LINE),
                    phonebook_items_column,
                ],
                spacing=2,
            )
        ]),
        padding=ft.Padding.symmetric(horizontal=4, vertical=8), visible=False
    )

    # 📇 전화번호부는 이제 하단 '연락처' 탭 안에 통합되어 있음 (별도 큰 버튼 제거됨)

    # [하단 탭 메뉴 버튼] 기사님 디자인 피드백 반영 (텍스트 이모지 장착 및 한여름의 패딩 제거 버전)
    NAV_BUTTON_HEIGHT = 44  # 아이콘과 글자가 들어가는 만큼만 써서 달력에 높이를 더 준다.

    def nav_button(icon, label, tab, on_click):
        return ft.Container(
            content=ft.Column([
                ft.Icon(icon, size=20), ft.Text(label, size=12, weight="w500", no_wrap=True),
            ], spacing=0, tight=True, horizontal_alignment="center", alignment="center"),
            data=tab, expand=1, height=NAV_BUTTON_HEIGHT, border_radius=8, alignment=ft.Alignment.CENTER, on_click=on_click,
        )

    def open_calendar_tab(e=None):
        # 달력을 보고 있을 때 누르면 이번 달로 돌아온다.
        go_today_month(e) if current_tab == "달력" else page.go("/")

    nav_buttons = [
        nav_button(ft.Icons.CALENDAR_MONTH, "달력", "달력", open_calendar_tab),
        nav_button(ft.Icons.BAR_CHART, "근무현황", "근무현황", lambda e: navigate_to("/status")),
        nav_button(ft.Icons.CONTACT_PHONE, "연락처", "긴급연락처", lambda e: navigate_to("/emergency")),
        nav_button(ft.Icons.SETTINGS, "설정", "설정", lambda e: navigate_to("/settings")),
    ]

    # 색칠된 메뉴가 위쪽 경계선과 만나는 두 모서리를 둥글게 벌려 위 화면과 이어져 보이게 한다.
    nav_line = {"width": 0}

    def draw_nav_line():
        width = nav_line["width"]
        if width <= 0:
            return
        cell = width / len(nav_buttons)
        index = next((i for i, button in enumerate(nav_buttons) if button.data == current_tab), 0)
        top, bottom, join, corner = 0, NAV_BUTTON_HEIGHT, 8, 8
        left, right = cell * index + join, cell * (index + 1) - join
        j, c = join * 0.45, corner * 0.45
        path = cv.Path
        nav_canvas.shapes = [
            cv.Line(0, 0.5, width, 0.5, paint=ft.Paint(color=LINE, stroke_width=1)),
            cv.Path([
                path.MoveTo(left - join, top),
                path.CubicTo(left - j, top, left, top + j, left, top + join),
                path.LineTo(left, bottom - corner),
                path.CubicTo(left, bottom - c, left + c, bottom, left + corner, bottom),
                path.LineTo(right - corner, bottom),
                path.CubicTo(right - c, bottom, right, bottom - c, right, bottom - corner),
                path.LineTo(right, top + join),
                path.CubicTo(right, top + j, right + j, top, right + join, top),
                path.Close(),
            ], paint=ft.Paint(color=BLUE_BG, style=ft.PaintingStyle.FILL)),
        ]

    def resize_nav_line(e):
        nav_line["width"] = e.width
        draw_nav_line()
        nav_canvas.update()

    nav_canvas = cv.Canvas(
        content=ft.Row(nav_buttons, spacing=0, vertical_alignment="start"),
        height=NAV_BUTTON_HEIGHT + 2, on_resize=resize_nav_line,
    )

    # ==========================================================
    # [UI 개선]
    # 달력 격자선을 연한 회색으로 변경
    # 기존보다 모바일 앱 느낌이 나도록 수정
    # ==========================================================
    CALENDAR_GRID_LINE_COLOR = LINE
    # 세로선은 요일과 날짜가 어긋나 보이지 않을 만큼만 아주 연하게 긋는다. 첫 칸 왼쪽에는 긋지 않는다.
    CALENDAR_COLUMN_LINE_COLOR = COLUMN_LINE
    CALENDAR_FIRST_CELL_BORDER = ft.Border(top=ft.BorderSide(1, CALENDAR_GRID_LINE_COLOR))
    CALENDAR_CELL_BORDER = ft.Border(
        top=ft.BorderSide(1, CALENDAR_GRID_LINE_COLOR), left=ft.BorderSide(1, CALENDAR_COLUMN_LINE_COLOR))
    CALENDAR_EVENT_LINE_HEIGHT = 13  # 달력 칸의 일정 한 줄 높이
    # 근무 11.5, 시간 14, 출발지 10은 글자의 1.5배, 메모 8은 1.6배. 이보다 낮으면 글자 아래가 잘린다.
    CALENDAR_LINE_HEIGHTS = (17.25, 21, 15, 12.8)

    # 달력 최상단 요일 표시줄 (일~토)
    days_letters = ["일", "월", "화", "수", "목", "금", "토"]
    weeks_header = ft.Row([ft.Container(
        content=ft.Text(d, size=11, color=RED if d == "일" else (BLUE if d == "토" else TEXT_SOFT)),
        expand=1, alignment=ft.Alignment.CENTER, padding=ft.Padding.symmetric(vertical=4),
    ) for d in days_letters], alignment="spaceAround", spacing=0)
    calendar_table = ft.Column([weeks_header, calendar_grid], spacing=0)
    weeks_header.on_size_change = lambda e: update_calendar_height(e, "weekday_height")


    # 📞 전화번호부 목록을 화면에 다시 그려주는 함수 (일반연락처용)
    def rebuild_phonebook_view():
        phonebook_items_column.controls.clear()
        if not PHONEBOOK_LIST:
            phonebook_items_column.controls.append(ft.Container(content=ft.Text("등록된 연락처가 없습니다.\n자주 쓰는 번호를 상단에 등록해 보세요!", size=13, color=TEXT_SOFT, text_align="center"), padding=20, alignment=ft.Alignment.CENTER))
        else:
            for index, item in enumerate(PHONEBOOK_LIST):
                name = item.get("name", "")
                phone = item.get("phone", "")
                row_content = ft.Row([
                    ft.Text(name, size=14, weight="w500", color=TEXT, width=80, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(phone, size=13, weight="w500", color=TEXT, no_wrap=True, expand=True),
                    ft.Row([
                        ft.IconButton(ft.Icons.PHONE, icon_color=GREEN, icon_size=20, width=32, height=32, padding=0, on_click=lambda e, p=phone: make_call(p)),
                        flat_button(content=ft.Container(ft.Text("수정", size=10, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=BLUE_BG, width=42, height=28, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4), padding=0), on_click=lambda e, idx=index: open_contact_edit_dialog("phonebook", idx)),
                    ], spacing=6, tight=True),
                ], alignment="spaceBetween", spacing=6)

                phonebook_items_column.controls.append(ft.Container(content=row_content, padding=ft.Padding.only(left=4, right=4, top=6, bottom=6), border=ft.border.Border(bottom=ft.border.BorderSide(0.5, LINE))))
        page.update()

    # 🚨 긴급연락처 목록을 화면에 다시 그려주는 함수 (사무실/정비실 최상단 고정 정렬 기능 포함)
    def rebuild_emergency_view(target_column):
        target_column.controls.clear()
        target_column.controls.append(emergency_form_container)

        def get_sort_key(item):
            name = item.get("name", "")
            if name == "사무실": return (0, "")
            elif name == "정비실": return (1, "")
            else: return (2, name)

        EMERGENCY_LIST.sort(key=get_sort_key)

        if len(EMERGENCY_LIST) == 0:
            target_column.controls.append(ft.Container(content=ft.Text("등록된 긴급 연락처가 없습니다.\n사무실, 정비실 번호를 등록해 보세요!", size=13, color=TEXT_SOFT, text_align="center"), padding=20, alignment=ft.Alignment.CENTER))
        else:
            for index, item in enumerate(EMERGENCY_LIST):
                name = item.get("name", "")
                phone = item.get("phone", "")
                display_phone = phone if phone else "(번호 없음)"
                row_content = ft.Row([
                    ft.Text(name, size=14, weight="normal", color=TEXT, width=80, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(display_phone, size=13, weight="w500", color=TEXT, no_wrap=True, expand=True),
                    ft.Row([
                        ft.IconButton(ft.Icons.PHONE, icon_color=GREEN, icon_size=20, width=32, height=32, padding=0, on_click=lambda e, ph=phone: make_call(ph)),
                        flat_button(content=ft.Container(ft.Text("수정", size=10, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=BLUE_BG, width=42, height=28, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4), padding=0), on_click=lambda e, idx=index: open_contact_edit_dialog("emergency", idx)),
                    ], spacing=6, tight=True),
                ], alignment="spaceBetween", spacing=6)

                target_column.controls.append(ft.Container(content=row_content, padding=ft.Padding.only(left=4, right=4, top=6, bottom=6), border=ft.border.Border(bottom=ft.border.BorderSide(0.5, LINE))))
        page.update()

    # ⚙️ 설정 화면 - 반복 근무 패턴 선택 (예: 4일오전 4일오후 등 순환근무 자동 채우기)
    pattern_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    pending_pattern_name = {"value": None}
    popup_view_mode = {"mode": "list", "confirm_idx": None}

    def pattern_slot_color(slot_status):
        return {"오전": BLUE, "오후": PURPLE, "휴무": RED, "전일": GREEN, "근무": GREEN}.get(slot_status, TEXT)

    def close_pattern_popup(e):
        pattern_popup_layer.visible = False
        page.update()

    def finish_pattern_apply(e):
        # ✅ 적용 완료 화면에서 확인을 누르면 설정화면에 머무르지 않고 바로 달력으로 이동해서
        # 방금 적용된 근무형태가 실제로 반영된 걸 바로 눈으로 확인할 수 있게 함
        pattern_popup_layer.visible = False
        # navigate_to("/")로 가면 라우터가 설정에 머문 것으로 알아 설정 메뉴가 다시 눌리지 않는다.
        page.go("/")
        page.update()

    def back_to_slot_list(e):
        popup_view_mode["mode"] = "list"
        popup_view_mode["confirm_idx"] = None
        build_pattern_popup()
        page.update()

    def select_pattern_slot(idx):
        popup_view_mode["mode"] = "confirm"
        popup_view_mode["confirm_idx"] = idx
        build_pattern_popup()
        page.update()

    def request_pattern_apply(idx):
        if pattern_state.get("history"):
            popup_view_mode["mode"] = "apply_scope"
            popup_view_mode["confirm_idx"] = idx
            build_pattern_popup()
            page.update()
            return
        apply_pattern(idx, ALL_MONTHS)

    def apply_pattern(idx, effective_month):
        today_str = datetime.now(KST).strftime("%Y-%m-%d")
        add_pattern_segment(
            pattern_state,
            pending_pattern_name["value"],
            today_str,
            idx,
            effective_month,
        )
        page.run_task(save_all_to_client_storage)
        page.run_task(reconcile_alarms, "work_pattern_applied")
        rebuild_settings_view(); rebuild_interface()
        popup_view_mode["mode"] = "done"
        popup_view_mode["applied_idx"] = idx
        popup_view_mode["applied_date"] = today_str
        popup_view_mode["applied_scope"] = (
            "전체 일정" if effective_month == ALL_MONTHS else f"{effective_month}월부터"
        )
        build_pattern_popup()
        page.update()

    def confirm_apply_pattern(e):
        request_pattern_apply(popup_view_mode["confirm_idx"])

    def apply_pattern_this_month(e):
        month_key = datetime.now(KST).strftime("%Y-%m")
        apply_pattern(popup_view_mode["confirm_idx"], month_key)

    def apply_pattern_next_month(e):
        today = datetime.now(KST)
        next_month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        apply_pattern(popup_view_mode["confirm_idx"], next_month.strftime("%Y-%m"))

    def clear_pattern(e):
        pattern_state["name"], pattern_state["anchor_date"], pattern_state["anchor_index"] = None, None, 0
        pattern_state["history"] = []
        page.run_task(save_all_to_client_storage)
        page.run_task(reconcile_alarms, "work_pattern_cleared")
        rebuild_settings_view(); rebuild_interface()

    def build_pattern_popup():
        pat = WORK_PATTERNS.get(pending_pattern_name["value"], [])
        if popup_view_mode["mode"] == "done":
            # ✅ 근무형태 선택 직후, 선택 전 화면으로 바로 돌아가면 뭐가 바뀌었는지 헷갈리므로
            # "적용 완료" 화면을 따로 보여줘서 지금 어떤 근무형태/오늘 상태로 적용됐는지 바로 확인 가능하게 함
            # → "교대자다3"처럼 전체 근무 주기를 박스로 보여주고, 오늘 선택한 칸만 초록색으로 강조 표시
            idx = popup_view_mode["applied_idx"]
            today_status = pat[idx] if idx < len(pat) else ""
            slot_chips = []
            for i, slot_status in enumerate(pat):
                is_today = (i == idx)
                slot_chips.append(ft.Container(
                    content=ft.Text(slot_status, size=15, weight="w500", color=GREEN if is_today else pattern_slot_color(slot_status)),
                    width=76, height=52, alignment=ft.Alignment.CENTER, border_radius=8,
                    bgcolor=GOOGLE_BG if is_today else ROW,
                    border=ft.Border.all(2, GREEN) if is_today else None,
                ))
            pattern_popup_layer.content = make_full_width_sheet(ft.Column([
                    ft.Text("근무형태 적용 완료", size=16, weight="w600", color=GREEN),
                    ft.Divider(height=1),
                    ft.Text(f"근무형태: {pending_pattern_name['value']}", size=14, weight="w500", color=TEXT),
                    ft.Text(f"기준일: {popup_view_mode['applied_date']}  (초록색 칸이 오늘 근무: {today_status})", size=12, color=TEXT_SOFT),
                    ft.Text(f"적용 범위: {popup_view_mode['applied_scope']}", size=12, color=BLUE),
                    ft.Row(slot_chips, wrap=True, spacing=6, run_spacing=6),
                    ft.Text("직접 입력한 날짜와 이전 근무 이력은 그대로 유지됩니다.", size=12, color=TEXT_SOFT),
                    ft.Row([flat_button(content=ft.Container(ft.Text("확인", size=14, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=BLUE_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=finish_pattern_apply)], spacing=8),
                ], spacing=10, tight=True, horizontal_alignment="stretch"))
            return
        if popup_view_mode["mode"] == "apply_scope":
            pattern_popup_layer.content = make_full_width_sheet(ft.Column([
                    ft.Text("근무형태 변경", size=16, weight="w600", color=TEXT),
                    ft.Text("새 근무형태를 언제부터 적용할까요?\n이전 기간의 근무 이력은 그대로 유지됩니다.", size=13, color=TEXT, text_align="center"),
                    flat_button(content=ft.Text("이번 달부터 적용", size=14, weight="w500"), height=42, bgcolor=BLUE_BG, color="white", on_click=apply_pattern_this_month),
                    flat_button(content=ft.Text("다음 달부터 적용", size=14, weight="w500"), height=42, bgcolor=BLUE_BG, color="white", on_click=apply_pattern_next_month),
                    flat_button(content=ft.Text("취소", size=14, weight="w500"), height=38, bgcolor=SOFT_BG, color=TEXT, on_click=back_to_slot_list),
                ], spacing=10, tight=True, horizontal_alignment="stretch"))
            return
        if pending_pattern_name["value"] == "격일제":
            # 🔁 격일제는 근무/휴무 2가지뿐이라 "몇 번째 근무"를 물어볼 필요가 없음
            # → 오늘이 근무인지 휴무인지만 고르면 그 기준으로 이후 날짜가 하루씩 번갈아 자동 채워짐
            pattern_popup_layer.content = make_full_width_sheet(ft.Column([
                    ft.Text("오늘 격일제 근무를 선택하세요", size=15, weight="w500", color=TEXT),
                    ft.Text("선택한 상태를 기준으로 이후 근무/휴무가 하루씩 번갈아 자동 설정됩니다.", size=12, color=TEXT_SOFT),
                    ft.Row([
                        flat_button(content=ft.Container(ft.Text("오늘 근무", size=14, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=GREEN_BG, expand=1, height=44, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=lambda e: request_pattern_apply(0)),
                        flat_button(content=ft.Container(ft.Text("오늘 휴무", size=14, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=RED_BG, expand=1, height=44, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=lambda e: request_pattern_apply(1)),
                    ], spacing=8),
                    ft.Row([flat_button(content=ft.Container(ft.Text("닫기", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=38, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=close_pattern_popup)], spacing=8),
                ], spacing=14, tight=True, horizontal_alignment="stretch"))
            return
        if popup_view_mode["mode"] == "confirm" and popup_view_mode["confirm_idx"] is not None:
            idx = popup_view_mode["confirm_idx"]
            slot_status = pat[idx] if idx < len(pat) else ""
            pattern_popup_layer.content = make_full_width_sheet(ft.Column([
                    ft.Text(f"{pending_pattern_name['value']}", size=15, weight="w500", color=TEXT),
                    ft.Text(f"오늘을 {idx+1}번째 근무({slot_status})로\n적용하시겠습니까?", size=14, color=TEXT, text_align="center"),
                    ft.Row([
                        flat_button(content=ft.Container(ft.Text("확인", size=14, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=BLUE_BG, expand=1, height=38, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=confirm_apply_pattern),
                        flat_button(content=ft.Container(ft.Text("취소", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=38, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=back_to_slot_list),
                    ], spacing=8),
                ], spacing=14, tight=True, horizontal_alignment="stretch"))
        else:
            slot_rows = []
            for i, slot_status in enumerate(pat):
                slot_rows.append(
                    ft.Container(
                        content=ft.Text(f"{i+1}. {slot_status}", size=14, weight="w500", color=pattern_slot_color(slot_status)),
                        bgcolor=ROW, alignment=ft.Alignment.CENTER_LEFT,
                        padding=ft.Padding.symmetric(vertical=10, horizontal=14), border_radius=6,
                        on_click=lambda e, idx=i: select_pattern_slot(idx),
                    )
                )
            pattern_popup_layer.content = make_full_width_sheet(ft.Column([
                    ft.Text(f"오늘 근무선택 ({pending_pattern_name['value']})", size=15, weight="w500", color=TEXT),
                    ft.Text("오늘이 몇 번째 근무인지 선택하세요.", size=12, color=TEXT_SOFT),
                    ft.Column(slot_rows, spacing=6, scroll=ft.ScrollMode.AUTO, height=min(360, len(pat) * 48), horizontal_alignment="stretch"),
                    ft.Row([flat_button(content=ft.Container(ft.Text("닫기", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=38, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=close_pattern_popup)], spacing=8),
                ], spacing=10, tight=True, horizontal_alignment="stretch"))

    def open_pattern_popup(pattern_name):
        pending_pattern_name["value"] = pattern_name
        popup_view_mode["mode"], popup_view_mode["confirm_idx"] = "list", None
        build_pattern_popup()
        pattern_popup_layer.visible = True
        page.update()

    pattern_name_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)

    def close_pattern_name_popup(e=None):
        pattern_name_popup_layer.visible = False
        page.update()

    def pick_pattern_name(name):
        pattern_name_popup_layer.visible = False
        open_pattern_popup(name)

    def pick_direct_input(e=None):
        pattern_name_popup_layer.visible = False
        clear_pattern(None)

    def open_pattern_name_popup(e=None):
        direct_row = ft.Container(content=ft.Text("직접입력 (패턴 사용 안함)", size=15, weight="w500", color=TEXT_SOFT), alignment=ft.Alignment.CENTER_LEFT, padding=ft.Padding.symmetric(vertical=10, horizontal=14), border_radius=6, bgcolor=ROW, on_click=pick_direct_input)
        rows = [ft.Container(content=ft.Text(name, size=15, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER_LEFT, padding=ft.Padding.symmetric(vertical=10, horizontal=14), border_radius=6, bgcolor=ROW, on_click=lambda e, n=name: pick_pattern_name(n)) for name in WORK_PATTERNS.keys()]
        all_rows = [direct_row] + rows
        pattern_name_popup_layer.content = make_full_width_sheet(ft.Column([
                ft.Text("근무형태 선택", size=16, weight="w600", color=TEXT),
                ft.Column(all_rows, spacing=6, scroll=ft.ScrollMode.AUTO, height=min(340, len(all_rows) * 48), horizontal_alignment="stretch"),
                ft.Divider(height=1),
                ft.Row([flat_button(content=ft.Container(ft.Text("취소", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=close_pattern_name_popup)], spacing=8),
            ], spacing=10, tight=True, horizontal_alignment="stretch"))
        pattern_name_popup_layer.visible = True
        page.update()

    pattern_status_text = ft.Text("", size=12, color=TEXT_SOFT)

    def format_sync_time(epoch_millis):
        if not epoch_millis:
            return "없음"
        return datetime.fromtimestamp(epoch_millis / 1000, KST).strftime("%Y-%m-%d %H:%M")

    def refresh_alarm_controls():
        supported = alarm_service is not None
        alarm_master_switch.value = alarm_settings_state["enabled"]
        alarm_morning_switch.value = alarm_settings_state["morning_enabled"]
        alarm_afternoon_switch.value = alarm_settings_state["afternoon_enabled"]
        trip_10_switch.value = alarm_settings_state["trip_10"]
        trip_5_switch.value = alarm_settings_state["trip_5"]
        alarm_morning_time.value = alarm_settings_state["morning_time"]
        alarm_afternoon_time.value = alarm_settings_state["afternoon_time"]
        for control in (
            alarm_master_switch, alarm_morning_switch, alarm_afternoon_switch, trip_10_switch, trip_5_switch,
            alarm_morning_time, alarm_afternoon_time, notification_permission_button,
            exact_alarm_permission_button, test_alarm_button, stop_alarm_button,
            full_screen_permission_button,
        ):
            control.disabled = not supported
        alarm_morning_time.disabled = not (supported and alarm_settings_state["morning_enabled"])
        alarm_afternoon_time.disabled = not (supported and alarm_settings_state["afternoon_enabled"])
        notification_permission_button.content.value = (
            "허용됨" if alarm_runtime_state["notifications_granted"] else "허용 필요"
        )
        exact_alarm_permission_button.content.value = (
            "허용됨" if alarm_runtime_state["exact_alarm_granted"] else "설정 필요"
        )
        full_screen_permission_button.content.value = (
            "허용됨" if alarm_runtime_state["full_screen_granted"] else "설정 필요"
        )
        alarm_last_sync_text.value = format_sync_time(alarm_runtime_state["last_sync_at"])
        alarm_reserved_count_text.value = f"{alarm_runtime_state['reserved_count']}개"
        alarm_current_text.value = alarm_runtime_state["current_alarm_id"] or "없음"
        alarm_message_text.value = alarm_runtime_state["message"]

    async def refresh_alarm_status(e=None):
        if alarm_service is None:
            refresh_alarm_controls()
            return
        try:
            permission = await alarm_service.get_permission_status()
            snapshot = await alarm_service.get_native_snapshot()
            diagnostics = snapshot.get("diagnostics", {}) if isinstance(snapshot, dict) else {}
            alarms = snapshot.get("alarms", []) if isinstance(snapshot, dict) else []
            alarm_runtime_state.update({
                "notifications_granted": permission.get("notifications_granted", False),
                "exact_alarm_granted": permission.get("exact_alarm_granted", False),
                "full_screen_granted": permission.get("full_screen_granted", False),
                "last_sync_at": diagnostics.get("last_sync_at", 0),
                "reserved_count": len(alarms) if isinstance(alarms, list) else 0,
                "current_alarm_id": diagnostics.get("current_alarm_id"),
                "message": "",
            })
        except Exception as exc:
            alarm_runtime_state["message"] = f"상태 확인 실패: {exc}"
            print(f"[Permission] status failed: {exc}", flush=True)
        refresh_alarm_controls()
        page.update()

    async def update_work_widget():
        """홈 화면 위젯에 앞으로의 근무를 넘긴다. 실패해도 알람에는 영향이 없어야 한다."""
        try:
            data = json.dumps(build_widget_data(
                get_day_info=get_effective_day_info, work_statuses=WORK_STATUSES, status_color=widget_status_color,
                settings=AlarmSettings.from_dict(alarm_settings_state), timezone=KST, now=datetime.now(KST),
                style=widget_style_state, get_trips=day_trips,
            ), ensure_ascii=False)
            await alarm_service.set_work_widget(data)
        except Exception as exc:
            print(f"[Widget] update failed: {exc}", flush=True)

    async def reconcile_alarms(reason="manual"):
        now = datetime.now(KST)
        expired_count = clear_expired_date_alarms(now)
        if expired_count:
            await save_all_to_client_storage()
            print(f"[Reconcile] expired_date_alarms_cleared={expired_count}", flush=True)
        if alarm_service is None:
            return {"native_scheduling": False, "reason": "android_only"}
        # 근무가 바뀌는 모든 경로가 이 함수를 지나므로 구글 내보내기도 여기서 함께 맞춘다.
        page.run_task(sync_work_export, reason)
        page.run_task(update_work_widget)
        print(f"[Reconcile] started reason={reason}", flush=True)
        try:
            now = datetime.now(KST)
            alarms = build_desired_alarms(
                start_date=now.date(),
                get_day_info=get_effective_day_info,
                settings=AlarmSettings.from_dict(alarm_settings_state),
                timezone=KST,
                now=now,
                days=90,
            )
            alarms = add_event_alarms(
                alarms, EVENT_LIST, start_date=now.date(),
                settings=AlarmSettings.from_dict(alarm_settings_state), timezone=KST, now=now,
            )
            alarms = add_trip_alarms(
                alarms, get_day_info=get_effective_day_info, get_trips=day_trips, start_date=now.date(),
                settings=AlarmSettings.from_dict(alarm_settings_state), timezone=KST, now=now,
            )
            snapshot = {
                "schema_version": SCHEMA_VERSION,
                "generated_at": int(now.timestamp() * 1000),
                "alarms": [alarm.to_dict() for alarm in alarms],
            }
            for alarm in alarms:
                print(
                    f"[Reconcile] alarm_id={alarm.alarm_id} request_code={alarm.request_code} "
                    f"first_trip={alarm.first_trip} trigger_at={alarm.trigger_at} "
                    f"trigger_kst={datetime.fromtimestamp(alarm.trigger_at / 1000, KST).isoformat()}",
                    flush=True,
                )
            result = await alarm_service.reconcile(snapshot)
            alarm_runtime_state.update({
                "last_sync_at": result.get("last_sync_at", int(now.timestamp() * 1000)),
                "reserved_count": result.get("reserved_count", len(alarms)),
                "message": "" if not result.get("failed") else f"예약 실패 {result['failed']}개",
            })
            print(
                f"[Reconcile] scheduled={result.get('scheduled', 0)} "
                f"updated={result.get('updated', 0)} cancelled={result.get('cancelled', 0)}",
                flush=True,
            )
            await refresh_alarm_status()
            return result
        except Exception as exc:
            alarm_runtime_state["message"] = f"동기화 실패: {exc}"
            print(f"[Reconcile] failed reason={reason}: {exc}", flush=True)
            refresh_alarm_controls()
            page.update()
            return {"native_scheduling": False, "error": str(exc)}

    async def update_alarm_option(key, value):
        alarm_settings_state[key] = bool(value)
        alarm_settings_summary_text.value = "사용 중" if alarm_settings_state["enabled"] else "사용 안 함"
        await save_alarm_settings()
        await reconcile_alarms(key)
        if key in ("enabled", "trip_10", "trip_5") and value and not alarm_runtime_state["notifications_granted"]:
            alarm_runtime_state["message"] = "알림·정확한 알람·전체 화면 권한을 확인해 주세요."
            await request_notification_permission()
        if key == "enabled" and not value:
            await stop_alarm_now()

    def edit_alarm_time(e):
        e.control.value = (e.control.value or "").replace(":", "")
        e.control.update()

    async def update_alarm_time(key, control):
        candidate = control.value or ""
        if candidate == alarm_settings_state[key]:
            return
        updated = dict(alarm_settings_state)
        try:
            if len(candidate) != 4 or not candidate.isascii() or not candidate.isdigit():
                raise ValueError("Expected four digits")
            updated[key] = f"{candidate[:2]}:{candidate[2:]}"
            normalized = AlarmSettings.from_dict(updated).to_dict()[key]
        except ValueError:
            control.value = alarm_settings_state[key]
            alarm_runtime_state["message"] = "숫자만 4자리 적으세요 (시 00~23, 분 00~59)."
            refresh_alarm_controls()
            page.update()
            return
        alarm_settings_state[key] = normalized
        control.value = normalized
        control.update()
        await save_alarm_settings()
        await reconcile_alarms(key)

    async def request_notification_permission(e=None):
        if alarm_service is None:
            return
        result = await alarm_service.request_notification_permission()
        alarm_runtime_state["notifications_granted"] = result.get("notifications_granted", False)
        print(f"[Permission] Notification granted={alarm_runtime_state['notifications_granted']}", flush=True)
        await reconcile_alarms("notification_permission")

    async def request_exact_alarm_permission(e=None):
        if alarm_service is None:
            return
        result = await alarm_service.open_exact_alarm_settings()
        alarm_runtime_state["exact_alarm_granted"] = result.get("exact_alarm_granted", False)
        print(f"[Permission] Exact alarm granted={alarm_runtime_state['exact_alarm_granted']}", flush=True)
        await reconcile_alarms("exact_alarm_permission")

    async def request_full_screen_permission(e=None):
        if alarm_service is None:
            return
        result = await alarm_service.open_full_screen_settings()
        alarm_runtime_state["full_screen_granted"] = result.get("full_screen_granted", False)
        print(f"[Permission] Full screen granted={alarm_runtime_state['full_screen_granted']}", flush=True)
        await refresh_alarm_status()

    async def run_test_alarm(e=None):
        if alarm_service is None:
            return
        print("[TestAlarm] started", flush=True)
        try:
            result = await alarm_service.test_alarm()
            alarm_runtime_state["current_alarm_id"] = result.get("alarm_id")
            alarm_runtime_state["message"] = (
                f"테스트 알람 실행: {result.get('alarm_id', '')}" if result.get("started")
                else "테스트 알람을 시작하지 못했습니다."
            )
            print("[TestAlarm] completed", flush=True)
        except Exception as exc:
            alarm_runtime_state["message"] = f"테스트 알람 실패: {exc}"
            print(f"[TestAlarm] failed: {exc}", flush=True)
        refresh_alarm_controls()
        page.update()

    async def stop_alarm_now(e=None):
        if alarm_service is None:
            return
        print("[AlarmStop] requested", flush=True)
        try:
            await alarm_service.stop_ringing()
            alarm_runtime_state["current_alarm_id"] = None
            alarm_runtime_state["message"] = "알람을 껐습니다."
            print("[AlarmStop] completed", flush=True)
        except Exception as exc:
            alarm_runtime_state["message"] = f"알람 끄기 실패: {exc}"
            print(f"[AlarmStop] failed: {exc}", flush=True)
        refresh_alarm_controls()
        page.update()

    def alarm_switch(key):
        # 스위치를 조금 줄이고 오른쪽 끝에 붙인다.
        return ft.Switch(
            value=alarm_settings_state[key], height=34,
            scale=ft.Scale(0.8, alignment=ft.Alignment.CENTER_RIGHT),
            on_change=lambda e: page.run_task(update_alarm_option, key, e.control.value),
        )

    def alarm_time_field(key):
        return ft.TextField(
            border=ft.InputBorder.NONE, color=BLUE,
            value=alarm_settings_state[key], width=60, height=34, text_align="right",
            dense=True, content_padding=ft.Padding.symmetric(vertical=6),
            text_size=15, keyboard_type=ft.KeyboardType.NUMBER,
            input_filter=ft.InputFilter(regex_string=r"[0-9]", allow=True), max_length=4,
            counter="",
            on_focus=edit_alarm_time,
            on_blur=lambda e: page.run_task(update_alarm_time, key, e.control),
            on_submit=lambda e: page.run_task(update_alarm_time, key, e.control),
        )

    alarm_master_switch = alarm_switch("enabled")
    alarm_morning_switch, alarm_afternoon_switch = alarm_switch("morning_enabled"), alarm_switch("afternoon_enabled")
    trip_10_switch, trip_5_switch = alarm_switch("trip_10"), alarm_switch("trip_5")
    alarm_morning_time, alarm_afternoon_time = alarm_time_field("morning_time"), alarm_time_field("afternoon_time")
    notification_permission_button = ft.TextButton(
        height=30, style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=4, vertical=0)),
        content=ft.Text("허용 필요"), on_click=lambda e: page.run_task(request_notification_permission)
    )
    exact_alarm_permission_button = ft.TextButton(
        height=30, style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=4, vertical=0)),
        content=ft.Text("설정 필요"), on_click=lambda e: page.run_task(request_exact_alarm_permission)
    )
    full_screen_permission_button = ft.TextButton(
        height=30, style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=4, vertical=0)),
        content=ft.Text("설정 필요"), on_click=lambda e: page.run_task(request_full_screen_permission)
    )
    test_alarm_button = flat_button(
        content=ft.Text("켜기", size=11, no_wrap=True), bgcolor=BLUE_BG, color="white", width=46, height=26,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0),
        on_click=lambda e: page.run_task(run_test_alarm),
    )
    stop_alarm_button = flat_button(
        content=ft.Text("끄기", size=11, no_wrap=True), bgcolor=RED_BG, color="white", width=46, height=26,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0),
        on_click=lambda e: page.run_task(stop_alarm_now),
    )
    alarm_last_sync_text = ft.Text("없음", size=12, weight="w500")
    alarm_reserved_count_text = ft.Text("0개", size=12, weight="w500")
    alarm_current_text = ft.Text("없음", size=12, weight="w500")
    alarm_message_text = ft.Text("", size=11, color=RED)
    alarm_settings_summary_text = ft.Text("사용 안 함", size=12, color=TEXT_SOFT)

    def close_alarm_settings_popup(e=None):
        alarm_settings_popup_layer.visible = False
        page.update()

    def open_alarm_settings_popup(e=None):
        refresh_alarm_controls()
        trip_word = "첫탕" if IS_GENERAL else "회차마다"
        alarm_settings_popup_layer.content = make_full_width_sheet(
            ft.Column([
                ft.Text("알람 설정", size=16, weight="w600", color=TEXT),
                ft.Column([
                    sheet_row("근무 알람 사용", alarm_master_switch),
                    sheet_row("오전근무", ft.Row([alarm_morning_time, alarm_morning_switch], spacing=8, tight=True)),
                    sheet_row("오후근무", ft.Row([alarm_afternoon_time, alarm_afternoon_switch], spacing=8, tight=True)),
                    sheet_row(f"{trip_word} 출발 10분 전", trip_10_switch),
                    sheet_row(f"{trip_word} 출발 5분 전", trip_5_switch),
                    ft.Container(
                        content=ft.Text("출발 알람은 잠깐 울리고 저절로 꺼집니다.", size=11, color=TEXT_SOFT),
                        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    ),
                    sheet_row("알림 권한", notification_permission_button),
                    sheet_row("정확한 알람 권한", exact_alarm_permission_button),
                    sheet_row("전체 화면 알람 권한", full_screen_permission_button),
                    sheet_row("테스트 알람", ft.Row([test_alarm_button, stop_alarm_button], spacing=6, tight=True)),
                    sheet_row("마지막 동기화", alarm_last_sync_text),
                    sheet_row("예약된 알람", alarm_reserved_count_text),
                    sheet_row("현재 울리는 알람", alarm_current_text),
                ], spacing=0, tight=True, horizontal_alignment="stretch"),
                alarm_message_text,
                flat_button("닫기", bgcolor=SOFT_BG, color=TEXT, height=40, on_click=close_alarm_settings_popup),
            ], spacing=4, tight=True, scroll=ft.ScrollMode.AUTO, height=562,
               horizontal_alignment="stretch"),
            top=45,
        )
        alarm_settings_popup_layer.visible = True
        if alarm_service is not None:
            page.run_task(refresh_alarm_status)
        page.update()

    route_editor_state = {
        "draft": None,
        "time_fields": {},
        "time_values": {},
        "view": None,
        "delete_confirm_id": None,
    }
    route_message_text = ft.Text("", size=11, color=RED)
    route_number_field = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, label="노선번호", height=44, text_size=13)
    weekday_count_field = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, label="평일 운행대수", height=44, text_size=13, keyboard_type=ft.KeyboardType.NUMBER)
    saturday_count_field = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, label="토요일 운행대수" + (" (없으면 비워 두세요)" if IS_GENERAL else ""), height=44, text_size=13, keyboard_type=ft.KeyboardType.NUMBER)
    sunday_count_field = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, label="일요일(공휴일) 운행대수" + (" (없으면 비워 두세요)" if IS_GENERAL else ""), height=44, text_size=13, keyboard_type=ft.KeyboardType.NUMBER)

    def close_route_popup(e=None):
        route_settings_popup_layer.visible = False
        page.update()

    def is_company_route_number(route_number):
        number = str(route_number or "").strip()
        return any(number in route_numbers for route_numbers in DEPOT_ROUTES.values())

    def company_route_label(route_number):
        number = str(route_number or "").strip()
        return number if number.startswith("급행") else f"{number}번"

    def register_company_route(depot, route_number):
        number = str(route_number or "").strip()
        if number not in DEPOT_ROUTES.get(depot, ()):
            return
        selected_company = routes_state.get("selected_company", "")
        if selected_company in DEPOT_ROUTES and selected_company != depot:
            return
        if any(str(route.get("route_number", "")).strip() == number for route in routes_state["routes"]):
            show_route_list()
            route_message_text.value = f"{company_route_label(number)} 노선은 이미 등록돼 있습니다."
            page.update()
            return
        route = {
            "id": f"company-route-{number}-{int(datetime.now(KST).timestamp() * 1000)}",
            "route_number": number,
            "fleet_counts": {
                "weekday": company_fleet_count(number, SERVICE_WEEKDAY),
                "saturday": company_fleet_count(number, SERVICE_SATURDAY),
                "sunday": company_fleet_count(number, SERVICE_SUNDAY_HOLIDAY),
            },
            "first_trip_times": empty_times(),
        }
        routes_state["routes"].append(route)
        if not routes_state["default_route_id"]:
            routes_state["default_route_id"] = route["id"]
        routes_state["selected_company"] = depot
        sync_input_route_from_default()
        page.run_task(save_routes)
        page.run_task(save_all_to_client_storage)
        rebuild_interface()
        show_route_list()
        route_message_text.value = f"{depot} {company_route_label(number)} 노선을 등록했습니다."
        route_message_text.color = GREEN
        page.update()

    def open_company_route_picker(depot):
        route_editor_state["view"] = "company_routes"
        registered = {
            str(route.get("route_number", "")).strip()
            for route in routes_state["routes"]
        }
        buttons = []
        for number in DEPOT_ROUTES.get(depot, ()):
            already_registered = number in registered
            buttons.append(
                flat_button(
                    company_route_label(number) + (" · 등록됨" if already_registered else ""),
                    disabled=already_registered,
                    bgcolor=DISABLED_BG if already_registered else BLUE_BG,
                    color="white",
                    height=42,
                    on_click=lambda e, d=depot, n=number: register_company_route(d, n),
                )
            )
        locked = routes_state.get("selected_company") in DEPOT_ROUTES
        actions = [
            flat_button("취소", expand=1, bgcolor=SOFT_BG, color=TEXT, on_click=close_route_popup)
        ]
        if not locked:
            actions.insert(
                0,
                flat_button(
                    "뒤로가기", expand=1, bgcolor=SOFT_BG, color=TEXT,
                    on_click=open_company_depot_picker,
                ),
            )
        route_settings_popup_layer.content = make_full_width_sheet(
            ft.Column([
                ft.Text(f"{depot} 노선 선택", size=16, weight="w600", color=TEXT),
                ft.Text("등록할 노선을 선택하세요.", size=12, color=TEXT_SOFT),
                ft.Column(buttons, spacing=8, horizontal_alignment="stretch"),
                ft.Row(actions, spacing=8),
            ], spacing=10, tight=True, horizontal_alignment="stretch"),
            top=90,
        )
        route_settings_popup_layer.visible = True
        page.update()

    def open_company_depot_picker(e=None):
        route_editor_state["view"] = "company_depot"
        depot_buttons = [
            flat_button(
                depot, bgcolor=BLUE_BG, color="white", height=46,
                on_click=lambda e, d=depot: open_company_route_picker(d),
            )
            for depot in DEPOT_ROUTES
        ]
        route_settings_popup_layer.content = make_full_width_sheet(
            ft.Column([
                ft.Text("노선 추가", size=16, weight="w600", color=TEXT),
                ft.Text("회사를 선택하세요.", size=12, color=TEXT_SOFT),
                *depot_buttons,
                flat_button("취소", bgcolor=SOFT_BG, color=TEXT, on_click=close_route_popup),
            ], spacing=10, tight=True, horizontal_alignment="stretch"),
            top=110,
        )
        route_settings_popup_layer.visible = True
        page.update()

    def open_company_route_add(e=None):
        if IS_GENERAL:
            open_route_form()
            return
        company = routes_state.get("selected_company", "")
        open_company_route_picker(company) if company in DEPOT_ROUTES else open_company_depot_picker()

    def set_default_route(route_id):
        routes_state["default_route_id"] = route_id
        sync_input_route_from_default()
        page.run_task(save_routes)
        page.run_task(save_all_to_client_storage)
        rebuild_interface()
        show_route_list()

    def delete_route(route_id):
        used_count = sum(
            1 for info in USER_SCHEDULES.values()
            if isinstance(info, dict) and info.get("route_id") == route_id
        )
        route = find_route(routes_state, route_id)
        route_number = route["route_number"] if route else ""
        history_notice = (
            f"\n과거 사용 일정 {used_count}건의 노선·순번 기록은 그대로 보존됩니다."
            if used_count else ""
        )
        route_settings_popup_layer.content = make_full_width_sheet(
            ft.Column(
                [
                    ft.Text("노선 삭제", size=16, weight="w600", color=RED),
                    ft.Text(
                        f"{route_number}번 노선을 삭제하시겠습니까?{history_notice}",
                        size=13,
                        color=TEXT,
                    ),
                    ft.Row(
                        [
                            flat_button(
                                "취소",
                                expand=1,
                                bgcolor=SOFT_BUTTON,
                                color=TEXT,
                                on_click=show_route_list,
                            ),
                            flat_button(
                                "확인",
                                expand=1,
                                bgcolor=RED_BG,
                                color="white",
                                on_click=lambda e, rid=route_id: confirm_delete_route(rid),
                            ),
                        ],
                        spacing=8,
                    ),
                ],
                spacing=14,
                tight=True,
                horizontal_alignment="stretch",
            ),
            top=120,
        )
        route_settings_popup_layer.visible = True
        page.update()

    def confirm_delete_route(route_id):
        routes_state["routes"] = [
            route for route in routes_state["routes"] if route["id"] != route_id
        ]
        if routes_state["default_route_id"] == route_id:
            routes_state["default_route_id"] = (
                routes_state["routes"][0]["id"] if routes_state["routes"] else ""
            )
        if not routes_state["routes"]:
            routes_state["selected_company"] = ""

        # 삭제일 이전 일정은 노선 스냅샷을 보존하고, 오늘 이후 일정만
        # 남아 있는 기본 노선으로 안전하게 전환한다.
        today_key = datetime.now(KST).strftime("%Y-%m-%d")
        replacement = default_route(routes_state)
        for date_key, info in USER_SCHEDULES.items():
            if date_key < today_key or info.get("route_id") != route_id:
                continue
            if replacement is None:
                info["route_id"] = ""
                info["route_number"] = ""
                info["start_time_override"] = bool(info.get("start_time"))
                continue
            info["route_id"] = replacement["id"]
            info["route_number"] = replacement["route_number"]
            day_type = day_type_for_date(date_key, lambda key: bool(get_holiday_name(key)))
            order = str(info.get("order_no", "") or "")
            service_type = service_for_date(replacement["route_number"], day_type, "")
            maximum = company_fleet_count(replacement["route_number"], service_type) or fleet_count(replacement, day_type)
            if order and (not order.isdigit() or int(order) > maximum):
                info["order_no"] = ""
                info["start_time"] = ""
                info["departure"] = ""
                info["start_time_override"] = False
            elif info.get("start_time_override") is not True:
                company_item = lookup_schedule(
                    replacement["route_number"], service_type,
                    info.get("status", ""), order,
                )
                info["service_type"] = service_type
                info["start_time"] = company_item["time"] if company_item else first_trip_time(
                    replacement, day_type, info.get("status", ""), order
                )
                info["departure"] = company_item.get("departure", "") if company_item else ""

        sync_input_route_from_default()
        page.run_task(save_routes)
        page.run_task(save_all_to_client_storage)
        page.run_task(reconcile_alarms, "route_deleted")
        rebuild_interface()
        show_route_list()

    def show_route_list(e=None):
        route_editor_state["view"] = "list"
        rows = []
        for route in routes_state["routes"]:
            is_default = route["id"] == routes_state["default_route_id"]
            rows.append(ft.Container(content=ft.Column([
                ft.Row([
                    ft.Column([ft.Text(f"{route['route_number']}번", size=15, weight="w500"), ft.Text("기본 노선" if is_default else "등록 노선", size=11, color=BLUE if is_default else TEXT_SOFT)], spacing=1),
                    ft.Row([
                        ft.TextButton("기본지정", disabled=is_default, on_click=lambda e, rid=route["id"]: set_default_route(rid)),
                        ft.TextButton("수정", visible=not is_company_route_number(route["route_number"]), on_click=lambda e, rid=route["id"]: open_route_form(rid)),
                        ft.TextButton("삭제", on_click=lambda e, rid=route["id"]: delete_route(rid)),
                    ], spacing=0),
                ], alignment="spaceBetween"),
                ft.Text(f"평일 {route['fleet_counts']['weekday']}대 · 토요일 {route['fleet_counts']['saturday']}대 · 일요일/공휴일 {route['fleet_counts']['sunday']}대", size=11, color=TEXT_SOFT),
            ], spacing=3), padding=10, border=ft.Border.all(1, LINE), border_radius=8))
        if not rows:
            rows.append(ft.Text(
                "등록하지 않아도 날짜마다 첫탕 시간을 직접 넣을 수 있습니다.\n\n"
                "순번별 첫탕 시간을 등록해 두면 달력에서 순번만 골라도 첫탕이 자동으로 나옵니다."
                if IS_GENERAL else "등록된 노선이 없습니다. 노선을 먼저 등록해 주세요.",
                size=12, color=TEXT_SOFT,
            ))
        route_message_text.value = ""
        route_message_text.color = RED
        company = routes_state.get("selected_company", "")
        company_notice = ft.Text(
            f"현재 선택한 회사는 {company}입니다.", size=12, weight="w500", color=TEXT
        ) if company in DEPOT_ROUTES else ft.Container(height=0)
        route_settings_popup_layer.content = make_full_width_sheet(ft.Column([
            ft.Text(ROUTE_MENU_TITLE, size=16, weight="w600", color=TEXT),
            company_notice,
            ft.Column(rows, spacing=6, scroll=ft.ScrollMode.AUTO, height=350),
            route_message_text,
            flat_button("노선 추가", icon=ft.Icons.ADD, bgcolor=BLUE_BG, color="white", on_click=open_company_route_add),
            flat_button("닫기", bgcolor=SOFT_BG, color=TEXT, on_click=close_route_popup),
        ], spacing=8, tight=True, horizontal_alignment="stretch"), top=45)
        route_settings_popup_layer.visible = True
        page.update()

    def open_route_form(route_id=None):
        route_editor_state["view"] = "basic"
        pending_draft = route_editor_state.get("draft")
        reuse_pending = bool(
            route_id and pending_draft and pending_draft.get("id") == route_id
        )
        if not reuse_pending:
            route_editor_state["time_values"] = {}
        existing = pending_draft if reuse_pending else (find_route(routes_state, route_id) if route_id else None)
        draft = json.loads(json.dumps(existing, ensure_ascii=False)) if existing else {
            "id": f"route-{int(datetime.now(KST).timestamp() * 1000)}",
            "route_number": "", "fleet_counts": {"weekday": 0, "saturday": 0, "sunday": 0},
            "first_trip_times": empty_times(),
        }
        route_editor_state["draft"] = draft
        route_number_field.value = draft["route_number"]
        weekday_count_field.value = str(draft["fleet_counts"]["weekday"] or "")
        saturday_count_field.value = str(draft["fleet_counts"]["saturday"] or "")
        sunday_count_field.value = str(draft["fleet_counts"]["sunday"] or "")
        route_message_text.value = ""
        route_settings_popup_layer.content = make_full_width_sheet(ft.Column([
            ft.Text("노선 기본정보", size=16, weight="w600", color=TEXT),
            route_number_field, weekday_count_field, saturday_count_field, sunday_count_field,
            ft.Text("운행대수를 줄여도 숨겨진 상위 순번 시간은 안전하게 보존됩니다.", size=11, color=TEXT_SOFT),
            route_message_text,
            ft.Row([
                flat_button("취소", expand=1, bgcolor=SOFT_BG, color=TEXT, on_click=close_route_popup),
                flat_button("다음", expand=1, bgcolor=BLUE_BG, color="white", on_click=open_route_times),
            ], spacing=8),
            # 모바일 키보드가 열린 상태에서도 마지막 입력칸과 버튼을
            # 충분히 위로 올릴 수 있도록 하단 스크롤 여백을 둔다.
            ft.Container(height=120),
        ], spacing=8, tight=True, horizontal_alignment="stretch",
           scroll=ft.ScrollMode.AUTO, height=330), top=12)
        page.update()

    def format_route_time_input(e):
        control = e.control
        raw = (control.value or "").strip()
        if len(raw) == 4 and raw.isdigit():
            normalized = valid_time(raw)
            if normalized:
                control.value = normalized
                control.update()

    def back_from_route_times(e=None):
        # 아직 저장하지 않은 입력 문자열까지 그대로 보존한다.
        route_editor_state["time_values"] = {
            key: (control.value or "")
            for key, control in route_editor_state["time_fields"].items()
        }
        draft = route_editor_state.get("draft")
        open_route_form(draft["id"] if draft else None)

    def open_route_times(e=None):
        number = (route_number_field.value or "").strip()
        values = [weekday_count_field.value, saturday_count_field.value, sunday_count_field.value]
        if IS_GENERAL and str(values[0] or "").strip() not in ("", "0"):
            # 토요일·일요일 시간표가 따로 없으면 비워 둘 수 있다.
            values = [values[0], *(str(value or "").strip() or "0" for value in values[1:])]
            minimums = (1, 0, 0)
        else:
            minimums = (1, 1, 1)
        if not number or any(
            not str(value or "").isdigit() or int(value) < minimum for value, minimum in zip(values, minimums)
        ):
            route_message_text.value = "노선번호와 1대 이상의 운행대수를 숫자로 입력해 주세요." + (
                " 토요일·일요일은 비워 둘 수 있습니다." if IS_GENERAL else "")
            page.update()
            return
        draft = route_editor_state["draft"]
        draft["route_number"] = number
        draft["fleet_counts"] = dict(zip(DAY_TYPES, map(int, values)))
        route_editor_state["view"] = "times"
        fields, sections = {}, []
        for day in DAY_TYPES:
            controls = []
            for order in range(1, draft["fleet_counts"][day] + 1):
                morning_key = (day, "morning", str(order))
                afternoon_key = (day, "afternoon", str(order))
                morning = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, label="오전", value=route_editor_state["time_values"].get(morning_key, draft["first_trip_times"][day]["morning"].get(str(order), "")), hint_text="HH:MM", width=112, height=40, text_size=12, keyboard_type=ft.KeyboardType.DATETIME, on_change=format_route_time_input)
                afternoon = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, label="오후", value=route_editor_state["time_values"].get(afternoon_key, draft["first_trip_times"][day]["afternoon"].get(str(order), "")), hint_text="HH:MM", width=112, height=40, text_size=12, keyboard_type=ft.KeyboardType.DATETIME, on_change=format_route_time_input)
                fields[(day, "morning", str(order))], fields[(day, "afternoon", str(order))] = morning, afternoon
                controls.append(ft.Row([ft.Text(f"{order}번", width=42, size=12, weight="w500"), morning, afternoon], spacing=6))
            if not controls:
                continue
            sections.extend([ft.Text(DAY_LABELS[day], size=14, weight="w500", color=TEXT), ft.Column(controls, spacing=4)])
        route_editor_state["time_fields"] = fields
        route_message_text.value = ""
        route_settings_popup_layer.content = make_full_width_sheet(ft.Column([
            ft.Text(f"{number}번 순번별 첫탕", size=16, weight="w600", color=TEXT),
            ft.Text("시간은 0620 또는 06:20 형식으로 입력하세요.", size=11, color=TEXT_SOFT),
            # 목록과 하단 동작을 같은 스크롤에 넣어 키보드가 열린 상태에서도
            # 마지막 순번과 저장 버튼까지 위로 끌어올릴 수 있게 한다.
            ft.Column(sections, spacing=8),
            route_message_text,
            ft.Row([
                flat_button(
                    content=ft.Container(
                        ft.Text("뒤로가기", size=11, weight="w500", color=TEXT, no_wrap=True),
                        alignment=ft.Alignment.CENTER,
                    ),
                    expand=1, bgcolor=SOFT_BUTTON, height=40,
                    style=ft.ButtonStyle(padding=0),
                    on_click=back_from_route_times,
                ),
                flat_button(
                    content=ft.Text("취소", size=12, weight="w500", color=TEXT, no_wrap=True),
                    expand=1, bgcolor=SOFT_BUTTON, height=40,
                    style=ft.ButtonStyle(padding=0),
                    on_click=close_route_popup,
                ),
                flat_button(
                    content=ft.Text("저장", size=12, weight="w500", color="white", no_wrap=True),
                    expand=1, bgcolor=BLUE_BG, height=40,
                    style=ft.ButtonStyle(padding=0),
                    on_click=save_route_editor,
                ),
            ], spacing=5),
            ft.Container(height=160),
        ], spacing=7, tight=True, horizontal_alignment="stretch",
           scroll=ft.ScrollMode.AUTO, height=330), top=12)
        page.update()

    def save_route_editor(e=None):
        draft = route_editor_state["draft"]
        for (day, shift, order), control in route_editor_state["time_fields"].items():
            raw = (control.value or "").strip()
            normalized = valid_time(raw) if raw else ""
            if raw and not normalized:
                route_message_text.value = f"{DAY_LABELS[day]} {order}번 시간이 올바르지 않습니다. 예: 0620 또는 06:20"
                page.update()
                return
            if normalized:
                draft["first_trip_times"][day][shift][order] = normalized
            else:
                draft["first_trip_times"][day][shift].pop(order, None)
        existing_index = next((i for i, route in enumerate(routes_state["routes"]) if route["id"] == draft["id"]), None)
        if existing_index is None:
            routes_state["routes"].append(draft)
            if not routes_state["default_route_id"]:
                routes_state["default_route_id"] = draft["id"]
        else:
            routes_state["routes"][existing_index] = draft
        for date_key, info in USER_SCHEDULES.items():
            if info.get("route_id") != draft["id"] or info.get("start_time_override") is True:
                continue
            day_type = day_type_for_date(date_key, lambda key: bool(get_holiday_name(key)))
            info["route_number"] = draft["route_number"]
            info["start_time"] = first_trip_time(draft, day_type, info.get("status", ""), info.get("order_no", ""))
        sync_input_route_from_default()
        page.run_task(save_routes)
        page.run_task(save_all_to_client_storage)
        page.run_task(reconcile_alarms, "route_updated")
        rebuild_interface()
        show_route_list()

    # 입사일 입력란은 평상시에 숨기고 입력/수정 Dialog에서만 표시한다.
    join_date_field = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, 
        label="입사일 (숫자 8자리)", hint_text="YYYYMMDD  예: 20200501",
        value="", text_size=14, width=260, height=50,
        keyboard_type=ft.KeyboardType.NUMBER,
    )
    join_date_message = ft.Text("", size=11, color=GREEN)
    join_date_dialog = ft.AlertDialog(modal=True)

    def sanitize_join_date_input(e=None):
        digits = "".join(ch for ch in (join_date_field.value or "") if ch.isdigit())[:8]
        if join_date_field.value != digits:
            join_date_field.value = digits
            join_date_field.update()

    join_date_field.on_change = sanitize_join_date_input

    def close_join_date_dialog(e=None):
        page.pop_dialog()

    async def save_join_date(e=None):
        raw = "".join(ch for ch in (join_date_field.value or "") if ch.isdigit())
        if len(raw) != 8:
            join_date_field.error_text = "입사일을 숫자 8자리(YYYYMMDD)로 입력하세요."
            page.update()
            return
        value = f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
        try:
            if parse_join_date(value) > datetime.now(KST).date():
                raise ValueError("입사일은 오늘 이후로 설정할 수 없습니다.")
        except ValueError as error:
            join_date_field.error_text = str(error)
            join_date_message.value = ""
            page.update()
            return
        try:
            await page.shared_preferences.set(STORAGE_JOIN_DATE_KEY, value)
        except Exception:
            join_date_field.error_text = "저장하지 못했습니다. 다시 시도해 주세요."
            page.update()
            return
        join_date_state["value"] = value
        join_date_field.value = value
        join_date_field.error_text = None
        join_date_message.value = "입사일을 저장했습니다."
        page.pop_dialog()
        rebuild_settings_view()
        rebuild_interface()

    async def delete_join_date(e=None):
        await page.shared_preferences.remove(STORAGE_JOIN_DATE_KEY)
        join_date_state["value"] = ""
        join_date_field.value = ""
        join_date_field.error_text = None
        join_date_message.value = "입사일을 삭제했습니다."
        page.pop_dialog()
        rebuild_settings_view()
        rebuild_interface()

    def open_join_date_dialog(e=None):
        current_value = join_date_state["value"]
        join_date_field.value = current_value.replace("-", "") if current_value else ""
        join_date_field.error_text = None
        join_date_dialog.title = ft.Text(
            "입사일 수정" if current_value else "입사일 입력",
            size=16, weight="w600", color=TEXT,
        )
        join_date_dialog.content = ft.Container(
            content=ft.Column([
                join_date_field,
                ft.Text("하이픈 없이 숫자 8자리만 입력하세요.  예: 20200501", size=11, color=TEXT_SOFT),
            ], spacing=8, tight=True),
            width=270,
        )
        buttons = []
        if current_value:
            buttons.append(ft.TextButton(
                "삭제", style=ft.ButtonStyle(color=RED),
                on_click=lambda e: page.run_task(delete_join_date),
            ))
        buttons.extend([
            ft.TextButton("취소", style=ft.ButtonStyle(color=TEXT_SOFT), on_click=close_join_date_dialog),
            ft.TextButton("저장", style=ft.ButtonStyle(color=BLUE), on_click=lambda e: page.run_task(save_join_date)),
        ])
        join_date_dialog.actions = [ft.Row(
            controls=buttons, alignment=ft.MainAxisAlignment.END, spacing=8,
        )]
        page.show_dialog(join_date_dialog)

    # 💾 백업 / 복원 -------------------------------------------------------
    def collect_backup_data():
        return normalize_backup_data({
            "schedules": USER_SCHEDULES,
            "memos": DATE_MEMOS,
            "mangeun_targets": MANGEUN_TARGETS,
            "work_pattern": pattern_state,
            "routes": routes_state,
            "input_data": input_data_state,
            "phonebook": PHONEBOOK_LIST,
            "emergency": EMERGENCY_LIST,
            "alarm_settings": alarm_settings_state,
            "join_date": join_date_state["value"],
            "events": EVENT_LIST,
        })

    def apply_backup_data(data):
        # 여러 화면 함수가 같은 객체를 참조하므로 새로 대입하지 않고 내용만 바꾼다.
        for target, name in (
            (USER_SCHEDULES, "schedules"), (DATE_MEMOS, "memos"),
            (MANGEUN_TARGETS, "mangeun_targets"), (pattern_state, "work_pattern"),
            (routes_state, "routes"), (input_data_state, "input_data"),
            (alarm_settings_state, "alarm_settings"),
        ):
            target.clear()
            target.update(data[name])
        PHONEBOOK_LIST[:] = data["phonebook"]
        EMERGENCY_LIST[:] = data["emergency"]
        EVENT_LIST[:] = data["events"]
        join_date_state["value"] = data["join_date"]
        join_date_message.value = ""

    async def store_backup_data():
        await save_all_to_client_storage()
        await save_routes()
        await save_alarm_settings()
        await save_events()
        if join_date_state["value"]:
            await page.shared_preferences.set(STORAGE_JOIN_DATE_KEY, join_date_state["value"])
        else:
            await page.shared_preferences.remove(STORAGE_JOIN_DATE_KEY)

    def show_backup_message(title, message):
        page.show_dialog(ft.AlertDialog(
            title=ft.Text(title, size=16, weight="w600", color=TEXT),
            content=ft.Text(message, size=13),
            actions=[ft.TextButton("확인", on_click=lambda e: page.pop_dialog())],
        ))

    async def save_backup_file(e=None):
        try:
            now = datetime.now(KST)
            path = await file_picker.save_file(
                dialog_title="백업 파일 저장", file_name=backup_file_name(now),
                src_bytes=build_backup(collect_backup_data(), now, get_current_app_version()),
            )
        except Exception as exc:
            print(f"[Backup] save failed: {exc}", flush=True)
            show_backup_message("백업 실패", "백업 파일을 저장하지 못했습니다. 다시 시도해 주세요.")
            return
        # 웹은 저장 위치를 알려주지 않고, 앱에서 경로가 없으면 사용자가 취소한 것이다.
        if path or page.web:
            show_backup_message("백업 완료", "백업 파일을 저장했습니다.\n연락처가 들어 있으니 다른 사람에게 보내지 마세요.")

    async def store_auto_backup_state():
        await page.shared_preferences.set(STORAGE_AUTO_BACKUP_KEY, json.dumps(auto_backup_state))

    async def run_auto_backup():
        """일주일에 한 번 다운로드 폴더에 백업한다. 실패하면 다음에 앱을 열 때 다시 한다."""
        if alarm_service is None or auto_backup_runtime["busy"] or not auto_backup_runtime["supported"]:
            return
        auto_backup_runtime["busy"] = True
        try:
            now = datetime.now(KST)
            data = collect_backup_data()
            kept = None
            if auto_backup_state["enabled"] and auto_backup_state["last"]:
                # 사용자가 모르고 지웠으면 일주일을 기다리지 않고 바로 다시 만든다.
                kept = (await alarm_service.count_backup_files()).get("count")
            if not auto_backup_due(auto_backup_state, data, now, kept):
                return
            result = await alarm_service.save_backup_file(
                auto_backup_file_name(now),
                build_backup(data, now, get_current_app_version()).decode("utf-8"), AUTO_BACKUP_KEEP,
            )
            if not result.get("supported"):
                auto_backup_runtime["supported"] = False
            else:
                auto_backup_state.update(last=now.isoformat(timespec="seconds"), failed=False)
                await store_auto_backup_state()
        except Exception as exc:
            print(f"[Backup] auto backup failed: {exc}", flush=True)
            auto_backup_state["failed"] = True
        finally:
            auto_backup_runtime["busy"] = False
        rebuild_settings_view()
        if settings_menu_popup_layer.visible and settings_menu_state["build"] is build_backup_menu:
            refresh_settings_menu_popup()
        page.update()

    async def toggle_auto_backup(e):
        auto_backup_state["enabled"] = bool(e.control.value)
        await store_auto_backup_state()
        refresh_settings_menu_popup()
        rebuild_settings_view()
        page.update()
        await run_auto_backup()

    def auto_backup_summary():
        if not auto_backup_runtime["supported"]:
            return None
        if not auto_backup_state["enabled"]:
            return "자동 꺼짐"
        if auto_backup_state["failed"]:
            return "자동 백업 실패"
        return f"자동 {datetime.fromisoformat(auto_backup_state['last']):%m.%d}" if auto_backup_state["last"] else "자동 켜짐"

    def build_auto_backup_section():
        if not auto_backup_runtime["supported"]:
            return [ft.Text(
                "이 기기에서는 자동 백업을 할 수 없습니다. 가끔 백업하기를 눌러 주세요.", size=12, color=TEXT_SOFT,
            )]
        if auto_backup_state["failed"]:
            note, color = "지난 자동 백업에 실패했습니다. 앱을 다시 열 때 또 시도합니다.", RED
        elif auto_backup_state["last"]:
            note, color = f"마지막 자동 백업: {datetime.fromisoformat(auto_backup_state['last']):%Y.%m.%d %H:%M}", TEXT
        else:
            note, color = "아직 자동으로 백업한 적이 없습니다.", TEXT_SOFT
        return [
            ft.Row([
                ft.Text("일주일마다 자동 백업", size=14, weight="w500", color=TEXT, expand=True),
                ft.Switch(value=auto_backup_state["enabled"], active_color=BLUE, on_change=toggle_auto_backup),
            ], vertical_alignment="center"),
            ft.Text(note, size=12, color=color),
            ft.Text(
                f"내 파일 → 다운로드 → 버스캘린더 폴더에 최근 {AUTO_BACKUP_KEEP}개를 남깁니다. "
                "앱을 지워도 남아 있습니다. 연락처가 들어 있으니 다른 사람에게 보내지 마세요.",
                size=11, color=TEXT_SOFT,
            ),
        ]

    async def pick_backup_file(e=None):
        try:
            files = await file_picker.pick_files(
                dialog_title="백업 파일 선택", with_data=True, cancel_upload_on_window_blur=False,
            )
            if not files:
                return
            before = collect_backup_data()
            data, created_at = parse_backup(files[0].bytes, before["events"])
        except BackupError as exc:
            show_backup_message("복원할 수 없습니다", str(exc))
            return
        except Exception as exc:
            print(f"[Backup] open failed: {exc}", flush=True)
            show_backup_message("복원할 수 없습니다", "파일을 읽지 못했습니다. 다시 시도해 주세요.")
            return
        made = f"{created_at:%Y.%m.%d %H:%M}에 만든 백업" if created_at else "만든 날짜를 알 수 없는 백업"
        show_restore_confirm("이 백업으로 복원할까요?", made, "백업", before, data, undo=False)

    def ask_undo_restore(e=None):
        try:
            before = collect_backup_data()
            data, _ = parse_backup(restore_undo_state["value"].encode("utf-8"), before["events"])
        except BackupError as exc:
            show_backup_message("되돌릴 수 없습니다", str(exc))
            return
        show_restore_confirm(
            "복원·초기화 전으로 되돌릴까요?", "그 뒤에 입력한 내용은 사라집니다.",
            "되돌릴 내용", before, data, undo=True,
        )

    def show_restore_confirm(title, note, new_label, before, data, undo):
        def row(name, old, new, header=False):
            new_color = TEXT_SOFT if header else (RED if old != new else TEXT)
            return ft.Row([
                ft.Text(name, size=12, color=TEXT_SOFT, expand=4),
                ft.Text(old, size=12, expand=5, weight="w500" if header else "normal", color=TEXT_SOFT if header else TEXT),
                ft.Text(new, size=12, expand=5, weight="w500" if header or old != new else "normal", color=new_color),
            ], spacing=4)

        rows = [row("", "지금", new_label, header=True)]
        rows += [row(name, old, new) for (name, old), (_, new) in zip(summarize(before), summarize(data))]

        async def confirm(e):
            page.pop_dialog()
            await run_restore(before, data, undo)

        page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text(title, size=16, weight="w600", color=TEXT),
            content=ft.Container(content=ft.Column([
                ft.Text(note, size=12, color=TEXT_SOFT),
                *rows,
                ft.Text("지금 앱에 있는 내용은 모두 바뀝니다.", size=12, weight="w500", color=RED),
            ], spacing=8, tight=True), width=300),
            scrollable=True,
            actions=[
                ft.TextButton("취소", on_click=lambda e: page.pop_dialog()),
                flat_button("되돌리기" if undo else "복원", bgcolor=RED_BG, color="white", on_click=confirm),
            ],
        ))

    async def remember_before_change(before):
        """복원이나 초기화 직전 내용을 하나 남겨 두어 되돌릴 수 있게 한다."""
        undo_text = build_backup(before, datetime.now(KST), get_current_app_version()).decode("utf-8")
        await page.shared_preferences.set(STORAGE_RESTORE_UNDO_KEY, undo_text)
        restore_undo_state["value"] = undo_text

    async def run_restore(before, data, undo):
        try:
            if not undo:
                # 덮어쓰기 전에 지금 내용을 먼저 저장해 두어야 되돌릴 수 있다.
                await remember_before_change(before)
            apply_backup_data(data)
            await store_backup_data()
            if undo:
                await page.shared_preferences.remove(STORAGE_RESTORE_UNDO_KEY)
                restore_undo_state["value"] = ""
            title = "되돌리기 완료" if undo else "복원 완료"
            message = "이전 내용으로 되돌렸습니다." if undo else "백업 내용으로 복원했습니다."
        except Exception as exc:
            print(f"[Backup] restore failed: {exc}", flush=True)
            title, message = "복원 실패", "저장하지 못해 이전 내용을 그대로 두었습니다."
            apply_backup_data(before)
            try:
                await store_backup_data()
            except Exception as rollback_exc:
                print(f"[Backup] rollback failed: {rollback_exc}", flush=True)
                message = "저장하지 못했습니다. 앱을 다시 열어 내용을 확인해 주세요."
        await reconcile_alarms("backup_restored")
        rebuild_settings_view()
        rebuild_interface()
        show_backup_message(title, message)

    def backup_button(label, color, on_click):
        return flat_button(
            label, on_click=on_click, bgcolor=color, color=TEXT if color == SOFT_BUTTON else "white", expand=1, height=36,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=5), padding=0),
        )

    # 설정 메뉴 팝업: 연차계산과 백업 복원은 메뉴를 눌렀을 때만 내용을 보여준다.
    settings_menu_state = {"build": None}

    def close_settings_menu_popup(e=None):
        settings_menu_popup_layer.visible = False
        page.update()

    def refresh_settings_menu_popup():
        settings_menu_popup_layer.content = make_full_width_sheet(
            ft.Column([
                *settings_menu_state["build"](),
                flat_button("닫기", bgcolor=SOFT_BG, color=TEXT, on_click=close_settings_menu_popup),
            ], spacing=10, tight=True, horizontal_alignment="stretch"),
            top=45,
        )

    def open_settings_menu_popup(build):
        settings_menu_state["build"] = build
        refresh_settings_menu_popup()
        settings_menu_popup_layer.visible = True
        page.update()

    def build_annual_leave_menu():
        value = join_date_state["value"]
        controls = [
            ft.Text("연차계산", size=16, weight="w600", color=TEXT),
            ft.Row([
                ft.Text(f"입사일: {value.replace('-', '.') if value else '미설정'}", size=15, weight="w500", expand=True),
                flat_button(
                    "수정" if value else "입력", on_click=open_join_date_dialog,
                    bgcolor=BLUE_BG, color="white", width=72, height=36,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=5), padding=0),
                ),
            ], vertical_alignment="center", spacing=8),
            ft.Text("입사일 기준 자동 계산 · 미설정 시 기본 15일", size=11, color=TEXT_SOFT),
        ]
        if join_date_message.value:
            controls.append(join_date_message)
        return controls

    def open_annual_leave_menu(e=None):
        join_date_message.value = ""
        open_settings_menu_popup(build_annual_leave_menu)

    def build_backup_menu():
        controls = [
            ft.Text("백업 복원", size=16, weight="w600", color=TEXT),
            ft.Text("근무·메모·일정·패턴·노선·연락처·알람 설정을 파일 하나로 저장합니다.", size=11, color=TEXT_SOFT),
            ft.Row([
                backup_button("백업하기", BLUE_BG, lambda e: page.run_task(save_backup_file)),
                backup_button("복원하기", SOFT_BUTTON, lambda e: page.run_task(pick_backup_file)),
            ], spacing=8),
            *build_auto_backup_section(),
        ]
        if restore_undo_state["value"]:
            controls.append(ft.TextButton(
                "마지막 복원·초기화 되돌리기", on_click=ask_undo_restore, style=ft.ButtonStyle(color=RED),
            ))
        return controls

    def build_theme_menu():
        def choice_row(value, note):
            async def choose(e):
                theme_state["value"] = value
                page.theme_mode = ft.ThemeMode(value)
                rebuild_settings_view()
                await page.shared_preferences.set(STORAGE_THEME_KEY, value)

            selected = theme_state["value"] == value
            return ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(THEME_LABELS[value], size=15, weight="w500", color=TEXT),
                        ft.Text(note, size=11, color=TEXT_SOFT),
                    ], spacing=1, tight=True, expand=True),
                    ft.Icon(ft.Icons.CHECK_CIRCLE if selected else ft.Icons.RADIO_BUTTON_UNCHECKED,
                            size=20, color=BLUE if selected else TEXT_FAINT),
                ], vertical_alignment="center"),
                padding=ft.Padding.symmetric(horizontal=14, vertical=10), bgcolor=ROW, border_radius=8,
                on_click=choose,
            )

        return [
            ft.Text("화면 테마", size=16, weight="w600", color=TEXT),
            choice_row("light", "늘 밝은 화면"),
            choice_row("dark", "늘 어두운 화면. 밤이나 새벽에 눈이 덜 부십니다."),
            choice_row("system", "휴대폰의 다크 모드 설정을 따라 바뀝니다."),
        ]

    def widget_preview():
        """고른 바탕이 밝은 배경과 어두운 배경에서 어떻게 보이는지 보여준다. 글자색은 위젯과 같은 규칙으로 고른다."""
        background = "#1B2026" if widget_style_state["dark"] else "#FFFFFF"
        transparency = widget_style_state["transparency"]

        def sample(wallpaper):
            light = widget_light_text(background, transparency, wallpaper)
            shadow = ft.BoxShadow(blur_radius=4, color="#CC000000", offset=ft.Offset(0, 1)) if light else None
            def text(value, size, color, **kwargs):
                return ft.Text(value, size=size, style=ft.TextStyle(color=color, shadow=shadow), **kwargs)
            return ft.Container(
                content=ft.Container(
                    content=ft.Row([
                        ft.Column([
                            text("내일", 12, "#FFFFFF" if light else "#374151"),
                            text("오전", 17, "#BAD8FF" if light else "#365D8F", weight="w500"),
                        ], spacing=0, tight=True, expand=True),
                        text("06:00", 25, "#FFFFFF" if light else "#111827", weight="w500"),
                    ], vertical_alignment="center"),
                    bgcolor=ft.Colors.with_opacity(1 - transparency / 100, background),
                    border_radius=16, padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                ),
                bgcolor=wallpaper, expand=1, padding=10,
            )

        return ft.Row([sample("#C9DCEB"), sample("#35424F")], spacing=0, height=84, vertical_alignment="stretch")

    async def save_widget_style():
        await page.shared_preferences.set(STORAGE_WIDGET_STYLE_KEY, json.dumps(widget_style_state))
        rebuild_settings_view()
        if alarm_service is not None:
            await update_work_widget()

    def build_widget_menu():
        preview = ft.Container(content=widget_preview(), border_radius=8, clip_behavior=ft.ClipBehavior.HARD_EDGE)
        value_text = ft.Text(f"{widget_style_state['transparency']}%", size=14, weight="w500", color=TEXT)

        def change_transparency(e):
            widget_style_state["transparency"] = round(float(e.control.value) / 10) * 10
            value_text.value = f"{widget_style_state['transparency']}%"
            preview.content = widget_preview()
            page.update()

        async def finish_transparency(e):
            change_transparency(e)
            await save_widget_style()

        def color_button(label, dark):
            async def choose(e):
                widget_style_state["dark"] = dark
                await save_widget_style()
            return backup_button(label, BLUE_BG if widget_style_state["dark"] is dark else SOFT_BUTTON, choose)

        return [
            ft.Text("홈 화면 위젯", size=16, weight="w600", color=TEXT),
            preview,
            ft.Row([ft.Text("투명도", size=14, color=TEXT, expand=True), value_text]),
            ft.Slider(
                min=0, max=100, divisions=10, value=widget_style_state["transparency"], active_color=BLUE,
                on_change=change_transparency, on_change_end=finish_transparency,
            ),
            ft.Text("바탕색", size=14, color=TEXT),
            ft.Row([color_button("흰색", False), color_button("검정", True)], spacing=8),
            ft.Text("글자색은 배경 사진의 밝기에 맞춰 자동으로 바뀝니다. "
                    "배경 사진을 바꾼 뒤에는 앱을 한 번 열어 주세요.", size=11, color=TEXT_SOFT),
        ]

    def device_calendar_summary():
        if not device_calendar_settings["enabled"]:
            return "사용 안 함"
        return "권한 필요" if device_calendar_state["granted"] is False else "사용 중"

    def index_device_events():
        state = device_calendar_state
        if state["window"] is None:
            return
        first, last = state["window"]
        state["days"] = index_events(
            state["raw"], state["calendars"], device_calendar_settings["choices"], first, last, KST)

    def show_device_events():
        """새로 읽은 구글 일정을 달력과 열려 있는 날짜 창, 설정 메뉴에 반영한다."""
        rebuild_interface()
        refresh_event_summary()
        rebuild_settings_view()

    async def load_device_calendar():
        state = device_calendar_state
        if alarm_service is None or not device_calendar_settings["enabled"]:
            return
        state["request"] += 1
        request = state["request"]
        # 실패해도 같은 달을 계속 다시 읽지 않도록 먼저 기록한다.
        window = state["window"] = month_window(current["year"], current["month"])
        try:
            result = await alarm_service.read_device_calendar(*query_range(*window, KST))
        except Exception as exc:
            print(f"[DeviceCalendar] read failed: {type(exc).__name__}", flush=True)
            result = None
        # 기다리는 동안 달을 넘겼거나 기능을 껐으면 늦게 온 결과는 버린다.
        if request != state["request"] or not device_calendar_settings["enabled"]:
            return
        if result is None:
            state["message"] = "구글 일정을 읽지 못했습니다. 다시 읽기를 눌러 주세요."
        else:
            state["message"] = ""
            state["granted"] = result.get("granted") is True
            state["raw"] = result.get("events") or []
            state["calendars"] = normalize_calendars(result.get("calendars"))
            index_device_events()
        show_device_events()

    def ensure_device_calendar():
        """보고 있는 달을 아직 읽지 않았으면 읽는다."""
        if alarm_service is None or not device_calendar_settings["enabled"]:
            return
        if device_calendar_state["window"] != month_window(current["year"], current["month"]):
            page.run_task(load_device_calendar)

    async def enable_device_calendar(e=None):
        try:
            result = await alarm_service.request_calendar_permission()
        except Exception as exc:
            print(f"[DeviceCalendar] permission failed: {type(exc).__name__}", flush=True)
            result = {}
        device_calendar_state["granted"] = result.get("granted") is True
        if device_calendar_state["granted"]:
            device_calendar_settings["enabled"] = True
            await save_device_calendar_settings()
            await load_device_calendar()
        else:
            rebuild_settings_view()

    async def disable_device_calendar(e=None):
        device_calendar_settings["enabled"] = False
        device_calendar_state.update({"window": None, "raw": [], "days": {}, "message": ""})
        device_calendar_state["request"] += 1
        await save_device_calendar_settings()
        show_device_events()

    async def toggle_device_calendar(calendar_id, selected):
        device_calendar_settings["choices"][calendar_id] = bool(selected)
        index_device_events()
        await save_device_calendar_settings()
        show_device_events()

    def build_device_calendar_menu():
        state, gray = device_calendar_state, TEXT_SOFT
        controls = [ft.Text("구글 일정", size=16, weight="w600", color=TEXT)]
        if alarm_service is None:
            return controls + [ft.Text("안드로이드 앱에서만 사용할 수 있습니다.", size=13, color=gray)]
        if state["granted"] is False:
            return controls + [
                ft.Text("캘린더 권한이 꺼져 있어 구글 일정을 볼 수 없습니다.", size=13, color=RED),
                ft.Text("권한 창이 나오지 않으면 앱 정보를 열어 권한 → 캘린더 → 허용을 눌러 주세요.", size=12, color=gray),
                ft.Row([
                    backup_button("권한 허용", BLUE_BG, lambda e: page.run_task(enable_device_calendar)),
                    backup_button("앱 정보 열기", SOFT_BUTTON, lambda e: page.run_task(alarm_service.open_app_settings)),
                ], spacing=8),
            ]
        if not device_calendar_settings["enabled"]:
            return controls + [
                ft.Text("휴대폰에 있는 구글 일정을 버스캘린더에 함께 보여줍니다.", size=13, color=TEXT),
                ft.Text("보기만 하며 구글 일정을 바꾸지 않습니다. 읽은 일정은 이 휴대폰 밖으로 보내지 않습니다.", size=11, color=gray),
                ft.Row([backup_button("사용하기", BLUE_BG, lambda e: page.run_task(enable_device_calendar))]),
            ]
        rows = [
            ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(item["name"], size=14, weight="w500", color=TEXT,
                                no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Text(item["account"], size=11, color=gray, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                    ], spacing=0, tight=True, expand=True),
                    ft.Switch(
                        value=is_selected(item, device_calendar_settings["choices"]),
                        active_color=GREEN,
                        on_change=lambda e, key=item["id"]: page.run_task(toggle_device_calendar, key, e.control.value),
                    ),
                ], spacing=8, vertical_alignment="center"),
                padding=ft.Padding.symmetric(horizontal=10, vertical=2), border_radius=8, bgcolor=PANEL,
                border=ft.Border.all(1, LINE),
            ) for item in state["calendars"]
        ]
        if rows:
            controls.append(ft.Text("달력에 보여줄 캘린더를 고르세요.", size=12, color=gray))
            controls.append(ft.Column(
                rows, spacing=6, tight=True, horizontal_alignment="stretch",
                **({"scroll": ft.ScrollMode.AUTO, "height": 320} if len(rows) > 5 else {}),
            ))
        if state["message"]:
            controls.append(ft.Text(state["message"], size=12, color=RED))
        elif state["granted"] and not any(item["google"] for item in state["calendars"]):
            controls.append(ft.Text(
                "휴대폰에서 구글 캘린더를 찾지 못했습니다. 휴대폰 설정의 구글 계정에서 캘린더 동기화를 켠 뒤 다시 읽어 주세요.",
                size=12, color=RED))
        controls.append(ft.Row([
            backup_button("다시 읽기", BLUE_BG, lambda e: page.run_task(load_device_calendar)),
            backup_button("사용 안 함", SOFT_BUTTON, lambda e: page.run_task(disable_device_calendar)),
        ], spacing=8))
        return controls

    async def save_work_export_settings():
        await page.shared_preferences.set(
            STORAGE_WORK_EXPORT_KEY, json.dumps(work_export_settings, ensure_ascii=False))

    def show_work_export(message=None, error=False, view=None):
        if message is not None:
            work_export_state.update({"message": message, "error": error})
        if view is not None:
            work_export_state["view"] = view
        rebuild_settings_view()

    def work_export_summary():
        if not work_export_settings["enabled"]:
            return "사용 안 함"
        return "확인 필요" if work_export_state["error"] else "사용 중"

    async def read_work_calendar():
        """버스근무 캘린더를 읽는다. 쓸 수 없는 상태면 이유를 화면에 남기고 None을 돌려준다."""
        result = await alarm_service.read_work_calendar()
        calendar_info = result.get("calendar") if isinstance(result, dict) else None
        work_export_state["calendar"] = calendar_info
        if result.get("granted") is not True:
            show_work_export("캘린더 권한이 꺼져 있습니다. 아래 버튼을 눌러 허용해 주세요.", True)
        elif not calendar_info:
            show_work_export(f"휴대폰에서 '{CALENDAR_NAME}' 캘린더를 찾지 못했습니다.", True)
        elif not calendar_info.get("sync"):
            show_work_export(
                f"'{CALENDAR_NAME}' 캘린더의 동기화가 꺼져 있습니다. 구글 캘린더 앱 설정에서 켜 주세요.", True)
        else:
            return result
        return None

    async def wait_for_work_calendar():
        """새로 만든 캘린더가 휴대폰에 아직 없으면 동기화를 요청하고 최대 1분 기다린다."""
        if ((await alarm_service.read_work_calendar()) or {}).get("calendar"):
            return
        show_work_export("구글과 캘린더 목록을 맞추는 중입니다. 1분까지 걸릴 수 있습니다.", False)
        if not (await alarm_service.request_calendar_sync()).get("accounts"):
            return
        for _ in range(30):
            await asyncio.sleep(2)
            if ((await alarm_service.read_work_calendar()) or {}).get("calendar"):
                return

    def current_work_plan(existing):
        first, last = export_window(datetime.now(KST).date())
        entries = build_entries(first, last, get_effective_day_info, departure_for)
        return entries, plan_changes(entries, existing, first, last)

    async def sync_work_export(reason="manual"):
        """버스캘린더 근무를 기준으로 구글 버스근무 캘린더를 맞춘다."""
        state = work_export_state
        if alarm_service is None or not work_export_settings["enabled"]:
            return
        if state["running"]:
            state["again"] = reason
            return
        state["running"] = True
        try:
            result = await read_work_calendar()
            if result is None:
                return
            if result["calendar"]["id"] != work_export_settings["calendar_id"]:
                # 계정이 바뀌면 다른 사람 캘린더일 수 있으므로 확인 없이 쓰지 않는다.
                work_export_settings.update({"enabled": False, "calendar_id": ""})
                await save_work_export_settings()
                show_work_export(f"'{CALENDAR_NAME}' 캘린더가 바뀌었습니다. 다시 시작해 주세요.", True)
                return
            entries, plan = current_work_plan(result.get("events") or [])
            if not entries and plan["deletes"] and reason in ("app_start", "app_resumed"):
                # 앱 자료를 읽지 못해 비어 보일 수도 있으므로 켜자마자 전부 지우지 않는다.
                show_work_export("버스캘린더에 근무가 없어 구글의 근무를 그대로 두었습니다.", True)
                return
            if change_count(plan):
                await alarm_service.write_work_calendar(work_export_settings["calendar_id"], plan)
                result = await read_work_calendar()
                if result is None:
                    return
            state["count"] = len(entries)
            state["waiting"] = sum(1 for event in result.get("events") or [] if not event.get("uploaded"))
            state["synced_at"] = datetime.now(KST).strftime("%m/%d %H:%M")
            show_work_export("", False)
        except Exception as exc:
            print(f"[WorkExport] sync failed reason={reason}: {type(exc).__name__}", flush=True)
            show_work_export("구글 캘린더에 반영하지 못했습니다. 잠시 뒤 지금 반영을 눌러 주세요.", True)
        finally:
            state["running"] = False
            again, state["again"] = state["again"], None
            if again is not None:
                page.run_task(sync_work_export, again)

    async def prepare_work_export(e=None):
        """처음 내보내기 전에 권한과 캘린더를 확인하고 몇 건을 넣는지 보여준다."""
        if work_export_state["preparing"]:
            return
        work_export_state["preparing"] = True
        try:
            permission = await alarm_service.request_calendar_permission(write=True)
            if permission.get("granted") is not True:
                show_work_export("캘린더 권한을 허용해야 내보낼 수 있습니다.", True, "")
                return
            await wait_for_work_calendar()
            result = await read_work_calendar()
            if result is None:
                return
            if work_export_settings["enabled"]:
                await sync_work_export("permission")
                return
            entries, _ = current_work_plan(result.get("events") or [])
            work_export_state["count"] = len(entries)
            if entries:
                show_work_export("", False, "confirm")
            else:
                show_work_export("내보낼 근무가 없습니다. 달력에 근무를 먼저 입력해 주세요.", True, "")
        except Exception as exc:
            print(f"[WorkExport] prepare failed: {type(exc).__name__}", flush=True)
            show_work_export("캘린더를 확인하지 못했습니다. 다시 시도해 주세요.", True, "")
        finally:
            work_export_state["preparing"] = False

    async def start_work_export(e=None):
        if not work_export_state["calendar"]:
            return
        work_export_settings.update({"enabled": True, "calendar_id": work_export_state["calendar"]["id"]})
        await save_work_export_settings()
        show_work_export("구글 캘린더에 넣는 중입니다.", False, "")
        await sync_work_export("start")

    async def stop_work_export(e=None):
        work_export_settings.update({"enabled": False, "calendar_id": ""})
        await save_work_export_settings()
        show_work_export("내보내기를 껐습니다. 이미 넣은 근무는 구글에 남아 있습니다.", False, "")

    async def delete_exported_work(e=None):
        """앱이 넣은 근무만 구글에서 모두 지우고 내보내기를 끈다."""
        work_export_settings.update({"enabled": False, "calendar_id": ""})
        await save_work_export_settings()
        try:
            result = await read_work_calendar()
            if result is None:
                show_work_export(view="")
                return
            plan = plan_delete_all(result.get("events") or [])
            if change_count(plan):
                await alarm_service.write_work_calendar(result["calendar"]["id"], plan)
            show_work_export(f"구글에서 근무 {change_count(plan)}건을 지우고 내보내기를 껐습니다.", False, "")
        except Exception as exc:
            print(f"[WorkExport] delete failed: {type(exc).__name__}", flush=True)
            show_work_export("구글의 근무를 지우지 못했습니다. 다시 시도해 주세요.", True, "")

    def open_work_export_menu(e=None):
        work_export_state["view"] = ""
        if not work_export_settings["enabled"]:
            work_export_state.update({"message": "", "error": False})
        open_settings_menu_popup(build_work_export_menu)

    def build_work_export_menu():
        state, gray = work_export_state, TEXT_SOFT
        def run(action):
            return lambda e: page.run_task(action)
        controls = [ft.Text("근무 내보내기", size=16, weight="w600", color=TEXT)]
        if alarm_service is None:
            return controls + [ft.Text("안드로이드 앱에서만 사용할 수 있습니다.", size=13, color=gray)]
        first, last = export_window(datetime.now(KST).date())
        period = f"{first.strftime('%Y.%m.%d')} ~ {last.strftime('%Y.%m.%d')}"
        account = (state["calendar"] or {}).get("account", "")
        if state["view"] == "confirm":
            return controls + [
                ft.Text(f"구글 '{CALENDAR_NAME}' 캘린더에 근무 {state['count']}건을 넣을까요?", size=14, weight="w500", color=TEXT),
                ft.Text(f"계정: {account}\n기간: {period}", size=12, color=TEXT_MID),
                ft.Text("근무·첫탕·차고지·노선만 넣고 메모와 개인 일정은 넣지 않습니다. 이후 근무를 바꾸면 자동으로 반영됩니다.", size=11, color=gray),
                ft.Row([
                    backup_button("내보내기", BLUE_BG, run(start_work_export)),
                    backup_button("취소", SOFT_BUTTON, lambda e: show_work_export("", False, "")),
                ], spacing=8),
            ]
        if state["view"] == "delete":
            return controls + [
                ft.Text(f"구글 '{CALENDAR_NAME}' 캘린더에서 앱이 넣은 근무를 모두 지울까요?", size=14, weight="w500", color=RED),
                ft.Text("버스캘린더의 근무는 그대로 있습니다. 내보내기도 함께 꺼집니다.", size=12, color=gray),
                ft.Row([
                    backup_button("모두 지우기", RED_BG, run(delete_exported_work)),
                    backup_button("취소", SOFT_BUTTON, lambda e: show_work_export(view="")),
                ], spacing=8),
            ]
        message = ([ft.Text(state["message"], size=12, color=RED if state["error"] else GREEN)]
                   if state["message"] else [])
        guide = []
        if state["error"] and "찾지 못했습니다" in state["message"]:
            guide = [ft.Text(
                "1. PC나 휴대폰 인터넷에서 calendar.google.com을 PC 화면으로 엽니다.\n"
                "2. 왼쪽 '다른 캘린더' 옆 + → 새 캘린더 만들기를 누릅니다.\n"
                f"3. 이름을 {CALENDAR_NAME}(띄어쓰기 없이)로 만듭니다.\n"
                "4. 이미 만들었다면 휴대폰 설정 → 계정 관리 → 구글 계정 → 계정 동기화 → 지금 동기화를 누른 뒤 다시 눌러 주세요.", size=12, color=TEXT_MID)]
        if not work_export_settings["enabled"]:
            return controls + [
                ft.Text(f"근무와 첫탕 시간을 구글 '{CALENDAR_NAME}' 캘린더에 자동으로 넣습니다.", size=13, color=TEXT),
                ft.Text("다른 구글 일정은 건드리지 않습니다. 근무 수정은 버스캘린더에서만 하세요.", size=11, color=gray),
                *message, *guide,
                ft.Row([backup_button("시작하기", BLUE_BG, run(prepare_work_export))]),
            ]
        if state["synced_at"]:
            controls.append(ft.Text(
                f"근무 {state['count']}건 · 마지막 반영 {state['synced_at']}", size=13, weight="w500", color=TEXT))
        controls.append(ft.Text(f"{f'계정: {account}' if account else ''}\n기간: {period}".strip(), size=12, color=TEXT_MID))
        if state["waiting"] and not state["error"]:
            controls.append(ft.Text(
                f"{state['waiting']}건은 구글로 올라가는 중입니다. 인터넷에 연결되어 있으면 곧 올라갑니다.", size=12, color=AMBER))
        return controls + message + guide + [
            ft.Row([
                backup_button("지금 반영", BLUE_BG, run(prepare_work_export)),
                backup_button("내보내기 끄기", SOFT_BUTTON, run(stop_work_export)),
            ], spacing=8),
            ft.TextButton("구글에서 근무 모두 지우기", on_click=lambda e: show_work_export(view="delete"),
                          style=ft.ButtonStyle(color=RED)),
        ]

    def settings_menu_row(icon, title, on_click, summary=None, note=None):
        """설정 메뉴 한 줄. 모든 메뉴가 같은 모양을 쓴다. summary는 오른쪽, note는 제목 아래에 쓴다."""
        if isinstance(summary, str):
            summary = ft.Text(summary, size=12, color=TEXT_SOFT)
        return ft.Container(
            content=ft.Row([
                ft.Icon(icon, size=20, color=TEXT_SOFT),
                ft.Column([
                    ft.Text(title, size=14, color=TEXT), *([note] if note else []),
                ], spacing=2, tight=True, expand=True),
                *([summary] if summary else []),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18, color=TEXT_FAINT),
            ], spacing=12, vertical_alignment="center"),
            padding=ft.Padding.symmetric(horizontal=12, vertical=15),
            border=ft.Border(bottom=ft.BorderSide(1, LINE)), on_click=on_click,
        )

    def rebuild_settings_view():
        today_key = datetime.now(KST).strftime("%Y-%m-%d")
        current_month_key = today_key[:7]
        active_segment = get_pattern_segment(pattern_state, today_key)
        future_segments = [
            item for item in pattern_state.get("history", [])
            if item.get("effective_month", ALL_MONTHS) > current_month_key
        ]
        # 고른 뒤에는 안내 문구만 보여주고, 고르지 않았으면 다른 메뉴처럼 "선택 안 함"만 적는다.
        pattern_lines = [f"현재 적용중: {active_segment['name']}"] if active_segment else []
        if future_segments:
            next_segment = sorted(future_segments, key=lambda item: item["effective_month"])[0]
            pattern_lines.append(f"{next_segment['effective_month']}월부터: {next_segment['name']}")
        pattern_status_text.value = "\n".join(pattern_lines)
        settings_zone_container.controls.clear()
        alarm_settings_summary_text.value = "사용 중" if alarm_settings_state["enabled"] else "사용 안 함"
        settings_zone_container.controls.extend([
            ft.Container(
                content=ft.Column([
                    ft.Text(
                        APP_NOTICE,
                        size=11,
                        color=TEXT_SOFT,
                    ),
                ], spacing=8, tight=True, horizontal_alignment="stretch"),
                padding=12, bgcolor=PANEL, border_radius=8, border=ft.Border.all(1, LINE),
            ),
            settings_menu_row(
                ft.Icons.EVENT_REPEAT_OUTLINED, "근무형태", open_pattern_name_popup,
                None if pattern_status_text.value else "선택 안 함",
                note=pattern_status_text if pattern_status_text.value else None,
            ),
            settings_menu_row(
                ft.Icons.DIRECTIONS_BUS_OUTLINED, ROUTE_MENU_TITLE, show_route_list,
                ft.Text(f"{len(routes_state['routes'])}개 등록", size=12, color=TEXT_SOFT),
            ),
            settings_menu_row(ft.Icons.ALARM_OUTLINED, "알람 설정", open_alarm_settings_popup, alarm_settings_summary_text),
            settings_menu_row(
                ft.Icons.EVENT_OUTLINED, "구글 일정", lambda e: open_settings_menu_popup(build_device_calendar_menu),
                ft.Text(device_calendar_summary(), size=12, color=TEXT_SOFT),
            ),
            settings_menu_row(
                ft.Icons.UPLOAD_OUTLINED, "근무 내보내기", open_work_export_menu,
                ft.Text(work_export_summary(), size=12, color=TEXT_SOFT),
            ),
            settings_menu_row(
                ft.Icons.DARK_MODE_OUTLINED, "화면 테마", lambda e: open_settings_menu_popup(build_theme_menu),
                THEME_LABELS[theme_state["value"]],
            ),
            *([settings_menu_row(
                ft.Icons.WIDGETS_OUTLINED, "홈 화면 위젯", lambda e: open_settings_menu_popup(build_widget_menu),
                f"투명도 {widget_style_state['transparency']}%",
            )] if is_native_android else []),
            settings_menu_row(ft.Icons.BEACH_ACCESS_OUTLINED, "연차계산", open_annual_leave_menu),
            settings_menu_row(ft.Icons.SAVE_OUTLINED, "백업 복원", lambda e: open_settings_menu_popup(build_backup_menu),
                              auto_backup_summary()),
            # GitHub에는 회사용만 올라가므로 범용에서는 업데이트를 확인하지 않는다.
            *([] if IS_GENERAL else [settings_menu_row(
                ft.Icons.SYSTEM_UPDATE_OUTLINED, "업데이트확인", lambda e: page.run_task(check_for_update, page, url_launcher, True, alarm_service),
            )]),
            settings_menu_row(ft.Icons.DELETE_OUTLINED, "근무 초기화", open_reset_popup),
            ft.Container(
                content=ft.Text("by wjlee", size=10, color=TEXT_FAINT, text_align="center"),
                alignment=ft.Alignment.CENTER,
                padding=ft.Padding.only(top=8, bottom=4),
            ),
        ])
        if settings_menu_popup_layer.visible:
            refresh_settings_menu_popup()
        refresh_alarm_controls()
        page.update()

    # 연락처 수정은 목록 안에서 처리하지 않고 작은 모달에서 저장/삭제/취소한다.
    contact_edit_dialog = ft.AlertDialog(modal=True)

    def open_contact_edit_dialog(contact_type, index):
        target_list = PHONEBOOK_LIST if contact_type == "phonebook" else EMERGENCY_LIST
        if not (0 <= index < len(target_list)):
            return
        item = target_list[index]
        edit_name = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, 
            cursor_width=1, label="이름/직책" if contact_type == "phonebook" else "이름/서비스명",
            value=item.get("name", ""), width=250, height=44, text_size=14, content_padding=10,
        )
        edit_phone = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, 
            cursor_width=1, label="전화번호(숫자만)", value=item.get("phone", "").replace("-", ""),
            width=250, height=44, text_size=14, content_padding=10, keyboard_type=ft.KeyboardType.PHONE,
        )

        def close_dialog(e=None):
            page.pop_dialog()

        def save_contact(e=None):
            name_value = (edit_name.value or "").strip()
            phone_value = final_format_phone(edit_phone.value)
            if not name_value or not phone_value:
                return
            target_list[index] = {"name": name_value, "phone": phone_value, "is_edit": False}
            if contact_type == "phonebook":
                target_list.sort(key=lambda x: x.get("name", ""))
            page.run_task(save_all_to_client_storage)
            page.pop_dialog()
            rebuild_phonebook_view() if contact_type == "phonebook" else rebuild_emergency_view(setting_column)

        def delete_contact(e=None):
            if 0 <= index < len(target_list):
                target_list.pop(index)
                page.run_task(save_all_to_client_storage)
            page.pop_dialog()
            rebuild_phonebook_view() if contact_type == "phonebook" else rebuild_emergency_view(setting_column)

        contact_edit_dialog.title = ft.Text("연락처 수정", size=16, weight="w600")
        contact_edit_dialog.content = ft.Container(
            content=ft.Column([edit_name, edit_phone], spacing=10, tight=True), width=250,
        )
        contact_edit_dialog.actions = [ft.Row([
            ft.TextButton("저장", style=ft.ButtonStyle(color=GREEN), on_click=save_contact),
            ft.TextButton("삭제", style=ft.ButtonStyle(color=RED), on_click=delete_contact),
            ft.TextButton("취소", style=ft.ButtonStyle(color=TEXT_SOFT), on_click=close_dialog),
        ], alignment="spaceEvenly", spacing=2)]
        page.show_dialog(contact_edit_dialog)

    # 연락처 관리 관련 내부 기능 함수들 (추가 및 이전 데이터 호환용 삭제 함수)
    def delete_emergency_item(index, target_column):
        if 0 <= index < len(EMERGENCY_LIST):
            EMERGENCY_LIST.pop(index)
            page.run_task(save_all_to_client_storage)
            rebuild_emergency_view(target_column)

    def add_emergency_item():
        if em_name.value and em_phone.value:
            input_name = em_name.value.strip()
            formatted_num = final_format_phone(em_phone.value)
            found_index = -1
            for i, item in enumerate(EMERGENCY_LIST):
                if item["name"] == input_name:
                    found_index = i
                    break
            if found_index != -1:
                EMERGENCY_LIST[found_index]["phone"] = formatted_num
            else:
                EMERGENCY_LIST.append({"name": input_name, "phone": formatted_num, "is_edit": False})
            page.run_task(save_all_to_client_storage)
            em_name.value = ""
            em_phone.value = ""
            rebuild_emergency_view(setting_column)

    def add_phonebook_item():
        if pb_name.value and pb_phone.value:
            formatted_num = final_format_phone(pb_phone.value)
            PHONEBOOK_LIST.append({"name": pb_name.value, "phone": formatted_num, "is_edit": False})
            PHONEBOOK_LIST.sort(key=lambda x: x.get("name", ""))
            page.run_task(save_all_to_client_storage)
            pb_name.value = ""
            pb_phone.value = ""
            rebuild_phonebook_view()

    def delete_phonebook_item(index):
        if 0 <= index < len(PHONEBOOK_LIST):
            PHONEBOOK_LIST.pop(index)
            page.run_task(save_all_to_client_storage)
            rebuild_phonebook_view()

    # 🔄 [메인 함수] 하단 메뉴 탭 전환 마스터 제어 함수 — 달력은 홈 화면, 나머지는 topbar 뒤로가기로 복귀
    def change_tab(tab_name):
        nonlocal current_tab
        current_tab = tab_name

        for button in nav_buttons:
            selected = button.data == tab_name
            for part in button.content.controls:
                part.color = "white" if selected else TEXT_MID
        draw_nav_line()

        topbar_back_row.visible = tab_name != "달력"
        # 🛠️ summary_area(근무/휴무/만근 요약)는 visible=False로만 숨기면 자리(공백)가 그대로 남는 문제가 있어서,
        # 근무현황 탭일 때만 컨트롤 목록에 실제로 넣고, 그 외엔 아예 목록에서 빼서 공간 자체가 안 생기게 함
        summary_area_holder.controls = [summary_area] if tab_name == "근무현황" else []
        # 📇 연락처 화면 안에서만 쓰는 서브탭 전환 버튼바. 다른 탭으로 나가면 항상 숨김.
        contacts_subtab_bar.visible = (tab_name == "긴급연락처")
        if tab_name != "긴급연락처":
            contacts_content_host.visible = False

        if tab_name == "달력":
            refresh_next_work()  # 설정에서 바꾼 알람 시간을 반영한다.
            header_nav.visible, summary_area.visible, guide_text.visible, calendar_grid.visible, input_zone_container.visible, phonebook_zone_container.visible, setting_column.visible, settings_zone_container.visible, weeks_header.visible = True, False, True, True, False, False, False, False, True
        elif tab_name == "근무현황":
            topbar_title.value = "근무현황"
            header_nav.visible, summary_area.visible, guide_text.visible, calendar_grid.visible, input_zone_container.visible, phonebook_zone_container.visible, setting_column.visible, settings_zone_container.visible, weeks_header.visible = False, True, False, False, True, False, False, False, False
            refresh_input_tab_view()
        elif tab_name == "긴급연락처":
            topbar_title.value = "연락처"
            # ⚠️ 긴급연락처/기사연락처 둘 다 True로 동시에 보여주면, 위쪽(긴급연락처) 목록이 길어질수록
            # 아래쪽 기사연락처의 '추가' 버튼이 화면 밖으로 밀려버림 → 여기선 둘 다 일단 꺼두고
            # switch_contacts_subtab()이 마지막 선택값에 따라 둘 중 하나만 켜도록 위임한다.
            header_nav.visible, summary_area.visible, guide_text.visible, calendar_grid.visible, input_zone_container.visible, phonebook_zone_container.visible, setting_column.visible, settings_zone_container.visible, weeks_header.visible = False, False, False, False, False, False, False, False, False
            rebuild_emergency_view(setting_column)
            PHONEBOOK_LIST.sort(key=lambda x: x.get("name", ""))
            rebuild_phonebook_view()
            switch_contacts_subtab(contacts_subtab_state["value"])
        elif tab_name == "설정":
            topbar_title.value = "설정"
            header_nav.visible, summary_area.visible, guide_text.visible, calendar_grid.visible, input_zone_container.visible, phonebook_zone_container.visible, setting_column.visible, settings_zone_container.visible, weeks_header.visible = False, False, False, False, False, False, False, True, False
            rebuild_settings_view()
        page.update()

    # 📇 연락처 화면 서브탭: 긴급연락처 / 기사연락처 (한 화면에 이어붙이면 위쪽 목록이 길어질 때
    # 아래쪽 '추가' 버튼이 화면 밖으로 밀리는 문제가 있어, 한 번에 하나만 보이게 토글로 전환)
    contacts_subtab_state = {"value": "기사"}
    contacts_swipe_state = {"dx": 0.0}

    def switch_contacts_subtab(name):
        contacts_subtab_state["value"] = name
        # 하나의 스와이프 영역 안에서 콘텐츠만 교체해 웹 렌더 트리를 안정적으로 유지한다.
        setting_column.visible = True
        phonebook_zone_container.visible = True
        contacts_content_host.content = setting_column if name == "긴급" else phonebook_zone_container
        contacts_content_host.visible = True
        btn_contacts_emergency.style = ft.ButtonStyle(color="white" if name == "긴급" else TEXT_SOFT, bgcolor=BLUE_BG if name == "긴급" else LINE, shape=ft.RoundedRectangleBorder(radius=6), padding=0)
        btn_contacts_driver.style = ft.ButtonStyle(color="white" if name == "기사" else TEXT_SOFT, bgcolor=BLUE_BG if name == "기사" else LINE, shape=ft.RoundedRectangleBorder(radius=6), padding=0)
        page.update()

    def update_contacts_swipe(e):
        primary_delta = getattr(e, "primary_delta", None)
        if primary_delta is not None:
            contacts_swipe_state["dx"] += primary_delta
        else:
            local_delta = getattr(e, "local_delta", None)
            contacts_swipe_state["dx"] = getattr(local_delta, "x", 0.0) or 0.0

    def start_contacts_swipe(e):
        contacts_swipe_state["dx"] = 0.0

    def finish_contacts_swipe(e):
        dx = contacts_swipe_state["dx"]
        contacts_swipe_state["dx"] = 0.0
        if dx <= -35 and contacts_subtab_state["value"] == "기사":
            switch_contacts_subtab("긴급")
        elif dx >= 35 and contacts_subtab_state["value"] == "긴급":
            switch_contacts_subtab("기사")

    btn_contacts_emergency = flat_button(
        content=ft.Container(ft.Text("긴급연락처", size=13, weight="w500"), alignment=ft.Alignment.CENTER),
        expand=1, height=36, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0),
        on_click=lambda e: switch_contacts_subtab("긴급"),
    )
    btn_contacts_driver = flat_button(
        content=ft.Container(ft.Text("기사연락처", size=13, weight="w500"), alignment=ft.Alignment.CENTER),
        expand=1, height=36, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0),
        on_click=lambda e: switch_contacts_subtab("기사"),
    )
    contacts_subtab_bar = ft.Container(
        content=ft.Row([btn_contacts_driver, btn_contacts_emergency], spacing=6),
        padding=ft.Padding.only(left=4, right=4, top=4, bottom=6),
        visible=False,
    )

    # 🧭 URL 라우팅: 브라우저/안드로이드 "뒤로가기"가 각 화면 → 달력(홈)으로 자연스럽게 이어지도록 연결
    ROUTE_TO_TAB = {"/": "달력", "/home": "달력", "/status": "근무현황", "/emergency": "긴급연락처", "/settings": "설정"}
    suppress_next_pad = {"flag": False}
    home_back_armed = {"value": False}
    exit_confirm_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    pending_pop_view = {"view": None}

    async def close_exit_confirm(e=None):
        # "취소": 현재 뒤로가기(pop) 요청을 취소하고 앱을 그대로 유지한다.
        exit_confirm_popup_layer.visible = False
        view = pending_pop_view["view"]
        pending_pop_view["view"] = None
        page.update()
        if view is not None:
            await view.confirm_pop(False)

    async def confirm_exit_app(e=None):
        # "종료": 보류 중인 root View의 pop 요청을 허용하여 앱을 정상 종료한다.
        exit_confirm_popup_layer.visible = False
        view = pending_pop_view["view"]
        pending_pop_view["view"] = None
        page.update()
        if view is not None:
            await view.confirm_pop(True)
        else:
            await page.window.destroy()

    def show_exit_confirm():
        exit_confirm_popup_layer.content = make_full_width_sheet(ft.Column([
                ft.Text("앱을 종료하시겠습니까?", size=16, weight="w600", color=TEXT),
                ft.Row([
                    flat_button(content=ft.Container(ft.Text("종료", size=14, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=RED_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=confirm_exit_app),
                    flat_button(content=ft.Container(ft.Text("취소", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=close_exit_confirm),
                ], spacing=8),
            ], spacing=14, tight=True, horizontal_alignment="stretch"), bottom=90)  # 엄지손가락이 닿기 편하도록 하단 근처에 배치
        exit_confirm_popup_layer.visible = True
        page.update()

    def on_route_change(e):
        change_tab(ROUTE_TO_TAB.get(page.route, "달력"))
        # (직전 호출이 "내가 방금 스스로 호출한 page.go()"였는지를 플래그로 구분해서
        #  "/"와 "/home"이 서로를 무한히 계속 호출하는 걸 막음 — 이게 없으면 무한루프/깜빡임 발생)
        if suppress_next_pad["flag"]:
            suppress_next_pad["flag"] = False
            return
        if page.route not in ("/", "/home"):
            # 달력을 벗어난 다른 화면으로 이동함 → 종료 확인 함정은 일단 해제
            home_back_armed["value"] = False
            return
        if home_back_armed["value"]:
            # 🚪 이미 달력 화면에 있는 상태에서 뒤로가기를 또 눌렀을 때만 종료 확인을 띄움
            show_exit_confirm()
        else:
            # 달력에 처음 도착함 → 조용히 뒤로가기 함정을 한 번 걸어둠 (앱이 바로 안 꺼지게)
            home_back_armed["value"] = True
            suppress_next_pad["flag"] = True
            page.go("/home" if page.route == "/" else "/")

    page.on_route_change = on_route_change

    # 🧭 탭 이동 헬퍼: 달력(홈)에서 이동할 때만 새 히스토리를 쌓고, 하위화면끼리 이동할 땐 히스토리를 안 쌓아서
    # "뒤로가기 한 번 = 무조건 달력으로" 동작이 되도록 함
    def navigate_to(route):
        # 달력(홈)에서 나갈 때만 히스토리를 쌓고, 하위화면끼리 이동할 땐 히스토리를 안 쌓아서
        # "뒤로가기 한 번 = 무조건 달력으로" 동작이 웹/앱 둘 다에서 보장되도록 함
        if page.route in ("/", "/home"):
            page.go(route)
        else:
            page.route = route
            change_tab(ROUTE_TO_TAB.get(route, "달력"))

    # 달력 날짜 클릭 시 튀어나오는 첫탕 근무등록 팝업창 세팅들
    popup_date_title = ft.Text("", size=16, weight="w600", color=TEXT, text_align="center")
    date_route_state = {
        "route_id": "", "route_number": "", "override": False,
        "service_type": "", "departure": "",
    }
    date_route_text = ft.Text("노선 미지정", size=13, color=TEXT_SOFT)
    date_route_change_button = sheet_link("노선 변경", lambda e: open_date_route_picker(e))
    date_route_compact_button = sheet_link("노선 변경", lambda e: open_date_route_picker(e), visible=False)
    date_route_row = sheet_row(date_route_text, date_route_change_button)
    date_first_trip_text = ft.Text(
        "첫탕 시간이 설정되지 않았습니다.", size=12, color=RED, expand=True
    )
    date_first_trip_row = sheet_row(date_first_trip_text, date_route_compact_button)

    trip_name_text = ft.Text("첫탕", size=13, color=TEXT_SOFT)
    trip_departure_text = ft.Text("", size=12, color=TEXT_SOFT, expand=True)
    trip_list = ft.Column(spacing=0, tight=True, visible=False)

    def refresh_trip_list(status, order, service_type):
        """순번을 고르면 1회차, 2회차…의 출발 시간을 한 줄씩 보여준다."""
        hour, minute = selected_time_state["hour"], selected_time_state["minute"]
        first = f"{hour:02d}:{minute:02d}" if hour is not None and minute is not None else ""
        trips = lookup_trips(date_route_state["route_number"], service_type, status, order, first) if first else []
        # 첫 줄은 시간을 눌러 바꿀 수 있는 1회차, 나머지 회차는 아래에 이어진다.
        trip_name_text.value = "1회차" if len(trips) > 1 else "첫탕"
        trip_departure_text.value = date_route_state["departure"] if first and not date_route_state["override"] else ""
        trip_list.controls = [
            sheet_row(f"{number}회차", ft.Text(time, size=15, weight="w500", color=TEXT))
            for number, time in enumerate(trips[1:], 2)
        ]
        trip_list.visible = bool(trip_list.controls)
        fit_popup_height()

    def fit_popup_height():
        """회차와 직접 입력 알람 줄이 늘어난 만큼 날짜 창을 키워 아래 버튼이 가려지지 않게 한다."""
        extra_rows = len(trip_list.controls) + date_alarm_direct_row.visible
        popup_scroll.height = POPUP_HEIGHT + extra_rows * SHEET_ROW_HEIGHT

    def selected_date_route():
        return find_route(routes_state, date_route_state["route_id"])

    def resolve_company_or_user_schedule(route, day_type, status, order_no):
        route_number = route.get("route_number", "") if route else date_route_state["route_number"]
        service_type = service_for_date(
            route_number, day_type, date_route_state.get("service_type", "")
        )
        company_item = lookup_schedule(route_number, service_type, status, order_no)
        if company_item:
            return company_item, service_type
        manual_time = first_trip_time(route, day_type, status, order_no)
        if manual_time:
            return {"time": manual_time, "departure": ""}, default_service_for_day_type(day_type)
        return None, service_type or default_service_for_day_type(day_type)

    def selected_route_fleet_count(route, day_type):
        route_number = route.get("route_number", "") if route else date_route_state["route_number"]
        service_type = service_for_date(
            route_number, day_type, date_route_state.get("service_type", "")
        )
        company_count = company_fleet_count(route_number, service_type)
        return company_count or fleet_count(route, day_type)

    def set_time_controls(value):
        if value and ":" in value:
            hour, minute = map(int, value.split(":"))
            selected_time_state["hour"], selected_time_state["minute"] = hour, minute
            hour_display_box.content.value, minute_display_box.content.value = f"{hour:02d}", f"{minute:02d}"
            hour_display_box.content.color = minute_display_box.content.color = BLUE
        else:
            selected_time_state["hour"] = selected_time_state["minute"] = None
            hour_display_box.content.value, minute_display_box.content.value = "시간", "분"
            hour_display_box.content.color = minute_display_box.content.color = TEXT_SOFT

    def refresh_date_first_trip(reset_override=True):
        route = selected_date_route()
        deleted_route = bool(date_route_state["route_id"] and route is None)
        single_active_route = len(routes_state["routes"]) == 1 and not deleted_route
        # 단일 노선은 별도의 빈 노선 행을 만들지 않고 첫탕 상태와 같은
        # 줄에 작은 변경 버튼만 배치한다.
        # 범용에서 등록한 노선이 없으면 노선 줄이 필요 없다.
        date_route_row.visible = not single_active_route and not (
            IS_GENERAL and not routes_state["routes"] and not date_route_state["route_number"]
        )
        date_route_compact_button.visible = single_active_route
        if route:
            date_route_text.value = f"현재 노선: {route['route_number']}번"
        elif deleted_route and date_route_state["route_number"]:
            date_route_text.value = f"삭제된 노선: {date_route_state['route_number']}번"
        else:
            date_route_text.value = "현재 노선: 미지정"
        status = pending_status_state["value"]
        order = order_value_state["value"]
        day_type = day_type_for_date(current["selected_date"], lambda key: bool(get_holiday_name(key)))
        schedule_item, service_type = resolve_company_or_user_schedule(
            route, day_type, status, order
        )
        date_route_state["service_type"] = service_type
        automatic = schedule_item["time"] if schedule_item else ""
        automatic_departure = schedule_item.get("departure", "") if schedule_item else ""
        # 범용에서 직접 넣은 시간은 자동으로 채울 시간이 있을 때만 바꾼다. 순번을 골라도 지워지지 않는다.
        keep_typed_time = IS_GENERAL and date_route_state["override"] and not automatic and status != "휴무"
        if reset_override and not keep_typed_time:
            date_route_state["override"] = False
        if automatic and not date_route_state["override"]:
            set_time_controls(automatic)
            date_route_state["departure"] = automatic_departure
            departure_summary = f" / 출발: {automatic_departure}" if automatic_departure else ""
            date_first_trip_text.value = f"자동 첫탕: {automatic}{departure_summary}"
            date_first_trip_text.color = GREEN
        elif date_route_state["override"]:
            # 시/분을 따로 선택하므로 한쪽만 선택된 동안에도 먼저 선택한 값을 유지한다.
            hour, minute = selected_time_state["hour"], selected_time_state["minute"]
            if hour is not None and minute is not None:
                value = f"{hour:02d}:{minute:02d}"
                date_first_trip_text.value = f"첫탕: {value} (직접 입력)" if IS_GENERAL else f"이 날짜만 직접 수정: {value}"
                date_first_trip_text.color = AMBER
            else:
                date_first_trip_text.value = "첫탕 시간이 설정되지 않았습니다."
                date_first_trip_text.color = RED
        elif status not in ("오전", "오후"):
            set_time_controls("")
            date_first_trip_text.value = (
                "첫탕 시간은 아래에서 직접 넣을 수 있습니다." if IS_GENERAL and status != "휴무"
                else "오전·오후 근무일 때 노선표가 자동 적용됩니다." if not IS_GENERAL else "휴무일은 첫탕 시간이 없습니다."
            )
            date_first_trip_text.color = TEXT_SOFT
        else:
            set_time_controls("")
            date_route_state["departure"] = ""
            date_first_trip_text.value = "첫탕 시간이 설정되지 않았습니다."
            date_first_trip_text.color = RED
        refresh_trip_list(status, order, service_type)

    def select_date_route(route_id, continue_to_order=False):
        pending_status_state["edited"] = True
        date_route_state["route_id"] = route_id
        route = selected_date_route()
        date_route_state["route_number"] = route["route_number"] if route else ""
        day_type = day_type_for_date(current["selected_date"], lambda key: bool(get_holiday_name(key)))
        order = order_value_state["value"]
        if order and int(order) > (selected_route_fleet_count(route, day_type) or (MAX_FREE_ORDER if IS_GENERAL else 0)):
            order_value_state["value"] = ""
            order_display_box.content.value, order_display_box.content.color = "선택", TEXT_SOFT
        route_settings_popup_layer.visible = False
        refresh_date_first_trip()
        if continue_to_order:
            open_value_picker("order", route_already_selected=True)
            return
        page.update()

    def open_date_route_picker(e=None, continue_to_order=False):
        route_editor_state["view"] = "date_picker"
        if not routes_state["routes"]:
            route_editor_state["view"] = "notice"
            route_settings_popup_layer.content = make_full_width_sheet(
                ft.Column(
                    [
                        ft.Text("노선 안내", size=16, weight="w600", color=TEXT),
                        ft.Text(
                            "추가된 노선이 없습니다. 설정에서 노선을 추가해 주세요.",
                            size=13,
                            color=RED,
                        ),
                        flat_button(
                            "확인",
                            bgcolor=BLUE_BG,
                            color="white",
                            on_click=close_route_popup,
                        ),
                    ],
                    spacing=14,
                    tight=True,
                    horizontal_alignment="stretch",
                ),
                top=120,
            )
            route_settings_popup_layer.visible = True
            page.update()
            return
        if len(routes_state["routes"]) == 1:
            route_editor_state["view"] = "notice"
            route_settings_popup_layer.content = make_full_width_sheet(
                ft.Column(
                    [
                        ft.Text("노선 안내", size=16, weight="w600", color=TEXT),
                        ft.Text(
                            "현재 1개의 노선만 추가돼 있습니다. 노선을 추가하시겠습니까?",
                            size=13,
                            color=TEXT,
                        ),
                        ft.Row(
                            [
                                flat_button(
                                    "추가",
                                    expand=1,
                                    bgcolor=BLUE_BG,
                                    color="white",
                                    on_click=open_company_route_add,
                                ),
                                flat_button(
                                    "취소",
                                    expand=1,
                                    bgcolor=SOFT_BUTTON,
                                    color=TEXT,
                                    on_click=close_route_popup,
                                ),
                            ],
                            spacing=8,
                        ),
                    ],
                    spacing=14,
                    tight=True,
                    horizontal_alignment="stretch",
                ),
                top=100,
            )
            route_settings_popup_layer.visible = True
            page.update()
            return

        buttons = [ft.Container(content=ft.Row([
            ft.Text(f"{route['route_number']}번", size=15, weight="w500"),
            ft.Text("기본" if route["id"] == routes_state["default_route_id"] else "", size=11, color=BLUE),
        ], alignment="spaceBetween"), padding=12, bgcolor=ROW, border_radius=6, on_click=lambda e, rid=route["id"], next_order=continue_to_order: select_date_route(rid, next_order)) for route in routes_state["routes"]]
        route_settings_popup_layer.content = make_full_width_sheet(ft.Column([
            ft.Text("날짜 노선 선택", size=16, weight="w600", color=TEXT),
            ft.Column(buttons, spacing=6, scroll=ft.ScrollMode.AUTO, height=300),
            ft.TextButton("노선 설정으로 이동", on_click=lambda e: show_route_list()),
            flat_button("취소", bgcolor=SOFT_BG, color=TEXT, on_click=close_route_popup),
        ], spacing=8, tight=True, horizontal_alignment="stretch"))
        route_settings_popup_layer.visible = True
        page.update()
    memo_field = ft.TextField(border=ft.InputBorder.NONE, text_align="right",
        cursor_width=1,
        expand=True,
        hint_text="눌러서 입력",
        hint_style=ft.TextStyle(size=13, color=TEXT_FAINT),
        height=SHEET_ROW_HEIGHT,
        text_size=13,
        dense=True,
        content_padding=ft.Padding.symmetric(vertical=8),
    )
    order_value_state = {"value": ""}
    date_alarm_state = {"mode": "", "offset": 0, "time": ""}
    date_alarm_display_state = {"selected": False}
    date_alarm_option_labels = {
        "default": "눌러서 설정",
        "off": "이 날짜는 알람 사용 안 함",
        "relative_30": "첫탕 30분 전",
        "relative_60": "첫탕 1시간 전",
        "relative_90": "첫탕 1시간 30분 전",
        "relative_120": "첫탕 2시간 전",
        "direct": "알람 시간 직접 입력",
    }
    alarm_validation_text = ft.Text("", size=11, color=RED)

    def parse_direct_alarm_time(value):
        candidate = (value or "").strip()
        digits = candidate.replace(":", "")
        if len(digits) != 4 or not digits.isdigit():
            raise ValueError("alarm time must contain four digits")
        hour, minute = int(digits[:2]), int(digits[2:])
        if not 0 <= hour <= 23 or not 0 <= minute <= 59:
            raise ValueError("alarm time is out of range")
        return f"{hour:02d}:{minute:02d}"

    def update_direct_alarm_input(e):
        digits = "".join(ch for ch in (e.control.value or "") if ch.isdigit())[:4]
        e.control.value = f"{digits[:2]}:{digits[2:]}" if len(digits) == 4 else digits
        update_date_alarm_ui()

    def update_date_alarm_ui(e=None):
        if e is not None:
            date_alarm_display_state["selected"] = True
        value = date_alarm_dropdown.value or "default"
        date_alarm_dropdown.error_text = None
        date_alarm_direct_time.visible = date_alarm_direct_row.visible = value == "direct"
        fit_popup_height()
        display_text = "눌러서 설정"
        placeholder = value == "default"

        # Dropdown은 닫혀 있을 때 text보다 선택된 option 문구를 우선 표시하므로
        # 매번 원래 선택 문구를 복구한 뒤 현재 항목만 실제 표시 문구로 바꾼다.
        for option in date_alarm_dropdown.options:
            option.text = date_alarm_option_labels.get(option.key, option.text)

        if value.startswith("relative_"):
            if selected_time_state["hour"] is None or selected_time_state["minute"] is None:
                date_alarm_dropdown.error_text = "첫탕 시간을 먼저 설정하세요."
                display_text = "눌러서 설정"
                placeholder = True
            else:
                offset = int(value.split("_", 1)[1])
                first_trip = datetime(
                    2000, 1, 2, selected_time_state["hour"], selected_time_state["minute"]
                )
                alarm_time = first_trip - timedelta(minutes=offset)
                display_text = f"알람예정: {alarm_time.strftime('%H:%M')}"
        elif value == "direct":
            if date_alarm_direct_time.value:
                try:
                    normalized_time = parse_direct_alarm_time(date_alarm_direct_time.value)
                    display_text = f"알람예정: {normalized_time}"
                except ValueError:
                    date_alarm_dropdown.error_text = "시간 4자리를 입력하세요. 예: 0530"
                    display_text = "알람 시간 직접 입력"
            else:
                display_text = "알람 시간 직접 입력"
        elif value == "off":
            display_text = "알람 사용 안 함"

        for option in date_alarm_dropdown.options:
            if option.key == value:
                option.text = display_text
                break
        date_alarm_dropdown.text = display_text
        date_alarm_dropdown.color = TEXT_FAINT if placeholder else TEXT
        page.update()

    date_alarm_dropdown = ft.Dropdown(border=ft.InputBorder.NONE, text_align="right",
        # 화살표는 숨긴다. 그 자리(63)만큼 오른쪽, 10만큼 위로 옮겨 글자를 다른 줄과 맞춘다.
        trailing_icon=ft.Icon(ft.Icons.ARROW_DROP_DOWN, color="transparent"), width=260, offset=ft.Offset(63 / 260, -10 / SHEET_ROW_HEIGHT),
        value="default", text="눌러서 설정", height=SHEET_ROW_HEIGHT, text_size=13, dense=True,
        color=TEXT_FAINT,
        content_padding=ft.Padding.symmetric(vertical=4),
        options=[
            ft.DropdownOption(key="default", text="눌러서 설정"),
            ft.DropdownOption(key="off", text="이 날짜는 알람 사용 안 함"),
            ft.DropdownOption(key="relative_30", text="첫탕 30분 전"),
            ft.DropdownOption(key="relative_60", text="첫탕 1시간 전"),
            ft.DropdownOption(key="relative_90", text="첫탕 1시간 30분 전"),
            ft.DropdownOption(key="relative_120", text="첫탕 2시간 전"),
            ft.DropdownOption(key="direct", text="알람 시간 직접 입력"),
        ],
        on_select=update_date_alarm_ui,
    )
    date_alarm_direct_time = ft.TextField(border=ft.InputBorder.NONE, text_align="right",
        hint_text="예: 0530", expand=True, height=SHEET_ROW_HEIGHT,
        text_size=13, dense=True,
        hint_style=ft.TextStyle(size=13, color=TEXT_FAINT),
        content_padding=ft.Padding.symmetric(vertical=8),
        keyboard_type=ft.KeyboardType.NUMBER, visible=False,
        on_change=update_direct_alarm_input,
    )
    date_alarm_direct_row = sheet_row("알람 시간", date_alarm_direct_time, visible=False)

    def close_value_picker(e=None):
        value_picker_popup_layer.visible = False
        page.update()

    def apply_value_selection(field, value):
        if field != "mangeun":
            pending_status_state["edited"] = True
        if field == "hour":
            selected_time_state["hour"] = int(value) if value != "" else None
            hour_display_box.content.value = value if value != "" else "시간"
            hour_display_box.content.color = BLUE if value != "" else TEXT_SOFT
        elif field == "minute":
            selected_time_state["minute"] = int(value) if value != "" else None
            minute_display_box.content.value = value if value != "" else "분"
            minute_display_box.content.color = BLUE if value != "" else TEXT_SOFT
        elif field == "mangeun":
            key = f"{current['year']}_{current['month']}"
            MANGEUN_TARGETS[key] = int(value)
            mangeun_display_box.content.value = value
            page.run_task(save_all_to_client_storage)
            value_picker_popup_layer.visible = False
            mangeun_popup_layer.visible = False
            rebuild_interface()
            return
        else:
            order_value_state["value"] = value
            order_display_box.content.value = f"{value}번" if value != "" else "선택"
            order_display_box.content.color = BLUE if value != "" else TEXT_SOFT
            refresh_date_first_trip()
        value_picker_popup_layer.visible = False
        if field in ("hour", "minute"):
            date_route_state["override"] = True
            refresh_date_first_trip(reset_override=False)
            update_date_alarm_ui()
        page.update()

    def open_value_picker(field, route_already_selected=False):
        if field == "hour":
            title, items = "시간 선택", [(f"{i:02d}", f"{i:02d}") for i in range(24)]
        elif field == "minute":
            title, items = "분 선택", [(f"{i:02d}", f"{i:02d}") for i in range(60)]
        elif field == "mangeun":
            title, items = "만근 기준 선택", [(str(i), str(i)) for i in range(15, 27)]
        else:
            if len(routes_state["routes"]) > 1 and not route_already_selected:
                open_date_route_picker(continue_to_order=True)
                return
            route = selected_date_route()
            if route is None and not IS_GENERAL:
                open_date_route_picker()
                return
            day_type = day_type_for_date(current["selected_date"], lambda key: bool(get_holiday_name(key)))
            maximum = selected_route_fleet_count(route, day_type)
            if IS_GENERAL:
                maximum = maximum or MAX_FREE_ORDER
            if maximum < 1:
                show_route_list()
                route_message_text.value = "이 요일의 운행대수를 먼저 설정해 주세요."
                page.update()
                return
            title, items = "순번 선택", [(str(i), f"{i}번") for i in range(1, maximum + 1)]
        num_btns = [ft.Container(content=ft.Text(label, size=14, weight="w500", color=TEXT), width=52, height=40, alignment=ft.Alignment.CENTER, border_radius=6, bgcolor=ROW, on_click=lambda e, v=val: apply_value_selection(field, v)) for val, label in items]
        top_row = [] if field == "mangeun" else [ft.Row([ft.Container(content=ft.Text("선택 안함", size=13, color=TEXT_SOFT), padding=ft.Padding.symmetric(vertical=8, horizontal=14), border_radius=6, bgcolor=ROW, on_click=lambda e: apply_value_selection(field, ""))], alignment="center")]
        value_picker_popup_layer.content = make_full_width_sheet(ft.Column([
                ft.Text(title, size=16, weight="w600", color=TEXT),
                *top_row,
                ft.Column([ft.Row(num_btns, wrap=True, spacing=6, run_spacing=6)], scroll=ft.ScrollMode.AUTO, height=220),
                ft.Divider(height=1),
                ft.Row([flat_button(content=ft.Container(ft.Text("취소", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=close_value_picker)], spacing=8),
            ], spacing=10, tight=True))
        value_picker_popup_layer.visible = True
        page.update()

    # 박스 대신 파란 글자로 눌러 바꿀 수 있음을 알린다. 시간과 분은 따로 누른다.
    def value_link(text, field, width, alignment):
        return ft.Container(
            content=ft.Text(text, size=15, weight="w500", color=TEXT_SOFT, no_wrap=True),
            width=width, height=SHEET_ROW_HEIGHT, alignment=alignment, on_click=lambda e: open_value_picker(field),
        )

    hour_display_box = value_link("시간", "hour", 56, ft.Alignment.CENTER_RIGHT)
    minute_display_box = value_link("분", "minute", 19, ft.Alignment.CENTER_RIGHT)
    order_display_box = value_link("선택", "order", 90, ft.Alignment.CENTER_RIGHT)

    mangeun_display_box = ft.Container(content=ft.Text("22", size=14, weight="w500", color=TEXT), width=62, height=36, border=ft.Border.all(1, BORDER), border_radius=6, alignment=ft.Alignment.CENTER, on_click=lambda e: open_value_picker("mangeun"))

    # dial_row는 더 이상 쓰지 않음 (시/분/순번이 popup_card에서 한 줄로 직접 배치됨)
    popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    value_picker_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    mangeun_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    status_picker_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    driver_list_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    alarm_settings_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    event_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    route_settings_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    settings_menu_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)
    # 매월 유동적으로 변하는 자동 만근 일수 계산 로직
    def get_mangeun_target():
        try:
            y, m = int(current['year']), int(current['month'])
            key = f"{y}_{m}"
            if key in MANGEUN_TARGETS: return int(MANGEUN_TARGETS[key])
            return 22 if calendar.monthrange(y, m)[1] == 31 else (20 if m == 2 else 21)
        except: return 22

    # 번호 터치 시 스마트폰 기본 전화 다이얼로 즉시 토스해 주는 함수
    # page.launch_url()은 최신 Flet에서 deprecated 되었고 Android APK에서
    # tel: 스킴이 무반응일 수 있어 UrlLauncher 외부 앱 모드로 실행한다.
    async def _launch_phone(phone_number):
        if not phone_number or phone_number == "미입력":
            return
        # 하이픈/공백 등은 제거하고 숫자와 선행 +만 유지
        raw = str(phone_number).strip()
        clean = "".join(ch for ch in raw if ch.isdigit() or ch == "+")
        if not clean:
            return
        print(f"[DEBUG] _launch_phone calling url_launcher.launch_url(tel:{clean})", flush=True)
        await url_launcher.launch_url(f"tel:{clean}", mode=ft.LaunchMode.EXTERNAL_APPLICATION)
        print(f"[DEBUG] _launch_phone launch_url call completed", flush=True)

    def make_call(phone_number):
        page.run_task(_launch_phone, phone_number)

    driving_subtab_state = {"value": "앞차"}
    driving_swipe_state = {"dx": 0.0}

    def switch_driving_subtab(name):
        driving_subtab_state["value"] = name
        refresh_input_tab_view()

    def update_driving_swipe(e):
        primary_delta = getattr(e, "primary_delta", None)
        if primary_delta is not None:
            driving_swipe_state["dx"] += primary_delta
        else:
            local_delta = getattr(e, "local_delta", None)
            driving_swipe_state["dx"] = getattr(local_delta, "x", 0.0) or 0.0

    def start_driving_swipe(e):
        driving_swipe_state["dx"] = 0.0

    def finish_driving_swipe(e):
        dx = driving_swipe_state["dx"]
        driving_swipe_state["dx"] = 0.0
        if dx <= -35 and driving_subtab_state["value"] == "앞차":
            switch_driving_subtab("뒷차")
        elif dx >= 35 and driving_subtab_state["value"] == "뒷차":
            switch_driving_subtab("앞차")

    # 🚍 운행정보 탭 내부의 내차/앞차/뒷차 요약 카드뷰 빌드
    def build_driving_summary_zone():
        def phone_action_row(phone):
            if phone == "미입력":
                return ft.Text("미입력", size=13, color=TEXT, weight="w500")
            return ft.Row([
                ft.GestureDetector(content=ft.Text(phone, size=13, color=TEXT, weight="w500", no_wrap=True), on_tap=lambda e, p=phone: make_call(p)),
                ft.IconButton(ft.Icons.PHONE, icon_color=GREEN, icon_size=18, width=28, height=28, padding=0, tooltip="전화 걸기", on_click=lambda e, p=phone: make_call(p)),
            ], spacing=4, alignment="start", vertical_alignment="center", tight=True)

        my_card = ft.Container(content=ft.Column([ft.Row([ft.Text("내차 정보", size=11, color=TEXT_SOFT, weight="w500"), flat_button(content=ft.Container(ft.Text("입력", size=10, weight="w500", color=BLUE), alignment=ft.Alignment.CENTER), on_click=lambda e: open_info_input_popup("내차"), bgcolor=SOFT_BUTTON, width=55, height=22, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4), padding=0))], alignment="spaceBetween"), ft.Text(f"노선: {input_data_state['route']}", size=14, weight="w500", color=TEXT), ft.Text(f"내차: {input_data_state['bus_no']}", size=14, weight="w500", color=TEXT), ft.Text(f"교대자: {input_data_state['relief_driver']}", size=14, weight="w500", color=TEXT), phone_action_row(input_data_state['relief_phone'])], spacing=2, tight=True), bgcolor=PANEL, border=ft.Border.all(1, LINE), border_radius=8, padding=10, expand=1)
        front_card = ft.Container(content=ft.Column([ft.Row([ft.Text("앞차 정보", size=11, color=TEXT_SOFT, weight="w500"), flat_button(content=ft.Container(ft.Text("입력", size=10, weight="w500", color=BLUE), alignment=ft.Alignment.CENTER), on_click=lambda e: open_info_input_popup("앞차"), bgcolor=SOFT_BUTTON, width=55, height=22, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4), padding=0))], alignment="spaceBetween"), ft.Text(input_data_state['front_bus'], size=14, weight="w500", color=TEXT), ft.Text(input_data_state['front_driver'], size=14, weight="w500", color=TEXT), phone_action_row(input_data_state['front_phone'])], spacing=2, tight=True), bgcolor=PANEL, border=ft.Border.all(1, LINE), border_radius=8, padding=10, expand=1)
        back_card = ft.Container(content=ft.Column([ft.Row([ft.Text("뒷차 정보", size=11, color=TEXT_SOFT, weight="w500"), flat_button(content=ft.Container(ft.Text("입력", size=10, weight="w500", color=BLUE), alignment=ft.Alignment.CENTER), on_click=lambda e: open_info_input_popup("뒷차"), bgcolor=SOFT_BUTTON, width=55, height=22, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4), padding=0))], alignment="spaceBetween"), ft.Text(input_data_state['back_bus'], size=14, weight="w500", color=TEXT), ft.Text(input_data_state['back_driver'], size=14, weight="w500", color=TEXT), phone_action_row(input_data_state['back_phone'])], spacing=2, tight=True), bgcolor=PANEL, border=ft.Border.all(1, LINE), border_radius=8, padding=10, expand=1)
        selected_name = driving_subtab_state["value"]
        front_tab = flat_button(content=ft.Text("앞차 정보", size=12, weight="w500"), expand=1, height=34, style=ft.ButtonStyle(color="white" if selected_name == "앞차" else TEXT_SOFT, bgcolor=BLUE_BG if selected_name == "앞차" else LINE, shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=lambda e: switch_driving_subtab("앞차"))
        back_tab = flat_button(content=ft.Text("뒷차 정보", size=12, weight="w500"), expand=1, height=34, style=ft.ButtonStyle(color="white" if selected_name == "뒷차" else TEXT_SOFT, bgcolor=BLUE_BG if selected_name == "뒷차" else LINE, shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=lambda e: switch_driving_subtab("뒷차"))
        selected_card = front_card if selected_name == "앞차" else back_card
        return ft.Container(content=ft.Column([ft.Text("운행 정보", size=14, weight="w500", color=TEXT), my_card, ft.Row([front_tab, back_tab], spacing=6), selected_card], spacing=8, horizontal_alignment="stretch"), padding=12, border=ft.Border.all(1, LINE), border_radius=10, margin=ft.Margin.only(top=12, bottom=10))

    # 하이픈(-) 자동 정렬 마법의 번호 교정 포맷 함수
    def final_format_phone(raw_value):
        return format_phone(raw_value)

    # 앞차/뒷차/내차 세부 입력용 팝업 조립 레이아웃 구역
    # 📇 앞차/뒷차 기사성함 입력 시, 기사연락처(전화번호부)에서 선택하면 전화번호가 자동으로 채워지는 드롭다운
    driver_list_dialog = ft.AlertDialog(modal=False)

    def build_driver_picker(name_field, phone_field):
        def pick_driver(val):
            if val and val != "직접입력":
                match = next((p for p in PHONEBOOK_LIST if p.get("name") == val), None)
                if match:
                    name_field.value = match.get("name", "")
                    phone_field.value = match.get("phone", "").replace("-", "")
            page.pop_dialog()
            page.update()

        def open_driver_list(e=None):
            names = ["직접입력"] + [p["name"] for p in PHONEBOOK_LIST if p.get("name")]
            rows = [ft.Container(content=ft.Text(n, size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER_LEFT, padding=ft.Padding.symmetric(vertical=10, horizontal=14), border_radius=6, bgcolor=ROW, on_click=lambda e, v=n: pick_driver(v)) for n in names]
            # ⚠️ 앞/뒷차 입력창(info_dialog)이 이미 떠 있는 상태에서 이 창을 별도 페이지-레벨 오버레이로 열면
            # 이미 열려있는 AlertDialog 뒤에 가려져서 탭해도 반응이 없어 보임 → 다이얼로그를 하나 더 쌓아서(page.show_dialog)
            # 그 위에 띄우고, 취소/선택 시 page.pop_dialog()로 닫으면 원래 입력창이 그대로 다시 보임
            driver_list_dialog.title = ft.Text("기사연락처에서 선택", size=15, weight="w500")
            driver_list_dialog.content = ft.Container(content=ft.Column(rows, spacing=6, scroll=ft.ScrollMode.AUTO, height=min(280, len(rows) * 48), horizontal_alignment="stretch"), width=260)
            driver_list_dialog.actions = [flat_button(content=ft.Container(ft.Text("취소", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=38, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=lambda e: page.pop_dialog())]
            page.show_dialog(driver_list_dialog)

        return ft.Container(content=ft.Text("기사연락처에서 선택 (탭)", size=13, color=TEXT_SOFT), width=252, height=44, border=ft.Border.all(1, BORDER), border_radius=6, padding=ft.Padding.symmetric(vertical=8, horizontal=10), alignment=ft.Alignment.CENTER_LEFT, on_click=open_driver_list)

    def open_info_input_popup(target_type):
        if target_type == "내차":
            has_registered_routes = bool(routes_state["routes"])
            sync_input_route_from_default()
            tf_route = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, 
                cursor_width=1,
                label="노선번호 (자동)" if has_registered_routes else "노선번호",
                value=input_data_state["route"].replace("미입력", ""),
                keyboard_type=ft.KeyboardType.TEXT,
                width=260,
                height=38,
                text_size=13,
                content_padding=8,
                disabled=has_registered_routes,
            )
            tf_bus_no = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="내차번호", value=input_data_state["bus_no"].replace("호","").replace("미입력",""), keyboard_type=ft.KeyboardType.NUMBER, width=260, height=38, text_size=13, content_padding=8)
            tf_relief_driver = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="교대자 성함", value=input_data_state["relief_driver"].replace("미입력",""), width=260, height=38, text_size=13, content_padding=8)
            tf_relief_phone = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="교대자 전화번호(숫자만)", value=input_data_state["relief_phone"].replace("-","").replace("미입력",""), keyboard_type=ft.KeyboardType.PHONE, width=260, height=38, text_size=13, content_padding=8)
            def save_my(e):
                if has_registered_routes:
                    sync_input_route_from_default()
                else:
                    input_data_state["route"] = tf_route.value if tf_route.value else "미입력"
                input_data_state["bus_no"] = f"{tf_bus_no.value}호" if tf_bus_no.value else "미입력"
                input_data_state["relief_driver"] = tf_relief_driver.value.strip() if tf_relief_driver.value and tf_relief_driver.value.strip() else "미입력"
                input_data_state["relief_phone"] = final_format_phone(tf_relief_phone.value) if tf_relief_phone.value else "미입력"
                page.run_task(save_all_to_client_storage); page.pop_dialog(); page.update(); rebuild_interface()
            info_dialog.title = ft.Text("내 차량 설정", size=14, weight="w500")
            info_dialog.content = ft.Container(content=ft.Column([tf_route, tf_bus_no, build_driver_picker(tf_relief_driver, tf_relief_phone), tf_relief_driver, tf_relief_phone], spacing=8, tight=True), width=260)
            info_dialog.actions = [ft.Row([
                flat_button(content=ft.Container(ft.Text("확인", size=13, weight="w500", color="white", no_wrap=True), alignment=ft.Alignment.CENTER), on_click=save_my, expand=1, height=38, bgcolor=BLUE_BG),
                flat_button(content=ft.Container(ft.Text("뒤로가기", size=12, weight="w500", color=TEXT, no_wrap=True), alignment=ft.Alignment.CENTER), on_click=lambda e: page.pop_dialog(), expand=1, height=38, bgcolor=SOFT_BG),
            ], spacing=8, width=260)]
        elif target_type == "앞차":
            tf_f_bus, tf_f_driver, tf_f_phone = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="앞차번호", value=input_data_state["front_bus"].replace("호","").replace("미입력",""), keyboard_type=ft.KeyboardType.NUMBER, width=260, height=38, text_size=13, content_padding=8), ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="기사성함", value=input_data_state["front_driver"].replace("미입력",""), width=260, height=38, text_size=13, content_padding=8), ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="전화번호(숫자만)", value=input_data_state["front_phone"].replace("-","").replace("미입력",""), keyboard_type=ft.KeyboardType.PHONE, width=260, height=38, text_size=13, content_padding=8)
            def save_front(e):
                input_data_state["front_bus"], input_data_state["front_driver"], input_data_state["front_phone"] = f"{tf_f_bus.value}호" if tf_f_bus.value else "미입력", tf_f_driver.value if tf_f_driver.value else "미입력", final_format_phone(tf_f_phone.value) if tf_f_phone.value else "미입력"
                page.run_task(save_all_to_client_storage); page.pop_dialog(); page.update(); rebuild_interface()
            # ⌨️ title/content/actions을 AlertDialog 표준 슬롯대로 나눠서 넣음.
            # actions는 Flutter의 진짜 다이얼로그 액션바라서 content가 아무리 커도, 키보드가 떠도 항상 화면에 고정으로 보임.
            info_dialog.title = ft.Text("앞차 정보 입력", size=14, weight="w500")
            info_dialog.content = ft.Container(content=ft.Column([tf_f_bus, build_driver_picker(tf_f_driver, tf_f_phone), tf_f_driver, tf_f_phone], spacing=10, tight=True), width=260)
            info_dialog.actions = [ft.Row([
                flat_button(content=ft.Container(ft.Text("확인", size=13, weight="w500", color="white", no_wrap=True), alignment=ft.Alignment.CENTER), on_click=save_front, expand=1, height=38, bgcolor=BLUE_BG),
                flat_button(content=ft.Container(ft.Text("뒤로가기", size=12, weight="w500", color=TEXT, no_wrap=True), alignment=ft.Alignment.CENTER), on_click=lambda e: page.pop_dialog(), expand=1, height=38, bgcolor=SOFT_BG),
            ], spacing=8, width=260)]
        elif target_type == "뒷차":
            tf_b_bus, tf_b_driver, tf_b_phone = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="뒷차번호", value=input_data_state["back_bus"].replace("호","").replace("미입력",""), keyboard_type=ft.KeyboardType.NUMBER, width=260, height=38, text_size=13, content_padding=8), ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="기사성함", value=input_data_state["back_driver"].replace("미입력",""), width=260, height=38, text_size=13, content_padding=8), ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="전화번호 (숫자만)", value=input_data_state["back_phone"].replace("-","").replace("미입력",""), keyboard_type=ft.KeyboardType.PHONE, width=260, height=38, text_size=13, content_padding=8)
            def save_back(e):
                input_data_state["back_bus"], input_data_state["back_driver"], input_data_state["back_phone"] = f"{tf_b_bus.value}호" if tf_b_bus.value else "미입력", tf_b_driver.value if tf_b_driver.value else "미입력", final_format_phone(tf_b_phone.value) if tf_b_phone.value else "미입력"
                page.run_task(save_all_to_client_storage); page.pop_dialog(); page.update(); rebuild_interface()
            info_dialog.title = ft.Text("뒷차 정보 입력", size=14, weight="w500")
            info_dialog.content = ft.Container(content=ft.Column([tf_b_bus, build_driver_picker(tf_b_driver, tf_b_phone), tf_b_driver, tf_b_phone], spacing=10, tight=True), width=260)
            info_dialog.actions = [ft.Row([
                flat_button(content=ft.Container(ft.Text("확인", size=13, weight="w500", color="white", no_wrap=True), alignment=ft.Alignment.CENTER), on_click=save_back, expand=1, height=38, bgcolor=BLUE_BG),
                flat_button(content=ft.Container(ft.Text("뒤로가기", size=12, weight="w500", color=TEXT, no_wrap=True), alignment=ft.Alignment.CENTER), on_click=lambda e: page.pop_dialog(), expand=1, height=38, bgcolor=SOFT_BG),
            ], spacing=8, width=260)]
        page.show_dialog(info_dialog)

    info_dialog = ft.AlertDialog(
        modal=False,
        content=ft.Container(),
        scrollable=True,
        alignment=ft.Alignment(0, -1),
        inset_padding=ft.Padding.only(left=24, right=24, top=12, bottom=12),
    )
    def refresh_input_tab_view(): input_zone_container.controls.clear(); input_zone_container.controls.append(build_driving_summary_zone()); page.update()

    # 📅 [캘린더 렌더러] 매달 달력 날짜 그리드 및 실시간 만근 카운트 일체 갱신 함수
    # 🔁 특정 날짜가 반복패턴상 몇 번째 슬롯인지 계산해서 상태를 돌려줌 (패턴 미설정 시 None)
    def get_pattern_status(date_key):
        return get_repeating_pattern_status(pattern_state, WORK_PATTERNS, date_key)

    # 📌 해당 날짜의 실제 표시용 근무정보: 수동입력 있으면 그걸 우선, 없으면 반복패턴으로 자동 채움
    def get_effective_day_info(date_key):
        manual = USER_SCHEDULES.get(date_key)
        if manual:
            result = dict(manual)
            result["memo"] = DATE_MEMOS.get(date_key, "")
            return result
        p_status = get_pattern_status(date_key)
        if p_status:
            return {"status": p_status, "start_time": "", "order_no": "", "memo": DATE_MEMOS.get(date_key, "")}
        return {"status": "", "start_time": "", "order_no": ""}

    def departure_for(date_key, day_info):
        """그날의 출발 차고지. 저장된 값이 없으면 팝업과 같은 시간표에서 찾는다."""
        departure = str(day_info.get("departure", "") or "").strip()
        status = day_info.get("status", "")
        if (departure or not day_info.get("start_time") or status not in ("오전", "오후")
                or day_info.get("start_time_override", False) is True):
            return departure
        route_number, service = day_route_service(date_key, day_info)
        schedule = lookup_schedule(route_number, service, status, day_info.get("order_no", ""))
        return schedule.get("departure", "") if schedule else ""

    def day_route_service(date_key, day_info):
        """그날의 노선번호와 운행 구분(평일·토요일·공휴일). 노선을 모르면 빈 글자."""
        route_id, route_number = day_info.get("route_id", ""), day_info.get("route_number", "")
        route = find_route(routes_state, route_id) or find_route_by_number(routes_state, route_number)
        if route is None and not route_id and not route_number:
            route = default_route(routes_state)
        if route is None:
            return "", ""
        return route["route_number"], service_for_date(
            route["route_number"], day_type_for_date(date_key, lambda key: bool(get_holiday_name(key))),
            day_info.get("service_type", ""),
        )

    def day_trips(date_key):
        """그날의 회차 출발 시간. 알람과 위젯이 함께 쓴다. 첫탕을 정하지 않은 날은 비어 있다."""
        info = get_effective_day_info(date_key)
        start, status = str(info.get("start_time", "") or ""), info.get("status", "")
        if not start or status not in WORK_STATUSES:
            return []
        route_number, service = day_route_service(date_key, info)
        return lookup_trips(route_number, service, status, info.get("order_no", ""), start)

    def clear_expired_date_alarms(now=None):
        """Clear only expired per-date alarm overrides; preserve work data and memos."""
        current_time = now or datetime.now(KST)
        cleared = 0
        for date_key, info in USER_SCHEDULES.items():
            if not isinstance(info, dict):
                continue
            try:
                work_date = datetime.strptime(date_key, "%Y-%m-%d").date()
            except (TypeError, ValueError):
                continue
            if not is_expired_date_alarm(
                work_date=work_date, day_info=info, timezone=KST, now=current_time,
            ):
                continue
            info["alarm_mode"] = ""
            info["alarm_offset_minutes"] = 0
            info["alarm_time"] = ""
            cleared += 1
        return cleared


    def refresh_next_work():
        """달력 위에 다음 근무를 적는다. 입력된 근무가 없으면 사용법을 안내한다."""
        # 웹(아이폰)에서는 알람이 울리지 않으므로 알람 시간을 적지 않는다.
        settings = AlarmSettings() if page.web else AlarmSettings.from_dict(alarm_settings_state)
        line = next_work_line(
            get_day_info=get_effective_day_info, work_statuses=WORK_STATUSES,
            settings=settings, timezone=KST, now=datetime.now(KST),
        )
        next_work_text.value = f"다음 근무  {line}" if line else "날짜를 눌러 근무를 입력하세요"
        next_work_text.size = fit_text_size(
            next_work_text.value, (page.width or 400) - 24, 12, 10)
        next_work_text.color = TEXT_MID

    def rebuild_interface():
        nonlocal USER_SCHEDULES, MANGEUN_TARGETS
        ensure_device_calendar()
        today = datetime.now(KST)
        if clear_expired_date_alarms(today):
            page.run_task(save_all_to_client_storage)
        refresh_next_work()
        today_y, today_m, today_d = today.year, today.month, today.day
        month_title.value = f"{current['year']}년 {current['month']}월"
        today_month_button.visible = not (
            current["year"] == today_y and current["month"] == today_m)
        month_prefix = f"{current['year']}-{current['month']:02d}"
        month_data = {k: v for k, v in USER_SCHEDULES.items() if k.startswith(month_prefix)}
        days_in_month = calendar.monthrange(current['year'], current['month'])[1]
        month_effective_statuses = [get_effective_day_info(f"{month_prefix}-{d:02d}").get("status", "") for d in range(1, days_in_month + 1)]
        work_days, off_days = sum(1 for s in month_effective_statuses if s in WORK_STATUSES), sum(1 for s in month_effective_statuses if s in OFF_STATUSES)
        morning_days = sum(1 for s in month_effective_statuses if s == "오전")
        afternoon_days = sum(1 for s in month_effective_statuses if s == "오후")
        m_target = get_mangeun_target(); mangeun_display_box.content.value = str(m_target)
        annual_used = sum(1 for date_key, info in USER_SCHEDULES.items() if date_key.startswith(f"{current['year']}-") and isinstance(info, dict) and info.get("status") == "연차")
        annual_total = calculate_annual_leave(join_date_state["value"], today.date())
        annual_remaining = max(0, annual_total - annual_used)
        pay_grade = calculate_pay_grade(join_date_state["value"], today.date())
        join_date_display = join_date_state["value"].replace("-", ".") or "미설정"
        join_date_text.value = f"입사일: {join_date_display}" + (f" ({pay_grade})" if pay_grade else "")
        summary_text_width = max(1, ((page.width or 400) - 9) / 2 - 20)
        join_date_text.size = fit_text_size(
            join_date_text.value, summary_text_width, 9.5, 7.0, bold=True,
        )
        stats_text.value = f"근무: {work_days}"
        morning_count_text.value = f"오전: {morning_days}"
        afternoon_count_text.value = f"오후: {afternoon_days}"
        mangeun_text.value, mangeun_value_text.value = f"휴무: {off_days}", f"만근: {m_target}"
        annual_used_text.value = f"연차사용: {annual_used}"
        annual_remaining_text.value = f"남은연차: {annual_remaining}"

        calendar_grid.controls.clear()
        cal = calendar.Calendar(firstweekday=6)
        weeks = cal.monthdatescalendar(current['year'], current['month'])
        # 📐 화면 높이에 맞춰 날짜칸 크기 자동 계산 (기기/글자크기 상관없이 화면에 맞게 조정)
        # ⚠️ 모바일 크롬은 주소창이 접히고 펴지는 순간 page.height가 비정상적으로 작은 값(예: 100~200)을
        # 순간적으로 보고할 때가 있음 → 이 이상값을 걸러내고 마지막 정상값을 재사용
        raw_h = page.height or 700
        if raw_h < 400:
            screen_h = rebuild_interface._last_good_h if hasattr(rebuild_interface, "_last_good_h") else 700
        else:
            screen_h = raw_h
            rebuild_interface._last_good_h = raw_h
        # 실제 본문 높이에는 page padding, SafeArea와 하단 메뉴가 이미 제외되어 있다.
        # 첫 레이아웃 전에는 기존 화면 높이로 추정하고, 크기 이벤트 후 실제 높이를 사용한다.
        viewport_h = calendar_layout["viewport_height"]
        if viewport_h is None:
            viewport_h = screen_h - top_inset - BOTTOM_BAR_HEIGHT - 8
        available_h = max(0, viewport_h - header_nav.height - guide_text.height
                          - calendar_layout["weekday_height"])
        # 매달 주 수로 새로 계산한다. 이전 달의 내용 높이가 최소 높이로 남지 않는다.
        cell_h = max(60, available_h / len(weeks))
        for week in weeks:
            week_events = {
                cell_date: without_work_duplicates(
                    entries_on(cell_date), get_effective_day_info(cell_date.isoformat()).get("status", ""),
                ) for cell_date in week
            }
            # 일정이 있는 주는 모든 칸의 맨 아래에 일정 한 줄을 비워 근무 글자 높이를 맞춘다.
            event_space = CALENDAR_EVENT_LINE_HEIGHT if any(week_events.values()) else 0
            # 근무·시간·출발지·메모 줄. 칸이 낮은 달(6주)에도 글자가 작아지지 않게 글자 크기만큼 나눈다.
            line_heights = split_line_heights(
                min(cell_h - 29, cell_h - 20 - event_space), CALENDAR_LINE_HEIGHTS)
            week_row = ft.Row(alignment="spaceAround", spacing=0)
            for cell_date in week:
                # 앞뒤 달 날짜도 근무까지 보여주되 연하게 하고, 이번 달 집계에는 넣지 않는다.
                day = cell_date.day
                weekday = cell_date.weekday()
                date_key = cell_date.isoformat()
                day_info = get_effective_day_info(date_key)
                status, start_time, order_no = day_info.get("status", ""), day_info.get("start_time", ""), day_info.get("order_no", "")
                route_number = day_info.get("route_number", "")
                text_color = status_color(status) if status else TEXT
                route_id = day_info.get("route_id", "")
                historical_deleted_route = (
                    date_key < datetime.now(KST).strftime("%Y-%m-%d")
                    and bool(route_id)
                    and find_route(routes_state, route_id) is None
                )
                show_route_number = len(routes_state["routes"]) > 1 or historical_deleted_route
                status_order = str(order_no) if status in ("오전", "오후", "전일", "근무") and order_no else ""
                # 첫탕 시간을 가장 크게, 근무를 그다음으로 쓴다. 글자 하단이 잘리지 않도록
                # 줄 높이를 글자의 1.5배로 두고, 칸이 낮거나 좁으면 그만큼 줄인다.
                cell_text_width = max(1, ((page.width or 400) - 8) / 7 - 5)
                status_limit, time_limit, departure_limit = (height / 1.5 for height in line_heights[:3])
                calendar_time_size = fit_text_size(
                    start_time, cell_text_width, min(14, time_limit), 8, bold=True)
                calendar_status_size = fit_text_size(
                    status, cell_text_width - (8 if status_order else 0), min(11.5, status_limit), 7, bold=True)
                calendar_order_size = calendar_status_size * 0.7
                calendar_route_number = ""
                if show_route_number and status in ("오전", "오후"):
                    stored_number = str(route_number or "").strip()
                    stored_id = day_info.get("route_id", "")
                    calendar_route = find_route(routes_state, stored_id) or find_route_by_number(routes_state, stored_number)
                    if calendar_route is None and not stored_id and not stored_number:
                        calendar_route = default_route(routes_state)
                    number = str(calendar_route["route_number"] if calendar_route else stored_number).strip()
                    calendar_route_number = number.removeprefix("급행").strip()
                route_font_size = calendar_status_size * 0.8
                status_font_size = calendar_status_size
                order_font_size = calendar_order_size
                if calendar_route_number:
                    # 셀의 여유 폭을 기준으로 상태줄만 함께 축소한다. 시간 크기는 유지한다.
                    available_width = cell_text_width
                    estimated_width = (len(calendar_route_number) * route_font_size * 0.75
                                       + len(status) * status_font_size * 1.15
                                       + len(status_order) * order_font_size * 0.75 + 2)
                    fit_ratio = min(1.0, available_width / estimated_width)
                    route_font_size *= fit_ratio
                    status_font_size *= fit_ratio
                    order_font_size *= fit_ratio
                route_prefix = ([ft.Text(
                    calendar_route_number, size=route_font_size,
                    weight="w500", color=RED, no_wrap=True,
                ), ft.Container(width=1)] if calendar_route_number else [])
                status_display = ft.Row(route_prefix + [
                    ft.Text(status, size=status_font_size, weight="w500", color=text_color, no_wrap=True),
                ] + ([ft.Text(status_order, size=order_font_size, weight="normal", color=TEXT_SOFT, no_wrap=True)] if status_order else []), alignment="center", vertical_alignment="center", spacing=0, tight=True)
                if status:
                    status_display = ft.Container(
                        content=status_display, bgcolor=ft.Colors.with_opacity(0.10, text_color), border_radius=4,
                        height=calendar_status_size * 1.5, alignment=ft.Alignment.CENTER,
                        margin=ft.Margin.symmetric(horizontal=2),
                    )
                time_text = ft.Text(start_time, size=calendar_time_size, color=TEXT_SOFT, no_wrap=True) if start_time and status != "휴무" else None
                time_display = ft.Row([time_text] if time_text else [], alignment="center", vertical_alignment="center", spacing=0)
                departure = departure_for(date_key, day_info)
                departure_display = ft.Row([ft.Text(
                    departure, size=fit_text_size(departure, cell_text_width, min(10, departure_limit), 7), weight="normal", color=TEXT_SOFT,
                    no_wrap=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                    text_align="center", expand=True,
                )], alignment="center", vertical_alignment="center", spacing=0) if departure and time_text else None
                holiday_name = (get_holiday_name(date_key) or "").replace("기독탄신일", "성탄절")  # 칸이 좁다
                lunar_marker = get_lunar_marker(cell_date.year, cell_date.month, day)
                day_number_color = RED if (weekday == 6 or holiday_name) else (BLUE if weekday == 5 else TEXT)
                has_date_alarm = day_info.get("alarm_mode", "") in ("relative", "direct")
                memo_text = DATE_MEMOS.get(date_key, "")
                memo_width = max(1, ((page.width or 400) - 8) / 7 - 6)
                # 날짜마다 크기가 달라 보이지 않도록 길이와 상관없이 한글 여섯 자쯤 들어가는 한 크기로 쓴다.
                memo_size = min(8, max(6.5, memo_width / 6.4), line_heights[3] / 1.6)
                memo_control = ft.Text(memo_text, size=memo_size, color=TEXT_SOFT, no_wrap=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, text_align="center", expand=True) if memo_text else None
                memo_display = ft.Row([memo_control] if memo_control else [], alignment="center", vertical_alignment="center", spacing=0, height=line_heights[3])
                is_today = cell_date == today.date()
                date_labels = []
                if holiday_name:
                    date_labels.append(ft.Text(holiday_name, size=7, weight="normal", color=RED, no_wrap=True, overflow=ft.TextOverflow.VISIBLE))
                if lunar_marker and not holiday_name:  # 공휴일과 겹치면 공휴일 이름만 표시
                    date_labels.append(ft.Text(lunar_marker, size=7, color=TEXT_FAINT, no_wrap=True, overflow=ft.TextOverflow.VISIBLE))
                # ==========================================================
                # [UI 개선]
                # 오늘 날짜 강조 방식을
                # 파란 테두리 → 숫자 강조 방식으로 변경
                # ==========================================================
                day_number_display = ft.Container(
                    content=ft.Text(f"{day}", size=11.5, color="white" if is_today else day_number_color),
                    width=18, height=18, border_radius=9, alignment=ft.Alignment.CENTER,
                    bgcolor=BLUE_BG if is_today else None,
                )
                day_number_row = ft.Row(
                    [day_number_display] +
                    # 알람 아이콘이 날짜숫자에 바짝 붙어 보이던 것을 살짝 띄우기 위해 spacing을 3→6으로 확대
                    ([ft.Container(content=ft.Icon(ft.Icons.ALARM, size=10, color=TEXT_FAINT, tooltip="날짜별 알람 설정됨"), padding=ft.Padding.only(top=2))] if has_date_alarm else []) +
                    ([ft.Container(content=ft.Column(date_labels, spacing=0, tight=True), padding=ft.Padding.only(top=2))] if date_labels else []),
                    alignment="start", vertical_alignment="start", spacing=2,
                )
                # 오늘 날짜 셀만 폭이 좁아져 "오후(6)" 같은 상태문구가 줄바꿈되던 버그 →
                # 굵은 파란 테두리(2px)를 없애고 모든 셀과 동일한 얇은 회색 테두리로 통일하면서 함께 해결됨
                day_header = ft.Container(content=day_number_row, left=1, right=1, top=1)
                day_body = ft.Container(
                    content=ft.Column([
                        ft.Container(content=line, expand=max(1, round(height * 100)), alignment=ft.Alignment.CENTER)
                        for height, line in zip(line_heights, (
                            [status_display, time_display, departure_display, memo_display]
                            if departure_display is not None
                            else [status_display, time_display, memo_display, None]))
                    ], horizontal_alignment="stretch", spacing=0),
                    left=1, right=1, top=19, bottom=event_space,
                )
                # 개인 일정은 주황 바탕, 구글 일정은 초록 바탕의 작은 글자로 맨 아래에 써서 메모(검정)와 구분한다.
                # 아래쪽에 비어 있는 근무 줄만큼 더 보여주고(최대 3개) 나머지는 +개수로 적는다.
                filled_lines = ([status, time_text, departure, memo_text] if departure_display is not None
                                else [status, time_text, memo_text, ""])
                free_lines = 0
                while free_lines < 4 and not filled_lines[3 - free_lines]:
                    free_lines += 1
                # 줄 안의 여백(2)까지 일정에 쓴다.
                free_height = sum(line_heights[4 - free_lines:]) + 2 if free_lines else 0
                shown_events, hidden_events = calendar_lines(
                    week_events[cell_date], min(3, 1 + int(free_height // CALENDAR_EVENT_LINE_HEIGHT)))
                event_lines = []
                for index, event in enumerate(shown_events):
                    title = event["title"]
                    event_color, event_bgcolor = ((GOOGLE_TEXT, GOOGLE_BG) if event.get("google")
                                                  else (EVENT_TEXT, EVENT_BG))
                    extra = f"+{hidden_events}" if hidden_events and index == len(shown_events) - 1 else ""
                    title_width = memo_width - (len(extra) * 5 + 1 if extra else 0)
                    event_lines.append(ft.Container(
                        content=ft.Row([
                            ft.Text(title, size=fit_text_size(title, title_width, 8, 6.5), color=event_color,
                                    no_wrap=True, max_lines=1, overflow=ft.TextOverflow.CLIP,
                                    text_align="center", expand=True),
                            *([ft.Text(extra, size=7, weight="w500", color=event_color, no_wrap=True)] if extra else []),
                        ], spacing=1, vertical_alignment="center"),
                        height=CALENDAR_EVENT_LINE_HEIGHT - 1, bgcolor=event_bgcolor, border_radius=2,
                        padding=ft.Padding.symmetric(horizontal=1), clip_behavior=ft.ClipBehavior.HARD_EDGE,
                    ))
                event_strip = ft.Container(
                    content=ft.Column(event_lines, spacing=1, tight=True, horizontal_alignment="stretch"),
                    left=1, right=1, bottom=1,
                )
                day_box = ft.Container(content=ft.Stack([
                    day_header,
                    day_body,
                    *([event_strip] if event_lines else []),
                ], opacity=1 if cell_date.month == current['month'] else 0.38), bgcolor=TODAY_BG if is_today else BG, padding=0, border=CALENDAR_FIRST_CELL_BORDER if cell_date == week[0] else CALENDAR_CELL_BORDER, border_radius=0, height=cell_h, expand=1, on_click=lambda e, dk=date_key: open_input_popup(dk))
                week_row.controls.append(day_box)
            calendar_grid.controls.append(week_row)
        if current_tab == "근무현황": refresh_input_tab_view()
        page.update()

    # 날짜 다이얼로그 호출 및 휠 스크롤 시간 초기화 매칭 함수
    # 🔧 근무변경 메뉴에서 고를 수 있는 상태 목록
    STATUS_OPTIONS = ["변경없음", "직접입력", "월차", "연차", "휴무", "오전", "오후", "교육", "휴가", "조퇴", "병가", "대체근무"]
    # edited: 팝업을 연 뒤 근무·노선·시간·순번 중 하나라도 직접 골랐는지 여부
    pending_status_state = {"value": "", "edited": False}
    current_status_display = ft.Text("미설정", size=15, weight="w600", color=TEXT_SOFT, expand=True)
    custom_status_field = ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="근무 상태 직접입력", height=44, text_size=14)

    def close_status_picker(e=None):
        status_picker_popup_layer.visible = False
        page.update()

    def apply_status_selection(value):
        pending_status_state["value"] = value
        pending_status_state["edited"] = True
        current_status_display.value = f"현재설정: {value}" if value else "현재설정: 미설정"
        current_status_display.color = status_color(value) if value else TEXT_SOFT
        refresh_date_first_trip()
        status_picker_popup_layer.visible = False
        page.update()

    def confirm_custom_status(e):
        if custom_status_field.value and custom_status_field.value.strip():
            apply_status_selection(custom_status_field.value.strip())
        else:
            close_status_picker()

    def show_status_list(e=None):
        rows = []
        for opt in STATUS_OPTIONS:
            if opt == "변경없음":
                rows.append(ft.Container(content=ft.Text(opt, size=15, color=TEXT_SOFT), alignment=ft.Alignment.CENTER_LEFT, padding=ft.Padding.symmetric(vertical=10, horizontal=14), border_radius=6, bgcolor=ROW, on_click=lambda e: close_status_picker()))
            elif opt == "직접입력":
                rows.append(ft.Container(content=ft.Text(opt, size=15, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER_LEFT, padding=ft.Padding.symmetric(vertical=10, horizontal=14), border_radius=6, bgcolor=ROW, on_click=show_custom_input))
            else:
                rows.append(ft.Container(content=ft.Text(opt, size=15, weight="w500", color=status_color(opt)), alignment=ft.Alignment.CENTER_LEFT, padding=ft.Padding.symmetric(vertical=10, horizontal=14), border_radius=6, bgcolor=ROW, on_click=lambda e, v=opt: apply_status_selection(v)))
        status_picker_popup_layer.content = make_full_width_sheet(ft.Column([
                ft.Text("근무변경", size=16, weight="w600", color=TEXT),
                ft.Column(rows, spacing=6, scroll=ft.ScrollMode.AUTO, height=min(380, len(STATUS_OPTIONS) * 48), horizontal_alignment="stretch"),
                ft.Divider(height=1),
                ft.Row([flat_button(content=ft.Container(ft.Text("취소", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=close_status_picker)], spacing=8),
            ], spacing=10, tight=True, horizontal_alignment="stretch"))
        page.update()

    def show_custom_input(e):
        custom_status_field.value = ""
        status_picker_popup_layer.content = make_full_width_sheet(ft.Column([
                ft.Text("근무 상태 직접입력", size=16, weight="w600", color=TEXT),
                custom_status_field,
                ft.Row([
                    flat_button(content=ft.Container(ft.Text("확인", size=14, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=BLUE_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=confirm_custom_status),
                    flat_button(content=ft.Container(ft.Text("취소", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=show_status_list),
                ], spacing=8),
            ], spacing=12, tight=True, horizontal_alignment="stretch"))
        page.update()

    def open_status_picker(e):
        show_status_list()
        status_picker_popup_layer.visible = True
        page.update()

    def open_input_popup(date_key):
        current["selected_date"] = date_key
        if clear_expired_date_alarms():
            page.run_task(save_all_to_client_storage)
        popup_date_title.value = date_key
        day_info = get_effective_day_info(date_key)
        current_time, current_order = day_info.get("start_time", ""), day_info.get("order_no", "")
        stored_route_id = str(day_info.get("route_id", "") or "")
        stored_route_number = str(day_info.get("route_number", "") or "").strip()
        resolved_route = find_route(routes_state, stored_route_id)
        if resolved_route is None:
            resolved_route = find_route_by_number(routes_state, stored_route_number)
        fallback_route = (
            default_route(routes_state)
            if resolved_route is None and not stored_route_id and not stored_route_number
            else None
        )
        active_route = resolved_route or fallback_route
        date_route_state["route_id"] = active_route["id"] if active_route else stored_route_id
        date_route_state["route_number"] = (
            active_route["route_number"] if active_route else stored_route_number
        )

        # 예전 route_id가 저장된 일정은 같은 노선번호의 현재 노선으로 연결만 복구한다.
        stored_schedule = USER_SCHEDULES.get(date_key)
        if (
            resolved_route is not None
            and isinstance(stored_schedule, dict)
            and (
                stored_schedule.get("route_id") != resolved_route["id"]
                or str(stored_schedule.get("route_number", "") or "").strip()
                != str(resolved_route["route_number"])
            )
        ):
            stored_schedule["route_id"] = resolved_route["id"]
            stored_schedule["route_number"] = resolved_route["route_number"]
            page.run_task(save_all_to_client_storage)

        date_route_state["service_type"] = str(day_info.get("service_type", "") or "")
        date_route_state["departure"] = str(day_info.get("departure", "") or "")
        date_route_state["override"] = (
            day_info.get("start_time_override", False) is True
            or (bool(current_time) and resolved_route is None)
        )
        existing_status = day_info.get("status", "")
        pending_status_state["value"] = existing_status
        pending_status_state["edited"] = False
        current_status_display.value = f"현재설정: {existing_status}" if existing_status else "현재설정: 미설정"
        current_status_display.color = status_color(existing_status) if existing_status else TEXT_SOFT
        order_value_state["value"] = str(current_order) if current_order else ""
        order_display_box.content.value = f"{current_order}번" if current_order else "선택"
        order_display_box.content.color = BLUE if current_order else TEXT_SOFT
        if current_time and ":" in current_time:
            h, m = map(int, current_time.split(":"))
            selected_time_state["hour"], selected_time_state["minute"] = h, m
            hour_display_box.content.value, minute_display_box.content.value = f"{h:02d}", f"{m:02d}"
            hour_display_box.content.color, minute_display_box.content.color = BLUE, BLUE
        else:
            selected_time_state["hour"], selected_time_state["minute"] = None, None
            hour_display_box.content.value, minute_display_box.content.value = "시간", "분"
            hour_display_box.content.color, minute_display_box.content.color = TEXT_SOFT, TEXT_SOFT
        memo_field.value = DATE_MEMOS.get(date_key, "")
        refresh_event_summary()
        alarm_mode = day_info.get("alarm_mode", "")
        if alarm_mode == "relative":
            date_alarm_dropdown.value = f"relative_{day_info.get('alarm_offset_minutes', 0)}"
        elif alarm_mode in ("off", "direct"):
            date_alarm_dropdown.value = alarm_mode
        else:
            date_alarm_dropdown.value = "default"
        date_alarm_direct_time.value = day_info.get("alarm_time", "")
        date_alarm_display_state["selected"] = alarm_mode in ("relative", "direct", "off")
        refresh_date_first_trip(reset_override=False)
        update_date_alarm_ui()
        calendar_layout["edit_height"] = calendar_layout["viewport_height"]
        calendar_layout["edit_width"] = page.width
        popup_layer.content, popup_layer.visible = popup_card, True; page.update()

    # 근무 저장 및 삭제 처리 함수
    def select_status_and_save(action):
        target_date = current["selected_date"]
        if action == "선택취소":
            USER_SCHEDULES.pop(target_date, None); DATE_MEMOS.pop(target_date, None); page.run_task(save_all_to_client_storage); page.run_task(reconcile_alarms, "schedule_deleted"); popup_layer.visible = False; rebuild_interface(); return
        memo_value = memo_field.value.strip() if memo_field.value else ""
        if memo_value:
            DATE_MEMOS[target_date] = memo_value
        else:
            DATE_MEMOS.pop(target_date, None)
        status_value = pending_status_state["value"]
        # 반복 패턴 날짜에서 메모만 바꾼 경우 근무는 저장하지 않는다.
        # 저장하면 그날 근무가 고정되어 이후 패턴 변경을 따라가지 못한다.
        follows_pattern = (
            target_date not in USER_SCHEDULES
            and not pending_status_state.get("edited")
            and (date_alarm_dropdown.value or "default") == "default"
            and status_value == get_pattern_status(target_date)
        )
        if not status_value or follows_pattern:
            page.run_task(save_all_to_client_storage); page.run_task(reconcile_alarms, "schedule_saved"); popup_layer.visible = False; rebuild_interface(); return
        h, m = selected_time_state["hour"], selected_time_state["minute"]
        final_time = f"{h:02d}:{m:02d}" if (status_value != "휴무" and h is not None and m is not None) else ""
        selection = date_alarm_dropdown.value or "default"
        alarm_mode, alarm_offset, alarm_time = "", 0, ""
        if selection.startswith("relative_"):
            if not final_time:
                date_alarm_dropdown.error_text = "첫탕 시간을 먼저 선택하거나 직접 시간을 입력하세요."
                page.update(); return
            alarm_mode, alarm_offset = "relative", int(selection.split("_", 1)[1])
        elif selection == "direct":
            candidate = (date_alarm_direct_time.value or "").strip()
            try:
                alarm_time = parse_direct_alarm_time(candidate)
            except ValueError:
                date_alarm_dropdown.error_text = "직접 알람 시간을 숫자 4자리로 입력하세요. 예: 0530"
                page.update(); return
            alarm_mode = "direct"
        elif selection == "off":
            alarm_mode = "off"
        selected_route = selected_date_route()
        USER_SCHEDULES[target_date] = {
            "status": status_value, "start_time": final_time,
            "order_no": "" if status_value == "휴무" else order_value_state["value"],
            "route_id": selected_route["id"] if selected_route else date_route_state["route_id"],
            "route_number": selected_route["route_number"] if selected_route else date_route_state["route_number"],
            "start_time_override": date_route_state["override"],
            "service_type": date_route_state.get("service_type", ""),
            "departure": "" if date_route_state["override"] else date_route_state.get("departure", ""),
            "alarm_mode": alarm_mode, "alarm_offset_minutes": alarm_offset,
            "alarm_time": alarm_time,
        }
        page.run_task(save_all_to_client_storage); page.run_task(reconcile_alarms, "schedule_saved"); popup_layer.visible = False; rebuild_interface()

    # 📌 개인 일정 ----------------------------------------------------------
    event_view_state = {"view": "list"}
    event_summary_text = ft.Text("", size=13, color=TEXT_FAINT, expand=True, text_align="right", no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
    event_summary_row = sheet_row("일정", event_summary_text, on_click=lambda e: open_event_popup())

    def selected_events():
        return entries_on(date.fromisoformat(current["selected_date"]))

    def refresh_event_summary():
        events = selected_events()
        if events:
            more = f" 외 {len(events) - 1}개" if len(events) > 1 else ""
            event_summary_text.value = f"{events[0]['time']} {events[0]['title']}".strip() + more
            event_summary_text.color = TEXT
        else:
            event_summary_text.value = "눌러서 추가"
            event_summary_text.color = TEXT_FAINT

    def event_button(label, color, on_click, expand=1):
        return flat_button(
            label, bgcolor=color, color=TEXT if color == SOFT_BUTTON else "white", expand=expand, height=40, on_click=on_click,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0),
        )

    def show_event_view(view, controls, height=None):
        event_view_state["view"] = view
        event_popup_layer.content = make_full_width_sheet(ft.Column(
            controls, spacing=8, tight=True, horizontal_alignment="stretch", height=height,
            scroll=ft.ScrollMode.AUTO if height else None,
        ), top=12)
        event_popup_layer.visible = True
        page.update()

    def close_event_popup(e=None):
        event_popup_layer.visible = False
        page.update()

    def event_popup_back():
        if event_view_state["view"] == "list":
            close_event_popup()
        else:
            open_event_popup()

    def open_event_popup(message=""):
        day_text = current["selected_date"].replace("-", ".")
        rows = []
        for event in selected_events():
            if event.get("google"):
                # 구글 일정은 보기만 한다. 고치는 것은 구글 캘린더 앱에서 한다.
                rows.append(ft.Container(
                    content=ft.Row([
                        ft.Text(event["time"] or "종일", size=14, weight="w500", color=GREEN, width=48),
                        ft.Column([
                            ft.Text(event["title"], size=15, weight="w500", color=TEXT),
                            ft.Text(describe_device_event(event), size=11, color=TEXT_SOFT),
                        ], spacing=2, tight=True, expand=True),
                        ft.Text("구글", size=11, weight="w500", color=GREEN),
                    ], spacing=8, vertical_alignment="center"),
                    padding=10, border_radius=8, bgcolor=GOOGLE_BG, border=ft.Border.all(1, ft.Colors.with_opacity(0.3, GREEN)),
                ))
                continue
            detail = describe_event(event)
            rows.append(ft.Container(
                content=ft.Row([
                    ft.Text(event["time"] or "종일", size=14, weight="w500", color=AMBER, width=48),
                    ft.Column([
                        ft.Text(event["title"], size=15, weight="w500", color=TEXT),
                        *([ft.Text(event["memo"], size=12, color=TEXT_MID)] if event["memo"] else []),
                        *([ft.Text(detail, size=11, color=TEXT_SOFT)] if detail else []),
                    ], spacing=2, tight=True, expand=True),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT, color=TEXT_SOFT, size=20),
                ], spacing=8, vertical_alignment="center"),
                padding=10, border_radius=8, bgcolor=PANEL, border=ft.Border.all(1, LINE),
                on_click=lambda e, item=event: open_event_form(item),
            ))
        if not rows:
            rows.append(ft.Text("등록된 일정이 없습니다.", size=13, color=TEXT_SOFT))
        listing = ft.Column(
            rows, spacing=6, tight=True, horizontal_alignment="stretch",
            **({"scroll": ft.ScrollMode.AUTO, "height": 330} if len(rows) > 4 else {}),
        )
        show_event_view("list", [
            ft.Text(f"{day_text} 일정", size=16, weight="w600", color=TEXT),
            listing,
            *([ft.Text("구글 일정은 구글 캘린더 앱에서 고칠 수 있습니다.", size=11, color=TEXT_SOFT)]
              if any(event.get("google") for event in selected_events()) else []),
            *([ft.Text(message, size=12, color=GREEN)] if message else []),
            ft.Row([
                event_button("일정 추가", BLUE_BG, lambda e: open_event_form()),
                event_button("닫기", SOFT_BUTTON, close_event_popup),
            ], spacing=8),
        ])

    async def finish_event_change(reason):
        await save_events()
        await reconcile_alarms(reason)

    def apply_event_change(events, reason, message):
        EVENT_LIST[:] = events
        page.run_task(finish_event_change, reason)
        refresh_event_summary()
        rebuild_interface()
        open_event_popup(message)

    async def warn_if_alarm_blocked(lead=""):
        """알람을 예약해야 하는데 휴대폰 권한이 없으면 조용히 안 울리므로 바로 알려준다."""
        if alarm_service is None:
            return
        await refresh_alarm_status()
        if alarm_runtime_state["notifications_granted"] and alarm_runtime_state["exact_alarm_granted"]:
            return

        def open_settings(e):
            page.pop_dialog()
            open_alarm_settings_popup()

        page.show_dialog(ft.AlertDialog(
            title=ft.Text("알람 권한이 필요합니다", size=16, weight="w600", color=TEXT),
            content=ft.Text(f"{lead}지금은 알람이 울리지 않습니다. 알람 설정에서 알림 권한과 정확한 알람 권한을 허용해 주세요.", size=13),
            actions=[
                ft.TextButton("나중에", on_click=lambda e: page.pop_dialog()),
                ft.TextButton("알람 설정 열기", on_click=open_settings),
            ],
        ))

    def open_event_form(event=None):
        def field(label, value, number=False, **kwargs):
            return ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, 
                label=label, value=value, text_size=14, height=46, cursor_width=1,
                content_padding=10, label_style=ft.TextStyle(size=12),
                keyboard_type=ft.KeyboardType.NUMBER if number else ft.KeyboardType.TEXT, **kwargs,
            )

        def picker(label, options, value, **kwargs):
            return ft.Dropdown(border_color=BORDER, border_width=1, focused_border_color=BLUE, 
                label=label, value=str(value), text_size=13, dense=True, expand=1,
                label_style=ft.TextStyle(size=12), content_padding=10,
                options=[ft.DropdownOption(key=str(key), text=text) for key, text in options.items()], **kwargs,
            )

        source = event or {
            "title": "", "date": current["selected_date"], "time": "", "memo": "",
            "repeat": "none", "until": "", "alarm": NO_ALARM,
        }
        title_field = field("제목", source["title"], autofocus=event is None)
        date_field = field("날짜 (8자리)", source["date"].replace("-", ""), number=True, expand=1)
        time_field = field("시간 (비우면 종일)", source["time"].replace(":", ""), number=True, expand=1, hint_text="예: 1430")
        until_field = field("끝나는 날 (비우면 계속)", source["until"].replace("-", ""), number=True, expand=1)
        until_row = ft.Row([until_field], spacing=0)
        memo_input = field("메모", source["memo"])
        error_text = ft.Text("", size=12, color=RED, visible=False)

        def update_repeat(e=None):
            repeating = repeat_picker.value != "none"
            until_row.visible = repeating
            date_field.label = "시작 날짜 (8자리)" if repeating else "날짜 (8자리)"
            if e is not None:
                page.update()

        repeat_picker = picker("반복", REPEAT_LABELS, source["repeat"], on_select=update_repeat)
        alarm_picker = picker("알람", ALARM_LABELS, source["alarm"])
        update_repeat()

        def save(e):
            values = dict(
                title=title_field.value, start=date_field.value, time=time_field.value,
                repeat=repeat_picker.value, until=until_field.value, memo=memo_input.value,
                alarm=int(alarm_picker.value),
            )
            try:
                saved = edit_event(event, **values) if event else make_event(**values)
            except ValueError as error:
                error_text.value, error_text.visible = str(error), True
                page.update()
                return
            events = [saved if item["id"] == saved["id"] else item for item in EVENT_LIST]
            if event is None:
                events.append(saved)
            moved = not events_on([saved], date.fromisoformat(current["selected_date"]))
            apply_event_change(
                events, "event_saved",
                f"{saved['date'].replace('-', '.')} 일정으로 저장했습니다." if moved else "저장했습니다.",
            )
            if saved["alarm"] != NO_ALARM:
                page.run_task(warn_if_alarm_blocked, "일정은 저장했습니다. ")

        repeating_edit = event is not None and event["repeat"] != "none"
        show_event_view("form", [
            ft.Text("일정 수정" if event else "일정 추가", size=16, weight="w600", color=TEXT),
            *([ft.Text("반복되는 모든 날짜가 함께 바뀝니다.", size=11, color=RED)] if repeating_edit else []),
            title_field,
            ft.Row([date_field, time_field], spacing=8),
            ft.Row([repeat_picker, alarm_picker], spacing=8),
            until_row,
            memo_input,
            error_text,
            ft.Row([
                event_button("저장", BLUE_BG, save),
                *([event_button("삭제", RED_BG, lambda e: ask_delete_event(event))] if event else []),
                event_button("취소", SOFT_BUTTON, lambda e: open_event_popup()),
            ], spacing=8),
            # 키보드가 열려도 메모와 저장 버튼까지 올릴 수 있는 여백.
            ft.Container(height=180),
        ], height=430)

    def ask_delete_event(event):
        day_key = current["selected_date"]
        repeating = event["repeat"] != "none"

        def delete_day(e):
            apply_event_change(
                delete_occurrence(EVENT_LIST, event["id"], day_key), "event_deleted", "이날 일정만 삭제했습니다.")

        def delete_all(e):
            apply_event_change(
                [item for item in EVENT_LIST if item["id"] != event["id"]], "event_deleted", "삭제했습니다.")

        if repeating:
            buttons = [
                event_button(f"{int(day_key[5:7])}월 {int(day_key[8:])}일만 삭제", BLUE, delete_day, expand=None),
                event_button("반복 일정 전체 삭제", RED_BG, delete_all, expand=None),
            ]
        else:
            buttons = [event_button("삭제", RED_BG, delete_all, expand=None)]
        show_event_view("delete", [
            ft.Text("일정 삭제", size=16, weight="w600", color=RED),
            ft.Text(event["title"], size=15, weight="w500"),
            ft.Text("전체 삭제는 지난 날짜의 일정도 함께 지웁니다." if repeating else "이 일정을 삭제할까요?",
                    size=12, color=TEXT_SOFT),
            *buttons,
            event_button("취소", SOFT_BUTTON, lambda e: open_event_popup(), expand=None),
        ])

    # [UI 개선] 키보드 표시 시 메모 입력란 가시성 및 알람 정보 배치 개선
    # 팝업 내부 스크롤뷰 레이아웃 구조체
    popup_scroll = ft.Column([
            ft.Row([popup_date_title], alignment="center"),
            ft.Column([
                sheet_row(current_status_display, sheet_link("근무변경", open_status_picker)),
                date_route_row,
                date_first_trip_row,
                sheet_row("순번", order_display_box),
                sheet_row(trip_name_text, trip_departure_text, ft.Row([
                    hour_display_box, ft.Text(":", size=15, weight="w500", color=TEXT_SOFT), minute_display_box,
                ], spacing=1, tight=True, vertical_alignment="center")),
                trip_list,
                sheet_row("알람", date_alarm_dropdown),
                date_alarm_direct_row,
                event_summary_row,
                sheet_row("메모", memo_field),
            ], spacing=0, tight=True, horizontal_alignment="stretch"),
            ft.Container(height=4),
            ft.Row([ft.Container(content=ft.Text("저장", size=14, weight="w500", color="white"), bgcolor=BLUE_BG, alignment=ft.Alignment(0, 0), width=145, height=36, border_radius=6, on_click=lambda e: select_status_and_save("저장"))], alignment="center"), ft.Divider(height=1, color="transparent"),
            ft.Row([ft.TextButton("선택취소(삭제)", on_click=lambda e: select_status_and_save("선택취소"), style=ft.ButtonStyle(color=RED)), ft.TextButton("닫기", on_click=lambda e: setattr(popup_layer, "visible", False) or page.update())], alignment="spaceBetween"),
            # 메모 키보드가 열린 상태에서도 입력 내용과 저장 버튼을
            # 키보드 위까지 올릴 수 있는 스크롤 여백.
            ft.Container(height=180),
        ], spacing=4, tight=True, scroll=ft.ScrollMode.AUTO, height=POPUP_HEIGHT)
    popup_card = make_full_width_sheet(popup_scroll, top=12)

    # 상단 내비게이션 바 (이전달 / 다음달 이동) 버튼 컴포넌트
    today_month_button = ft.TextButton(
        "오늘", visible=False, on_click=lambda e: go_today_month(e),
        style=ft.ButtonStyle(color=BLUE, padding=2),
    )
    
    header_nav = ft.Row([
        ft.IconButton(ft.Icons.CHEVRON_LEFT, on_click=lambda e: move_prev(e), icon_color=TEXT_SOFT, icon_size=24, width=44, height=36, padding=0, tooltip="이전 달"),
        ##ft.Row([month_title, today_month_button], spacing=2, tight=True),
        ft.Container(
        content=ft.Row(
            [month_title, today_month_button],
            spacing=2,
            alignment="center",
            tight=True,
        ),
        expand=True,
        alignment=ft.Alignment.CENTER,
        ),
        ft.IconButton(ft.Icons.CHEVRON_RIGHT, on_click=lambda e: move_next(e), icon_color=TEXT_SOFT, icon_size=24, width=44, height=36, padding=0, tooltip="다음 달"),
    ], alignment="spaceBetween", height=36)
    topbar_title = ft.Text("", size=17, weight="w600", color=TEXT)
    topbar_back_row = ft.Row([
        ft.IconButton(ft.Icons.ARROW_BACK, on_click=lambda e: page.go("/"), icon_color=TEXT_SOFT, icon_size=20, width=40, height=40, padding=0, tooltip="달력으로 가기"),
        topbar_title,
    ], alignment="start", spacing=2, visible=False)
    # 하단 '달력으로 가기' 버튼은 제거됨 (상단 버튼으로 통일)
    mangeun_setting_row = ft.Row([mangeun_value_text, flat_button("변경", on_click=lambda e: setattr(mangeun_popup_layer, "visible", True) or page.update(), bgcolor=BLUE_BG, color="white", width=68, height=22, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4), text_style=ft.TextStyle(size=11, weight="w500"), padding=0))], alignment="start", vertical_alignment="center", spacing=6, height=22)

    mangeun_popup_layer.content = make_full_width_sheet(ft.Column([
            ft.Text("만근 기준 변경", size=16, weight="w600", color=TEXT),
            ft.Text("탭해서 숫자를 선택하면 바로 적용돼요.", size=12, color=TEXT_SOFT),
            ft.Row([ft.Text("만근:", size=13, weight="w500", color=TEXT), mangeun_display_box], alignment="center", spacing=10),
            ft.Row([ft.TextButton("닫기", on_click=lambda e: setattr(mangeun_popup_layer, "visible", False) or page.update())], alignment="center"),
        ], spacing=10, tight=True))

    def move_prev(e):
        current["month"] -= 1
        if current["month"] == 0: current["month"] = 12; current["year"] -= 1
        rebuild_interface()

    def move_next(e):
        current["month"] += 1
        if current["month"] == 13: current["month"] = 1; current["year"] += 1
        rebuild_interface()

    def go_today_month(e):
        today = datetime.now(KST)
        current["year"], current["month"] = today.year, today.month
        current["selected_date"] = today.strftime("%Y-%m-%d")
        rebuild_interface()

    # 좌우 모두 같은 3행 높이를 사용해 모든 세로선이 가로선과 외곽선에 맞닿게 한다.
    SUMMARY_ROW_H = 28
    SUMMARY_TOTAL_H = SUMMARY_ROW_H * 3
    SUMMARY_LINE = LINE

    def fixed_summary_cell(text_control, height, expand=1, bottom_border=False, horizontal_padding=10):
        return ft.Container(
            content=text_control, height=height, expand=expand,
            padding=ft.Padding.symmetric(horizontal=horizontal_padding),
            alignment=ft.Alignment.CENTER_LEFT,
            border=ft.Border(bottom=ft.BorderSide(1, SUMMARY_LINE)) if bottom_border else None,
        )

    morning_afternoon_cell = ft.Container(
        content=ft.Column([
            fixed_summary_cell(morning_count_text, SUMMARY_ROW_H, bottom_border=True),
            fixed_summary_cell(afternoon_count_text, SUMMARY_ROW_H),
        ], spacing=0, tight=True),
        height=SUMMARY_ROW_H * 2, expand=1,
    )

    left_top_summary = ft.Container(
        content=ft.Row([
            fixed_summary_cell(stats_text, SUMMARY_ROW_H * 2),
            ft.Container(width=1, height=SUMMARY_ROW_H * 2, bgcolor=SUMMARY_LINE),
            morning_afternoon_cell,
        ], spacing=0, vertical_alignment="center"),
        height=SUMMARY_ROW_H * 2,
        border=ft.Border(bottom=ft.BorderSide(1, SUMMARY_LINE)),
    )

    left_summary = ft.Container(
        content=ft.Column([
            left_top_summary,
            fixed_summary_cell(mangeun_text, SUMMARY_ROW_H),
        ], spacing=0, tight=True),
        height=SUMMARY_TOTAL_H, expand=1,
    )

    right_summary = ft.Container(
        content=ft.Column([
            ft.Container(
                content=ft.Column([
                    fixed_summary_cell(annual_used_text, SUMMARY_ROW_H, bottom_border=True),
                    fixed_summary_cell(annual_remaining_text, SUMMARY_ROW_H),
                ], spacing=0, tight=True),
                height=SUMMARY_ROW_H * 2,
                border=ft.Border(bottom=ft.BorderSide(1, SUMMARY_LINE)),
            ),
            fixed_summary_cell(join_date_text, SUMMARY_ROW_H),
        ], spacing=0, tight=True),
        height=SUMMARY_TOTAL_H, expand=1,
    )

    summary_area = ft.Container(
        content=ft.Row([
            left_summary,
            ft.Container(width=1, height=SUMMARY_TOTAL_H, bgcolor=SUMMARY_LINE),
            right_summary,
        ], spacing=0, vertical_alignment="center"),
        height=SUMMARY_TOTAL_H,
        border=ft.Border.all(1, SUMMARY_LINE), border_radius=10,
        margin=ft.Margin.only(bottom=8),
    )
    summary_area_holder = ft.Column([], spacing=0, tight=True)

    # 🗑️ 리셋 관련: 확인 팝업 + 실제 초기화 로직
    reset_confirm_popup_layer = ft.Container(visible=False, bgcolor=SCRIM, alignment=ft.Alignment(0, 0), expand=True)

    def close_reset_popup(e):
        reset_confirm_popup_layer.visible = False
        page.update()

    async def do_reset(e):
        reset_confirm_popup_layer.visible = False
        try:
            # 지우기 전에 지금 내용을 저장해 둔다. 저장하지 못하면 지우지 않는다.
            await remember_before_change(collect_backup_data())
        except Exception as exc:
            print(f"[Reset] snapshot failed: {exc}", flush=True)
            show_backup_message("초기화하지 않았습니다", "되돌릴 내용을 저장하지 못해 근무를 그대로 두었습니다. 다시 시도해 주세요.")
            return
        USER_SCHEDULES.clear()
        pattern_state["name"], pattern_state["anchor_date"], pattern_state["anchor_index"] = None, None, 0
        pattern_state["history"] = []
        page.run_task(save_all_to_client_storage)
        page.run_task(reconcile_alarms, "schedule_reset")
        rebuild_settings_view()
        rebuild_interface()
        show_backup_message("초기화 완료", "근무 기록과 반복 패턴을 지웠습니다.\n설정 → 백업 복원에서 되돌릴 수 있습니다.")

    reset_confirm_popup_layer.content = make_full_width_sheet(ft.Column([
            ft.Text("근무 기록 초기화", size=16, weight="w600", color=RED),
            ft.Text("입력하신 모든 날짜의 근무 기록과 반복 근무 패턴이 삭제됩니다. 구글로 내보낸 근무도 함께 지워집니다.\n\n잘못 눌렀을 때는 설정 → 백업 복원에서 되돌릴 수 있습니다.", size=13, color=TEXT),
            ft.Row([
                flat_button(content=ft.Container(ft.Text("초기화", size=14, weight="w500", color="white"), alignment=ft.Alignment.CENTER), bgcolor=RED_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=do_reset),
                flat_button(content=ft.Container(ft.Text("취소", size=14, weight="w500", color=TEXT), alignment=ft.Alignment.CENTER), bgcolor=SOFT_BG, expand=1, height=40, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=0), on_click=close_reset_popup),
            ], spacing=8),
        ], spacing=12, tight=True))

    def open_reset_popup(e):
        reset_confirm_popup_layer.visible = True
        page.update()

    next_work_text = ft.Text("", no_wrap=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
    guide_text = ft.Row([
        ft.Container(content=next_work_text, alignment=ft.Alignment.CENTER, expand=1),
    ], alignment="center", height=26)

    # 긴급연락처 신규 등록 폼 컴포넌트
    emergency_form_container = ft.Container(padding=ft.Padding.only(top=8), content=ft.Column([ft.Row([ft.Text("긴급연락처", size=16, weight="w600", color=TEXT)]), ft.Divider(height=1), ft.Row([em_name := ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="이름/서비스명", label_style=ft.TextStyle(size=11), width=100, height=38, text_size=13, content_padding=8), em_phone := ft.TextField(border_color=BORDER, border_width=1, focused_border_color=BLUE, cursor_width=1, label="전화번호(숫자만)", label_style=ft.TextStyle(size=11), expand=True, height=38, text_size=13, content_padding=8, keyboard_type=ft.KeyboardType.PHONE), flat_button(content=ft.Text("등록", size=12, weight="w500", color="white"), bgcolor=BLUE_BG, width=60, height=38, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4), padding=0), on_click=lambda e: add_emergency_item())], spacing=4), ft.Divider(height=1, color=LINE)]))

    contacts_content_host = ft.Container(visible=False)

    # 화면 스크롤 가능 구역 및 전체 인터페이스 초기 배치
    # Android APK에서는 Stack의 bottom=0 절대배치가 시스템 내비게이션 영역과 겹치거나
    # 화면 바깥으로 밀리는 기종이 있어, 하단 메뉴를 일반 Column의 고정 높이 영역으로 분리한다.
    # 이렇게 하면 본문이 길어져도 하단 메뉴는 항상 화면에 남는다.
    BOTTOM_BAR_HEIGHT = NAV_BUTTON_HEIGHT + 4

    # 달력과 하단 메뉴는 높이가 정해져 있어, 휴대폰의 글자 크기를 키우면 글자 아래가 잘린다.
    # 이 둘만 앱이 정한 크기로 그리고 나머지 화면은 휴대폰 설정을 따른다.
    def fixed_text_scale(content):
        return FixedTextScale(content=content) if is_native_android and FixedTextScale else content

    scrollable_content = ft.Column(
        [
            topbar_back_row,
            summary_area_holder,
            fixed_text_scale(ft.Column([header_nav, guide_text, calendar_table], spacing=0)),
            input_zone_container,
            contacts_subtab_bar,
            contacts_content_host,
            settings_zone_container,
        ],
        expand=True,
        scroll=ft.ScrollMode.AUTO,
        spacing=0,
    )

    bottom_bar = ft.Container(
        content=fixed_text_scale(nav_canvas),
        height=BOTTOM_BAR_HEIGHT,
        padding=ft.Padding.only(bottom=2),
    )

    # ==========================================================
    # [UI 개선]
    # 달력 좌우 스와이프 지원
    # 버튼과 동시에 사용 가능
    # ==========================================================
    calendar_swipe_state = {"dx": 0.0}

    def start_calendar_swipe(e):
        calendar_swipe_state["dx"] = 0.0

    def update_calendar_swipe(e):
        primary_delta = getattr(e, "primary_delta", None)
        if primary_delta is not None:
            calendar_swipe_state["dx"] += primary_delta
        else:
            local_delta = getattr(e, "local_delta", None)
            calendar_swipe_state["dx"] = getattr(local_delta, "x", 0.0) or 0.0

    def finish_calendar_swipe(e):
        dx = calendar_swipe_state["dx"]
        calendar_swipe_state["dx"] = 0.0
        if dx <= -35:
            move_next(e)  # 왼쪽 스와이프 → 다음달 (기존 "다음 ▶" 버튼과 동일 동작)
        elif dx >= 35:
            move_prev(e)  # 오른쪽 스와이프 → 이전달 (기존 "◀ 이전" 버튼과 동일 동작)

    # 본문과 하단 메뉴를 세로로 분리한 뒤, 팝업 레이어만 전체 화면 위에 올린다.
    def start_main_swipe(e):
        if current_tab == "긴급연락처":
            start_contacts_swipe(e)
        elif current_tab == "근무현황":
            start_driving_swipe(e)
        elif current_tab == "달력":
            start_calendar_swipe(e)

    def update_main_swipe(e):
        if current_tab == "긴급연락처":
            update_contacts_swipe(e)
        elif current_tab == "근무현황":
            update_driving_swipe(e)
        elif current_tab == "달력":
            update_calendar_swipe(e)

    def finish_main_swipe(e):
        if current_tab == "긴급연락처":
            finish_contacts_swipe(e)
        elif current_tab == "근무현황":
            finish_driving_swipe(e)
        elif current_tab == "달력":
            finish_calendar_swipe(e)

    swipeable_scroll_area = ft.GestureDetector(
        content=ft.Container(content=scrollable_content, expand=True,
                             on_size_change=lambda e: update_calendar_height(e, "viewport_height")),
        on_horizontal_drag_start=start_main_swipe,
        on_horizontal_drag_update=update_main_swipe,
        on_horizontal_drag_end=finish_main_swipe,
        drag_interval=10,
        expand=True,
    )

    main_layout = ft.Column(
        [
            swipeable_scroll_area,
            bottom_bar,
        ],
        expand=True,
        spacing=0,
    )

    # Android 시스템 내비게이션 바/제스처 영역을 피해 하단 메뉴 전체가 보이도록 한다.
    # 상단은 기존 top_inset 계산을 그대로 사용하므로 SafeArea의 상단 보정은 끈다.
    safe_main_layout = ft.SafeArea(
        content=main_layout,
        expand=True,
        avoid_intrusions_top=False,
        avoid_intrusions_left=False,
        avoid_intrusions_right=False,
        avoid_intrusions_bottom=True,
        maintain_bottom_view_padding=True,
        minimum_padding=ft.Padding.only(bottom=8),
    )

    page.add(
        ft.Stack(
            [
                safe_main_layout,
                popup_layer,
                value_picker_popup_layer,
                mangeun_popup_layer,
                pattern_popup_layer,
                pattern_name_popup_layer,
                reset_confirm_popup_layer,
                status_picker_popup_layer,
                exit_confirm_popup_layer,
                driver_list_popup_layer,
                event_popup_layer,
                alarm_settings_popup_layer,
                route_settings_popup_layer,
                settings_menu_popup_layer,
            ],
            expand=True,
        )
    )

    # 📱 Android 뒤로가기 처리
    # Flet의 root View pop을 막고, 현재 화면에 따라 직접 처리한다.
    # - 하위 화면: pop 취소 후 달력으로 이동
    # - 달력 화면: pop을 보류하고 종료 확인 팝업 표시
    async def on_root_view_confirm_pop(e):
        root_view = e.control

        # 노선 시간 편집에서는 휴대폰 뒤로가기도 화면의 뒤로가기와
        # 동일하게 동작시켜 저장 전 입력값을 잃지 않는다.
        if route_settings_popup_layer.visible:
            if route_editor_state.get("view") == "times":
                back_from_route_times()
            elif route_editor_state.get("view") == "basic":
                show_route_list()
            else:
                route_settings_popup_layer.visible = False
                page.update()
            await root_view.confirm_pop(False)
            return

        # 일정 창은 날짜 창 위에 열리므로 먼저 처리한다. 입력 중이면 목록으로 돌아간다.
        if event_popup_layer.visible and not alarm_settings_popup_layer.visible:
            event_popup_back()
            await root_view.confirm_pop(False)
            return

        # 🔧 날짜 편집/피커 등 모달 팝업이 열려있으면, 뒤로가기는 "그 팝업을 닫는 것"이 최우선.
        # 이걸 안 하면 팝업이 떠 있어도 current_tab이 여전히 "달력"이라서
        # 종료 확인 팝업이 잘못 뜨는 버그가 생김.
        open_popups = [
            popup_layer, value_picker_popup_layer, mangeun_popup_layer,
            pattern_popup_layer, pattern_name_popup_layer, reset_confirm_popup_layer,
            status_picker_popup_layer, driver_list_popup_layer,
            alarm_settings_popup_layer, settings_menu_popup_layer,
        ]
        for layer in open_popups:
            if layer.visible:
                layer.visible = False
                page.update()
                await root_view.confirm_pop(False)
                return

        if current_tab != "달력":
            await root_view.confirm_pop(False)
            # 🔧 navigate_to("/")는 현재 탭이 홈이 아닐 때 page.route를 직접 대입만 하고
            # 실제 라우터(page.go)를 안 거쳐서, 이후 같은 탭 버튼을 다시 눌러도
            # 라우터 내부 상태와 어긋나 반응이 없는 버그가 있었음 → 실제 네비게이션으로 복귀
            page.go("/")
            return

        if exit_confirm_popup_layer.visible:
            # 🔧 팝업이 떠 있는 상태에서 뒤로가기를 또 누르면 "취소"를 누른 것과 동일하게 처리
            # (기존엔 이번 pop 요청만 조용히 무시해서 팝업이 그대로 남아있는 버그가 있었음)
            await root_view.confirm_pop(False)
            await close_exit_confirm()
            return

        pending_pop_view["view"] = root_view
        show_exit_confirm()

    if is_native_android and page.views:
        root_view = page.views[0]
        root_view.can_pop = False
        root_view.on_confirm_pop = on_root_view_confirm_pop
        page.update()

    page.on_resize = lambda e: rebuild_interface()
    async def handle_app_lifecycle(e):
        if e.state not in (ft.AppLifecycleState.SHOW, ft.AppLifecycleState.RESUME):
            return
        # 다른 앱에서 구글 일정이나 캘린더 권한을 바꿨을 수 있으므로 돌아올 때 다시 읽는다.
        device_calendar_state["window"] = None
        rebuild_interface()
        await reconcile_alarms("app_resumed")
        await run_auto_backup()

    # 화면을 먼저 그린다. 알람 모듈이 응답하지 않으면 reconcile_alarms가 10초까지
    # 기다릴 수 있으므로 화면 표시가 그 결과를 기다리면 안 된다.
    change_tab("달력"); rebuild_interface()
    async def sync_alarms_on_start():
        await reconcile_alarms("app_start")
        # 근무 알람을 켰거나 알람 있는 일정이 있을 때만 권한을 확인한다.
        if (alarm_settings_state["enabled"] or alarm_settings_state["trip_10"] or alarm_settings_state["trip_5"]
                or any(event["alarm"] != NO_ALARM for event in EVENT_LIST)):
            await warn_if_alarm_blocked()
        await run_auto_backup()

    page.run_task(sync_alarms_on_start)
    page.run_task(sync_online_holidays)
    if is_native_android and not IS_GENERAL:
        page.run_task(check_for_update, page, url_launcher, False, alarm_service)
    page.on_app_lifecycle_state_change = lambda e: page.run_task(handle_app_lifecycle, e)

if os.environ.get("PORT"):
    import uvicorn
    import flet.fastapi as flet_fastapi
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import HTMLResponse
    from install_page import INSTALL_PAGE
    from holiday_sync import build_holiday_payload, fetch_official_holidays

    web_app = FastAPI()
    _server_holiday_cache = {}

    @web_app.get("/api/holidays")
    async def holiday_api(years: str):
        try:
            requested_years = tuple(sorted({int(value) for value in years.split(",") if value.strip()}))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="잘못된 연도입니다.") from exc
        if not requested_years or len(requested_years) > 3:
            raise HTTPException(status_code=400, detail="연도는 1~3개만 요청할 수 있습니다.")
        if requested_years not in _server_holiday_cache:
            try:
                official = await asyncio.to_thread(fetch_official_holidays, requested_years)
                _server_holiday_cache[requested_years] = build_holiday_payload(official)
            except Exception as exc:
                fallback = {date_key: name for date_key, name in HOLIDAYS.items() if int(date_key[:4]) in requested_years}
                print(f"[HolidayAPI] fallback: {exc}", flush=True)
                _server_holiday_cache[requested_years] = build_holiday_payload(fallback, source="bundled")
        return _server_holiday_cache[requested_years]

    # 앱을 공유할 때 쓰는 설치 안내. 아래 mount보다 먼저 등록해야 열린다.
    @web_app.get("/install", response_class=HTMLResponse)
    async def install_guide():
        return INSTALL_PAGE

    web_app.mount("/", flet_fastapi.app(main, assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")))
    uvicorn.run(web_app, host="0.0.0.0", port=int(os.environ["PORT"]))
else:
    # 📱 APK/네이티브 빌드 또는 로컬 실행 시에는 포트/브라우저 강제 지정 없이 기본 방식으로 실행
    ft.app(target=main)
