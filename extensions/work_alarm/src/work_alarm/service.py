from __future__ import annotations

from typing import Any, Mapping

import flet as ft


@ft.control("WorkAlarmService")
class WorkAlarmService(ft.Service):
    """Python facade for the local Flutter work-alarm service."""

    async def ping(self) -> dict[str, Any]:
        return await self._invoke_method("ping")

    async def get_permission_status(self) -> dict[str, Any]:
        return await self._invoke_method("get_permission_status")

    async def request_notification_permission(self) -> dict[str, Any]:
        return await self._invoke_method("request_notification_permission")

    async def open_exact_alarm_settings(self) -> dict[str, Any]:
        return await self._invoke_method("open_exact_alarm_settings")

    async def open_full_screen_settings(self) -> dict[str, Any]:
        return await self._invoke_method("open_full_screen_settings")

    async def reconcile(self, snapshot: Mapping[str, Any]) -> dict[str, Any]:
        return await self._invoke_method("reconcile", {"snapshot": dict(snapshot)})

    async def cancel_all(self) -> dict[str, Any]:
        return await self._invoke_method("cancel_all")

    async def stop_ringing(self) -> dict[str, Any]:
        return await self._invoke_method("stop_ringing")

    async def get_native_snapshot(self) -> dict[str, Any]:
        return await self._invoke_method("get_native_snapshot")

    async def test_alarm(self) -> dict[str, Any]:
        return await self._invoke_method("test_alarm")

    async def request_calendar_permission(self, write: bool = False) -> dict[str, Any]:
        # 사용자가 권한 창에서 고를 때까지 기다린다.
        return await self._invoke_method("request_calendar_permission", {"write": write}, timeout=300)

    async def open_app_settings(self) -> dict[str, Any]:
        return await self._invoke_method("open_app_settings")

    async def read_device_calendar(self, begin: int, end: int) -> dict[str, Any]:
        """[begin, end) 밀리초 구간의 휴대폰 캘린더 목록과 일정을 읽는다."""
        return await self._invoke_method(
            "read_device_calendar", {"begin": begin, "end": end}, timeout=30,
        )

    async def request_calendar_sync(self) -> dict[str, Any]:
        """휴대폰에 구글 캘린더 동기화를 요청한다. 끝날 때까지 기다리지는 않는다."""
        return await self._invoke_method("request_calendar_sync", timeout=30)

    async def save_backup_file(self, name: str, content: str, keep: int) -> dict[str, Any]:
        """다운로드 폴더에 백업 파일을 저장하고, 이 앱이 만든 것 중 최근 keep개만 남긴다."""
        return await self._invoke_method(
            "save_backup_file", {"name": name, "content": content, "keep": keep}, timeout=30,
        )

    async def count_backup_files(self) -> dict[str, Any]:
        """이 앱이 만든 자동 백업 중 다운로드 폴더에 남아 있는 개수."""
        return await self._invoke_method("count_backup_files", timeout=30)

    async def get_update_dir(self) -> dict[str, Any]:
        """새 버전 APK를 받아 둘 앱 전용 임시 폴더."""
        return await self._invoke_method("get_update_dir")

    async def install_update(self, name: str) -> dict[str, Any]:
        """받아 둔 APK의 안드로이드 설치 화면을 연다."""
        return await self._invoke_method("install_update", {"name": name}, timeout=30)

    async def set_work_widget(self, data: str) -> dict[str, Any]:
        """홈 화면 위젯이 보여줄 앞으로의 근무(JSON)를 넘긴다."""
        return await self._invoke_method("set_work_widget", {"data": data})

    async def read_work_calendar(self) -> dict[str, Any]:
        """구글 '버스근무' 캘린더와 그 안에 앱이 넣은 일정을 읽는다."""
        return await self._invoke_method("read_work_calendar", timeout=30)

    async def write_work_calendar(self, calendar_id: str, plan: Mapping[str, Any]) -> dict[str, Any]:
        return await self._invoke_method(
            "write_work_calendar", {"calendar_id": calendar_id, **plan}, timeout=60,
        )
