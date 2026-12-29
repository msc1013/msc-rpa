import time
import json

import shutil
from pathlib import Path
import requests
from msc.m_base import get_base_dir
from msc.m_decorators import while_time, dec_while_try, TIMEOUT
from msc.m_logger import logger
from msc.system.cmd import processes_clear, run_cmd, run_cmd_subprocess
from patchright.sync_api import sync_playwright, Playwright, BrowserContext, Page, Browser, Locator, TimeoutError as PlaywrightTimeoutError

PORT = 9222
M_CHROME_NAME = 'm_chrome.exe'


def get_chrome_root() -> Path:
    """Chrome 根目录：BASE_DIR/chrome-win64（BASE_DIR 可用 set_base_dir 修改）"""
    return get_base_dir() / 'chrome-win64'


def get_user_data_dir() -> Path:
    """Chrome 用户数据目录：BASE_DIR/chrome-win64/chrome-user-data"""
    return get_chrome_root() / 'chrome-user-data'


def get_chrome_path() -> Path:
    """定位 m_chrome.exe；不存在时复制同目录的 chrome.exe（改进程名，便于单独清理）"""
    chrome_root = get_chrome_root()
    for chrome in chrome_root.glob(f"*/{M_CHROME_NAME}"):
        return chrome.absolute()

    for chrome in chrome_root.glob("*/chrome.exe"):
        m_chrome = chrome.with_name(M_CHROME_NAME)
        shutil.copy2(chrome, m_chrome)
        return m_chrome.absolute()

    raise FileNotFoundError(f'未找到 chrome.exe，目录: {chrome_root}')


def cdp_pages(port=PORT) -> list[dict]:
    """不接管浏览器，直接走 CDP 的 HTTP 接口列出所有标签页（只读，不启动 playwright、不抢焦点）"""
    resp = requests.get(f'http://127.0.0.1:{port}/json/list', timeout=5)
    resp.raise_for_status()
    return [{'type': p.get('type'), 'title': p.get('title'), 'url': p.get('url')} for p in resp.json()]


DESKTOP_NAME = 'msc_rpa'   # hidden=True 时使用的独立桌面名
_desktop_handles = []      # 保住桌面句柄，避免桌面对象被回收


