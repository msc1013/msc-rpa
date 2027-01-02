"""msc-browser：给 AI 使用的无状态浏览器 CLI。

每条命令都是独立短命进程：连接已经运行的 m_chrome（或按需启动），执行一个动作，
输出一份 JSON 到 stdout，然后只断开 Playwright/CDP 连接，不关闭 Chrome 和标签页。
"""
import argparse
import json
import sys

from msc.browser.errors import BrowserError


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise BrowserError('BAD_ARGS', message, exit_code=2)


def _common_parser(suppress_defaults: bool = False) -> argparse.ArgumentParser:
    """公共参数。

    根命令与子命令都要接受这些参数。子命令解析器必须用 ``SUPPRESS`` 默认值，
    否则会把写在子命令之前的公共参数覆盖回默认值。
    """
    parser = argparse.ArgumentParser(add_help=False)

    def default(value):
        return argparse.SUPPRESS if suppress_defaults else value

    parser.add_argument('--base-dir', default=default(None), help='MSC BASE_DIR（默认当前工作目录，也可用 MSC_BASE_DIR）')
    parser.add_argument('--tab', type=int, default=default(None), help='指定标签页索引（默认沿用上次活动标签页）')
    parser.add_argument('--timeout', type=float, default=default(15.0), help='单步操作超时时间（秒），默认 15')
    parser.add_argument('--no-launch', action='store_true', default=default(False), help='Chrome 未运行时不自动启动')
    parser.add_argument('--hidden', action='store_true', default=default(False), help='需要自动启动 Chrome 时启动到隐藏桌面 msc_rpa')
    parser.add_argument('--dialog', choices=('dismiss', 'accept'), default=default('dismiss'),
                        help='遇到 alert/confirm/prompt 弹窗时的处理方式，默认 dismiss')
    parser.add_argument('--observe', choices=('none', 'page', 'snapshot'), default=default('page'),
                        help='动作执行后附带的结果：none / page（默认）/ snapshot')
    parser.add_argument('--pretty', action='store_true', default=default(False), help='JSON 格式化输出')
    return parser


