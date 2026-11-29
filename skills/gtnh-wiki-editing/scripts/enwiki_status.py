#!/usr/bin/env python3
"""英文维基同步状态表（Project:!同步英文维基）的审计与维护。用法与约定见 references/enwiki-sync.md。

在仓库根目录运行：

    python skills/gtnh-wiki-editing/scripts/enwiki_status.py check
        拿线上状态表和英文镜像比对。先用 wiki.py pull --en --all 更新镜像。
    python skills/gtnh-wiki-editing/scripts/enwiki_status.py set "英文标题" --status 已核对 \\
        --en-rev 25012 --zh 实用工具=1317923
    python skills/gtnh-wiki-editing/scripts/enwiki_status.py apply 清单.json

set 与 apply 只改本地的状态表文件：先 wiki.py pull，改完 wiki.py preview、push。
修订号一律由调用者给出，写实际读过的版本；脚本不替你取最新值，没点名的中文页原样保留。
"""

import argparse
import collections
import datetime
import html
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wiki  # noqa: E402

TITLE = "Project:!同步英文维基"
EN_INDEX = "https://wiki.gtnewhorizons.com/w/index.php"
ZH_INDEX = "https://gtnh.huijiwiki.com/index.php"
STATUSES = ("已核对", "部分核对", "待核对", "不搬")
RELATIONS = ("明确来源", "事实来源", "显著差异", "不存在")
NO_PAGE = "尚无对应正文"
_ROW = re.compile(r'<tr id="sync-[^"]*">.*?</tr>', re.S)
_CELL = re.compile(r"<td[^>]*>.*?</td>", re.S)
_FIRST = re.compile(r"\[(https://wiki\.gtnewhorizons\.com/\S+) ([^\n]*?)\]<br>修订 (\d+)")


def _inner(cell):
    return re.sub(r"^<td[^>]*>|</td>$", "", cell).strip()


def _cell(text):
    return f"<td> {text} </td>"


def parse_rows(text):
    """返回 {英文标题: 行信息}。按首列的英文标题认行，不依赖行 id（旧行有二次转义的 id）。"""
    rows = {}
    for match in _ROW.finditer(text):
        cells = _CELL.findall(match.group(0))
        first = _FIRST.search(_inner(cells[0])) if len(cells) == 6 else None
        if not first:
            raise ValueError(f"状态表有无法解析的行：{match.group(0)[:120]}")
        title = html.unescape(first.group(2))
        if title in rows:
            raise ValueError(f"状态表里有两行都是 {title}")
        length = _inner(cells[1])
        rows[title] = {"row": match.group(0), "cells": cells, "en_rev": int(first.group(3)),
                       "length": int(length) if length.isdigit() else 0,
                       "relation": _inner(cells[4]), "status": _inner(cells[5])}
    return rows


def status_kind(status):
    for name in ("部分核对", "不搬"):
        if status.startswith(name):
            return name
    return "已核对" if status.startswith(("已核对", "已合并核对")) else "待核对"


def check(text, records):
    """比对状态表与英文镜像记录。

    返回 changed（英文在记录修订之后改过的行）、partial（只核对过一部分的行）、
    missing（表里没有的英文正文）、moved（镜像里已删除、改名或成了重定向的行）。
    """
    rows = parse_rows(text)
    changed, moved = [], []
    for title, row in rows.items():
        record = records.get(title)
        if not record or record.get("gone") or record.get("redirect"):
            moved.append(title)
        elif record["revid"] != row["en_rev"]:
            changed.append({"title": title, "from": row["en_rev"], "to": record["revid"],
                            "relation": row["relation"], "status": status_kind(row["status"])})
    partial = [t for t, r in rows.items() if status_kind(r["status"]) == "部分核对"]
    missing = sorted(t for t, r in records.items()
                     if r.get("ns") == 0 and not r.get("redirect") and not r.get("gone") and t not in rows)
    return {"changed": changed, "partial": partial, "missing": missing, "moved": moved}


def _zh_link(page, revid):
    url = f"{ZH_INDEX}?title={urllib.parse.quote(page)}&oldid={revid}"
    return f"[[{page}]]（[{url} {revid}]）"


