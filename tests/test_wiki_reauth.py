"""全站脚本和样式的编辑再认证。"""

import os
import unittest
from unittest.mock import patch

import wiki


PROTECTED = {"code": "sitecssprotected", "text": "页面已保护"}


@patch.object(wiki, "BASE_URL", "https://example.org/api.php")
@patch.dict(os.environ, BOT_PASSWORD="example-password")
class SiteEditTests(unittest.TestCase):
    def setUp(self):
        account = patch.object(wiki, "_account", {"name": "Bot", "bot": True, "reauth_generation": 0})
        account.start()
        self.addCleanup(account.stop)

    @patch.object(wiki, "_token", side_effect=["old", "new"])
    @patch.object(wiki, "_request")
    def test_second_error_triggers_reauth_and_preserves_edit(self, request, token):
        challenge = {
            "code": "reauthenticate", "text": "需要再次登录",
            "data": {"operation": "editsitejscss"},
        }
        fields = {"elevatedSecurityToken": {"type": "hidden", "value": "challenge-token"}}
        query = {
            "tokens": {"logintoken": "login-token"},
            "authmanagerinfo": {"requests": [{"fields": fields}]},
        }
        request.side_effect = [
            {"errors": [PROTECTED, challenge]}, {"query": query},
            {"clientlogin": {"status": "PASS"}}, {"edit": {"newrevid": 43}},
        ]

        result = wiki.edit("MediaWiki:Common.css", "body {}", "更新", bot=True, baserevid=42)
        self.assertEqual(result["newrevid"], 43)
        first, info, auth, retry = [call.args[0] for call in request.call_args_list]
        self.assertEqual(first["errorformat"], "plaintext")
        self.assertEqual(info["amireauthenticate"], "editsitejscss")
        self.assertEqual(auth["elevatedSecurityToken"], "challenge-token")
        self.assertEqual(auth["password"], "example-password")
        self.assertEqual(retry, {**first, "token": "new", "bot": "1", "baserevid": "42"})

    @patch.object(wiki, "_token", return_value="old")
    def test_unrelated_failures_never_resubmit(self, token):
        conflict = {"code": "editconflict", "text": "编辑冲突"}
        for error in ({"errors": [PROTECTED]}, {"errors": [conflict]}, TimeoutError()):
            with self.subTest(error=error), patch.object(wiki, "_request", side_effect=[error]) as request:
                with self.assertRaises((RuntimeError, TimeoutError)):
                    wiki.edit("MediaWiki:Common.css", "body {}", "更新", bot=True)
                request.assert_called_once()
