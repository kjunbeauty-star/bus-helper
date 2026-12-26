"""홈 화면 위젯에 넘길 앞으로의 근무 자료. 위젯은 앱이 꺼져 있어도 이 자료만으로 그린다."""
from datetime import date, datetime, timedelta

from alarm_logic import build_desired_alarms

WIDGET_DAYS = 60


def normalize_widget_style(value):
    """바탕색과 투명도(0~100, 10 단위). 잘못된 값이면 불투명한 흰 바탕으로 둔다."""
    value = value if isinstance(value, dict) else {}
    transparency = value.get("transparency")
    if type(transparency) not in (int, float) or not 0 <= transparency <= 100:
        transparency = 0
    return {"dark": value.get("dark") is True, "transparency": round(transparency / 10) * 10}


def widget_light_text(background, transparency, wallpaper):
    """WorkWidgetModel.kt의 useLightText와 같은 규칙. 설정의 미리보기에 쓴다."""
    def brightness(color):
        red, green, blue = (int(color[index:index + 2], 16) for index in (1, 3, 5))
        return (0.299 * red + 0.587 * green + 0.114 * blue) / 255
    through = transparency / 100
    return brightness(background) * (1 - through) + brightness(wallpaper) * through < 0.62


def _start_millis(work_date: date, start_time: str, timezone) -> int:
    try:
        hour, minute = (int(part) for part in start_time.split(":"))
        return int(datetime(work_date.year, work_date.month, work_date.day, hour, minute,
                            tzinfo=timezone).timestamp() * 1000)
    except ValueError:
        return 0


def build_widget_data(*, get_day_info, work_statuses, status_color, settings, timezone, now, style=None,
                      get_trips=lambda key: [], days=WIDGET_DAYS):
    result = []
    for offset in range(days):
        work_date = now.date() + timedelta(days=offset)
        info = get_day_info(work_date.isoformat())
        status = str(info.get("status", "") or "")
        start = str(info.get("start_time", "") or "") if status in work_statuses else ""
        alarms = build_desired_alarms(
            start_date=work_date, days=1, get_day_info=get_day_info,
            settings=settings, timezone=timezone, now=now,
        ) if status in work_statuses else []
        order = str(info.get("order_no", "") or "") if status in ("오전", "오후", "전일", "근무") else ""
        result.append({
            "date": work_date.isoformat(),
            "weekday": "월화수목금토일"[work_date.weekday()],
            "status": status,
            "work": status in work_statuses,
            "color": status_color(status) if status else "",
            "order": order,
            "start": start,
            "start_at": _start_millis(work_date, start, timezone) if start else 0,
            "trips": [{"time": trip, "at": _start_millis(work_date, trip, timezone)}
                      for trip in (get_trips(work_date.isoformat()) if status in work_statuses else [])],
            "alarm": f"{datetime.fromtimestamp(alarms[0].trigger_at / 1000, timezone):%H:%M}" if alarms else "",
            "alarm_at": alarms[0].trigger_at if alarms else 0,
        })
    return {
        "alarms_enabled": bool(settings.enabled), "style": normalize_widget_style(style), "days": result,
    }