def _launch_on_desktop(cmdline: str, desktop_name: str = DESKTOP_NAME) -> int:
    """在独立 Win32 桌面上启动进程（CreateDesktop + CreateProcess 的 lpDesktop）

    窗口只存在于该桌面：不出现在当前屏幕、任务栏、Alt+Tab 里；仍是正常有头 Chrome（非 headless）
    """
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

    class STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ('cb', wintypes.DWORD), ('lpReserved', wintypes.LPWSTR), ('lpDesktop', wintypes.LPWSTR),
            ('lpTitle', wintypes.LPWSTR), ('dwX', wintypes.DWORD), ('dwY', wintypes.DWORD),
            ('dwXSize', wintypes.DWORD), ('dwYSize', wintypes.DWORD), ('dwXCountChars', wintypes.DWORD),
            ('dwYCountChars', wintypes.DWORD), ('dwFillAttribute', wintypes.DWORD), ('dwFlags', wintypes.DWORD),
            ('wShowWindow', wintypes.WORD), ('cbReserved2', wintypes.WORD), ('lpReserved2', ctypes.c_void_p),
            ('hStdInput', wintypes.HANDLE), ('hStdOutput', wintypes.HANDLE), ('hStdError', wintypes.HANDLE),
        ]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [('hProcess', wintypes.HANDLE), ('hThread', wintypes.HANDLE),
                    ('dwProcessId', wintypes.DWORD), ('dwThreadId', wintypes.DWORD)]

    GENERIC_ALL = 0x10000000
    user32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.OpenDesktopW.restype = wintypes.HANDLE
    user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                                      wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    user32.CreateDesktopW.restype = wintypes.HANDLE

    hdesk = user32.OpenDesktopW(desktop_name, 0, False, GENERIC_ALL) or \
        user32.CreateDesktopW(desktop_name, None, None, 0, GENERIC_ALL, None)
    if not hdesk:
        raise ctypes.WinError(ctypes.get_last_error())
    _desktop_handles.append(hdesk)

    kernel32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                        wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                        ctypes.POINTER(STARTUPINFOW), ctypes.POINTER(PROCESS_INFORMATION)]
    kernel32.CreateProcessW.restype = wintypes.BOOL

    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(STARTUPINFOW)
    si.lpDesktop = desktop_name
    pi = PROCESS_INFORMATION()
    cmd = ctypes.create_unicode_buffer(cmdline)
    if not kernel32.CreateProcessW(None, cmd, None, None, False, 0, None, None, ctypes.byref(si), ctypes.byref(pi)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel32.CloseHandle(pi.hThread)
    kernel32.CloseHandle(pi.hProcess)
    logger.info(f'已在独立桌面 {desktop_name} 启动进程 pid={pi.dwProcessId}')
    return pi.dwProcessId


def _open_desktop(name: str):
    """打开已存在的 Win32 桌面，失败返回 None"""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.OpenDesktopW.restype = wintypes.HANDLE
    return user32.OpenDesktopW(name, 0, False, 0x10000000) or None  # GENERIC_ALL


def switch_desktop(name: str = 'Default'):
    """切换当前显示的 Win32 桌面：'msc_rpa' 查看隐藏的 Chrome 窗口，'Default' 切回用户桌面"""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.SwitchDesktop.argtypes = [wintypes.HANDLE]
    user32.SwitchDesktop.restype = wintypes.BOOL
    hdesk = _open_desktop(name)
    if not hdesk:
        raise RuntimeError(f'打不开桌面: {name}')
    if not user32.SwitchDesktop(hdesk):
        raise ctypes.WinError(ctypes.get_last_error())
    logger.info(f'已切换到桌面: {name}')


class MPatchright:
    """patchright相关工具"""
    playwright: Playwright = None
    browser: Browser = None
    context: BrowserContext = None
    page: Page = None
    _pages: set = None
    _new_pages: list = None  # page 事件推送过来的新标签队列（get_new_page 用）

    _arguments_list = (
        # '--user-agent=iphone',  # 设置 user agent（访问手机版页面）
        # '--incognito',  # 无痕模式
        # '--headless',  # 无头模式
        # '--start-fullscreen',  # 全屏

        '--test-type=gpu',  # 关闭测试版提示
        '--start-maximized',  # 最大化
        '--disable-translate',  # 禁止翻译
        '--disable-popup-blocking',  # 禁止弹窗拦截
        '--force-device-scale-factor=1',  # 设置 chrome 为系统级 100% 缩放（非浏览器内缩放）
        # '--disable-background-networking',  # 禁用后台网络（关闭新版本提示）
        '--disable-session-crashed-bubble',  # 关闭崩溃恢复弹窗
        '--no-default-browser-check',  # 关闭默认浏览器检查
        '--no-first-run',  # 关闭首次启动检查

        f'--remote-debugging-port={PORT}',  # 开启接管并设置接管端口
    )
    _arguments_list_user = []
    _arguments_list_once = []
    # 窗口隐藏（有头 Chrome，非 headless）：False 正常显示；True 启动到独立 Win32 桌面 msc_rpa（任务栏/Alt+Tab 都看不到）
    hidden = False

    def add_argument(self, argument, once=False):
        """添加参数"""
        if once:
            self._arguments_list_once.append(argument)
        else:
            self._arguments_list_user.append(argument)

    @staticmethod
    def reset_crash_state():
        """启动前把 profile 的退出标记改回正常（profile.exit_type=Normal）

        被 taskkill /F 强杀后 Chrome 会把 profile 记成 Crashed，下次启动会弹“Chrome 未正确关闭/恢复”提示；
        启动前清掉这个标记就不会再弹
        """
        pref_file = get_user_data_dir() / 'Default' / 'Preferences'
        if not pref_file.exists():
            return
        prefs = json.loads(pref_file.read_text(encoding='utf-8'))
        profile = prefs.setdefault('profile', {})
        if profile.get('exit_type') == 'Normal' and profile.get('exited_cleanly', True):
            return
        profile['exit_type'] = 'Normal'
        profile['exited_cleanly'] = True
        pref_file.write_text(json.dumps(prefs, ensure_ascii=False), encoding='utf-8')
        logger.info('已重置 Chrome 崩溃退出标记（profile.exit_type=Normal）')

    def show_window(self) -> bool:
        """把隐藏的 Chrome 窗口显示出来（比如流程报错时让用户看到现场）：切到独立桌面 msc_rpa

        看完用 hide_window() / switch_desktop('Default') 切回。没在隐藏桌面上跑（没有桌面/桌面上没有 m_chrome 窗口）返回 False
        """
        import ctypes
        from ctypes import wintypes
        import psutil

        hdesk = _open_desktop(DESKTOP_NAME)
        if not hdesk:  # 没在隐藏桌面跑（Chrome 没启动，或者以 hidden=False 显示启动）
            return False

        pids = {p.pid for p in psutil.process_iter(['name'])
                if (p.info.get('name') or '').lower() == M_CHROME_NAME.lower()}
        user32 = ctypes.WinDLL('user32', use_last_error=True)
        CB = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.EnumDesktopWindows.argtypes = [wintypes.HANDLE, CB, wintypes.LPARAM]
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        found = []

        @CB
        def _cb(hwnd, _):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids and user32.IsWindowVisible(hwnd):
                found.append(hwnd)
            return True

        user32.EnumDesktopWindows(hdesk, _cb, 0)
        # msc_rpa 桌面在 Chrome 退出后可能残留空桌面，桌面上确实有 m_chrome 窗口才切过去
        if not found:
            return False
        switch_desktop(DESKTOP_NAME)
        return True

    @staticmethod
    def hide_window():
        """show_window() 的反操作：从 msc_rpa 桌面切回用户默认桌面"""
        switch_desktop('Default')

    def run_chrome_process(self):
        """单纯启动一个能被接管的chrome进程，推荐直接用run_chrome

        hidden：False 正常显示；True 启动到独立 Win32 桌面 msc_rpa（看不到窗口）
        """
        if not isinstance(self.hidden, (bool, type(None))):
            raise ValueError(f'hidden 只支持 True / False，收到: {self.hidden!r}')
        self.clear_chrome_process()
        time.sleep(0.2)
        self.reset_crash_state()

        chrome_path = get_chrome_path()
        args = {*self._arguments_list, *self._arguments_list_user, *self._arguments_list_once}
        args.add(f'--user-data-dir={get_user_data_dir()}')  # 读取用户信息（随 BASE_DIR 动态解析）
        if self.hidden:
            # 隐藏桌面上的窗口会被 Chrome 当作被遮挡/在后台 → 关掉节流三件套，防止降频
            args.add('--disable-backgrounding-occluded-windows')
            args.add('--disable-renderer-backgrounding')
            args.add('--disable-background-timer-throttling')
            logger.info(f'hidden=True: 将在独立桌面 {DESKTOP_NAME} 上启动')

        cmdline = f'"{chrome_path}" ' + ' '.join(args)
        logger.info(f'运行 M_CHROME:{PORT} {chrome_path}')
        if self.hidden:
            _launch_on_desktop(cmdline)
        else:
            run_cmd_subprocess(cmdline)
        time.sleep(1)

    @staticmethod
    def clear_chrome_process():
        """进程清理"""
        processes_clear('M_CHROME 相关进程清理', M_CHROME_NAME)

    def get_chrome(self, run_chrome=True, bring_to_front=True):
        """启动并接管chrome，若已经启动则直接接管；bring_to_front=False 时不动窗口焦点（只读查看用）"""
        if run_chrome:
            cmd = f'tasklist | findstr {M_CHROME_NAME}'
            result = run_cmd(cmd)
            logger.info(f'{cmd}\n{result}')
            if M_CHROME_NAME not in result:
                self.run_chrome_process()

        logger.info(f'接管 M_CHROME:{PORT}')

        @dec_while_try(TIMEOUT, 0.5, out_error=True)
        def connect():
            self.playwright = sync_playwright().start()
            try:
                self.browser = self.playwright.chromium.connect_over_cdp(f'http://127.0.0.1:{PORT}')
            except Exception:
                self.playwright.stop()
                self.playwright = None
                raise

        connect()
        self.context = self.browser.contexts[0]
        logger.info(f'{id(self.context)=}')
        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        if bring_to_front:
            self.page.bring_to_front()  # 激活标签页，可以取消地址栏焦点
        self._bind_pages()
        return self.page

    def _bind_pages(self):
        """记录当前标签，并监听 context 的 page 事件（网站自己弹出的新标签能实时收到）"""
        self._pages = set(self.context.pages)
        self._new_pages = []
        queue = self._new_pages  # 绑定当前队列对象，旧 context 的事件不会串到新队列
        self.context.on('page', lambda page: queue.append(page))

    def re_cdp(self):
        """强制同步 CDP 的标签页列表。

        Playwright 的 connect_over_cdp 发现不了浏览器层面新开的标签（用户手动开、外部开），
        context.pages 不会自己更新，需要借一次 cdp 会话触发同步"""
        pages = self.context.pages
        if pages:
            self.context.new_cdp_session(pages[0]).detach()
        else:
            self.browser.new_context().close()

    def pages(self) -> list[Page]:
        """获取当前所有标签"""
        self.re_cdp()
        return self.context.pages

    def get_url(self, page=None):
        if not page:
            page = self.page
        self.re_cdp()
        return page.url

    def page_list(self) -> list[dict]:
        """列出当前所有标签页（序号、标题、地址），只读"""
        return [{'index': i, 'title': page.title(), 'url': page.url}
                for i, page in enumerate(self.pages())]

    def get_page(self, keyword: str, timeout=TIMEOUT, ignore_error=False) -> Page | None:
        """按地址或标题的关键字查找已打开的标签页（不切换焦点）"""
        for _ in while_time(timeout):
            for page in self.pages():
                if keyword in page.url or keyword in page.title():
                    return page
        if not ignore_error:
            raise TimeoutError(f'未找到标签页: {keyword}')
        return None

    def screenshot(self, path=None, page=None, full_page=False):
        """截图（不抢焦点）；传 path 则保存并返回绝对路径，否则返回 png bytes"""
        page = page or self.page
        data = page.screenshot(full_page=full_page)
        if path:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return str(path.absolute())
        return data

    def new_page(self, url=''):
        """创建新页面"""
        page = self.context.new_page()
        page.bring_to_front()
        self._pages = set(self.pages())
        if url:
            page.goto(url)
        return page

    def get_new_page(self, timeout=TIMEOUT, ignore_error=False):
        """获取网站自己打开的新页面（page 事件驱动，立即返回；超时抛 TimeoutError 或 ignore_error=True 返回 None）"""
        logger.info('获取新标签页')
        new_page: Page | None = None

        if self._new_pages:
            new_page = self._new_pages.pop(0)
        else:
            try:
                new_page = self.context.wait_for_event('page', timeout=timeout * 1000)
            except PlaywrightTimeoutError:
                if not ignore_error:
                    raise TimeoutError('获取新标签超时.')
            else:
                if new_page in self._new_pages:  # wait_for_event 拿到的页同时也会进队列，去重
                    self._new_pages.remove(new_page)

        if new_page is not None:
            self._pages = set(self.context.pages)
        logger.info(new_page)
        return new_page

    def close_other_pages(self, *, retain_pages=()):
        """关闭其他标签"""
        if not retain_pages:
            retain_pages = [self.page]
        logger.info('关闭其他标签.')
        for page in self.pages():
            if page not in retain_pages:
                page.close()
        # self.page = retain_pages[0]
        # self.page.bring_to_front()
        self._pages = set(self.pages())

    def close_all_pages(self, *, goto_url='', timeout: float | int | None = None):
        """关闭所有标签，并打开新标签"""
        self.page = self.context.new_page()
        logger.info('关闭所有标签.')
        for page in self.pages():
            if page is not self.page:
                page.close()
        self.page.goto(goto_url, timeout=timeout)
        self.page.bring_to_front()
        self._pages = set(self.pages())

    def exit(self):
        """关闭浏览器连接（不会结束 chrome 进程）"""
        logger.info('关闭 M_CHROME.')
        try:
            if self.context:
                self.context.close()
        except Exception:
            logger.exception('关闭 context 异常')
        try:
            if self.browser:
                self.browser.close()
        except Exception:
            logger.exception('关闭 browser 异常')
        try:
            if self.playwright:
                self.playwright.stop()
        except Exception:
            logger.exception('停止 playwright 异常')
        finally:
            self.playwright = self.browser = self.context = self.page = None

    def new_context(self):
        """新开一个浏览器上下文，复制原本的storage_state，返回旧的context"""
        old_context = self.context
        self.context = self.browser.new_context(no_viewport=True, storage_state=old_context.storage_state())
        self.page = self.context.new_page()
        self.page.bring_to_front()
        self._bind_pages()
        return old_context

    @staticmethod
    def event_click(locator: Locator, timeout=TIMEOUT, ignore_error=False):
        """发送点击信号"""
        locator.dispatch_event('click')

    @staticmethod
    def js_click(locator: Locator, timeout=TIMEOUT, ignore_error=False):
        """通过js点击元素"""
        dec_while_try(timeout, ignore_error=ignore_error)(locator.evaluate)("el => el.click()")

    @staticmethod
    def page_fetch(page: Page, url: str, method='GET', headers: dict | None = None, body=None):
        """在页面上下文里发同源请求（自动带该页面的登录态/cookie），返回 {'status': int, 'data': 解析结果}"""
        return page.evaluate('''async ({url, method, headers, body}) => {
            const resp = await fetch(url, {
                method,
                headers: headers || {},
                body: body === null ? undefined : (typeof body === 'string' ? body : JSON.stringify(body)),
                credentials: 'same-origin',
            });
            const text = await resp.text();
            let data = text;
            try { data = JSON.parse(text); } catch (e) {}
            return {status: resp.status, data};
        }''', {'url': url, 'method': method, 'headers': headers or {}, 'body': body})

    @staticmethod
    def set_value(locator: Locator, value):
        """通过js设置元素value属性"""
        locator.evaluate('(el, value) => el.value = value', value)

    @staticmethod
    def set_attribute(locator: Locator, attribute: str, value):
        """通过js设置元素属性"""
        locator.evaluate('(el, [attr, value]) => el.setAttribute(attr, value)', [attribute, value])

    @staticmethod
    def remove_attribute(locator: Locator, attribute: str):
        """通过js删除元素属性"""
        locator.evaluate('(el, attr) => el.removeAttribute(attr)', attribute)

    @staticmethod
    def set_style(locator: Locator, style: dict):
        """通过js给元素设置style样式"""
        locator.evaluate('(el, style) => Object.assign(el.style, style)', style)

    @staticmethod
    def scroll_to_top(locator: Locator, offset=0):
        """使容器滚动到顶部，可设置向下偏离多少像素"""
        locator.evaluate('(el, offset) => el.scrollTop = offset', offset)

    @staticmethod
    def scroll_to_start(locator: Locator, smooth=True):
        """使元素滚动到屏幕顶部，smooth=是否平滑滚动"""
        behavior = 'smooth' if smooth else 'instant'
        locator.evaluate('(el, behavior) => el.scrollIntoView({block: "start", behavior})', behavior)
