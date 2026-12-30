"""网页诊断抓取

在关键步骤和异常现场保存页面结构、截图、HTML 与流程上下文，便于排查问题、
对比成功和失败差异。诊断文件默认保存在 BASE_DIR/logs/<流程>/diagnostics/ 下。
"""
import json
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from msc.config import get_base_dir, load_config
from msc.m_base import datetime_now
from msc.m_logger import logger

DEFAULT_CONFIG = {
    'enabled': True,
    'capture_success': True,
    'capture_failure': True,
    'success_save_html': False,
    'failure_save_html': True,
    'save_screenshot': True,
    'full_page_screenshot': False,
    'retention_days': 7,
    'max_runs': 50,
    'max_html_chars': 5_000_000,
}

PAGE_STRUCTURE_JS = """() => {
  const txt = el => (el.innerText || el.textContent || '').trim().replace(/\\s+/g, ' ');
  const clip = (s, n) => s.length > n ? s.slice(0, n) + '...' : s;
  const tableEls = [...document.querySelectorAll('table')].slice(0, 30);
  const tables = tableEls.map((t, idx) => {
    const headers = [...t.querySelectorAll('thead th, tr th')].map(txt).filter(Boolean).slice(0, 80);
    const rows = [...t.querySelectorAll('tbody tr, tr')]
      .map(tr => [...tr.querySelectorAll('td, th')].map(td => clip(txt(td), 800)))
      .filter(r => r.some(Boolean))
      .slice(0, 100);
    return {index: idx, headers, rows, row_count: rows.length};
  });
  const dialogs = [...document.querySelectorAll('[role=dialog], .el-dialog, .el-message-box, .el-message, .ant-modal')]
    .map(el => clip(txt(el), 3000)).filter(Boolean).slice(0, 30);
  const buttons = [...document.querySelectorAll('button')].map(txt).filter(Boolean).slice(0, 150);
  const tabs = [...document.querySelectorAll('[role=tab]')].map(txt).filter(Boolean).slice(0, 80);
  const inputs = [...document.querySelectorAll('input, textarea')].slice(0, 100).map(el => ({
    type: el.type || el.tagName.toLowerCase(),
    name: el.name || '',
    placeholder: el.placeholder || '',
    aria_label: el.getAttribute('aria-label') || '',
  }));
  const bodyText = document.body ? clip(txt(document.body), 20000) : '';
  return {
    title: document.title,
    url: location.href,
    tables,
    dialogs,
    buttons,
    tabs,
    inputs,
    body_text: bodyText,
  };
}"""


def _safe_name(text, max_len=60) -> str:
    text = re.sub(r'[\\/:*?"<>|\r\n\t]+', '_', str(text or '')).strip(' ._')
    return (text[:max_len] or 'step')


def _json_safe(value, depth=0):
    if depth > 6:
        return str(value)[:2000]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= 20000 else value[:20000] + '...(truncated)'
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v, depth + 1) for v in list(value)[:500]]
    return str(value)[:2000]


