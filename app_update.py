"""공개 GitHub Release 기반 APK 업데이트. 앱이 직접 받아 안드로이드 설치 화면까지 연다."""
import asyncio
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import threading
import tomllib
from urllib.parse import urlparse
from urllib.request import Request, urlopen

REPOSITORY = "kjunbeauty-star/bus-helper"
LATEST_RELEASE_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
IGNORED_VERSION_KEY = "buscalendar_ignored_update_version"


def version_parts(value):
    # 기존 배포 태그 BusValendar-v1.1.1과 일반 v1.1.1을 모두 지원한다.
    match = re.fullmatch(r"(?:[A-Za-z][A-Za-z0-9_-]*-)?v?(\d+(?:\.\d+)*)", value.strip()) if isinstance(value, str) else None
    if match is None:
        raise ValueError("Unsupported version")
    return tuple(int(part) for part in match.group(1).split("."))


def compare_versions(current_version, latest_version):
    """최신이 더 높으면 1, 같으면 0, 더 낮으면 -1."""
    current, latest = version_parts(current_version), version_parts(latest_version)
    size = max(len(current), len(latest))
    current += (0,) * (size - len(current))
    latest += (0,) * (size - len(latest))
    return (latest > current) - (latest < current)


def get_current_app_version():
    # Flet 빌드의 project.version과 동일한 파일을 사용한다. 버전 문자열 복제 없음.
    try:
        with Path(__file__).with_name("pyproject.toml").open("rb") as stream:
            version = tomllib.load(stream)["project"]["version"]
        version_parts(version)
        return version
    except (OSError, ValueError, KeyError, TypeError):
        return None


@dataclass(frozen=True)
class Release:
    tag_name: str
    name: str
    body: str
    apk_url: str
    page_url: str
    size: int = 0
    sha256: str = ""

    @property
    def download_url(self):
        return self.apk_url


def github_release_url(value):
    if not isinstance(value, str):
        return ""
    url = urlparse(value)
    return value if (url.scheme == "https" and url.netloc == "github.com"
                     and url.path.startswith(f"/{REPOSITORY}/releases/")) else ""


def parse_release(payload):
    if not isinstance(payload, dict) or payload.get("draft") or payload.get("prerelease"):
        return None
    tag = payload.get("tag_name")
    version_parts(tag)
    page_url = github_release_url(payload.get("html_url"))
    apk_url, size, sha256 = "", 0, ""
    for asset in payload.get("assets", []) or []:
        if isinstance(asset, dict) and str(asset.get("name", "")).lower().endswith(".apk"):
            apk_url = github_release_url(asset.get("browser_download_url"))
            if (apk_url and urlparse(apk_url).path.startswith(f"/{REPOSITORY}/releases/download/")
                    and urlparse(apk_url).path.lower().endswith(".apk")):
                size = asset.get("size") if type(asset.get("size")) is int else 0
                digest = re.fullmatch(r"sha256:([0-9a-f]{64})", str(asset.get("digest") or ""))
                sha256 = digest.group(1) if digest else ""
                break
            apk_url = ""
    if not (apk_url or page_url):
        return None
    return Release(tag, str(payload.get("name") or tag)[:200],
                   str(payload.get("body") or "새 버전이 출시되었습니다.")[:3000],
                   apk_url, page_url, size, sha256)


