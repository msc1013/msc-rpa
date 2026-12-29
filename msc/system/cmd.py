import os
import subprocess

import psutil

from msc.m_logger import logger


def run_cmd(command: str, out_info=False):
    """执行控制台命令"""
    ret = os.popen(f'{command} 2>&1').read().strip()
    if out_info:
        if '\n' in ret:
            ret = '\n' + ret
        logger.info(ret)
    return ret


def run_cmd_subprocess(command: str):
    """执行命令，分离进程"""
    subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    )


def task_kill(process: str, out_info=False):
    """杀死任务"""
    return run_cmd(f'taskkill /IM {process} /F', out_info)


def processes_clear(info: str, *processes: str):
    """多进程清理"""
    logger.info('\n'.join((
        info,
        '=' * 80,
        '\n'.join(task_kill(process) for process in processes),
        '=' * 80,
    )))


def process_exist(process_name: str):
    """获取进程pid"""
    for pid in psutil.pids():
        if psutil.Process(pid).name() == process_name:
            return pid
    return None
