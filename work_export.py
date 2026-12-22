"""근무를 구글 '버스근무' 캘린더로 내보낼 때 무엇을 넣고 고치고 지울지 정하는 순수 로직.

앱이 넣은 일정은 설명 끝에 [버스캘린더:날짜:확인값] 표시를 남긴다. 표시는 구글에 함께 저장되므로
앱을 다시 설치하거나 폰을 바꿔도 앱이 만든 일정만 골라 고칠 수 있다.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import re

CALENDAR_NAME = "버스근무"
_MARKER = re.compile(r"\[버스캘린더:(\d{4}-\d{2}-\d{2}):([0-9a-f]{8})\]")
_DAY_MS = 86_400_000
# 구글 일정 색 번호. 버스캘린더 달력의 글자색과 비슷한 색을 고른다.
_BLUE, _PURPLE, _RED, _GREEN, _ORANGE, _TEAL = "9", "3", "11", "10", "6", "7"
_COLORS = {"오전": _BLUE, "오후": _PURPLE, "휴무": _RED, "전일": _GREEN, "근무": _GREEN,
           "월차": _ORANGE, "연차": _ORANGE, "휴가": _ORANGE, "병가": _ORANGE,
           "교육": _TEAL, "조퇴": _TEAL, "대체근무": _TEAL}


def normalize_export_settings(raw):
    raw = raw if isinstance(raw, dict) else {}
    calendar_id = str(raw.get("calendar_id") or "")
    return {"enabled": raw.get("enabled") is True and bool(calendar_id), "calendar_id": calendar_id}


def export_window(today):
    """지난달 1일부터 석 달 뒤 말일까지."""
    first = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    end = first
    for _ in range(5):
        end = (end + timedelta(days=32)).replace(day=1)
    return first, end - timedelta(days=1)


def _day_begin(day_key):
    # 종일 일정은 안드로이드 규칙대로 UTC 자정으로 저장한다.
    day = date.fromisoformat(day_key)
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)


def build_entry(day_key, info, departure=""):
    """하루 근무를 종일 일정 하나로 만든다. 근무가 없으면 None. 메모는 개인 내용이라 넣지 않는다."""
    status = str(info.get("status") or "").strip()
    if not status:
        return None
    start_time = "" if status == "휴무" else str(info.get("start_time") or "").strip()
    order_no = str(info.get("order_no") or "").strip() if start_time else ""
    route = str(info.get("route_number") or "").strip() if start_time else ""
    title = f"{status} {start_time}".strip() + (f" ({order_no}번)" if order_no else "")
    details = " · ".join(part for part in (
        f"첫탕 {start_time}" if start_time else "", f"{order_no}번" if order_no else "",
        departure if start_time else "", f"{route}번 노선" if route else "",
    ) if part)
    lines = [*([details] if details else []), "버스캘린더가 넣은 근무입니다. 수정은 버스캘린더에서 하세요."]
    body = "\n".join(lines)
    color = _COLORS.get(status, "")
    # 색도 확인값에 넣어, 색 없이 올라간 예전 일정도 다음 반영 때 색이 들어가게 한다.
    check = hashlib.sha256(f"{title}\n{body}\n{color}".encode("utf-8")).hexdigest()[:8]
    begin = _day_begin(day_key)
    return {
        "title": title, "description": f"{body}\n[버스캘린더:{day_key}:{check}]",
        "begin": begin, "end": begin + _DAY_MS, "color": color,
    }


def build_entries(first, last, get_day_info, get_departure):
    result = {}
    for offset in range((last - first).days + 1):
        day_key = (first + timedelta(days=offset)).isoformat()
        info = get_day_info(day_key)
        entry = build_entry(day_key, info, get_departure(day_key, info))
        if entry:
            result[day_key] = entry
    return result


def _is_current(event, entry):
    # 구글이 줄바꿈 등을 바꿔 돌려줄 수 있어 설명 전체 대신 확인값을 비교한다.
    old, new = _MARKER.search(str(event.get("description") or "")), _MARKER.search(entry["description"])
    return (old and old.group(0) == new.group(0) and event.get("title") == entry["title"]
            and event.get("all_day") is True and event.get("begin") == entry["begin"])


def plan_changes(entries, existing, first, last):
    """기간 안에서 앱이 넣은 일정만 비교해 {inserts, updates, deletes}를 만든다."""
    by_day = {}
    for event in existing:
        marker = _MARKER.search(str(event.get("description") or ""))
        if marker and first.isoformat() <= marker.group(1) <= last.isoformat():
            by_day.setdefault(marker.group(1), []).append(event)
    plan = {"inserts": [], "updates": [], "deletes": []}
    for day_key in sorted(entries.keys() | by_day.keys()):
        entry, events = entries.get(day_key), by_day.get(day_key, [])
        if entry is None:
            plan["deletes"].extend(event["id"] for event in events)
            continue
        if not events:
            plan["inserts"].append(entry)
            continue
        kept = next((event for event in events if _is_current(event, entry)), None)
        if kept is None:
            kept = events[0]
            plan["updates"].append({**entry, "id": kept["id"]})
        plan["deletes"].extend(event["id"] for event in events if event is not kept)
    return plan


def plan_delete_all(existing):
    return {"inserts": [], "updates": [], "deletes": [
        event["id"] for event in existing if _MARKER.search(str(event.get("description") or ""))
    ]}


def change_count(plan):
    return sum(len(items) for items in plan.values())
