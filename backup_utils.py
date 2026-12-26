"""백업 파일 만들기와 검사. 화면·저장소와 무관한 순수 로직만 둔다."""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import re

from alarm_models import AlarmSettings
from annual_leave import parse_join_date
from data_utils import normalize_contacts, normalize_input_data, normalize_schedules
from event_utils import normalize_events
from pattern_utils import normalize_pattern_state
from route_models import normalize_routes_state
from route_schedule import normalize_trip_times

BACKUP_FORMAT = "buscalendar-backup"
BACKUP_VERSION = 3  # 2: 개인 일정(events), 3: 직접 바꾼 회차 시간(trip_times) 추가
MAX_BACKUP_BYTES = 10 * 1024 * 1024

SECTION_TYPES = {
    "schedules": dict,
    "memos": dict,
    "mangeun_targets": dict,
    "work_pattern": dict,
    "routes": dict,
    "input_data": dict,
    "phonebook": list,
    "emergency": list,
    "alarm_settings": dict,
    "join_date": str,
    "events": list,
    "trip_times": dict,
}


class BackupError(ValueError):
    """사용자에게 그대로 보여줄 수 있는 복원 오류."""


def _is_date_key(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d") == value
    except (TypeError, ValueError):
        return False


def _normalize_memos(value):
    return {key: memo for key, memo in value.items() if _is_date_key(key) and isinstance(memo, str) and memo}


def _normalize_mangeun(value):
    return {
        key: target for key, target in value.items()
        if re.fullmatch(r"\d{4}_\d{1,2}", key) and type(target) is int and 0 < target <= 31
    }


def normalize_backup_data(data):
    """모든 항목을 앱 시작 때와 같은 규칙으로 정리한다."""
    try:
        join_date = parse_join_date(data["join_date"]).isoformat() if data["join_date"] else ""
        alarm_settings = AlarmSettings.from_dict(data["alarm_settings"]).to_dict()
    except ValueError as exc:
        raise BackupError("백업 파일의 내용이 손상되어 복원할 수 없습니다.") from exc
    return {
        "schedules": normalize_schedules(data["schedules"]),
        "memos": _normalize_memos(data["memos"]),
        "mangeun_targets": _normalize_mangeun(data["mangeun_targets"]),
        "work_pattern": normalize_pattern_state(data["work_pattern"]),
        "routes": normalize_routes_state(data["routes"]),
        "input_data": normalize_input_data(data["input_data"]),
        "phonebook": normalize_contacts(data["phonebook"]),
        "emergency": normalize_contacts(data["emergency"]),
        "alarm_settings": alarm_settings,
        "join_date": join_date,
        "events": normalize_events(data["events"]),
        "trip_times": normalize_trip_times(data["trip_times"]),
    }


def build_backup(data, created_at, app_version=None):
    payload = {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "app_version": app_version or "",
        "created_at": created_at.isoformat(timespec="seconds"),
        "data": {name: data[name] for name in SECTION_TYPES},
    }
    return json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")


def parse_backup(raw, current_events=(), current_trip_times=None):
    """(정리된 데이터, 만든 시각)을 돌려준다. 하나라도 이상하면 아무것도 돌려주지 않는다.

    일정이나 회차 시간 바꾸기가 생기기 전 백업이면 지금 것(current_…)을 그대로 남긴다.
    """
    if not raw:
        raise BackupError("파일을 읽을 수 없습니다.")
    if len(raw) > MAX_BACKUP_BYTES:
        raise BackupError("버스캘린더 백업 파일이 아닙니다.")
    try:
        payload = json.loads(bytes(raw).decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise BackupError("버스캘린더 백업 파일이 아니거나 파일이 손상되었습니다.") from exc
    if not isinstance(payload, dict) or payload.get("format") != BACKUP_FORMAT:
        raise BackupError("버스캘린더 백업 파일이 아닙니다.")
    version = payload.get("version")
    if type(version) is not int or version < 1:
        raise BackupError("백업 파일의 내용이 손상되어 복원할 수 없습니다.")
    if version > BACKUP_VERSION:
        raise BackupError("더 새로운 버전에서 만든 백업입니다. 앱을 먼저 업데이트해 주세요.")
    data = payload.get("data")
    if version == 1 and isinstance(data, dict):
        data = {**data, "events": list(current_events)}
    if version < 3 and isinstance(data, dict):
        data = {**data, "trip_times": dict(current_trip_times or {})}
    # 빠진 항목을 빈 값으로 채우면 기존 데이터가 조용히 지워지므로 거부한다.
    if not isinstance(data, dict) or any(
        not isinstance(data.get(name), kind) for name, kind in SECTION_TYPES.items()
    ):
        raise BackupError("백업 파일의 내용이 손상되어 복원할 수 없습니다.")
    try:
        created_at = datetime.fromisoformat(payload["created_at"])
    except (KeyError, TypeError, ValueError):
        created_at = None
    normalized = normalize_backup_data(data)
    if (len(normalized["schedules"]) != len(data["schedules"])
            or len(normalized["routes"]["routes"]) != len(data["routes"].get("routes") or [])
            or any(len(normalized[name]) != len(data[name]) for name in ("phonebook", "emergency", "events"))):
        raise BackupError("백업 파일의 내용이 손상되어 복원할 수 없습니다.")
    return normalized, created_at


def backup_file_name(now):
    return f"버스캘린더_백업_{now:%Y%m%d_%H%M}.json"


AUTO_BACKUP_INTERVAL = timedelta(days=7)
AUTO_BACKUP_KEEP = 5


def auto_backup_file_name(now):
    return f"버스캘린더_자동백업_{now:%Y%m%d_%H%M}.json"


def normalize_auto_backup(value):
    value = value if isinstance(value, dict) else {}
    try:
        last = datetime.fromisoformat(value.get("last") or "")
        last = last.isoformat(timespec="seconds") if last.tzinfo else ""
    except (TypeError, ValueError):
        last = ""
    return {"enabled": value.get("enabled") is not False, "last": last, "failed": value.get("failed") is True}


def auto_backup_due(state, data, now, kept=None):
    """지금 자동 백업을 할 때인지. 근무가 비어 있으면 좋은 백업을 밀어내지 않도록 하지 않는다.

    kept는 휴대폰에 남아 있는 자동 백업 개수(모르면 None)다.
    """
    if not state["enabled"] or not data["schedules"]:
        return False
    if state["failed"] or not state["last"] or kept == 0:
        return True
    last = datetime.fromisoformat(state["last"])
    # 휴대폰 시계가 뒤로 가면 다음 백업이 한없이 미뤄지므로 미래 날짜는 무시한다.
    return last > now or now - last >= AUTO_BACKUP_INTERVAL


def summarize(data):
    """복원 전 비교 화면에 보여줄 (이름, 값) 목록."""
    history = data["work_pattern"].get("history") or []
    return [
        ("근무 기록", f"{len(data['schedules'])}일"),
        ("메모", f"{len(data['memos'])}개"),
        ("일정", f"{len(data['events'])}개"),
        ("근무 패턴", history[-1]["name"] if history else "없음"),
        ("노선", f"{len(data['routes']['routes'])}개"),
        ("기사 연락처", f"{len(data['phonebook'])}개"),
        ("긴급 연락처", f"{len(data['emergency'])}개"),
        ("입사일", data["join_date"] or "미설정"),
    ]
