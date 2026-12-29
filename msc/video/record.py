import time

import cv2
import mss
import multiprocessing
import numpy
from pathlib import Path


def record_screen(stop_flag, filepath):
    """录屏函数，由子进程执行，stop_flag为共享变量，filepath为录屏文件保存路径"""
    with mss.MSS() as sct:
        # 获取屏幕尺寸
        monitor = sct.monitors[1]
        width = monitor["width"]
        height = monitor["height"]

        # 设置视频编码器和输出文件
        # noinspection PyUnresolvedReferences
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        # noinspection PyUnresolvedReferences
        out = cv2.VideoWriter(filepath, fourcc, 20.0, (width, height))

        while True:
            # 捕获屏幕截图
            img = sct.grab(monitor)
            frame = numpy.array(img)
            # noinspection PyUnresolvedReferences
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
            # 写入帧到视频文件
            out.write(frame)
            # 如果主进程设置了停止标志，则退出循环
            if stop_flag.value:
                break
        # 释放资源，同时也是结束内容写入，否则视频文件会损坏无法播放
        out.release()


def dec_record_screen(filepath):
    """录屏装饰器"""
    fp = Path(filepath)
    if not fp.parent.exists():
        fp.parent.mkdir(exist_ok=True, parents=True)
    filepath = str(fp.absolute())

    def decorator(func):
        def dec(*args, **kwargs):
            stop_flag = multiprocessing.Value('b', False)
            # 启动录屏子进程
            process = multiprocessing.Process(target=record_screen, args=(stop_flag, filepath))
            process.start()

            try:
                return func(*args, **kwargs)
            finally:
                time.sleep(1)
                stop_flag.value = True
                process.join()

        return dec

    return decorator


if __name__ == '__main__':

    # 装饰器用法
    @dec_record_screen('demo.mp4')
    def demo(n):
        for i in range(n):
            print(i)
            time.sleep(1)
        print(n)


    demo(3)

    # # 函数式用法
    # def demo2(n):
    #     for i in range(n):
    #         print(i)
    #         time.sleep(1)
    #     print(n)
    #
    #
    # dec_record_screen('demo2.mp4')(demo2)(3)
