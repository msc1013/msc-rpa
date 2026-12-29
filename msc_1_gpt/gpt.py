"""ChatGPT 网页版操作封装（基于 MPatchright，CDP 接管本地已登录的 m_chrome）

- 对话列表 / 详情：走页面上下文里的后端接口（自动带登录后的 Bearer token）
- 新建 / 发送消息 / 删除：走页面 UI 操作
- 默认隐藏启动：hidden = True（独立 Win32 桌面，看不到窗口）；改成 hidden = False 则显示窗口
- 操作报错时自动 show_window() 把隐藏的 Chrome 窗口显示出来（方便看现场）

详细说明见同目录 README.md
"""
import functools
import json
import re

from msc.m_decorators import while_time, TIMEOUT
from msc.m_logger import logger
from msc.m_patchright import MPatchright, Page, PlaywrightTimeoutError

BASE_URL = 'https://chatgpt.com'
API_SESSION = '/api/auth/session'
API_CONVERSATIONS = '/backend-api/conversations'
API_CONVERSATION = '/backend-api/conversation/'

COMPOSER_SELECTOR = 'div[contenteditable="true"]'  # 输入框（新版前端没有 #prompt-textarea 了）
MSG_ROLE = ('user', 'assistant')                   # 要读出来的消息角色
MSG_TYPES = ('text', 'multimodal_text')            # 要读出来的消息类型（thoughts/code/reasoning_recap 等内部消息跳过）


def parse_conversation_id(value: str) -> str:
    """从对话 id 或对话链接里提取对话 id"""
    value = value.strip().rstrip('/')
    if '/c/' in value:
        value = value.split('/c/', 1)[1]
    return value.split('?')[0].split('#')[0]


def _show_window_on_error(func):
    """操作报错时把隐藏的 Chrome 窗口显示出来（show_window 会自己判断怎么显示），再把原异常抛出去"""
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        try:
            return func(self, *args, **kwargs)
        except Exception:
            logger.exception(f'ChatGPT 操作出错，显示浏览器窗口（{func.__name__}）')
            try:
                self.show_window()
            except Exception:
                logger.exception('显示 Chrome 窗口失败')
            raise
    return wrapper


