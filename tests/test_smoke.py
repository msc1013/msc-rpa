import importlib

import pytest


def test_imports():
    for name in [
        "msc",
        "msc.config",
        "msc.chrome",
        "msc.base",
        "msc.decorators",
        "msc.logger",
        "msc.datasize",
        "msc.record",
        "msc.system.cmd",
        "msc.exceptions",
        "msc.storage",
        "msc.feishu",
        "msc.diagnostics",
        "msc.ai",
    ]:
        importlib.import_module(name)


def test_base_dir_default_and_set(tmp_path, monkeypatch):
    from msc import config

    old = config.get_base_dir()
    try:
        monkeypatch.chdir(tmp_path)
        assert config.set_base_dir(None) == tmp_path.absolute()

        target = tmp_path / "work"
        assert config.set_base_dir(target) == target
        assert config.get_base_dir() == target
        assert config.set_base_dir(None) == tmp_path.absolute()
    finally:
        config.set_base_dir(old)


def test_record_default_dir_and_name(tmp_path):
    from msc import config
    from msc.record import MRecord

    old = config.get_base_dir()
    try:
        config.set_base_dir(tmp_path)
        rec = MRecord(prefix="demo")
        assert rec.dir_path == tmp_path / "record"
    finally:
        config.set_base_dir(old)


def test_ffmpeg_bundled():
    from msc.record import FFMPEG_PATH

    assert FFMPEG_PATH.exists()
    assert FFMPEG_PATH.stat().st_size > 1_000_000


def test_chrome_paths(tmp_path):
    from msc import chrome, config

    old = config.get_base_dir()
    try:
        config.set_base_dir(tmp_path)
        root = tmp_path / "chrome-win64"
        exe = root / "chrome-test" / "chrome.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("dummy", encoding="utf-8")

        m_chrome = chrome.get_chrome_path()
        assert m_chrome == exe.with_name("m_chrome.exe")
        assert m_chrome.exists()
        assert chrome.get_user_data_dir() == root / "chrome-user-data"
    finally:
        config.set_base_dir(old)


def test_patchright_import():
    pytest.importorskip("patchright")
    from msc.patchright import MPatchright
    from msc.system.desktop import DESKTOP_NAME, launch_on_desktop, open_desktop, switch_desktop

    assert hasattr(MPatchright, "show_window")
    assert hasattr(MPatchright, "hide_window")
    assert DESKTOP_NAME
    assert callable(launch_on_desktop)
    assert callable(open_desktop)
    assert callable(switch_desktop)


def test_drop_internal_page():
    pytest.importorskip("patchright")
    from msc.patchright import MPatchright

    page = object()
    m = object.__new__(MPatchright)
    m._new_pages = [page]
    m._internal_pages = set()
    m._drop_internal_page(page)
    assert page in m._internal_pages
    assert page not in m._new_pages


def test_record_helpers():
    from msc import record

    assert record.FFMPEG_PATH.name == "ffmpeg.exe"
    assert callable(record.cleanup_stale_recorders)
    assert callable(record._is_our_recorder)


def test_datasize_rejects_bool():
    from msc.datasize import DataSize

    assert DataSize("1G") == 1024 ** 3
    with pytest.raises(TypeError):
        DataSize(True)


def test_get_first_file_path(tmp_path):
    from msc.base import get_first_file_path

    (tmp_path / "sub").mkdir()
    file_path = tmp_path / "demo.txt"
    file_path.write_text("x", encoding="utf-8")
    assert get_first_file_path(tmp_path) == file_path
    empty = tmp_path / "empty"
    empty.mkdir()
    assert get_first_file_path(empty) is None


def test_load_config_and_cache(tmp_path):
    from msc.config import clear_config_cache, load_config

    clear_config_cache()
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text('[feishu]\napp_id = "a"\n', encoding="utf-8")
    assert load_config(cfg_path)["feishu"]["app_id"] == "a"
    cfg_path.write_text('[feishu]\napp_id = "b"\n', encoding="utf-8")
    assert load_config(cfg_path)["feishu"]["app_id"] == "a"
    clear_config_cache()
    assert load_config(cfg_path)["feishu"]["app_id"] == "b"
    assert load_config(tmp_path / "missing.toml", default={"x": 1}) == {"x": 1}


def test_storage_helpers(tmp_path):
    from datetime import datetime, timedelta

    from msc.storage import (
        archive_records,
        backup_files,
        is_older_than_days,
        make_archive_record,
        parse_datetime,
        read_json,
        should_send_login_remind,
        write_json_atomic,
    )

    data_path = tmp_path / "data.json"
    write_json_atomic(data_path, {"中文": "值", "n": 1})
    assert read_json(data_path)["中文"] == "值"
    assert read_json(tmp_path / "missing.json", default={}) == {}
    assert parse_datetime("2026-12-30 10:20:30") == datetime(2026, 12, 30, 10, 20, 30)
    assert parse_datetime("bad") is None
    old = (datetime.now() - timedelta(days=31)).strftime("%Y-%m-%d %H:%M:%S")
    assert is_older_than_days(old, 30) is True
    assert is_older_than_days("bad", 30) is False

    record = make_archive_record("k", "测试", {"a": 1})
    archive_path = archive_records(tmp_path / "archive" / "2026-12.jsonl", [record])
    assert archive_path.read_text(encoding="utf-8").count("\n") == 1
    backups = backup_files([data_path])
    assert backups and backups[0].name == "data.json.bak"
    assert should_send_login_remind({}, "上次提醒时间") is True
    assert should_send_login_remind({"上次提醒时间": "x"}, "上次提醒时间") is False


