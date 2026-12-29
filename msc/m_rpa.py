"""
适用于莫恩设计器的通用启动脚本，实现以下功能
1. 实时输出rpa脚本日志到执行器；
2. rpa脚本报错执行器也报错，实现状态同步；
3. 执行器停止rpa脚本；

作者：msc
"""
import atexit

import logging
import subprocess
import threading

p = None


def cleanup():
    """清理子进程及其后代进程。"""
    global p
    if p is None:
        return
    proc = p
    p = None
    if proc.poll() is not None:
        return
    logging.warning('正在清理子进程 PID=%s', proc.pid)
    try:
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                       stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,
                       timeout=10,
                       check=False,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception:
        logging.exception('清理子进程失败')
    finally:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            logging.error('等待子进程退出超时')


atexit.register(cleanup)

try:
    logging.info(f'{bat_path=}')
    bat_path = bat_path.strip().strip('"\'').strip()
    logging.info(f'{bat_path=}')

    p = subprocess.Popen(
        ['cmd.exe', '/d', '/c', bat_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors='replace',
        bufsize=0,
    )
    logging.info(f'{p.pid=}')

    error_seen = [False]


    def read_stdout():
        for line in p.stdout:
            logging.info(line.strip())


    def read_stderr():
        for line in p.stderr:
            error_seen[0] = True
            logging.error(line.strip())


    t_out = threading.Thread(target=read_stdout)
    t_err = threading.Thread(target=read_stderr)
    t_out.start()
    t_err.start()
    t_out.join()
    t_err.join()

    return_code = p.wait()
    logging.info(f'{error_seen[0]=}, {return_code=}')
    if return_code != 0:
        raise subprocess.CalledProcessError(return_code, p.args)

finally:
    cleanup()
