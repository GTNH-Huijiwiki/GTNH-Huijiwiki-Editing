"""按决定文件新增或修改更新历史注释，默认只预览。

改动来源有两种：PR（Data:History/PR 与 Data:History/Notes）和没有对应 PR 的提交
（Data:History/Direct 与 Data:History/DirectNotes）。PR 一个编号一行说明。提交可以分多行：
不同页面的说法不同时各写一行，说法相同的页面写在同一行，同一提交各行的页面不重叠。

只依赖同目录的 wiki.py 与 history_lint.py（账号与 Authkey 的准备见 references/automation.md），
写入用机器人账号；提交的标题、作者、时间与改动规模用 gh 读取。做法见 references/history.md。

在仓库根目录运行：
  python skills/gtnh-wiki-editing/scripts/history_notes.py --show GT5-Unofficial#1234 GT5-Unofficial@0123abcdef …
  python skills/gtnh-wiki-editing/scripts/history_notes.py 决定文件           预览，不写任何内容
  python skills/gtnh-wiki-editing/scripts/history_notes.py 决定文件 --write   备份、写入并回读核对

决定文件（JSON，与 history_lint.py --decisions 通用）：
  {"notes": [
    {"pr": "GT5-Unofficial#1234", "text": "说明", "pages": ["页面名"], "importance": "notable"},
    {"pr": "GT5-Unofficial#1235", "pages": ["页面名"]},
    {"pr": "GT5-Unofficial#1236", "text": "改写后的说明", "update": true, "remove_pages": ["页面名"]},
    {"pr": "GT5-Unofficial#1237", "merge_into": "GT5-Unofficial#1234"},
    {"pr": "Applied-Energistics-2-NH#15", "port_of": "Applied-Energistics-2-Unofficial#1728", "text": "", "update": true},
    {"commit": "GT5-Unofficial@0123abcdef", "version": "1.0.7.0", "approx": true, "text": "说明", "pages": ["页面名"]}
  ]}

规则：
  还没有注释的 PR 或提交新增一行，必须有 text（并入别的来源时用 merge_into，可不写 text）。
  回移的说明写在原 PR 上。pr 和 merge_into 都填写原 PR 编号。
  移植（同一改动在另一个仓库重做）写 port_of 指向原改动：状态记为 port，并入目标记原改动，涉及页面清空。
  说明默认不写，版本页沿用原说明；只有移植后表现不同时写 text，已有的说明用 "text": "" 加 update 清掉。
  提交按页面找行：pages 与哪一行有交集就改哪一行；都没有交集时，说明与某行相同则并入该行，
  否则新增一行。提交只有一行时可以不写 pages。
  提交第一次写入时还要写 version（最早包含它的整合包版本）；版本由日期推出时写 "approx": true。
  已有注释的，pages 只追加，remove_pages 删除；说明、重要度、标签、并入目标、版本与现有值不同时，
  要写 "update": true 才会改，否则保持原样并在输出里提示。
  任何一条有错误，整个决定文件都不写入。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import history_lint  # noqa: E402

SHARD = 500
CELL_LIMIT = 400  # 数据表单个文本格的上限
ORG = "GTNewHorizons"
FIELDS = [("number", "number", "PR 编号"), ("status", "string", "状态"), ("labels", "string", "更新标签"),
          ("importance", "string", "重要度"), ("pages", "string", "涉及页面"), ("text", "string", "说明"),
          ("merge_into", "string", "合并到")]
DIRECT_NOTE_FIELDS = [("sha", "string", "提交")] + FIELDS[1:]
MORE_PAGES = ("pages_more", "string", "涉及页面（续）")
DIRECT_FIELDS = [("sha", "string", "提交"), ("title", "string", "提交标题"), ("author", "string", "作者"),
                 ("build", "string", "构建号"), ("pack_version", "string", "整合包版本"),
                 ("approx", "boolean", "版本由日期推出"), ("first_seen", "string", "首次出现的测试版"),
                 ("shipped_in", "string", "随版本发布"), ("merged_at", "string", "提交时间（UTC）"),
                 ("additions", "number", "增加行数"), ("deletions", "number", "删除行数"),
                 ("changed_files", "number", "改动文件数")]
INDEX = {name: i for i, (name, _type, _title) in enumerate(FIELDS)}
DIRECT_INDEX = {name: i for i, (name, _type, _title) in enumerate(DIRECT_FIELDS)}
DESCRIPTION = "PR 注释，由人和子代理填写"
DIRECT_NOTE_DESCRIPTION = "没有对应 PR 的提交的注释，由人和子代理填写"
DIRECT_DESCRIPTION = "没有对应 PR 的提交索引，只由脚本写入"
IMPORTANCE = ("routine", "notable", "headline")
KEYS = {"pr", "text", "pages", "remove_pages", "importance", "labels", "merge_into", "port_of", "update", "lint_ok"}
COMMIT_KEYS = (KEYS - {"pr", "port_of"}) | {"commit", "version", "approx", "author"}
PR_NAME = re.compile(r"^([^#@\s/]+)#(\d+)$")
COMMIT_NAME = re.compile(r"^([^#@\s/]+)@([0-9a-f]{7,40})$")
FULL_COMMIT_NAME = re.compile(r"^([^#@\s/]+)@([0-9a-f]{10})$")
PRE_RELEASE = re.compile(r"^(.+?)-(?:alpha|beta|rc|RC)-?\d+$")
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


def split_commit(name):
    match = COMMIT_NAME.match(str(name).strip())
    if not match:
        raise ValueError("提交要写成 仓库名@哈希（至少 7 位小写十六进制）：%r" % name)
    return match.group(1), match.group(2)


def name_of(note):
    return note.get("commit") or note.get("pr") or "?"


def notes_title(repo, number):
    return "Data:History/Notes/%s/%d.tabx" % (repo, number // SHARD)


def pr_title(repo, number):
    return "Data:History/PR/%s/%d.tabx" % (repo, number // SHARD)


def direct_title(repo, year):
    return "Data:History/Direct/%s/%s.tabx" % (repo, year)


def direct_notes_title(repo, year):
    return "Data:History/DirectNotes/%s/%s.tabx" % (repo, year)


def validate(note):
    """返回决定文件里一条的错误列表（不访问网络）。"""
    errors = []
    commit = "commit" in note
    unknown = sorted(set(note) - (COMMIT_KEYS if commit else KEYS))
    if unknown:
        errors.append("不认识的键：%s" % "、".join(unknown))
    try:
        if commit:
            split_commit(note["commit"])
        else:
            split_pr(note.get("pr", ""))
    except ValueError as error:
        errors.append(str(error))
    for key in ("pages", "remove_pages"):
        value = note.get(key, [])
        if not isinstance(value, list) or any(not isinstance(p, str) or "," in p or not p.strip() for p in value):
            errors.append("%s 要写成页面名的列表，一项一个名称" % key)
    if "importance" in note and note["importance"] not in IMPORTANCE:
        errors.append("importance 只能是 %s" % "、".join(IMPORTANCE))
    target = note.get("merge_into")
    if target and not (PR_NAME.match(target) or FULL_COMMIT_NAME.match(target)):
        errors.append("merge_into 要写成 仓库名#编号 或 仓库名@10 位哈希")
    port = note.get("port_of")
    if "port_of" in note:
        if not (PR_NAME.match(str(port)) or FULL_COMMIT_NAME.match(str(port))):
            errors.append("port_of 要写成 仓库名#编号 或 仓库名@10 位哈希")
        if target or note.get("pages"):
            errors.append("移植行不填 merge_into 与 pages，涉及页面写在原改动上")
    if "approx" in note and not isinstance(note["approx"], bool):
        errors.append("approx 只能是 true 或 false")
    text = note.get("text")
    if text is not None:
        if not str(text).strip() and not port:
            errors.append("text 不能是空字符串；不改说明就不写这个键")
        errors += [m for level, m in history_lint.lint_note(str(text), "", set(), NO_PAGES) if level == "错误"]
        if len(str(text)) > CELL_LIMIT:
            errors.append("超长内容放到 Project:历史说明/<仓库>/<编号>，见 references/history.md")
    return errors


def merge(row, note, ident=None):
    """按一条决定得到新行。row 是现有行或 None；返回 (新行, 动作, 提示列表)。"""
    name = name_of(note)
    if ident is None:
        ident = split_pr(name)[1]
    add = [p.strip() for p in note.get("pages", [])]
    remove = {p.strip() for p in note.get("remove_pages", [])}
    port = note.get("port_of")
    if row is None and port:
        return ([ident, "port", note.get("labels", ""), note.get("importance", "routine"), "",
                 str(note.get("text", "")).strip(), port], "新增", [])
    if row is None:
        if not note.get("text") and not note.get("merge_into"):
            raise ValueError("%s 还没有注释，需要写 text" % name)
        pages = [p for p in dict.fromkeys(add) if p not in remove]
        return ([ident, "done", note.get("labels", ""), note.get("importance", "routine"), ",".join(pages),
                 str(note.get("text", "")).strip(), note.get("merge_into", "")], "新增", [])
    new = (list(row) + [""] * len(FIELDS))[:len(FIELDS)]
    hints = []
    if port:
        if (new[INDEX["status"]], new[INDEX["merge_into"]]) != ("port", port):
            if not note.get("update"):
                raise ValueError('%s 已有注释，改记为移植要写 "update": true' % name)
            new[INDEX["status"]], new[INDEX["merge_into"]] = "port", port
        new[INDEX["pages"]] = ""
    elif new[INDEX["status"]] == "port" and (add or "merge_into" in note):
        raise ValueError("%s 是移植行，不填 pages 与 merge_into" % name)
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


def clean(value):
    """数据表的文本格不能换行、含制表符或首尾空格，长度不超过上限。"""
    return " ".join(str(value or "").split())[:CELL_LIMIT].strip()


def split_version(version):
    """测试版与 PR 表一样记两列：(正式版号, 首次出现的测试版)。"""
    match = PRE_RELEASE.match(version)
    return (match.group(1), version) if match else (version, "")


def index_row(row, facts, note):
    """提交索引表的一行。row 是现有行或 None；返回 (新行, 提示列表)。"""
    if row is None:
        if not note.get("version"):
            raise ValueError("%s 第一次写入，需要写 version" % name_of(note))
        release, first_seen = split_version(note["version"])
        values = {"sha": facts["sha"], "title": clean(facts["title"]),
                  "author": note.get("author", facts["author"]), "build": "", "pack_version": release,
                  "approx": note.get("approx", False), "first_seen": first_seen, "shipped_in": "",
                  "merged_at": facts["merged_at"], "additions": facts["additions"],
                  "deletions": facts["deletions"], "changed_files": facts["changed_files"]}
        return [values[name] for name, _type, _title in DIRECT_FIELDS], []
    new, hints = list(row), []
    wanted = {}
    if "version" in note:
        wanted.update(zip(("pack_version", "first_seen"), split_version(note["version"])))
    wanted.update((key, note[key]) for key in ("approx", "author") if key in note)
    for column, value in wanted.items():
        old = new[DIRECT_INDEX[column]]
        if value == old:
            continue
        if note.get("update"):
            new[DIRECT_INDEX[column]] = value
        else:
            hints.append('已有 %s 未改（要改写加 "update": true）；现有值：%s' % (column, old or "（空）"))
    return new, hints


def page_doc(text, fields=FIELDS, description=DESCRIPTION):
    if text:
        return json.loads(text)
    return {"description": {"zh": description},
            "schema": {"fields": [{"name": n, "type": t, "title": {"en": n, "zh": z}} for n, t, z in fields]},
            "data": []}


def unpack(doc):
    """取出各行；续列 pages_more 并回 pages。"""
    names = [field["name"] for field in doc["schema"]["fields"]]
    rows = []
    for row in doc["data"]:
        row = list(row)
        if MORE_PAGES[0] in names:
            more = row.pop(names.index(MORE_PAGES[0]))
            if more:
                at = names.index("pages")
                row[at] = ",".join(p for p in (row[at], more) if p)
        rows.append(row)
    return rows


def rows_of(doc):
    """按第一列索引各行，用于一个来源一行的表。"""
    return {row[0]: row for row in unpack(doc)}


def page_list(value):
    return [p.strip() for p in str(value or "").split(",") if p.strip()]


def find_commit_row(rows, sha, note):
    """在提交说明表的行里找决定要改的那一行；返回行或 None（新增）。"""
    own = [row for row in rows if row[0] == sha]
    wanted = {p.strip() for p in note.get("pages", []) + note.get("remove_pages", [])}
    if not wanted:
        if len(own) > 1:
            raise ValueError("%s 有多行注释，写明 pages 指出改哪一行" % name_of(note))
        return own[0] if own else None
    hit = [row for row in own if wanted & set(page_list(row[INDEX["pages"]]))]
    if len(hit) > 1:
        raise ValueError("%s 的 pages 同时落在多行上，按行分开写" % name_of(note))
    if hit:
        return hit[0]
    text = str(note.get("text", "")).strip()
    return next((row for row in own if text and row[INDEX["text"]] == text), None)


def split_pages(value):
    """页面清单超过一格时分到 pages 与 pages_more。"""
    names = [p for p in str(value or "").split(",") if p]
    first = []
    while names and len(",".join(first + names[:1])) <= CELL_LIMIT:
        first.append(names.pop(0))
    rest = ",".join(names)
    if len(rest) > CELL_LIMIT:
        raise ValueError("涉及页面超过两格的容量：%s…" % str(value)[:60])
    return ",".join(first), rest


def pack(doc, rows, order=None):
    """把各行写回数据表（默认按第一列排序）；需要续列时在表尾补上。"""
    fields = [field for field in doc["schema"]["fields"] if field["name"] != MORE_PAGES[0]]
    names = [field["name"] for field in fields]
    data = [list(row) for row in sorted(rows, key=order or (lambda row: row[0]))]
    if "pages" in names:
        at = names.index("pages")
        parts = [split_pages(row[at]) for row in data]
        had_more = len(fields) != len(doc["schema"]["fields"])
        if had_more or any(rest for _first, rest in parts):
            name, kind, title = MORE_PAGES
            fields = fields + [{"name": name, "type": kind, "title": {"en": name, "zh": title}}]
            for row, (first, rest) in zip(data, parts):
                row[at] = first
                row.append(rest)
    doc["schema"]["fields"] = fields
    doc["data"] = data
    return doc


class Pages:
    """按需读取数据表页面与提交信息，每项只读一次。"""

    def __init__(self):
        self.cache = {}
        self.commits = {}
        self.version_names = None
        self.pr_shards = {}
        self.repo_backports = {}

    def get(self, title):
        if title not in self.cache:
            self.cache[title] = _wiki().get_page(title)
        return self.cache[title]

    def pr_rows(self, title):
        if title not in self.pr_shards:
            text = self.get(title)["text"]
            doc = json.loads(text) if text else {"schema": {"fields": []}, "data": []}
            names = [field["name"] for field in doc["schema"]["fields"]]
            self.pr_shards[title] = {row[0]: dict(zip(names, row)) for row in doc["data"]}
        return self.pr_shards[title]

    def pr_row(self, repo, number):
        return self.pr_rows(pr_title(repo, number)).get(number)

    def backports(self, repo, number):
        """PR 索引没有原 PR 行时，检查同仓库是否有回移记录。"""
        if repo not in self.repo_backports:
            prefix = "History/PR/%s/" % repo
            by_origin = {}
            for title in history_lint.list_pages(apnamespace=history_lint.data_namespace(), apprefix=prefix):
                for row in self.pr_rows(title).values():
                    origin = int(row.get("origin") or 0)
                    if origin > 0:
                        by_origin.setdefault(origin, []).append(row)
            self.repo_backports[repo] = by_origin
        return self.repo_backports[repo].get(number, [])

    def rows(self, title, ident):
        text = self.get(title)["text"]
        return [row for row in unpack(json.loads(text)) if row[0] == ident] if text else []

    def versions(self):
        if self.version_names is None:
            doc = json.loads(self.get("Data:Version.tab")["text"])
            at = [field["name"] for field in doc["schema"]["fields"]].index("版本")
            self.version_names = {row[at] for row in doc["data"]}
        return self.version_names

    def commit_facts(self, repo, sha):
        """从 GitHub 读提交；仓库里没有这个提交时返回 None。"""
        if (repo, sha) not in self.commits:
            done = subprocess.run(["gh", "api", "repos/%s/%s/commits/%s" % (ORG, repo, sha)],
                                  capture_output=True, encoding="utf-8")
            if done.returncode:
                if "HTTP 404" not in done.stderr and "HTTP 422" not in done.stderr:
                    raise SystemExit("读取提交失败：%s" % done.stderr.strip()[:300])
                self.commits[repo, sha] = None
            else:
                data = json.loads(done.stdout)
                files = data.get("files", [])
                self.commits[repo, sha] = {
                    "sha": data["sha"][:10],
                    "title": data["commit"]["message"].split("\n")[0],
                    "author": (data.get("author") or {}).get("login", ""),
                    "merged_at": data["commit"]["committer"]["date"],
                    "additions": data["stats"]["additions"],
                    "deletions": data["stats"]["deletions"],
                    # 接口一次最多列 300 个文件，达到上限时数目不可靠
                    "changed_files": len(files) if len(files) < 300 else None,
                }
        return self.commits[repo, sha]


def show(names, pages):
    for name in names:
        if "@" in name:
            repo, sha = split_commit(name)
            facts = pages.commit_facts(repo, sha)
            if not facts:
                print("%s\t仓库里查不到这个提交" % name)
                continue
            year = facts["merged_at"][:4]
            index = pages.rows(direct_title(repo, year), facts["sha"])
            version = ((index[0][DIRECT_INDEX["first_seen"]] or index[0][DIRECT_INDEX["pack_version"]])
                       if index else "（还没有写入索引）")
            print("%s@%s\t版本 %s\t%s %s" % (repo, facts["sha"], version, facts["merged_at"][:10], facts["title"]))
            found = pages.rows(direct_notes_title(repo, year), facts["sha"])
        else:
            repo, number = split_pr(name)
            pr = pages.pr_row(repo, number)
            if not pr:
                backports = pages.backports(repo, number)
                if not backports:
                    print("%s\tPR 表里没有" % name)
                    continue
                print("%s\t原 PR 未列入索引，回移记录：%s" % (
                    name, "、".join("#%s（%s）" % (row["number"], row.get("pack_version", "")) for row in backports)))
            else:
                print("%s\t版本 %s\t%s" % (name, pr.get("pack_version", ""), pr.get("title", "")))
                origin = int(pr.get("origin") or 0)
                if origin:
                    print("\t说明写在原 PR %s#%d" % (repo, origin))
                    number = origin
                for key, label in (("shipped_in", "随版本发布"), ("shipped_by", "经由 PR")):
                    if pr.get(key):
                        print("\t%s %s" % (label, pr[key]))
            found = pages.rows(notes_title(repo, number), number)
        for row in found:
            record = dict(zip([f[0] for f in FIELDS], row))
            link = ("移植自 " if record.get("status") == "port" else "并入 ") + (record.get("merge_into") or "")
            print("\t现有注释：%s｜%s｜%s" % (record.get("importance", ""), record.get("pages", ""),
                                        record.get("text", "") or link))
        if not found:
            print("\t还没有注释")


def build(notes, pages):
    """返回 (错误列表, {页面标题: (原页面, 新文档)}, 逐条结果)。"""
    errors, docs, report, seen, claimed = [], {}, [], set(), {}

    def load(title, fields=FIELDS, description=DESCRIPTION, order=None):
        if title not in docs:
            page = pages.get(title)
            doc = page_doc(page["text"], fields, description)
            docs[title] = {"page": page, "doc": doc, "rows": unpack(doc), "dirty": False, "order": order}
        return docs[title]

    for note in notes:
        name = name_of(note)
        found = validate(note)
        if found:
            errors += ["%s\t%s" % (name, message) for message in found]
            continue
        facts = None
        if "commit" in note:
            repo, sha = split_commit(note["commit"])
            facts = pages.commit_facts(repo, sha)
            if not facts:
                errors.append("%s\t仓库里查不到这个提交" % name)
                continue
            ident, name = facts["sha"], "%s@%s" % (repo, facts["sha"])
        else:
            repo, ident = split_pr(note["pr"])
        if facts:
            wanted = {p.strip() for p in note.get("pages", [])}
            if claimed.setdefault(name, set()) & wanted or (not wanted and name in seen):
                errors.append("%s\t决定文件里同一提交的几条页面重叠" % name)
                continue
            claimed[name] |= wanted
        elif name in seen:
            errors.append("%s\t同一个 PR 在决定文件里出现了两次，一个 PR 只写一行" % name)
            continue
        seen.add(name)
        try:
            target = note.get("merge_into") or note.get("port_of")
            if target and PR_NAME.fullmatch(target):
                target_repo, target_number = split_pr(target)
                target_pr = pages.pr_row(target_repo, target_number)
                target_origin = int((target_pr or {}).get("origin") or 0)
                if target_origin:
                    raise ValueError("并入目标 %s 是回移 PR，请指向原 PR %s#%d" %
                                     (target, target_repo, target_origin))
            if facts:
                if "version" in note and note["version"] not in pages.versions():
                    raise ValueError("版本表里没有版本 %s" % note["version"])
                year = facts["merged_at"][:4]
                index = load(direct_title(repo, year), DIRECT_FIELDS, DIRECT_DESCRIPTION,
                             lambda row: (row[DIRECT_INDEX["merged_at"]], row[0]))
                table = load(direct_notes_title(repo, year), DIRECT_NOTE_FIELDS, DIRECT_NOTE_DESCRIPTION,
                             lambda row: (row[0], row[INDEX["pages"]]))
                old = find_commit_row(table["rows"], ident, note)
                row, action, hints = merge(old, note, ident)
                before = next((r for r in index["rows"] if r[0] == ident), None)
                entry, more_hints = index_row(before, facts, note)
                hints = hints + more_hints
                version = entry[DIRECT_INDEX["first_seen"]] or entry[DIRECT_INDEX["pack_version"]]
                if entry != before:
                    index["rows"] = [r for r in index["rows"] if r[0] != ident] + [entry]
                    index["dirty"] = True
                    if before and action == "无变化":
                        action = "修改索引"
            else:
                pr = pages.pr_row(repo, ident)
                origin = int((pr or {}).get("origin") or 0)
                if origin:
                    raise ValueError("这是回移 PR，请将说明写到原 PR %s#%d" % (repo, origin))
                backports = pages.backports(repo, ident) if not pr else []
                if not pr and not backports:
                    raise ValueError("PR 表里没有这个编号，检查仓库名与编号")
                version = (pr or {}).get("pack_version", "")
                if backports:
                    version = "、".join(sorted({row["pack_version"] for row in backports if row.get("pack_version")}))
                table = load(notes_title(repo, ident))
                old = next((r for r in table["rows"] if r[0] == ident), None)
                row, action, hints = merge(old, note, ident)
            split_pages(row[INDEX["pages"]])
        except ValueError as error:
            errors.append("%s\t%s" % (name, error))
            continue
        if row != old:
            table["rows"] = [r for r in table["rows"] if r is not old] + [row]
            table["dirty"] = True
        report.append((name, version, action, old, row, hints))
    # 移植行不写说明时靠原改动的说明显示，原改动必须已有注释（可以写在同一个决定文件里）
    for name, _version, _action, _old, row, _hints in report:
        if row[INDEX["status"]] != "port" or row[INDEX["text"]]:
            continue
        match = PR_NAME.match(row[INDEX["merge_into"]])
        if not match:
            continue
        repo, number = match.group(1), int(match.group(2))
        source = next((r for r in load(notes_title(repo, number))["rows"] if r[0] == number), None)
        if not source or source[INDEX["status"]] != "done" or not source[INDEX["text"]]:
            errors.append("%s\t原改动 %s 还没有说明，先给它写注释" % (name, row[INDEX["merge_into"]]))
    changed = {}
    for title, state in docs.items():
        if not state["dirty"]:
            continue
        doc = pack(state["doc"], state["rows"], state["order"])
        page = state["page"]
        if not page["text"] or json.loads(page["text"])["data"] != doc["data"]:
            changed[title] = (page, doc)
    return errors, changed, report


def print_report(report):
    for name, version, action, old, row, hints in report:
        print("%s\t版本 %s\t%s" % (name, version, action))
        if action == "新增":
            link = ("移植自 " if row[INDEX["status"]] == "port" else "并入 ") + row[INDEX["merge_into"]]
            print("\t%s｜%s｜%s" % (row[INDEX["importance"]], row[INDEX["pages"]], row[INDEX["text"]] or link))
        elif action == "修改":
            before = (list(old) + [""] * len(FIELDS))[:len(FIELDS)]
            for key in ("status", "importance", "labels", "pages", "text", "merge_into"):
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
            name = title.replace("Data:History/", "").replace("/", "_") + ".json"
            with open(os.path.join(backup_dir, name), "w", encoding="utf-8") as fh:
                fh.write(page["text"])
        text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        summary = "更新历史：写入注释"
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
    parser.add_argument("--show", nargs="+", metavar="来源", help="查索引表与现有注释：仓库#编号 或 仓库@哈希")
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
    print("共 %d 条，需要写入 %d 个数据页" % (len(report), len(changed)))
    if not args.write:
        print("以上是预览；确认无误后加 --write")
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = os.path.join(os.path.dirname(os.path.abspath(args.file)), "备份-notes", stamp)
    if write(changed, backup_dir):
        sys.exit(1)


if __name__ == "__main__":
    main()
