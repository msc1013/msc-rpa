import importlib

import pytest


def test_imports():
    for name in [
        "msc",
        "msc.config",
        "msc.chrome",
        "msc.m_base",
        "msc.m_decorators",
        "msc.m_logger",
        "msc.m_datasize",
        "msc.m_record",
        "msc.system.cmd",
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
    from msc.m_record import MRecord

    old = config.get_base_dir()
    try:
        config.set_base_dir(tmp_path)
        rec = MRecord(prefix="demo")
        assert rec.dir_path == tmp_path / "record"
    finally:
        config.set_base_dir(old)


def test_ffmpeg_bundled():
    from msc.m_record import FFMPEG_PATH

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
    from msc.m_patchright import MPatchright
    from msc.system.desktop import DESKTOP_NAME, launch_on_desktop, open_desktop, switch_desktop

    assert hasattr(MPatchright, "show_window")
    assert hasattr(MPatchright, "hide_window")
    assert DESKTOP_NAME
    assert callable(launch_on_desktop)
    assert callable(open_desktop)
    assert callable(switch_desktop)


def test_drop_internal_page():
    pytest.importorskip("patchright")
    from msc.m_patchright import MPatchright

    page = object()
    m = object.__new__(MPatchright)
    m._new_pages = [page]
    m._internal_pages = set()
    m._drop_internal_page(page)
    assert page in m._internal_pages
    assert page not in m._new_pages


def test_record_helpers():
    from msc import m_record

    assert m_record.FFMPEG_PATH.name == "ffmpeg.exe"
    assert callable(m_record.cleanup_stale_recorders)
    assert callable(m_record._is_our_recorder)