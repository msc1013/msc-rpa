"""桌面录屏（ffmpeg gdigrab → H.264 mp4）

- 装饰器 dec_record(...)：被装饰函数执行期间录屏，结束后自动停止
- 类 MRecord：也可以 with 上下文或手动 start()/stop()
- 文件名带时间戳：{dir_path}/{prefix}_{YYYY-MM-DD_HH-MM-SS}.mp4
- 自动清理：每次开始录制前清理旧的 {prefix}_*.mp4（超过 max_days 或超过 keep 个）
- 孤儿进程清理：每个流程进程首次录屏前，清理父进程已退出的旧 ffmpeg.exe 录屏进程（不影响其他正在运行的流程录屏）
- ffmpeg 用 msc 目录下的单文件 ffmpeg.exe（相对本文件定位，不依赖 PATH）

只录当前可见的桌面（gdigrab）：锁屏会录到锁屏画面，也录不到独立桌面（msc_rpa）里的隐藏 Chrome。
"""
import atexit
import functools
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

from msc.config import get_base_dir
from msc.m_base import DT_FN, datetime_now, time2cn
from msc.m_logger import logger

FFMPEG_PATH = Path(__file__).absolute().parent / 'ffmpeg.exe'

_cleanup_lock = threading.Lock()
_cleanup_done = False


def _is_our_recorder(proc: psutil.Process) -> bool:
    """判断进程是否为当前包内 ffmpeg.exe 的录屏进程"""
    try:
        if (proc.name() or '').lower() != FFMPEG_PATH.name.lower():
            return False
    except (psutil.NoSuchProcess, psutil.ZombieProcess, psutil.AccessDenied):
        return False
    try:
        exe = proc.exe()
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        return False
    except psutil.AccessDenied:
        return False  # 无法确认 exe 路径时不处理，避免误杀同名的其他 ffmpeg 进程
    return os.path.normcase(os.path.abspath(exe)) == os.path.normcase(os.path.abspath(str(FFMPEG_PATH)))


def _is_orphan(proc: psutil.Process) -> bool:
    """父进程已退出视为孤儿进程；无法判断时保守返回 False"""
    try:
        parent = proc.parent()
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return False
    if parent is None:
        return True
    try:
        return not parent.is_running()
    except psutil.NoSuchProcess:
        return True
    except psutil.AccessDenied:
        return False


def cleanup_stale_recorders() -> int:
    """清理父进程已退出的孤儿 ffmpeg.exe 录屏进程，每个 Python 进程只执行一次

    :return: 清理的进程数量
    """
    global _cleanup_done
    with _cleanup_lock:
        if _cleanup_done:
            return 0
        _cleanup_done = True

    cleaned = 0
    for proc in psutil.process_iter(['pid', 'name']):
        try:
            if not _is_our_recorder(proc) or not _is_orphan(proc):
                continue
            pid = proc.pid
            logger.info(f'发现孤儿录屏进程 pid={pid}，正在结束')
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except psutil.TimeoutExpired:
                logger.warning(f'孤儿录屏进程 pid={pid} 超时未退出，强制结束')
                proc.kill()
                try:
                    proc.wait(timeout=2)
                except psutil.TimeoutExpired:
                    logger.warning(f'孤儿录屏进程 pid={pid} 强制结束超时')
                    continue
            cleaned += 1
            logger.info(f'已清理孤儿录屏进程 pid={pid}')
        except psutil.NoSuchProcess:
            continue
        except psutil.AccessDenied:
            logger.warning(f'无权限检查/清理进程 pid={proc.pid}')
        except Exception:
            logger.exception(f'清理孤儿录屏进程失败 pid={proc.pid}')
    return cleaned


