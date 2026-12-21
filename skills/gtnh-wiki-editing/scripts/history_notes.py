"""按决定文件新增或修改更新历史注释（Data:History/Notes），默认只预览。

只依赖同目录的 wiki.py 与 history_lint.py（账号与 Authkey 的准备见 references/automation.md），
写入用机器人账号。做法见 references/history.md。

在仓库根目录运行：
  python skills/gtnh-wiki-editing/scripts/history_notes.py --show GT5-Unofficial#1234 …   查 PR 表与现有注释
  python skills/gtnh-wiki-editing/scripts/history_notes.py 决定文件                       预览，不写任何内容
  python skills/gtnh-wiki-editing/scripts/history_notes.py 决定文件 --write               备份、写入并回读核对

决定文件（JSON，与 history_lint.py --decisions 通用）：
  {"notes": [
    {"pr": "GT5-Unofficial#1234", "text": "说明", "pages": ["页面名"], "importance": "notable"},
    {"pr": "GT5-Unofficial#1235", "pages": ["页面名"]},
    {"pr": "GT5-Unofficial#1236", "text": "改写后的说明", "update": true, "remove_pages": ["页面名"]},
    {"pr": "GT5-Unofficial#1237", "merge_into": "GT5-Unofficial#1234"}
  ]}

规则：
  还没有注释的 PR 新增一行，必须有 text（并入别的 PR 时用 merge_into，可不写 text）。
  已有注释的 PR，pages 只追加，remove_pages 删除；说明、重要度、标签、并入目标与现有值不同时，
  要写 "update": true 才会改，否则保持原样并在输出里提示。
  任何一条有错误，整个决定文件都不写入。
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import history_lint  # noqa: E402

SHARD = 500
FIELDS = [("number", "number", "PR 编号"), ("status", "string", "状态"), ("labels", "string", "更新标签"),
          ("importance", "string", "重要度"), ("pages", "string", "涉及页面"), ("text", "string", "说明"),
          ("merge_into", "string", "合并到")]
INDEX = {name: i for i, (name, _type, _title) in enumerate(FIELDS)}
DESCRIPTION = "PR 注释，由人和子代理填写"
IMPORTANCE = ("routine", "notable", "headline")
KEYS = {"pr", "text", "pages", "remove_pages", "importance", "labels", "merge_into", "update", "lint_ok"}
PR_NAME = re.compile(r"^([^#\s/]+)#(\d+)$")
# 只取错误级检查（版本号、破折号、Markdown、长度），不需要页面名清单。
NO_PAGES = history_lint.Dictionary({"titles": [], "redirects": [], "families": {}})


def _wiki():
    import wiki
    return wiki


def split_pr(name):
    match = PR_NAME.match(str(name).strip())
    if not match:
        raise ValueError("PR 要写成 仓库名#编号：%r" % name)
    return match.group(1), int(match.group(2))


def notes_title(repo, number):
    return "Data:History/Notes/%s/%d.tabx" % (repo, number // SHARD)


def pr_title(repo, number):
    return "Data:History/PR/%s/%d.tabx" % (repo, number // SHARD)


def validate(note):
    """返回决定文件里一条的错误列表（不访问网络）。"""
    errors = []
    unknown = sorted(set(note) - KEYS)
    if unknown:
        errors.append("不认识的键：%s" % "、".join(unknown))
    try:
        split_pr(note.get("pr", ""))
    except ValueError as error:
        errors.append(str(error))
    for key in ("pages", "remove_pages"):
        value = note.get(key, [])
        if not isinstance(value, list) or any(not isinstance(p, str) or "," in p or not p.strip() for p in value):
            errors.append("%s 要写成页面名的列表，一项一个名称" % key)
    if "importance" in note and note["importance"] not in IMPORTANCE:
        errors.append("importance 只能是 %s" % "、".join(IMPORTANCE))
    if note.get("merge_into") and not PR_NAME.match(note["merge_into"]):
        errors.append("merge_into 要写成 仓库名#编号")
    text = note.get("text")
    if text is not None:
        if not str(text).strip():
            errors.append("text 不能是空字符串；不改说明就不写这个键")
        errors += [m for level, m in history_lint.lint_note(str(text), "", set(), NO_PAGES) if level == "错误"]
        if len(str(text)) > 400:
            errors.append("超长内容放到 Project:历史说明/<仓库>/<编号>，见 references/history.md")
    return errors


def merge(row, note):
    """按一条决定得到新行。row 是现有行或 None；返回 (新行, 动作, 提示列表)。"""
    number = split_pr(note["pr"])[1]
    add = [p.strip() for p in note.get("pages", [])]
    remove = {p.strip() for p in note.get("remove_pages", [])}
    if row is None:
        if not note.get("text") and not note.get("merge_into"):
            raise ValueError("%s 还没有注释，需要写 text" % note["pr"])
        pages = [p for p in dict.fromkeys(add) if p not in remove]
        return ([number, "done", note.get("labels", ""), note.get("importance", "routine"), ",".join(pages),
                 str(note.get("text", "")).strip(), note.get("merge_into", "")], "新增", [])
    new = (list(row) + [""] * len(FIELDS))[:len(FIELDS)]
    hints = []
    pages = [p.strip() for p in str(new[INDEX["pages"]] or "").split(",") if p.strip()]
    result = [p for p in dict.fromkeys(pages + add) if p not in remove]
    if result != pages:
        new[INDEX["pages"]] = ",".join(result)
    for key in ("text", "importance", "labels", "merge_into"):
        if key not in note:
            continue
        value = str(note[key]).strip()
        old = str(new[INDEX[key]] or "")
        if value == old:
            continue
        if note.get("update") or (key == "text" and not old):
            new[INDEX[key]] = value
        else:
            hints.append('已有 %s 未改（要改写加 "update": true）；现有值：%s' % (key, old or "（空）"))
    if new == (list(row) + [""] * len(FIELDS))[:len(FIELDS)]:
        return new, "无变化", hints
    return new, "修改", hints


def page_doc(text):
    if text:
        return json.loads(text)
    return {"description": {"zh": DESCRIPTION},
            "schema": {"fields": [{"name": n, "type": t, "title": {"en": n, "zh": z}} for n, t, z in FIELDS]},
            "data": []}


def rows_of(doc):
    return {row[0]: row for row in doc["data"]}


class Pages:
    """按需读取数据表页面，每页只读一次。"""

    def __init__(self):
        self.cache = {}

    def get(self, title):
        if title not in self.cache:
            self.cache[title] = _wiki().get_page(title)
        return self.cache[title]

    def pr_row(self, repo, number):
        text = self.get(pr_title(repo, number))["text"]
        if not text:
            return None
        doc = json.loads(text)
        names = [field["name"] for field in doc["schema"]["fields"]]
        row = rows_of(doc).get(number)
        return dict(zip(names, row)) if row else None

    def note_row(self, repo, number):
        text = self.get(notes_title(repo, number))["text"]
        return rows_of(json.loads(text)).get(number) if text else None


def show(names, pages):
    for name in names:
        repo, number = split_pr(name)
        pr = pages.pr_row(repo, number)
        if not pr:
            print("%s\tPR 表里没有" % name)
            continue
        print("%s\t版本 %s\t%s" % (name, pr.get("pack_version", ""), pr.get("title", "")))
        for key, label in (("origin", "回移自"), ("shipped_in", "随版本发布"), ("shipped_by", "经由 PR")):
            if pr.get(key):
                print("\t%s %s" % (label, pr[key]))
        row = pages.note_row(repo, number)
        if row:
            record = dict(zip([f[0] for f in FIELDS], row))
            print("\t现有注释：%s｜%s｜%s" % (record.get("importance", ""), record.get("pages", ""),
                                        record.get("text", "") or "并入 " + record.get("merge_into", "")))
        else:
            print("\t还没有注释")


def build(notes, pages):
    """返回 (错误列表, {页面标题: (原页面, 新文档)}, 逐条结果)。"""
    errors, docs, report, seen = [], {}, [], set()
    for note in notes:
        name = note.get("pr", "?")
        found = validate(note)
        if not found and name in seen:
            found = ["同一个 PR 在决定文件里出现了两次"]
        if found:
            errors += ["%s\t%s" % (name, message) for message in found]
            continue
        seen.add(name)
        repo, number = split_pr(name)
        pr = pages.pr_row(repo, number)
        if not pr:
            errors.append("%s\tPR 表里没有这个编号，检查仓库名与编号" % name)
            continue
        title = notes_title(repo, number)
        if title not in docs:
            page = pages.get(title)
            docs[title] = (page, page_doc(page["text"]))
        doc = docs[title][1]
        rows = rows_of(doc)
        old = rows.get(number)
        try:
            row, action, hints = merge(old, note)
        except ValueError as error:
            errors.append("%s\t%s" % (name, error))
            continue
        if action != "无变化":
            rows[number] = row
            doc["data"] = [rows[n] for n in sorted(rows)]
        report.append((name, pr.get("pack_version", ""), action, old, row, hints))
    changed = {}
    for title, (page, doc) in docs.items():
        if not page["text"] and not doc["data"]:
            continue
        if not page["text"] or json.loads(page["text"])["data"] != doc["data"]:
            changed[title] = (page, doc)
    return errors, changed, report


def print_report(report):
    for name, version, action, old, row, hints in report:
        print("%s\t版本 %s\t%s" % (name, version, action))
        if action == "新增":
            print("\t%s｜%s｜%s" % (row[INDEX["importance"]], row[INDEX["pages"]],
                                  row[INDEX["text"]] or "并入 " + row[INDEX["merge_into"]]))
        elif action == "修改":
            before = (list(old) + [""] * len(FIELDS))[:len(FIELDS)]
            for key in ("importance", "labels", "pages", "text", "merge_into"):
                if before[INDEX[key]] != row[INDEX[key]]:
                    print("\t%s：%s → %s" % (key, before[INDEX[key]] or "（空）", row[INDEX[key]] or "（空）"))
        for hint in hints:
            print("\t注意：%s" % hint)


def write(changed, backup_dir):
    """备份后逐页写入并回读；返回没写成或回读不一致的页面。"""
    wiki = _wiki()
    wiki.login(bot=True)
    os.makedirs(backup_dir, exist_ok=True)
    mismatched = []
    for title, (page, doc) in sorted(changed.items()):
        # MediaWiki 对同一账号的先后编辑不报冲突，只靠 baserevid 拦不住另一个进程刚写入的内容。
        if wiki.get_page(title)["revid"] != page["revid"]:
            print("%s\t读取之后被改过，没有写入；重新运行即可" % title)
            mismatched.append(title)
            continue
        if page["text"]:
            name = title.replace("Data:History/Notes/", "").replace("/", "_") + ".json"
            with open(os.path.join(backup_dir, name), "w", encoding="utf-8") as fh:
                fh.write(page["text"])
        text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        summary = "更新历史：写入 PR 注释"
        if page["text"]:
            # 别人在上面的检查之后才保存的，由 baserevid 拦下。
            wiki.edit(title, text, summary, bot=True, baserevid=page["revid"], basetimestamp=page["timestamp"])
        else:
            wiki.edit(title, text, summary, bot=True, createonly=True)
        saved = wiki.get_page(title)["text"]
        same = bool(saved) and json.loads(saved)["data"] == doc["data"]
        print("%s\t%s" % (title, "已写入，回读一致" if same else "回读不一致"))
        if not same:
            mismatched.append(title)
    return mismatched


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", nargs="?", help="决定文件")
    parser.add_argument("--write", action="store_true", help="写入线上；不加则只预览")
    parser.add_argument("--show", nargs="+", metavar="仓库#编号", help="查 PR 表与现有注释")
    args = parser.parse_args()
    if bool(args.file) == bool(args.show):
        parser.error("决定文件与 --show 二选一")
    pages = Pages()
    if args.show:
        show(args.show, pages)
        return
    with open(args.file, encoding="utf-8") as fh:
        decisions = json.load(fh)
    if set(decisions) - {"notes"}:
        parser.error('决定文件顶层只写 "notes"')
    errors, changed, report = build(decisions.get("notes", []), pages)
    print_report(report)
    if errors:
        print("有错误，没有写入任何内容：")
        for error in errors:
            print(error)
        sys.exit(1)
    print("共 %d 条，需要写入 %d 个分片" % (len(report), len(changed)))
    if not args.write:
        print("以上是预览；确认无误后加 --write")
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = os.path.join(os.path.dirname(os.path.abspath(args.file)), "备份-notes", stamp)
    if write(changed, backup_dir):
        sys.exit(1)


if __name__ == "__main__":
    main()
