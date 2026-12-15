# 参考功能与验证范围

本项目参考 [dsh-context](https://github.com/bowenliang123/dsh-context) 的信息组织方式，使用独立的 Python 日志解析器和 HTML / CSS / JavaScript 页面。没有打包 DSH 的程序、图标、文案或任何人的会话。

## 已核实的参考行为

本机 DeepSeek Harness 桌面配置选中 `dsh-context@0.95.1`。REA 6.7.0 对安装目录内 `package.json`、`lib/client.js`、`lib/index.js` 做了静态分析，命令行完整结果保存在本机临时目录，未随插件分发。

- Evidence ID 为 `ev_7235ad8c5c80dc43d0bc18408bff05412c5ec68e3d067f486f6acc6c7d08ff2a`。
- REA 目录摘要 SHA-256 为 `abdfd59cc0d14434dc823295b5dc0f745245312758c59eec6b82acbf800a11fc`。
- 另以本机包的 README、类型声明和下列 UTF-8 字节偏移作交叉核查。这些定位来自本机直接读取文件。

| 范围 | 静态证据 | 本插件的对应实现 |
| --- | --- | --- |
| 入口 | 包清单的 client 声明，client.js 的上下文洞察文案 336102、命令 378555、侧栏引用 399298 | 技能与桌面右侧本机页面 |
| 跨会话统计 | index.js 的 contextActivity 100180、overview-cache 133880，index.d.ts 的 ActivityDay | 请求按天聚合，热力图、构成、排行与会话筛选 |
| 会话与编队 | index.js 的 contextTimeline 92560、contextHeaders 156903，client.js 的 contextPressure 401484 附近，README 的编队说明 | 用量时间线、压缩事件、可见文本估算、Agent 家族与活动时段 |

**范围限制**  静态分析只覆盖所选文件，847 个其他文件未做语义分析。未执行 DSH 插件，无法从静态结果验证运行中的 UI、价格服务或官方 token 投影。Codex 数据通过本机匿名字段核对、合成测试和独立浏览器交互验证。展示口径、目录边界与差异见 [README](README.md)。
