from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Callable, Iterable, Mapping, Any

from alarm_models import (
    AFTERNOON_SHIFT,
    EVENT_SHIFT,
    MORNING_SHIFT,
    TRIP_SHIFT,
    AlarmEntry,
    AlarmSettings,
    ReconcilePlan,
)
from event_utils import NO_ALARM, events_on


STATUS_TO_SHIFT = {"오전": MORNING_SHIFT, "오후": AFTERNOON_SHIFT}
SHIFT_CODE = {MORNING_SHIFT: 1, AFTERNOON_SHIFT: 2}
# 안드로이드는 앱 하나에 알람을 500개까지만 예약해 준다. 가까운 것부터 여유 있게 자른다.
MAX_ALARMS = 400
TRIP_ALARM_DAYS = 30


def build_alarm_id(work_date: date, shift: str) -> str:
    if shift not in SHIFT_CODE:
        raise ValueError(f"unsupported shift: {shift}")
    return f"{work_date.isoformat()}:{shift}"


def build_request_code(work_date: date, shift: str) -> int:
    if shift not in SHIFT_CODE:
        raise ValueError(f"unsupported shift: {shift}")
    return int(work_date.strftime("%Y%m%d")) * 10 + SHIFT_CODE[shift]


def _parse_alarm_time(value: str) -> time:
    try:
        hour, minute = (int(part) for part in value.split(":"))
        return time(hour=hour, minute=minute)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid alarm time: {value!r}") from exc


def _trigger_millis(work_date: date, alarm_time: str, timezone: tzinfo) -> int:
    local_dt = datetime.combine(work_date, _parse_alarm_time(alarm_time), tzinfo=timezone)
    return int(local_dt.timestamp() * 1000)


def _date_alarm_trigger(
    work_date: date,
    day_info: Mapping[str, Any],
    timezone: tzinfo,
) -> int | None:
    mode = day_info.get("alarm_mode", "")
    if mode == "off":
        return None
    if mode == "direct":
        alarm_time = day_info.get("alarm_time", "")
        if not alarm_time:
            return None
        return _trigger_millis(work_date, str(alarm_time), timezone)
    if mode == "relative":
        start_time = day_info.get("start_time", "")
        offset = day_info.get("alarm_offset_minutes", 0)
        if not start_time or not isinstance(offset, int) or offset <= 0:
            return None
        start_dt = datetime.combine(
            work_date, _parse_alarm_time(str(start_time)), tzinfo=timezone,
        )
        return int((start_dt - timedelta(minutes=offset)).timestamp() * 1000)
    return 0


def is_expired_date_alarm(
    *,
    work_date: date,
    day_info: Mapping[str, Any],
    timezone: tzinfo,
    now: datetime,
) -> bool:
    """Return True after an explicit per-date alarm has reached its trigger time."""
    if day_info.get("alarm_mode", "") not in ("relative", "direct"):
        return False
    try:
        trigger_at = _date_alarm_trigger(work_date, day_info, timezone)
    except ValueError:
        return False
    return bool(trigger_at and trigger_at <= int(now.timestamp() * 1000))


def build_desired_alarms(
    *,
    start_date: date,
    get_day_info: Callable[[str], Mapping[str, Any]],
    settings: AlarmSettings,
    timezone: tzinfo,
    now: datetime,
    days: int = 90,
) -> list[AlarmEntry]:
    """Build the complete desired native alarm snapshot for a rolling horizon."""
    if days < 0:
        raise ValueError("days must not be negative")
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if not settings.enabled:
        return []

    now_ms = int(now.timestamp() * 1000)
    alarms: list[AlarmEntry] = []
    for offset in range(days):
        work_date = start_date + timedelta(days=offset)
        day_info = get_day_info(work_date.isoformat())
        status = day_info.get("status", "") if isinstance(day_info, Mapping) else ""
        shift = STATUS_TO_SHIFT.get(status)
        if shift is None:
            continue
        date_trigger = _date_alarm_trigger(work_date, day_info, timezone)
        if date_trigger is None:
            continue
        if shift == MORNING_SHIFT:
            if date_trigger == 0 and not settings.morning_enabled:
                continue
            alarm_time = settings.morning_time
            title, message = "오전근무 알람", "오늘은 오전근무입니다."
        else:
            if date_trigger == 0 and not settings.afternoon_enabled:
                continue
            alarm_time = settings.afternoon_time
            title, message = "오후근무 알람", "오늘은 오후근무입니다."
        trigger_at = date_trigger or _trigger_millis(work_date, alarm_time, timezone)
        if trigger_at <= now_ms:
            continue
        alarms.append(AlarmEntry(
            alarm_id=build_alarm_id(work_date, shift),
            request_code=build_request_code(work_date, shift),
            date=work_date.isoformat(),
            shift=shift,
            status=status,
            trigger_at=trigger_at,
            title=title,
            message=message,
            sound_enabled=settings.sound_enabled,
            vibration_enabled=settings.vibration_enabled,
            first_trip=str(day_info.get("start_time", "")),
            memo=str(day_info.get("memo", "")),
        ))
    return alarms


