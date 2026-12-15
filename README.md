# 上下文洞察 · Codex

在浏览器中查看本机 Codex 的用量趋势、各次请求的上下文变化和 Agent 协作。可以独立运行 macOS App，也可以从 Codex 技能或终端启动。

## 获取源码

```sh
gh repo clone Feem/codex-context-insights
cd codex-context-insights
```

## 从 macOS 桌面打开

在安装了 Command Line Tools 和 Python 3.9+ 的 Mac 上执行以下命令。构建脚本会为当前 Mac 生成本地签名的 App，已有同名产物时请另选输出目录。

```sh
bash macos/build.sh
open "build/Codex 上下文洞察.app"
```

可以把生成的 App 移到 `~/Applications/`，再拖入程序坞。打开 **Codex 上下文洞察** 后，默认浏览器会显示实时总览。独立入口没有绑定某一条对话，可从列表选择会话或查看编队。

单击程序坞中的图标即可重新打开网页。右键图标可选择“打开上下文洞察网页”或“退出”。若希望退出后保留图标，在“选项”中选择“在程序坞中保留”。本机服务连续 15 分钟没有请求会自动停止，App 保持运行，再点图标即可重启服务。

## 从 Codex 内打开

在 Codex 对话里输入 **$context-insights 打开上下文洞察**。插件会在支持的桌面端打开右侧浏览器面板，其他客户端可用返回的本机链接。也可以直接问“这段会话的上下文在哪一步增长最多？”或“分析近 7 天的 Token 用量”。

- **总览**支持今天、近 7 天、近 30 天、单日和工作区。点 7 天柱状图或 8 周热力图可切换日期，再点一次取消。前三项用量统计和工具调用、构成与排行随范围变化。趋势图和折线始终展示近 7 天。点击排行项目可筛选会话列表。
- **会话详情**展示整个线程。点时间线柱子看当步输入、缓存、输出、推理和文本分类变化。点“增长最多”定位增幅最大的请求。可切换逐步、逐轮、占用量与增量，查看压缩、模型切换、技能、工具、程序和文件活动。“大输出”按工具返回的估算大小排序。点击事件可定位其后首次上报的用量。
- **Agent 编队**显示本机可关联的父子会话、各自的上下文、累计消耗和请求时间线。点击成员进入详情。没有关联父线程时从可用的最上级开始显示。
- 右上角可切换亮暗主题。设置可隐藏标题、包含系统审核线程、调整自动刷新开关，并按模型填写每百万 Token 的美元单价。配置仅在当前页面生效。

## 安装与卸载

需要支持本地插件市场的 Codex CLI 和 Python 3.9+。插件只使用 Python 标准库及浏览器原生功能。进入本项目根目录运行以下命令。保留这个目录作为市场来源。

```sh
codex plugin marketplace add "$PWD"
codex plugin add context-insights@context-local
codex plugin list --marketplace context-local --json
```

如果现有窗口的技能列表尚未刷新，请新开对话或重启 Codex。此插件使用 Codex 的技能入口和本机页面，没有修改 Codex 的应用文件、主侧栏或输入框。

```sh
codex plugin remove context-insights@context-local
codex plugin marketplace remove context-local
```

## 直接运行

```sh
SCRIPT="plugins/context-insights/scripts/insights.py"
python3 -B "$SCRIPT" summary
python3 -B "$SCRIPT" summary --days 7
python3 -B "$SCRIPT" summary --days 30 --include-reviews
python3 -B "$SCRIPT" start --view session
python3 -B "$SCRIPT" serve --no-titles
python3 -B "$SCRIPT" report
python3 -B "$SCRIPT" report --demo --output demo.local.html
```

`start` 在后台启动，`serve` 在前台启动，可按 Ctrl+C 结束。打开输出的完整本机地址，页面可见时默认每 15 秒检查变更。连续 15 分钟无请求自动退出。可使用 `--idle 1800` 修改空闲秒数。断开后再次调用技能即可。部分沙箱会拦截本机端口，届时可以使用离线报告。用 `--view overview|session|fleet` 指定首屏。终端没有 `CODEX_THREAD_ID` 时，可用 `--thread <会话ID>` 指定；只查当前会话的摘要不会猜测线程。

`report` 生成可以离线浏览的单个 HTML，默认在私有临时文件中保存，指定 `--output` 时只创建新文件。报告默认略去索引中的会话标题，包含会话 ID、模型、工作区目录名、时间、程序名、工具名、文件基名及统计量，仍属私人数据。请勿公开发布。演示可用 `--demo`，完全由合成数据生成，不读真实日志。

## 数据和边界

- 数据来自 `${CODEX_HOME:-~/.codex}/sessions` 下的 rollout JSONL。可用 `--home` 选择其他 Codex 数据目录。未纳入已归档会话、未落盘内容和仅存在于远端的会话。同 ID 多份日志取最后修改的一份。窗口使用最近一次有效上报值，可能滞后于正在生成的内容。
- 当次请求根据 `token_usage_record.usage`、`token_count.info.last_token_usage` 识别与去重。以本机自然日汇总每次请求的时间戳。重复输入和缓存属于累计用量，缓存包含在输入里，推理包含在输出里。活跃会话包含子 Agent。轮次为范围内至少有一次请求的会话轮数。带有继承边界的子线程从边界后累计，保留继承的可见文本用于构成估算。默认排除 `guardian_review` 系统审核线程，可在设置开启。
- 估算费用按各模型的未缓存输入、缓存输入和总输出分别乘以填写的单价。单价缺失不显示该范围的合计费用。无自动联网取价或订阅费用折算。各项均为本地分析，不能作为官方账单。
- 压缩后按替换历史重建可见文本。按每 4 个 ASCII 字符、每个其他字符约 1 Token 估算。不可见的指令、图片、加密内容、计量开销和日志截断都会带来误差。文本构成单独计算，合计可能高于或低于上报量。工具输出按调用 ID 配对，组合执行可能归并。文件操作只展示可识别的代表性文件。技能从显式注入与成功读取 SKILL.md 推测，按轮次和名称去重。
- 只在本机读取日志。面板仅绑定 `127.0.0.1` 的随机端口和随机路径，校验 Host 和来源。不要转发链接。运行时默认使用 `session_index.jsonl` 中的标题，可能含敏感信息，可在启动时用 `--no-titles` 跳过索引。不会向页面返回对话原文、完整命令、工具输出、推理正文或 API 配置。未变化的会话只在内存中缓存派生信息。
- “打开对话”使用本机的 `codex://threads/` 链接，需要系统注册对应协议，若客户端未响应可用旁边的复制按钮取得会话 ID。插件没有加入查看原始消息、编辑系统指令或自动压缩的能力。

## 验证

```sh
python3 -B -m unittest discover -s tests -v
node --check plugins/context-insights/ui/app.js
```

[参考功能与验证范围](REFERENCE.md)

如本机已有 Playwright 和 Chromium，可执行 `node tests/browser.cjs` 跑合成数据交互测试。可用 `NODE_PATH` 指定已安装的 Playwright 所在的 node_modules 目录，用 `CHROME_BIN` 指定 Chrome 可执行文件。插件运行不依赖这两者。