def build_parser() -> argparse.ArgumentParser:
    from msc import __version__

    common = _common_parser(suppress_defaults=False)
    sub_common = _common_parser(suppress_defaults=True)
    parser = JsonArgumentParser(
        prog='msc-browser',
        description='给 AI 使用的 m_chrome 无状态 CLI（输出 JSON）',
        parents=[common],
    )
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('status', parents=[sub_common], help='查看 Chrome 进程 / CDP 端口 / 标签页状态')
    p = sub.add_parser('guide', parents=[sub_common], help='输出给 AI 使用的浏览器 CLI 操作卡（Markdown）')
    p = sub.add_parser('chrome', parents=[sub_common], help='浏览器进程管理：status / start / stop / show / hide')
    p.add_argument('action', nargs='?', choices=('status', 'start', 'stop', 'show', 'hide'), default='status')

    p = sub.add_parser('tabs', parents=[sub_common], help='列出所有标签页')
    p = sub.add_parser('new-tab', parents=[sub_common], help='新建标签页')
    p.add_argument('url', nargs='?', default=None)
    p = sub.add_parser('switch', parents=[sub_common], help='切换活动标签页')
    p.add_argument('index', type=int)
    p = sub.add_parser('close-tab', parents=[sub_common], help='关闭指定索引的标签页（必须显式指定 INDEX）')
    p.add_argument('index', type=int, help='要关闭的标签页索引，先用 tabs 查看')

    p = sub.add_parser('goto', parents=[sub_common], help='当前标签页跳转到 URL')
    p.add_argument('url')
    sub.add_parser('back', parents=[sub_common], help='后退')
    sub.add_parser('forward', parents=[sub_common], help='前进')
    sub.add_parser('reload', parents=[sub_common], help='刷新')

    p = sub.add_parser('snapshot', parents=[sub_common], help='获取页面结构快照与元素 ref')
    p.add_argument('--max-elements', type=int, default=150, help='最多返回的可交互元素数，默认 150')
    p.add_argument('--max-text', type=int, default=2000, help='最多返回的页面可见文本字符数，0 表示不返回')

    p = sub.add_parser('text', parents=[sub_common], help='读取页面或元素文本')
    p.add_argument('target', nargs='?', default=None)
    p.add_argument('--max-chars', type=int, default=4000)
    p = sub.add_parser('html', parents=[sub_common], help='读取页面或元素 HTML')
    p.add_argument('target', nargs='?', default=None)
    p.add_argument('--max-chars', type=int, default=5000)

    p = sub.add_parser('click', parents=[sub_common], help='点击元素（ref 或 Playwright 选择器）')
    p.add_argument('target')
    p.add_argument('--button', choices=('left', 'right', 'middle'), default='left')
    p.add_argument('--count', type=int, default=1)
    p = sub.add_parser('dblclick', parents=[sub_common], help='双击元素')
    p.add_argument('target')
    p = sub.add_parser('fill', parents=[sub_common], help='清空并填写输入框')
    p.add_argument('target')
    p.add_argument('text')
    p = sub.add_parser('type', parents=[sub_common], help='逐字输入文本')
    p.add_argument('target')
    p.add_argument('text')
    p.add_argument('--delay', type=float, default=0.0, help='每个字符间隔毫秒数')
    p = sub.add_parser('press', parents=[sub_common], help='按下键盘按键（可指定目标元素）')
    p.add_argument('key')
    p.add_argument('--target', default=None)
    p = sub.add_parser('select', parents=[sub_common], help='下拉框选择选项')
    p.add_argument('target')
    p.add_argument('values', nargs='+')
    p = sub.add_parser('check', parents=[sub_common], help='勾选复选框/单选框')
    p.add_argument('target')
    p = sub.add_parser('uncheck', parents=[sub_common], help='取消勾选')
    p.add_argument('target')
    p = sub.add_parser('hover', parents=[sub_common], help='悬停在元素上')
    p.add_argument('target')
    p = sub.add_parser('scroll-to', parents=[sub_common], help='滚动到元素位置')
    p.add_argument('target')
    p = sub.add_parser('scroll', parents=[sub_common], help='页面滚动')
    p.add_argument('--dx', type=int, default=0)
    p.add_argument('--dy', type=int, default=700)
    p = sub.add_parser('upload', parents=[sub_common], help='给文件输入框上传本地文件')
    p.add_argument('target')
    p.add_argument('files', nargs='+')

    p = sub.add_parser('wait', parents=[sub_common], help='等待时间 / 元素 / 文本 / URL / 加载状态')
    p.add_argument('--ms', type=int, default=None)
    p.add_argument('--selector', default=None)
    p.add_argument('--text', default=None)
    p.add_argument('--url', default=None)
    p.add_argument('--load', choices=('load', 'domcontentloaded', 'networkidle'), default=None)

    p = sub.add_parser('screenshot', parents=[sub_common], help='截图（可标注元素 ref）')
    p.add_argument('--path', default=None)
    p.add_argument('--full-page', action='store_true')
    p.add_argument('--annotated', action='store_true')

    p = sub.add_parser('eval', parents=[sub_common], help='在页面上下文执行 JavaScript')
    p.add_argument('code', nargs='?', default=None)
    p.add_argument('--file', default=None)

    p = sub.add_parser('fetch', parents=[sub_common], help='在页面上下文发同源请求（自动带登录态）')
    p.add_argument('url')
    p.add_argument('--method', default='GET')
    p.add_argument('--headers', default=None, help='JSON 对象字符串')
    p.add_argument('--body', default=None)

    return parser


def _ensure_url(url: str) -> str:
    import re
    url = (url or '').strip()
    if not url:
        raise BrowserError('BAD_ARGS', 'URL 不能为空')
    if not re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', url):
        url = 'https://' + url
    return url


def _load_ai_guide() -> str:
    from pathlib import Path
    path = Path(__file__).with_name('AI_GUIDE.md')
    try:
        return path.read_text(encoding='utf-8')
    except OSError as exc:
        raise BrowserError(
            'GUIDE_NOT_FOUND',
            f'读取 AI 操作卡失败: {path}: {exc}',
            '请确认已完整安装 msc-rpa，或查看 README 的 msc.browser 章节',
        ) from exc


def _dispatch_standalone(args) -> dict:
    cmd = args.command
    if cmd == 'guide':
        return {'ok': True, 'action': 'guide', 'format': 'markdown', 'guide': _load_ai_guide()}
    from msc.browser.session import (
        chrome_status, hide_chrome_window, launch_chrome, load_state,
        show_chrome_window, stop_chrome,
    )

    if cmd == 'status':
        return {'ok': True, 'action': 'status', **chrome_status(), 'state': load_state()}
    if cmd == 'chrome':
        action = args.action
        if action == 'status':
            return {'ok': True, 'action': 'chrome status', **chrome_status()}
        if action == 'start':
            result = launch_chrome(hidden=args.hidden, timeout=args.timeout)
            return {'ok': True, 'action': 'chrome start', **result}
        if action == 'stop':
            result = stop_chrome()
            return {'ok': True, 'action': 'chrome stop', **result}
        if action == 'show':
            result = show_chrome_window()
            return {'ok': True, 'action': 'chrome show', **result}
        if action == 'hide':
            result = hide_chrome_window()
            return {'ok': True, 'action': 'chrome hide', **result}
    raise BrowserError('BAD_ARGS', f'未知命令: {cmd}')


