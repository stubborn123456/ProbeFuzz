"""Navigate only the known course directory in a newly launched 7-Zip file manager."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from app.gui_campaign import UiaDriver
from app.gui_scenarios import ScenarioIncomplete, ScenarioInterrupted

ROOT_ITEMS = {"资料", "成绩表.csv", "课程 Readme.txt"}
INSIDE_ITEMS = {"实验记录.txt", "empty.txt", "pattern.bin", "课程报告.pdf"}


def _same_location(title, path):
    return os.path.normcase(os.path.normpath(title)) == os.path.normcase(os.path.normpath(str(path)))


def _menu_index(labels, choices):
    matches = [i for i, title in enumerate(labels) if title.split("\t")[0].strip() in choices]
    if len(matches) != 1:
        raise ScenarioIncomplete("菜单里找不到唯一且匹配的打开命令。")
    return matches[0]


def _file_open(hwnd, pid, check):
    """Resolve the application's current File > Open menu by label. No desktop input."""
    import win32con
    import win32gui
    import win32gui_struct
    import win32process

    def labels(menu):
        names = []
        for number in range(win32gui.GetMenuItemCount(menu)):
            buf, extra = win32gui_struct.EmptyMENUITEMINFO()
            win32gui.GetMenuItemInfo(menu, number, True, buf)
            names.append(win32gui_struct.UnpackMENUITEMINFO(buf).text or "")
        return names

    def send(msg, wparam, lparam):
        if (win32process.GetWindowThreadProcessId(hwnd)[1] != pid or win32gui.GetClassName(hwnd) != "7-Zip::FM"
                or not win32gui.IsWindowVisible(hwnd) or not win32gui.IsWindowEnabled(hwnd)):
            raise ScenarioIncomplete("文件管理器窗口已变化，停止打开目录。")
        ok, _ = win32gui.SendMessageTimeout(hwnd, msg, wparam, lparam,
                                            win32con.SMTO_BLOCK | win32con.SMTO_ABORTIFHUNG, 1000)
        if not ok:
            raise ScenarioIncomplete("文件管理器未在时限内响应菜单操作。")

    main = win32gui.GetMenu(hwnd)
    index = _menu_index(labels(main), {"文件(&F)", "文件", "&File", "File"})
    menu = win32gui.GetSubMenu(main, index)
    send(win32con.WM_INITMENUPOPUP, menu, index)
    item = _menu_index(labels(menu), {"打开(&O)", "打开", "&Open", "Open"})
    command = win32gui.GetMenuItemID(menu, item)
    flags = win32gui.GetMenuState(menu, item, win32con.MF_BYPOSITION)
    if not 0 < command <= 65535 or flags & (win32con.MF_DISABLED | win32con.MF_GRAYED):
        raise ScenarioIncomplete("打开菜单项不可用。")
    if check() != hwnd:
        raise ScenarioIncomplete("打开前的目录核对未通过。")
    send(win32con.WM_COMMAND, command, 0)


class ArchiveDriver(UiaDriver):
    def __init__(self, pid, archive, stop, evidence):
        super().__init__(pid, stop=stop)
        self.archive = Path(archive)
        self.evidence = evidence

    def close(self):
        """Preserve the final status text separately from the selection assertions."""
        try:
            if self.evidence.get("method") and not self._stop.is_set():
                _, items = self.scan_controls()
                observation = selection_observation(items, self.read_selection)
                if observation:
                    self.evidence["observation"] = observation
        finally:
            super().close()

    def _location(self):
        if self._stop.is_set():
            raise ScenarioInterrupted("用户停止测试。")
        visible, items = self.scan_controls()
        rows = [(d, c) for d, c in items if d.get("control_type") == "ListItem" and d.get("parent_id") == "1001"]
        if not visible or not rows:
            return None
        names = {d["name"] for d, _ in rows}
        if len(names) != len(rows):
            return None
        if names == INSIDE_ITEMS and all(_same_location(d["window_name"], self.archive / "资料") for d, _ in rows):
            return "inside"
        if names == ROOT_ITEMS and all(_same_location(d["window_name"], self.archive) for d, _ in rows):
            states = {d["name"]: self.read_selection(c) for d, c in rows}
            if all(states[name] == ("已选中" if name == "资料" else "未选中") for name in ROOT_ITEMS):
                return "root"
        return None

    def _checked_window(self):
        import win32gui
        import win32process
        handles = []

        def visit(hwnd, _):
            if (win32process.GetWindowThreadProcessId(hwnd)[1] == self.pid
                    and win32gui.GetClassName(hwnd) == "7-Zip::FM"
                    and win32gui.IsWindowVisible(hwnd) and win32gui.IsWindowEnabled(hwnd)
                    and _same_location(win32gui.GetWindowText(hwnd), self.archive)):
                handles.append(hwnd)
            return True

        if self._location() != "root":
            raise ScenarioIncomplete("压缩包、根目录清单或唯一选中的资料文件夹已变化。")
        win32gui.EnumWindows(visit, None)
        if len(handles) != 1 or self._stop.is_set():
            raise ScenarioIncomplete("本次启动的文件管理器窗口不唯一或已停止。")
        return handles[0]

    def _wait_inside(self, seconds):
        deadline = time.monotonic() + seconds
        while True:
            if self._location() == "inside":
                return True
            if time.monotonic() >= deadline:
                return False
            self._stop.wait(.1)

    def perform_step(self, control, step):
        if step.op != "invoke":
            return super().perform_step(control, step)
        if (step.target != {"control_type": "ListItem", "name": "资料", "parent_id": "1001"}
                or control.element_info.name != "资料" or self._location() != "root"):
            raise ScenarioIncomplete("压缩包浏览用例只允许打开本次生成的资料目录。")
        super().perform_step(control, step)
        if self._wait_inside(.6):
            self.evidence["method"] = "uia"
            return
        # A successful Invoke return does not establish that navigation took place.
        # Recheck the window and selection before using one native menu command.
        _file_open(self._checked_window(), self.pid, self._checked_window)
        if not self._wait_inside(step.timeout):
            raise ScenarioIncomplete("打开后未观察到预期的资料目录与四个文件。")
        self.evidence["method"] = "menu"


def selection_observation(items, read):
    rows = [(d["name"], read(c)) for d, c in items if d.get("control_type") == "ListItem"
            and d.get("parent_id") == "1001"]
    messages = [d["name"] for d, _ in items if d.get("control_type") == "Text" and d.get("parent_id") == "1004"
                and d.get("name")]
    if (len(rows) != len(INSIDE_ITEMS) or {name for name, _ in rows} != INSIDE_ITEMS
            or not all(s in ("已选中", "未选中") for _, s in rows) or not messages):
        return None
    selected = [name for name, state in rows if state == "已选中"]
    match = re.fullmatch(r"选定\s*(\d+)\s*/\s*(\d+)\s*个项目", messages[0])
    different = bool(match and (int(match[1]), int(match[2])) != (len(selected), len(rows)))
    return {"selected": selected, "status_bar": messages[0], "different": different}
