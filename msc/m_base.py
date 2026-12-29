import time
import zlib

import ctypes
import inspect
import json
import os
import pickle
import shutil
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable
from zipfile import ZipFile

ENCODE = 'utf-8'


def _default_base_dir() -> Path:
    """默认 BASE_DIR：环境变量 MSC_BASE_DIR > 当前工作目录（启动时）"""
    env = os.environ.get('MSC_BASE_DIR')
    if env:
        return Path(env).expanduser().absolute()
    return Path.cwd().absolute()


_base_dir = _default_base_dir()
# 兼容旧代码直接读取 BASE_DIR；运行时动态获取/修改请用 get_base_dir() / set_base_dir()
BASE_DIR = _base_dir


def get_base_dir() -> Path:
    """获取当前 BASE_DIR（logs、record、chrome-win64 都基于它）"""
    return _base_dir


def set_base_dir(path=None) -> Path:
    """设置本次运行统一使用的 BASE_DIR，影响 logs、record、chrome-win64 的默认位置

    :param path: 新的目录路径；传 None 恢复默认值
    :return: 设置后的 BASE_DIR
    注意：日志若已经初始化过，日志文件位置不会跟着变，请在第一条日志之前调用
    """
    global _base_dir, BASE_DIR
    _base_dir = _default_base_dir() if path is None else Path(path).expanduser().absolute()
    BASE_DIR = _base_dir
    return _base_dir

# 日期时间
DT_YMD = '%Y-%m-%d'
DT_HMS = '%H:%M:%S'
DT_YMD_HMS = f'{DT_YMD} {DT_HMS}'

DT_HMS_FN = '%H-%M-%S'
DT_YMD_HMS_FN = f'{DT_YMD} {DT_HMS_FN}'
DT_FN = f'{DT_YMD}_{DT_HMS_FN}'


def datetime_now(fmt=DT_YMD_HMS,
                 offset_days=0, offset_weeks=0,
                 offset_hours=0, offset_minutes=0, offset_seconds=0):
    """返回当前日期时间字符串。默认 %F %T == %Y-%m-%d %H:%M:%S"""
    dt = datetime.now() + timedelta(days=offset_days,
                                    weeks=offset_weeks,
                                    hours=offset_hours,
                                    minutes=offset_minutes,
                                    seconds=offset_seconds)
    return dt.strftime(fmt)


def date_now(fmt=DT_YMD,
             offset_days=0, offset_weeks=0,
             offset_hours=0, offset_minutes=0, offset_seconds=0):
    """返回当前日期字符串。默认 %F == %Y-%m-%d"""
    return datetime_now(fmt, offset_days, offset_weeks, offset_hours, offset_minutes, offset_seconds)


def hex_time(upper=False):
    """十六进制时间戳（time.time() 乘 10^7，即 100 纳秒为单位）"""
    if upper:
        return f'{int(time.time() * 10 ** 7):X}'
    return f'{int(time.time() * 10 ** 7):x}'


def datetime_sub(s1: str | date | datetime, s2: str | date | datetime,
                 s1_fmt=DT_YMD_HMS, s2_fmt=DT_YMD_HMS) -> timedelta:
    """计算两个日期字符串或两个datetime的时间差值"""
    if isinstance(s1, str):
        s1 = datetime.strptime(s1, s1_fmt)
    if isinstance(s2, str):
        s2 = datetime.strptime(s2, s2_fmt)
    if type(s1) == date:
        s1 = datetime.combine(s1, datetime.min.time())
    if type(s2) == date:
        s2 = datetime.combine(s2, datetime.min.time())
    return s1 - s2


# 类型转换


class Null:
    """自定义空值，用于和 None 进行区分"""


def try_change(obj, type_: Callable, default: Any = Null) -> Any:
    """尝试转换目标对象格式。转换失败返回default，无default则报错。

    :param obj: 要转换的对象，若可执行则先执行，再转换
    :param type_: 目标类型，必须可执行
    :param default: 转换失败时返回的对象，若可执行则先执行，再返回
    :return: 转换后的对象或default
    """
    try:
        return type_(obj() if callable(obj) else obj)
    except Exception as err:
        if default is Null:
            raise err
        return default() if callable(default) else default