def _dispatch_connected(session, args) -> dict:
    from msc.browser import actions, snapshot as snapshot_mod
    from msc.browser.errors import BrowserError

    cmd = args.command
    if cmd == 'tabs':
        pages = session.pages()
        active = session.page_index()
        tabs = []
        for i, page in enumerate(pages):
            try:
                title = page.title()
            except Exception:
                title = ''
            tabs.append({'index': i, 'title': title, 'url': page.url, 'active': i == active})
        payload = {'ok': True, 'action': 'tabs', 'active_index': active, 'count': len(tabs), 'tabs': tabs}
        if active is None and len(tabs) > 1:
            payload['hint'] = '有多个标签页，执行动作时请用 --tab INDEX 明确指定目标标签页'
        return payload
    if cmd == 'new-tab':
        session.new_tab(None)
        if args.url:
            actions.goto(session, args.url)
        return {'ok': True, 'action': 'new-tab'}
    if cmd == 'switch':
        session.select_tab(args.index)
        return {'ok': True, 'action': 'switch', 'index': session.page_index()}
    if cmd == 'close-tab':
        info = session.close_tab(args.index)
        return {'ok': True, 'action': 'close-tab', **info}
    if cmd == 'snapshot':
        return snapshot_mod.build_snapshot(session, args.max_elements, args.max_text)
    if cmd == 'text':
        result = actions.get_text(session, args.target, args.max_chars)
        return {'ok': True, 'action': 'text', **result}
    if cmd == 'html':
        result = actions.get_html(session, args.target, args.max_chars)
        return {'ok': True, 'action': 'html', **result}
    if cmd == 'goto':
        result = actions.goto(session, args.url)
        return {'ok': True, 'action': 'goto', **result}
    if cmd == 'back':
        return {'ok': True, 'action': 'back', **actions.back(session)}
    if cmd == 'forward':
        return {'ok': True, 'action': 'forward', **actions.forward(session)}
    if cmd == 'reload':
        return {'ok': True, 'action': 'reload', **actions.reload(session)}
    if cmd == 'click':
        return {'ok': True, 'action': 'click', **actions.click(session, args.target, args.button, args.count)}
    if cmd == 'dblclick':
        return {'ok': True, 'action': 'dblclick', **actions.dblclick(session, args.target)}
    if cmd == 'fill':
        return {'ok': True, 'action': 'fill', **actions.fill(session, args.target, args.text)}
    if cmd == 'type':
        return {'ok': True, 'action': 'type', **actions.type_text(session, args.target, args.text, args.delay)}
    if cmd == 'press':
        return {'ok': True, 'action': 'press', **actions.press(session, args.key, args.target)}
    if cmd == 'select':
        return {'ok': True, 'action': 'select', **actions.select(session, args.target, args.values)}
    if cmd == 'check':
        return {'ok': True, 'action': 'check', **actions.check(session, args.target)}
    if cmd == 'uncheck':
        return {'ok': True, 'action': 'uncheck', **actions.uncheck(session, args.target)}
    if cmd == 'hover':
        return {'ok': True, 'action': 'hover', **actions.hover(session, args.target)}
    if cmd == 'scroll-to':
        return {'ok': True, 'action': 'scroll-to', **actions.scroll_to(session, args.target)}
    if cmd == 'scroll':
        return {'ok': True, 'action': 'scroll', **actions.scroll(session, args.dx, args.dy)}
    if cmd == 'upload':
        return {'ok': True, 'action': 'upload', **actions.upload(session, args.target, args.files)}
    if cmd == 'wait':
        result = actions.wait(
            session, ms=args.ms, selector=args.selector, text=args.text,
            url=args.url, load=args.load,
        )
        return {'ok': True, 'action': 'wait', **result}
    if cmd == 'screenshot':
        result = actions.screenshot(session, args.path, args.full_page, args.annotated)
        return {'ok': True, 'action': 'screenshot', **result}
    if cmd == 'eval':
        code = args.code
        if args.file:
            try:
                code = open(args.file, 'r', encoding='utf-8').read()
            except OSError as exc:
                raise BrowserError('FILE_READ_FAILED', f'读取脚本失败: {args.file}: {exc}') from exc
        if not code:
            raise BrowserError('BAD_ARGS', 'eval 需要代码参数或 --file')
        result = actions.eval_js(session, code)
        return {'ok': True, 'action': 'eval', **result}
    if cmd == 'fetch':
        try:
            headers = json.loads(args.headers) if args.headers else {}
            if not isinstance(headers, dict):
                raise ValueError('headers 必须是 JSON 对象')
        except Exception as exc:
            raise BrowserError('BAD_ARGS', f'--headers 必须是合法 JSON 对象: {exc}') from exc
        result = actions.fetch(session, args.url, args.method, headers, args.body)
        return {'ok': True, 'action': 'fetch', **result}
    raise BrowserError('BAD_ARGS', f'未知命令: {cmd}')


