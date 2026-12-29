# msc_1_gpt —— ChatGPT 网页版操作封装（给其他 AI / 使用者看的说明）

基于 `msc.m_patchright.MPatchright`，通过 CDP 接管本机已登录 ChatGPT 的 `m_chrome`
（`rpa\chrome-win64\chrome-win64-115.0.5790.170\m_chrome.exe`，调试端口 9222），
**不抢窗口焦点**（内部 `get_chrome(bring_to_front=False)`）。不需要账号密码，用的是 Chrome 里现有的登录态。

**默认隐藏启动**（`hidden = True`，Chrome 在独立 Win32 桌面 `msc_rpa` 上，屏幕上/任务栏/Alt+Tab 都看不到）；
**公开方法报错时会自动 `show_window()` 把浏览器界面显示出来**，方便看现场（见下文“隐藏 / 显示窗口”）。

## 快速上手

```python
from msc_1_gpt import ChatGPT

gpt = ChatGPT()                       # 自动接管 Chrome；没有 ChatGPT 标签页就新开一个
gpt.list_conversations()              # 全部对话（新的在前），dict 列表
gpt.find_conversations('货币')        # 按标题关键字找
gpt.get_conversation(conv_id)         # {'id','title','create_time','update_time','messages':[...]}
gpt.get_messages(conv_id)             # [{'id','role','text'}, ...]（role: user / assistant）
gpt.new_conversation()                # 当前标签页回到 chatgpt.com/ 新对话页
gpt.ask('用一句话介绍你自己')          # 新建对话 + 问一句 + 等回复 → {'conversation_id','title','reply'}
gpt.send_message('继续说说')           # 在当前对话页发消息 → {'conversation_id','title','reply'}
gpt.open_conversation(conv_id)        # 当前标签页打开指定对话
gpt.delete_conversation(conv_id)      # 删除对话（也可传对话链接或完整标题）→ True
gpt.show_window()                     # 把隐藏的浏览器界面显示出来（报错时会自动调用）
gpt.hide_window()                     # 看完切回用户桌面（= switch_desktop('Default')）
gpt.playwright.stop()                 # 只断开驱动，Chrome 不受影响（不要调 exit()，它会关浏览器）
```

## 隐藏 / 显示窗口

`MPatchright.hidden` 只有两个取值（有头 Chrome，非 headless）：

| 取值 | 效果 |
|---|---|
| `True`（`ChatGPT` 默认） | 启动到独立 Win32 桌面 `msc_rpa`，屏幕/任务栏/Alt+Tab 都看不到；`show_window()` 切过去看 |
| `False`（`MPatchright` 默认） | 正常显示 |

- `hidden = True` 时会自动加 `--disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling`，防止窗口被遮挡时降频
- 切换 `hidden` 属性只对**下一次启动 Chrome** 生效；Chrome 已在运行就直接 `show_window()` / `hide_window()`
- `show_window()`：`msc_rpa` 桌面上确实有 m_chrome 窗口才切过去（Chrome 退出后可能残留空桌面），返回 `True`/`False`；`hide_window()` = `switch_desktop('Default')` 切回
- `ChatGPT` 的 `list/get/new/open/send/ask/delete` 方法都套了 `_show_window_on_error` 装饰器：抛出异常前自动 `show_window()`，方便看现场

`rpa` 是项目根目录，也是 `pixi` 环境所在：

```powershell
cd C:\AI_workspace\rpa
$env:PYTHONPATH = "C:\AI_workspace\rpa"          # 脚本不在 rpa 里时要加
.\.pixi\envs\default\python.exe your_script.py
```

## 方法一览

| 方法 | 说明 | 返回 |
|---|---|---|
| `ensure(new_if_missing=True)` | 接管 Chrome，找/开一个 ChatGPT 标签页，设为 `self.page` | `Page` |
| `current_conversation_id(page)` | 从 URL 取 `/c/<id>`，新对话页返回 `None` | `str \| None` |
| `list_conversations(count=None, archived=False, page_size=100)` | 对话列表（自动分页）；`count` 限制条数 | `[{'id','title','create_time','update_time','pinned_time','is_archived','is_starred'}]` |
| `find_conversations(keyword, archived=False)` | 标题包含关键字 | 同上 |
| `get_messages(conv_id=None)` | 对话消息；`conv_id=None` 取当前标签页所在对话 | `[{'id','role','text'}]` |
| `get_conversation(conv_id)` | 对话详情（标题、时间、消息） | `dict` |
| `new_conversation()` / `open_conversation(conv_id)` | 在当前标签页新建 / 打开对话 | `Page` |
| `send_message(text, wait=True, timeout=120, page=None)` | 在当前对话页发消息并等回复（`wait=False` 只发不等） | `{'conversation_id','title','reply'}` |
| `ask(text, timeout=120)` | 新建对话 + 发一句 + 等回复 | 同上 |
| `delete_conversation(conv, timeout=15)` | 按 id / 链接 / 完整标题删除对话 | `True` |
| `api(path, method='GET', body=None)` | 直接调 `chatgpt.com` 后端接口（自动带 Bearer token，返回 JSON） | `dict\|list` |