def fetch_latest_release():
    try:
        request = Request(LATEST_RELEASE_API, headers={
            "Accept": "application/vnd.github+json", "User-Agent": "BusCalendar-update",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urlopen(request, timeout=6) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            return None
        return parse_release(json.loads(raw))
    except Exception:
        # 오프라인, 404/403/500, timeout, 잘못된 JSON 모두 조용히 건너뛴다.
        return None


class UpdateCancelled(Exception):
    """사용자가 받기를 취소했다. 받은 만큼은 남겨 두고 다음에 이어받는다."""


class UpdateError(Exception):
    """사용자에게 그대로 보여줄 수 있는 오류."""


def update_file_name(release):
    return "BusCalendar-" + ".".join(str(part) for part in version_parts(release.tag_name)) + ".apk"


def is_complete(path, release):
    if not path.is_file() or path.stat().st_size != release.size:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == release.sha256


def download_update(release, folder, progress, cancelled):
    """APK를 folder에 받아 크기와 내용을 확인하고 파일 이름을 돌려준다. 끊기면 다음에 이어받는다."""
    if not (release.apk_url and release.size and release.sha256):
        raise UpdateError("새 버전 파일의 정보를 확인할 수 없습니다.")
    folder = Path(folder)
    target = folder / update_file_name(release)
    # 같은 버전 파일이 다시 올라와도 섞이지 않게 내용값을 임시 이름에 넣는다.
    part = folder / f"{target.stem}-{release.sha256[:12]}.part"
    if is_complete(target, release):
        return target.name
    for old in folder.iterdir():
        if old != part:
            old.unlink(missing_ok=True)
    done = part.stat().st_size if part.exists() else 0
    if done > release.size:
        part.unlink()
        done = 0
    if shutil.disk_usage(folder).free < release.size - done + 50 * 1024 * 1024:
        raise UpdateError("휴대폰 저장 공간이 부족합니다. 공간을 비운 뒤 다시 시도해 주세요.")
    if done < release.size:
        headers = {"User-Agent": "BusCalendar-update"}
        if done:
            headers["Range"] = f"bytes={done}-"
        with urlopen(Request(release.apk_url, headers=headers), timeout=30) as response:
            if done and response.status != 206:
                done = 0  # 이어받기가 안 되면 처음부터 받는다.
            with part.open("ab" if done else "wb") as stream:
                while chunk := response.read(256 * 1024):
                    if cancelled.is_set():
                        raise UpdateCancelled
                    done += len(chunk)
                    if done > release.size:
                        break
                    stream.write(chunk)
                    progress(done)
    if done < release.size:
        raise UpdateError("받는 중에 인터넷이 끊겼습니다. 다시 시도하면 이어서 받습니다.")
    if not is_complete(part, release):
        part.unlink(missing_ok=True)
        raise UpdateError("받은 파일이 올바르지 않습니다. 다시 받아 주세요.")
    part.replace(target)
    return target.name


async def clear_update_files(installer):
    """업데이트를 마친 뒤 남은 설치 파일을 지워 저장 공간을 돌려준다."""
    try:
        folder = (await installer.get_update_dir()).get("path")
        for old in Path(folder).iterdir() if folder else []:
            old.unlink(missing_ok=True)
    except Exception as exc:
        print(f"[Update] cleanup failed: {exc}", flush=True)


async def run_in_app_update(page, launcher, release, installer):
    """크롬을 거치지 않고 앱 안에서 받아 설치 화면을 연다."""
    import flet as ft
    from app_theme import BLUE, BLUE_BG, LINE, TEXT, TEXT_SOFT
    cancelled = threading.Event()
    received = {"bytes": 0}
    bar = ft.ProgressBar(value=0, color=BLUE, bgcolor=LINE, bar_height=6, border_radius=3)
    status = ft.Text("준비 중…", size=13, color=TEXT)
    note = ft.Text("다 받을 때까지 이 화면을 켜 두세요. 근무 기록은 그대로 남습니다.", size=12, color=TEXT_SOFT)

    def cancel(e=None):
        cancelled.set()
        page.pop_dialog()

    async def retry(e=None):
        page.pop_dialog()
        await run_in_app_update(page, launcher, release, installer)

    async def use_browser(e=None):
        page.pop_dialog()
        await open_update_url(launcher, release)

    dialog = ft.AlertDialog(
        modal=True, title=ft.Text("새 버전 받는 중", size=16, weight="w600", color=TEXT),
        content=ft.Column([bar, status, note], tight=True, spacing=10),
        actions=[ft.TextButton("취소", on_click=cancel)],
    )
    page.show_dialog(dialog)

    def show(title, message, actions):
        dialog.title.value, status.value = title, message
        bar.visible = note.visible = False
        dialog.actions = actions
        page.update()

    try:
        folder = (await installer.get_update_dir())["path"]
        task = asyncio.create_task(asyncio.to_thread(
            download_update, release, folder, lambda done: received.update(bytes=done), cancelled))
        while not (await asyncio.wait({task}, timeout=0.4))[0]:
            if received["bytes"] and not cancelled.is_set():
                bar.value = received["bytes"] / release.size
                status.value = f"{bar.value:.0%}  ({received['bytes'] / 1e6:.0f} / {release.size / 1e6:.0f}MB)"
                page.update()
        name = task.result()
        if cancelled.is_set():
            return

        async def open_installer(e=None):
            await installer.install_update(name)

        show("설치할 준비가 됐습니다",
             "설치 화면에서 '업데이트'를 눌러 주세요.\n\n처음에는 '알 수 없는 앱 설치'를 허용하라는 안내가 나옵니다. "
             "'설정'을 눌러 버스캘린더를 켠 뒤 뒤로 돌아오면 됩니다.\n\n설치 화면이 안 보이면 아래 버튼을 눌러 주세요.",
             [ft.TextButton("닫기", on_click=lambda e: page.pop_dialog()),
              ft.ElevatedButton("설치 화면 열기", bgcolor=BLUE_BG, color="white", on_click=open_installer)])
        await open_installer()
    except UpdateCancelled:
        return
    except Exception as exc:
        if cancelled.is_set():
            return
        print(f"[Update] failed: {type(exc).__name__}: {exc}", flush=True)
        message = str(exc) if isinstance(exc, UpdateError) else "새 버전을 받지 못했습니다. 인터넷 연결을 확인하고 다시 시도해 주세요."
        show("업데이트하지 못했습니다", message, [
            ft.TextButton("닫기", on_click=lambda e: page.pop_dialog()),
            ft.TextButton("크롬으로 받기", on_click=use_browser),
            ft.ElevatedButton("다시 시도", bgcolor=BLUE_BG, color="white", on_click=retry),
        ])


async def open_update_url(launcher, release):
    import flet as ft
    if not release.apk_url:
        raise ValueError("APK download is unavailable")
    await launcher.launch_url(release.download_url, mode=ft.LaunchMode.EXTERNAL_APPLICATION)


def show_update_dialog(page, launcher, release, installer=None):
    import flet as ft
    from app_theme import BLUE_BG, TEXT

    async def later(e):
        await page.shared_preferences.set(IGNORED_VERSION_KEY, release.tag_name)
        page.pop_dialog()

    async def update(e):
        if installer is not None and release.apk_url:
            page.pop_dialog()
            await run_in_app_update(page, launcher, release, installer)
            return
        try:
            await open_update_url(launcher, release)
        except Exception:
            return
        page.pop_dialog()

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("새 버전이 있습니다", size=16, weight="w600", color=TEXT),
        content=ft.Column([
            ft.Text(f"버스캘린더 {release.tag_name} 업데이트가 있습니다.", size=13),
            ft.Text(release.name, size=12, weight="w500"),
            ft.Text("주요 변경사항", size=12, weight="w500"),
            ft.Text(release.body, size=12),
        ], tight=True, spacing=8),
        scrollable=True,
        actions=[ft.TextButton("그냥 사용", on_click=later),
                 ft.ElevatedButton("업데이트", bgcolor=BLUE_BG, color="white", on_click=update,
                                   disabled=not bool(release.apk_url))],
    )
    page.show_dialog(dialog)


def show_update_message(page, message):
    import flet as ft
    page.show_dialog(ft.AlertDialog(
        title=ft.Text("업데이트 확인"), content=ft.Text(message),
        actions=[ft.TextButton("확인", on_click=lambda e: page.pop_dialog())],
    ))


async def check_for_update(page, launcher, manual=False, installer=None):
    try:
        current = get_current_app_version()
        if current is None:
            if manual:
                show_update_message(page, "현재 버전을 확인할 수 없습니다.")
            return
        release = await asyncio.wait_for(asyncio.to_thread(fetch_latest_release), timeout=8)
        if release is None:
            if manual:
                show_update_message(page, "업데이트 정보를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.")
            return
        if compare_versions(current, release.tag_name) > 0:
            if not manual:
                ignored = await page.shared_preferences.get(IGNORED_VERSION_KEY)
                if isinstance(ignored, str):
                    try:
                        if compare_versions(ignored, release.tag_name) == 0:
                            return
                    except ValueError:
                        pass
            show_update_dialog(page, launcher, release, installer)
            return
        if installer is not None:
            await clear_update_files(installer)
        if manual:
            show_update_message(page, f"현재 최신 버전을 사용 중입니다.\n현재 버전: {current}")
    except Exception:
        if manual:
            show_update_message(page, "업데이트 정보를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.")
        return
