# msc-browser AI 操作卡

给 AI 使用的 `msc-browser` 操作规范。参数细节以 `msc-browser --help` 和子命令 `--help` 为准；本卡只写工作流、错误处理和安全边界。

## 定位

- 用于 AI 开发、探测和调试网页，以及编写 RPA 流程阶段。
- 正式流程不要用 CLI 逐步执行：把验证过的步骤写成 `MPatchright` / `BaseFlow` 的 `flow.py`，由单个 Python 进程运行。
- 需要下载、轮询、循环、重试、等待网络、文件处理或长流程业务逻辑时，停止用 CLI 操作，改写成流程代码。

## 开始前

- 固定 `BASE_DIR`：在流程项目根目录运行，或每条命令加 `--base-dir <流程项目根目录>`。`.msc-browser/state.json` 保存在 `BASE_DIR` 下，不会跨目录共享。
- 只操作专用测试标签页；不要操作用户正在使用的标签页；不要关闭用户已有标签页。
- 不要自动执行 `msc-browser chrome stop`；需要停止 Chrome 时由用户确认。
- 发布、发送、删除、付款、修改关键配置等高风险动作必须人工确认。
- 首次操作先执行 `msc-browser tabs --pretty`。多标签页时通常需要先选定目标或使用 `--tab INDEX`；`tabs` 返回 `active_index: null` 时一定要显式指定。
- 没有测试页时用 `msc-browser new-tab <URL> --pretty` 自己新建。

## 标准循环

1. 查看标签页：`msc-browser tabs --pretty`，记录目标 `index`。
2. 获取快照：`msc-browser snapshot --pretty`（必要时加 `--tab INDEX`）。读取 `elements[].ref`、`name`、`role`、`text`、`url`、`title`。
3. 执行动作：优先用 `ref`（如 `click e3`、`fill e5 "内容"`）；需要确认动作后的页面变化时加 `--observe snapshot`。
4. 验证结果：用 `snapshot` / `text` / `eval` / `screenshot --annotated` 确认页面状态，不要只凭命令 `ok: true` 判断业务成功。
5. 页面导航、刷新、重渲染或弹窗后，旧 `ref` 会失效，重新 `snapshot` 再操作。
6. 完成后只关闭自己创建的测试页：先 `tabs --pretty` 确认索引，再执行 `msc-browser close-tab INDEX`。

最短命令集合：

- `msc-browser tabs --pretty`
- `msc-browser new-tab <URL> --pretty`
- `msc-browser snapshot --pretty`
- `msc-browser click <eN|selector> --observe snapshot`
- `msc-browser fill <eN|selector> "<text>"`
- `msc-browser press <KEY>`
- `msc-browser text --max-chars 3000`
- `msc-browser eval "() => ..."`
- `msc-browser screenshot --annotated --path shot.png`
- `msc-browser close-tab <INDEX>`

## 硬规则

- 多标签页下动作命令没有唯一目标时，CLI 会返回 `TAB_NOT_SPECIFIED` 或 `TAB_AMBIGUOUS`；不要猜索引，先 `tabs`，再用 `--tab INDEX`。
- `eN` ref 只对最近一次 `snapshot` 后的当前页面有效；报 `STALE_REF` 就重新 `snapshot`。
- `close-tab` 必须显式给索引；只关闭自己为测试新开的标签页。
- 同一个标签页不要并行执行多个修改动作；按 snapshot → 动作 → 验证的顺序串行执行。
- 不要把密码、Cookie、Token 写入文件、笔记或日志；密码框快照只返回 `filled`，不要通过 `eval` 导出敏感信息。
- 不要用 `chrome stop` 清理现场；不要依赖默认活动页执行破坏性操作。
- 截图默认保存到当前工作目录 `logs/browser/`。

## 错误码速查

| 错误码 | 含义 | 下一步 |
| --- | --- | --- |
| `STALE_REF` | ref 已失效或页面已变化 | 重新 `snapshot` |
| `TAB_NOT_SPECIFIED` | 多标签页无法确定上次活动页 | `tabs` 后加 `--tab INDEX` |
| `TAB_AMBIGUOUS` | 多个标签页 URL/标题相同 | `tabs` 后用 `--tab INDEX` 明确指定 |
| `TAB_NOT_FOUND` | 标签页索引不存在 | `tabs` 查看有效索引 |
| `NOT_FOUND` / `AMBIGUOUS` | 选择器未匹配或匹配多个 | 重新 `snapshot`，用更精确选择器或 ref |
| `TIMEOUT` | 等待超时 | 先 `snapshot` 确认页面；必要时增大 `--timeout` 或重试 |
| `CHROME_NOT_RUNNING` | 未检测到 m_chrome 且使用了 `--no-launch` | 执行 `msc-browser chrome start`，或去掉 `--no-launch` |
| `CHROME_NOT_CDP` | 有进程但 9222 端口不可用 | 让用户确认后重启 m_chrome，不要反复重试 |
| `BAD_ARGS` | 参数错误 | 修正命令，不要盲试 |
| `BROWSER_DEPENDENCY_MISSING` | 未安装 patchright | 执行 `pip install "msc-rpa[browser]"` |

## 输出约定与调试

- stdout 只有一个 JSON 对象；先看 `ok`，失败看 `error.code` / `error.message` / `error.hint`。
- 默认动作后附带 `page` 摘要；`--observe snapshot` 附带完整快照；`--observe none` 不附带。
- 遇到弹窗默认 `dismiss`，记录在 `dialogs`；需要接受时加 `--dialog accept`。
- 页面元素难定位时先用 `screenshot --annotated` 对照元素 `ref`。

## 何时交给流程代码与交接

- 页面结构已确认、关键动作已验证，或开始出现循环、下载、重试、复杂判断时：把步骤写进 `flow.py`（`MPatchright` / `BaseFlow`），由单个 Python 进程运行完整流程。
- 开发到里程碑或会话结束前，更新流程项目的 `HANDOFF.md`：目标、已完成/未验证步骤、稳定选择器、当前阻塞、下一步、相关日志路径。
- 不要把开发笔记写进 `.msc-browser/state.json`，也不要在交接文件里存敏感信息。