class DiagnosticRecorder:
    """把一次流程运行的诊断信息写入 logs/<流程>/diagnostics/<run_id>/"""

    def __init__(self, flow_name: str, run_id: str, config: dict | None = None):
        cfg = dict(DEFAULT_CONFIG)
        if config is None:
            config = load_config(default={}).get('diagnostics', {})
        cfg.update(config or {})
        self.flow_name = flow_name or 'unknown'
        self.run_id = run_id
        self.enabled = bool(cfg.get('enabled', True))
        self.capture_success = bool(cfg.get('capture_success', True))
        self.capture_failure = bool(cfg.get('capture_failure', True))
        self.success_save_html = bool(cfg.get('success_save_html', False))
        self.failure_save_html = bool(cfg.get('failure_save_html', True))
        self.save_screenshot = bool(cfg.get('save_screenshot', True))
        self.full_page_screenshot = bool(cfg.get('full_page_screenshot', False))
        self.retention_days = int(cfg.get('retention_days', 7))
        self.max_runs = int(cfg.get('max_runs', 50))
        self.max_html_chars = int(cfg.get('max_html_chars', 5_000_000))
        self.root = get_base_dir() / 'logs' / self.flow_name / 'diagnostics'
        self.run_dir = self.root / run_id
        self._counter = 0
        self._steps = []
        self._started = time.time()

    def _ensure_run_dir(self):
        self.run_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _write_json(path: Path, data):
        path.write_text(json.dumps(_json_safe(data), ensure_ascii=False, indent=2), encoding='utf-8')

    def _capture_page(self, page, page_dir: Path, save_html: bool) -> dict:
        page_dir.mkdir(parents=True, exist_ok=True)
        info = {'label': page_dir.name}
        try:
            info['url'] = page.url
            info['title'] = page.title()
        except Exception as e:
            info['page_error'] = repr(e)

        structure = {}
        try:
            structure = page.evaluate(PAGE_STRUCTURE_JS)
        except Exception as e:
            structure = {'error': repr(e)}
        structure['captured_at'] = datetime_now()
        self._write_json(page_dir / 'structure.json', structure)
        info['structure'] = 'structure.json'

        if self.save_screenshot:
            try:
                data = page.screenshot(full_page=self.full_page_screenshot, timeout=5_000)
                (page_dir / 'screenshot.png').write_bytes(data)
                info['screenshot'] = 'screenshot.png'
            except Exception as e:
                info['screenshot_error'] = repr(e)

        if save_html:
            try:
                html = page.content()
                truncated = len(html) > self.max_html_chars
                if truncated:
                    html = html[:self.max_html_chars] + '\n<!-- TRUNCATED -->'
                (page_dir / 'page.html').write_text(html, encoding='utf-8-sig')
                info['html'] = 'page.html'
                info['html_truncated'] = truncated
            except Exception as e:
                info['html_error'] = repr(e)
        return info

    def capture_step(self, tag: str, pages: list[tuple[str, object]] | None = None,
                     data: dict | None = None, status: str = 'success',
                     error: str = '') -> str:
        """抓取一个步骤；status: success / skip / failure。异常只记警告，不影响主流程"""
        if not self.enabled:
            return ''
        is_failure = status == 'failure'
        if is_failure and not self.capture_failure:
            return ''
        if not is_failure and not self.capture_success:
            return ''

        step_dir = None
        try:
            self._ensure_run_dir()
            self._counter += 1
            name = f'{self._counter:02d}_{_safe_name(tag)}'
            step_dir = self.run_dir / 'steps' / name
            step_dir.mkdir(parents=True, exist_ok=True)
            save_html = self.failure_save_html if is_failure else self.success_save_html

            page_infos = []
            for idx, (label, page) in enumerate(pages or []):
                try:
                    if page is None or (hasattr(page, 'is_closed') and page.is_closed()):
                        continue
                except Exception:
                    continue
                pdir = step_dir / 'pages' / f'{idx + 1:02d}_{_safe_name(label, 30)}'
                page_infos.append(self._capture_page(page, pdir, save_html))

            step_meta = {
                '步骤': tag,
                '状态': status,
                '时间': datetime_now(),
                '地址': str(step_dir),
                '页面数': len(page_infos),
                '页面': page_infos,
            }
            if error:
                step_meta['错误'] = error
            self._write_json(step_dir / 'step.json', step_meta)
            self._write_json(step_dir / 'context.json', data or {})
            self._steps.append({
                '序号': self._counter,
                '步骤': tag,
                '状态': status,
                '目录': str(step_dir),
                '页面数': len(page_infos),
                '错误': error,
            })
            logger.info(f'诊断抓取: {tag} -> {step_dir}')
            return str(step_dir)
        except Exception:
            logger.exception(f'诊断抓取失败（不影响流程）: {tag}')
            return str(step_dir) if step_dir else ''

    def finish(self, status: str, reason: str = '', error_type: str = '') -> str:
        """写入运行摘要并清理过期诊断目录，返回本次诊断目录"""
        if not self.enabled:
            return ''
        diag_dir = ''
        try:
            self._ensure_run_dir()
            self._write_json(self.run_dir / 'summary.json', {
                '流程': self.flow_name,
                '运行编号': self.run_id,
                '状态': status,
                '原因': reason,
                '错误类型': error_type,
                '开始时间': datetime.fromtimestamp(self._started).strftime('%Y-%m-%d %H:%M:%S'),
                '结束时间': datetime_now(),
                '步骤数': len(self._steps),
                '步骤': self._steps,
            })
            self.cleanup()
            diag_dir = str(self.run_dir)
        except Exception:
            logger.exception('写诊断摘要失败')
        return diag_dir

    def cleanup(self):
        """按配置清理过期/超量诊断目录"""
        if not self.root.exists():
            return
        now = time.time()
        dirs = sorted([p for p in self.root.iterdir() if p.is_dir()],
                      key=lambda p: p.stat().st_mtime, reverse=True)
        expired = set()
        if self.retention_days > 0:
            deadline = now - self.retention_days * 86400
            expired |= {p for p in dirs if p.stat().st_mtime < deadline}
        if self.max_runs > 0:
            expired |= set(dirs[self.max_runs:])
        for path in expired:
            try:
                shutil.rmtree(path)
            except OSError:
                logger.warning(f'清理过期诊断目录失败: {path}')