def _set_zh(cell_text, page, revid):
    """写入一个中文页的修订号。revid 为 None 时只列出页面，不记修订（没核对过）。"""
    pattern = re.compile(r"\[\[" + re.escape(page) + r"(?:\|[^\]]*)?\]\](?:（\[https?://\S+ \d+\]）)?")
    found = pattern.search(cell_text)
    if found and revid is None:
        return cell_text
    new = f"[[{page}]]" if revid is None else _zh_link(page, revid)
    if found:
        return cell_text[:found.start()] + new + cell_text[found.end():]
    return new if cell_text in ("", NO_PAGE) else f"{cell_text}、{new}"


def _linked_pages(cell_text):
    return [m.split("|")[0] for m in re.findall(r"\[\[([^\]]+)\]\]", cell_text)]


def _revisions(value, name):
    result = {}
    for page, revid in (value or {}).items():
        if not isinstance(revid, int) or revid <= 0:
            raise ValueError(f"{name} 里的 {page} 要写读过的修订号")
        result[page] = revid
    return result


def _validate(entry):
    status = entry.get("status")
    if status not in STATUSES:
        raise ValueError(f"status 要在 {'、'.join(STATUSES)} 中选")
    if status != "已核对" and not entry.get("note"):
        raise ValueError(f"“{status}”必须写 note：核对到什么范围、还缺什么，或为什么不搬")
    if status == "已核对" and not entry.get("zh"):
        raise ValueError("“已核对”必须用 zh 列出实际核对过的中文页和修订号；只看了一部分用“部分核对”")
    if status != "待核对" and not entry.get("en_rev"):
        raise ValueError("要用 en_rev 写实际读过的英文修订号")
    relation = entry.get("relation")
    if relation and relation not in RELATIONS:
        raise ValueError(f"relation 要在 {'、'.join(RELATIONS)} 中选")


def _status_text(entry, pages, date):
    status, note = entry["status"], entry.get("note", "")
    if status == "已核对":
        text = f"已核对（{date}）{note}"
    elif status == "待核对":
        text = f"待核对：{note}"
    else:
        text = f"{status}（{date}）：{note}"
    reviewed = list(entry.get("zh") or {})
    if status in ("已核对", "部分核对") and reviewed and set(pages) - set(reviewed):
        if not text.endswith(("。", "）")):
            text += "。"
        text += f"本次核对的中文页：{'、'.join(reviewed)}；其余页面的修订号不是本次核对的。"
    return text


def rename_row(row, old, new):
    """英文页改名：只换首列的标题与链接和行 id，核对过的修订号与状态不变。返回改过的行信息。"""
    cells = list(row["cells"])
    page = urllib.parse.quote(new.replace(" ", "_"), safe="")
    cells[0] = _FIRST.sub(lambda m: f"[{EN_INDEX}?title={page}&oldid={m.group(3)} {new}]<br>修订 {m.group(3)}",
                          cells[0], count=1)
    anchor = html.escape(new.replace(" ", "_"), quote=True)
    result = re.sub(r'<tr id="sync-[^"]*">', lambda m: f'<tr id="sync-{anchor}">', row["row"], count=1)
    result = result.replace(row["cells"][0], cells[0], 1)
    return dict(row, row=result, cells=cells)


def update_row(row, entry, date):
    """按 entry 改一行，返回新行。row 是 parse_rows 给出的行信息。

    entry：status、en_rev、note、relation；zh={页面: 本次核对过的修订号}；
    restore={页面: 修订号} 只订正修订号，不算本次核对；related=[页面] 只列出对应页，不记修订。

    不带 status 时只做订正：restore 改中文页修订号，状态文字和英文修订号原样保留。
    """
    if entry.get("status"):
        _validate(entry)
    elif any(entry.get(k) for k in ("zh", "en_rev", "note", "relation", "related")):
        raise ValueError("不带 status 时只能 restore 或 rename")
    elif not (entry.get("restore") or entry.get("rename")):
        raise ValueError("没有要改的内容")
    first, length, kind, zh_cell, relation, status = row["cells"]
    en_rev = entry.get("en_rev")
    if en_rev and en_rev != row["en_rev"]:
        first = first.replace(f"oldid={row['en_rev']} ", f"oldid={en_rev} ", 1)
        first = first.replace(f"修订 {row['en_rev']}", f"修订 {en_rev}", 1)
    old_zh = zh_text = _inner(zh_cell)
    for name in ("zh", "restore"):
        for page, revid in _revisions(entry.get(name), name).items():
            zh_text = _set_zh(zh_text, page, revid)
    for page in entry.get("related") or []:
        zh_text = _set_zh(zh_text, page, None)
    if zh_text != old_zh:
        zh_cell = _cell(zh_text)
    if entry.get("relation"):
        relation = _cell(entry["relation"])
    if entry.get("status"):
        status = _cell(_status_text(entry, _linked_pages(zh_text), date))
    result = row["row"]
    for old, new in zip(row["cells"], (first, length, kind, zh_cell, relation, status)):
        if old != new:
            result = result.replace(old, new, 1)
    return result


