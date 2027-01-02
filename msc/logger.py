import sys
import time

import inspect
from loguru import logger as loguru_logger
from msc.config import get_base_dir
from msc.base import time2cn
from pathlib import Path


class MLogger:
    """日志初始化与文件输出配置"""
    _logger_init_done = False  # 用于标记初始化是否完成

    log_dir_path = None  # 手动指定日志目录，默认 BASE_DIR/logs/<子目录>（未指定子目录时为 temp）
    log_child_dir_name = None  # 手动指定日志文件子文件夹名称，默认无子文件夹（使用 temp）
    log_prefix = None  # 手动指定日志文件前缀，默认为类名 MLogger
    log_file_out = True  # 是否写入文件
    log_console_out = True  # 是否输出到控制台（CLI / 嵌入式调用可关掉，避免污染 stdout）

    def __init__(self):
        self.logger_init()

    @classmethod
    def get__file__(cls):
        """获取被继承模块文件所在路径"""
        return Path(inspect.getfile(cls)).absolute()

    @classmethod
    def logger_init(cls):
        if MLogger._logger_init_done:
            return

        loguru_logger.remove()  # 移除默认 handler
        log_format = (
            "<blue>{time:YYYY-MM-DD HH:mm:ss.SSS}</blue> "
            "<level>{level}</level> "
            "<cyan>{name}.{function}:{line}</cyan> - "
            "<level>{message}</level>"
        )

        # 控制台输出
        if cls.log_console_out:
            loguru_logger.add(
                sys.stdout,
                format=log_format,
                level="DEBUG",
                backtrace=True,  # 是否显示堆栈链路
                diagnose=True,  # 是否显示变量值
                colorize=False,  # 染色
            )

        if cls.log_file_out:
            # 设置log目录路径
            log_dir_path = get_base_dir() / "logs"
            if cls.log_dir_path:
                log_dir_path = Path(cls.log_dir_path)

            # 子目录名称
            if cls.log_child_dir_name:
                log_dir_path = log_dir_path / cls.log_child_dir_name
            else:
                log_dir_path = log_dir_path / 'temp'

            # 前缀名称
            if cls.log_prefix:
                log_prefix = cls.log_prefix
            else:
                log_prefix = cls.__name__

            # 文件输出
            log_dir_path.mkdir(parents=True, exist_ok=True)
            loguru_logger.add(
                sink=log_dir_path / f"{log_prefix}_{{time:YYYY-MM-DD_HH-mm-ss}}.log",
                level="INFO",
                format=log_format,
                retention="30 days",  # 保留30天
                enqueue=False,  # 同步写入，防止漏日志
                backtrace=True,  # 是否显示堆栈链路
                diagnose=False,  # 文件日志不打印局部变量值，避免密码/密钥等落盘
                encoding="utf-8",
            )

            # 单独的错误日志：只记录 ERROR 及以上级别，按天分文件，便于快速定位失败
            error_dir = log_dir_path / "errors"
            error_dir.mkdir(parents=True, exist_ok=True)
            loguru_logger.add(
                sink=error_dir / "error_{time:YYYY-MM-DD}.log",
                level="ERROR",
                format=log_format,
                retention="30 days",
                enqueue=False,
                backtrace=True,
                diagnose=False,
                encoding="utf-8",
                delay=True,  # 首次真正写入 ERROR 时才创建错误日志文件
            )

        MLogger._logger_init_done = True


class LazyLogger:
    """惰性初始化 MLogger，首次使用日志方法时才创建 handler"""

    def __getattr__(self, item):
        # noinspection PyProtectedMember
        if not MLogger._logger_init_done:
            MLogger.logger_init()
        return getattr(loguru_logger, item)


Logger = type(loguru_logger)  # 提供给 LazyLogger 的类型提示
# noinspection PyTypeChecker
logger: Logger = LazyLogger()


def dec_out_error():
    """装饰器，装饰目标函数，报错时打印异常然后抛出，主要用于写日志"""

    def decorator(func):

        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                return func(*args, **kwargs)
            except Exception as e:
                logger.exception("执行异常:")
                logger.error(f"raise exception.{'\n':-<80}")
                raise e
            finally:
                end_time = time.time()
                logger.info(f'程序结束，共计用时: {time2cn(end_time - start_time)}.')

        return wrapper

    return decorator


if __name__ == '__main__':
    logger.debug("调试信息")
    logger.info("用户登录")
    logger.warning("这是警告")
    logger.error("出错啦")
    try:
        a = 1
        b = 0
        c = a / b
    except Exception as err:
        logger.exception(f"执行异常：{err}")
