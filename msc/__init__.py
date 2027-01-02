"""msc-rpa：Windows RPA 工具库"""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("msc-rpa")
except PackageNotFoundError:  # 源码目录直接运行时
    __version__ = "0.4.1"

__all__ = ["__version__"]