def next_work_line(
    *,
    get_day_info: Callable[[str], Mapping[str, Any]],
    work_statuses: Iterable[str],
    settings: AlarmSettings,
    timezone: tzinfo,
    now: datetime,
    days: int = 60,
) -> str:
    """아직 시작하지 않은 가장 가까운 근무를 한 줄로 적는다. 없으면 빈 글자.

    첫탕 시간을 모르는 오늘 근무는 지났는지 알 수 없으므로 오늘 하루 보여준다.
    """
    today = now.date()
    for offset in range(days):
        work_date = today + timedelta(days=offset)
        info = get_day_info(work_date.isoformat())
        status = info.get("status", "")
        if status not in work_statuses:
            continue
        start_time = str(info.get("start_time", "") or "")
        if offset == 0 and start_time:
            try:
                if datetime.combine(work_date, _parse_alarm_time(start_time), tzinfo=timezone) <= now:
                    continue
            except ValueError:
                pass
        day = {0: "오늘", 1: "내일", 2: "모레"}.get(
            offset, f"{work_date.month}/{work_date.day}({'월화수목금토일'[work_date.weekday()]})")
        parts = [" ".join(filter(None, [day, status, start_time]))]
        if info.get("order_no") and status in ("오전", "오후", "전일", "근무"):
            parts.append(f"{info['order_no']}번")
        if settings.enabled:
            # 실제 예약과 같은 계산을 써서 화면과 울리는 시각이 달라지지 않게 한다.
            alarms = build_desired_alarms(
                start_date=work_date, days=1, get_day_info=get_day_info,
                settings=settings, timezone=timezone, now=now,
            )
            if alarms:
                parts.append(f"알람 {datetime.fromtimestamp(alarms[0].trigger_at / 1000, timezone):%H:%M}")
            elif offset:  # 오늘은 이미 울렸을 수 있어 없다고 적지 않는다.
                parts.append("알람 없음")
        return " · ".join(parts)
    return ""


def add_event_alarms(
    work_alarms: Iterable[AlarmEntry],
    events: list[Mapping[str, Any]],
    *,
    start_date: date,
    settings: AlarmSettings,
    timezone: tzinfo,
    now: datetime,
    days: int = 90,
) -> list[AlarmEntry]:
    """근무 알람 목록에 개인 일정 알람을 더한다. 근무 알람 사용 여부와는 무관하다.

    같은 시각에 두 알람이 울리면 나중 것이 앞의 것을 덮으므로 하나로 합친다.
    """
    now_ms = int(now.timestamp() * 1000)
    groups: dict[int, list[tuple[str, Mapping[str, Any]]]] = {}
    with_alarm = [event for event in events if event["alarm"] != NO_ALARM and event["time"]]
    for offset in range(days):
        day = start_date + timedelta(days=offset)
        for event in events_on(with_alarm, day):
            trigger_at = _trigger_millis(day, event["time"], timezone) - event["alarm"] * 60_000
            if trigger_at > now_ms:
                groups.setdefault(trigger_at, []).append((day.isoformat(), event))

    result = {alarm.trigger_at: alarm for alarm in work_alarms}
    for trigger_at, items in groups.items():
        dates = {day for day, _ in items}
        lines = [
            f"{f'{day[5:7]}/{day[8:]} ' if len(dates) > 1 else ''}{event['time']} {event['title']}"
            for day, event in items
        ]
        work = result.get(trigger_at)
        if work is not None:
            result[trigger_at] = replace(
                work, message=f"{work.message} 일정: {', '.join(lines)}",
                memo="\n".join(filter(None, [work.memo, *(f"일정 {line}" for line in lines)])),
            )
            continue
        day, event = items[0]
        single = len(items) == 1
        result[trigger_at] = AlarmEntry(
            alarm_id=f"event:{trigger_at}",
            # 근무 알람 번호(YYYYMMDD+1자리)와 겹치지 않는, 분마다 하나뿐인 번호.
            request_code=trigger_at // 60_000,
            date=day if len(dates) == 1 else "",
            shift=EVENT_SHIFT,
            status=event["time"] if single else "",
            trigger_at=trigger_at,
            title=event["title"] if single else f"일정 {len(items)}개",
            message=f"{int(day[5:7])}월 {int(day[8:])}일 {event['time']} 일정" if single else ", ".join(lines),
            sound_enabled=settings.sound_enabled,
            vibration_enabled=settings.vibration_enabled,
            memo=event["memo"] if single else "\n".join(lines),
        )
    return [result[key] for key in sorted(result)][:MAX_ALARMS]


