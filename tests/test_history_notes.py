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
    """PR 表收录两个原 PR 和两个回移 PR，Notes 里只有 1234。"""

    def __init__(self):
        doc = notes.page_doc(None)
        doc["data"] = [list(OLD)]
        self.note_text = json.dumps(doc, ensure_ascii=False)

    def pr_row(self, repo, number):
        if number in (1234, 1235):
            return {"number": number, "pack_version": "2.8.0"}
        if number in (1236, 1238):
            return {"number": number, "pack_version": "2.8.1", "origin": number - 1}
        return None

    def backports(self, repo, number):
        return [self.pr_row(repo, 1238)] if number == 1237 else []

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

    def test_backport_is_rejected_as_source_or_target(self):
        errors, changed, _ = notes.build([
            {"pr": "A#1236", "text": "说明。"},
            {"pr": "A#1234", "merge_into": "A#1236"}
        ], FakePages())
        self.assertEqual(changed, {})
        self.assertEqual(len(errors), 2)
        self.assertTrue(all("原 PR A#1235" in error for error in errors))

    def test_unindexed_original_with_backport_can_be_annotated(self):
        errors, changed, report = notes.build([{"pr": "A#1237", "text": "说明。"}], FakePages())
        self.assertEqual(errors, [])
        self.assertEqual(changed[notes.notes_title("A", 1237)][1]["data"][-1][0], 1237)
        self.assertEqual(report[0][1], "2.8.1")


class PortTest(unittest.TestCase):
    PORT = {"pr": "A#1235", "port_of": "A#1234"}

    def test_new_port_row_has_no_text_or_pages(self):
        errors, changed, _ = notes.build([dict(self.PORT)], FakePages())
        self.assertEqual(errors, [])
        data = changed[notes.notes_title("A", 1235)][1]["data"]
        self.assertEqual(data[-1], [1235, "port", "", "routine", "", "", "A#1234"])

    def test_existing_note_needs_update_then_drops_pages_and_text(self):
        note = {"pr": "A#1235", "port_of": "A#1", "text": ""}
        with self.assertRaises(ValueError):
            notes.merge([1235] + OLD[1:], note)
        row, _, _ = notes.merge([1235] + OLD[1:], dict(note, update=True))
        self.assertEqual(row, [1235, "port", "", "routine", "", "", "A#1"])

    def test_port_without_original_note_is_rejected(self):
        errors, _, _ = notes.build([{"pr": "A#1234", "port_of": "A#1235", "text": "", "update": True}], FakePages())
        self.assertEqual(len(errors), 1)

    def test_bad_port_input(self):
        for extra in ({"port_of": "1234"}, {"pages": ["钢"]}, {"merge_into": "A#1234"}):
            self.assertTrue(notes.validate(dict(self.PORT, **extra)), extra)

    def test_port_row_rejects_pages(self):
        with self.assertRaises(ValueError):
            notes.merge([1235, "port", "", "routine", "", "", "A#1234"], {"pr": "A#1235", "pages": ["钢"]})


class CommitPages(FakePages):
    """提交索引与提交注释都还是空的。"""

    def get(self, title):
        return {"text": "", "revid": 0, "timestamp": ""}

    def versions(self):
        return {"1.0.6.0"}

    def commit_facts(self, repo, sha):
        if not sha.startswith("abcdef0"):
            return None
        return {"sha": "abcdef0123", "title": "Initial commit", "author": "someone",
                "merged_at": "2015-04-23T16:14:22Z", "additions": 1, "deletions": 0, "changed_files": 1}


class CommitTest(unittest.TestCase):
    NOTE = {"commit": "A@abcdef0", "version": "1.0.6.0", "text": "新说明。", "pages": ["钢"]}

    def test_new_commit_writes_index_and_note(self):
        errors, changed, report = notes.build([dict(self.NOTE)], CommitPages())
        self.assertEqual(errors, [])
        self.assertEqual(sorted(changed), ["Data:History/Direct/A/2015.tabx", "Data:History/DirectNotes/A/2015.tabx"])
        note = changed["Data:History/DirectNotes/A/2015.tabx"][1]["data"]
        self.assertEqual(note, [["abcdef0123", "done", "", "routine", "钢", "新说明。", ""]])
        self.assertEqual(report[0][:3], ("A@abcdef0123", "1.0.6.0", "新增"))

    def test_pre_release_is_split_like_pr_rows(self):
        self.assertEqual(notes.split_version("2.9.0-beta-1"), ("2.9.0", "2.9.0-beta-1"))
        self.assertEqual(notes.split_version("2.2.0.0-RC-1"), ("2.2.0.0", "2.2.0.0-RC-1"))
        self.assertEqual(notes.split_version("2.8.0"), ("2.8.0", ""))

    def build_two(self, **change):
        second = dict(self.NOTE, commit="A@abcdef0123", **change)
        return notes.build([dict(self.NOTE), second], CommitPages())

    def test_different_statements_get_separate_rows(self):
        errors, changed, _ = self.build_two(text="另一句。", pages=["铁"])
        self.assertEqual(errors, [])
        data = changed["Data:History/DirectNotes/A/2015.tabx"][1]["data"]
        self.assertEqual([(row[4], row[5]) for row in data], [("钢", "新说明。"), ("铁", "另一句。")])
        self.assertEqual(len(changed["Data:History/Direct/A/2015.tabx"][1]["data"]), 1)

    def test_same_statement_shares_a_row(self):
        errors, changed, _ = self.build_two(pages=["铁"])
        self.assertEqual(errors, [])
        data = changed["Data:History/DirectNotes/A/2015.tabx"][1]["data"]
        self.assertEqual([row[4] for row in data], ["钢,铁"])

    def test_overlapping_pages_are_rejected(self):
        errors, _, _ = self.build_two(text="另一句。")
        self.assertEqual(len(errors), 1)

    def test_bad_commit_input(self):
        for change in ({"version": "9.9.9"}, {"version": ""}, {"commit": "A@1234567"}, {"commit": "A@XYZ"}):
            errors, changed, _ = notes.build([dict(self.NOTE, **change)], CommitPages())
            self.assertTrue(errors, change)


class PagesColumnTest(unittest.TestCase):
    def test_long_page_list_is_split_and_rejoined(self):
        names = ["页面%03d" % i for i in range(120)]
        doc = notes.page_doc(None)
        row = [1, "done", "", "routine", ",".join(names), "说明。", ""]
        notes.pack(doc, [list(row)])
        self.assertEqual(doc["schema"]["fields"][-1]["name"], "pages_more")
        self.assertTrue(all(len(cell) <= 400 for cell in doc["data"][0] if isinstance(cell, str)))
        self.assertEqual(notes.rows_of(doc)[1], row)


class ShowTest(unittest.TestCase):
    def test_empty_merge_target_stored_as_null(self):
        pages = FakePages()
        doc = json.loads(pages.note_text)
        doc["data"][0][-1] = None
        pages.note_text = json.dumps(doc, ensure_ascii=False)
        pages.rows = lambda title, ident: notes.unpack(json.loads(pages.note_text))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            notes.show(["A#1234"], pages)
        self.assertIn("原说明。", out.getvalue())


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
