"""识别普通、媒体全屏及其他沉浸式全屏窗口。"""

import ctypes
from ctypes import wintypes
import os
import sys

import psutil


MEDIA_PROCESSES = {
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
    "vivaldi.exe", "qqbrowser.exe", "360chrome.exe", "360se.exe",
    "vlc.exe", "mpv.exe", "mpvnet.exe", "potplayermini.exe", "potplayermini64.exe",
    "mpc-hc.exe", "mpc-hc64.exe", "mpc-be.exe", "mpc-be64.exe",
    "wmplayer.exe", "video.ui.exe", "microsoft.media.player.exe",
    "bilibili.exe", "哔哩哔哩.exe", "qqlive.exe", "腾讯视频.exe",
    "youku.exe", "优酷.exe", "iqiyi.exe", "爱奇艺.exe",
}


class MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


if sys.platform == "win32":
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    for name in ("IsWindowVisible", "IsIconic", "IsZoomed"):
        function = getattr(user32, name)
        function.argtypes = [wintypes.HWND]
        function.restype = wintypes.BOOL
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL


def covers_monitor(window, monitor, tolerance=4):
    """比较原生 Windows 坐标，兼容全屏窗口边框的少量测量误差。"""
    return (
        window.left <= monitor.left + tolerance
        and window.top <= monitor.top + tolerance
        and window.right >= monitor.right - tolerance
        and window.bottom >= monitor.bottom - tolerance
    )


def classify_window(rect, monitor, work_area, maximized, process_name):
    """普通最大化不触发；全屏媒体应用缩小，其他全屏应用隐藏。"""
    if not covers_monitor(rect, monitor):
        return "normal"
    # 自动隐藏任务栏时，普通最大化窗口也可能覆盖整个显示器。
    if maximized and covers_monitor(work_area, monitor):
        return "normal"
    return "video" if process_name.casefold() in MEDIA_PROCESSES else "fullscreen"


def foreground_mode():
    """返回 normal、video、fullscreen；None 表示暂不改变显示策略。"""
    if sys.platform != "win32":
        return "normal"
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None

    process_id = wintypes.DWORD()
    if not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id)):
        return None
    if process_id.value == os.getpid():
        return None

    class_name = ctypes.create_unicode_buffer(256)
    if user32.GetClassNameW(hwnd, class_name, len(class_name)):
        if class_name.value in ("Progman", "WorkerW"):
            return "normal"
        if class_name.value in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return None
    if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
        return "normal"

    rect = wintypes.RECT()
    monitor = user32.MonitorFromWindow(hwnd, 2)
    info = MonitorInfo()
    info.cbSize = ctypes.sizeof(info)
    if not monitor or not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    maximized = bool(user32.IsZoomed(hwnd))
    if not covers_monitor(rect, info.rcMonitor):
        return "normal"
    if maximized and covers_monitor(info.rcWork, info.rcMonitor):
        return "normal"
    try:
        process_name = psutil.Process(process_id.value).name()
    except psutil.Error:
        process_name = ""
    return classify_window(rect, info.rcMonitor, info.rcWork,
                           maximized, process_name)
