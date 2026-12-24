"""本地 Cookie 会话：无 Authkey 时读取、推送和编辑。不访问网络。"""

import contextlib
import http.cookiejar
import importlib.util
import io
import json
import os
import tempfile
import types
import unittest
from unittest.mock import patch

_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                       "skills", "gtnh-wiki-editing", "scripts", "wiki.py")
_spec = importlib.util.spec_from_file_location("wiki_cookie_under_test", _SOURCE)
wiki = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wiki)


class _Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def read(self):
        return self.payload


class CookieStorageTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path = os.path.join(self.root.name, "cookies.txt")
        patcher = patch.multiple(wiki, COOKIE="", COOKIE_FILE=self.path,
                                 AUTHKEY="", BASE_URL="https://example.org/api.php")
        patcher.start()
        self.addCleanup(patcher.stop)
        wiki._cookie_jar().clear()
        self.addCleanup(wiki._cookie_jar().clear)

    def _write_file(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_netscape_file_loads_session_cookie(self):
        self._write_file(
            "# Netscape HTTP Cookie File\n"
            ".example.org\tTRUE\t/\tTRUE\t\thuiji_session\tsession-value\n"
            ".example.org\tTRUE\t/\tTRUE\t4102444800\thuijiToken\ttoken-value\n")
        wiki._load_cookies()
        cookies = {c.name: c.value for c in wiki._cookie_jar()}
        self.assertEqual(cookies, {"huiji_session": "session-value", "huijiToken": "token-value"})
        self.assertTrue(wiki._has_cookies())

    def test_header_parses_into_jar_and_overrides_file(self):
        self._write_file(
            "# Netscape HTTP Cookie File\n"
            ".example.org\tTRUE\t/\tTRUE\t0\tA\tfrom-file\n")
        wiki._load_cookies()
        with patch.object(wiki, "COOKIE", "A=from-header; B=two=equals"):
            wiki._load_cookies()
        cookies = {c.name: c.value for c in wiki._cookie_jar()}
        self.assertEqual(cookies, {"A": "from-header", "B": "two=equals"})

    def test_save_cookies_round_trip(self):
        wiki._cookie_header_to_jar("huiji_session=abc; huijiUserID=1")
        wiki._save_cookies()
        self.assertTrue(os.path.isfile(self.path))
        saved = http.cookiejar.MozillaCookieJar(self.path)
        saved.load(ignore_discard=True)
        self.assertEqual({c.name: c.value for c in saved},
                         {"huiji_session": "abc", "huijiUserID": "1"})

    def test_expired_file_cookie_is_not_loaded(self):
        self._write_file(
            "# Netscape HTTP Cookie File\n"
            ".example.org\tTRUE\t/\tTRUE\t1\told\tvalue\n"
            ".example.org\tTRUE\t/\tTRUE\t4102444800\tfresh\tvalue\n")
        wiki._load_cookies()
        self.assertEqual([c.name for c in wiki._cookie_jar()], ["fresh"])


class RequestAuthTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.multiple(wiki, COOKIE="", COOKIE_FILE="", AUTHKEY="",
                                 BASE_URL="https://example.org/api.php")
        patcher.start()
        self.addCleanup(patcher.stop)
        wiki._cookie_jar().clear()
        self.addCleanup(wiki._cookie_jar().clear)

    def test_requires_authkey_or_cookie(self):
        with self.assertRaises(RuntimeError) as caught:
            wiki._require_access()
        self.assertIn("AUTHKEY", str(caught.exception))
        wiki._cookie_header_to_jar("huiji_session=abc")
        wiki._require_access()

    def test_no_authkey_header_when_key_is_empty(self):
        sent = []

        def fake_open(request, timeout=None):
            sent.append(request)
            return _Response({"query": {}})

        wiki._cookie_header_to_jar("huiji_session=abc")
        with patch.object(wiki._opener, "open", side_effect=fake_open):
            wiki._request({"action": "query", "meta": "userinfo"})
        headers = {k.lower(): v for k, v in sent[0].header_items()}
        self.assertNotIn("x-authkey", headers)
        self.assertEqual(headers["user-agent"], wiki.USER_AGENT)

    def test_authkey_header_is_still_sent_when_configured(self):
        sent = []

        def fake_open(request, timeout=None):
            sent.append(request)
            return _Response({"query": {}})

        with patch.object(wiki, "AUTHKEY", "secret-key"), patch.object(
                wiki._opener, "open", side_effect=fake_open):
            wiki._request({"action": "query", "meta": "userinfo"})
        headers = {k.lower(): v for k, v in sent[0].header_items()}
        self.assertEqual(headers["x-authkey"], "secret-key")

    def test_upload_request_with_cookie_only_omits_authkey(self):
        sent = []

        def fake_open(request, timeout=None):
            sent.append(request)
            return _Response({"upload": {"result": "Success"}})

        wiki._cookie_header_to_jar("huiji_session=abc")
        with patch.object(wiki._opener, "open", side_effect=fake_open):
            result = wiki._upload_request({"filename": "x.png", "token": "t"}, "x.png", b"data")
        self.assertEqual(result, {"result": "Success"})
        headers = {k.lower(): v for k, v in sent[0].header_items()}
        self.assertNotIn("x-authkey", headers)
        self.assertIn("multipart/form-data", headers["content-type"])

    def test_invalid_cookie_gets_clear_message(self):
        wiki._cookie_header_to_jar("huiji_session=expired")
        with patch.object(wiki, "_send", return_value={"error": {"code": "huiji-gate-denied"}}), \
                patch.object(wiki, "_auto_login", return_value=False):
            with self.assertRaises(RuntimeError) as caught:
                wiki._request({"action": "query"})
        self.assertIn("Cookie", str(caught.exception))


class CookieLoginTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.multiple(wiki, _account=None, AUTHKEY="", COOKIE_FILE="")
        patcher.start()
        self.addCleanup(patcher.stop)
        env = patch.dict(os.environ, {
            "EDITOR_USERNAME": "", "EDITOR_PASSWORD": "",
            "BOT_USERNAME": "", "BOT_PASSWORD": "",
        })
        env.start()
        self.addCleanup(env.stop)
        wiki._cookie_jar().clear()
        self.addCleanup(wiki._cookie_jar().clear)

    def test_cookie_session_logs_in_without_password(self):
        info = {"name": "Bot", "groups": ["bot", "user"]}
        with patch.object(wiki, "_cookie_userinfo", return_value=info), \
                patch.object(wiki, "api_post", side_effect=AssertionError("不应发起密码登录")):
            self.assertEqual(wiki.login(bot=True), "Bot")
        self.assertEqual(wiki._account["name"], "Bot")
        self.assertTrue(wiki._account["cookie"])
        self.assertNotIn("auto", wiki._account)

    def test_bot_login_rejects_cookie_from_non_bot_account(self):
        info = {"name": "Editor", "groups": ["user"]}
        with patch.object(wiki, "_cookie_userinfo", return_value=info):
            with self.assertRaises(RuntimeError) as caught:
                wiki.login(bot=True)
        self.assertIn("不符", str(caught.exception))

    def test_bot_login_checks_configured_bot_name(self):
        info = {"name": "Bot", "groups": ["bot"]}
        with patch.object(wiki, "_cookie_userinfo", return_value=info), \
                patch.dict(os.environ, {"BOT_USERNAME": "OtherBot"}):
            with self.assertRaises(RuntimeError):
                wiki.login(bot=True)

    def test_cookie_mismatch_can_fall_back_to_password_login(self):
        info = {"name": "Editor", "groups": ["user"]}
        with patch.object(wiki, "_cookie_userinfo", return_value=info), \
                patch.object(wiki, "_token", return_value="tok"), \
                patch.object(wiki, "api_post", return_value={"login": {"result": "Success"}}), \
                patch.object(wiki, "whoami", return_value={"name": "Editor"}), \
                patch.dict(os.environ, {"EDITOR_USERNAME": "Editor", "EDITOR_PASSWORD": "pw"}):
            # 个人账号 Cookie 与 BOT 请求不符；没有 BOT 密码时报错，而不是悄悄用个人账号。
            with self.assertRaises(RuntimeError):
                wiki.login(bot=True)
            # 个人账号 Cookie 符合 EDITOR 时直接使用，不走密码登录。
            with patch.object(wiki, "api_post", side_effect=AssertionError("不应登录")):
                self.assertEqual(wiki.login(bot=False), "Editor")

    def test_password_login_saves_cookie_file(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "cookies.txt")
            context = patch.multiple(wiki, COOKIE_FILE=path, COOKIE="")
            context.start()
            self.addCleanup(context.stop)
            with patch.object(wiki, "_cookie_userinfo", return_value=None), \
                    patch.object(wiki, "_token", return_value="tok"), \
                    patch.object(wiki, "api_post", return_value={"login": {"result": "Success"}}), \
                    patch.object(wiki, "whoami", return_value={"name": "Bot"}), \
                    patch.dict(os.environ, {"BOT_USERNAME": "Bot", "BOT_PASSWORD": "pw"}):
                wiki._cookie_header_to_jar("huiji_session=abc")
                self.assertEqual(wiki.login(bot=True), "Bot")
            self.assertTrue(os.path.isfile(path))
            saved = http.cookiejar.MozillaCookieJar(path)
            saved.load(ignore_discard=True)
            self.assertIn("huiji_session", {c.name for c in saved})

    def test_expired_cookie_without_credentials_explains(self):
        with patch.object(wiki, "_has_cookies", return_value=True), \
                patch.object(wiki, "_cookie_userinfo", return_value=None):
            with self.assertRaises(RuntimeError) as caught:
                wiki.login()
        self.assertIn("失效", str(caught.exception))

    def test_auto_login_uses_cookie_but_marks_session_as_auto(self):
        info = {"name": "Bot", "groups": ["bot"]}
        with patch.object(wiki, "_cookie_userinfo", return_value=info):
            self.assertTrue(wiki._auto_login())
        self.assertTrue(wiki._account["auto"])
        self.assertTrue(wiki._account["cookie"])


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.env_path = os.path.join(self.root.name, ".env")
        self.cookie_path = os.path.join(self.root.name, "cookies.txt")
        patcher = patch.multiple(wiki, AUTHKEY="", COOKIE="", COOKIE_FILE=self.cookie_path,
                                 _account=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        env_patcher = patch.object(wiki, "_env_path", return_value=self.env_path)
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        wiki._cookie_jar().clear()
        self.addCleanup(wiki._cookie_jar().clear)

    def test_update_env_file_preserves_other_lines(self):
        with open(self.env_path, "w", encoding="utf-8") as f:
            f.write("# 注释\nAUTHKEY=old\nDUMPS_DIR=D:/dumps\n")
        wiki._update_env_file({"AUTHKEY": "new", "EDITOR_USERNAME": "Editor"})
        with open(self.env_path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertIn("# 注释", lines)
        self.assertIn("AUTHKEY=new", lines)
        self.assertIn("DUMPS_DIR=D:/dumps", lines)
        self.assertIn("EDITOR_USERNAME=Editor", lines)

    def test_cookie_setup_reads_clipboard_and_saves_cookie(self):
        info = {"name": "Editor", "groups": ["user"]}
        out = io.StringIO()
        with patch.object(wiki, "_clipboard_cookie", return_value="huiji_session=abc; huijiToken=def"), \
                patch.object(wiki, "_cookie_userinfo", return_value=info), \
                patch.dict(os.environ, {"COOKIE": "stale"}), \
                contextlib.redirect_stdout(out):
            wiki._cli_setup(types.SimpleNamespace(cookie=True))
        self.assertTrue(os.path.isfile(self.cookie_path))
        self.assertIn("Editor", out.getvalue())
        saved = http.cookiejar.MozillaCookieJar(self.cookie_path)
        saved.load(ignore_discard=True)
        self.assertEqual({c.name for c in saved}, {"huiji_session", "huijiToken"})
        with open(self.env_path, encoding="utf-8") as f:
            self.assertIn("COOKIE=\n", f.read())

    def test_cookie_setup_rejects_invalid_cookie_without_saving(self):
        with patch.object(wiki, "_clipboard_cookie", return_value="huiji_session=bad"), \
                patch.object(wiki, "_cookie_userinfo", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):
                wiki._cli_setup(types.SimpleNamespace(cookie=True))
        self.assertFalse(os.path.exists(self.cookie_path))

    def test_setup_without_terminal_points_to_cookie_setup(self):
        with patch("builtins.input", side_effect=EOFError), \
                patch.object(wiki, "_cookie_userinfo", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError) as caught:
                wiki._cli_setup(types.SimpleNamespace(cookie=False))
        self.assertIn("setup --cookie", str(caught.exception))
        self.assertFalse(os.path.exists(self.env_path))

    def test_cookie_setup_without_clipboard_or_terminal_explains(self):
        with patch.object(wiki, "_clipboard_cookie", return_value=""), \
                patch("builtins.input", side_effect=EOFError), \
                patch.object(wiki, "_cookie_userinfo", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError) as caught:
                wiki._cli_setup(types.SimpleNamespace(cookie=True))
        self.assertIn("剪贴板", str(caught.exception))
        self.assertFalse(os.path.exists(self.cookie_path))

    def test_cookie_header_name_may_be_copied_along(self):
        wiki._cookie_header_to_jar("Cookie: huiji_session=abc; huijiToken=def")
        self.assertEqual({c.name for c in wiki._cookie_jar()}, {"huiji_session", "huijiToken"})

    def test_interactive_authkey_setup_writes_env_and_logs_in(self):
        out = io.StringIO()
        with patch("builtins.input", side_effect=["key-123", "Editor", "n"]), \
                patch.object(wiki.getpass, "getpass", return_value="pw"), \
                patch.object(wiki, "_cookie_userinfo", return_value=None), \
                patch.object(wiki, "_clear_env_cookie") as clear_cookie, \
                patch.object(wiki, "login") as login, \
                patch.object(wiki, "whoami", return_value={"name": "Editor", "groups": ["user"]}), \
                contextlib.redirect_stdout(out):
            wiki._cli_setup(types.SimpleNamespace(cookie=False))
        login.assert_called_once_with(bot=False)
        clear_cookie.assert_called_once()
        self.assertIn("Editor", out.getvalue())
        with open(self.env_path, encoding="utf-8") as f:
            content = f.read()
        for line in ("AUTHKEY=key-123", "EDITOR_USERNAME=Editor", "EDITOR_PASSWORD=pw"):
            self.assertIn(line, content)

    def test_existing_authkey_and_account_logs_in_without_prompts(self):
        info = {"name": "Bot", "groups": ["bot"]}
        with patch.object(wiki, "AUTHKEY", "key"), \
                patch.dict(os.environ, {"BOT_USERNAME": "Bot", "BOT_PASSWORD": "pw",
                                        "EDITOR_USERNAME": "", "EDITOR_PASSWORD": ""}), \
                patch.object(wiki, "_cookie_userinfo", return_value=None), \
                patch.object(wiki, "_clear_env_cookie"), \
                patch.object(wiki, "login") as login, \
                patch.object(wiki, "whoami", return_value=info), \
                patch("builtins.input", side_effect=AssertionError("不应询问")), \
                contextlib.redirect_stdout(io.StringIO()):
            wiki._cli_setup(types.SimpleNamespace(cookie=False))
        login.assert_called_once_with(bot=True)


if __name__ == "__main__":
    unittest.main()
