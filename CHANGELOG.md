# 更新日志

## 0.4.3

### 文档

- README 新增“准备浏览器（`chrome-win64` / `m_chrome.exe`）”一节：说明推荐使用 Chrome for Testing win64 免安装包、手动与 PowerShell 下载解压方式、`BASE_DIR/chrome-win64/<子目录>/chrome.exe` 目录结构、`m_chrome.exe` 自动/手动生成、`BASE_DIR` 与 `chrome-user-data` 配置、路径与启动验证命令，以及常见问题排查。

## 0.4.2

### 新增

- 新增 `msc/browser/AI_GUIDE.md`：给 AI 使用的短操作卡，只保留定位、标准循环、硬规则、错误码速查、输出约定和交接边界，不重复 README 与 `--help` 的参数细节。
- 新增 `msc-browser guide` 子命令：输出 JSON，`guide` 字段为上述 Markdown 操作卡；不连接 Chrome、不依赖 patchright。
- wheel 构建显式包含 `msc/browser/AI_GUIDE.md`，保证安装后仍可读取或通过 `guide` 获取。

### 文档与测试

- README 补充 AI 操作卡文件位置与 `msc-browser guide` 用法。
- 新增测试覆盖 `guide` 独立命令输出与包内操作卡文件存在性。

## 0.4.1

### 安全改进

- `msc.browser` 多标签页默认选择改为保守策略：多个标签页时，如果未显式传 `--tab` 且历史活动页无法按 URL/标题唯一匹配，动作命令返回 `TAB_NOT_SPECIFIED` 或 `TAB_AMBIGUOUS`，不再静默选择第一个标签页。
- `tabs`、`new-tab`、`switch`、`close-tab INDEX` 不要求先确定当前页，可直接执行；`tabs` 无法确定活动页时返回 `active_index: null` 并附带 `hint`。
- `close-tab` 改为必须显式指定 `INDEX`，不再默认关闭当前活动标签页；`BrowserSession.close_tab()` 传入空索引会返回 `BAD_ARGS`。
- 保持 `chrome stop` 为显式进程管理命令，开发约定中明确禁止普通 AI 操作自动调用。

### 文档

- README 补充多标签安全规则、`--tab` 约束和 `close-tab INDEX` 用法。
- README 新增“AI 开发 RPA 的推荐约定”一节：CLI 用于开发/探测，正式流程使用 `MPatchright` / `BaseFlow` 单进程运行；补充流程目录模板、`flow.md` / `HANDOFF.md` 规范、固定 `BASE_DIR` 规则、人工确认边界和暂不引入 MCP/常驻服务的决策。
- 新增测试覆盖多标签选择、歧义/未指定标签页报错、命令选择需求判断和 `close-tab` 显式索引校验。

## 0.4.0

### 新增

- **`msc.browser` 子模块**：给 AI 使用的无状态浏览器 CLI 操控层，与 `msc.patchright.MPatchright` 保持模块边界，随 `msc-rpa` 一起发布，依赖 `msc-rpa[browser]` 中的 patchright。
- 新增命令行入口 `msc-browser`（`[project.scripts]`），同时支持 `python -m msc.browser`。
- CLI 采用“每条命令一个短命 Python 进程”：直接连接已运行的 `m_chrome`（或按需启动），执行单个动作后只断开 Playwright/CDP，不关闭 Chrome 和已有标签页；支持 `--no-launch`、`--hidden`、`--dialog`、`--tab`、`--timeout`、`--observe` 等公共参数。
- 支持 `status`、`chrome status|start|stop|show|hide`、`tabs`、`new-tab`、`switch`、`close-tab`、`goto`、`back`、`forward`、`reload`、`snapshot`、`text`、`html`、`click`、`dblclick`、`fill`、`type`、`press`、`select`、`check`、`uncheck`、`hover`、`scroll-to`、`scroll`、`upload`、`wait`、`screenshot`、`eval`、`fetch`。
- `snapshot` 返回页面可见文本、滚动信息与可交互元素 `ref`（如 `e3`）；`ref` 通过 DOM 属性 `data-msc-ref` 暂存，支持后续独立 CLI 进程继续 `click` / `fill` 等操作，并支持跨 iframe 查找、密码框脱敏、标注截图。
- 新增 `MPatchright.disconnect()`：只停止 Playwright 连接并清空引用，不关闭 context/browser 和已有标签页。
- 新增 `MLogger.log_console_out` 开关；`msc.browser` CLI 会关闭控制台/文件日志，保证 stdout 只输出单个 JSON 对象。

### 文档

- README 新增 `msc.browser` 模块说明、命令表和 AI 调用示例，安装说明补充 `browser` extra。
- 新增 `msc.browser` 冒烟测试，覆盖模块导入、错误 JSON、公共参数前后位置解析、`disconnect()` 状态清理和 `status` 的标签页过滤。

## 0.3.1

### 修复

- `msc.datasize.DataSize` 不再接受 `bool`，传入 `True`/`False` 会抛出 `TypeError`，避免被隐式当作 1/0 字节。
- `msc.base.get_first_file_path()` 只返回目录中的文件，跳过子目录；没有文件时返回 `None`。
- `msc.ai` 兼容函数参数名 `thingking` 改为 `thinking`。

### 文档

