import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/vidmuse-auth/scripts"))
import vidmuse_auth as auth


class LoginTest(unittest.TestCase):
    def mock(self, obj, name, **options):
        ctx = patch.object(obj, name, **options)
        self.addCleanup(ctx.stop)
        return ctx.start()

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.mock(Path, "home", return_value=Path(home.name))
        self.store = self.mock(auth, "macos_store")
        self.store.read.return_value = None
        self.store.write.side_effect = lambda data: setattr(self.store.read, "return_value", data)
        self.run = self.mock(auth.subprocess, "run")
        self.request = self.mock(auth, "request")
        self.user = dict(username="u", user_id="1", tenant=dict(id="2", name="demo"))
        self.result = dict(user=self.user, token="test", session_id="s", refreshToken="r")
        self.request.return_value = self.result

    def test_concurrent_tasks_share_one_window(self):
        both = threading.Event()

        def read():
            if self.store.read.call_count == 2:
                both.set()
            return self.store.read.return_value

        self.store.read.side_effect = read
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.mock(auth, "LOGIN_TIMEOUT", new=5)
            first = pool.submit(auth.access_token, active=True)
            second = pool.submit(auth.status, interactive=True)
            self.assertTrue(both.wait(2))
            with auth.login_attempt() as attempt:
                auth.login("u", "example", None, attempt=attempt)
            self.assertEqual(first.result(), "test")
            self.assertEqual(second.result(), self.user)
        self.run.assert_called_once_with(
            ["/usr/bin/open", "-a", "Terminal", str(auth.LOGIN_COMMAND)], check=True, timeout=10)
        self.assertIn("activity", [c.args[0] for c in self.request.call_args_list])

    def test_expired_session_revalidated_once(self):
        auth.save(self.result)
        self.request.side_effect = [auth.LoginRequired(), self.result]
        def complete(_):
            with auth.login_attempt():
                auth.save(self.result)
        self.mock(auth.time, "sleep", side_effect=complete)
        self.assertEqual(auth.access_token(), "test")
        self.run.assert_called_once()
        self.assertEqual(self.request.call_count, 2)

    def test_no_prompt_for_status_valid_session_or_network_failure(self):
        with self.assertRaises(auth.LoginRequired):
            auth.status()
        auth.save(self.result)
        self.assertEqual(auth.status(interactive=True), self.user)
        for message in ("HTTP 403", "网络异常"):
            self.request.side_effect = ValueError(message)
            with self.assertRaisesRegex(ValueError, message):
                auth.access_token()
        self.store.read.side_effect = ValueError("钥匙串")
        with self.assertRaisesRegex(ValueError, "钥匙串"):
            auth.access_token()
        self.run.assert_not_called()

    def test_cancelled_login_does_not_relaunch(self):
        def cancel(_):
            with self.assertRaises(KeyboardInterrupt), auth.login_attempt():
                raise KeyboardInterrupt
        self.mock(auth.time, "sleep", side_effect=cancel)
        with self.assertRaisesRegex(ValueError, "未完成"):
            auth.access_token()
        self.run.assert_called_once()
        self.request.assert_not_called()

    def test_launch_failure_and_timeout(self):
        self.run.side_effect = OSError()
        with self.assertRaisesRegex(ValueError, "双击"):
            auth.access_token()
        with auth.locked() as marker:
            self.assertFalse(marker.exists())
        self.run.side_effect = None
        self.mock(auth, "LOGIN_TIMEOUT", new=0)
        with self.assertRaisesRegex(ValueError, "超时"):
            auth.access_token()
        with auth.login_attempt() as old:
            with self.assertRaisesRegex(ValueError, "超时"):
                auth.access_token()
            with self.assertRaisesRegex(ValueError, "窗口已失效"):
                auth.login("u", "example", None, attempt=old)
        self.store.write.assert_not_called()
