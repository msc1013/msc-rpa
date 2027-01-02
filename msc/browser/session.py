"""单次 CLI 调用内的浏览器连接、状态与标签页管理。

坚持“无 Python 常驻服务”：每次命令启动一个短命 Python 进程，连接已经运行的
m_chrome（或按需启动它），执行完只断开 Playwright/CDP，不关闭 Chrome 和已有标签页。
"""
import json
import os
import time
from pathlib import Path

import psutil
import requests

from msc import chrome
from msc.browser.errors import BrowserError
from msc.config import get_base_dir


def _state_path() -> Path:
    return get_base_dir() / '.msc-browser' / 'state.json'


def load_state() -> dict:
    path = _state_path()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(data: dict):
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except Exception:
                pass


def import_patchright():
    """延迟导入 patchright，未安装时给出可执行的安装提示。"""
    try:
        from msc.patchright import MPatchright
    except ImportError as exc:
        raise BrowserError(
            'BROWSER_DEPENDENCY_MISSING',
            '缺少浏览器依赖 patchright，无法操作浏览器',
            '请先执行: pip install "msc-rpa[browser]"',
        ) from exc
    return MPatchright


def chrome_pids() -> list[int]:
    """返回当前所有 m_chrome 进程 PID（含 Chrome 子进程）。"""
    pids = []
    for proc in psutil.process_iter(['name']):
        try:
            if (proc.info.get('name') or '').lower() == chrome.M_CHROME_NAME.lower():
                pids.append(proc.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return pids


def cdp_version(timeout: float = 1.5) -> dict | None:
    """读取 CDP /json/version，失败返回 None。"""
    try:
        resp = requests.get(f'http://127.0.0.1:{chrome.PORT}/json/version', timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def _existing_chrome_exe() -> str | None:
    root = chrome.get_chrome_root()
    for exe in root.glob(f'*/{chrome.M_CHROME_NAME}'):
        return str(exe.absolute())
    for exe in root.glob('*/chrome.exe'):
        return str(exe.absolute())
    return None


def chrome_status() -> dict:
    """只读查看 Chrome 进程与 CDP 端口状态，不依赖 patchright。"""
    pids = chrome_pids()
    version = cdp_version() if pids else None
    tabs = []
    if version:
        try:
            targets = chrome.cdp_pages()
            tabs = [t for t in targets if isinstance(t, dict) and t.get('type') == 'page']
        except Exception:
            tabs = []
    return {
        'running': bool(pids),
        'pids': pids,
        'port': chrome.PORT,
        'cdp_ready': bool(version),
        'browser': (version or {}).get('Browser'),
        'base_dir': str(get_base_dir()),
        'chrome_path': _existing_chrome_exe(),
        'user_data_dir': str(chrome.get_user_data_dir()),
        'tabs': tabs,
    }


def launch_chrome(hidden: bool = False, timeout: float = 20.0) -> dict:
    """启动 m_chrome 并等待 CDP 就绪；已经运行时直接返回。"""
    pids = chrome_pids()
    if pids:
        version = cdp_version(timeout=2)
        if version:
            return {'started': False, 'already_running': True, **chrome_status()}
        raise BrowserError(
            'CHROME_NOT_CDP',
            '检测到 m_chrome 进程，但 9222 调试端口不可用',
            '请先执行 msc-browser chrome stop，再重新执行 msc-browser chrome start',
        )

    MPatchright = import_patchright()
    m = MPatchright()
    m.hidden = bool(hidden)
    try:
        m.get_chrome(run_chrome=True, bring_to_front=False)
    finally:
        try:
            m.disconnect()
        except Exception:
            pass

    deadline = time.monotonic() + max(timeout, 1.0)
    while time.monotonic() < deadline:
        if cdp_version(timeout=1):
            return {'started': True, 'already_running': False, **chrome_status()}
        time.sleep(0.2)
    raise BrowserError(
        'CHROME_START_FAILED',
        'm_chrome 启动超时，9222 调试端口未就绪',
        '请检查 BASE_DIR/chrome-win64 是否包含 m_chrome.exe，或先手动启动浏览器',
    )


def stop_chrome() -> dict:
    """关闭所有 m_chrome 进程（不会影响普通 Chrome）。"""
    pids = chrome_pids()
    if not pids:
        return {'stopped': False, 'pids': [], 'remaining': []}
    for pid in pids:
        try:
            psutil.Process(pid).kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and chrome_pids():
        for pid in chrome_pids():
            try:
                psutil.Process(pid).kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        time.sleep(0.2)
    remaining = chrome_pids()
    return {'stopped': not remaining, 'pids': pids, 'remaining': remaining}


def show_chrome_window() -> dict:
    MPatchright = import_patchright()
    m = MPatchright()
    shown = m.show_window()
    return {'shown': bool(shown)}


def hide_chrome_window() -> dict:
    MPatchright = import_patchright()
    MPatchright.hide_window()
    return {'hidden': True}


class BrowserSession:
    """一次 CLI 命令生命周期内的浏览器会话。"""

    def __init__(self, timeout: float = 15.0, auto_launch: bool = True,
                 hidden: bool = False, dialog_policy: str = 'dismiss',
                 tab_index: int | None = None, require_selection: bool = True):
        self.timeout = timeout
        self.auto_launch = auto_launch
        self.hidden = hidden
        self.dialog_policy = dialog_policy
        self.tab_index = tab_index
        self.require_selection = require_selection
        self.m = None
        self.page = None
        self.state = {}
        self.snapshot_version = 0
        self.dialogs = []
        self._dialog_pages = set()

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.disconnect()

    def connect(self):
        self.state = load_state()
        try:
            self.snapshot_version = int(self.state.get('snapshot_version', 0) or 0)
        except (TypeError, ValueError):
            self.snapshot_version = 0

        MPatchright = import_patchright()
        pids = chrome_pids()
        if not pids:
            if not self.auto_launch:
                raise BrowserError(
                    'CHROME_NOT_RUNNING',
                    '未检测到正在运行的 m_chrome',
                    '请先执行 msc-browser chrome start，或去掉 --no-launch 让命令自动启动',
                )
            self.m = MPatchright()
            self.m.hidden = bool(self.hidden)
            self.m.get_chrome(run_chrome=True, bring_to_front=False)
        else:
            if not cdp_version(timeout=2):
                raise BrowserError(
                    'CHROME_NOT_CDP',
                    '检测到 m_chrome 进程，但 9222 调试端口不可用',
                    '执行 msc-browser chrome stop 后再重新启动浏览器',
                )
            self.m = MPatchright()
            self.m.get_chrome(run_chrome=False, bring_to_front=False)

        pages = self.pages()
        if not pages:
            self.page = self.m.new_page() if self.require_selection else None
        else:
            self.page = self._select_page(pages)
        self._attach_dialog(self.page)
        return self

    def _select_page(self, pages):
        if self.tab_index is not None:
            if self.tab_index < 0 or self.tab_index >= len(pages):
                raise BrowserError(
                    'TAB_NOT_FOUND',
                    f'标签页索引 {self.tab_index} 不存在（共 {len(pages)} 个）',
                    '先执行 msc-browser tabs 查看所有标签页',
                )
            return pages[self.tab_index]

        if len(pages) == 1:
            return pages[0]

        active_url = self.state.get('active_url')
        active_title = self.state.get('active_title')
        if active_url:
            exact = []
            url_only = []
            for page in pages:
                try:
                    if page.url != active_url:
                        continue
                except Exception:
                    continue
                url_only.append(page)
                try:
                    if not active_title or page.title() == active_title:
                        exact.append(page)
                except Exception:
                    if not active_title:
                        exact.append(page)
            if len(exact) == 1:
                return exact[0]
            if len(url_only) == 1:
                return url_only[0]
            if len(exact) > 1 or len(url_only) > 1:
                if self.require_selection:
                    raise BrowserError(
                        'TAB_AMBIGUOUS',
                        f'有多个标签页与上次活动页匹配（{active_url}），无法自动确定目标',
                        '先执行 msc-browser tabs，再用 --tab INDEX 明确指定标签页',
                    )
                return None

        if self.require_selection:
            raise BrowserError(
                'TAB_NOT_SPECIFIED',
                f'当前有 {len(pages)} 个标签页，且无法确定上次活动页',
                '先执行 msc-browser tabs，再用 --tab INDEX 明确指定目标标签页',
            )
        return None

    def pages(self) -> list:
        if not self.m:
            return []
        try:
            return self.m.pages()
        except Exception:
            try:
                return list(self.m.context.pages)
            except Exception:
                return []

    def page_index(self) -> int | None:
        if self.page is None:
            return None
        try:
            pages = self.pages()
            if self.page in pages:
                return pages.index(self.page)
        except Exception:
            pass
        return None

    def set_page(self, page, activate: bool = False):
        if page is None:
            return
        if activate:
            try:
                page.bring_to_front()
            except Exception:
                pass
        self.page = page
        self._attach_dialog(page)

    def page_summary(self) -> dict:
        summary = {'tab': self.page_index()}
        if self.page is not None:
            try:
                summary['url'] = self.page.url
                summary['title'] = self.page.title()
            except Exception:
                pass
        return summary

    def _attach_dialog(self, page):
        if page is None:
            return
        try:
            if page in self._dialog_pages:
                return
            page.on('dialog', self._handle_dialog)
            self._dialog_pages.add(page)
        except Exception:
            pass

    def _handle_dialog(self, dialog):
        try:
            dtype = dialog.type
        except Exception:
            dtype = ''
        try:
            message = dialog.message
        except Exception:
            message = ''
        try:
            default_value = dialog.default_value
        except Exception:
            default_value = None
        self.dialogs.append({
            'type': dtype,
            'message': message,
            'default_value': default_value,
            'handled': self.dialog_policy,
        })
        try:
            if self.dialog_policy == 'accept':
                if dtype == 'prompt':
                    dialog.accept(default_value or '')
                else:
                    dialog.accept()
            else:
                dialog.dismiss()
        except Exception:
            pass

    def new_tab(self, url: str | None = None):
        page = self.m.new_page(url or '')
        self.set_page(page, activate=True)
        return page

    def select_tab(self, index: int):
        pages = self.pages()
        if index < 0 or index >= len(pages):
            raise BrowserError(
                'TAB_NOT_FOUND',
                f'标签页索引 {index} 不存在（共 {len(pages)} 个）',
                '先执行 msc-browser tabs 查看所有标签页',
            )
        page = pages[index]
        self.set_page(page, activate=True)
        return page

    def close_tab(self, index: int) -> dict:
        pages = self.pages()
        if not pages:
            raise BrowserError('NO_TABS', '当前没有可关闭的标签页')
        if index is None:
            raise BrowserError(
                'BAD_ARGS',
                '关闭标签页必须明确指定索引',
                '先执行 msc-browser tabs，再执行 msc-browser close-tab INDEX',
            )
        if index < 0 or index >= len(pages):
            raise BrowserError(
                'TAB_NOT_FOUND',
                f'标签页索引 {index} 不存在（共 {len(pages)} 个）',
                '先执行 msc-browser tabs 查看所有标签页',
            )
        pages[index].close()
        remaining = self.pages()
        if remaining:
            self.set_page(remaining[min(index, len(remaining) - 1)], activate=False)
        else:
            new_page = self.m.new_page('about:blank')
            self.set_page(new_page, activate=True)
        return {'closed_index': index, 'active_index': self.page_index()}

    def persist_state(self):
        state = dict(self.state)
        try:
            if self.page is not None and not self.page.is_closed():
                state['active_url'] = self.page.url
                state['active_title'] = self.page.title()
                state['active_index'] = self.page_index()
        except Exception:
            pass
        state['snapshot_version'] = self.snapshot_version
        try:
            save_state(state)
        except Exception:
            pass

    def disconnect(self):
        if self.m is not None:
            try:
                self.persist_state()
            except Exception:
                pass
            try:
                self.m.disconnect()
            except Exception:
                pass
        self.m = None
        self.page = None
        self._dialog_pages = set()
