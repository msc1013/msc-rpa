# msc-rpa

Windows RPA 工具库：日志、装饰器、Chrome CDP 控制、桌面录屏。

> 包名 `msc-rpa`，导入名仍为 `msc`。只支持 Windows。

## 安装

```bash
pip install msc-rpa              # 核心：日志 / 装饰器 / 桌面录屏 / 进程工具
pip install "msc-rpa[browser]"   # + patchright（m_patchright）
pip install "msc-rpa[all]"       # 全部功能（含 pandas / cnloc / 旧版录屏）
```

可选依赖组：

| extra | 依赖 | 对应模块 |
| --- | --- | --- |
| （默认） | loguru、psutil、requests | `m_base`、`m_decorators`、`m_logger`、`m_record`、`m_datasize`、`system.cmd` |
| `browser` | patchright | `m_patchright` |
| `pandas` | pandas | `m_pandas` |
| `cnloc` | pandas、cnloc、pypinyin | `m_cnloc` |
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

- 日志 `logs/temp/MLogger_*.log`
- `msc.m_patchright` 从 `BASE_DIR/chrome-win64/*/m_chrome.exe`（或 `chrome.exe`）定位浏览器，用户数据在 `BASE_DIR/chrome-win64/chrome-user-data`
- 录屏默认保存到 `BASE_DIR/record/`

`msc.config` 是全项目唯一的路径配置入口，各模块在使用时按需读取，所以先 import 再 `set_base_dir()` 也能生效（但日志一旦初始化过，日志文件位置不会变）。

## 模块一览

| 模块 | 说明 |
| --- | --- |
| `msc` | 包信息（`__version__`） |
| `msc.config` | `get_base_dir()` / `set_base_dir()`、`MSC_BASE_DIR` |
| `msc.m_base` | 时间/文件/JSON/压缩等基础工具，`DT_FN` |
| `msc.m_decorators` | `dec_try_run`、`dec_while_try`、`dec_wait_for`、`dec_retry`、`while_time`、`while_num` |
| `msc.m_logger` | 基于 loguru 的 `logger` / `MLogger` / `dec_out_error` |
| `msc.chrome` | Chrome 路径定位（`get_chrome_path` / `get_user_data_dir`）与只读 `cdp_pages` |
| `msc.m_patchright` | `MPatchright`：通过 CDP(9222) 接管 m_chrome，支持独立桌面隐藏/显示窗口、截图、抓取等 |
| `msc.system.desktop` | Win32 独立桌面（`launch_on_desktop` / `open_desktop` / `switch_desktop`） |
| `msc.m_record` | `MRecord` / `@dec_record`：ffmpeg gdigrab 桌面录屏，时间戳命名 + 自动清理 |
| `msc.m_datasize` | 数据大小解析/格式化 |
| `msc.m_pandas` | pandas 读写辅助 |
| `msc.m_cnloc` | 中文地址提取（需 `cnloc` extra） |
| `msc.system.cmd` | 子进程/进程清理工具 |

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

## 开发 / 发布

```bash
python -m pip install build twine
python -m build                       # 生成 dist/msc_rpa-<ver>-py3-none-any.whl 和 sdist
python -m twine check dist/*
python -m twine upload dist/*         # 需要 PyPI API token（TWINE_USERNAME=__token__）
```

- 版本号在 `pyproject.toml` 的 `version` 字段维护，发版前同步打 git tag（`v0.1.0`）
- 许可证：MIT（见 `LICENSE`）