def new_row(title, entry, date):
    """给表里还没有的英文正文建一行。entry["add"] = {"length": 字符数, "kind": 类型}。"""
    _validate(entry)
    if not entry.get("en_rev") or not entry.get("relation"):
        raise ValueError("新行要写 en_rev 和 relation")
    info = entry["add"]
    anchor = html.escape(title.replace(" ", "_"), quote=True)
    page = urllib.parse.quote(title.replace(" ", "_"), safe="")
    zh_text = NO_PAGE
    for name, revid in _revisions(entry.get("zh"), "zh").items():
        zh_text = _set_zh(zh_text, name, revid)
    for name in entry.get("related") or []:
        zh_text = _set_zh(zh_text, name, None)
    cells = [f"[{EN_INDEX}?title={page}&oldid={entry['en_rev']} {title}]<br>修订 {entry['en_rev']}",
             str(info["length"]), info["kind"], zh_text, entry["relation"],
             _status_text(entry, _linked_pages(zh_text), date)]
    return f'<tr id="sync-{anchor}">\n' + "\n".join(map(_cell, cells)) + "\n</tr>"


def _update_summary(text, date):
    """加行后重算表头的页数，并更新维护日期。"""
    relations = [r["relation"] for r in parse_rows(text).values()]
    count = collections.Counter("显著差异" if "显著差异" in r else r for r in relations)
    text = re.sub(r"覆盖\d+篇GTNH英文正文", f"覆盖{len(relations)}篇GTNH英文正文", text)
    text = re.sub(r"来源关系为\d+篇明确来源、\d+篇事实来源、\d+篇显著差异、\d+篇未找到对应正文",
                  f"来源关系为{count['明确来源']}篇明确来源、{count['事实来源']}篇事实来源、"
                  f"{count['显著差异']}篇显著差异、{count['不存在']}篇未找到对应正文", text)
    year, month, day = (int(x) for x in date.split("-"))
    return re.sub(r"状态维护日期：\d+年\d+月\d+日", f"状态维护日期：{year}年{month}月{day}日", text)


def apply_entries(text, entries, date):
    """依次应用多条改动，返回 (新文本, 改动或新增的英文标题)。没点名的行保证不变。"""
    titles = [e["title"] for e in entries]
    if len(set(titles)) != len(titles):
        raise ValueError("同一个英文标题出现了两次")
    before = parse_rows(text)
    for entry in entries:
        title, rows = entry["title"], parse_rows(text)
        if "add" in entry:
            if title in rows:
                raise ValueError(f"表里已经有 {title}")
            added = new_row(title, entry, entry.get("date") or date)
            # 表按字符数倒序排列
            smaller = next((r for r in rows.values() if r["length"] < entry["add"]["length"]), None)
            if smaller:
                text = text.replace(smaller["row"], added + "\n" + smaller["row"], 1)
            else:
                end = list(rows.values())[-1]["row"]
                text = text.replace(end, end + "\n" + added, 1)
        else:
            if title not in rows:
                raise ValueError(f"表里没有 {title}；新页面要带 add")
            current = rows[title]
            if entry.get("rename"):
                if entry["rename"] in rows:
                    raise ValueError(f"表里已经有 {entry['rename']}")
                current = rename_row(current, title, entry["rename"])
            changed = current["row"]
            if entry.get("status") or entry.get("restore") or not entry.get("rename"):
                changed = update_row(current, entry, entry.get("date") or date)
            text = text.replace(rows[title]["row"], changed, 1)
    after = parse_rows(text)
    titles = [e.get("rename") or e["title"] for e in entries]
    named = {e["title"] for e in entries}
    untouched = [t for t in before if t not in named and before[t]["row"] != after[t]["row"]]
    if untouched:
        raise RuntimeError(f"有没点名的行被改了：{untouched[:5]}")
    return _update_summary(text, date), titles


