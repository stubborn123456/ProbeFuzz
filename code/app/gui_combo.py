"""Check UIA expansion and recover a still-closed native Windows combo box."""
from __future__ import annotations

import time

from app.gui_scenarios import ScenarioIncomplete, ScenarioInterrupted


def _combo_message(control, pid: int, *, show: bool) -> bool | None:
    """Return None for non-native providers. Never activate a window or send keystrokes."""
    import win32con
    import win32gui
    import win32process

    info = control.element_info
    hwnd = info.handle
    if not hwnd or info.control_type != "ComboBox":
        return None
    if (info.process_id != pid or not win32gui.IsWindow(hwnd)
            or win32process.GetWindowThreadProcessId(hwnd)[1] != pid):
        raise ScenarioIncomplete("下拉框已失效或不属于当前进程")
    if win32gui.GetClassName(hwnd).casefold() != "combobox":
        return None
    if (not win32gui.IsWindowVisible(hwnd) or not win32gui.IsWindowEnabled(hwnd)
            or info.element.CurrentIsPassword):
        raise ScenarioIncomplete("下拉框当前不可操作")
    message = win32con.CB_SHOWDROPDOWN if show else win32con.CB_GETDROPPEDSTATE
    ok, value = win32gui.SendMessageTimeout(hwnd, message, int(show), 0,
                                            win32con.SMTO_ABORTIFHUNG | win32con.SMTO_BLOCK, 300)
    if not ok:
        raise ScenarioIncomplete("读取或展开下拉框超时")
    return bool(value)


def expand_combo(control, pid, stop, timeout):
    """Only a verified, still-collapsed Win32 ComboBox gets one explicit show request."""
    pattern = control.iface_expand_collapse

    def check_stop():
        if stop.is_set():
            raise ScenarioInterrupted("用户停止测试")

    def expanded(wait):
        deadline = time.monotonic() + wait
        while True:
            check_stop()
            state = _combo_message(control, pid, show=False)
            if state is None:
                # UIA ExpandCollapseState_Expanded; custom providers have no Win32 fallback.
                state = pattern.CurrentExpandCollapseState == 1
            if state:
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            stop.wait(min(0.04, remaining))

    check_stop()
    pattern.Expand()
    # The provider may return normally while its popup is still closed.
    if expanded(min(0.18, timeout / 2)):
        return "uia"
    check_stop()
    closed = _combo_message(control, pid, show=False) is False
    if closed:
        check_stop()
        _combo_message(control, pid, show=True)
    if expanded(min(0.55, timeout / 2)):
        return "win32" if closed else "uia"
    raise ScenarioIncomplete("下拉框仍未展开。请保持目标窗口可见并检查前台焦点，未执行选项操作")
