"""Small offline gradebook with native Windows controls for GUI testing."""
from __future__ import annotations

import win32api
import win32con as wc
import win32event as we
import win32gui as wg
import win32process


class Gradebook:
    def __init__(self):
        self.grades: list[int] = []
        self.visible: list[tuple[int, int]] = []
        self.average_requested = False
        self.instance = win32api.GetModuleHandle(None)
        window_class = wg.WNDCLASS()
        window_class.hInstance = self.instance
        window_class.hCursor = wg.LoadCursor(None, wc.IDC_ARROW)
        window_class.hbrBackground = wc.COLOR_WINDOW + 1
        window_class.lpszClassName = "ProbeFuzzGradebookWindow"
        window_class.lpfnWndProc = self.window_proc
        wg.RegisterClass(window_class)
        startup = win32process.GetStartupInfo()
        background = startup.dwFlags & wc.STARTF_USESHOWWINDOW and startup.wShowWindow == wc.SW_SHOWNOACTIVATE
        x, y = 120, 130
        for monitor, _, _ in win32api.EnumDisplayMonitors():
            screen = win32api.GetMonitorInfo(monitor)
            if not screen["Flags"] & 1:
                left, top, right, bottom = screen["Work"]
                x, y = (left + right - 510) // 2, (top + bottom - 378) // 2
                break
        self.window = wg.CreateWindowEx(wc.WS_EX_NOACTIVATE if background else 0,
                                        window_class.lpszClassName, "Gradebook",
                                        wc.WS_OVERLAPPEDWINDOW, x, y, 510, 378, 0, 0, self.instance, None)
        self.control("STATIC", "Grade (0–100)", 100, (16, 20, 110, 22))
        self.edit = self.control("EDIT", "", 101, (135, 17, 75, 26), wc.WS_BORDER | wc.WS_TABSTOP)
        self.control("BUTTON", "Add grade", 102, (224, 17, 110, 26), wc.WS_TABSTOP)

        self.control("STATIC", "Filter", 103, (16, 61, 110, 22))
        self.filter = self.control("COMBOBOX", "", 104, (135, 57, 130, 150),
                                   wc.CBS_DROPDOWNLIST | wc.WS_TABSTOP | wc.WS_VSCROLL)
        for value in ("All grades", "Passing grades"):
            wg.SendMessage(self.filter, wc.CB_ADDSTRING, 0, value)
        wg.SendMessage(self.filter, wc.CB_SETCURSEL, 0, 0)

        self.listbox = self.control("LISTBOX", "", 105, (16, 96, 460, 136),
                                    wc.WS_BORDER | wc.WS_VSCROLL | wc.LBS_NOTIFY | wc.WS_TABSTOP)
        self.control("BUTTON", "View selection", 106, (16, 245, 137, 28), wc.WS_TABSTOP)
        self.control("BUTTON", "Apply filter", 107, (168, 245, 112, 28), wc.WS_TABSTOP)
        self.control("BUTTON", "Calculate average", 109, (295, 245, 145, 28), wc.WS_TABSTOP)
        self.result = self.control("STATIC", "No grades yet", 108, (16, 286, 460, 24))

    def control(self, cls, label, ident, geometry, style=0):
        return wg.CreateWindow(cls, label, wc.WS_CHILD | wc.WS_VISIBLE | style, *geometry,
                               self.window, ident, self.instance, None)

    def refresh_list(self):
        passing_only = wg.SendMessage(self.filter, wc.CB_GETCURSEL, 0, 0) == 1
        self.visible = [(index, grade) for index, grade in enumerate(self.grades, 1)
                        if not passing_only or grade >= 60]
        wg.SendMessage(self.listbox, wc.LB_RESETCONTENT, 0, 0)
        for index, grade in self.visible:
            wg.SendMessage(self.listbox, wc.LB_ADDSTRING, 0, f"Record {index}: {grade}")
        if self.visible:
            average = sum(grade for _, grade in self.visible) / len(self.visible)
            status = f"Count: {len(self.visible)} | Average: {average:.1f}"
        else:
            status = "No grades match"
        wg.SetWindowText(self.result, status)

    def add_grade(self):
        try:
            grade = int(wg.GetWindowText(self.edit).strip())
        except ValueError:
            grade = -1
        if not 0 <= grade <= 100:
            wg.SetWindowText(self.result, "Enter a whole number from 0 to 100")
            return
        self.grades.append(grade)
        wg.SetWindowText(self.edit, "")
        self.refresh_list()

    def window_proc(self, hwnd, message, wparam, lparam):
        if message == wc.WM_COMMAND and win32api.HIWORD(wparam) == wc.BN_CLICKED:
            command = win32api.LOWORD(wparam)
            if command == 102:
                self.add_grade()
            elif command == 106:
                selected = wg.SendMessage(self.listbox, wc.LB_GETCURSEL, 0, 0)
                status = f"Selected grade: {self.visible[selected][1]}" if selected >= 0 else "Select a grade first"
                wg.SetWindowText(self.result, status)
            elif command == 107:
                self.refresh_list()
            elif command == 109:
                self.average_requested = True
        if message == wc.WM_DESTROY:
            wg.PostQuitMessage(0)
            return 0
        return wg.DefWindowProc(hwnd, message, wparam, lparam)

    def run(self):
        wg.ShowWindow(self.window, wc.SW_SHOW)
        wg.UpdateWindow(self.window)
        while True:
            we.MsgWaitForMultipleObjects((), False, we.INFINITE, wc.QS_ALLINPUT)
            if wg.PumpWaitingMessages():
                return
            if self.average_requested:
                self.average_requested = False
                self.calculate_average()

    def calculate_average(self):
        # Intentionally retained teaching defect: the filtered list may be empty.
        # The message loop executes this ordinary command in Python so exceptions propagate.
        average = sum(grade for _, grade in self.visible) / len(self.visible)
        wg.SetWindowText(self.result, f"Average: {average:.1f}")


if __name__ == "__main__":
    Gradebook().run()
