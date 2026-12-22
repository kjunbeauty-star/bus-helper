"""휴대폰 캘린더(구글 일정)에서 읽은 값을 달력에 쓸 모양으로 바꾸는 순수 로직."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from work_export import CALENDAR_NAME

GOOGLE_ACCOUNT_TYPE = "com.google"


def month_window(year, month):
    """앞뒤 달까지 세 달의 (첫날, 마지막 날). 달을 넘길 때 바로 보이도록 넉넉히 읽는다."""
    first = (date(year, month, 1) - timedelta(days=1)).replace(day=1)
    last = first
    for _ in range(3):
        last = (last + timedelta(days=32)).replace(day=1)
    return first, last - timedelta(days=1)


def query_range(first, last, tz):
    """조회할 밀리초 구간. 종일 일정은 UTC로 저장되므로 앞뒤로 하루씩 더 읽는다."""
    begin = datetime(first.year, first.month, first.day, tzinfo=tz) - timedelta(days=1)
    end = datetime(last.year, last.month, last.day, tzinfo=tz) + timedelta(days=2)
    return int(begin.timestamp() * 1000), int(end.timestamp() * 1000)


def normalize_calendars(raw):
    result = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        result.append({
            "id": str(item["id"]),
            "name": str(item.get("name") or item.get("account") or "이름 없음"),
            "account": str(item.get("account") or ""),
            "google": item.get("account_type") == GOOGLE_ACCOUNT_TYPE,
            # 공휴일은 앱이 이미 표시하므로 구글 공휴일 캘린더는 처음에 꺼 둔다.
            "holiday": "#holiday@" in str(item.get("owner") or ""),
            "visible": item.get("visible") is not False,
        })
    return sorted(result, key=lambda item: (not item["google"], item["account"], item["name"]))


def normalize_settings(raw):
    raw = raw if isinstance(raw, dict) else {}
    choices = raw.get("choices")
    return {
        "enabled": raw.get("enabled") is True,
        "choices": {str(key): value for key, value in choices.items() if isinstance(value, bool)}
        if isinstance(choices, dict) else {},
    }


def is_selected(calendar_info, choices):
    """사용자가 고른 값이 없으면 구글 캘린더 앱에서 보이는 구글 일정만 켠다."""
    default = (calendar_info["google"] and calendar_info["visible"] and not calendar_info["holiday"]
               and calendar_info["name"].strip() != CALENDAR_NAME)
    return choices.get(calendar_info["id"], default)


def index_events(raw, calendars, choices, first, last, tz):
    """선택한 캘린더의 일정을 {'YYYY-MM-DD': [일정]}으로 정리한다. 여러 날 일정은 매일 넣는다."""
    names = {item["id"]: item["name"] for item in calendars if is_selected(item, choices)}
    result = {}
    for item in raw if isinstance(raw, list) else []:
        try:
            calendar_id = str(item["calendar_id"])
            if calendar_id not in names:
                continue
            all_day = item.get("all_day") is True
            zone = timezone.utc if all_day else tz
            begin = datetime.fromtimestamp(int(item["begin"]) / 1000, zone)
            end = datetime.fromtimestamp(int(item["end"]) / 1000, zone)
        except (AttributeError, KeyError, OSError, OverflowError, TypeError, ValueError):
            continue
        # 끝 시각은 포함되지 않는다. 자정에 끝나는 일정이 다음 날에 나오지 않게 한다.
        final_day = max(begin.date(), (end - timedelta(milliseconds=1)).date())
        event = {
            "google": True,
            "title": str(item.get("title") or "").strip() or "(제목 없음)",
            "location": str(item.get("location") or "").strip(),
            "calendar": names[calendar_id],
            "repeat": "daily" if "FREQ=DAILY" in str(item.get("rrule") or "") else "none",
        }
        day = max(begin.date(), first)
        while day <= min(final_day, last):
            starts_today = not all_day and day == begin.date()
            ends_today = not all_day and day == final_day and end > begin
            result.setdefault(day.isoformat(), []).append({
                **event,
                "time": begin.strftime("%H:%M") if starts_today else "",
                "end_time": end.strftime("%H:%M") if ends_today else "",
            })
            day += timedelta(days=1)
    for events in result.values():
        events.sort(key=lambda event: (event["time"], event["title"]))
    return result


def describe_device_event(event):
    """목록에 보여줄 끝나는 시각·장소·캘린더 이름."""
    return " · ".join(part for part in (
        f"{event['end_time']}까지" if event["end_time"] else "", event["location"], event["calendar"],
    ) if part)
