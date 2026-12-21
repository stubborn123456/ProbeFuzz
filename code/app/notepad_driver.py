"""Read the visible tabs, editor and status bar of one newly launched Notepad++ instance."""
from __future__ import annotations

import re
import time

from app.gui_campaign import UiaDriver
from app.gui_scenarios import ScenarioIncomplete, ScenarioInterrupted
from app.notepad_files import FILES

# The published menuCmdID.h numbers are also checked against each live, localized label.
MENU = {
    41006: ("保存", "Save"),
    42003: ("撤消", "Undo"),
    42004: ("恢复", "Redo"),
    42007: ("全选", "Select All"),
    42016: ("转成大写", "UPPERCASE"),
    44086: ("标签页1", "1st Tab"),
    44087: ("标签页2", "2nd Tab"),
    45001: ("转为 Windows 格式 (CR LF)", "Windows (CR LF)"),
    45002: ("转为 Unix 格式 (LF)", "Unix (LF)"),
    45011: ("转为 UTF-8 BOM 编码", "Convert to UTF-8-BOM"),
    45013: ("转为 UTF-16 LE BOM 编码", "Convert to UTF-16 LE BOM"),
}
SWITCH = {44087: FILES[1], 44086: FILES[2]}
EDIT = {FILES[0]: (42007, 42016, 42003, 42004, 45002),
        FILES[1]: (45001, 45013), FILES[2]: (45011,)}
SCI_GETREADONLY = 2140


def menu_label(raw):
    return re.sub(r"\(&[A-Za-z]\)", "", raw.split("\t")[0]).replace("&", "").strip()


def available(name, dirty, readonly):
    commands = []
    if not dirty:
        if name == FILES[0]:
            commands.append(44087)
        elif name == FILES[1]:
            commands.append(44086)
    if not readonly:
        commands.extend(EDIT[name])
        if dirty:
            commands.append(41006)
    return commands


def status_text(parts):
    if len(parts) != 6 or not parts[3] or not parts[4]:
        raise ScenarioIncomplete("无法唯一读取状态栏的换行格式和编码。")
    return f"{parts[3]} · {parts[4]}"


def _native_item(hwnd, command, language):
    import win32con
    import win32gui
    import win32gui_struct

    handle = win32gui.GetMenu(hwnd)
    buf, extra = win32gui_struct.EmptyMENUITEMINFO()
    win32gui.GetMenuItemInfo(handle, command, False, buf)
    item = win32gui_struct.UnpackMENUITEMINFO(buf)
    name = menu_label(item.text or "")
    if item.wID != command or name != MENU[command][int(language == "en")]:
        raise ScenarioIncomplete(f"菜单 {command} 的实际名称为“{name}”，与所选语言的预期不符。")
    return name, not bool(item.fState & (win32con.MF_GRAYED | win32con.MF_DISABLED))


def _send(hwnd, pid, window_class, message, parameter=0):
    import win32con
    import win32gui
    import win32process

    if (win32process.GetWindowThreadProcessId(hwnd)[1] != pid or win32gui.GetClassName(hwnd) != window_class
            or not win32gui.IsWindowVisible(hwnd) or not win32gui.IsWindowEnabled(hwnd)):
        raise ScenarioIncomplete("目标窗口已变化或不可操作。")
    success, result = win32gui.SendMessageTimeout(hwnd, message, parameter, 0,
                                                 win32con.SMTO_BLOCK | win32con.SMTO_ABORTIFHUNG, 1800)
    if not success:
        raise ScenarioIncomplete("编辑器未在时限内响应。")
    return result


