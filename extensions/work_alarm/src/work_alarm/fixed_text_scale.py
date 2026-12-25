from __future__ import annotations

import flet as ft


@ft.control("FixedTextScale")
class FixedTextScale(ft.LayoutControl):
    """휴대폰의 글자 크기 설정과 상관없이 content의 글자를 앱이 정한 크기로 그린다."""

    content: ft.Control | None = None
