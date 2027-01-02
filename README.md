# msc-rpa

Windows RPA 工具库：日志、装饰器、Chrome CDP 控制、给 AI 使用的浏览器 CLI、桌面录屏、飞书通知、诊断抓取、本地状态存储、TOML 配置、AI 接口与通用流程骨架。

> 包名 `msc-rpa`，导入名仍为 `msc`。只支持 Windows。

## 安装

```bash
pip install msc-rpa              # 核心：日志 / 装饰器 / 录屏 / 飞书通知 / 存储 / 配置 / 诊断 / 进程工具
pip install "msc-rpa[browser]"   # + patchright（msc.patchright、msc.browser 浏览器 CLI、msc.flow 浏览器骨架）
pip install "msc-rpa[ai]"        # + openai（msc.ai）
pip install "msc-rpa[all]"       # 全部功能
```

可选依赖组：

| extra | 依赖 | 对应模块 |
| --- | --- | --- |
| （默认） | loguru、psutil、requests、tomli（Py3.10） | `base`、`decorators`、`logger`、`record`、`datasize`、`system.cmd`、`feishu`、`diagnostics`、`storage`、`config` |
| `browser` | patchright | `patchright`、`browser`、`flow` |
| `ai` | openai | `ai` |
| `pandas` | pandas | `pandas` |
| `cnloc` | pandas、cnloc、pypinyin | `cnloc` |
| `all` | 以上全部 | |

## 目录约定

所有默认路径都相对 `BASE_DIR`：

- `BASE_DIR` 默认为**启动时的当前工作目录**（也支持环境变量 `MSC_BASE_DIR` 覆盖）
- 启动后可以用 `set_base_dir()` 设置一次，本次运行的 `logs/`、`record/`、`chrome-win64/` 都跟着走：

```python
from msc.config import set_base_dir, get_base_dir

set_base_dir(r"D:\my_rpa")   # 必须在第一条日志之前 / 第一次使用录屏和浏览器之前调用
print(get_base_dir())
```

- 日志 `logs/temp/MLogger_*.log`；错误日志 `logs/temp/errors/error_YYYY-MM-DD.log`（仅在出现 ERROR 时创建）
- 诊断目录默认 `logs/<流程>/diagnostics/<run_id>/`
- `msc.patchright` 从 `BASE_DIR/chrome-win64/*/m_chrome.exe`（或 `chrome.exe`）定位浏览器，用户数据在 `BASE_DIR/chrome-win64/chrome-user-data`
- `msc.browser` 的状态文件保存在 `BASE_DIR/.msc-browser/state.json`；截图默认保存到当前工作目录的 `logs/browser/screenshot_<时间戳>.png`
- 录屏默认保存到 `BASE_DIR/record/`
- `msc.config.load_config()` 默认读取 `BASE_DIR/config.toml`，按路径缓存，修改后调用 `clear_config_cache()`

`msc.config` 是全项目唯一的路径配置入口，各模块在使用时按需读取，所以先 import 再 `set_base_dir()` 也能生效（但日志一旦初始化过，日志文件位置不会变）。

## 模块一览

| 模块 | 说明 |
| --- | --- |
| `msc` | 包信息（`__version__`） |
| `msc.config` | `get_base_dir()` / `set_base_dir()`、`MSC_BASE_DIR`、TOML `load_config()` / `clear_config_cache()` |
| `msc.exceptions` | 通用流程异常：`RPAEnd`、`WARNING`、`LoginError`、`Continue` |
| `msc.feishu` | 飞书自建应用通知：token 缓存、上传图片、发送文本/卡片、`FeishuNotifier`、关键词兜底 |
| `msc.diagnostics` | `DiagnosticRecorder`：页面结构/截图/HTML/上下文抓取与清理 |
| `msc.storage` | 原子 JSON 读写、时间解析、JSONL 归档、`.bak` 备份、登录提醒状态判断 |
| `msc.ai` | OpenAI 兼容客户端、JSON 提取与重试（需 `ai` extra） |
| `msc.flow` | `BaseFlow`：浏览器流程生命周期、本地数据清理/原子保存、诊断、登录失败提醒（需 `browser` extra） |
| `msc.base` | 时间/文件/JSON/压缩等基础工具，`DT_FN` |
| `msc.decorators` | `dec_try_run`、`dec_while_try`、`dec_wait_for`、`dec_retry`、`while_time`、`while_num` |
| `msc.logger` | 基于 loguru 的 `logger` / `MLogger` / `dec_out_error`，支持独立错误日志 |
| `msc.chrome` | Chrome 路径定位（`get_chrome_path` / `get_user_data_dir`）与只读 `cdp_pages` |
| `msc.patchright` | `MPatchright`：通过 CDP(9222) 接管 m_chrome，支持独立桌面隐藏/显示窗口、截图、抓取等，内部新建标签不会混入网站弹窗队列 |
| `msc.browser` | 给 AI 使用的无状态浏览器 CLI：`msc-browser` / `python -m msc.browser`，命令级连接 m_chrome，输出 JSON，支持快照 ref、点击填写、截图、上传、JS 执行等 |
| `msc.system.desktop` | Win32 独立桌面（`launch_on_desktop` / `open_desktop` / `switch_desktop`） |
| `msc.record` | `MRecord` / `@dec_record`：ffmpeg gdigrab 桌面录屏，时间戳命名、自动清理、孤儿录屏进程清理 |
| `msc.datasize` | 数据大小解析/格式化 |
| `msc.pandas` | pandas 读写辅助 |
| `msc.cnloc` | 中文地址提取（需 `cnloc` extra） |
| `msc.system.cmd` | 子进程/进程清理工具 |

