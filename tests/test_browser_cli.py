import json

import pytest


def test_browser_module_imports():
    import msc.browser
    from msc.browser import actions, cli, errors, session, snapshot

    assert msc.browser.__doc__
    assert callable(cli.main)
    assert callable(actions.click)
    assert callable(snapshot.build_snapshot)
    assert callable(session.BrowserSession)
    assert callable(errors.BrowserError)


def test_browser_error_to_dict():
    from msc.browser.errors import BrowserError

    err = BrowserError("STALE_REF", "元素已失效", "请重新 snapshot", exit_code=3)
    assert err.to_dict() == {
        "ok": False,
        "error": {
            "code": "STALE_REF",
            "message": "元素已失效",
            "hint": "请重新 snapshot",
        },
    }
    assert err.exit_code == 3


def test_browser_common_flags_before_and_after_subcommand():
    from msc.browser.cli import build_parser

    parser = build_parser()
    expected = {
        "base_dir": "D:/work",
        "tab": 2,
        "timeout": 7.0,
        "no_launch": True,
        "hidden": True,
        "dialog": "accept",
        "observe": "none",
        "pretty": True,
    }
    before = parser.parse_args([
        "--base-dir", "D:/work", "--tab", "2", "--timeout", "7",
        "--no-launch", "--hidden", "--dialog", "accept",
        "--observe", "none", "--pretty", "status",
    ])
    after = parser.parse_args([
        "status", "--base-dir", "D:/work", "--tab", "2", "--timeout", "7",
        "--no-launch", "--hidden", "--dialog", "accept",
        "--observe", "none", "--pretty",
    ])
    for args in (before, after):
        assert args.command == "status"
        for key, value in expected.items():
            assert getattr(args, key) == value

    defaults = parser.parse_args(["snapshot"])
    assert defaults.command == "snapshot"
    assert defaults.base_dir is None
    assert defaults.tab is None
    assert defaults.timeout == 15.0
    assert defaults.no_launch is False
    assert defaults.hidden is False
    assert defaults.dialog == "dismiss"
    assert defaults.observe == "page"
    assert defaults.pretty is False


