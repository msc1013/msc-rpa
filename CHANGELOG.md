# 更新日志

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