import os
import subprocess

import psutil

from msc.logger import logger


def run_cmd(command: str, out_info=False):
    """同步执行控制台命令并返回输出文本"""
    ret = os.popen(f'{command} 2>&1').read().strip()
    if out_info:
        if '\n' in ret:
            ret = '\n' + ret
        logger.info(ret)
    return ret


def run_cmd_subprocess(command: str):
    """后台分离启动命令，不等待退出"""
    subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    )


def task_kill(process: str, out_info=False):
    """按进程名强制结束进程"""
    return run_cmd(f'taskkill /IM {process} /F', out_info)


def processes_clear(info: str, *processes: str):
    """按进程名批量清理进程并记录日志"""
    logger.info('\n'.join((
        info,
        '=' * 80,
        '\n'.join(task_kill(process) for process in processes),
        '=' * 80,
    )))


def process_exist(process_name: str):
    """按进程名查找 PID，找不到返回 None"""
    for pid in psutil.pids():
        if psutil.Process(pid).name() == process_name:
            return pid
    return None