_STANDALONE_COMMANDS = {'status', 'chrome', 'guide'}
_NO_SELECTION_COMMANDS = {'tabs', 'new-tab', 'switch', 'close-tab'}
_OBSERVE_COMMANDS = {
    'new-tab', 'switch', 'close-tab', 'goto', 'back', 'forward', 'reload',
    'click', 'dblclick', 'fill', 'type', 'press', 'select', 'check', 'uncheck',
    'hover', 'scroll-to', 'scroll', 'upload', 'wait', 'screenshot', 'eval',
    'fetch', 'text', 'html',
}
_MUTATING_COMMANDS = {
    'new-tab', 'switch', 'close-tab', 'goto', 'back', 'forward', 'reload',
    'click', 'dblclick', 'fill', 'type', 'press', 'select', 'check', 'uncheck',
    'hover', 'scroll-to', 'scroll', 'upload', 'wait', 'eval', 'fetch',
}


def _needs_page_selection(args) -> bool:
    """判断该命令是否必须在连接阶段确定一个已有目标标签页。

    tabs / new-tab / switch / close-tab 不依赖“当前页”也能完成；
    其余动作命令在没有唯一目标页时必须要求调用方显式传 --tab。
    """
    return args.command not in _STANDALONE_COMMANDS and args.command not in _NO_SELECTION_COMMANDS


def _emit(payload: dict, pretty: bool = False):
    try:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2 if pretty else None, default=str))
        sys.stdout.write('\n')
        sys.stdout.flush()
    except Exception:
        sys.stdout.write(json.dumps({'ok': False, 'error': {'code': 'OUTPUT_ERROR', 'message': '序列化输出失败'}}))
        sys.stdout.write('\n')


def main(argv=None) -> int:
    from msc.logger import MLogger
    # CLI 的 stdout 只能输出 JSON；库内部日志全部静默
    MLogger.log_console_out = False
    MLogger.log_file_out = False

    pretty = False
    exit_code = 0
    try:
        parser = build_parser()
        args = parser.parse_args(argv)
        pretty = getattr(args, 'pretty', False)
        if getattr(args, 'base_dir', None):
            from msc.config import set_base_dir
            set_base_dir(args.base_dir)

        if args.command in _STANDALONE_COMMANDS:
            payload = _dispatch_standalone(args)
        else:
            from msc.browser.session import BrowserSession
            from msc.browser import snapshot as snapshot_mod

            session = BrowserSession(
                timeout=args.timeout,
                auto_launch=not args.no_launch,
                hidden=args.hidden,
                dialog_policy=args.dialog,
                tab_index=args.tab,
                require_selection=_needs_page_selection(args),
            )
            with session:
                session.dialogs.clear()
                if args.command in _MUTATING_COMMANDS and session.page is not None:
                    try:
                        session.page.bring_to_front()
                    except Exception:
                        pass
                payload = _dispatch_connected(session, args)
                if args.command in _OBSERVE_COMMANDS:
                    if args.observe in ('page', 'snapshot'):
                        payload['page'] = session.page_summary()
                    if args.observe == 'snapshot':
                        payload['snapshot'] = snapshot_mod.build_snapshot(session)
                if session.dialogs and 'dialogs' not in payload:
                    payload['dialogs'] = list(session.dialogs)
    except BrowserError as exc:
        payload = exc.to_dict()
        exit_code = exc.exit_code
    except SystemExit:
        raise
    except Exception as exc:
        name = exc.__class__.__name__
        message = str(exc).strip() or name
        if 'Timeout' in name or 'Timeout' in message:
            payload = BrowserError(
                'TIMEOUT', message, '可增大 --timeout，或先用 snapshot 确认页面当前状态'
            ).to_dict()
        else:
            payload = {'ok': False, 'error': {'code': 'ACTION_FAILED', 'message': message}}
        exit_code = 1

    _emit(payload, pretty)
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())

