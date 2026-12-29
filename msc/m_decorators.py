import functools
import time

from msc.m_base import Null
from msc.m_logger import logger
from typing import Callable

TIMEOUT = 30
INTERVAL = 0.5


def assert_(obj):
    assert obj


def raise_(obj):
    raise obj


def while_num(num: int | None = None, start=1, step=1, interval: float = 0):
    """生成器，返回已循环次数，num为None则为死循环"""
    i = start
    while True:
        yield i

        if num is not None and i >= num:
            break
        i += step
        time.sleep(interval)


def while_time(timeout: float | int | None = None, interval: float | int = INTERVAL):
    """生成器，按 interval 节拍返回已循环时间（秒），timeout为None则为死循环"""
    start_time = time.monotonic()
    i = 0
    while True:
        use_time = time.monotonic() - start_time
        if timeout is not None and use_time >= timeout:
            break

        yield use_time

        i += 1
        if interval:
            delay = start_time + i * interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)


def to_exc_tuple(v):
    if isinstance(v, (list, tuple)):
        return tuple(v)
    return (v,)


def dec_try_run(ex_ret=None, ex_call=None, ex_raise=None,
                catch=Exception, exclude=(),
                raise_error=False, out_error=False,
                ret=Null):
    """装饰器，尝试执行。执行一次目标方法，并且发生异常时拦截并处理，成功则正常返回。

    :param ex_ret: 发生异常时返回的值;
    :param ex_call: 发生异常时执行此方法，会将被装饰函数的所有参数传入，若未指定 ex_ret（None 或 Null），则返回此函数返回值;
    :param ex_raise: 发生异常时抛出此异常，优先级高于 ex_ret 和 ex_call；可传异常类或异常实例（传实例时按类型和 args 重建，避免 traceback 逐次累积）；
    :param catch: 允许捕获的异常类型，可以是个列表或元组，默认为 Exception，捕获全部异常
    :param exclude: 排除的异常类型，默认不排除，可以是个列表或元组，默认为空
    :param raise_error: 发生异常时是否直接抛出，为True则直接抛出异常，不处理 ex_ 相关参数
    :param out_error: 发生异常时是否输出异常信息到日志
    :param ret: 正常结束时返回的值，用于解决某些方法成功时返回 None导致无法与异常情况进行区分

    :return: 成功执行后的结果
    """

    def decorator(func):

        @functools.wraps(func)
        def dec(*args, **kwargs):
            try:
                r = func(*args, **kwargs)
                if ret is not Null:
                    return ret
                return r

            except to_exc_tuple(exclude):
                raise

            except to_exc_tuple(catch) as e:
                if out_error:
                    logger.exception(e)
                if raise_error:
                    raise
                if ex_raise:
                    if isinstance(ex_raise, type):
                        raise ex_raise
                    raise type(ex_raise)(*ex_raise.args)
                r = ex_ret
                if ex_call:
                    cr = ex_call(*args, **kwargs)
                    if ex_ret is None or ex_ret is Null:
                        r = cr
                return r

        return dec

    return decorator


def dec_while_try(timeout=TIMEOUT, interval=INTERVAL,
                  catch=Exception, exclude=(),
                  ignore_error=False, out_error=False):
    """装饰器，循环尝试。重复执行目标方法并忽略异常直到成功或超时。超时抛出异常或返回 None (ignore_error=True)"""

    def decorator(func):

        @functools.wraps(func)
        def dec(*args, **kwargs):
            for t in while_time(interval=interval):
                try:
                    return func(*args, **kwargs)

                except to_exc_tuple(exclude) as err:
                    raise

                except to_exc_tuple(catch) as err:
                    if out_error:
                        logger.exception(err)

                    if t >= timeout:
                        if ignore_error:
                            return None
                        raise
            return None

        return dec

    return decorator


def dec_wait_for(timeout=TIMEOUT, interval=INTERVAL,
                 catch=Exception, exclude=(),
                 raise_error=False, out_error=False,
                 false=False):
    """装饰器，等待条件成立。重复执行目标方法直到返回值为 True，超时抛出异常或返回 false 绑定的值 (ignore_error=True)"""

    def decorator(func):
        wrapped = dec_try_run(catch=catch, exclude=exclude, out_error=out_error)(func)

        @functools.wraps(func)
        def dec(*args, **kwargs):
            for _ in while_time(timeout, interval):
                if r := wrapped(*args, **kwargs):
                    return r

            if raise_error:
                raise TimeoutError(f'执行超时({timeout}): args:{args}, kwargs: {kwargs}).')
            return false

        return dec

    return decorator


def dec_retry(num=2,
              ex_call: Callable = lambda *_, **__: None,
              catch=Exception, exclude=(),
              out_error=True):
    """装饰器，重试。重复执行目标方法并忽略异常，超过次数抛出异常。
    默认执行2次（即重试1次）， num 小于 1 则完全不执行。
    默认输出异常信息。

    ex_call 为异常时钩子函数，会传入目标方法的所有参数
    catch 为需要捕获的异常，默认为所有异常
    exclude 为需要忽略的异常，默认不忽略任何异常
    out_error 是否输出异常信息到日志
    """

    def decorator(func):

        def dec(*args, **kwargs):
            for i in range(1, num + 1):
                try:
                    return func(*args, **kwargs)

                except to_exc_tuple(exclude) as e:
                    raise e

                except to_exc_tuple(catch) as e:
                    logger.error(f'第 {i} 次执行失败')
                    if out_error:
                        logger.exception(e)

                    if i >= num:
                        logger.error(f'已执行 {num} 次，抛出异常')
                        raise e

                    logger.error('开始重试')
                    ex_call(*args, **kwargs)

            return None

        return dec

    return decorator
