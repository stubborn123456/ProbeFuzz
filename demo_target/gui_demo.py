"""Native Windows GUI fixture. The crash button deliberately simulates a crash."""
import os
import sys

import win32api
import win32con
import win32gui
import win32process


def window_proc(hwnd, message, wparam, lparam):
    if message == win32con.WM_COMMAND:
        command = win32api.LOWORD(wparam)
        if command == 101:
            win32gui.SetWindowText(hwnd, "ProbeFuzz GUI demo - checked")
        elif command == 102:
            # Synthetic exit status for testing detection, not an actual vulnerability.
            os._exit(-1073741819)
    if message == win32con.WM_DESTROY:
        win32gui.PostQuitMessage(0)
        return 0
    return win32gui.DefWindowProc(hwnd, message, wparam, lparam)


def main():
    instance = win32api.GetModuleHandle(None)
    window_class = win32gui.WNDCLASS()
    window_class.hInstance = instance
    window_class.lpszClassName = "ProbeFuzzOwnedDemoWindow"
    window_class.lpfnWndProc = window_proc
    win32gui.RegisterClass(window_class)
    startup = win32process.GetStartupInfo()
    background = (startup.dwFlags & win32con.STARTF_USESHOWWINDOW
                  and startup.wShowWindow == win32con.SW_SHOWNOACTIVATE)
    x, y = 100, 100
    for monitor, _, _ in win32api.EnumDisplayMonitors():
        screen = win32api.GetMonitorInfo(monitor)
        if not screen["Flags"] & 1:
            left, top, right, bottom = screen["Work"]
            x, y = (left + right - 500) // 2, (top + bottom - 240) // 2
            break
    hwnd = win32gui.CreateWindowEx(win32con.WS_EX_NOACTIVATE if background else 0,
                                   window_class.lpszClassName, "ProbeFuzz GUI demo (synthetic crash)",
                                   win32con.WS_OVERLAPPEDWINDOW, x, y, 500, 240, 0, 0, instance, None)
    for label, button_id, xpos in (("ProbeFuzz Check", 101, 30), ("ProbeFuzz Crash", 102, 220)):
        win32gui.CreateWindow("BUTTON", label, win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.BS_PUSHBUTTON,
                              xpos, 60, 160, 40, hwnd, button_id, instance, None)
    win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    win32gui.UpdateWindow(hwnd)
    win32gui.PumpMessages()


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("This fixture requires Windows")
    main()