`conv_id` 也可以直接传完整链接：`parse_conversation_id('https://chatgpt.com/c/6b30fff6-...')`。

## 实现要点 / 踩过的坑（ChatGPT 网页 2026-12 版）

1. **新版前端把老选择器都去掉了**：没有 `#prompt-textarea`、`data-testid="send-button"`、`data-message-author-role`、
   `article`、`data-testid="stop-button"`；class 全是哈希。
   能用的：输入框 `div[contenteditable="true"]`；发送 = `composer.fill(text)` 后 `keyboard.press('Enter')`
   （发送按钮没有可用的 testid，按回车最稳）；`[data-conversation-role]` 只挂在屏幕阅读器标题 “你说：/ChatGPT 说：” 上，不含正文。
   → **所以消息一律从接口读，不从 DOM 抠。**
2. **读接口要用页面上下文**：`GET /api/auth/session` 拿 `accessToken`，再 `Authorization: Bearer ...` 调
   `GET /backend-api/conversations` / `GET /backend-api/conversation/{id}`（都在 `MPatchright.page_fetch` 里发，自动带 cookie）。
3. **`/backend-api/conversations` 的 `total` 不可信**：`limit=3` 时 total 只返回 4；`limit=100` 才是真总数。
   所以 `list_conversations` 只按“本批返回条数 < 每批大小”判断结束，分页取全。
4. **消息从 `mapping` + `current_node` 往上回溯**再反转，只保留
   `author.role ∈ {user, assistant}`、`recipient == 'all'`、`content_type ∈ {text, multimodal_text}`、文本非空的消息；
   `code`（工具调用）、`tool`、`thoughts`、`reasoning_recap` 等内部消息要跳过（“思考”模型会有这些）。
   `status == 'finished_successfully'` 表示生成结束，`send_message` 靠它判断回复完成。
5. **新建对话 = 打开 `chatgpt.com/`，发第一条消息后 URL 才变成 `/c/<id>`**；`send_message` 会 `wait_for_url` 拿 id。
6. **删除没有可用接口**（`DELETE /backend-api/conversation/<id>` 返回 405 Method Not Allowed），只能走 UI：
   侧栏 `a[href="/c/<id>"]` hover → 容器里 `button[aria-label="聊天操作"]` → `menuitem` “删除” → `dialog` 里点 `删除聊天`。
   侧栏折叠/没渲染时先 `page.reload()` 再找。
7. **别用 `MPatchright.exit()` 收尾**（里面 `browser.close()` 可能把整个 Chrome 关掉）；只读/用完调 `playwright.stop()` 断开即可。
8. ChatGPT 改版很勤，选择器和接口字段会变。**先 inspect 再写定位器**：用 `page.evaluate` 统计属性/文本，别凭记忆拍。
9. **删除后列表接口有短暂延迟**：刚删完立刻 `list_conversations()` 可能还看到旧条目（实测马上查是 46，过 1 秒再查 45、已删条目消失）。以隔一下再查为准。
10. **侧栏对话是懒加载的**：页面刚加载时侧栏 DOM 里可能只有最近十几条 `a[href^="/c/"]`；`delete_conversation` 只能删侧栏已渲染的（最近的）对话，很久以前的要先滚到侧栏对应位置或先走搜索，否则会抛“侧栏里找不到对话行”。
11. `open_conversation()` / `new_conversation()` 用的是同一个标签页（会替换当前显示的对话页），不会新开标签。

## 已验证（2026-12-27，免费版账号）

- `list_conversations()` → 45 条（与侧栏锚点数、接口一致）；`page_size=20` 分页结果与 `page_size=100` 相同
- `find_conversations('货币')` → ['分支 · 货币与财富关系', '货币与财富关系']
- `get_conversation('6b30fff6-9b6c-83ec-9378-9977e7303186')` → 标题「画AI画像」，4 条消息（user/assistant 各 2）
- `ask('1+1等于几？只回答一个数字。')` → 标题「回答数字」，reply = `'2'`
- `delete_conversation(id)` → True，隔 1 秒再查总数回到 45、已删条目消失（测试用的对话都已删掉，账号里还是原来的 45 条）