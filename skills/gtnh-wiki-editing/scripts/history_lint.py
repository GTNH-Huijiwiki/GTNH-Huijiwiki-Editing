"""检查更新历史注释（Data:History/Notes）的说明、链接与涉及页面，写完注释后自检用。

只依赖同目录的 wiki.py（账号与 Authkey 的准备见 references/automation.md）。规范全文见维基页面
https://gtnh.huijiwiki.com/wiki/Project:历史重构 的“注释写作规范”一节。

在仓库根目录运行：
  python skills/gtnh-wiki-editing/scripts/history_lint.py --online                 检查线上全部 Notes
  python skills/gtnh-wiki-editing/scripts/history_lint.py --online --repo 仓库名    只查一个仓库
  python skills/gtnh-wiki-editing/scripts/history_lint.py --decisions 决定文件       检查迁移决定文件里的说明与页面
  加 --refresh 重新下载页面名清单（缓存在 logs/history-lint/，建了新页面后需要）；
  加 --icons 另外渲染每个 {{Item}}，找出显示不出图标的（会逐批请求维基，较慢）。

检查项：
  错误  含 Markdown、版本号、破折号或直角引号；单元格超过 400 字符或含换行；{{Item}} 显示不出图标（仅 --icons）
        线上回移注释行带有说明字段或状态不是 skip；移植行（状态 port）缺 merge_into 或填了涉及页面
  警告  涉及页面里的名称现在没有对应页面（可能是红链物品，也可能写错）；说明里出现了本站页面名或系列名，
        却没有用 {{Item}} 或 [[链接]] 包住；同一词重复套 Item；说明里套了 {{Item}} 却没有列入涉及页面；
        说明里是系列的某一档却没有写总称；出现禁用的口语词、AI 腔与防御性写法
清单来源：主命名空间全部页面名与重定向、Data:单方块机器.tabx 的系列与档位名。
警告要逐条处理：确实该链的补上；确实不该链的，把词写进决定文件里那条注释的 lint_ok 列表，
泛称写进 history_lint_stoplist.txt。
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HERE = os.path.dirname(os.path.abspath(__file__))
STOPLIST = os.path.join(HERE, "history_lint_stoplist.txt")
CACHE = os.path.join(os.getcwd(), "logs", "history-lint", "dict.json")
BANNED = ["怎么", "什么", "怎样", "一下", "其实", "喂饱", "塞进", "打进", "搞定", "咱", "挺好", "很多人"]
# AI 腔与防御性写法，见 references/style.md 的“语体”
BANNED_AI = ["口径", "兜底", "闭环", "收口", "收束", "落盘", "稳稳接住", "不能仅凭", "不代表", "不能说明",
             "不意味着"]
ACCOUNTING = re.compile(r"账(?![号户])")
VERSION_NUMBER = re.compile(r"(?<![\w.#])\d+\.\d+(?:\.\d+)+(?![\w.])")
MARKDOWN = re.compile(r"\*\*|`|^#{1,6}\s|^\s*[-*]\s", re.M)
MASK = re.compile(r"\{\{.*?\}\}|\[\[.*?\]\]|<code>.*?</code>|<ref.*?</ref>|<[^>]+>", re.S)
ITEM = re.compile(r"\{\{\s*Item\s*\|\s*([^|}]+?)\s*(?:\|[^}]*)?\}\}")
ITEM_CALL = re.compile(r"\{\{\s*Item\s*\|[^{}]*\}\}")
LINK = re.compile(r"\[\[([^\]|#]+)")


def _wiki():
    import wiki
    return wiki


def list_pages(**params):
    wiki = _wiki()
    names = []
    params = dict(params, action="query", list="allpages", aplimit=500)
    while True:
        data = wiki.api_get(**params)
        names += [page["title"] for page in data["query"]["allpages"]]
        if "continue" not in data:
            return names
        params.update(data["continue"])


def load_dictionary(refresh):
    if os.path.exists(CACHE) and not refresh:
        with open(CACHE, encoding="utf-8") as fh:
            return json.load(fh)
    wiki = _wiki()
    titles = list_pages(apnamespace=0, apfilterredir="nonredirects")
    redirects = list_pages(apnamespace=0, apfilterredir="redirects")
    table = json.loads(wiki.get_page("Data:单方块机器.tabx")["text"])
    names = [field["name"] for field in table["schema"]["fields"]]
    families = {}
    for row in table["data"]:
        record = dict(zip(names, row))
        if record.get("type"):
            families[record["type"]] = [v for k, v in record.items() if k != "type" and isinstance(v, str) and v]
    result = {"titles": titles, "redirects": redirects, "families": families}
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False)
    return result


class Dictionary:
    def __init__(self, raw, stop=()):
        self.pages = set(raw["titles"]) | set(raw["redirects"])
        self.families = raw["families"]
        self.tier_of = {}
        for family, tiers in self.families.items():
            for tier in tiers:
                self.tier_of.setdefault(tier, family)
        terms = {t for t in self.pages if len(t) >= 2} | set(self.families) | set(self.tier_of)
        self.terms = {t for t in terms if t not in stop and not re.fullmatch(r"[A-Za-z0-9 .:_-]+", t)}
        self.by_first = {}
        for term in self.terms:
            self.by_first.setdefault(term[0], []).append(term)
        for terms_of_first in self.by_first.values():
            terms_of_first.sort(key=len, reverse=True)

    def resolves(self, name):
        return name in self.pages or name in self.families or name in self.tier_of

    def scan(self, text):
        """最长匹配，返回按出现顺序的词。"""
        found, i = [], 0
        while i < len(text):
            hit = next((t for t in self.by_first.get(text[i], ()) if text.startswith(t, i)), None)
            if hit:
                found.append(hit)
                i += len(hit)
            else:
                i += 1
        return found


def lint_note(text, pages, lint_ok, dic):
    """返回 [(级别, 说明)]。pages 是逗号分隔的字符串或列表，移植行传 None（本来就不填涉及页面）；
    lint_ok 是不检查的词集合。"""
    out = []
    items = [m.group(1) for m in ITEM.finditer(text)]
    links = [m.group(1).strip() for m in LINK.finditer(text)]
    if len(text) > 400:
        out.append(("错误", "说明超过 400 字符，数据表单元格放不下"))
    if "\n" in text:
        out.append(("错误", "说明含换行，数据表单元格必须单行"))
    if MARKDOWN.search(text):
        out.append(("错误", "含 Markdown 写法（**、反引号、行首 -/*/#）；加粗写三个半角单引号，代码写 <code>"))
    unmasked = MASK.sub(" ", text)
    if VERSION_NUMBER.search(unmasked):
        out.append(("错误", "说明里出现版本号；版本归属由 PR 表给出，注释里不写"))
    if "——" in text or "—" in text:
        out.append(("错误", "含破折号，改用逗号、冒号或拆句"))
    if any(mark in text for mark in "「」『』"):
        out.append(("错误", "含直角引号，改用“”"))
    for word in BANNED:
        if word in text:
            out.append(("警告", "含口语词“%s”，改成书面表达" % word))
    for word in BANNED_AI:
        if word in text:
            out.append(("警告", "含 AI 腔或防御性写法“%s”，直接陈述事实和条件" % word))
    if ACCOUNTING.search(text):
        out.append(("警告", "含“账”，改成直接的说法（账号、账户除外）"))
    counts = {}
    for name in items:
        counts[name] = counts.get(name, 0) + 1
    for name, count in counts.items():
        if count > 1:
            out.append(("警告", "“%s”在同一条注释里套了 %d 次 {{Item}}，只有第一次保留，之后写纯文字或 [[%s]]" % (name, count, name)))
    linked = set(items) | set(links)
    for term in dict.fromkeys(dic.scan(unmasked)):
        if term in lint_ok or term in linked:
            continue  # 已写进 lint_ok，或同一条注释里前面已经套过模板、做过链接
        if term in dic.tier_of and term not in dic.families:
            family = dic.tier_of[term]
            out.append(("警告", "“%s”是“%s”系列的一档：改动涉及整个系列时写 {{Item|%s|icon=%s}}，只涉及这一档时写 {{Item|%s}}"
                        % (term, family, family, term, term)))
        elif term in dic.families:
            first = dic.families[term][0] if dic.families[term] else "最低一档的名称"
            out.append(("警告", "“%s”是单方块机器系列的总称，应写 {{Item|%s|icon=%s}}" % (term, term, first)))
        else:
            out.append(("警告", "“%s”是本站页面名，没有链接：物品、方块、生物写 {{Item|%s}}，机制与主题页写 [[%s]]；确不该链时写入 lint_ok"
                        % (term, term, term)))
    for term in sorted(lint_ok):
        if term in unmasked and term not in linked and dic.resolves(term):
            out.append(("警告", "“%s”是本站已有页面却写进了 lint_ok 免链：只有该词在这里指的不是那个页面时才能豁免，否则改成 {{Item|%s}} 或 [[%s]]" % (term, term, term)))
    names = [p.strip() for p in pages.split(",") if p.strip()] if isinstance(pages, str) else list(pages or [])
    for name in names:
        if not dic.resolves(name):
            out.append(("警告", "涉及页面“%s”现在没有对应页面、重定向或系列档位：确认它是游戏内的准确名称，页面建好后才会显示；写错字则永远匹配不上" % name))
    for name in items:
        if name not in names and name not in lint_ok and dic.resolves(name) and not names and pages is not None:
            out.append(("警告", "说明里的“%s”是本站已有页面，但涉及页面为空；改动直接涉及它时请列入涉及页面" % name))
    return out


def broken_icons(texts):
    """渲染所有 {{Item}} 调用，返回显示不出图标（出现 mw-broken-media）的调用文本集合。"""
    wiki = _wiki()
    calls = sorted({m.group(0) for text in texts for m in ITEM_CALL.finditer(text)})
    broken = set()
    for start in range(0, len(calls), 40):
        batch = calls[start:start + 40]
        html = wiki.parse("\n\n".join(batch), "沙盒测试", prop="text")["text"]
        paragraphs = re.findall(r"<p>(.*?)</p>", html, re.S)
        if len(paragraphs) != len(batch):
            raise SystemExit("渲染结果与调用数量对不上，无法判断图标")
        broken.update(call for call, paragraph in zip(batch, paragraphs) if "mw-broken-media" in paragraph)
    return broken


def data_namespace():
    wiki = _wiki()
    namespaces = wiki.api_get(action="query", meta="siteinfo", siprop="namespaces")["query"]["namespaces"]
    return next(int(key) for key, value in namespaces.items() if value.get("name") == "Data")


def backport_errors(doc, pr_doc, repo):
    pr_fields = [field["name"] for field in pr_doc["schema"]["fields"]]
    if "origin" not in pr_fields:
        return
    origin_column = pr_fields.index("origin")
    origins = {row[0]: row[origin_column] for row in pr_doc["data"]
               if len(row) > origin_column and int(row[origin_column] or 0) > 0}
    names = [field["name"] for field in doc["schema"]["fields"]]
    for row in doc["data"]:
        origin = origins.get(row[0])
        if not origin:
            continue
        cells = dict(zip(names, row))
        if cells.get("status") != "skip" or any(value for field, value in cells.items()
                                                if field not in ("number", "status")):
            yield ("%s#%s" % (repo, row[0]), "回移行只保留 PR 编号与 skip 状态，说明写在原 PR %s#%s" %
                   (repo, origin))


def port_errors(doc, repo):
    names = [field["name"] for field in doc["schema"]["fields"]]
    for row in doc["data"]:
        cells = dict(zip(names, row))
        if cells.get("status") == "port" and (not cells.get("merge_into") or cells.get("pages")
                                              or cells.get("pages_more")):
            yield ("%s#%s" % (repo, row[0]), "移植行要用 merge_into 指向原改动，涉及页面写在原改动上")


def online_notes(repo, structural_errors):
    wiki = _wiki()
    data_ns = data_namespace()
    for table, mark in (("Notes", "#"), ("DirectNotes", "@")):
        prefix = "History/%s/%s" % (table, repo + "/" if repo else "")
        for title in list_pages(apnamespace=data_ns, apprefix=prefix):
            shard_repo = title.split("/")[2]
            doc = json.loads(wiki.get_page(title)["text"])
            if table == "Notes":
                pr_text = wiki.get_page(title.replace("/Notes/", "/PR/", 1))["text"]
                if pr_text:
                    structural_errors.extend(backport_errors(doc, json.loads(pr_text), shard_repo))
            if table == "Notes":
                structural_errors.extend(port_errors(doc, shard_repo))
            names = [field["name"] for field in doc["schema"]["fields"]]
            for row in doc["data"]:
                record = dict(zip(names, row))
                pages = ",".join(p for p in (record.get("pages"), record.get("pages_more")) if p)
                if record.get("status") in ("done", "port") and record.get("text"):
                    if record["status"] == "port":
                        pages = None
                    yield "%s%s%s" % (shard_repo, mark, row[0]), record["text"], pages, set()


def decision_notes(path):
    with open(path, encoding="utf-8") as fh:
        decisions = json.load(fh)
    for page, spec in decisions.get("pages", {}).items():
        for note in spec.get("notes", []):
            if note.get("text"):
                yield note.get("commit") or note["pr"], note["text"], note.get("pages") or [page], set(note.get("lint_ok", []))
    for note in decisions.get("notes", []):
        if note.get("text"):
            pages = None if note.get("port_of") else note.get("pages", [])
            yield note.get("commit") or note["pr"], note["text"], pages, set(note.get("lint_ok", []))


def read_stoplist():
    if not os.path.exists(STOPLIST):
        return set()
    with open(STOPLIST, encoding="utf-8") as fh:
        return {line.strip() for line in fh if line.strip() and not line.startswith("#")}


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows 默认 GBK，遇到生僻字会崩溃
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--decisions", help="迁移决定文件")
    source.add_argument("--online", action="store_true", help="读取线上全部 Notes")
    parser.add_argument("--repo", help="与 --online 合用，只查一个仓库")
    parser.add_argument("--refresh", action="store_true", help="重新下载页面名清单")
    parser.add_argument("--icons", action="store_true", help="渲染 {{Item}}，检查显示不出图标的")
    args = parser.parse_args()
    dic = Dictionary(load_dictionary(args.refresh), read_stoplist())
    structural_errors = []
    notes = list(decision_notes(args.decisions) if args.decisions else online_notes(args.repo, structural_errors))
    broken = broken_icons([note[1] for note in notes]) if args.icons else set()
    errors, warnings = len(structural_errors), 0
    for key, message in structural_errors:
        print("%s\t错误\t%s" % (key, message))
    for key, text, pages, lint_ok in notes:
        for call in ITEM_CALL.findall(text):
            if call in broken:
                errors += 1
                print("%s\t错误\t%s 显示不出图标：名称不是游戏内的准确名称，或是系列总称而没有写 icon=；改用页面链接或纯文字，或补 icon=" % (key, call))
        for level, message in lint_note(text, pages, lint_ok, dic):
            errors += level == "错误"
            warnings += level == "警告"
            print("%s\t%s\t%s" % (key, level, message))
    print("共检查 %d 条注释：错误 %d，警告 %d" % (len(notes), errors, warnings))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
