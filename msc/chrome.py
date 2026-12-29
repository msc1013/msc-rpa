"""Chrome 路径与 CDP 只读接口"""
import shutil
from pathlib import Path

import requests

from msc.config import get_base_dir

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