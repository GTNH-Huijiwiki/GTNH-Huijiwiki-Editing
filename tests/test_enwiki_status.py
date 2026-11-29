"""同步状态表的审计与改写：只改点名的行和页面，修订号不自动刷新。

不访问网络。运行：python -m unittest discover -s tests
"""

import importlib.util
import os
import unittest

_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                       "skills", "gtnh-wiki-editing", "scripts", "enwiki_status.py")
_spec = importlib.util.spec_from_file_location("enwiki_status_under_test", _SOURCE)
status = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(status)

DATE = "2026-11-30"


def row(anchor, title, rev, length, zh, relation="显著差异", state="已有中文对应，待核对。主题对应"):
    return f"""<tr id="sync-{anchor}">
<td> [https://wiki.gtnewhorizons.com/w/index.php?title={anchor}&oldid={rev} {title}]<br>修订 {rev}<br><small>重定向别名：[https://wiki.gtnewhorizons.com/w/index.php?title=Alias&oldid={rev} Alias]</small> </td>
<td> {length} </td>
<td> 描述类 </td>
<td> {zh} </td>
<td> {relation} </td>
<td> {state}</td>
</tr>"""


def link(page, rev):
    return f"[[{page}]]（[https://gtnh.huijiwiki.com/index.php?title=x&oldid={rev} {rev}]）"


TABLE = ("覆盖2篇GTNH英文正文。来源关系为0篇明确来源、0篇事实来源、1篇显著差异、1篇未找到对应正文。\n<table>\n"
         + row("Tools_&amp;amp;_Gadgets", "Tools & Gadgets", 100, 900, link("甲", 11) + "、" + link("乙", 22))
         + "\n" + row("Museum", "Museum", 200, 300, "尚无对应正文", "不存在", "待译：历史综述。")
         + "\n</table>\n状态维护日期：2026年11月2日。")


def apply(*entries):
    return status.apply_entries(TABLE, list(entries), DATE)[0]


class StatusTableTest(unittest.TestCase):
    def test_rows_are_matched_by_title_not_id(self):
        self.assertEqual(list(status.parse_rows(TABLE)), ["Tools & Gadgets", "Museum"])

    def test_unlisted_chinese_pages_and_rows_are_kept(self):
        text = apply({"title": "Tools & Gadgets", "status": "已核对", "en_rev": 105, "zh": {"甲": 15}})
        rows = status.parse_rows(text)
        changed = rows["Tools & Gadgets"]
        self.assertEqual(changed["en_rev"], 105)
        self.assertIn("oldid=15 15]", changed["row"])
        self.assertIn(link("乙", 22), changed["row"])
        self.assertIn("本次核对的中文页：甲；", changed["status"])
        self.assertIn("title=Alias&oldid=100 Alias", changed["row"])  # 别名的修订号不动
        self.assertEqual(rows["Museum"], status.parse_rows(TABLE)["Museum"])
        self.assertIn("状态维护日期：2026年11月30日", text)

    def test_restore_corrects_revision_without_claiming_review(self):
        text = apply({"title": "Tools & Gadgets", "status": "部分核对", "en_rev": 100,
                      "note": "只看了改动部分。", "restore": {"乙": 20}})
        changed = status.parse_rows(text)["Tools & Gadgets"]
        self.assertIn("oldid=20 20]", changed["row"])
        self.assertEqual(changed["status"], "部分核对（2026-11-30）：只看了改动部分。")

    def test_correction_and_rename_leave_status_alone(self):
        text = apply({"title": "Tools & Gadgets", "restore": {"甲": 9}},
                     {"title": "Museum", "rename": "The Museum"})
        rows = status.parse_rows(text)
        self.assertEqual(rows["Tools & Gadgets"]["status"], "已有中文对应，待核对。主题对应")
        self.assertEqual(rows["Tools & Gadgets"]["en_rev"], 100)
        self.assertIn("oldid=9 9]", rows["Tools & Gadgets"]["row"])
        self.assertEqual((rows["The Museum"]["en_rev"], rows["The Museum"]["status"]), (200, "待译：历史综述。"))
        self.assertIn('<tr id="sync-The_Museum">', rows["The Museum"]["row"])
        self.assertNotIn("Museum", rows)
        for entry in ({"title": "Museum"}, {"title": "Museum", "en_rev": 201}):
            with self.assertRaises(ValueError, msg=entry):
                apply(entry)

    def test_claims_need_evidence(self):
        for entry in (
            {"status": "已核对", "en_rev": 100},                      # 没列核对过的中文页
            {"status": "已核对", "zh": {"甲": 1}},                    # 没写英文修订
            {"status": "部分核对", "en_rev": 100},                    # 没写范围
            {"status": "不搬", "en_rev": 100},                        # 没写原因
            {"status": "已核对", "en_rev": 100, "zh": {"甲": None}},  # 中文页没给修订号
        ):
            with self.assertRaises(ValueError, msg=entry):
                apply(dict(entry, title="Museum"))

    def test_add_row_keeps_order_and_updates_counts(self):
        text = apply({"title": "Prismarine Line", "status": "不搬", "en_rev": 7, "note": "没有必要。",
                      "relation": "显著差异", "related": ["指南:海晶酸线"],
                      "add": {"kind": "描述类", "length": 500}})
        self.assertEqual(list(status.parse_rows(text)), ["Tools & Gadgets", "Prismarine Line", "Museum"])
        self.assertIn("覆盖3篇", text)
        self.assertIn("2篇显著差异、1篇未找到对应正文", text)
        added = status.parse_rows(text)["Prismarine Line"]["row"]
        self.assertIn("<td> [[指南:海晶酸线]] </td>", added)

    def test_check_reports_changes_partial_new_and_moved(self):
        text = apply({"title": "Tools & Gadgets", "status": "部分核对", "en_rev": 100, "note": "缺一节。"})
        records = {"Tools & Gadgets": {"revid": 101, "ns": 0},
                   "Space": {"revid": 5, "ns": 0},
                   "Alias": {"revid": 6, "ns": 0, "redirect": True},
                   "Template:X": {"revid": 8, "ns": 10},
                   "Museum": {"revid": 200, "ns": 0, "gone": "已删除"}}
        report = status.check(text, records)
        self.assertEqual([(c["title"], c["from"], c["to"]) for c in report["changed"]],
                         [("Tools & Gadgets", 100, 101)])
        self.assertEqual(report["partial"], ["Tools & Gadgets"])
        self.assertEqual(report["missing"], ["Space"])
        self.assertEqual(report["moved"], ["Museum"])


if __name__ == "__main__":
    unittest.main()
