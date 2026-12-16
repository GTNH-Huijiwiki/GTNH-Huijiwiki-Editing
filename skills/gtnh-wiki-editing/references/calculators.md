# 计算器规范

适用于 `模板:Calculator/…` 与 `模块:Calculator/…`。现有计算器不一定已经符合本节；改到哪个计算器，就按本节整理哪个。

## 结构

- **版式与计算都写在计算器自己的模块里**。计算器模板页的固定结构是 `<includeonly>{{#invoke:Calculator/名称|page}}</includeonly><noinclude>{{Version|版本}}{{ {{FULLPAGENAME}} }}……介绍……{{Navbox/Utilities}}</noinclude>`。`includeonly` 里只有 invoke，计算器嵌入条目时不会带出文档；`noinclude` 依次写 `{{Version|…}}`、`{{ {{FULLPAGENAME}} }}`（自嵌展示自身模板，外层调用与内层页面名之间要有空格，紧连的四层花括号会被原样显示）、简介，末尾加 `{{Navbox/Utilities}}`。模板页里不写 HTML、内联样式和说明框，标题栏只有“编辑模块”按钮。
- 模块用 [模块:Calculator](https://gtnh.huijiwiki.com/wiki/模块:Calculator) 的版式函数：`local ui = calc.ui`，最后 `return ui.define{ title, width, controls, view, compute }`。面板只有 `input`、`output` 两种。**面板不默认生成标题**；需要“输入参数”“计算结果”时，在 `ui.panel` 的表里显式传 `title = ui.panelTitle.input`（输入面板）或 `title = ui.panelTitle.output`（结果面板），引用公共库常量，不手写字符串。若计算器自带多个小节标题（如半稳定反物质），可以不传 `title`，直接平铺内容。只有面板内容确实不是输入和结果时才用其他标题。结果面板的提示区仍由公共库放在内容前。
- 范例：[模块:Calculator/火箭引擎 F-1A](https://gtnh.huijiwiki.com/wiki/模块:Calculator/火箭引擎%20F-1A)（表格用 `ui.table`）、[模块:Calculator/大型硅岩反应堆](https://gtnh.huijiwiki.com/wiki/模块:Calculator/大型硅岩反应堆)（有跨行单元格，手写表格）。
- **控件和结果都用对象引用，不靠字符串对应**：
  - 控件用 `local C = ui.controls{ '名称', … }` 声明；`controls` 表以 `[C.名称]` 为键，视图里 `control(C.名称, '标题')`，`compute` 里 `values[C.名称]` 取值，`ui.abort(说明, C.名称)` 标红控件。`C.power_tier`、`C.time_unit` 是标准控件，总是可用。
  - 结果变量用 `local V = ui.vars{ '名称', … }` 声明，传给 `ui.define{ vars = V }`。视图里写 `V.名称:text()`、`V.名称:number('单位')`、`V.名称:rate('单位')`，`compute` 返回的表用 `[V.名称] = 值` 作键。
  - 引用没声明的名称、用字符串取控件值，都会立即报错。
- **固定词汇一律引用公共库的常量，计算器里不写这些字符串**（引用不存在的名称立即报错）：颜色含义 `ui.tone.primary`、`.success`、`.warning`、`.error`；面板用途 `ui.use.input`、`.output`；面板标题 `ui.panelTitle.input`、`.output`；宽度档位 `ui.width.narrow`、`.wide`；类名 `ui.cls.…`。计算器里只出现自己的内容（名称、数值、单位、文字）和 HTML 自带的标签与属性。
- **控件配置用构造函数**，不手写 `type`：`ui.input.number{ default = 1, min = 1, max = 9999, integer = true }`，另有 `.text`、`.select`、`.search`、`.searchList`、`.searchPairs`、`.searchRecords`、`.switch`、`.radio`、`.range`、`.button`，标准控件 `.powerTier()`、`.timeUnit()`。每种只接受它支持的设置，写错设置名立即报错。
  - **成组的输入一律用 `searchPairs`（名称 + 一个数值）或 `searchRecords`（名称 + 多个数值，`columns` 逐个描述数值格，`allowDuplicates` 允许同名多次），不写死“最多几组”的一排槽位。** 值分别是 `{ name = , value = }` 和 `{ name = , values = { … } }` 的列表。含这类控件的计算器加 `inputWidth = ui.inputWidth.wide`，并同时加 `width = ui.width.wide`（占满正文，输入栏随之放宽到 480px），窄布局放不下多格数值。
  - 随模式显示或隐藏的输入项，用 `ui.toggle` 绑定结果变量，`compute` 每次都返回这些显示开关；没有结果时返回空结果加提示（`ui.warning`），不要用 `ui.abort` 中止，否则开关不更新。
  - `search`、`searchList`、`searchPairs` 的候选框没有下拉箭头：点文本就展开候选，已添加的项同样可以再选。输入了不在候选里的文本时保留原文，在文本右侧叠警告图标、边框变红，悬停显示原因；此时不向模块发请求，结果保持上一次的样子；改成合法文本、选一项或按 Esc 即恢复。数值超范围也不发请求。控件的值只会是候选之一。
- **表格用 Scribunto 自带的 `mw.html` 拼**，不手写 HTML 字符串，也不再包一层表格函数。库里只提供类名和变量绑定：`ui.table()`（已带 `wikitable neutral-head calc-table`）、`ui.cls.value`（靠右的数值格）、`ui.cls.label`（宽屏不折行的短项目名）、`ui.toggle(行, V.名称)`（行的显示随结果变量切换，`compute` 里 `[V.名称] = ui.showRow(条件)`）。跨行、跨列直接 `:attr('rowspan', 2)`。
- 公共部分一律进公共库；同样的代码出现第二次就收进去。版式函数缺什么就在公共库里补，不在单个计算器里另写样式。

## 宽度与排列

- 卡片宽度由**档位**决定，不随内容伸缩，**靠左排列**（与正文、表格一致，不居中）。`width` 不填为标准 760px；`'narrow'` 为 480px（单栏的小工具）；`'wide'` 占满正文（宽表格、多区域）。输入栏默认 260px；栏里放键值对或长名称列表时，在 `ui.define` 里加 `inputWidth = ui.inputWidth.wide`（输入栏 360px，标准宽度的卡片相应加宽到 880px）。如果只需要比默认值略宽，可以直接给 `inputWidth` 写固定像素数，如 `inputWidth = 300`。
- 输入栏默认 260px（可用 `--calc-input-width` 固化为其他宽度），结果栏至少 420px；卡片内容宽度不足 680px 时结果栏换到下方，两栏都占满卡片。
- 手写版式的旧计算器仍按原样居中、随内容伸缩；改成 `ui.define` 时随之统一。

## 功率与时间单位

- **功率一律写作 `1,310,720 EU/t (2.5 A·UV)`**，由公共库生成（`ui.eut`，或 `calc.power`），不手拼。前后两段各自不折行，空间不够时只在括号前换行。
- **含功率的计算器必须有“电压等级”控件**（`[C.power_tier] = ui.input.powerTier()`，默认“自动”，即能容纳该功率的最低等级）。
- **含速率的计算器必须有“时间单位”控件**（`[C.time_unit] = ui.input.timeUnit()`），速率结果用 `ui.perSecond`，占位用 `ui.rate`。不写死 `/s`、`/h`。
- 缺少对应控件时 `ui.define` 在计算时直接报错。
- 两个控件在输入栏**并排一行**，标题固定为“折算电压等级”“折算时间单位”，写在 `view` 里的 `conversion()`；放在输入栏最后。`conversion()` 会在它们前面自动生成“单位选择”标题，不要在计算器里重复写。输入框自身的单位（如 `number` 的 `unit = 'L/s'`）不随时间单位变化。

## 颜色

**默认不上色。** 数值用正文色，单位用次要文字色。只有下列含义可以上色，计算器里写含义名，样式类由公共库映射，不写类名和颜色值：

| 含义名 | 用途 |
|---|---|
| `primary` | 本计算器最重要的结果，通常只有一项；主题色加粗，与链接略有区别 |
| `success` | 数值明显有利 |
| `warning` | 需要留意的不利倾向 |
| `error` | 明显不利，或无法运行 |

用法：`calc.value(文本, 单位, 含义)`、`ui.number(名称, 单位, 含义)`、`ui.eut(数值, 含义)`。消耗量、输入量、中间量不因为“是消耗”就上色。`calc-num-*` 是旧写法，改到时换掉。含义名与提示的级别（`error`、`warning`、`success`）一致。

## 输入控件

- **选项是物品或流体时，下拉框和搜索框必须带图标**。用 `calc.options(entries, version)` 从记录键值生成；单个选项用 `calc.option`。
- 显示名取记录里的游戏名称，不自行起名。
- **输入框的单位写到控件自身**：`number` 用 `unit = 'L'`；`searchPairs` 的 `unit`、`searchRecords` 的 `columns[].unit` 同理。字段标题只写名称，不再拼 `(L)`；只有没有 `unit` 设置的控件才把单位写在标题括号里。
- **switch（toggle）只用于模式切换，选项鼓励配一个 FA6 图标**：只有会切换参数组合的模式选择（如“自定义维持量 / 最优化”）用 switch；选项 `label` 允许 HTML，用标准库 `ui.fa6('sliders')` 生成 Font Awesome 6 solid 图标（返回 `<i class="fa-solid fa-sliders" aria-hidden="true"></i>`），如 `{ value = '自定义维持量', label = ui.fa6('sliders') .. ' 自定义维持量' }`。不要手写旧的 `fa fa-…`。
- **只有两项的 `select` 必须改成 `radio`；二值条件也用 `radio`**：`ui.input.select` 的选项只有两项时，改用 `ui.input.radio{ default = …, options = … }`，尤其是“是/否”类；只表示一个条件成立不成立的 switch（如“仅含所选要素”）同样改成 radio。选项数会随数据变化的，按实际选项数选择控件。
- **选项不要写“使用/不使用”**：把参数标题写明，选项精简成“是/否”等词（如标题“仅使用所选无人机”，选项“是/否”）；不要让用户读一个长句才看懂两个选项。

## 结果区

- **提到物品或流体，一律显示图标和链接**：`calc.item(记录或名称)`。不手写 `[[名称]]`，不手拼 `[[File:…]]`。
- 表格使用中性表头（`ui.table()` 已带）。整句的状态说明走下面的异常与提示，不手写。
- **对齐**：列表头居中；行表头靠左；两列键值表的值列一律靠右（文字值也一样，都用 `class="calc-cell-value"`）；多列数据表的数值列靠右、文字列靠左；数据格不居中；不给个别行单独加内边距。宽屏不折行的短项目名用 `class="calc-label"`。
- 图表沿用 `MediaWiki:Common.js` 里的 ECharts 主题，跟随深浅色，不写死字色。
- **二维函数曲线图用公共库的 `ui.curveChart{}`**：传入 `x = { name = '距离 (m)', min = 0, max = 64 }`、`y = { name = '耗电 (AE/t)' }`、`f = function(x) return … end`；也可以直接传已经采样好的 `data`（`{ {x, y}, … }` 或 ECharts 点项），采样和情景计算留在计算器里。可选 `samples`（默认 101）、`height`（默认 300）、`tooltip = function(x, y) … end`、`mark = { x = 当前值 }`、`sci = true`（坐标轴科学计数法）、`grid`、`nameGap`、`smooth = false`。返回 `async-echarts` HTML，赋给结果变量（`[V.chart] = ui.curveChart{…}`，视图里 `V.chart:text()`）。它只负责单条曲线的最终绘图；多序列、双轴等专用图不在标准库里。
- ECharts 的 Tooltip 样式由 `MediaWiki:Common.js` 的 `chartTheme` 统一复用 Hint 的 OreUI 外框和 `gtnh-hint-body` 正文样式；计算器只设置 `trigger`、`axisPointer` 和逐点内容，不单独写背景、边框、字体或阴影。

## 异常与提示

结果面板标题下有提示区，内容由公共库生成。`compute` 里只用下面四个函数，不自己拼提示文字：

| 函数 | 用在 | 效果 |
|---|---|---|
| `ui.abort(说明, 控件名)` | 这组输入没有结果（如燃料注入过少） | 停止计算；数值格显示“—”；提示 `error`；控件标红 |
| `ui.need(值, 名称)` | 依赖的数据没读到（查库失败、无配方） | 停止计算；提示“没有读到…，请稍后重试”和“重试”按钮；不缓存、不预渲染 |
| `ui.error(说明, 控件名)` | 有结果，但机器无法运行 | 照常显示结果；提示 `error` |
| `ui.warning(说明, 控件名)` | 有结果，但需要留意 | 照常显示结果；提示 `warning` |

- 控件名可省略；给出时对应控件标红，说明只在提示区显示一次。
- 单个输入框的取值范围写在控件声明的 `min`、`max`、`integer` 里。脚本在提交前检查：有误时**不请求**，保留用户填的内容，在控件下方说明，旧结果调淡、旧提示收起；不再弹窗，也不改回旧值。数字框清空后提示“请输入数值”，默认值本身为空的数字框除外。
- 其余 Lua 错误按程序故障处理：提示“计算程序出错”，附原始错误信息，不缓存。请求失败（网络、接口）由脚本提示，旧结果调淡，可重试。
- 判断办法：问“用户改一下输入能不能解决”。能，用 `abort`、`error`、`warning`；数据问题用 `need`；其余是程序的事。

## 文字

- 标题、面板小节标题一律纯文字：不带括号说明，也不放链接、物品图标或 HTML；`ui.title()` 只传文字。物品链接放在后续正文作主语，如“{{Item|设备}}每 1 秒产出一次{{Item|产物}}。”
- 说明从简：条目页已经写明的机理不在计算器里重复；不写推导过程和口语提示。
- **提示、警告尽量写成问号提示（Tooltip），不另设常驻框**：
  - 能挂在具体字段、数值或术语上的说明、提醒和警告，尽量用**问号提示** `ui.hint(文字, 提示)`（模板 `{{Hint|文字|提示}}`，模块 `模块:Hint`，零件脚本用 `GTNHHint.html(文字, 提示)`）：文字带虚线下划线和右上角的问号，鼠标停留弹出灰机提示框。可以提前告知的条件（如“为 0 时不输出”“停机后有余液”）也写在对应字段上。只注在具体的词语或字段标签上，**不注在面板标题、小节标题上**；找不到合适位置就在正文里写一个关键词（如“计算依据”“图例”）再注释。提示里可用 `<strong>`、`<br>`、`<a href>`，不解析 wikitext。样式在 `零件:HuijiTooltip.css`（`.gtnh-hint`）。
  - 只有随当前计算结果出现、必须立即看到的提醒或阻止继续的错误，才保留 `ui.warning`、`ui.error`、`ui.abort`（琥珀、红色警示框）。不能把输入错误、没有结果的原因藏进 Tooltip。
  - `ui.note`、`.calc-note`、`.calc-hint` 不再用于新写的说明或静态警告；旧模板在后续需要改到时再按这条规则处理，只有结果相关的消息留在可见框。
- 作物类计算器的种子统一称为「种子名（等级 n）」，名称由 `模块:CropsNH` 的 `seedLabel(crop)` 提供，搜索框选项用 `CropsNH.optionsJSON` 或同一函数，不在各计算器里自己拼。
- 公式用 `{{math}}`，页面自己加载 `{{#html:MathJax3}}`。删除计算器里的说明框之前，先看其中有没有条目页依赖的加载项。

## 数据与模块拆分

- **一个计算器一个模块**：搜索、数据读取、配方索引等都写在 `模块:Calculator/名称` 里，不拆成 `/数据`、`/搜索`、`/配方索引` 这类子模块。只有体量很大的生成数据（如 `按要素生成玩家名/短名索引` 的哈希索引）单独成模块，用 `mw.loadData` 读取。
- **不手写游戏数据**：配方、物品名、要素名、实体与掉落都读数据库（`模块:Database`、`模块:实体`、`calc.ingredients`），不在模块里抄一份。显示名取数据库里的游戏名称，不手写中文名。
- 数据库里没有所需的数据时，先请用户用 GTNH-Dumper 导出，再改读数据库；不把版本写死的表搬进模块当作长期做法。现有的 `极限工业温室`（作物产出均值）和 `魔力附魔台`（附魔权重、等级、冲突）仍是写死的数据，属于待改项。
- 计算器选定的对象是生物时，用 `模块:实体` 的头像（`headFile`）做选项图标，用全身图（`imageFile`）做结果展示。
- 合并或删除子模块前，用 Lua 控制台把新旧模块对同一组输入的输出逐项比对，并在模板页确认渲染无误，再删旧模块；旧内容备份到任务日志。

## 性能

- `ui.define` 已包含结果缓存、查询缓存和首屏预渲染；不走版式函数的计算器自己调用 `calc.cachedResponse`、`calc.withCachedQueries`、`calc.prerender`。

## 改写与核对

- **改写旧计算器时核对算法和标签**：对照源码或数据，不照抄旧表。旧页面里出现过单位、标签和消耗条件写错的情况。删掉的说明要告诉用户。
- **保存前先在 Lua 控制台试跑模块**（控制台里 `p` 是待保存的代码，`mw.log(p.page(mw.getCurrentFrame()))` 应能生成完整卡片）。
- 在模板页（`模板:Calculator/名称?debug=1`）核对：浅色和深色、手机宽度（375px 不应横向滚动）、切换电压等级和时间单位、会触发 `abort`、`error` 的输入和超出范围的输入。改动影响条目排版或公式时再打开条目页。
- **改公共库之后，把引用它的计算器逐个实际算一遍**（搜索 `require('Module:Calculator')`）。函数签名改了，调用处要一起改；保存成功和清缓存成功都不代表页面能算出结果。
- 改了公共样式或公共库后，给嵌入计算器的条目页清缓存（`insource:"Calculator/"`），一次几页、分批进行，接口对清缓存限速。

## 收录与命名自检

- 计算器模板叫 `模板:Calculator/名称`，模块必须叫 `模块:Calculator/名称`；通用计算器都登记在 `模块:Navbox/计算器`（嵌在 `模板:Navbox/Utilities`）和 `模板:Calculator` 的一览里。独立的 JS 零件（如机器产速计算器）不收。
- `模块:Calculator/收录检查` 在计算器模板页上自动加分类：模板与模块名称不一致 → `分类:模板与模块名称不一致的计算器`；没有登记进导航 → `分类:未收录进导航的计算器`。经 `ui.define` 或 `模板:Calculator` 外壳生成的计算器自动检查；手写模板在末尾写 `{{#invoke:Calculator/收录检查|check|Calculator/名称}}`。
