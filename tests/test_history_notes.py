"""更新历史注释写入：决定文件的校验、与现有行的合并、写入前的整体检查。

不访问网络。运行：python -m unittest discover -s tests
"""

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "skills", "gtnh-wiki-editing", "scripts")
sys.path.insert(0, _SCRIPTS)
_spec = importlib.util.spec_from_file_location("history_notes_under_test", os.path.join(_SCRIPTS, "history_notes.py"))
notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(notes)

OLD = [1234, "done", "", "routine", "钢", "原说明。", ""]


class FakePages:
    """PR 表里只有 1234 与 1235，Notes 里只有 1234。"""

    def __init__(self):
        doc = notes.page_doc(None)
        doc["data"] = [list(OLD)]
        self.note_text = json.dumps(doc, ensure_ascii=False)

    def pr_row(self, repo, number):
        return {"number": number, "pack_version": "2.8.0"} if number in (1234, 1235) else None

    def get(self, title):
        return {"text": self.note_text, "revid": 1, "timestamp": "t"}


class ValidateTest(unittest.TestCase):
    def test_accepts_plain_note(self):
        self.assertEqual(notes.validate({"pr": "GT5-Unofficial#1234", "text": "说明。", "pages": ["钢"]}), [])

    def test_rejects_bad_input(self):
        for note in ({"pr": "1234", "text": "说明。"},
                     {"pr": "A#1", "page": ["钢"]},
                     {"pr": "A#1", "pages": "钢"},
                     {"pr": "A#1", "importance": "high"},
                     {"pr": "A#1", "text": ""},
                     {"pr": "A#1", "text": "含版本号 2.8.4。"},
                     {"pr": "A#1", "text": "长" * 401}):
            self.assertTrue(notes.validate(note), note)


class MergeTest(unittest.TestCase):
    def test_new_row(self):
        row, action, _ = notes.merge(None, {"pr": "A#1235", "text": "新说明。", "pages": ["钢", "钢"]})
        self.assertEqual(row, [1235, "done", "", "routine", "钢", "新说明。", ""])
        self.assertEqual(action, "新增")

    def test_new_row_needs_text(self):
        with self.assertRaises(ValueError):
            notes.merge(None, {"pr": "A#1235", "pages": ["钢"]})

    def test_existing_text_is_kept_without_update(self):
        row, action, hints = notes.merge(OLD, {"pr": "A#1234", "text": "改写。", "pages": ["工业高炉"]})
        self.assertEqual(row[5], "原说明。")
        self.assertEqual(row[4], "钢,工业高炉")
        self.assertEqual(action, "修改")
        self.assertEqual(len(hints), 1)

    def test_update_and_remove_pages(self):
        row, _, _ = notes.merge(OLD, {"pr": "A#1234", "text": "改写。", "update": True, "remove_pages": ["钢"]})
        self.assertEqual((row[4], row[5]), ("", "改写。"))

    def test_rerun_changes_nothing(self):
        self.assertEqual(notes.merge(OLD, {"pr": "A#1234", "text": "原说明。", "pages": ["钢"]})[1], "无变化")


class BuildTest(unittest.TestCase):
    def test_new_row_is_sorted_into_shard(self):
        errors, changed, report = notes.build([{"pr": "A#1235", "text": "新说明。"}], FakePages())
        self.assertEqual(errors, [])
        (_page, doc), = changed.values()
        self.assertEqual([row[0] for row in doc["data"]], [1234, 1235])
        self.assertEqual(report[0][2], "新增")

    def test_unknown_pr_and_duplicate_are_errors(self):
        errors, _, _ = notes.build([{"pr": "A#9999", "text": "说明。"},
                                    {"pr": "A#1235", "text": "说明。"},
                                    {"pr": "A#1235", "text": "说明。"}], FakePages())
        self.assertEqual(len(errors), 2)

    def test_no_change_writes_nothing(self):
        errors, changed, _ = notes.build([{"pr": "A#1234", "pages": ["钢"]}], FakePages())
        self.assertEqual((errors, changed), ([], {}))


class WriteTest(unittest.TestCase):
    def test_page_changed_since_reading_is_not_overwritten(self):
        saved = []

        class FakeWiki:
            def login(self, bot=False):
                pass

            def get_page(self, title):
                return {"text": "{}", "revid": 2, "timestamp": "t"}

            def edit(self, *args, **kwargs):
                saved.append(args)

        original = notes._wiki
        notes._wiki = FakeWiki
        try:
            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
                page = {"text": "{}", "revid": 1, "timestamp": "t"}
                failed = notes.write({"Data:History/Notes/A/0.tabx": (page, {"data": []})}, folder)
        finally:
            notes._wiki = original
        self.assertEqual(failed, ["Data:History/Notes/A/0.tabx"])
        self.assertEqual(saved, [])


if __name__ == "__main__":
    unittest.main()
