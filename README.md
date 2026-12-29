# msc-rpa

Windows RPA 工具库：日志、装饰器、Chrome CDP 控制、桌面录屏、ChatGPT 网页操作封装。

> 包名 `msc-rpa`，导入名仍为 `msc`（另有 `msc_1_gpt`）。只支持 Windows。

## 安装

```bash
pip install msc-rpa              # 核心：日志 / 装饰器 / 桌面录屏 / 进程工具
pip install "msc-rpa[browser]"   # + patchright（m_patchright、msc_1_gpt）
pip install "msc-rpa[all]"       # 全部功能（含 pandas / cnloc / 旧版录屏）
```

可选依赖组：

| extra | 依赖 | 对应模块 |
| --- | --- | --- |
| （默认） | loguru、psutil、requests | `m_base`、`m_decorators`、`m_logger`、`m_record`、`m_rpa`、`m_datasize`、`system.cmd` |
| `browser` | patchright | `m_patchright`、`msc_1_gpt` |
| `pandas` | pandas | `m_pandas` |
| `cnloc` | pandas、cnloc、pypinyin | `m_cnloc` |
| `video` | mss、numpy、opencv-python-headless | `video.record`（旧版 mss+cv2 录屏） |
| `all` | 以上全部 | |

## 目录约定

`msc.m_base.BASE_DIR` 默认为 `msc` 包的上一级目录：

- 源码/项目内使用：即项目根目录，`logs/`、`record/`、`chrome-win64/` 都放在这里
- pip 安装到 `site-packages` 后使用：自动退回**当前工作目录**

`msc.m_patchright` 从 `BASE_DIR/chrome-win64/*/m_chrome.exe`（或 `chrome.exe`）定位浏览器；
录屏默认保存到 `BASE_DIR/record/`。

## 模块一览

| 模块 | 说明 |
| --- | --- |
| `msc.m_base` | 时间/文件/JSON/压缩等基础工具，`BASE_DIR`、`DT_FN` |
| `msc.m_decorators` | `dec_try_run`、`dec_while_try`、`dec_wait_for`、`dec_retry`、`while_time`、`while_num` |
| `msc.m_logger` | 基于 loguru 的 `logger` / `MLogger` / `dec_out_error` |
| `msc.m_patchright` | `MPatchright`：通过 CDP(9222) 接管 m_chrome，支持独立桌面隐藏/显示窗口、截图、抓取等 |
| `msc.m_record` | `MRecord` / `@dec_record`：ffmpeg gdigrab 桌面录屏，时间戳命名 + 自动清理 |
| `msc.m_rpa` | 莫恩设计器通用启动脚本（日志转发、状态同步、停止清理） |
| `msc.m_datasize` | 数据大小解析/格式化 |
| `msc.m_pandas` | pandas 读写辅助 |
| `msc.m_cnloc` | 中文地址提取（需 `cnloc` extra） |
| `msc.system.cmd` | 子进程/进程清理工具 |
| `msc.video.record` | 旧版 mss+cv2 录屏（保留兼容，新项目建议用 `msc.m_record`） |
| `msc_1_gpt` | `ChatGPT`：基于 `MPatchright` 的 ChatGPT 网页版操作封装 |

## 快速上手

### 桌面录屏（`msc.m_record`）

内置单文件精简 `ffmpeg.exe`（约 5 MB，仅含 gdigrab + libx264 + mp4），无需安装 ffmpeg。

```python
from msc.m_record import dec_record, MRecord

@dec_record(prefix="demo")          # 默认 fps=15, quality=28, preset='ultrafast', keep=10, max_days=7
def main():
    ...

# 或者手动 / with
with MRecord(prefix="demo"):
    ...
```

- 文件名：`{dir}/{prefix}_{YYYY-MM-DD_HH-MM-SS}.mp4`
- 每次开始前自动清理旧的 `{prefix}_*.mp4`（先删超过 `max_days` 的，再只保留最新 `keep` 个）
- 只录当前可见桌面（gdigrab），锁屏或独立 Win32 桌面里的隐藏 Chrome 录不到

### 隐藏启动 Chrome / 报错显示（`msc.m_patchright`）

```python
from msc.m_patchright import MPatchright

m = MPatchright()
m.hidden = True      # True=独立 Win32 桌面(msc_rpa)隐藏运行；False=正常显示
page = m.new_page("https://example.com")

m.show_window()      # 切到 msc_rpa 桌面查看现场
m.hide_window()      # 切回 Default 桌面，用户在用的窗口不受影响
```

### ChatGPT 网页操作（`msc_1_gpt`）

```python
from msc_1_gpt import ChatGPT

gpt = ChatGPT()                       # 默认 hidden=True，公开方法报错时自动显示窗口
gpt.list_conversations()
gpt.ask("用一句话介绍你自己")
gpt.get_messages(conv_id)
```

详细说明见 `msc_1_gpt/README.md`。

## 开发 / 发布

```bash
python -m pip install build twine
python -m build                       # 生成 dist/msc_rpa-<ver>-py3-none-any.whl 和 sdist
python -m twine check dist/*
python -m twine upload dist/*         # 需要 PyPI API token（TWINE_USERNAME=__token__）
```

- 版本号在 `pyproject.toml` 的 `version` 字段维护，发版前同步打 git tag（`v0.1.0`）
- 上传前请补齐 `LICENSE` 文件与 `project.license` 字段