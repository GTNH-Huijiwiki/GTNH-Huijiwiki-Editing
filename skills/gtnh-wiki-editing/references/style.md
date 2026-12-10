# 推荐编辑规范

返回[技能首页](../SKILL.md)。本页讲两件最要紧的事：**怎样核查事实**，以及**维基上最重要的数据库联动模板**。条目的具体写法以条目模板的文档为准，这里只列要点。

## 事实核查

适用：所有编辑者。

写进页面的每个数字、配方和机制，都要能指出它来自哪份数据或哪段源码。不知道就去查；查不到依据就不写，并说清楚缺什么证据。AI 代理不得凭记忆或推测补全事实。

### 第一步：查线上数据库

物品、配方、矿辞、材料、任务、维度等导出数据都在线上数据库里，先用简单的查询核对。最省事的办法是用 [scripts/wiki.py](../scripts/wiki.py) 的 `lua` 命令，在 Scribunto 控制台里调用现成模块。它不需要登录，也不会保存任何页面。

**大部分查询函数都支持批量查询，要查多个对象时一定先用批量写法。** 每次 `lua` 调用的高开销函数次数有上限（100 次），循环里逐个查询很快就会超限，报 `too many expensive function calls`，只能拆成很多次调用；批量查询把多个条件合并成一次或几次数据库聚合，既快又不容易超限。

| 函数 | 批量写法 | 返回 |
|---|---|---|
| `Module:Recipe` 的 `query` | `query{query={条件1,条件2,…},version=…}`，每个条件含 `output`/`input`、`type` | 与条件一一对应的结果组，查不到的位置是空表 |
| `Module:Database` 的 `queryIngredients` | `translatedNames={…}` 或 `keys={…}` 填多个值 | 以 key 和中文名为索引的物品映射 |
| `Module:Database` 的 `queryIngredientsAdvanced` | 同一字段填多个值时按“或”匹配，不同字段按“且” | 同上 |
| `Module:Database` 的 `queryMaterialsByNames` | `{'英文注册名1','英文注册名2',…}` | 以注册名为索引的 GT 材料表 |

```bash
# 一次查多个物品的 key 和所属模组
python wiki.py lua "local D=require('Module:Database'); for key,item in pairs(D.queryIngredients{translatedNames={'粗氮冰','氧气管道','无尽板'}}) do if key==item.key then mw.log(key,item.translatedName,item.mod) end end"

# 名称记不准时模糊搜索，可同时给多个关键词
python wiki.py lua "local found=require('Module:Database').queryIngredientsAdvanced{translatedNames={'氧气罐','氧气压缩机'},nameFuzzy=true,limit=20}; for key,item in pairs(found) do if key==item.key then mw.log(key,item.translatedName) end end"

# 一次查多组配方：每个条件指定产物和配方类型，结果与条件按位置对应
python wiki.py lua "local qs={{output='UEV机械方块',type='组装机'},{output='UEV机械方块',type='有序合成'},{output='UEV机器外壳',type='组装机'}}; for i,g in ipairs(require('Module:Recipe').query{query=qs}) do mw.log(qs[i].output,qs[i].type,#g,g[1] and g[1]['固体输入1']) end"

# 同样的批量查询加上 version，对比旧版本数据库
python wiki.py lua "local qs={{output='UEV机械方块',type='组装机'}}; for i,g in ipairs(require('Module:Recipe').query{query=qs,version='legacy'}) do mw.log(qs[i].output,#g,g[1] and g[1]['固体输入1']) end"

# 一次查多种 GT 材料（英文注册名）
python wiki.py lua "for name,m in pairs(require('Module:Database').queryMaterialsByNames{'Infinity','TranscendentMetal','Bedrockium'}) do mw.log(name,m.LocalizedName) end"
```

条件很多时（例如十几个电压等级的全部配方），先在 Lua 里用循环拼出条件表，再交给一次批量查询，不要在循环里逐个调用查询函数。代码较长时写进任务日志文件夹里的 `.lua` 文件，用 `python wiki.py lua -f 文件` 运行。单个对象的详细信息仍可用单查函数，例如 `require('Module:Database').queryMaterial('氮')` 查中文名对应的材料及其各形态。

