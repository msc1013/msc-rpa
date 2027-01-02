"""AI 浏览器 CLI 的页面动作封装。"""
import json
import re
import time
from pathlib import Path

from msc.browser import snapshot as snapshot_mod
from msc.browser.errors import BrowserError


def _timeout_ms(session) -> int:
    return max(1, int(float(session.timeout) * 1000))


def _page(session):
    if session.page is None:
        raise BrowserError('NO_PAGE', '当前没有可用的页面')
    return session.page


def _ensure_url(url: str) -> str:
    url = (url or '').strip()
    if not url:
        raise BrowserError('BAD_ARGS', 'URL 不能为空')
    if not re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', url):
        url = 'https://' + url
    return url


def _resolve_target(session, target: str):
    """解析 ref（e1）或 Playwright 选择器，返回唯一的 Locator。"""
    page = _page(session)
    target = (target or '').strip()
    if not target:
        raise BrowserError('BAD_ARGS', '目标元素不能为空')

    if re.fullmatch(r'e\d+', target):
        for frame in page.frames:
            try:
                locator = frame.locator(f'[data-msc-ref="{target}"]')
                count = locator.count()
            except Exception:
                continue
            if count == 1:
                return locator
            if count > 1:
                return locator.first
        raise BrowserError(
            'STALE_REF',
            f'元素引用 {target} 不存在或已失效',
            '页面可能已变化，请先重新执行 msc-browser snapshot',
        )

    try:
        locator = page.locator(target)
        count = locator.count()
    except Exception as exc:
        raise BrowserError(
            'INVALID_SELECTOR',
            f'无效的元素定位表达式: {target}',
            '可以使用 snapshot 返回的 ref（如 e3），或 Playwright 选择器（CSS / role=... / text=...）',
        ) from exc
    if count == 0:
        raise BrowserError(
            'NOT_FOUND',
            f'未找到元素: {target}',
            '请先执行 msc-browser snapshot 查看当前页面的可交互元素',
        )
    if count > 1:
        raise BrowserError(
            'AMBIGUOUS',
            f'找到 {count} 个匹配元素: {target}',
            '请使用更精确的选择器，或 snapshot 返回的 ref',
        )
    return locator


def goto(session, url: str) -> dict:
    url = _ensure_url(url)
    _page(session).goto(url, wait_until='domcontentloaded', timeout=_timeout_ms(session))
    return {'url': url}


def back(session) -> dict:
    page = _page(session)
    before = page.url
    page.go_back(wait_until='domcontentloaded', timeout=_timeout_ms(session))
    return {'moved': page.url != before}


def forward(session) -> dict:
    page = _page(session)
    before = page.url
    page.go_forward(wait_until='domcontentloaded', timeout=_timeout_ms(session))
    return {'moved': page.url != before}


def reload(session) -> dict:
    _page(session).reload(wait_until='domcontentloaded', timeout=_timeout_ms(session))
    return {'reloaded': True}


def click(session, target: str, button: str = 'left', count: int = 1) -> dict:
    locator = _resolve_target(session, target)
    locator.click(button=button, click_count=count, timeout=_timeout_ms(session))
    return {'target': target}


def dblclick(session, target: str) -> dict:
    locator = _resolve_target(session, target)
    locator.dblclick(timeout=_timeout_ms(session))
    return {'target': target}


def fill(session, target: str, text: str) -> dict:
    locator = _resolve_target(session, target)
    locator.fill(text, timeout=_timeout_ms(session))
    return {'target': target}


def type_text(session, target: str, text: str, delay: float = 0.0) -> dict:
    locator = _resolve_target(session, target)
    kwargs = {'timeout': _timeout_ms(session)}
    if delay and delay > 0:
        kwargs['delay'] = delay
    locator.press_sequentially(text, **kwargs)
    return {'target': target}


def press(session, key: str, target: str | None = None) -> dict:
    page = _page(session)
    if target:
        locator = _resolve_target(session, target)
        locator.press(key, timeout=_timeout_ms(session))
    else:
        page.keyboard.press(key)
    return {'key': key, 'target': target}


def select(session, target: str, values: list[str]) -> dict:
    locator = _resolve_target(session, target)
    locator.select_option(values, timeout=_timeout_ms(session))
    selected = []
    try:
        selected = locator.evaluate(
            'el => Array.from(el.selectedOptions || []).map(o => ({value: o.value, text: (o.textContent || "").trim()}))'
        )
    except Exception:
        pass
    return {'target': target, 'selected': selected}


def check(session, target: str) -> dict:
    locator = _resolve_target(session, target)
    locator.check(timeout=_timeout_ms(session))
    return {'target': target}


def uncheck(session, target: str) -> dict:
    locator = _resolve_target(session, target)
    locator.uncheck(timeout=_timeout_ms(session))
    return {'target': target}


def hover(session, target: str) -> dict:
    locator = _resolve_target(session, target)
    locator.hover(timeout=_timeout_ms(session))
    return {'target': target}


def scroll_to(session, target: str) -> dict:
    locator = _resolve_target(session, target)
    locator.scroll_into_view_if_needed(timeout=_timeout_ms(session))
    return {'target': target}