- 修正 `msc.feishu` 异常卡片中写死的 `RPA` 标题和“综调登录失败页面截图”文案，改为按 `keyword` 生成标题并支持 `image_alt`。
- 同步修正 `patchright`、`decorators`、`logger`、`datasize`、`cnloc`、`base`、`diagnostics`、`system.cmd`、`record`、`config` 等模块的注释和文档字符串。
- 更新 README 示例、`pyproject.toml` 描述和关键词。

## 0.3.0

### 破坏性变更

- 移除 `m_` 前缀，模块统一使用简洁命名，不保留旧模块兼容层：
  - `msc.m_base` → `msc.base`
  - `msc.m_decorators` → `msc.decorators`
  - `msc.m_logger` → `msc.logger`
  - `msc.m_datasize` → `msc.datasize`
  - `msc.m_record` → `msc.record`
  - `msc.m_patchright` → `msc.patchright`
  - `msc.m_pandas` → `msc.pandas`
  - `msc.m_cnloc` → `msc.cnloc`
- 包内所有引用、README、测试同步改为新模块名。

## 0.2.0

### 新增

- **`msc.feishu`**：飞书自建应用机器人通知模块，包含 tenant_access_token 缓存、图片上传、文本/交互卡片发送、`FeishuNotifier`、`create_flow_notifier`、通用异常卡片与关键词兜底（默认 `RPA`，可通过 `keyword` 修改或关闭）。
- **`msc.diagnostics`**：`DiagnosticRecorder`，支持页面结构、截图、HTML、上下文抓取，成功/失败分别控制是否保存 HTML，并按天数与数量清理诊断目录；路径统一基于 `BASE_DIR`。
- **`msc.storage`**：原子 JSON 写入/读取、时间解析、过期判断、JSONL 归档、`.bak` 备份、统一归档记录和登录提醒状态判断。
- **`msc.config` TOML 支持**：新增 `load_config(path=None, default=None)` 与 `clear_config_cache()`，默认读取 `BASE_DIR/config.toml` 并按路径缓存；Python 3.10 自动依赖 `tomli`。
- **`msc.ai`**：OpenAI 兼容客户端 `AIClient`、JSON 提取 `extract_json()`、网络异常重试，以及兼容旧用法的 `get_ai_result` / `get_ai_result_for_json`；`openai` 作为 `[ai]` 可选依赖延迟加载。
- **`msc.flow`**：通用 `BaseFlow` 流程骨架，统一本地数据清理/归档/备份/原子保存、拆分的多 JSON 文件、诊断抓取、登录失败截图与 @所有人通知、登录提醒单次发送控制及异常通知。
- **`msc.exceptions`**：新增 `RPAEnd`、`WARNING`、`LoginError`、`Continue` 通用异常。

### 优化

- JSON 读取与写入统一走 `msc.storage`，写入采用同目录临时文件 + `fsync` + `os.replace` 原子替换。
- 飞书通知重试逻辑、token 缓存与卡片构建集中到 `msc.feishu`，关键词兜底统一处理，避免各流程重复实现。
- 诊断抓取按流程/运行记录拆分模块，配置缺失时使用默认配置而不强制要求 `config.toml`。
- `BaseFlow` 通过类属性与钩子解耦业务逻辑，通知、诊断、存储均为独立模块，新增 `flow_key` / `chat_id` 便于非按目录名推断的流程使用。
- 补充新模块冒烟测试，覆盖配置缓存、存储原子写入/归档/备份、飞书卡片与关键词、诊断抓取、JSON 提取和流程成功退出。

## 0.1.3

### 新增

- **独立错误日志**：`MLogger` 除保留完整运行日志外，新增 `logs/<流程>/errors/error_YYYY-MM-DD.log`，只记录 `ERROR` 及以上级别和异常堆栈；使用 `delay=True`，没有错误时不创建空文件。
- **录屏孤儿进程清理**：`MRecord.start()` 前自动清理父进程已退出的本包 `ffmpeg.exe` 录屏进程，避免异常退出后残留录屏进程；仍通过完整 exe 路径校验，不影响其他正在运行的录屏进程。
- **内部标签页排除**：`MPatchright` 新增 `_internal_pages` / `_drop_internal_page()`，`new_page()` 和 `close_all_pages()` 内部创建的标签不再进入 `get_new_page()` 的网站弹窗队列。
- 新增 `MPatchright._drop_internal_page()` 的冒烟测试。

### 优化

- 日志目录提前 `mkdir(parents=True, exist_ok=True)`，避免首次运行时目录不存在导致初始化不稳定；`MLogger.log_dir_path` 支持传入字符串路径。
- 孤儿录屏进程清理在无法读取 exe 路径时保守跳过，避免因包内通用 `ffmpeg.exe` 名称误杀其他同名进程。
- README 同步补充错误日志、孤儿录屏清理和内部页面排除说明，并修正发布说明为 GitHub Tag + PyPI Trusted Publishing 流程。

## 0.1.2

- 重构路径配置：新增 `msc.config`（`get_base_dir()` / `set_base_dir()` / `MSC_BASE_DIR`），日志、录屏、Chrome 数据路径统一基于 BASE_DIR。
- 拆分 `msc.chrome`、`msc.system.desktop`，`MPatchright` 改为动态读取 Chrome 路径和用户数据目录。
- 发布配置调整为 GitHub Actions Trusted Publishing，推送 `v*` tag 自动发布到 PyPI。

## 0.1.1

- 修复 `pyproject.toml` 中 `project.urls` 的位置问题，版本升级到 0.1.1。

## 0.1.0

- 初始版本：日志、装饰器、Chrome CDP 控制、桌面录屏、数据大小与基础工具。