def test_feishu_card_and_keyword(monkeypatch):
    from msc import feishu

    card = feishu.build_fs_card(
        "执行完成", "blue", summary="结果", fields=[feishu.field("流程", "msc_7")],
        note="备注",
    )
    assert card["card"]["header"]["title"]["content"] == "执行完成"
    payload = feishu._ensure_keyword_payload(
        {"msg_type": "text", "content": {"text": "hello"}}, "RPA"
    )
    assert "RPA" in payload["content"]["text"]
    payload2 = feishu._ensure_keyword_payload(
        {"msg_type": "interactive", "card": card["card"]}, "RPA"
    )
    assert "RPA" in feishu._card_log_text(payload2)

    calls = []

    class FakeResp:
        def __init__(self, data):
            self._data = data

        def json(self):
            return self._data

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/tenant_access_token/internal"):
            return FakeResp({"code": 0, "tenant_access_token": "t-test", "expire": 7200})
        return FakeResp({"code": 0, "data": {"message_id": "om_test"}})

    monkeypatch.setattr(feishu.requests, "post", fake_post)
    feishu.clear_token_cache()
    notifier = feishu.FeishuNotifier(
        "测试流程", "测试", chat_id="oc_test", app_id="app", app_secret="secret",
        keyword="RPA",
    )
    result = notifier.send_text("hello")
    assert result["code"] == 0
    assert len(calls) == 2
    assert "RPA" in calls[1][1]["json"]["content"]

    import json

    calls.clear()
    custom = feishu.FeishuNotifier(
        "测试流程", "测试", chat_id="oc_test", app_id="app", app_secret="secret",
        keyword="ALERT",
    )
    assert custom.send_error("boom", login=True, image_key="img_test")["code"] == 0
    card = json.loads(calls[-1][1]["json"]["content"])
    assert "ALERT" in card["header"]["title"]["content"]
    assert card["elements"][-1]["alt"]["content"] == "登录失败页面截图"
    feishu.clear_token_cache()


def test_diagnostics_capture(tmp_path):
    from msc import config
    from msc.diagnostics import DiagnosticRecorder

    class FakePage:
        url = "https://example.test"
        closed = False

        def title(self):
            return "测试页面"

        def evaluate(self, _js):
            return {"title": "测试页面", "tables": [], "body_text": "正文"}

        def screenshot(self, **_kwargs):
            return b"fake-png"

        def content(self):
            return "<html><body>测试</body></html>"

        def is_closed(self):
            return self.closed

    old = config.get_base_dir()
    try:
        config.set_base_dir(tmp_path)
        recorder = DiagnosticRecorder("demo_flow", "run1", config={})
        step_dir = recorder.capture_step("步骤1", [("page", FakePage())], {"a": 1})
        assert step_dir
        run_dir = tmp_path / "logs" / "demo_flow" / "diagnostics" / "run1"
        assert (run_dir / "steps").exists()
        assert list((run_dir / "steps").rglob("structure.json"))
        assert list((run_dir / "steps").rglob("screenshot.png"))
        summary = recorder.finish("SUCCESS", "done")
        assert summary == str(run_dir)
        assert (run_dir / "summary.json").exists()
    finally:
        config.set_base_dir(old)


def test_ai_extract_json():
    from msc.ai import AIResponseError, extract_json

    assert extract_json('说明文字 {"a": 1} 结束') == {"a": 1}
    assert extract_json('```json\n[{"x": 1}]\n```', as_list=True) == [{"x": 1}]
    assert extract_json('{"x": 1}', as_list=True) == [{"x": 1}]
    assert extract_json('{"a": 1}') == {"a": 1}
    with pytest.raises(AIResponseError):
        extract_json("没有 JSON")


def test_base_flow_success(tmp_path):
    pytest.importorskip("patchright")
    from msc import config
    from msc.exceptions import RPAEnd
    from msc.flow import BaseFlow

    class DummyFlow(BaseFlow):
        def __init__(self, data_dir):
            self.data_dir = data_dir
            self.notifier = None

        def do_login(self):
            pass

        def get_chrome(self):
            pass

        def do_main(self):
            raise RPAEnd("完成")

    old = config.get_base_dir()
    try:
        config.set_base_dir(tmp_path)
        flow = DummyFlow(tmp_path / "data" / "demo")
        flow.run()
        assert (flow.data_dir / "data.json").exists()
        assert flow.local_data["上次提醒时间"] == ""
        summaries = list((tmp_path / "logs").rglob("summary.json"))
        assert summaries
    finally:
        config.set_base_dir(old)