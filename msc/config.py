"""全局路径配置：BASE_DIR（logs / record / chrome-win64 等默认目录都相对它）"""
import os
from pathlib import Path


def _default_base_dir() -> Path:
    """默认 BASE_DIR：环境变量 MSC_BASE_DIR > 当前工作目录（启动时）"""
    env = os.environ.get('MSC_BASE_DIR')
    if env:
        return Path(env).expanduser().absolute()
    return Path.cwd().absolute()


_base_dir: Path = _default_base_dir()


def get_base_dir() -> Path:
    """获取本次运行统一的 BASE_DIR"""
    return _base_dir


def set_base_dir(path=None) -> Path:
    """设置本次运行统一的 BASE_DIR，所有默认路径（logs / record / chrome-win64）都基于它

    :param path: 新的目录路径；传 None 恢复默认值（环境变量 MSC_BASE_DIR 或当前工作目录）
    :return: 设置后的 BASE_DIR
    注意：日志若已经初始化过，日志文件位置不会跟着变，请在第一条日志之前调用
    """
    global _base_dir
    _base_dir = _default_base_dir() if path is None else Path(path).expanduser().absolute()
    return _base_dir