def try_f_int(x):
    """可用于浮点数字符串转整数"""
    return int(try_change(x, float, 0))


def try_round(x, n=2):
    """四舍五入，默认保留两位小数"""
    return round(try_change(x, float, 0), n)


def try_decimal(x):
    return try_change(x, Decimal, 0)


def time2cn(s: int | float):
    """秒数转中文时间"""
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:.0f}小时{m:02.0f}分{s:02.0f}秒"
    elif m > 0:
        return f"{m:.0f}分{s:02.0f}秒"
    else:
        return f"{s:.2f}秒"


# json


def json_dump(obj, filepath, **kwargs):
    """将python对象通过json序列化为文本数据并写入文件"""
    with open(filepath, 'wt', encoding=ENCODE) as f:
        # noinspection PyTypeChecker
        json.dump(obj, f, ensure_ascii=False, **kwargs)


def json_load(filepath):
    """从文件中加载被json序列化后的文本数据为python对象"""
    with open(filepath, 'rt', encoding=ENCODE) as f:
        return json.load(f)


# pickle


def pickle_dump(obj, filepath):
    """将python对象通过pickle序列化为bytes数据并写入文件"""
    with open(filepath, 'wb') as f:
        # noinspection PyTypeChecker
        pickle.dump(obj, f)


def pickle_load(filepath):
    """从文件中加载被pickle序列化后的bytes数据为python对象"""
    with open(filepath, 'rb') as f:
        return pickle.load(f)


def pickle_dumps_zip(obj):
    """pickle序列化并压缩"""
    p_bytes = pickle.dumps(obj)
    return zlib.compress(p_bytes)


def pickle_loads_zip(z_bytes):
    """解压缩并pickle反序列化"""
    p_bytes = zlib.decompress(z_bytes)
    return pickle.loads(p_bytes)


# 目录

def remove(path):
    """删除文件或目录，存在则删除并返回True，不存在则跳过并返回False"""
    if os.path.isdir(path):
        shutil.rmtree(path)
        return True
    elif os.path.exists(path):
        os.remove(path)
        return True
    return False


def make_dirs(dir_path, clear=False):
    """创建目录，支持多级目录，clear=是否清空目标目录"""
    if clear:  # 是否清空目录
        shutil.rmtree(dir_path, ignore_errors=True)
    os.makedirs(dir_path, exist_ok=True)


def open_dir(folder_path, ignore_error=False):
    """通过资源管理器打开文件夹，如果传入的不是文件夹路径则抛出异常，忽略异常则什么也不做"""
    if not os.path.isdir(folder_path):
        if ignore_error:
            return
        raise ValueError('folder_path 不是一个 目录路径(文件夹)')
    os.startfile(folder_path)


def open_dir_select_file(filepath):
    """打开资源管理器并选中指定文件"""
    os.system(f'explorer /select,"{filepath}"')


def open_dir_by_file(filepath):
    """通过资源管理器打开文件所在目录"""
    open_dir(os.path.dirname(os.path.abspath(filepath)))


def make_pack(make_path, pack_path, contain_root_dir=True):
    """打压缩包，支持 zip、tar、gz、tgz、bz、tbz、xz、txz

    :param make_path: 要打包的目录
    :param pack_path: 压缩包路径
    :param contain_root_dir: 是否包含根目录，若不包含则只打包里面的文件
    :return:
    """
    if contain_root_dir:
        shutil.make_archive(*str(pack_path).rsplit('.', 1), *os.path.split(make_path))
    else:
        shutil.make_archive(*str(pack_path).rsplit('.', 1), make_path)


def unpack(pack_path: str, unpack_path: str):
    """解压缩包，只支持 zip、tar、gz、tgz、bz、tbz、xz、txz，解压 zip 中文会乱码，推荐用下面的 unzip 方法进行解压

    :param pack_path: 压缩包路径
    :param unpack_path: 解包路径
    :return:
    """
    shutil.unpack_archive(pack_path, unpack_path)


