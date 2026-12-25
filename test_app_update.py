import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, Mock, patch
from urllib.error import HTTPError, URLError
import app_update as update


def payload(apk=True):
    base = f"https://github.com/{update.REPOSITORY}/releases"
    return {"tag_name": "v1.1.3", "name": "New version", "body": "Changes",
            "html_url": base + "/tag/v1.1.3",
            "assets": [{"name": "BusCalendar_MJSE.apk", "browser_download_url": base + "/download/v1.1.3/BusCalendar_MJSE.apk"}] if apk else []}


def mock_page(ignored=None):
    page = Mock()
    page.shared_preferences.get = AsyncMock(return_value=ignored)
    page.shared_preferences.set = AsyncMock()
    return page


class UpdateTests(unittest.IsolatedAsyncioTestCase):
    async def test_required_version_cases(self):
        for current, latest, shown in [("v1.1.2", "v1.1.3", True),
                                       ("v1.1.3", "v1.1.3", False),
                                       ("v1.1.10", "v1.1.9", False),
                                       ("v1.1.9", "v1.1.10", True)]:
            release = update.Release(latest, "Title", "Body", "", "url")
            with patch.object(update, "get_current_app_version", return_value=current), patch.object(update, "fetch_latest_release", return_value=release), patch.object(update, "show_update_dialog") as dialog:
                await update.check_for_update(mock_page(), Mock())
                self.assertEqual(dialog.called, shown)
        self.assertEqual(update.compare_versions("1.1", "v1.1.0"), 0)
        self.assertEqual(update.compare_versions("1.1.1", "BusValendar-v1.1.1"), 0)
        self.assertEqual(update.compare_versions("1.1.9", "BusCalendar-v1.1.10"), 1)
        for invalid in ["latest", "v1.1.3-beta", "", None]:
            with self.assertRaises(ValueError):
                update.version_parts(invalid)

    async def test_missing_version_and_background_failure(self):
        with patch.object(update, "get_current_app_version", return_value=None), patch.object(update, "fetch_latest_release") as fetch:
            await update.check_for_update(Mock(), Mock())
            fetch.assert_not_called()
        with patch.object(update, "get_current_app_version", return_value="1.1.1"), patch.object(update, "fetch_latest_release", side_effect=RuntimeError()), patch.object(update, "show_update_dialog") as dialog:
            await update.check_for_update(Mock(), Mock())
            dialog.assert_not_called()

    async def test_errors_silent(self):
        for error in [URLError("offline"), TimeoutError(), HTTPError("url", 500, "error", None, None), HTTPError("url", 404, "no release", None, None)]:
            with patch.object(update, "urlopen", side_effect=error), patch.object(update, "show_update_dialog") as dialog:
                await update.check_for_update(Mock(), Mock())
                dialog.assert_not_called()
        with patch.object(update, "urlopen") as request:
            request.return_value.__enter__.return_value.read.return_value = b"invalid json"
            self.assertIsNone(update.fetch_latest_release())

    async def test_popup_buttons_and_url_choice(self):
        for apk in [True, False]:
            release = update.parse_release(payload(apk))
            page, launcher = mock_page(), Mock()
            launcher.launch_url = AsyncMock()
            update.show_update_dialog(page, launcher, release)
            dialog = page.show_dialog.call_args.args[0]
            self.assertTrue(dialog.scrollable)
            await dialog.actions[0].on_click(None)
            page.shared_preferences.set.assert_awaited_once_with(update.IGNORED_VERSION_KEY, release.tag_name)
            page.pop_dialog.assert_called_once()
            launcher.launch_url.assert_not_called()
            self.assertEqual(dialog.actions[1].disabled, not apk)
            await dialog.actions[1].on_click(None)
            if apk:
                self.assertEqual(launcher.launch_url.call_args.args[0], release.apk_url)
            else:
                launcher.launch_url.assert_not_called()

    async def test_ignored_version_and_manual_check(self):
        for ignored, latest, manual, shown in [
            ("v1.1.2", "v1.1.2", False, False),
            ("v1.1.2", "v1.1.3", False, True),
            ("v1.1.2", "v1.1.2", True, True),
            ("1.1.2", "BusValendar-v1.1.2", False, False),
            ("invalid", "v1.1.2", False, True),
        ]:
            with self.subTest(ignored=ignored, latest=latest, manual=manual):
                page = mock_page(ignored)
                release = update.Release(latest, "Title", "Body", "apk", "page")
                with patch.object(update, "get_current_app_version", return_value="1.1.1"), patch.object(update, "fetch_latest_release", return_value=release), patch.object(update, "show_update_dialog") as dialog:
                    await update.check_for_update(page, Mock(), manual)
                    self.assertEqual(dialog.called, shown)
                    if manual:
                        page.shared_preferences.get.assert_not_called()

    async def test_manual_latest_and_failure_feedback(self):
        release = update.parse_release(payload())
        for result, expected in [(release, "현재 최신 버전을 사용 중입니다."),
                                 (None, "업데이트 정보를 확인할 수 없습니다.")]:
            with patch.object(update, "get_current_app_version", return_value="1.1.3"), patch.object(update, "fetch_latest_release", return_value=result), patch.object(update, "show_update_message") as message:
                await update.check_for_update(mock_page(), Mock(), True)
                self.assertIn(expected, message.call_args.args[1])
                if result:
                    self.assertIn("1.1.3", message.call_args.args[1])

    def make_release(self, data):
        raw = payload()
        raw["assets"][0].update(size=len(data), digest="sha256:" + hashlib.sha256(data).hexdigest())
        return update.parse_release(raw)

    def serve(self, data, resume=True, cut=None):
        """urlopen 대신 쓰는 가짜 서버. cut이면 그만큼만 보내고 끊는다."""
        requests = []

        def urlopen(request, timeout):
            requests.append(request)
            start = int((request.get_header("Range") or "bytes=0-")[6:-1]) if resume else 0
            chunks = [data[i:i + 1000] for i in range(start, cut or len(data), 1000)] + [b""]
            response = Mock(status=206 if resume and request.get_header("Range") else 200)
            response.read = Mock(side_effect=chunks)
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            return response
        return patch.object(update, "urlopen", side_effect=urlopen), requests

    def download(self, release, folder, cancelled=None, progress=lambda done: None):
        return update.download_update(release, folder, progress, cancelled or threading.Event())

    def test_download_resumes_and_verifies(self):
        data = bytes(range(256)) * 40
        release = self.make_release(data)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "BusCalendar-1.0.0.apk").write_bytes(b"old")
            server, _ = self.serve(data, cut=3000)
            with server, self.assertRaises(update.UpdateError):
                self.download(release, folder)
            server, requests = self.serve(data)
            with server:
                name = self.download(release, folder)
            self.assertEqual(requests[0].get_header("Range"), "bytes=3000-")
            self.assertEqual((Path(folder) / name).read_bytes(), data)
            self.assertEqual([item.name for item in Path(folder).iterdir()], ["BusCalendar-1.1.3.apk"])
            # 이미 다 받았으면 다시 받지 않는다.
            with patch.object(update, "urlopen", side_effect=AssertionError):
                self.assertEqual(self.download(release, folder), name)

    def test_download_restarts_when_server_cannot_resume(self):
        data = b"abc" * 3000
        release = self.make_release(data)
        with tempfile.TemporaryDirectory() as folder:
            server, _ = self.serve(data, cut=2000)
            with server, self.assertRaises(update.UpdateError):
                self.download(release, folder)
            server, _ = self.serve(data, resume=False)
            with server:
                name = self.download(release, folder)
            self.assertEqual((Path(folder) / name).read_bytes(), data)

    def test_wrong_or_unverifiable_file_is_never_installed(self):
        data = b"good" * 1000
        release = self.make_release(data)
        with tempfile.TemporaryDirectory() as folder:
            server, _ = self.serve(b"evil" * 1000)
            with server, self.assertRaises(update.UpdateError):
                self.download(release, folder)
            self.assertEqual(list(Path(folder).iterdir()), [])
            with self.assertRaises(update.UpdateError):
                self.download(update.parse_release(payload()), folder)

    def test_cancel_keeps_partial_file(self):
        data = b"x" * 5000
        cancelled = threading.Event()
        with tempfile.TemporaryDirectory() as folder:
            server, _ = self.serve(data)
            with server, self.assertRaises(update.UpdateCancelled):
                self.download(self.make_release(data), folder, cancelled,
                              lambda done: cancelled.set() if done >= 2000 else None)
            self.assertEqual([item.stat().st_size for item in Path(folder).iterdir()], [2000])

    async def test_in_app_update_opens_installer_without_browser(self):
        data = b"apk" * 2000
        release = self.make_release(data)
        page, launcher = mock_page(), Mock()
        launcher.launch_url = AsyncMock()
        with tempfile.TemporaryDirectory() as folder:
            installer = Mock(get_update_dir=AsyncMock(return_value={"path": folder}),
                             install_update=AsyncMock(return_value={"opened": True}))
            update.show_update_dialog(page, launcher, release, installer)
            server, _ = self.serve(data)
            with server:
                await page.show_dialog.call_args.args[0].actions[1].on_click(None)
            installer.install_update.assert_awaited_once_with("BusCalendar-1.1.3.apk")
            launcher.launch_url.assert_not_called()
            # 업데이트를 마치고 최신 버전이면 남은 파일을 지운다.
            with patch.object(update, "get_current_app_version", return_value="1.1.3"), patch.object(update, "fetch_latest_release", return_value=release):
                await update.check_for_update(page, launcher, False, installer)
            self.assertEqual(list(Path(folder).iterdir()), [])

    async def test_failed_in_app_update_offers_retry_and_browser(self):
        release = self.make_release(b"apk")
        page, launcher = mock_page(), Mock()
        launcher.launch_url = AsyncMock()
        with tempfile.TemporaryDirectory() as folder:
            installer = Mock(get_update_dir=AsyncMock(return_value={"path": folder}), install_update=AsyncMock())
            with patch.object(update, "urlopen", side_effect=URLError("offline")):
                await update.run_in_app_update(page, launcher, release, installer)
        installer.install_update.assert_not_called()
        actions = page.show_dialog.call_args.args[0].actions
        self.assertEqual([action.content for action in actions], ["닫기", "크롬으로 받기", "다시 시도"])
        await actions[1].on_click(None)
        launcher.launch_url.assert_awaited_once()

    def test_apk_asset_cannot_use_release_page(self):
        data = payload()
        data["assets"][0]["browser_download_url"] = data["html_url"]
        self.assertEqual(update.parse_release(data).download_url, "")

    def test_response_defaults_and_limits(self):
        data = payload()
        data["body"] = None
        self.assertEqual(update.parse_release(data).body, "새 버전이 출시되었습니다.")
        data["body"] = "x" * 9000
        self.assertEqual(len(update.parse_release(data).body), 3000)
        data["prerelease"] = True
        self.assertIsNone(update.parse_release(data))
        self.assertIsNone(update.parse_release(None))
        self.assertEqual(update.github_release_url("javascript:alert(1)"), "")
        self.assertIsNotNone(update.get_current_app_version())


if __name__ == "__main__":
    unittest.main()
