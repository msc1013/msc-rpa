"""Win32 独立桌面工具（隐藏窗口运行 / 切换桌面显示）"""
from msc.m_logger import logger

DESKTOP_NAME = 'msc_rpa'   # hidden=True 时使用的独立桌面名
_desktop_handles = []      # 保住桌面句柄，避免桌面对象被回收


def launch_on_desktop(cmdline: str, desktop_name: str = DESKTOP_NAME) -> int:
    """在独立 Win32 桌面上启动进程（CreateDesktop + CreateProcess 的 lpDesktop）

    窗口只存在于该桌面：不出现在当前屏幕、任务栏、Alt+Tab 里；仍是正常有头 Chrome（非 headless）
    """
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

    class STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ('cb', wintypes.DWORD), ('lpReserved', wintypes.LPWSTR), ('lpDesktop', wintypes.LPWSTR),
            ('lpTitle', wintypes.LPWSTR), ('dwX', wintypes.DWORD), ('dwY', wintypes.DWORD),
            ('dwXSize', wintypes.DWORD), ('dwYSize', wintypes.DWORD), ('dwXCountChars', wintypes.DWORD),
            ('dwYCountChars', wintypes.DWORD), ('dwFillAttribute', wintypes.DWORD), ('dwFlags', wintypes.DWORD),
            ('wShowWindow', wintypes.WORD), ('cbReserved2', wintypes.WORD), ('lpReserved2', ctypes.c_void_p),
            ('hStdInput', wintypes.HANDLE), ('hStdOutput', wintypes.HANDLE), ('hStdError', wintypes.HANDLE),
        ]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [('hProcess', wintypes.HANDLE), ('hThread', wintypes.HANDLE),
                    ('dwProcessId', wintypes.DWORD), ('dwThreadId', wintypes.DWORD)]

    GENERIC_ALL = 0x10000000
    user32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.OpenDesktopW.restype = wintypes.HANDLE
    user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                                      wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    user32.CreateDesktopW.restype = wintypes.HANDLE

    hdesk = user32.OpenDesktopW(desktop_name, 0, False, GENERIC_ALL) or \
        user32.CreateDesktopW(desktop_name, None, None, 0, GENERIC_ALL, None)
    if not hdesk:
        raise ctypes.WinError(ctypes.get_last_error())
    _desktop_handles.append(hdesk)

    kernel32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                        wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                        ctypes.POINTER(STARTUPINFOW), ctypes.POINTER(PROCESS_INFORMATION)]
    kernel32.CreateProcessW.restype = wintypes.BOOL

    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(STARTUPINFOW)
    si.lpDesktop = desktop_name
    pi = PROCESS_INFORMATION()
    cmd = ctypes.create_unicode_buffer(cmdline)
    if not kernel32.CreateProcessW(None, cmd, None, None, False, 0, None, None, ctypes.byref(si), ctypes.byref(pi)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel32.CloseHandle(pi.hThread)
    kernel32.CloseHandle(pi.hProcess)
    logger.info(f'已在独立桌面 {desktop_name} 启动进程 pid={pi.dwProcessId}')
    return pi.dwProcessId


def open_desktop(name: str):
    """打开已存在的 Win32 桌面，失败返回 None"""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.OpenDesktopW.restype = wintypes.HANDLE
    return user32.OpenDesktopW(name, 0, False, 0x10000000) or None  # GENERIC_ALL


def switch_desktop(name: str = 'Default'):
    """切换当前显示的 Win32 桌面：'msc_rpa' 查看隐藏的 Chrome 窗口，'Default' 切回用户桌面"""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.SwitchDesktop.argtypes = [wintypes.HANDLE]
    user32.SwitchDesktop.restype = wintypes.BOOL
    hdesk = open_desktop(name)
    if not hdesk:
        raise RuntimeError(f'打不开桌面: {name}')
    if not user32.SwitchDesktop(hdesk):
        raise ctypes.WinError(ctypes.get_last_error())
    logger.info(f'已切换到桌面: {name}')