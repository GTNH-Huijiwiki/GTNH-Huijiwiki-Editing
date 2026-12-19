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

    def test_stoplist_word_is_ignored(self):
        self.assertEqual(messages("配方不变。"), [])

    def test_lint_ok_suppresses_a_term(self):
        self.assertEqual(messages("生物群系颜色调整。", ok=["生物群系"]), [])

    def test_unresolvable_page_is_warning_not_error(self):
        self.assertEqual(levels("{{Item|电弧炉|icon=基础电弧炉}}调整。", "电弧炉,不存在的页面"), {"警告"})

    def test_item_without_pages_is_reported(self):
        found = messages("{{Item|注魔祭坛}}可以使用。")
        self.assertTrue(any("涉及页面为空" in m for m in found))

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