class NotepadDriver(UiaDriver):
    def __init__(self, pid, folder, language, readonly, config, stop, proof):
        super().__init__(pid, stop=stop)
        self.titles = {str(folder / name) + " - Notepad++": name for name in FILES}
        self.lang, self.readonly, self.config, self.proof = language, readonly, config, proof
        self.proof.update(views={}, commands=[])

    def _window(self):
        import win32api
        import win32gui
        import win32process

        if self._stop.is_set():
            raise ScenarioInterrupted("用户停止测试。")
        handles = []

        def collect(hwnd, _):
            if (win32process.GetWindowThreadProcessId(hwnd)[1] == self.pid
                    and win32gui.GetClassName(hwnd) == "Notepad++" and win32gui.IsWindowVisible(hwnd)):
                handles.append(hwnd)
            return True

        win32gui.EnumWindows(collect, None)
        if len(handles) != 1 or not win32gui.IsWindowEnabled(handles[0]):
            return None
        hwnd = handles[0]
        if self.config.secondary_window_class:
            monitor = win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd, 2))
            if monitor["Flags"] & 1:
                raise ScenarioIncomplete("窗口已离开副屏，已停止操作。")
        title = win32gui.GetWindowText(hwnd)
        active = self.titles.get(title.removeprefix("*"))
        if active is None:
            return None
        return hwnd, title, active, title.startswith("*")

    def _parts(self, hwnd):
        import win32gui
        import win32process

        controls = {"Scintilla": [], "SysTabControl32": [], "msctls_statusbar32": []}

        def collect(handle, _):
            kind = win32gui.GetClassName(handle)
            if (kind in controls and win32gui.IsWindowVisible(handle)
                    and win32process.GetWindowThreadProcessId(handle)[1] == self.pid):
                controls[kind].append(handle)
            return True

        win32gui.EnumChildWindows(hwnd, collect, None)
        if any(len(found) != 1 for found in controls.values()):
            raise ScenarioIncomplete("需要单一编辑区、标签栏和状态栏。")
        return (controls[k][0] for k in controls)

    def _control(self, handle):
        control = self._wrap_window(handle)
        info = control.element_info
        if info.process_id != self.pid or not control.is_visible() or info.element.CurrentIsPassword:
            raise ScenarioIncomplete("目标控件不可读取。")
        return control

    def scan_controls(self, *, include_patterns=False):
        window = self._window()
        if not window:
            return False, []
        hwnd, title, active, dirty = window
        editor, tabs, bar = self._parts(hwnd)
        tab_controls = [item for item in self._control(tabs).children() if item.element_info.control_type == "TabItem"]
        names = [item.element_info.name for item in tab_controls]
        states = [self.read_selection(item) for item in tab_controls]
        if (names != list(reversed(FILES)) or any(s is None for s in states)
                or [n for n, s in zip(names, states) if s == "已选中"] != [active]):
            return False, []
        pane, status = self._control(editor), self._control(bar)
        text = pane.element_info.name
        if not isinstance(text, str) or len(text) > 256 or status.element_info.automation_id != "789":
            raise ScenarioIncomplete("无法读取预期的课程样本或状态栏。")
        parts = [child.element_info.name for child in status.children()
                 if child.element_info.control_type == "Text" and child.is_visible()]
        combined = status_text(parts)
        ro = _send(editor, self.pid, "Scintilla", SCI_GETREADONLY)
        if ro != int(self.readonly):
            raise ScenarioIncomplete(f"{active} 的只读标志与当前阶段不符。")
        if self._window() != window:
            return False, []
        self.proof["views"][active] = {"text": text, "status": parts, "readonly": bool(ro), "modified": dirty}
        items = [({"control_type": "TabItem", "name": name, "window_name": title}, control)
                 for name, control in zip(names, tab_controls)]
        items.extend([
            ({"control_type": "Pane", "class_name": "Scintilla", "name": text, "window_name": title}, pane),
            ({"control_type": "StatusBar", "automation_id": "789", "name": combined,
              "window_name": title, "parts": parts}, status),
        ])
        for command in available(active, dirty, self.readonly):
            label, enabled = _native_item(hwnd, command, self.lang)
            descriptor = {"control_type": "MenuItem", "automation_id": str(command), "name": label,
                          "enabled": enabled, "window_name": title}
            items.append((descriptor, (window, command)))
        return True, items

    def perform_step(self, control, step):
        import win32con

        if step.op != "invoke" or step.target.get("control_type") != "MenuItem":
            raise ScenarioIncomplete("该示例只执行固定的 Notepad++ 菜单操作。")
        window, command = control
        hwnd, title, active, dirty = window
        if (command not in available(active, dirty, self.readonly) or step.target["automation_id"] != str(command)
                or self._window() != window):
            raise ScenarioIncomplete("活动文档或命令已变化，未执行菜单。")
        label, enabled = _native_item(hwnd, command, self.lang)
        if not enabled or self._window() != window:
            raise ScenarioIncomplete("菜单命令不可用。")
        # A failed edit must never leave a Save prompt waiting for the user's response.
        if command not in SWITCH and command != 42007:
            self.config.close_window = False
        _send(hwnd, self.pid, "Notepad++", win32con.WM_COMMAND, command)
        record = {"file": active, "id": command, "label": label}
        self.proof["commands"].append(record)
        if command not in SWITCH and command != 41006:
            return
        until = time.monotonic() + step.timeout
        while time.monotonic() < until:
            current = self._window()
            if current and current[0] == hwnd and current[2] == SWITCH.get(command, active) and not current[3]:
                self.config.close_window = True
                record["confirmed"] = current[2]
                if command == 41006:
                    self.proof["views"][active]["modified"] = False
                return
            self._stop.wait(.06)
        raise ScenarioIncomplete("操作后未确认预期文档处于已保存状态。")
