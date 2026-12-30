"""全局路径与配置读取

- BASE_DIR（logs / record / chrome-win64 / config.toml 等默认目录都相对它）
- TOML 配置加载与按路径缓存
"""
import os
from functools import lru_cache
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib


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


@lru_cache(maxsize=8)
def _load_config_cached(path_str: str) -> dict:
    config_path = Path(path_str)
    if not config_path.is_file():
        raise FileNotFoundError(
            f'找不到配置文件：{config_path}，请确认路径或设置 BASE_DIR/MSC_BASE_DIR'
        )
    with config_path.open('rb') as f:
        return tomllib.load(f)


def load_config(path: Path | str | None = None, default=None) -> dict:
    """加载 TOML 配置；默认读取 BASE_DIR/config.toml，结果按路径缓存

    返回的是缓存字典本身，如需修改请先复制，避免污染缓存。

    :param path: 指定配置文件路径；None 时读取 get_base_dir()/config.toml
    :param default: 配置文件不存在时返回的默认值；为 None 时抛出 FileNotFoundError
    """
    config_path = Path(path) if path is not None else get_base_dir() / 'config.toml'
    try:
        return _load_config_cached(str(config_path.resolve()))
    except FileNotFoundError:
        if default is not None:
            return default
        raise


def clear_config_cache():
    """清空配置缓存（修改配置文件或切换 BASE_DIR 后可调用）"""
    _load_config_cached.cache_clear()