def _print_report(report):
    print(f"英文改过、状态表还停在旧修订的行：{len(report['changed'])}")
    groups = collections.defaultdict(list)
    for item in report["changed"]:
        groups[(item["relation"], item["status"])].append(item)
    for (relation, status), items in sorted(groups.items()):
        print(f"  [{relation} / {status}] {len(items)}")
        for item in items:
            print(f"    {item['title']}  {item['from']} → {item['to']}")
    for key, label in (("partial", "只核对过一部分的行"), ("missing", "状态表里没有的英文正文"),
                       ("moved", "英文已删除、改名或改为重定向的行")):
        print(f"{label}：{len(report[key])}")
        for title in report[key]:
            print(f"    {title}")


def _pairs(values, flag):
    result = {}
    for value in values or []:
        page, sep, revid = value.rpartition("=")
        if not sep or not revid.isdigit():
            raise SystemExit(f"{flag} 要写成 页面=修订号：{value}")
        result[page] = int(revid)
    return result


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="英文维基同步状态表的审计与维护")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="比对线上状态表与英文镜像")
    p.add_argument("--json", help="把结果另存为 JSON")
    p = sub.add_parser("set", help="改本地状态表中的一行")
    p.add_argument("title", help="英文标题")
    p.add_argument("--status", choices=STATUSES, help="不给时只能 --restore 或 --rename")
    p.add_argument("--rename", help="英文页改名后的新标题")
    p.add_argument("--en-rev", type=int, help="实际读过的英文修订号")
    p.add_argument("--note", help="核对范围、遗留内容或不搬的原因")
    p.add_argument("--relation", choices=RELATIONS)
    p.add_argument("--zh", action="append", help="本次核对过的中文页，页面=修订号，可重复")
    p.add_argument("--restore", action="append", help="只订正修订号，页面=修订号，可重复")
    p.add_argument("--related", action="append", help="只列出对应页、不记修订，可重复")
    p.add_argument("--add-kind", help="表里没有这一行时新建，值是“类型/标签”列，例如 描述类")
    p.add_argument("--add-length", type=int, help="新建行的英文 wikitext 字符数")
    p = sub.add_parser("apply", help="按 JSON 清单批量改本地状态表")
    p.add_argument("spec", help="JSON 数组。每项有 title，其余字段见 update_row；另可带 rename、add、date")
    for name in ("set", "apply"):
        sub.choices[name].add_argument("--date", default=datetime.date.today().isoformat())
    args = parser.parse_args(argv)

    if args.command == "check":
        records = wiki._load_revisions(wiki.EN_DIR)
        if not records:
            raise SystemExit("没有英文镜像记录，先运行 python wiki.py pull --en --all")
        report = check(wiki.get_page(TITLE)["text"], records)
        _print_report(report)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=1)
        return

    if args.command == "set":
        entry = {"title": args.title, "status": args.status, "en_rev": args.en_rev, "note": args.note,
                 "relation": args.relation, "zh": _pairs(args.zh, "--zh"),
                 "restore": _pairs(args.restore, "--restore"), "related": args.related, "rename": args.rename}
        if args.add_kind:
            if args.add_length is None:
                raise SystemExit("新建行要同时给 --add-length")
            entry["add"] = {"kind": args.add_kind, "length": args.add_length}
        entries = [entry]
    else:
        with open(args.spec, encoding="utf-8") as f:
            entries = json.load(f)

    path = wiki.title_to_path(TITLE)
    if not os.path.exists(path):
        raise SystemExit(f"先运行 python wiki.py pull \"{TITLE}\"")
    raw = wiki._read(path)
    newline = "\r\n" if "\r\n" in raw else "\n"
    text, titles = apply_entries(raw.replace("\r\n", "\n"), entries, args.date)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace("\n", newline))
    rows = parse_rows(text)
    for title in titles:
        zh = re.sub(r"（\[https?://\S+ (\d+)\]）", r"（\1）", _inner(rows[title]["cells"][3]))
        print(f"{title}  {rows[title]['en_rev']} | {zh} | {rows[title]['status']}")
    print(f"改了 {len(titles)} 行，其余行未变。接下来 wiki.py preview、push。")


if __name__ == "__main__":
    main()
