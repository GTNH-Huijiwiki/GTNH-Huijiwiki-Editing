---
name: gtnh-wiki-editing
description: 编辑 GTNH 中文维基（gtnh.huijiwiki.com）时使用：自动化编辑流程与权限、维基数据库与条目模板的技术现状、推荐编辑规范，以及配套的编辑者版 wiki.py。
---

# GTNH 中文维基编辑

如果你是在维基上看到本页面，请到 GitHub 仓库按[新手上手](https://github.com/GTNH-Huijiwiki/GTNH-Huijiwiki-Editing#新手上手)安装此技能。

本技能面向两类读者，各文件中都会标明每一节适用于谁：

- **编辑者**：写条目、改页面，可能借助脚本或 AI 代理批量编辑。
- **维护者**：维护数据库（`Data:` 页面）、条目模板、Lua 模块、导航数据表或零件。

维护者同样需要遵守编辑者的全部约定。

## 文件导航

| 文件 | 内容 | 主要读者 |
|---|---|---|
| [自动化编辑流程](references/automation.md) | Authkey 与账号、编辑工具、[拉取英文维基对照](references/automation.md#英文维基镜像)、标准流程、缓存与核对、GitHub 仓库与自动化 | 编辑者、维护者 |
| [维基技术现状](references/wiki-tech.md) | 灰机 MongoDB、`Data:` 数据库与版本、查询模块、条目模板与数据库的关联 | 维护者为主，编辑者了解即可 |
| [模板与模块维护](references/templates.md) | 模板和模块的文档写在哪里、如何编写和核对 TemplateData | 维护者 |
| [计算器规范](references/calculators.md) | 计算器的结构、输入控件、结果区的对齐与物品展示、文字与核对 | 编辑者、维护者 |
| [前端零件规范](references/gadgets.md) | 平台限制、组件开发、深浅色主题、加载策略、编写细节与上线流程 | 维护者 |
| [推荐编辑规范](references/style.md) | 事实核查方法、沙盒测试、数据库联动模板、条目要点、机制叙述页面的页首模板（Version、AIGC、条目/Infobox）、写作风格（历史章节、AI 生成内容、参考英文维基）与维护规范 | 编辑者、维护者 |
| [同步英文维基](references/enwiki-sync.md) | 判断有效新增、按本站结构与条目模板合并、状态页的审计与维护、事实核对、脚注与图片搬运 | 编辑者、维护者 |
| [更新历史回读规范](references/history.md) | 写某页面或主题的历史、给更新历史写注释、迁移手写历史：默认做法、主题优先的步骤、写入方法、重要度标准、写注释的补充要求、手写历史与正文的处理、自检与交接；数据结构与注释写作规范见 [Project:历史重构](https://gtnh.huijiwiki.com/wiki/Project:历史重构) | 编辑者、维护者 |
| [scripts/enwiki_status.py](scripts/enwiki_status.py) | 比对同步状态页与英文镜像，按实际核对范围改状态页 | 编辑者、维护者 |
| [scripts/history_lint.py](scripts/history_lint.py) | 检查更新历史注释（Data:History/Notes）的链接、系列总称、涉及页面、文风与图标；规范见[Project:历史重构](https://gtnh.huijiwiki.com/wiki/Project:历史重构)的“注释写作规范” | 编辑者、维护者 |
| [scripts/history_notes.py](scripts/history_notes.py) | 按决定文件新增或修改更新历史注释：默认预览，写入前备份、写入后回读；用法见[更新历史回读规范](references/history.md#写入注释) | 编辑者、维护者 |
| [scripts/wiki.py](scripts/wiki.py) | 编辑者版命令行工具：拉取、预览、保存、清缓存、查询数据库、下载和上传文件，以及只读拉取英文维基 | 编辑者、维护者 |

## 最短路径

**编辑者**：

1. 按[自动化编辑流程](references/automation.md#工作区)克隆本仓库作为工作区，用浏览器的 [Cookie](references/automation.md#复制浏览器登录状态) 登录（普通编辑不需要 Authkey）。
2. 每个任务先在仓库里 `git pull --ff-only` 更新技能，建立[任务日志](references/automation.md#任务日志)文件夹；每次编辑都走「拉取 → 修改 → 预览 → 保存 → 清缓存 → 核对」，新工作区的第一个任务要先经用户确认才保存正式页面，见[标准流程](references/automation.md#标准流程)。
3. 写任何事实之前，按[推荐编辑规范](references/style.md#事实核查)核查：先查线上数据库，拿不准就看源码，大规模核对用本地导出。

**维护者**：新建或维护模板、模块时先读[模板与模块维护](references/templates.md)。通用模板和模块的文档必须写在各自的 `/doc` 子页面。供编辑者调用的模板必须提供 TemplateData。改动任何读取数据库的模板或模块之前，先读[维基技术现状](references/wiki-tech.md)，弄清数据来自哪个 `Data:` 页面、由哪个模块查询、会影响哪些条目；改动前端脚本、样式或零件之前，先读[前端零件规范](references/gadgets.md)；新增或修改计算器之前，先读[计算器规范](references/calculators.md)。

## 总原则

- 线上维基是唯一的事实来源：先读线上当前内容，再在它的基础上修改。
- 数据库每个版本都有人持续上传和维护。不要凭记忆假设当前版本和数据结构，动手前先查[当前数据版本](https://gtnh.huijiwiki.com/wiki/Project:Database)。
- 内容以游戏数据和源码为准，不臆断；查不到依据时，请用户提供源码仓库或本地导出，而不是凭推测写进页面。
- 账号、密码、Authkey 和令牌不得写进页面、提交记录或日志。