def test_browser_bad_args_outputs_json(capsys):
    from msc.browser.cli import main

    code = main(["snapshot", "--observe", "invalid"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 2
    assert payload["ok"] is False
    assert payload["error"]["code"] == "BAD_ARGS"


def test_cli_status_standalone_mocked(capsys, monkeypatch):
    from msc.browser import cli, session

    monkeypatch.setattr(
        session,
        "chrome_status",
        lambda: {"running": False, "cdp_ready": False, "tabs": []},
    )
    monkeypatch.setattr(session, "load_state", lambda: {"snapshot_version": 4})

    code = cli.main(["status"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["ok"] is True
    assert payload["action"] == "status"
    assert payload["running"] is False
    assert payload["state"] == {"snapshot_version": 4}


def test_chrome_status_filters_page_tabs(monkeypatch):
    from msc.browser import session

    monkeypatch.setattr(session, "chrome_pids", lambda: [123])
    monkeypatch.setattr(session, "cdp_version", lambda timeout=1.5: {"Browser": "Chrome/test"})
    monkeypatch.setattr(
        session.chrome,
        "cdp_pages",
        lambda: [
            {"type": "page", "title": "A", "url": "https://a.test"},
            {"type": "iframe", "title": "iframe", "url": "https://a.test/frame"},
            {"type": "worker", "title": "worker", "url": "blob:worker"},
            {"type": "page", "title": "B", "url": "https://b.test"},
        ],
    )

    status = session.chrome_status()
    assert status["running"] is True
    assert status["cdp_ready"] is True
    assert status["browser"] == "Chrome/test"
    assert [tab["title"] for tab in status["tabs"]] == ["A", "B"]


def test_mpatchright_disconnect_clears_state():
    pytest.importorskip("patchright")
    from msc.patchright import MPatchright

    class FakePlaywright:
        stopped = 0

        def stop(self):
            self.stopped += 1

    fake_playwright = FakePlaywright()
    m = object.__new__(MPatchright)
    m.playwright = fake_playwright
    m.browser = object()
    m.context = object()
    m.page = object()
    m._pages = {object()}
    m._new_pages = [object()]
    m._internal_pages = {object()}

    m.disconnect()

    assert fake_playwright.stopped == 1
    assert m.playwright is None
    assert m.browser is None
    assert m.context is None
    assert m.page is None
    assert m._pages == set()
    assert m._new_pages == []
    assert m._internal_pages == set()


def test_build_snapshot_wrapper():
    from msc.browser.snapshot import build_snapshot

    class FakeFrame:
        def __init__(self, elements):
            self.elements = elements
            self.calls = []

        def evaluate(self, script, arg=None):
            self.calls.append((script, arg))
            return self.elements

    class FakePage:
        url = "https://example.test"
        frames = []
        title = lambda self: "测试页"

        def __init__(self):
            self.frame = FakeFrame([{"ref": "e1", "role": "button", "name": "搜索"}])
            self.frames = [self.frame]

        def evaluate(self, script, arg=None):
            if "document.body" in script:
                return "页面正文" * 20
            if "readyState" in script:
                return "complete"
            return {"x": 0, "y": 0, "width": 100, "height": 200,
                    "viewport_width": 800, "viewport_height": 600}

    class FakeSession:
        page = None
        snapshot_version = 0

        def page_index(self):
            return 0

    session = FakeSession()
    session.page = FakePage()

    result = build_snapshot(session, max_elements=10, max_text=20)
    assert result["ok"] is True
    assert result["action"] == "snapshot"
    assert result["tab"] == 0
    assert result["title"] == "测试页"
    assert result["frames"] == 1
    assert result["element_count"] == 1
    assert result["elements"][0]["ref"] == "e1"
    assert result["elements"][0]["frame"] == 0
    assert result["text"].endswith("…")
    assert len(result["text"]) == 21
    assert result["snapshot_version"] == 1
    assert session.page.frame.calls[0][1] == {"start": 1, "limit": 10}


class _FakePage:
    def __init__(self, url, title):
        self.url = url
        self._title = title

    def title(self):
        return self._title


def test_select_page_requires_explicit_target_in_multiple_tabs():
    from msc.browser.errors import BrowserError
    from msc.browser.session import BrowserSession

    pages = [
        _FakePage("https://a.test", "A"),
        _FakePage("https://b.test", "B"),
        _FakePage("https://c.test", "C"),
    ]
    session = BrowserSession()
    session.state = {}

    with pytest.raises(BrowserError) as exc:
        session._select_page(pages)
    assert exc.value.code == "TAB_NOT_SPECIFIED"

    session.state = {"active_url": "https://b.test", "active_title": "B"}
    assert session._select_page(pages) is pages[1]

    # 标题变化但 URL 唯一时仍可定位
    session.state = {"active_url": "https://b.test", "active_title": "旧标题"}
    assert session._select_page(pages) is pages[1]

    # 显式 --tab 优先于历史状态
    explicit = BrowserSession(tab_index=0)
    explicit.state = {"active_url": "https://b.test"}
    assert explicit._select_page(pages) is pages[0]

    # 多个页面 URL/标题相同，不能猜
    duplicates = [
        _FakePage("https://same.test", "S"),
        _FakePage("https://same.test", "S"),
    ]
    session.state = {"active_url": "https://same.test", "active_title": "S"}
    with pytest.raises(BrowserError) as exc:
        session._select_page(duplicates)
    assert exc.value.code == "TAB_AMBIGUOUS"

    # 只有一个标签页时无需显式指定
    single = BrowserSession()
    single.state = {}
    assert single._select_page([pages[2]]) is pages[2]

    # tabs / new-tab 等命令不要求先选出当前页
    optional = BrowserSession(require_selection=False)
    optional.state = {}
    assert optional._select_page(pages) is None


def test_commands_not_requiring_selection():
    from msc.browser.cli import _needs_page_selection, build_parser

    parser = build_parser()
    for argv in (["tabs"], ["new-tab"], ["switch", "0"], ["close-tab", "0"]):
        assert _needs_page_selection(parser.parse_args(argv)) is False
    for argv in (["snapshot"], ["click", "e1"], ["goto", "https://a.test"]):
        assert _needs_page_selection(parser.parse_args(argv)) is True


def test_close_tab_requires_explicit_index():
    from msc.browser.cli import build_parser
    from msc.browser.errors import BrowserError
    from msc.browser.session import BrowserSession

    parser = build_parser()
    with pytest.raises(BrowserError) as exc:
        parser.parse_args(["close-tab"])
    assert exc.value.code == "BAD_ARGS"
    assert parser.parse_args(["close-tab", "2"]).index == 2

    session = BrowserSession()
    session.pages = lambda: [_FakePage("https://a.test", "A")]
    with pytest.raises(BrowserError) as exc:
        session.close_tab(None)
    assert exc.value.code == "BAD_ARGS"


def test_cli_guide_standalone(capsys):
    from pathlib import Path

    import msc.browser
    from msc.browser import cli

    guide_path = Path(msc.browser.__file__).with_name("AI_GUIDE.md")
    assert guide_path.exists()

    code = cli.main(["guide"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["ok"] is True
    assert payload["action"] == "guide"
    assert payload["format"] == "markdown"
    assert payload["guide"] == guide_path.read_text(encoding="utf-8")
    for probe in ("STALE_REF", "TAB_NOT_SPECIFIED", "close-tab", "HANDOFF.md"):
        assert probe in payload["guide"]