def unzip(zip_file, unzip_path=None):
    """支持中文的 zip 解压缩

    :param zip_file: 要解压的zip文件路径 或 文件对象
    :param unzip_path: 要解压到的目录路径，可以为空，默认解压到压缩包所在目录
    :return: 解压文件的相对路径列表
    """
    if unzip_path is None:
        if isinstance(zip_file, (str, Path)):
            unzip_path = Path(zip_file).parent.absolute()
        else:
            raise TypeError('zip_file 为 obj 时 unzip_path 不能为 None')

    file_list = []
    with ZipFile(zip_file) as f_zip:
        for path in f_zip.namelist():
            try:
                cn_path = path.encode('cp437').decode('gbk')
            except UnicodeError:
                cn_path = path.encode('utf-8').decode('utf-8')

            file_list.append(cn_path)
            dir_path, filename = os.path.split(cn_path)
            if not filename:
                continue

            make_dirs(Path(unzip_path) / Path(dir_path))
            with open(Path(unzip_path) / Path(cn_path), 'wb') as f:
                # noinspection PyTypeChecker
                shutil.copyfileobj(f_zip.open(path), f)

    return file_list


def get_first_file_path(dir_path):
    """获取指定目录下第一个文件的路径"""
    if listdir := os.listdir(dir_path):
        return Path(dir_path) / listdir[0]
    return None


def deep_create_dir_tree(target_path, dir_tree: Any, key_name='name', key_children='children'):
    """递归创建目录树

    :param target_path: 起始路径，从哪开始创建目录树
    :param dir_tree: 目录树（支持以下两种格式）
    :param key_name: 目录树采用字典格式时的键名
    :param key_children: 目录树采用字典格式时的键名
    :return:

    dir_tree = [                            |    dir_tree = [  # 元组列表均可，此处用不同的括号只是为了方便区分
        {'name': 'a1', 'children': [        |        ('a1', [
            {'name': 'b1', 'children': [    |            ('b1', [
                ...                         |                ...
            ]}                              |            ])
            {'name': 'b2'},                 |            'b2',
            ...                             |            ...
        ]},                                 |        ]),
        {'name': 'a2'},                     |        'a2',
        ...                                 |        ...
    ]                                       |    ]
    """
    target_path = Path(target_path)
    for node in dir_tree:
        if isinstance(node, dict):
            make_dirs(path := target_path / node[key_name])
            if children := node.get(key_children):
                deep_create_dir_tree(path, children)

        elif isinstance(node, (tuple, list)):
            make_dirs(path := target_path / node[0])
            if len(node) > 1:
                deep_create_dir_tree(path, node[1])

        elif isinstance(node, str):
            make_dirs(target_path / node)

        else:
            raise ValueError(f'无法识别的数据类型，type：{type(node)}，value：{node}')


# 线程

def _async_raise(tid, exc_type):
    """用于线程报错结束"""
    tid = ctypes.c_long(tid)
    if not inspect.isclass(exc_type):
        exc_type = type(exc_type)
    res = ctypes.pythonapi.PyThreadState_SetAsyncExc(tid, ctypes.py_object(exc_type))
    if res == 0:
        raise ValueError("invalid thread id")
    elif res != 1:
        # """if it returns a number greater than one, you're in trouble,
        # and you should call it again with exc=NULL to revert the effect"""
        ctypes.pythonapi.PyThreadState_SetAsyncExc(tid, None)
        raise SystemError("PyThreadState_SetAsyncExc failed")


def stop_thread(thread):
    """停止线程"""
    _async_raise(thread.ident, SystemExit)


# 解码

def try_decode(content: bytes, decode_list=('utf-8', 'gb2312')):
    """尝试按照指定顺序对 bytes 进行解码"""
    if not content:
        return ''
    for decode in decode_list:
        if r := try_change(content, lambda c: c.decode(decode), None):
            return r
    raise ValueError(f'解析失败: {content}')


def m_sum(*lst):
    """自定义求和，主要是调用元素相加方法，不只适用于数字"""
    if len(lst) == 1:
        lst = lst[0]
    item = lst[0]
    for it in lst[1:]:
        item += it
    return item


def find_nth(s: str, sub: str, n: int, start: int = 0) -> int | None:
    """查找第N个子串的起始坐标，找不到返回 None"""
    pos = start - 1
    for _ in range(n):
        pos = s.find(sub, pos + 1)
        if pos == -1:
            return None
    return pos
