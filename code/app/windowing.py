"""Monitor-aware window placement without changing global display settings."""
import subprocess
import sys
import time


def secondary_work_area():
    """Use Win32's work area in the same coordinate space as this Tk thread."""
    try:
        import win32api
    except ImportError:
        return None
    try:
        for monitor, _, _ in win32api.EnumDisplayMonitors():
            info = win32api.GetMonitorInfo(monitor)
            if not info["Flags"] & 1:  # MONITORINFOF_PRIMARY
                return info["Work"]
    except win32api.error:
        pass  # A monitor can be disconnected while it is being queried.
    return None


def fixed_secondary_area(*, physical):
    """Use a consistent coordinate space even if UI Automation changes the process DPI mode."""
    if sys.platform != "win32":
        return None
    import ctypes
    change = getattr(ctypes.windll.user32, "SetThreadDpiAwarenessContext", None)
    if change is None:
        return secondary_work_area()
    change.argtypes = [ctypes.c_void_p]
    change.restype = ctypes.c_void_p
    # Per-monitor aware v2 for physical pixels, unaware for legacy window preferences.
    old = change(-4 if physical else -1)
    if not old:
        raise OSError("无法确认副屏坐标，请检查显示设置。")
    try:
        return secondary_work_area()
    finally:
        change(old)


def workspace_geometry(screen_width, screen_height, area):
    if area:
        left, top, right, bottom = area
        screen_width, screen_height = right - left, bottom - top
    width = min(1260, max(980, screen_width - 70))
    height = min(830, max(655, screen_height - 96))
    size = f"{width}x{height}"
    if not area:
        return size
    x = left + max(0, (screen_width - width - 16) // 2)
    y = top + max(0, (screen_height - height - 39) // 2)
    # An explicit plus keeps a negative virtual-desktop coordinate absolute.
    return f"{size}+{x}+{y}"


def gui_startup_info():
    """Request a visible, non-activating start on dual-monitor Windows machines."""
    if sys.platform != "win32" or secondary_work_area() is None:
        return None
    import win32con
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = win32con.SW_SHOWNOACTIVATE
    return info


def secondary_startup_info():
    """Ask the target to keep its main window hidden until placement is verified."""
    if sys.platform != "win32" or not secondary_work_area():
        raise ValueError("未识别到副屏，已取消本次窗口验证。")
    import win32con
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = win32con.SW_HIDE
    return info


def secondary_bounds(area):
    if not area:
        raise ValueError("副屏已断开。")
    left, top, right, bottom = area
    width, height = min(1460, right - left - 80), min(940, bottom - top - 80)
    if width < 720 or height < 440:
        raise ValueError("副屏工作区不足，无法显示目标窗口。")
    return ((left + right - width) // 2, (top + bottom - height) // 2, width, height)


def show_on_secondary(proc, window_class, timeout, stop):
    """Place only the newly launched process's unique main window, without sending input."""
    import ctypes
    import win32con
    import win32gui
    import win32process
    user = ctypes.windll.user32
    change = user.SetThreadDpiAwarenessContext
    change.argtypes = [ctypes.c_void_p]
    change.restype = ctypes.c_void_p
    old = change(-4)
    if not old:
        raise OSError("无法读取副屏物理坐标。")
    try:
        deadline = time.monotonic() + timeout
        # Wait for initialization so the app cannot restore its saved bounds over ours.
        while not stop.is_set() and proc.poll() is None and time.monotonic() < deadline:
            if user.WaitForInputIdle(ctypes.c_void_p(int(proc._handle)), 80) == 0:
                break
            stop.wait(.02)
        if stop.is_set() or proc.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError("目标已退出、等待超时或用户停止了测试。")
        handles = []

        def belongs(hwnd):
            return (win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid
                    and win32gui.GetClassName(hwnd) == window_class
                    and not win32gui.GetWindow(hwnd, win32con.GW_OWNER))

        def collect(hwnd, _):
            if belongs(hwnd):
                handles.append(hwnd)
            return True

        win32gui.EnumWindows(collect, None)
        if len(handles) != 1 or not belongs(handles[0]) or proc.poll() is not None:
            raise RuntimeError("未找到本次启动的唯一主窗口。")
        hwnd = handles[0]
        area = secondary_work_area()
        flags = win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
        win32gui.SetWindowPos(hwnd, 0, *secondary_bounds(area), flags)

        def checked_rect():
            if not belongs(hwnd) or stop.is_set() or proc.poll() is not None or area != secondary_work_area():
                raise RuntimeError("窗口、进程或显示器已变化。")
            rect = win32gui.GetWindowRect(hwnd)
            x, y, r, b = rect
            if not (area[0] <= x < r <= area[2] and area[1] <= y < b <= area[3]):
                raise RuntimeError("目标窗口无法完整放入副屏。")
            return rect

        checked_rect()
        win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, flags | win32con.SWP_SHOWWINDOW
                             | win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
        return checked_rect()
    finally:
        change(old)