也可以把一段模板调用写进文件，用 `python wiki.py preview -f 文件` 看渲染结果，例如 `{{Recipe|output=氧气管道|type=压模机}}`；或者直接写到[自己的沙盒](#在沙盒里测试)里保存后查看。

查询时注意：

- **配方要按类型查**：不指定类型的查询不保证返回所有类型的配方，不能据此断定“没有配方”。配方类型名见[模块:Recipe/MachineMapping](https://gtnh.huijiwiki.com/wiki/模块:Recipe/MachineMapping)。
- **同名物品**：同一个中文名可能对应多个物品，例如不同储量的氧气罐、任务占位物品，要用 `@物品key` 精确指定。
- **数据版本**：查询默认使用 `default` 数据库，核对其他版本时要显式指定版本，见[维基技术现状](wiki-tech.md#数据库版本)。

### 第二步：拿不准就看源码

数据库里只有导出的结果。机制、公式、数值规则、触发条件，都要看源码才能确定。

- 遇到数据库回答不了的问题时，**必须请用户把相关仓库克隆到本地**再查，例如 GTNewHorizons 组织下的 [GT5-Unofficial](https://github.com/GTNewHorizons/GT5-Unofficial)、[Galacticraft](https://github.com/GTNewHorizons/Galacticraft)、[NewHorizonsCoreMod](https://github.com/GTNewHorizons/NewHorizonsCoreMod)，以及对应的附属模组仓库。AI 代理要明确告诉用户需要哪个仓库、为什么需要；在拿到源码之前，不给出结论。
- 以与当前整合包版本对应的源码为准，注意区分开发分支和已发布版本。
- 引用源码时，在页面中用 `<ref>` 注明文件和方法。

### 大规模核对：用本地导出

需要核对成百上千条物品或配方时（例如检查一整类条目、生成统计表），**必须请用户先用 [GTNH-Dumper](https://github.com/GTNH-Huijiwiki/GTNH-Dumper) 在游戏内导出一份数据到本地**，再用脚本批量查询本地导出文件。不要对线上数据库发起大量查询：每页的 Lua 执行时间有上限，大量请求既慢又容易超时。导出方法和目录约定见[工具链的说明](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Toolchain)。

### 写进页面之前

- 从旧版本页面、社区讨论、英文维基搬来的内容，要先按上面的方法核对，并注明来源和时效（英文维基的写法见[参考英文维基](#参考英文维基)）。
- 只在某个版本成立的内容（引入、移除、改动、旧版限制），写进[历史章节](#历史章节)，正文只写当前版本的事实。

## 在沙盒里测试

适用：所有编辑者。

`Project:沙盒/<你的用户名>/` 下的页面可以**自由创建、修改和删除**，用来试写条目、试用模板、测试脚本的保存流程，不需要事先征求同意，也不会影响正式条目。例如 `Project:沙盒/张三/火箭草稿`。拿不准写法时，先在沙盒里写好、看过渲染结果，再搬到正式页面。

## 数据库联动模板

适用：所有编辑者。下面这几个模板直接读取线上数据库，是写条目时最常用的工具，使用前先读一遍各自的模板文档：

| 模板 | 用途 |
|---|---|
| [模板:条目](https://gtnh.huijiwiki.com/wiki/模板:条目) | 条目页的统一框架，汇总各条目类型、通用规则和校验提示，见下文[条目要点](#条目要点) |
| [模板:Item](https://gtnh.huijiwiki.com/wiki/模板:Item) | 在正文中显示物品、方块、维度的图标、名称和链接；重名时用 `@物品key` |
| [模板:Recipe](https://gtnh.huijiwiki.com/wiki/模板:Recipe) | 按配方类型、输入或输出查询并绘制配方 |
| [模板:IconList](https://gtnh.huijiwiki.com/wiki/模板:IconList) | 以配方槽位的样式列出一组物品 |

所有与数据库联动的模板和模块都在[分类:支持数据库的模板或模块](https://gtnh.huijiwiki.com/wiki/分类:支持数据库的模板或模块)中，需要其他功能时先到这里找。

## 条目要点

适用：所有编辑者。完整规范以[模板:条目](https://gtnh.huijiwiki.com/wiki/模板:条目)及各类型模板（如[条目/可获得对象](https://gtnh.huijiwiki.com/wiki/模板:条目/可获得对象)）的文档为准，这里只列最常出错的几点：

- 页面名就是对象的精确中文名，需要消歧义时加全角括号后缀，例如“锻造锤（机器）”。
- 副关联的每个中文名都要建立重定向指向本条目。
- 注释、导航等通用章节自动生成，不要手写。
- 页首的校验提示要逐条处理，代码含义见模板文档的“校验分类”。
- `索引-内容版本` 填你实际核对过的游戏版本。
- 版本变动一律写在 `章节-历史`，写法见[历史章节](#历史章节)。

## 机制叙述页面

适用：所有编辑者。机制、综述、系统介绍这类不对应某个具体物品的页面（例如[污染](https://gtnh.huijiwiki.com/wiki/污染)、[神秘时代](https://gtnh.huijiwiki.com/wiki/神秘时代)、[矿脉与矿石](https://gtnh.huijiwiki.com/wiki/矿脉与矿石)），一律在页首使用下面这几个模板，不要用手写的提示框或自制表格代替。顺序固定：

```
{{Version|2.9.0}}
{{翻译来源|…}}
{{AIGC|…}}
{{条目/Infobox
|属性-英文名=Pollution
|属性-来源模组=[[Gregtech]]
|属性-源代码=[https://github.com/GTNewHorizons/GT5-Unofficial/blob/master/… Pollution.java]
|属性-英文维基=[https://wiki.gtnewhorizons.com/wiki/Pollution Pollution]
|信息-页签内容=[[File:污染-终极雾霾.png]]<div class="infobox-caption">污染超过700万时的效果</div>
}}
'''污染'''是……
```

`{{Version}}` 和 `{{条目/Infobox}}` 每个页面都要有；`{{翻译来源}}` 只在参考了英文维基时写；`{{AIGC}}` 只在满足下面的条件时写。

- **`{{Version}}`**：页首声明这一页的内容核对于哪个游戏版本，例如 `{{Version|2.9.0}}`。模板会把落后于最新版本的页面归入“可能过时”分类，所以版本号必须是你实际核对过的版本，不要为了消掉提示随手改。模组页面要写 `source`（如 `{{Version|0.2.0p27|source=ph}}`）；内容已经不再适用时写 `deprecated=失效版本`，不知道从哪个版本起失效写 `deprecated=未知`。不填版本会被归入“未注明内容版本的页面”。它与[历史章节](#历史章节)里的 `{{VersionLabel}}` 不同：`Version` 只在页首出现一次，说明整页适用于哪个版本；`VersionLabel` 只在历史章节里标注某项变动发生的版本。各参数与比较规则见[模板:Version](https://gtnh.huijiwiki.com/wiki/模板:Version)。
- **`{{AIGC}}`**：机制页面最容易出现 AI 撰写的主观内容（机制总览、玩法建议、评价），这类页面在人工校对前必须加上，并写明哪部分由 AI 撰写、核对到什么程度，例如 `{{AIGC|本页由 AI 重写为机制总览，细节在各机制页面中按源码核对，待人工校对}}`。只有某一章节由 AI 撰写时，把模板放在该章节开头，不要放在页首。校对完成后移除。判断标准见[AI 生成内容](#ai-生成内容)。
- **`{{条目/Infobox}}`**：给没有关联物品的主题绘制信息框，放在正文开头。所有属性都是手工填写的单个值，未填不显示，不查询数据库。这类页面应填写 `属性-英文名`、`属性-来源模组`、`属性-源代码`（闭源写“（闭源）”）和 `属性-英文维基`；有代表图片时放进 `信息-页签内容`，用 `<div class="infobox-caption">` 写说明。值里的字面逗号写成 `\,`，并列内容用“ / ”分隔。有对应物品的页面用[模板:条目](https://gtnh.huijiwiki.com/wiki/模板:条目)及其类型模板，不要用本模板。完整参数见[模板:条目/Infobox](https://gtnh.huijiwiki.com/wiki/模板:条目/Infobox)。

## 写作风格

适用：所有编辑者。

- 物品、方块、维度一律用 `{{Item}}`，不要只写纯文字名称。不要轻易使用nolink参数，正常保留应有的物品红链，等待未来创建即可。不要认为红链是一种警告或错误，它是积极的待创建标记。
- 创建图片时，尽可能使用靠右的缩略图（并附有文本描述），并与{{clear}}模板积极配合。缩略图在文档中的位置应该位于章节首，随后才是文字，这样它能自然地浮动在页面右侧。Gallery模板是创建并列的图片集合的可选项。
- 描述绑定了数据库的对象（物品、结构、维度等）使用“条目”模板；新条目要加进所属导航，做法见[维基技术现状](wiki-tech.md#分类关联与导航)。

### 语体：书面百科体，禁止口语化

正文、简介、章节标题、表格说明和脚注一律用书面的百科体，不得出现口语、俗语和比喻。这是硬性要求；编辑页面时遇到旧页面里的口语写法，鼓励顺手改掉。

- **不用口语动词和拟人说法**：不写“喂饱”“喂给”“塞进去”“打进来”“冒出来”“搬空”“扣”“吃”“吐”“带在身上”“自己转圈”“够不着”这类说法。机制描述用准确的书面动词：补充、输入、输出、输送、转移、命中、触发、产生、消耗、绑定、放置、取回。
- **不用比喻代替机制**：不写“一扇窗口”“蓄水池”式的类比来替代对实际行为的描述；先写清实际行为，必要的类比只能作补充。
- **不用口语化的疑问词和语气词**：标题与正文都不写“怎么”“什么”“咋”“就能”“就会”“其实”“挺”“蛮”“一下”等；标题写“方式”“机制”“说明”。不对读者称“你”“我们”，不写“小心点”式的口头叮嘱，需要提醒时写成陈述句。
- **不用口语化的流程叙述**：步骤用多级标题或有序列表组织，措辞中性，不写“先……然后……接着……”式的口头指引。
- **句子完整、主语明确**：不省略主语，不用“它”连续指代多个对象，不用“这个”“那个”指代前文的整句。

写完后必须把正文从头到尾通读一遍，不能只搜索禁用词。搜索只能抓到已知的词，口语化往往出在没有列入清单的动词和比喻上。通读时对每个动词问一句：这个词能不能原样出现在百科条目里。

### 历史章节

正文描述当前版本的事实，版本变动只写在历史章节（条目页为 `章节-历史`）。

- **版本标记**：涉及版本时只能用 [模板:VersionLabel](https://gtnh.huijiwiki.com/wiki/模板:VersionLabel)，标签内只写版本号，例如 `{{VersionLabel|2.9.0}}`；“及以后”“以前”等说明写在模板外。`{{Label|2.9.0}}` 这类用通用标签写版本号的写法不规范：Label 无法索引到版本表，也不会链接到对应的更新日志。遇到时改成 VersionLabel 并移进历史章节。
- **正文不出现版本号标记**：VersionLabel 只能出现在历史章节。条目模块会把在历史章节以外使用版本标签的页面归入[分类:在历史章节外使用版本标签的页面](https://gtnh.huijiwiki.com/wiki/分类:在历史章节外使用版本标签的页面)。数据查询的 `version` 参数、文件名、旧版页面链接不算版本标记。
- **正文不写变动**：“改为”“已经变动”“新版本已经……”“旧版本曾经……”这类夹杂在正文里的新旧对比都不规范。正文直接写现在是什么；以前是什么、何时变的，移进历史章节。编辑页面时遇到这类写法，鼓励顺手改掉。
- **格式**：历史章节统一写成无序列表，每一项以 `{{VersionLabel|版本号}}` 开头，后面用自然的句子叙述这个版本的变动；同一版本有多项变动时可以写成多句，或在该项下用二级列表。
- **顺序**：按版本**从新到旧**排列，最新的版本写在最上面。
- 变动有源码或 PR 依据时，用 `<ref>` 注明。

```
|章节-历史=*{{VersionLabel|2.9.0}}UEV 机械方块的材料由基岩板改为无尽板。<ref>[https://github.com/GTNewHorizons/NewHorizonsCoreMod/pull/1916 NewHorizonsCoreMod#1916]</ref>
*{{VersionLabel|2.8.0}}加入游戏。
```

### AI 生成内容

- 用 AI 大规模生成了**实质性的主观内容**（介绍、评价、玩法建议、指南等）时，在经过人类审查之前，必须在页面加上 `{{AIGC}}`，可以附一句说明，例如 `{{AIGC|指南章节由 AI 撰写，待人工校对}}`。页面会自动归入“分类:AIGC”，用法见[模板:AIGC](https://gtnh.huijiwiki.com/wiki/模板:AIGC)和[机制叙述页面](#机制叙述页面)。条目页写在 `章节-页眉-尾` 中。人工审查确认后再移除。
- 只是接通数据库引用、批量创建不含主观内容的模板或条目框架（例如只填关联对象，由模板自动生成章节），不算 AIGC，不需要加。
- 如果你是 GPT 家族的模型：发布前请务必了解并检查是否存在**过度防御性写作**，例如堆砌免责声明和“不代表”“不可以认为”等限定词、反复提醒风险、为了不出错而写得含糊其辞。事实已经核实的地方就直接陈述；确实不确定的地方，按[事实核查](#事实核查)去查证，而不是用模糊措辞带过。
- 如果你是 Claude 家族的模型：请注意不要在文章内使用「」引号，请使用诸如“”的标准的标点符号。

### 参考英文维基

- GTNH 官方英文维基：[wiki.gtnewhorizons.com](https://wiki.gtnewhorizons.com/)。翻译或参考英文维基时，同样要按[事实核查](#事实核查)核对数据，英文维基的内容也可能过时。
- 拉取页面源码、批量对照和查看英文页的改动，用 `wiki.py` 的[英文维基镜像](automation.md#英文维基镜像)：`python wiki.py pull --en 标题`。同步旧译文时，如果 `翻译来源` 的链接带 `oldid`，用 `python wiki.py diff --en 标题 --since 该oldid` 看原文改了什么。
- 脚本没覆盖的查询（只读，不需要 Authkey），用 `curl` 或 Python 的 `urllib` 请求它的 MediaWiki API `https://wiki.gtnewhorizons.com/w/api.php`：

  ```bash
  # 页面源码（wikitext）
  curl -sL "https://wiki.gtnewhorizons.com/w/index.php?title=Rockets&action=raw"
  # 搜索标题
  curl -s "https://wiki.gtnewhorizons.com/w/api.php?action=query&list=search&srsearch=oxygen&format=json"
  # 章节锚点
  curl -s "https://wiki.gtnewhorizons.com/w/api.php?action=parse&page=Nanochip_Assembly_Complex&prop=sections&format=json"
  # 最新版本号
  curl -s "https://wiki.gtnewhorizons.com/w/api.php?action=query&prop=revisions&titles=Rockets&rvprop=ids|timestamp|user&format=json&formatversion=2"
  # 图片地址
  curl -s "https://wiki.gtnewhorizons.com/w/api.php?action=query&titles=File:Rocket.jpg&prop=imageinfo&iiprop=url|size&format=json&formatversion=2"
  ```

  标题里的空格用下划线；Windows 上用 Python 解析输出时设置 `PYTHONIOENCODING=utf-8`。
- 把英文维基的更新合并进已有中文页面时，按[同步英文维基](enwiki-sync.md)的要求做。
- 页面翻译或参考了英文维基时，在页首加上 [模板:翻译来源](https://gtnh.huijiwiki.com/wiki/模板:翻译来源)：`{{翻译来源|[https://wiki.gtnewhorizons.com/wiki/Rockets Rockets]|译者|时间=2026-11-07}}`。第一个参数是原文链接和标题，第二个参数是译者（可省略），`时间` 是最后一次同步的日期，格式为 `YYYY-MM-DD`。条目页写在 `章节-页眉-尾` 中。
- 超过 90 天没有同步，或者没填 `时间`，模板会提示内容可能过时，并把页面归入[分类:可能需要同步的页面](https://gtnh.huijiwiki.com/wiki/分类:可能需要同步的页面)。重新对照原文更新后，记得同时更新 `时间`。
- 条目信息框里的 `属性-英文维基` 填英文维基中对应条目的链接。

## 维护者规范

适用：维护者。

- 模板的说明与示例写在模板页的 `noinclude` 区域；如果示例会让模板嵌入自己，就先用 `<pre>` 写出源码。草稿放在 `Project:沙盒/<用户名>/…` 下。
- Lua 模块的输出要确定、可重复；能在服务端渲染的内容，不要依赖前端脚本。
- 新建零件默认保持禁用；只需要样式时不要引入 JavaScript。零件先检测稳定的入口元素再加载，同一份样式只放一处；读取 `Data:` 页面失败时显示简短提示，并在有默认数据时继续可用。
- 大型、客观的数据放在 `Data:` 页面；界面文字和少量标签留在零件或模块里。
- 修改公共模块或数据表前，先在几个代表性页面上预览；保存后清除这些页面的缓存并核对。数据结构或版本别名有变化时，同步更新 [Project:Database](https://gtnh.huijiwiki.com/wiki/Project:Database)。