## 快速上手

### 桌面录屏（`msc.record`）

内置单文件精简 `ffmpeg.exe`（约 5 MB，仅含 gdigrab + libx264 + mp4），无需安装 ffmpeg。

```python
from msc.record import dec_record, MRecord

@dec_record(prefix="demo")          # 默认 fps=15, quality=28, preset='ultrafast', keep=10, max_days=7
def main():
    ...

# 或者手动 / with
with MRecord(prefix="demo"):
    ...
```

- 文件名：`{dir}/{prefix}_{YYYY-MM-DD_HH-MM-SS}.mp4`
- 每次开始前自动清理旧的 `{prefix}_*.mp4`（先删超过 `max_days` 的，再只保留最新 `keep` 个）
- 每次开始前清理父进程已退出的孤儿 `ffmpeg.exe` 录屏进程，避免残留后台录制
- 只录当前可见桌面（gdigrab），锁屏或独立 Win32 桌面里的隐藏 Chrome 录不到

### 隐藏启动 Chrome / 报错显示（`msc.patchright`）

```python
from msc.patchright import MPatchright

m = MPatchright()
m.hidden = True      # True=独立 Win32 桌面(msc_rpa)隐藏运行；False=正常显示
m.get_chrome()       # 启动并接管 Chrome
page = m.new_page("https://example.com")

m.show_window()      # 切到 msc_rpa 桌面查看现场
m.hide_window()      # 切回 Default 桌面，用户在用的窗口不受影响
```

### 给 AI 用的浏览器 CLI（`msc.browser`）

`msc.browser` 是给 AI / 脚本使用的无状态浏览器操控层，与 `msc.patchright` 的通用底层保持模块边界，随 `msc-rpa` 一起发布，不单独拆成另一个 PyPI 项目。

设计要点：

- **无状态 CLI，不做常驻 Python 服务**：每条命令启动一个短命 Python 进程，连接已有 `m_chrome`（或按需启动），执行一个动作，把结果以单个 JSON 输出到 stdout 后退出。
- **只断开连接，不关闭浏览器**：每次执行完只调用 `MPatchright.disconnect()` 断开 Playwright/CDP，不关闭 Chrome 进程，也不关闭已有标签页。
- **浏览器常驻或按需启动由使用者决定**：默认命令会自动启动 Chrome（可用 `chrome start` 预先启动）；`--no-launch` 强制只连接、不自动启动。`--hidden` 可在 `msc_rpa` 独立桌面隐藏启动。
- **保留人工辅助界面**：浏览器默认有界面，用户可以直接在 Chrome 里人工接管；`chrome show` / `chrome hide` 可在独立桌面和当前桌面之间切换。
- **依赖**：执行页面动作需要 `patchright`，安装 `pip install "msc-rpa[browser]"`；`status` / `chrome status` 不依赖 patchright。第一版只提供 CLI，后续如需 MCP 可以在此之上加薄适配层。
- **进度与错误**：成功输出 `{"ok": true, ...}`；失败输出 `{"ok": false, "error": {"code": "...", "message": "...", "hint": "..."}}`，退出码非 0。CLI 会关闭库内部的控制台和文件日志，避免污染 JSON stdout。
- **状态文件**：`BASE_DIR/.msc-browser/state.json` 保存上次活动标签页（按 URL/标题重连定位）与快照版本号。
- **多标签安全保护**：有多个标签页时，如果 `--tab` 未指定且历史活动页无法唯一匹配（例如状态文件为空、页面已关闭、或多个标签页 URL/标题相同），动作命令会直接报 `TAB_NOT_SPECIFIED` / `TAB_AMBIGUOUS`，不再默认拿第一个标签页操作。`tabs` / `new-tab` / `switch` / `close-tab INDEX` 不需要先选定当前页。
- **关闭标签页必须显式指定索引**：`close-tab INDEX` 不再默认关闭当前页，避免误关用户正在使用的标签页。

