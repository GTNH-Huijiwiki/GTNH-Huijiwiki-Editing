"""中文站拉取的容错：不存在或无效的标题不拖累同批的其他页面。

不访问网络。运行：python -m unittest discover -s tests
"""

import contextlib
import importlib.util
import io
import os
import tempfile
import types
import unittest
from unittest.mock import patch

_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                       "skills", "gtnh-wiki-editing", "scripts", "wiki.py")
_spec = importlib.util.spec_from_file_location("wiki_pull_under_test", _SOURCE)
wiki = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wiki)


def _answer(**params):
    """按 formatversion=2 的形状回答 get_page 的查询。"""
    title = params["titles"]
    if title == "不存在":
        return {"query": {"pages": [{"title": title, "missing": True}]}}
    if title.strip() != title:
        return {"query": {"pages": [{"title": title, "invalid": True, "invalidreason": "含有非法字符"}]}}
    return {"query": {"pages": [{"title": title, "contentmodel": "wikitext", "revisions": [{
        "revid": 7, "timestamp": "2026-12-11T00:00:00Z",
        "slots": {"main": {"content": f"{title}的内容", "contentmodel": "wikitext"}}}]}]}}


class PullTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        for name, value in (("WIKI_DIR", os.path.join(self.root.name, "wikitext")),
                            ("EN_DIR", os.path.join(self.root.name, "wikitext-en"))):
            patcher = patch.object(wiki, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(wiki, "api_get", side_effect=_answer)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _args(self, titles):
        return types.SimpleNamespace(titles=titles, files=[], en=False, all=False, namespace=None, force=False)

    def test_missing_page_does_not_stop_the_rest(self):
        with self.assertRaises(RuntimeError) as caught, contextlib.redirect_stdout(io.StringIO()):
            wiki._cli_pull(self._args(["甲", "不存在", "乙"]))
        self.assertIn("不存在", str(caught.exception))
        for title in ("甲", "乙"):
            self.assertTrue(os.path.exists(wiki.title_to_path(title, "wikitext")), title)

    def test_html_and_widget_titles_share_one_folder(self):
        for title in ("Html:示例", "微件:示例"):
            path = wiki.title_to_path(title, "wikitext")
            self.assertEqual(path, os.path.join(wiki.WIKI_DIR, "微件", "示例.wikitext"))
            self.assertEqual(wiki.path_to_title(path), "微件:示例")

    def test_all_pages_present_raises_nothing(self):
        with contextlib.redirect_stdout(io.StringIO()):
            wiki._cli_pull(self._args(["甲", "乙"]))

    def test_invalid_title_gets_a_clear_error(self):
        with self.assertRaises(RuntimeError) as caught:
            wiki.get_page("甲\r")
        self.assertIn("标题无效", str(caught.exception))

    def test_page_without_revisions_is_not_a_key_error(self):
        with patch.object(wiki, "api_get",
                          return_value={"query": {"pages": [{"title": "甲", "contentmodel": "wikitext"}]}}):
            with self.assertRaises(RuntimeError):
                wiki.get_page("甲")


if __name__ == "__main__":
    unittest.main()
