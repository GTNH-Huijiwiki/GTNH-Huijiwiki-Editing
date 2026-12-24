"""更新历史注释检查：漏链、系列总称、涉及页面与文风的判定。

不访问网络。运行：python -m unittest discover -s tests
"""

import importlib.util
import os
import sys
import unittest

_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "skills", "gtnh-wiki-editing", "scripts")
sys.path.insert(0, _SCRIPTS)
_spec = importlib.util.spec_from_file_location("history_lint_under_test", os.path.join(_SCRIPTS, "history_lint.py"))
lint = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lint)

RAW = {
    "titles": ["电弧炉", "等离子电弧炉", "基础电弧炉", "注魔祭坛", "生物群系", "配方"],
    "redirects": ["注魔"],
    "families": {"电弧炉": ["基础电弧炉", "进阶电弧炉"], "等离子电弧炉": ["基础等离子电弧炉"]},
}
DIC = lint.Dictionary(RAW, {"配方"})


def messages(text, pages="", ok=()):
    return [m for _level, m in lint.lint_note(text, pages, set(ok), DIC)]


def levels(text, pages="", ok=()):
    return {level for level, _m in lint.lint_note(text, pages, set(ok), DIC)}


class LintTest(unittest.TestCase):
    def test_unlinked_family_name_is_reported_with_icon_hint(self):
        found = messages("电弧炉配方改为使用编程电路。")
        self.assertTrue(any("{{Item|电弧炉|icon=基础电弧炉}}" in m for m in found))

    def test_linked_family_name_passes(self):
        self.assertEqual(messages("{{Item|电弧炉|icon=基础电弧炉}}配方改为使用编程电路。", "电弧炉"), [])

    def test_second_plain_mention_after_item_is_not_reported(self):
        self.assertEqual(messages("{{Item|电弧炉|icon=基础电弧炉}}提高了速度，电弧炉的耗电不变。", "电弧炉"), [])

    def test_tier_name_suggests_family(self):
        found = messages("基础电弧炉的耗电降低。")
        self.assertTrue(any("“电弧炉”系列的一档" in m for m in found))

    def test_ai_phrases_and_accounting_word_are_reported(self):
        found = messages("这不代表配方算进了总账。")
        self.assertTrue(any("“不代表”" in m for m in found))
        self.assertTrue(any("含“账”" in m for m in found))

    def test_account_words_are_allowed(self):
        self.assertFalse(any("含“账”" in m for m in messages("绑定账号和账户。")))

    def test_corner_quotes_are_an_error(self):
        self.assertIn("错误", levels("界面显示「已存能量」。"))

    def test_stoplist_word_is_ignored(self):
        self.assertEqual(messages("配方不变。"), [])

    def test_lint_ok_suppresses_the_unlinked_warning_but_is_itself_reported(self):
        found = messages("生物群系颜色调整。", ok=["生物群系"])
        self.assertFalse(any("没有链接" in m for m in found))
        self.assertTrue(any("写进了 lint_ok 免链" in m for m in found))

    def test_lint_ok_on_a_term_that_is_not_a_page_is_silent(self):
        self.assertEqual(messages("动态光照默认关闭。", ok=["动态光照"]), [])

    def test_main_reconfigures_stdout_for_rare_characters(self):
        import io
        buffer = io.TextIOWrapper(io.BytesIO(), encoding="gbk")
        buffer.reconfigure(encoding="utf-8", errors="replace")
        buffer.write("\u9feb")
        buffer.flush()

    def test_unresolvable_page_is_warning_not_error(self):
        self.assertEqual(levels("{{Item|电弧炉|icon=基础电弧炉}}调整。", "电弧炉,不存在的页面"), {"警告"})

    def test_item_without_pages_is_reported(self):
        found = messages("{{Item|注魔祭坛}}可以使用。")
        self.assertTrue(any("涉及页面为空" in m for m in found))

    def test_port_note_does_not_ask_for_pages(self):
        self.assertFalse(any("涉及页面为空" in m for m in messages("{{Item|注魔祭坛}}可以使用。", None)))

    def test_style_errors(self):
        self.assertEqual(levels("**调整**了配方。"), {"错误"})
        self.assertEqual(levels("2.9.0 调整了配方。"), {"错误"})
        self.assertEqual(levels("调整了配方——并修复。"), {"错误"})
        self.assertEqual(levels("x" * 401), {"错误"})

    def test_banned_colloquial_word_is_warning(self):
        self.assertIn("警告", levels("其实改了很多。"))

    def test_code_and_templates_are_not_scanned(self):
        self.assertEqual(messages("修复 <code>电弧炉</code> 的泄漏。"), [])


if __name__ == "__main__":
    unittest.main()
