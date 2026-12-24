# 自动化编辑流程

返回[技能首页](../SKILL.md)。本页说明怎样用脚本或 AI 代理安全地读写维基，以及相关的权限与缓存。

## 准备工作

适用：所有编辑者。

### Authkey 与本地 Cookie

灰机 Wiki 在 CDN 层对外部程序做了人机检测。不带 Authkey 直接请求 `https://gtnh.huijiwiki.com/api.php`，可能收到 403 和一个“Just a moment...”质询页；带上 `X-authkey: <你的 Authkey>`，或者带上在浏览器里登录后得到的会话 Cookie，就能正常调用 MediaWiki API。Authkey 能让脚本更稳定地通过 CDN 检测，但**不是必须的**：普通编辑用浏览器登录后的 Cookie 会话即可，准备进行大批量、大规模编辑或长期自动化时，再向维基管理员索要 Authkey。

- **来源**：由灰机 Wiki 为本站签发。**普通编辑不必申请**；需要大批量、大规模编辑或接入 GitHub Actions 等自动化时，向维基管理员说明用途再索要。
- **用途**：除了稳定通过 CDN 人机检测，也让长时间、批量的脚本请求更可靠；只解决程序访问 API 的问题，不代表任何编辑权限，编辑权限由登录的账号决定。
- **保管**：只在本机 `.env`、`cookies.txt` 或 CI 机密中保存，不要发到群聊、页面或提交记录。怀疑泄露时联系管理员更换。
- 浏览器里运行的零件脚本和普通网页浏览不需要 Authkey。
- **本地 Cookie 会话**（截至 2026-12-24 本机实测）：普通编辑推荐在浏览器登录后，从网络请求的 `Cookie` 请求头复制整串 Cookie（`huiji_session` 是 HttpOnly，`document.cookie` 看不到），运行 `python wiki.py setup --cookie` 从剪贴板导入（分步做法见[复制浏览器登录状态](#复制浏览器登录状态)）；也可以把它写进 `.env` 的 `COOKIE`，或保存为 `COOKIE_FILE`（默认 `cookies.txt`，Netscape 格式）。有 Authkey 时也可以用 `python wiki.py setup` 按提示填写账号。脚本会自动验证并保存。`wiki.py` 启动时会自动读取 Cookie；只要会话有效，不带 Authkey 也能拉取、预览、diff、查询 Lua、清除缓存、推送和上传，不需要账号密码。登录成功后 `wiki.py` 也会自动把当前会话写入 `cookies.txt`。Cookie 会过期，退出登录或过期后需要重新导出或登录；`COOKIE` 优先于 `COOKIE_FILE`。
- **只带 Authkey 读不了页面。** 截至 2026-12-15，灰机对没有登录会话的 `query`、`expandtemplates`、`jsondata` 等请求返回 `huiji-gate-denied`，未登录访客页面脚本发出的请求也一样（模板调用的 `parse` 放行）。`wiki.py` 读取时会自动取得会话（优先本地 Cookie，其次登录机器人账号、个人账号），所以 `pull`、`diff`、`preview`、`lua`、`purge` 也需要 `.env` 里有 Authkey、账号或本地 Cookie；保存和上传仍按命令指定的账号核对。

### 复制浏览器登录状态

适用：第一次配置，或 Cookie 过期之后。以下以 Chrome、Edge 为例。

1. 在浏览器登录 [GTNH 中文维基](https://gtnh.huijiwiki.com/)（需要先有灰机 Wiki 账号）。
2. 停在任意一个维基页面，按 `F12`，切到“网络”（Network）标签。
3. 按 `F5` 刷新，点请求列表最上面的一条（页面本身）。
4. 在右侧“标头”（Headers）的“请求标头”（Request Headers）里找到 `cookie`，复制它后面的整串内容。
5. 在仓库根目录运行 `python wiki.py setup --cookie`，脚本从剪贴板读取。运行前不要复制别的内容。

Cookie 代表登录状态，等同于密码：不要贴进聊天、页面或提交记录。由 AI 代理协助时，复制好后回复一声即可，命令由代理运行。读不到剪贴板时（例如没有图形界面），请在自己的终端里运行同一条命令，按提示粘贴。

### 账号与权限

| 身份 | 环境变量 | 用途 | 说明 |
|---|---|---|---|
| 个人编辑账号 | `EDITOR_USERNAME`、`EDITOR_PASSWORD` | 日常编辑、少量页面修改 | 编辑记录归属于本人；权限取决于所在用户组 |
| 机器人账号 | `BOT_USERNAME`、`BOT_PASSWORD` | 短时间内大量编辑、数据上传、批量重定向与移动 | 鼓励自行注册，见[注册机器人账号](#注册机器人账号)；不要用个人账号刷屏 |

用 `python wiki.py whoami` 可以查看自己账号所在的用户组和关键权限，加 `--bot` 查看机器人账号。以下是截至 2026-11-07 的实际情况，用户组调整后以 `whoami` 为准：

| 操作 | 需要的权限 | 机器人账号（获授机器人权限后） | 管理员、开发者个人账号 |
|---|---|---|---|
| 普通页面、模板、模块、`Data:` 页面 | 编辑 | 可以 | 可以 |
| 机器人标记、删除、移动、保护、移动时不留重定向 | `bot`、`delete`、`move`、`protect`、`suppressredirect` | 可以 | 除机器人标记外可以 |
| 界面消息、站点 CSS（如 `MediaWiki:Common.css`） | `editinterface`、`editsitecss` | 可以 | 可以 |
| 零件脚本与零件定义、站点 JS（如 `MediaWiki:Common.js`） | `editsitejs`、`gadgets-edit`、`gadgets-definition-edit` | **不可以** | 需要开发者权限 |
| 修改页面内容模型 | `editcontentmodel` | 不可以 | 可以 |

- 零件和站点 JS 只能由有开发者权限的个人账号更新，自动化流程无法代劳。编辑 `MediaWiki:Common.js` 等站点脚本或样式时，服务器会要求重新验证身份（否则返回 `sitejsprotected`）；用 `wiki.py` 登录个人账号时会自动完成二次验证并重试。
- 通过 API 新建 `零件:*.js` 或 `零件:*.css` 时，要显式把内容模型设为 `javascript` 或 `css` 并执行一次 `purge`，否则页面会默认保存成普通维基文本，加载器会直接跳过它。
- 机器人账号只用于批量或自动化编辑，不能当作个人账号使用；反过来，大量编辑也不要用个人账号刷屏最近更改。
- 上表中机器人账号的各项权限取决于它被授予的用户组，以 `python wiki.py whoami --bot` 的结果为准。

### 注册机器人账号

适用：需要批量或自动化编辑的编辑者，包括使用 AI 代理的人。

不要借用别人的机器人账号，也不要拿个人账号批量编辑。建议每个人自己注册一个：

1. 灰机允许**同一个手机号注册多个账号**，不必为此换号码或占用个人账号。注册一个独立的新账号，用户名最好一眼能看出是机器人（如带“Bot”或“机器人”）。
2. 向维基管理员说明账号名和用途（批量改什么、大概多少页面），**请求给这个账号机器人权限**（`bot` 用户组）。如果还要批量删除、移动、保护页面，或编辑界面消息和站点 CSS，一并说明，由管理员按需授予。零件脚本和站点 JS 不在此列，仍只能由开发者个人账号修改。
3. 获授权后把账号写进 `.env` 的 `BOT_USERNAME`、`BOT_PASSWORD`，运行 `python wiki.py whoami --bot` 核对用户组里已有 `bot`，再开始批量编辑。没有机器人权限时，编辑不会被标记为机器人编辑，仍会刷屏最近更改，所以不要先批量写入。

密码只放在本机 `.env` 或 CI 机密里，规则同 Authkey。公共自动化流程（见下文 GitHub 组织与自动化）使用的机器人账号由维护者管理，与个人注册的机器人账号无关。

### 工作区

推荐直接把 [GTNH-Huijiwiki-Editing](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Editing) 克隆到本地作为编辑工作区，所有命令都在仓库根目录运行：

```
GTNH-Huijiwiki-Editing/
  wiki.py       # 日常使用的入口，转发到技能中的 scripts/wiki.py
  .env          # 账号、Authkey 或 Cookie，由 scripts/.env.example 复制后填写
  cookies.txt   # 本地保存的登录 Cookie（自动生成，不提交）
  wikitext/     # 线上页面的本地镜像，wiki.py 自动创建
  wikitext-en/  # 英文维基的只读镜像，见下文“英文维基镜像”
  logs/         # 任务日志，见下文
  skills/gtnh-wiki-editing/scripts/wiki.py   # 工具源码
```

`.env`、`cookies.txt`、`wikitext/`、`wikitext-en/`、`logs/` 都已写进 `.gitignore`，不会被提交。

1. 安装 Git 和 Python 3.9 或更高版本（脚本只用标准库），克隆仓库。之后每个任务开始时运行 `git pull --ff-only` 取得最新的技能和工具。
2. 普通编辑不需要 Authkey：按[复制浏览器登录状态](#复制浏览器登录状态) 复制后，在仓库根目录运行 `python wiki.py setup --cookie`（脚本会读取剪贴板或提示粘贴），自动验证登录并把 Cookie 保存到 `cookies.txt`。准备大批量编辑或已有 Authkey 时，也可以运行 `python wiki.py setup`，按提示填写 Authkey 和账号，自动创建或更新 `.env` 并保存 Cookie。
3. 之后运行 `python wiki.py whoami`；有机器人账号的再加 `--bot` 确认机器人账号。Cookie 过期后重新运行 `setup` 即可。

根目录的 `wiki.py` 只是转发入口，命令行和 `import wiki` 的用法都与技能中的 `scripts/wiki.py` 相同；修改工具请改后者。不在本仓库里使用时，把 `scripts/wiki.py` 复制到自己的工作目录即可。

`wiki.py` 把页面保存到**当前目录**下的 `wikitext/`，配置从当前目录或脚本所在目录的 `.env` 读取；也可以用环境变量 `WIKI_DIR` 指定镜像目录。

### 任务日志

适用：所有编辑者，AI 代理必须遵守。

每个编辑任务开始时，在工作区建立一个以日期和任务命名的日志文件夹，例如 `logs/2026-11-07-星系条目重排/`。任务过程中的这些东西都放在里面：

- 改动前的页面备份：批量修改、移动、删除前，先把修订号存一份（理论上提交过的内容永远可以从线上通过修订号获取，所以若非上下文需要可以不存大量完整文件）；
- 临时脚本、Lua 查询代码和它们的输出；
- 预览或核对的结果，例如校验提示、红链、高开销函数次数；
- `记录.md`：做了什么、改了哪些页面（附 revid）、还有哪些没完成或待确认。

任务做到一半中断、需要回退或之后有人追问时，都从这个文件夹查起。不要把临时文件散放在工作区根目录或镜像目录里。

## 编辑工具

适用：所有编辑者。

[scripts/wiki.py](../scripts/wiki.py) 是给编辑者用的单文件工具，页面保存在本地 `wikitext/` 目录（目录结构与[工具链](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Toolchain)的 `wiki.py` 一致，两者可以共用同一份镜像）：

| 命令 | 作用 |
|---|---|
| `python wiki.py setup [--cookie]` | 首次配置：引导填写 `.env` 或从剪贴板导入浏览器 Cookie，验证登录并保存 Cookie |
| `python wiki.py whoami [--bot]` | 登录并显示当前账号与权限 |
| `python wiki.py pull 标题…` | 拉取页面到本地，并记录拉取时的版本号；某个页面不存在或标题无效时报告失败，其余页面照常拉取，最后汇总报错，要看清每一页是否都显示“已拉取” |
| `python wiki.py preview -f 文件` | 用线上模板预览本地内容，报告 Lua 错误、条目校验提示、高开销函数次数和分类 |
| `python wiki.py diff -f 文件` | 比较本地文件与线上当前内容 |
| `python wiki.py push -f 文件… -s 摘要 [--bot] [-j 并行数]` | 保存；如果线上在你拉取之后又被别人改过，会报编辑冲突而不是覆盖。默认按顺序保存；`-j N` 用 N 个线程同时保存，单个页面失败不影响其他页面，最后汇总失败数。**并行保存极其容易给服务器造成负载，通常设为 8 或更低**，批量创建页面还可能触发限速（被限速的页面会失败，等几分钟再重试） |
| `python wiki.py purge 标题… [--links]` | 清除页面缓存；`--links` 同时刷新链接表和分类 |
| `python wiki.py lua "代码"` | 在 Scribunto 控制台运行 Lua，查询线上数据库，不保存页面；输出用 `mw.log(…)` 或以 `=表达式` 开头，控制台里写 `return` 会报语法错误；用法见[事实核查](style.md#事实核查) |

本地镜像的目录与命名空间对应如下，子页面对应子目录：

| 目录 | 命名空间 | 文件后缀 |
|---|---|---|
| `0/` | 主命名空间（条目） | `.wikitext` |
| `模板/`、`模块/`、`分类/` | 模板、模块、分类 | `.wikitext`、`.lua`、`.wikitext` |
| `零件/`、`零件定义/` | 零件（Gadget）、零件定义 | 页面名自带 `.js`、`.css` |
| `Data/`、`Project/`、`MediaWiki/` 等 | 同名命名空间 | 按内容模型决定，默认 `.wikitext` |

新建文件时目录名一律用中文命名空间名（如 `模块/`），不要同时出现 `Module/` 和 `模块/`。

主命名空间页面的标题里带半角冒号时（例如物品名“魔力透镜:速度”），`wiki.py` 把冒号前的部分当作命名空间文件夹：文件要放在 `wikitext/魔力透镜/速度.wikitext`，而不是 `wikitext/0/魔力透镜:速度.wikitext`。后者在 Windows 上会被当作 NTFS 备用数据流，实际只创建一个名为“魔力透镜”的空文件，推送时找不到文件。脚本生成这类文件时用 `os.path.join(wikitext, *标题.split(':'))`，生成后用 `ls` 确认。

下载和上传文件：

| 命令 | 说明 |
|---|---|
| `python wiki.py download 文件名… [-o 目录] [--en] [--force]` | 下载原图（文件页重定向时跟随到目标），默认存到 `wikitext/文件/`；`--en` 从英文维基下载，存到 `wikitext-en/文件/`。本地有内容不同的同名文件时要加 `--force` 才覆盖 |
| `python wiki.py upload 文件… [-s 摘要] [--name 目标名] [--text-file 说明] [--bot]` | 上传文件。线上同名文件内容相同则跳过，内容不同要加 `--overwrite`；目标名是重定向页时拒绝上传；站点给出其他警告（与别的文件重复、同名文件曾被删除等）时停下，确认后加 `--ignore-warnings`。`--text` / `--text-file` 只在首次上传时写入文件页 |

上传前确认图片的来源和授权，说明页写明出处。成批上传工具链生成的图标和数据图片时，仍使用[工具链](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Toolchain)的 `wiki.py`。

本地 `wikitext/` 是线上页面的镜像，不是 Git 仓库：不要用 Git 提交、分支来管理页面编辑。

### Windows 环境注意

- 带中文、引号或反斜杠的脚本，不要经 shell 的 heredoc 传给解释器：反斜杠会被减半（`\t`、`\f` 变成控制字符，LaTeX 公式全坏），中文也可能乱码或整条命令报 `unexpected EOF`。先用文件写入工具把脚本写成 UTF-8 文件，再运行；写入后检查没有意外的控制字符。
- Windows PowerShell 5.1 把不带 BOM 的 UTF-8 `.ps1` 当作 ANSI 解析，中文字符串会报“缺少终止符”：`.ps1` 要保存为带 BOM 的 UTF-8。
- 把文件列表交给 `-f` 时，列表文件在 Windows 上常带 CRLF，路径末尾会混入换行符，导致标题无效。逐个传路径，或先去掉每行末尾的 `\r`。
- 导出、上传等长时间任务用独立进程运行并把输出写入日志文件，用日志轮询进度，不要挂在会话的前台命令里。
- 站点按时间窗口限制请求频率：批量保存或上传的线程数设为 4 或更低，遇到限频就退避重试。

自己写脚本时要注意：GET 请求的 API 结果可能被 CDN 缓存，读到的是旧版本；需要最新内容（例如保存前核对版本）时用 POST 请求。`wiki.py` 的所有请求都用 POST。

## 英文维基镜像

适用：所有编辑者。翻译页面、同步译文、批量对照英文内容时使用。

`wiki.py` 可以把 [GTNH 英文维基](https://wiki.gtnewhorizons.com/)的页面源码拉到与 `wikitext/` 平行的 `wikitext-en/`。访问英文站**只读**，不需要 Authkey 和账号，脚本也不会把中文站的 Authkey、Cookie 或账号发给英文站。英文镜像里的文件不能 `push`。

| 命令 | 作用 |
|---|---|
| `python wiki.py pull --en 标题…` | 拉取指定页面 |
| `python wiki.py pull --en --all` | 拉取全部命名空间的页面；`--namespace 编号`（可重复）只拉指定命名空间，`0` 是正文，`10` 是模板，`828` 是模块 |
| `python wiki.py pull -f wikitext-en/…` | 重新拉取镜像中的文件 |
| `python wiki.py diff -f wikitext-en/…` | 比较本地文件与英文站当前内容 |
| `python wiki.py diff --en 标题 --since 修订号` | 显示英文页面从该修订到现在的改动，用来确定译文要同步什么 |
| `python wiki.py diff --en 标题 --since 修订号 --sentences` | 只列出真正新增、改动和删去的句子，章节挪动和重排不算；短行与链接地址的改动列在末尾 |
| `python wiki.py preview -f wikitext-en/…` | 用英文站的模板渲染本地内容；`--html` 保存渲染结果 |

合并英文内容的做法见[同步英文维基](enwiki-sync.md)。

库用法：`wiki.get_page(标题, en=True)`、`wiki.pull(标题, en=True)`、`wiki.pull_en(标题列表)`、`wiki.pull_en(all_pages=True, namespaces=[0])`。其他英文站查询用 `wiki.en_api(action="query", …)`。

标题里有空格时加引号，例如 `python wiki.py pull --en "Void Miner"`。

**记录与增量更新**

- `wikitext-en/.revisions.json` 记录每页的修订号、修订时间、pageid、命名空间、本地路径和内容哈希。再次拉取时先查修订号，只下载有变化或本地缺失的页面。
- 每次拉取的变更追加到 `wikitext-en/.changes.tsv`（拉取时间、类型、标题、新旧修订号、备注）。事后要知道某次更新了哪些页面，查这个文件。
- `--all` 会找出记录里有、线上已经不存在的标题，查日志注明改名去向或删除时间。旧文件**保留不删**，读它之前先看记录里有没有 `gone` 字段。指定标题拉取时，只有被指定的标题会这样检查。
- 本地改过的文件默认不覆盖，会报冲突；确认要用线上内容覆盖时加 `--force`。这一点与中文站的 `pull` 不同，**中文站的 `pull` 会直接覆盖本地文件**。
- 重定向页保存它自己的源码，不会跟到目标页。只拉当前版本的源码，不下载图片文件和历史版本；`File:` 页面保存的是文件描述。

**目录**：规则与中文镜像相同（`0/`、`模板/`、`模块/`、`分类/`、`文件/`，其他命名空间用英文名）。英文站有一些只差大小写的标题（例如 `Active Transformer` 和 `Active transformer`），Windows 上不能并存，后拉到的文件名带 `~pageid` 后缀。按文件找标题时以 `.revisions.json` 为准，不要从文件名推断。

全站拉取有几千页，请求是顺序发出的。只需要几页时指定标题，不必每次全站拉取。翻译署名与同步日期的要求见[参考英文维基](style.md#参考英文维基)。

## 标准流程

适用：所有编辑者。每次编辑都按顺序走完：

1. **拉取**：`python wiki.py pull 页面名`。已有页面一定要从线上当前版本开始改。
2. **修改**：只改需要改的部分，不要顺手重排无关内容。
3. **预览**：`python wiki.py preview -f wikitext/0/页面名.wikitext`。确认没有 Lua 错误；预览或检查脚本报告异常（例如列表项数为 0）时不要保存，让保存以检查通过为前提；条目页的校验提示（缺重定向、未收录进导航、获取不到配方等）要处理掉，或确认是数据本身缺失。需要实际保存才能验证的改动（如脚本的保存流程），先在 `Project:沙盒/<你的用户名>/` 下自由测试，见[在沙盒里测试](style.md#在沙盒里测试)。
4. **保存**：`python wiki.py push -f … -s "简短的中文摘要"`。摘要写做了什么，例如“补充氧气罐续航表”。
5. **清缓存**：`python wiki.py purge 页面名 --links`。改了模板或模块时，还要清除用到它的测试页面。
6. **核对**：在浏览器里打开页面检查实际效果；改了样式或脚本时在网址后加 `?debug=1` 打开（见下文[缓存](#缓存)）。改动响应式布局时，宽屏和窄屏都要看。看截图时先整张查找异常（单元格尾部空白、空段落、错位、溢出），再量当前要修的指标；表格要逐个单元格看到底部，同一模板的其他引用页也要抽查。没有在线上核对过，就不要说问题已经修好；确实没法核对时，要说明原因。

**首次推送确认**（AI 代理适用）：工作区的 `logs/` 里还没有记录过推送 revid 的 `记录.md` 时，视为新配置的工作区。在它的第一个任务里，保存任何沙盒以外的页面之前，先把 `python wiki.py diff -f 文件` 显示的差异和编辑摘要给用户看，得到明确同意后再 `push`。用户明确表示不必确认时照办，并记进 `记录.md`。

## 批量与机器人编辑

适用：所有编辑者；其中数据库上传仅限维护者。

- 短时间内编辑大量页面时，使用机器人账号（`--bot`），每次编辑都带 `bot=1`，不要刷屏最近更改。
- 机器人登录后先核对 API 返回的用户名就是机器人账号，再开始写入。`wiki.py` 的 `--bot` 会自动核对。
- 先在一两个页面上试，确认结果正确后再批量执行；批量脚本要能中断后从断点继续。
- 移动、删除页面前先查反向链接和重定向，处理完指向它的链接再动手。
- 数据库上传（`Data:Versions/…`，仅维护者）使用[工具链](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Toolchain)，不要用本工具手工逐页上传；除非明确需要，不要运行工具链的大范围上传、删除、图片上传或重定向脚本。工具链每次重新生成的任务数据库（`wiki_inventory.db`）不要提交到仓库。

## 文件页与重定向（MediaWiki 的坑）

适用：所有编辑者；批量处理图片的维护者必读。

- **现象**：某个 `File:` 名字下上传过实体图片后，再在这个页面写 `#REDIRECT [[File:别的图.png]]`，保存会成功，但重定向**不生效**：页面仍被当作原图片的描述页，文件也还在。这是 MediaWiki 的行为，本站已经多次遇到。
- **做法**：要把曾经上传过文件的名字改成重定向，必须先**删除**这个文件页面（连同文件，需要 `delete` 权限，机器人账号有），再新建重定向。反过来，要在现在是重定向页的名字上传图片，也要先删除该页面，否则会得到“有文件又有重定向文本”的页面。
- **怎么查**：对标题查 `prop=info|imageinfo&iiprop=url`，不能只看有没有 `imageinfo`——生效的重定向也会返回目标文件的信息。要比较 `imageinfo.url` 末尾的文件名和标题自己的文件名，相同才说明这个名字下有自己的文件，不能直接写重定向（页面文本已是 `#REDIRECT` 的就是没生效的）。批量处理用工具链的 `image_audit.py`（只读），以及 `image_upload.py`、`image_redirect.py` 的 `--delete-existing`、`image_redirect.py --recheck`，见 Toolchain 的 `databaseDump/README.md` 的“文件页与重定向的坑”。
- **历史遗留**：很早以前有人直接用中文名上传过图片，先作为独立文件传过、后来才改成别名的名字，它们的“重定向”多半从未生效（2026-11-24 审计 GTNH 物品图，12 万个计划重定向里约 9 万个属于这种）。发现后按上面的做法删除再重建，不要反复编辑重定向文本。
- **删除可以恢复**：MediaWiki 的删除只是移入存档，有权限的账号能恢复页面和文件的各个版本，把它当作在线的 Git 即可，不必为此另做备份；批量操作需要反复核对时，才先留一份标题清单。

## 缓存

适用：所有编辑者，维护者需要全部掌握。

维基上有四层缓存，表现为“改了但看不到”：

| 缓存 | 表现 | 处理办法 |
|---|---|---|
| 页面解析缓存 | 模板或模块改了，页面仍显示旧结果 | `purge` 该页面 |
| 链接表与分类 | 分类、反向链接、校验分类没更新 | `purge --links`；大量页面的更新由站点任务队列慢慢完成 |
| 异步加载内容 | 条目底部导航等异步内容仍是旧版 | 这类内容通过 CDN 上的解析请求加载，CDN 不一定按设定的时间过期，也无法从维基端清除；改动后需要等待，或请维护者调整加载参数 |
| 零件与站点 JS/CSS（含 `MediaWiki:Common.css`） | 改了脚本或样式，浏览器仍运行旧版 | 核对时直接在页面网址后加 `?debug=1`（网址已有 `?` 时加 `&debug=1`），不用等待就能载入新版；`purge` 对此无效 |

**不要干等 ResourceLoader 缓存。** `debug=1` 让这一次访问以调试模式加载脚本和样式，保存后马上就能核对。它只影响带参数的这次访问：不带参数的普通访问和其他读者仍要过几分钟才拿到新版，之后可以按 `Ctrl+Shift+R` 强制刷新确认。新增、删除或修改 `零件定义:` 后，登录用户通常很快就能看到新零件列表，未登录访客的启动清单会受 CDN 缓存影响（最多约 1 小时）延后生效，上线验收以登录状态为准。改样式前想先试效果，可以在浏览器里临时注入同样的 CSS，确认有效再保存。

## GitHub 组织与自动化

适用：维护者。

工具与数据流程托管在 GitHub 组织 [GTNH-Huijiwiki](https://github.com/GTNH-Huijiwiki)：

| 仓库 | 作用 |
|---|---|
| [GTNH-Dumper](https://github.com/GTNH-Huijiwiki/GTNH-Dumper) | 游戏内数据导出模组，生成物品、配方、任务等原始导出 |
| [GTNH-Huijiwiki-Toolchain](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Toolchain) | 把导出拆分成 `Data:` 页面并上传，附带图标与图片重定向工具 |
| [GTNH-Huijiwiki-Actions](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Actions) | GitHub Actions 定时任务与发布流程，例如同步翻译进度、发布本技能 |
| [GTNH-Huijiwiki-Editing](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Editing) | 本技能的源文件 |
| [GTNH-Recipe-Check](https://github.com/GTNH-Huijiwiki/GTNH-Recipe-Check) | 基于导出数据的配方检查工具 |

自动化相关的约定：

- Actions 仓库的 `Wiki` 环境保存 `WIKI_AUTHKEY`、`BOT_USERNAME`、`BOT_PASSWORD` 三个机密，所有写维基的流程都在这个环境中运行。
- 本技能在 Editing 仓库的 `main` 分支更新后，由 Actions 仓库的“发布编辑技能到维基”流程自动发布到[维基上的技能页面](https://gtnh.huijiwiki.com/wiki/Project:编辑技能/gtnh-wiki-editing)。维基上的副本会被下次发布覆盖，修改请提交到 Editing 仓库。