入口：`msc-browser`（安装后提供）或 `python -m msc.browser`。

给 AI 的短操作卡位于 `msc/browser/AI_GUIDE.md`，也可以直接运行 `msc-browser guide --pretty` 获取：stdout 仍是单个 JSON，`guide` 字段为 Markdown 文本。操作卡只保留工作流、错误处理和安全边界，参数细节以 `--help` 为准。

常用示例（参数可放在子命令前后）：

```bash
msc-browser status
msc-browser chrome start                 # 按需启动 m_chrome
msc-browser chrome start --hidden        # 启动到 msc_rpa 独立桌面
msc-browser tabs --pretty
msc-browser new-tab https://example.com
msc-browser snapshot --pretty            # 获取可交互元素 ref（如 e1、e2…）和可见文本
msc-browser snapshot --tab 3 --pretty    # 多标签页无法自动定位时，显式指定 --tab INDEX
msc-browser click e3
msc-browser fill e5 "搜索内容"
msc-browser press Enter
msc-browser text --max-chars 3000
msc-browser screenshot --annotated --path shot.png
msc-browser click e3 --observe snapshot # 动作后附带整页快照
msc-browser close-tab 5                  # 必须先用 tabs 确认索引，再显式关闭
msc-browser chrome stop                  # 关闭所有 m_chrome 进程（不影响普通 Chrome，慎用）
```

AI 推荐的操控循环：

1. 先执行 `tabs` 查看所有标签页；如果在多标签页环境下 `active_index` 为 `null`，或动作报 `TAB_NOT_SPECIFIED` / `TAB_AMBIGUOUS`，先用 `--tab INDEX` 明确目标。
2. `snapshot` 读取页面结构，记下元素 `ref`（如 `e3`）和当前 URL/标题。
3. 用 `ref` 或 Playwright 选择器执行 `click` / `fill` / `select` / `check` / `upload` 等动作；页面变化后旧的 `ref` 会失效，需要重新 `snapshot`（报 `STALE_REF` 时先重新快照）。
4. 用 `text` / `html` / `eval` 读取结果，用 `screenshot --annotated` 让视觉模型对应元素编号。

子命令一览：

| 分组 | 子命令 |
| --- | --- |
| 状态 / 进程 | `status`、`guide`、`chrome status\|start\|stop\|show\|hide` |
| 标签页 | `tabs`、`new-tab [url]`、`switch INDEX`、`close-tab INDEX` |
| 导航 | `goto URL`、`back`、`forward`、`reload` |
| 读取 / 快照 | `snapshot`、`text [TARGET]`、`html [TARGET]`、`screenshot [--full-page] [--annotated]`、`eval CODE [--file FILE]`、`fetch URL` |
| 交互 | `click`、`dblclick`、`fill`、`type`、`press`、`select`、`check`、`uncheck`、`hover`、`scroll-to`、`scroll`、`upload`、`wait` |

公共参数：

| 参数 | 说明 |
| --- | --- |
| `--base-dir PATH` | 指定 `BASE_DIR`（默认当前工作目录 / `MSC_BASE_DIR`） |
| `--tab INDEX` | 指定操作的标签页索引；多标签页且无法唯一匹配历史活动页时，动作命令必须显式指定，否则报 `TAB_NOT_SPECIFIED` / `TAB_AMBIGUOUS` |
| `--timeout SECONDS` | 单步操作超时，默认 15 |
| `--no-launch` | Chrome 未运行时不自动启动，直接报 `CHROME_NOT_RUNNING` |
| `--hidden` | 需要自动启动 Chrome 时启动到隐藏桌面 `msc_rpa` |
| `--dialog dismiss\|accept` | 遇到 alert/confirm/prompt 的默认处理方式，默认 `dismiss`，弹窗内容会记录在结果的 `dialogs` 中 |
| `--observe none\|page\|snapshot` | 动作后附加页面摘要（默认 `page`）或整页快照（`snapshot`） |
| `--pretty` | 格式化输出 JSON |

### AI 开发 RPA 的推荐约定

`msc.browser` 的定位是 **AI 开发、探测和调试阶段的浏览器操作层**，不是正式 RPA 的运行引擎。

- **开发阶段**：AI 用 `msc-browser` 打开页面、`snapshot`、验证选择器、试跑关键动作。
- **正式流程**：把验证过的步骤写成 `MPatchright` / `BaseFlow` 的 Python 流程，由单个 Python 进程完整执行；正式运行不再逐步调用 AI 或 CLI。
- **暂不引入 MCP / 常驻 Python 服务**：先保持 CLI 单一入口。若后续实测单条命令启动/连接成为瓶颈，优先做一次进程执行多条动作的批量能力，再评估薄 MCP 适配层。