def scroll(session, dx: int = 0, dy: int = 700) -> dict:
    page = _page(session)
    pos = page.evaluate(
        '([dx, dy]) => { window.scrollBy(dx, dy); return [window.scrollX, window.scrollY]; }',
        [int(dx), int(dy)],
    )
    if isinstance(pos, list) and len(pos) >= 2:
        return {'x': pos[0], 'y': pos[1]}
    return {'x': None, 'y': None}


def upload(session, target: str, files: list[str]) -> dict:
    locator = _resolve_target(session, target)
    abs_files = []
    for file in files:
        path = Path(file).expanduser()
        if not path.exists():
            raise BrowserError('FILE_NOT_FOUND', f'文件不存在: {file}', '请传本地文件的绝对路径')
        if not path.is_file():
            raise BrowserError('BAD_ARGS', f'不是文件: {file}', '请传具体文件路径')
        abs_files.append(str(path.resolve()))
    locator.set_input_files(abs_files, timeout=_timeout_ms(session))
    return {'target': target, 'files': abs_files}


def wait(session, ms: int | None = None, selector: str | None = None,
         text: str | None = None, url: str | None = None,
         load: str | None = None) -> dict:
    page = _page(session)
    if ms is None and not any([selector, text, url, load]):
        raise BrowserError('BAD_ARGS', 'wait 需要至少指定 --ms / --selector / --text / --url / --load 之一')
    timeout_ms = _timeout_ms(session)
    result = {}

    if ms is not None:
        time.sleep(max(0, int(ms)) / 1000.0)
        result['waited_ms'] = int(ms)

    if selector:
        page.locator(selector).first.wait_for(state='visible', timeout=timeout_ms)
        result['selector'] = selector
    if text:
        page.get_by_text(text, exact=False).first.wait_for(state='visible', timeout=timeout_ms)
        result['text'] = text
    if load:
        if load not in ('load', 'domcontentloaded', 'networkidle'):
            raise BrowserError('BAD_ARGS', f'不支持的 load 状态: {load}', '可选 load / domcontentloaded / networkidle')
        page.wait_for_load_state(load, timeout=timeout_ms)
        result['load'] = load
    if url:
        deadline = time.monotonic() + float(session.timeout)
        while time.monotonic() < deadline:
            if url in page.url:
                result['url'] = url
                break
            time.sleep(0.2)
        else:
            raise BrowserError(
                'TIMEOUT',
                f'等待 URL 包含 {url!r} 超时，当前 URL: {page.url}',
                '可增大 --timeout 或先执行 snapshot 查看当前页面',
            )
    return result


def eval_js(session, code: str) -> dict:
    if not code or not code.strip():
        raise BrowserError('BAD_ARGS', 'eval 需要 JavaScript 代码')
    result = _page(session).evaluate(code)
    return {'result': result}


def get_text(session, target: str | None = None, max_chars: int = 4000) -> dict:
    page = _page(session)
    max_chars = max(0, int(max_chars))
    if target:
        locator = _resolve_target(session, target)
        text = locator.inner_text(timeout=_timeout_ms(session))
    else:
        text = page.evaluate("() => document.body ? (document.body.innerText || '') : ''") or ''
    text = str(text).strip()
    truncated = False
    if max_chars and len(text) > max_chars:
        text = text[:max_chars]
        truncated = True
    return {'text': text, 'truncated': truncated, 'length': len(text)}


def get_html(session, target: str | None = None, max_chars: int = 5000) -> dict:
    page = _page(session)
    max_chars = max(0, int(max_chars))
    if target:
        locator = _resolve_target(session, target)
        html = locator.evaluate('el => el.outerHTML')
    else:
        html = page.content()
    html = str(html)
    truncated = False
    if max_chars and len(html) > max_chars:
        html = html[:max_chars]
        truncated = True
    return {'html': html, 'truncated': truncated, 'length': len(html)}


def screenshot(session, path: str | None = None, full_page: bool = False,
               annotated: bool = False) -> dict:
    page = _page(session)
    if path:
        out_path = Path(path).expanduser()
        if not out_path.is_absolute():
            out_path = Path.cwd() / out_path
    else:
        from datetime import datetime
        stamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f')[:-3]
        out_path = Path.cwd() / 'logs' / 'browser' / f'screenshot_{stamp}.png'
    out_path.parent.mkdir(parents=True, exist_ok=True)

    annotated_count = 0
    try:
        if annotated:
            snap = snapshot_mod.build_snapshot(session, max_elements=200, max_text=0)
            annotated_count = len(snap['elements'])
            snapshot_mod.add_overlays(page)
        page.screenshot(path=str(out_path), full_page=full_page)
    finally:
        if annotated:
            snapshot_mod.remove_overlays(page)
    size = out_path.stat().st_size if out_path.exists() else 0
    result = {'path': str(out_path.resolve()), 'bytes': size, 'full_page': bool(full_page),
              'annotated': bool(annotated)}
    if annotated:
        result['annotated_refs'] = annotated_count
    return result


def fetch(session, url: str, method: str = 'GET', headers: dict | None = None,
          body: str | None = None) -> dict:
    """在页面上下文里发同源请求（自动携带登录态/cookie）。"""
    page = _page(session)
    try:
        parsed_body = json.loads(body) if isinstance(body, str) else body
    except json.JSONDecodeError:
        parsed_body = body
    from msc.patchright import MPatchright
    result = MPatchright.page_fetch(page, url, method=method, headers=headers or {}, body=parsed_body)
    return {'status': result.get('status'), 'data': result.get('data')}