class ChatGPT(MPatchright):
    base_url = BASE_URL
    hidden = True  # 默认隐藏启动（独立 Win32 桌面）；改成 False 则显示窗口

    # ---------------- 基础 ----------------

    def ensure(self, new_if_missing=True) -> Page:
        """确保已接管 Chrome 并返回一个 ChatGPT 标签页（没有就新开一个），不抢焦点"""
        if self.page is None or self.page.is_closed():
            self.get_chrome(bring_to_front=False)
        for page in self.pages():
            if page.url.startswith(self.base_url):
                self.page = page
                return page
        if not new_if_missing:
            raise RuntimeError('没有打开 ChatGPT 标签页')
        self.page = self.new_page(self.base_url)
        return self.page

    def _access_token(self) -> str:
        page = self.ensure()
        r = MPatchright.page_fetch(page, API_SESSION)
        data = r['data'] if isinstance(r['data'], dict) else {}
        token = data.get('accessToken') if r['status'] == 200 else None
        if not token:
            raise RuntimeError(f'获取 ChatGPT 登录态失败（可能没登录）: status={r["status"]}')
        return token

    def api(self, path: str, method='GET', body=None):
        """在已登录的 ChatGPT 页面上下文里调后端接口（自动带 Bearer token），返回解析后的 JSON"""
        page = self.ensure()
        headers = {'Authorization': f'Bearer {self._access_token()}'}
        data = body
        if body is not None:
            headers['Content-Type'] = 'application/json'
            data = body if isinstance(body, str) else json.dumps(body)
        r = MPatchright.page_fetch(page, path, method=method, headers=headers, body=data)
        if r['status'] >= 400:
            raise RuntimeError(f'ChatGPT 接口 {method} {path} 失败: {r["status"]} {str(r["data"])[:200]}')
        return r['data']

    @staticmethod
    def current_conversation_id(page: Page) -> str | None:
        """当前标签页所在对话的 id；新对话页（chatgpt.com/）返回 None"""
        m = re.search(r'/c/([0-9a-f-]{8,})', page.url)
        return m.group(1) if m else None

    # ---------------- 对话列表 ----------------

    @_show_window_on_error
    def list_conversations(self, count: int | None = None, archived=False, page_size=100) -> list[dict]:
        """获取对话列表（新的在前）。count=None 取全部；archived=True 取已归档。

        返回 [{'id', 'title', 'create_time', 'update_time', 'pinned_time', 'is_archived', 'is_starred'}, ...]
        注意：接口自带的 total 在 limit 小时不可信（limit=3 时 total 只返回 4），这里按每批返回条数分页
        """
        if count is not None and count <= 0:
            return []
        size = min(page_size, 100)  # 接口单页最多 100
        out: list[dict] = []
        offset = 0
        while True:
            path = f'{API_CONVERSATIONS}?offset={offset}&limit={size}' + ('&is_archived=true' if archived else '')
            data = self.api(path)
            items = data.get('items') or []
            out.extend({k: it.get(k) for k in
                        ('id', 'title', 'create_time', 'update_time', 'pinned_time', 'is_archived', 'is_starred')}
                       for it in items)
            offset += len(items)
            if not items or len(items) < size:
                break
            if count is not None and len(out) >= count:
                out = out[:count]
                break
        return out

    def find_conversations(self, keyword: str, archived=False) -> list[dict]:
        """按标题关键字（包含）查找对话"""
        return [c for c in self.list_conversations(archived=archived) if keyword in (c.get('title') or '')]

    # ---------------- 对话内容 ----------------

    @staticmethod
    def _raw_messages(data: dict) -> list[dict]:
        """把对话详情接口的 mapping 按 current_node 往上回溯，还原成从旧到新的消息列表"""
        mapping = data.get('mapping') or {}
        chain = []
        node = data.get('current_node')
        guard = 0
        while node and node in mapping and guard < 2000:
            chain.append(node)
            node = mapping[node].get('parent')
            guard += 1
        chain.reverse()
        return [mapping[n]['message'] for n in chain if mapping[n].get('message')]

    @staticmethod
    def _message_text(msg: dict) -> str:
        parts = ((msg.get('content') or {}).get('parts') or [])
        return '\n'.join(str(p) for p in parts if isinstance(p, str)).strip()

    @classmethod
    def _visible_round(cls, msg: dict) -> bool:
        """是否是给人看的一轮消息（过滤掉 tool/thoughts/code 等内部消息）"""
        author = (msg.get('author') or {}).get('role')
        content = msg.get('content') or {}
        return (author in MSG_ROLE
                and content.get('content_type') in MSG_TYPES
                and msg.get('recipient') == 'all'
                and bool(cls._message_text(msg)))

    @classmethod
    def _parse_messages(cls, data: dict) -> list[dict]:
        out = []
        for msg in cls._raw_messages(data):
            if cls._visible_round(msg):
                out.append({'id': msg.get('id'), 'role': msg['author']['role'], 'text': cls._message_text(msg)})
        return out

    @_show_window_on_error
    def get_messages(self, conv_id: str | None = None) -> list[dict]:
        """获取对话的消息列表（从旧到新）。conv_id 为空则取当前标签页所在对话。

        返回 [{'id', 'role', 'text'}, ...]，只保留 user/assistant 的正常文本消息
        """
        cid = parse_conversation_id(conv_id) if conv_id else self.current_conversation_id(self.ensure())
        if not cid:
            raise ValueError('没有指定 conv_id，当前标签页也不在具体对话里')
        return self._parse_messages(self.api(API_CONVERSATION + cid))

    @_show_window_on_error
    def get_conversation(self, conv_id: str) -> dict:
        """获取对话详情：{'id', 'title', 'create_time', 'update_time', 'messages': [...]}"""
        cid = parse_conversation_id(conv_id)
        data = self.api(API_CONVERSATION + cid)
        return {'id': cid, 'title': data.get('title'), 'create_time': data.get('create_time'),
                'update_time': data.get('update_time'), 'messages': self._parse_messages(data)}

    # ---------------- 新建 / 打开 ----------------

    @_show_window_on_error
    def new_conversation(self) -> Page:
        """在当前 ChatGPT 标签页开启新对话（地址回到 chatgpt.com/）"""
        page = self.ensure()
        page.goto(self.base_url + '/')
        page.wait_for_load_state()
        return page

    @_show_window_on_error
    def open_conversation(self, conv_id: str) -> Page:
        """在当前 ChatGPT 标签页打开指定对话（id 或链接）"""
        page = self.ensure()
        page.goto(f'{self.base_url}/c/{parse_conversation_id(conv_id)}')
        page.wait_for_load_state()
        return page

    # ---------------- 发送 / 接收 ----------------

    def _wait_new_reply(self, cid: str, prev_last_id: str | None, timeout: float) -> str:
        """轮询对话详情，等到出现一条新的、已生成完成的 assistant 消息"""
        for _ in while_time(timeout, interval=1):
            data = self.api(API_CONVERSATION + cid)
            asst = [m for m in self._raw_messages(data)
                    if self._visible_round(m) and m['author']['role'] == 'assistant']
            if asst and asst[-1].get('id') != prev_last_id and asst[-1].get('status') == 'finished_successfully':
                return self._message_text(asst[-1])
        raise TimeoutError(f'等待回复超时({timeout}s): conversation={cid}')

    @_show_window_on_error
    def send_message(self, text: str, wait=True, timeout: float = 120, page: Page = None) -> dict:
        """在当前对话（新对话页或已有对话页）发送一条消息。

        wait=True 等回复生成完，返回 {'conversation_id', 'title', 'reply'}；wait=False 只发出去，'reply' 为 None
        """
        page = page or self.ensure()
        cid = self.current_conversation_id(page)

        prev_last_id = None
        if cid:  # 已有对话：记下当前最后一条 assistant 消息，避免把上一轮的回复当成本轮结果
            asst = [m for m in self.get_messages(cid) if m['role'] == 'assistant']
            prev_last_id = asst[-1]['id'] if asst else None

        composer = page.locator(COMPOSER_SELECTOR).first
        composer.wait_for(state='visible', timeout=TIMEOUT * 1000)
        composer.click()
        composer.fill(text)
        page.wait_for_timeout(200)  # 等发送按钮状态刷新
        page.keyboard.press('Enter')

        if not cid:  # 新对话发送后地址会从 chatgpt.com/ 变成 /c/<id>
            page.wait_for_url(re.compile(r'/c/[0-9a-f-]+'), timeout=30000)
            cid = self.current_conversation_id(page)

        if not wait:
            return {'conversation_id': cid, 'title': None, 'reply': None}

        reply = self._wait_new_reply(cid, prev_last_id, timeout)
        return {'conversation_id': cid, 'title': self.api(API_CONVERSATION + cid).get('title'), 'reply': reply}

    @_show_window_on_error
    def ask(self, text: str, timeout: float = 120) -> dict:
        """新建对话并问一句，等回复：返回 {'conversation_id', 'title', 'reply'}"""
        self.new_conversation()
        return self.send_message(text, timeout=timeout)

    # ---------------- 删除 ----------------

    @_show_window_on_error
    def delete_conversation(self, conv: str, timeout: float = 15) -> bool:
        """删除对话。conv 可以是对话 id、对话链接或完整标题。

        网页没有可用的删除接口（DELETE /backend-api/conversation/<id> 返回 405），只能走 UI：
        侧栏对话行 hover → 聊天操作按钮 → 菜单“删除” → 弹窗“删除聊天”
        """
        page = self.ensure()
        if '/c/' in conv or re.fullmatch(r'[0-9a-f-]{20,}', conv.strip()):
            cid = parse_conversation_id(conv)
        else:
            matches = self.find_conversations(conv)
            exact = [c for c in matches if c.get('title') == conv]
            if not (exact or len(matches) == 1):
                raise ValueError(f'找不到唯一匹配的对话: {conv!r}，候选: {[c["title"] for c in matches][:5]}')
            cid = (exact or matches)[0]['id']

        row = page.locator(f'a[href="/c/{cid}"]').first
        if row.count() == 0:  # 侧栏可能还没渲染出来，刷新一次再找
            page.reload()
            page.wait_for_timeout(1000)
            row = page.locator(f'a[href="/c/{cid}"]').first
        if row.count() == 0:
            raise RuntimeError(f'侧栏里找不到对话行（可能被折叠或不在最近列表）: {cid}')

        row.scroll_into_view_if_needed()
        row.hover()
        container = row.locator('xpath=ancestor::*[.//button[@aria-label="聊天操作"]][1]')
        container.locator('button[aria-label="聊天操作"]').first.click()
        page.get_by_role('menuitem', name='删除').click()
        dialog = page.get_by_role('dialog').last
        dialog.get_by_role('button', name='删除聊天').click()

        for _ in while_time(timeout, interval=0.3):
            if page.locator(f'a[href="/c/{cid}"]').count() == 0:
                return True
        raise TimeoutError(f'删除超时，侧栏里仍存在该对话: {cid}')