建议每个 RPA 流程使用独立目录：

```text
flows/<流程名>/
├── flow.py          # 正式流程代码（MPatchright / BaseFlow）
├── flow.md          # 流程目标、入口、依赖、运行方式（稳定说明）
├── HANDOFF.md       # 当前开发进度、阻塞点、下一步（临时工作板）
└── tests/           # 可选的回归测试或步骤验证脚本
```

文件分工：

- `flow.md`：写流程目标、入口 URL、登录前提、依赖、运行命令、关键业务规则。
- `flow.py`：最终可执行流程，包含等待、重试、诊断截图、异常处理等逻辑。
- `HANDOFF.md`：只写“接手的人/AI 现在需要知道的事”，例如已完成步骤、已验证选择器、当前阻塞、下一步、相关日志和诊断路径。不要写完整聊天记录，不要存 Cookie、Token、密码等敏感信息。
- 日志、诊断截图等继续放在 `logs/`，在 `HANDOFF.md` 里记录路径即可。

AI 开发循环：

1. 先读 `flow.md` 和 `HANDOFF.md`，确认流程目标和当前进度。
2. 用 `tabs` 查看标签页，只在专用测试标签页里操作；多标签页无法自动定位时显式传 `--tab INDEX`。
3. 用 `snapshot` / `click` / `fill` / `eval` 等 CLI 命令探测页面和验证关键动作。
4. 把验证过的步骤写进 `flow.py`，用单进程运行完整流程。
5. 查看日志、诊断截图和失败页面结构，修复后重新运行，并在里程碑或会话结束前更新 `HANDOFF.md`。

`HANDOFF.md` 建议保留的结构：

```markdown
# 流程交接

## 目标

## 当前进度
- 已完成：
- 未完成：

## 关键定位
- 页面/元素：

## 当前问题

## 相关文件与日志

## 下一步
```

安全与固定约定：

- **固定工作目录或 `BASE_DIR`**：`.msc-browser/state.json` 存在 `BASE_DIR` 下；建议在流程项目根目录运行命令，或每条命令都带 `--base-dir <流程项目根目录>`，避免不同目录状态文件不共享。
- **只操作专用测试标签页**：不要用 AI 操作你正在使用的业务标签页；不要随意关闭用户已有标签页。
- **破坏性动作显式指定目标**：`close-tab INDEX` 必须先通过 `tabs` 确认索引；`chrome stop` 只允许人工或明确授权的维护操作。
- **高风险动作保留人工确认**：发布、发送、删除、付款、修改重要配置等动作不能仅凭 AI 自动判定直接执行。
- **页面变化后重新快照**：导航、刷新、重渲染后旧 `ref` 会失效，报 `STALE_REF` 时先重新 `snapshot`。

### 流程骨架与配套模块

```python
from pathlib import Path

from msc.feishu import create_flow_notifier
from msc.flow import BaseFlow
from msc.exceptions import RPAEnd


class DemoFlow(BaseFlow):
    data_dir = Path(r"D:\my_rpa\data\demo")  # 当前流程 data 目录
    data_cleanup_key = "demo"
    split_data_keys = ("记录",)              # 大体积记录单独存 记录.json

    def default_local_data(self):
        return {"记录": {}}

    def do_login(self):
        ...

    def do_main(self):
        self.capture_step("列表页")
        ...


DemoFlow.notifier = create_flow_notifier("demo", "演示流程", "演示")
```

- `msc.feishu` 默认通过消息内容兜底包含 `RPA`，可用 `keyword` 参数自定义或传 `None` 关闭；不要把业务卡片模板放进包内。
- `msc.diagnostics` 默认写入 `BASE_DIR/logs/<流程>/diagnostics/<run_id>/`，配置可放在 `config.toml` 的 `[diagnostics]`。
- `msc.storage` 的 `write_json_atomic()` / `archive_records()` / `backup_files()` 可独立使用。
- `msc.ai` 使用 `openai` 依赖延迟加载，只有调用客户端时才需要安装；配置默认读取 `[tokenhub]`。

## 开发 / 发布

```bash
python -m pip install build twine
python -m build                       # 生成 dist/msc_rpa-<ver>-py3-none-any.whl 和 sdist
python -m twine check dist/*
```

- 版本号在 `pyproject.toml` 的 `version` 字段和 `msc/__init__.py` 源码回退版本中同步维护
- 发布流程：推送 `v*` tag 到 GitHub 后，由 GitHub Actions Trusted Publishing 自动发布到 PyPI；不要手工上传 token
- 许可证：MIT（见 `LICENSE`），变更记录见 `CHANGELOG.md`