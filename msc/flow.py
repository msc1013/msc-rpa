"""通用 RPA 流程运行骨架

统一处理：
- 本地数据加载/清理/归档/备份/原子保存（split_data_keys 可拆分大 JSON）
- 浏览器启动 -> 登录 -> 主循环 do_main
- RPAEnd / LoginError / 普通异常的统一处理与异常通知
- 登录失败截图、上传、@所有人通知及提醒状态控制
- 诊断抓取
- 退出时保存本地数据并写入诊断摘要

子类通过钩子和类属性提供业务流程；业务规则仍留在具体项目中。
"""
import time
from datetime import datetime
from pathlib import Path

from msc.config import get_base_dir, load_config
from msc.diagnostics import DiagnosticRecorder
from msc.exceptions import LoginError, RPAEnd
from msc.feishu import upload_image
from msc.m_base import datetime_now
from msc.m_logger import logger
from msc.m_patchright import MPatchright
from msc.storage import (
    archive_records,
    backup_files,
    make_archive_record,
    read_json,
    should_send_login_remind,
    write_json_atomic,
)


class BaseFlow(MPatchright):
    data_dir: Path = None
    notifier = None
    login_remind_key = '上次提醒时间'
    data_cleanup_key = ''
    data_retention_days = 30
    cleanup_config_section = 'data_cleanup'
    split_data_keys: tuple[str, ...] = ()
    flow_key: str | None = None
    flow_name: str | None = None
    chat_id: str | None = None

    def default_local_data(self) -> dict:
        """返回 data.json 不存在时使用的默认结构"""
        return {}

    def cleanup_local_data(self) -> int:
        """清理过期本地数据，返回清理条数；子类按需覆盖"""
        return 0

    def after_load_data(self):
        """本地缓存加载完成后的流程初始化钩子"""
        pass

    def after_chrome(self):
        """浏览器启动完成、登录前的流程初始化钩子"""
        pass

    def on_rpa_end(self, e: RPAEnd):
        """RPAEnd 时的流程自定义处理钩子"""
        pass

    def diagnostic_context(self) -> dict:
        """返回随诊断快照保存的流程数据；子类按需覆盖，禁止包含密码等敏感配置"""
        return {}

    def cleanup_days(self, suffix: str = 'days', default: int | None = None):
        """从 [data_cleanup] 读取保留天数；未启用时返回 None"""
        if not self.data_cleanup_key:
            return None
        cfg = load_config(default={}).get(self.cleanup_config_section, {})
        if not cfg.get('enabled', True):
            return None
        fallback = self.data_retention_days if default is None else default
        return int(cfg.get(f'{self.data_cleanup_key}_{suffix}', fallback))

    def archive_records(self, records: list[dict]):
        if not records:
            return
        path = self.data_dir / 'archive' / f'{datetime.now():%Y-%m}.jsonl'
        archive_records(path, records)
        logger.info(f'已归档 {len(records)} 条过期记录到 {path}')

    @staticmethod
    def make_archive_record(original_key, data_type: str, data) -> dict:
        return make_archive_record(original_key, data_type, data, archived_at=datetime_now())

    def data_file_path(self, key: str) -> Path:
        return self.data_dir / f'{key}.json'

    def local_data_files(self) -> list[Path]:
        files = [self.local_data_path] + [self.data_file_path(k) for k in self.split_data_keys]
        return [p for p in files if p.exists()]

    def backup_local_data(self):
        for backup_path in backup_files(self.local_data_files()):
            logger.info(f'已备份本地数据到 {backup_path}')

    def load_local_data(self):
        self.local_data_path = self.data_dir / 'data.json'
        default_data = self.default_local_data()
        split_keys = set(self.split_data_keys)

        state = read_json(self.local_data_path, default={}) if self.local_data_path.exists() else {}
        if not isinstance(state, dict):
            state = {}

        self.local_data = dict(default_data)
        for key, value in state.items():
            if key not in split_keys:
                self.local_data[key] = value
        for key in self.split_data_keys:
            path = self.data_file_path(key)
            if path.exists():
                self.local_data[key] = read_json(path, default=default_data.get(key, {}))
            else:
                self.local_data[key] = default_data.get(key, {})

        try:
            cleaned = self.cleanup_local_data()
        except Exception:
            logger.exception('本地数据清理失败，保留原数据')
            cleaned = 0
        if cleaned:
            self.backup_local_data()
            self.save_local_data()
            logger.info(f'本地数据清理完成：共清理 {cleaned} 条')
        self.after_load_data()

    def save_local_data(self):
        split_keys = set(self.split_data_keys)
        defaults = self.default_local_data()
        state = {k: v for k, v in self.local_data.items() if k not in split_keys}
        write_json_atomic(self.local_data_path, state, indent=2)
        for key in self.split_data_keys:
            value = self.local_data.get(key, defaults.get(key))
            write_json_atomic(self.data_file_path(key), value, indent=2)

    # ------------------------------------------------------------------
    # 诊断与登录失败截图
    # ------------------------------------------------------------------

    def _resolve_flow_name(self) -> str:
        if self.flow_name:
            return self.flow_name
        if getattr(self.data_dir, 'name', None):
            return self.data_dir.name
        return self.__class__.__module__.split('.')[0]

    def _page_label(self, page, index: int = 1) -> str:
        for name, value in vars(self).items():
            if name.startswith('page') and value is page:
                return name
        return f'page_{index}'

    def _collect_pages(self, page=None) -> list[tuple[str, object]]:
        if page is not None:
            return [(self._page_label(page), page)]
        pages = []
        try:
            all_pages = list(self.context.pages) if getattr(self, 'context', None) else []
        except Exception:
            all_pages = []
        if getattr(self, 'page', None) is not None and self.page not in all_pages:
            all_pages.insert(0, self.page)
        seen = set()
        for p in all_pages:
            if p in seen:
                continue
            seen.add(p)
            pages.append((self._page_label(p, len(pages) + 1), p))
        return pages

    def capture_step(self, tag: str, page=None, data: dict | None = None,
                     status: str = 'success', error: str = '') -> str:
        """抓取当前步骤页面结构/截图/上下文；失败或异常不影响主流程"""
        try:
            recorder = getattr(self, 'diagnostics', None)
            if recorder is None:
                return ''
            ctx = self.diagnostic_context() or {}
            if data:
                ctx.update(data)
            return recorder.capture_step(tag, self._collect_pages(page), ctx, status=status, error=error)
        except Exception:
            logger.exception(f'诊断抓取调用失败（不影响流程）: {tag}')
            return ''

    def _capture_failure(self, e: Exception) -> str:
        return self.capture_step(
            f'失败_{type(e).__name__}',
            data={'异常类型': type(e).__name__, '异常信息': str(e)},
            status='failure',
            error=repr(e),
        )

    def _capture_login_screenshot(self, e: Exception) -> str:
        """登录失败时保存当前页面截图，返回本地路径；失败不影响主流程"""
        try:
            page = getattr(self, 'page', None)
            if page is None or not hasattr(page, 'screenshot'):
                return ''
            path = get_base_dir() / 'logs' / self._resolve_flow_name() / 'diagnostics' / self.run_id / 'login_error.png'
            path.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(path), full_page=False, timeout=5_000)
            return str(path)
        except Exception:
            logger.exception(f'登录失败页面截图失败: {e}')
            return ''

    def login_chat_id(self) -> str:
        """获取当前流程对应的飞书群 chat_id（优先类属性，其次 [feishu.chat_ids]）"""
        if self.chat_id:
            return str(self.chat_id).strip()
        try:
            cfg = load_config(default={})
            chat_ids = (cfg.get('feishu') or {}).get('chat_ids') or {}
            key = self.flow_key
            if not key:
                name = getattr(self.data_dir, 'name', '') or ''
                for flow_key in cfg.get('flows', {}):
                    if name.startswith(f'{flow_key}_'):
                        key = flow_key
                        break
            return str(chat_ids.get(key) or '').strip() if key else ''
        except Exception:
            logger.exception('读取飞书群 chat_id 失败')
        return ''

    def _send_error_notice(self, message: str, login: bool = False, mention_all: bool = False,
                           image_key: str | None = None):
        if self.notifier is None:
            return
        chat_id = self.login_chat_id() if login else ''
        try:
            return self.notifier.send_error(
                message, login=login, mention_all=mention_all,
                image_key=image_key, chat_id=chat_id, use_app=bool(chat_id),
            )
        except TypeError:
            # 兼容只接受 (message, login) 的旧 notifier
            try:
                return self.notifier.send_error(message, login=login)
            except Exception:
                logger.exception('发送异常通知失败')
        except Exception:
            logger.exception('发送异常通知失败')

    def run(self):
        self.load_local_data()

        run_id = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        flow_name = self._resolve_flow_name()
        self.run_id = run_id
        self.diagnostics = DiagnosticRecorder(flow_name, run_id)
        start_time = time.time()
        status = 'FAILED'
        reason = ''
        error_type = ''
        logger.info(f'[RUN_START] flow={flow_name} run_id={run_id}')

        try:
            logger.info('RPA流程启动')
            self.get_chrome()
            self.after_chrome()
            self.do_login()
            # 登录成功后清除失败提醒记录，下次再失败才重新发送
            self.local_data[self.login_remind_key] = ''
            while True:
                self.do_main()

        except RPAEnd as e:
            logger.info(e)
            self.on_rpa_end(e)
            status = 'SUCCESS'
            reason = str(e)

        except LoginError as e:
            diag_dir = self._capture_failure(e)
            screenshot_path = self._capture_login_screenshot(e)
            error_type = 'LoginError'
            logger.error(e)
            logger.error(f'[RUN_RESULT] flow={flow_name} run_id={run_id} status=FAILED '
                         f'type=LoginError message={e} diag={diag_dir}')

            if should_send_login_remind(self.local_data, self.login_remind_key):
                image_key = None
                if screenshot_path:
                    try:
                        image_key = upload_image(screenshot_path)
                    except Exception:
                        logger.exception('上传登录失败截图失败，继续发送纯文本卡片')
                self._send_error_notice(str(e), login=True, mention_all=True, image_key=image_key)
                self.local_data[self.login_remind_key] = datetime_now()
            raise e

        except Exception as e:
            diag_dir = self._capture_failure(e)
            error_type = type(e).__name__
            logger.exception(e)
            logger.error(f'[RUN_RESULT] flow={flow_name} run_id={run_id} status=FAILED '
                         f'type={type(e).__name__} message={e} diag={diag_dir}')
            self._send_error_notice(str(e))
            raise e

        else:
            status = 'SUCCESS'

        finally:
            if status == 'SUCCESS':
                cost = time.time() - start_time
                logger.info(f'[RUN_RESULT] flow={flow_name} run_id={run_id} status=SUCCESS '
                            f'reason={reason} cost={cost:.2f}s')
            diag_dir = self.diagnostics.finish(status, reason, error_type)
            if diag_dir:
                logger.info(f'[RUN_DIAG] run_id={run_id} dir={diag_dir}')
            self.save_local_data()