class MRecord:
    """桌面录屏（ffmpeg gdigrab + libx264）

    :param dir_path: 保存目录，默认 BASE_DIR/record（BASE_DIR 默认为启动时的当前工作目录，可用 set_base_dir 修改）
    :param prefix: 文件名前缀，默认调用脚本名（python -c 时为 'record'）；文件名 {prefix}_{YYYY-MM-DD_HH-MM-SS}.mp4
    :param fps: 采集帧率
    :param quality: x264 CRF，越小越清晰、文件越大（18~28 常用）
    :param preset: x264 preset，录制用 ultrafast / superfast
    :param screen: 录制区域 (x, y, w, h)，None 录整个桌面
    :param mouse: 是否录制鼠标指针
    :param keep: 只保留最新的 N 个录屏，None 不按数量清理
    :param max_days: 超过 N 天的录屏自动删除，None 不按时间清理
    """

    def __init__(self, dir_path=None, prefix=None, fps=15, quality=28, preset='ultrafast',
                 screen=None, mouse=True, keep=10, max_days=7):
        self.dir_path = Path(dir_path) if dir_path else get_base_dir() / 'record'
        self.prefix = prefix or self._script_name()
        self.fps = fps
        self.quality = quality
        self.preset = preset
        self.screen = screen
        self.mouse = mouse
        self.keep = keep
        self.max_days = max_days
        self.path: Path | None = None
        self.process: subprocess.Popen | None = None
        self.start_time: float | None = None

    @staticmethod
    def _script_name():
        arg0 = sys.argv[0] if sys.argv else ''
        if not arg0 or arg0 in ('-c', '-'):
            return 'record'
        return Path(arg0).stem or 'record'

    def clean(self) -> int:
        """按 keep / max_days 清理旧录屏（只动 {prefix}_*.mp4），返回删除个数"""
        return self._clean(self.keep)

    def _clean(self, keep) -> int:
        if not self.dir_path.exists():
            return 0
        files = sorted(self.dir_path.glob(f'{self.prefix}_*.mp4'),
                       key=lambda p: p.stat().st_mtime, reverse=True)
        expired = set()
        if keep is not None:
            expired |= set(files[max(keep, 0):])
        if self.max_days is not None:
            deadline = time.time() - self.max_days * 86400
            expired |= {p for p in files if p.stat().st_mtime < deadline}
        for p in expired:
            try:
                p.unlink()
            except OSError:
                logger.exception(f'清理旧录屏失败: {p}')
        return len(expired)

    def start(self) -> Path:
        """开始录屏，返回录像文件路径"""
        if self.process is not None:
            return self.path
        if not FFMPEG_PATH.exists():
            raise FileNotFoundError(f'找不到 ffmpeg: {FFMPEG_PATH}')
        try:
            cleanup_stale_recorders()
        except Exception:
            logger.exception('检查/清理孤儿录屏进程失败')
        self.dir_path.mkdir(parents=True, exist_ok=True)
        # 马上要新增 1 个文件，旧文件只保留 keep-1 个
        deleted = self._clean(self.keep - 1 if self.keep is not None else None)
        if deleted:
            logger.info(f'已清理旧录屏 {deleted} 个')

        self.path = self.dir_path / f'{self.prefix}_{datetime_now(DT_FN)}.mp4'
        cmd = [str(FFMPEG_PATH), '-y', '-hide_banner', '-loglevel', 'error',
               '-f', 'gdigrab', '-framerate', str(self.fps),
               '-draw_mouse', '1' if self.mouse else '0']
        if self.screen:
            x, y, w, h = self.screen
            cmd += ['-offset_x', str(x), '-offset_y', str(y), '-video_size', f'{w}x{h}']
        cmd += ['-i', 'desktop',
                '-an', '-c:v', 'libx264', '-preset', self.preset, '-crf', str(self.quality),
                '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                str(self.path)]

        self.process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        self.start_time = time.time()
        atexit.register(self.stop)  # 脚本意外退出时兜底停止，保证 mp4 正常收尾
        logger.info(f'开始录屏: {self.path}')
        return self.path

    def stop(self, timeout=10) -> Path | None:
        """停止录屏（向 ffmpeg 的 stdin 写 q 优雅结束，保证 mp4 完整；超时强杀兜底），返回录像文件路径"""
        proc, self.process = self.process, None
        if proc is None:
            return self.path
        try:
            atexit.unregister(self.stop)
        except Exception:
            pass
        try:
            if proc.poll() is None:
                try:
                    proc.stdin.write(b'q\n')
                    proc.stdin.flush()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    logger.warning(f'ffmpeg {timeout}s 内未退出，强制结束')
                    proc.kill()
                    proc.wait(timeout=5)
            err = (proc.stderr.read() or b'').decode('utf-8', 'ignore').strip() if proc.stderr else ''
            cost = time.time() - self.start_time if self.start_time else 0
            if proc.returncode != 0:
                logger.error(f'录屏异常结束 returncode={proc.returncode}: {err[-500:]}')
            else:
                logger.info(f'录屏结束: {self.path}（用时 {time2cn(cost)}）'
                            + (f' ffmpeg: {err[-300:]}' if err else ''))
        finally:
            for stream in (proc.stdin, proc.stderr):
                try:
                    stream and stream.close()
                except OSError:
                    pass
        return self.path

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()


def dec_record(**record_kwargs):
    """录屏装饰器：被装饰函数执行期间录屏（桌面 ffmpeg gdigrab），结束后自动停止

    用法：
        @dec_record()                       # 默认参数
        def flow(): ...

        @dec_record(keep=20, max_days=3, fps=15, screen=(0, 0, 1920, 1080))
        def flow(): ...

    参数同 MRecord。录屏开始/停止失败只记日志，不影响被装饰函数执行和异常抛出
    """

    def decorator(func):

        @functools.wraps(func)
        def dec(*args, **kwargs):
            rec = None
            try:
                rec = MRecord(**record_kwargs)
                rec.start()
            except Exception:
                logger.exception('开始录屏失败，本次不录屏')
                rec = None
            try:
                return func(*args, **kwargs)
            finally:
                if rec is not None:
                    try:
                        rec.stop()
                    except Exception:
                        logger.exception('停止录屏失败')

        return dec

    return decorator


if __name__ == '__main__':

    @dec_record(keep=3)
    def demo(n=3):
        for i in range(n):
            logger.info(f'demo {i}')
            time.sleep(1)

    demo(3)