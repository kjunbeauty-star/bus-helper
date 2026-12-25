"""개인 일정과 반복 계산. 화면·저장소와 무관한 순수 로직만 둔다."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
import uuid

REPEAT_LABELS = {
    "none": "반복 안 함", "daily": "매일", "weekly": "매주",
    "biweekly": "격주", "monthly": "매월", "yearly": "매년",
}
NO_ALARM = -1
ALARM_LABELS = {
    NO_ALARM: "알람 없음", 0: "정시", 10: "10분 전", 30: "30분 전",
    60: "1시간 전", 120: "2시간 전", 1440: "하루 전",
}


def parse_date_input(value):
    """'20261225' 또는 '2026-12-25'를 '2026-12-25'로 바꾼다. 잘못되면 ValueError."""
    digits = "".join(ch for ch in str(value or "") if ch.isascii() and ch.isdigit())
    if len(digits) != 8:
        raise ValueError("날짜를 숫자 8자리로 입력하세요. 예: 20261225")
    try:
        return date(int(digits[:4]), int(digits[4:6]), int(digits[6:])).isoformat()
    except ValueError:
        raise ValueError("없는 날짜입니다. 다시 확인해 주세요.") from None


def parse_time_input(value):
    """'1430'이나 '930'을 'HH:MM'으로 바꾼다. 빈 값은 종일 일정이다."""
    raw = str(value or "").replace(":", "").strip()
    if not raw:
        return ""
    if raw.isascii() and raw.isdigit() and len(raw) in (3, 4):
        hour, minute = int(raw[:-2]), int(raw[-2:])
        if hour <= 23 and minute <= 59:
            return f"{hour:02d}:{minute:02d}"
    raise ValueError("시간을 숫자 4자리로 입력하세요. 예: 1430")


def make_event(*, title, start, time="", repeat="none", until="", memo="", alarm=NO_ALARM,
               event_id="", exdates=()):
    """입력값을 검사해 저장할 일정을 만든다. 메시지는 사용자에게 그대로 보여줄 수 있다."""
    title = str(title or "").strip()
    if not title:
        raise ValueError("제목을 입력하세요.")
    if repeat not in REPEAT_LABELS:
        raise ValueError("반복 방식을 다시 선택하세요.")
    start, time = parse_date_input(start), parse_time_input(time)
    until = parse_date_input(until) if repeat != "none" and until else ""
    if until and until < start:
        raise ValueError("끝나는 날은 시작 날짜보다 빠를 수 없습니다.")
    if type(alarm) is not int or alarm not in ALARM_LABELS:
        raise ValueError("알람을 다시 선택하세요.")
    if alarm != NO_ALARM and not time:
        raise ValueError("알람을 쓰려면 시간을 입력하세요.")
    return {
        "id": str(event_id or uuid.uuid4().hex),
        "title": title, "date": start, "time": time, "memo": str(memo or "").strip(),
        "repeat": repeat, "until": until, "alarm": alarm,
        "exdates": sorted(set(exdates)) if repeat != "none" else [],
    }


def edit_event(old, **changes):
    """반복 날짜가 달라지면 '이날만 삭제' 기록은 의미가 없으므로 버린다."""
    new = make_event(event_id=old["id"], exdates=old["exdates"], **changes)
    if (new["date"], new["repeat"]) != (old["date"], old["repeat"]):
        new["exdates"] = []
    return new


def normalize_events(value):
    """저장소나 백업에서 읽은 값을 정리한다. 잘못된 일정은 버린다."""
    result, seen = [], set()
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            continue
        if item["id"] in seen or not isinstance(item.get("exdates", []), list):
            continue
        try:
            event = make_event(
                event_id=item["id"], title=item.get("title"), start=item.get("date"),
                time=item.get("time"), memo=item.get("memo"), repeat=item.get("repeat", "none"),
                until=item.get("until"), alarm=item.get("alarm", NO_ALARM),
                exdates=[parse_date_input(day) for day in item.get("exdates", [])],
            )
        except (TypeError, ValueError):
            continue
        seen.add(event["id"])
        result.append(event)
    return result


def _clamped_day(year, month, day):
    # 31일 반복은 30일까지 있는 달에는 말일로, 2월 29일은 평년에 28일로 맞춘다.
    return min(day, calendar.monthrange(year, month)[1])


def occurs_on(event, day):
    key = day.isoformat()
    if key < event["date"] or (event["until"] and key > event["until"]) or key in event["exdates"]:
        return False
    start, repeat = date.fromisoformat(event["date"]), event["repeat"]
    if repeat == "daily":
        return True
    if repeat in ("weekly", "biweekly"):
        return (day - start).days % (7 if repeat == "weekly" else 14) == 0
    if repeat in ("monthly", "yearly"):
        return (repeat == "monthly" or day.month == start.month) \
            and day.day == _clamped_day(day.year, day.month, start.day)
    return day == start


def events_on(events, day):
    """그날의 일정을 종일, 이른 시간 순으로 돌려준다."""
    found = [event for event in events if occurs_on(event, day)]
    return sorted(found, key=lambda event: (event["time"], event["title"]))


def delete_occurrence(events, event_id, day_key):
    """반복 일정에서 하루만 지운다. 남은 날이 없으면 일정 자체를 지운다."""
    result = []
    for event in events:
        if event["id"] == event_id:
            event = {**event, "exdates": sorted({*event["exdates"], day_key})}
            if event["until"]:
                start, last = date.fromisoformat(event["date"]), date.fromisoformat(event["until"])
                if not any(occurs_on(event, start + timedelta(days=n)) for n in range((last - start).days + 1)):
                    continue
        result.append(event)
    return result


def calendar_lines(day_events, limit):
    """달력 칸에 쓸 (일정 목록, 못 보여준 개수). 매일 반복은 다른 일정에 자리를 양보한다."""
    ordered = sorted(day_events, key=lambda event: event["repeat"] == "daily")
    return ordered[:limit], max(0, len(ordered) - limit)


def without_work_duplicates(day_events, status):
    """달력 칸에서만, 그날 근무와 이름이 똑같은 구글 일정(예: 휴무)을 뺀다."""
    return [event for event in day_events if not (event.get("google") and status and event["title"] == status)]


def describe_event(event):
    """목록에 보여줄 반복·알람 설명."""
    parts = []
    if event["repeat"] != "none":
        until = f" ({event['until'].replace('-', '.')}까지)" if event["until"] else ""
        parts.append(f"🔁 {REPEAT_LABELS[event['repeat']]}{until}")
    if event["alarm"] != NO_ALARM:
        parts.append(f"⏰ {ALARM_LABELS[event['alarm']]}")
    return "  ".join(parts)