def add_trip_alarms(
    alarms: Iterable[AlarmEntry],
    *,
    get_day_info: Callable[[str], Mapping[str, Any]],
    get_trips: Callable[[str], list[str]],
    start_date: date,
    settings: AlarmSettings,
    timezone: tzinfo,
    now: datetime,
    days: int = TRIP_ALARM_DAYS,
) -> list[AlarmEntry]:
    """회차마다 출발 전 알람을 더한다. 근무 알람 사용 여부와 무관하고, 알람을 끈 날짜는 뺀다."""
    now_ms = int(now.timestamp() * 1000)
    result = {alarm.trigger_at: alarm for alarm in alarms}
    for offset in range(days if settings.trip_offsets else 0):
        work_date = start_date + timedelta(days=offset)
        key = work_date.isoformat()
        info = get_day_info(key)
        if info.get("alarm_mode", "") == "off":
            continue
        trips = get_trips(key)
        for number, departs in enumerate(trips, 1):
            name = f"{number}회차" if len(trips) > 1 else "첫탕"
            for minutes in settings.trip_offsets:
                trigger_at = _trigger_millis(work_date, departs, timezone) - minutes * 60_000
                if trigger_at <= now_ms:
                    continue
                line = f"{name} {departs} 출발 {minutes}분 전"
                other = result.get(trigger_at)
                if other is not None:  # 같은 시각의 근무·일정 알람에 합친다.
                    result[trigger_at] = replace(
                        other, message=f"{other.message} {line}", memo="\n".join(filter(None, [other.memo, line])))
                    continue
                result[trigger_at] = AlarmEntry(
                    alarm_id=f"trip:{trigger_at}",
                    # 일정 알람 번호(분 단위 시각)와 겹치지 않게 큰 수를 더한다. 32비트 정수 범위 안이다.
                    request_code=1_000_000_000 + trigger_at // 60_000,
                    date=key,
                    shift=TRIP_SHIFT,
                    status=str(info.get("status", "")),
                    trigger_at=trigger_at,
                    title=f"{name} {departs} 출발",
                    message=f"{minutes}분 뒤 출발합니다.",
                    sound_enabled=settings.sound_enabled,
                    vibration_enabled=settings.vibration_enabled,
                    first_trip=departs,
                )
    return [result[key] for key in sorted(result)][:MAX_ALARMS]


def build_reconcile_plan(
    desired: Iterable[AlarmEntry],
    existing: Iterable[AlarmEntry],
) -> ReconcilePlan:
    """Classify a full desired snapshot against the native stored snapshot."""
    desired_by_id = {entry.alarm_id: entry for entry in desired}
    existing_by_id = {entry.alarm_id: entry for entry in existing}
    schedule, update, cancel, unchanged = [], [], [], []

    for alarm_id, entry in desired_by_id.items():
        previous = existing_by_id.get(alarm_id)
        if previous is None:
            schedule.append(entry)
        elif previous == entry:
            unchanged.append(entry)
        else:
            update.append(entry)

    for alarm_id, entry in existing_by_id.items():
        if alarm_id not in desired_by_id:
            cancel.append(entry)

    sort_key = lambda entry: (entry.trigger_at, entry.alarm_id)
    return ReconcilePlan(
        schedule=tuple(sorted(schedule, key=sort_key)),
        update=tuple(sorted(update, key=sort_key)),
        cancel=tuple(sorted(cancel, key=sort_key)),
        unchanged=tuple(sorted(unchanged, key=sort_key)),
    )
