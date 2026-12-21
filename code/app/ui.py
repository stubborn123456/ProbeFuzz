"""ProbeFuzz desktop controller. Only the main thread touches Tk widgets."""
from __future__ import annotations

import json
import math
import os
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.campaign import Campaign
from app.discovery import parse_fixed_args, scan_directory, validate_entry
from app.gradebook_comparison import FIXED, NORMAL_CASE, ORIGINAL, PAIR_CASE
from app.gui_campaign import GuiCampaign, GuiConfig
from app.gui_scenarios import OP_LABELS, load_scenario
from app.models import CampaignConfig, Finding, TargetSpec
from app.presentation import KIND_LABELS, REPLAY_LABELS, TASK_LABELS, control_label, outcome, step_value, task_label
from app.replay import replay_finding
from app.scenario_editor import Snapshot
from app.storage import RunStorage
from app.sumatra_demo import ReaderSession, reader_entry
from app.ui_archive import ArchivePanel
from app.ui_notepad import NotepadPanel
from app.ui_comparison import ComparisonPanel
from app.ui_reports import ReportCenter
from app.ui_editor import CaseEditor
from app.ui_layout import WorkspaceView, label
from app.ui_theme import AMBER, BAD, BLUE, BOLD, GOOD, INK, MUTED, PALE, PAPER, TEXT, TINT, Theme
from app.windowing import secondary_work_area, workspace_geometry

CODE = Path(__file__).resolve().parent.parent
RUNS_ROOT = CODE / "data" / "runs"
STARTABLE_STATES = {"idle", "finished", "stopped", "failed"}
POLICIES = {"case": "执行用例", "observe": "仅观察", "allow": "指定控件"}


def load_seed_inputs(paths, max_bytes=4096, input_mode="stdin"):
    if len(paths) > 32:
        raise ValueError("最多允许选择 32 个种子文件")
    seeds = []
    for path in paths:
        with Path(path).open("rb") as stream:
            data = stream.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError(f"种子文件超过 {max_bytes} 字节: {Path(path).name}")
        text = data.decode("utf-8")
        if input_mode == "argv" and "\x00" in text:
            raise ValueError(f"argv 种子不能包含 NUL: {Path(path).name}")
        seeds.append(text)
    return seeds


class ProbeFuzzApp(WorkspaceView, tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ProbeFuzz  ·  Windows 应用测试平台")
        self.minsize(980, 655)
        self.geometry(workspace_geometry(self.winfo_screenwidth(), self.winfo_screenheight(), secondary_work_area()))
        self._theme = Theme(self)
        self._queue = queue.SimpleQueue()
        self._state = "idle"
        self._campaign = self._storage = self._scenario = None
        self._reader = None
        self._snapshot_dir = None
        self._scenario_path = self._editor = None
        self._comparison = None
        self._archive = None
        self._notepad = None
        self._reports = None
        self._snapshots = []
        self._candidates, self._seed_paths = [], []
        self._findings: list[Finding] = []
        self._replay_results = {}
        self._summary = {}
        self._inspect_only = self._replaying = self._closing = False
        self._started = None
        self._notice_text = ""
        self._steps_done, self._total = 0, 0
        self._mode_var = tk.StringVar(value="gui")
        self._policy = tk.StringVar(value="case")
        self._dir_var, self._entry_var = tk.StringVar(), tk.StringVar()
        self._target_key = None
        self._fixed_var, self._allowed_var = tk.StringVar(), tk.StringVar()
        self._gui_text_var = tk.StringVar(value="ProbeFuzz test")
        self._case_size = tk.StringVar(value="—")
        self._max_cases_var = tk.IntVar(value=20)
        self._timeout_var = tk.DoubleVar(value=15)
        self._seed_var = tk.IntVar(value=42)
        self._seed_files_var = tk.StringVar(value="使用默认种子")
        self._scenario_var = tk.StringVar()
        self._tab = tk.StringVar(value="steps")
        self._mode_seen = self._mode_var.get()
        self._policy_seen = self._policy.get()
        self._build_ui()
        self._dir_var.trace_add("write", self._reset_entries)
        self._entry_var.trace_add("write", self._entry_changed)
        self._previous_arguments = self._fixed_var.get()
        self._fixed_var.trace_add("write", self._arguments_changed)
        self._mode_var.trace_add("write", self._mode_changed)
        self._policy.trace_add("write", self._policy_changed)
        self._allowed_var.trace_add("write", self._update_buttons)
        self._tab.trace_add("write", self._show_tab)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._config_changed()
        self._pump_id = self.after(40, self._pump)

    @property
    def _busy(self):
        return (self._replaying or self._state not in STARTABLE_STATES
                or self._archive is not None and self._archive.running
                or self._notepad is not None and self._notepad.running
                or self._comparison is not None and self._comparison.running)

    def _post(self, fn):
        # The worker owns process I/O. Tk objects must not be touched after a window closes.
        return lambda *args: self._queue.put((fn, args))

    def _pump(self):
        try:
            for _ in range(300):
                try:
                    fn, args = self._queue.get_nowait()
                except queue.Empty:
                    break
                fn(*args)
            if self._started is not None:
                self._tick()
        finally:
            self._pump_id = self.after(40, self._pump)
        if self._closing and not self._busy:
            self.destroy()

    def destroy(self):
        if getattr(self, "_pump_id", None):
            self.after_cancel(self._pump_id)
            self._pump_id = None
        super().destroy()

    def _close(self):
        if self._editor is not None:
            self._editor.leave(close_app=True)
        elif self._replaying:
            self._notice_line("重放正在执行，请在结束后关闭窗口。")
        elif not self._busy:
            self.destroy()
        elif not self._closing and messagebox.askyesno("停止并关闭", "停止本次测试，保存已有记录并关闭平台？", parent=self):
            self._closing = True
            self._stop()

    def _show_tab(self, *_):
        self._pages[self._tab.get()].tkraise()

    def _notice_line(self, text, color=MUTED):
        self._notice_text = " ".join(str(text).splitlines())
        self._notice.configure(fg=color)
        self._refresh_notice()

    def _refresh_notice(self, *_):
        # A long path or diagnostic must never drive the window's requested width.
        width = max(300, self._notice.winfo_width() - 12)
        text = self._notice_text
        font = self._notice.cget("font")
        def measure(value):
            return int(self.tk.call("font", "measure", font, value))

        if measure(text) > width:
            lo, hi = 0, len(text)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if measure(text[:mid] + "…") <= width:
                    lo = mid
                else:
                    hi = mid - 1
            text = text[:lo] + "…"
        self._notice.configure(text=text)

    def _selected(self):
        i = self._entry_combo.current()
        if 0 <= i < len(self._candidates):
            return self._candidates[i]
        return None

    def _browse_dir(self):
        path = filedialog.askdirectory(title="选择待测目录", parent=self)
        if path:
            self._dir_var.set(path)
            self._scan()

    def _reset_entries(self, *_):
        self._candidates.clear()
        self._entry_combo.configure(values=())
        self._entry_var.set("")
        self._target_key = None
        self._clear_target_options()
        self._config_changed(target_changed=True)

    def _clear_target_options(self):
        self._reader = None
        self._scenario = None
        self._scenario_path = None
        self._scenario_var.set("")
        self._fixed_var.set("")
        self._allowed_var.set("")
        self._gui_text_var.set("ProbeFuzz test")
        self._seed_paths = []
        self._seed_files_var.set("使用默认种子")

    def _arguments_changed(self, *_):
        if self._previous_arguments == self._fixed_var.get():
            return
        self._previous_arguments = self._fixed_var.get()
        if self._snapshots:
            self._snapshots.clear()
            self._show_controls([])

    def _entry_changed(self, *_):
        entry = self._entry_var.get()
        if entry == self._target_key:
            return
        self._target_key = entry
        self._clear_target_options()
        self._config_changed(target_changed=True)

    def _mode_changed(self, *_):
        mode = self._mode_var.get()
        if mode == self._mode_seen:
            return
        self._mode_seen = mode
        self._clear_target_options()
        self._policy.set("case")
        self._max_cases_var.set(20 if mode == "gui" else 200)
        self._timeout_var.set(15 if mode == "gui" else 5)
        self._config_changed(target_changed=True)

    def _policy_changed(self, *_):
        if self._policy.get() == self._policy_seen:
            return
        self._policy_seen = self._policy.get()
        self._scenario = None
        self._scenario_path = None
        self._scenario_var.set("")
        self._allowed_var.set("")
        self._gui_text_var.set("ProbeFuzz test")
        self._config_changed()

    def _reset_config(self):
        if self._busy:
            return
        self._mode_var.set("gui")
        self._policy.set("case")
        self._max_cases_var.set(20)
        self._timeout_var.set(15)
        self._seed_var.set(42)
        self._dir_var.set("")

    def _scan(self):
        if self._busy:
            return
        self._reset_entries()
        value = self._dir_var.get().strip()
        if not value or not Path(value).is_dir():
            messagebox.showwarning("待测目录", "请先选择一个有效目录。", parent=self)
            return
        try:
            root = Path(value).resolve()
            self._candidates = scan_directory(root)
            entries = [str(f.relative_to(root)) for f, _ in self._candidates]
        except (OSError, ValueError) as exc:
            messagebox.showerror("扫描失败", str(exc), parent=self)
            return
        self._entry_combo.configure(values=entries)
        if not entries:
            self._notice_line("没有找到可用入口。支持 .exe、.py、.bat 和 .cmd。", AMBER)
            return
        self._notice_line(f"找到 {len(entries)} 个候选入口。请在左侧选择要运行的文件。")
        self._dir_entry.xview_moveto(1)

    def _samples(self):
        btn = self._sample_button
        if not self._busy:
            try:
                self._sample_menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height() + 4)
            finally:
                self._sample_menu.grab_release()

    def _load_demo(self, crash):
        folder = CODE.parent / "demo_target"
        file = CODE / "scenarios" / ("gradebook-empty-average.json" if crash else "gradebook.json")
        self._load_example(folder / "gradebook.py", "python", file)

    def _load_gradebook_version(self, fixed, normal=False):
        entry = CODE.parent / "demo_target" / (FIXED if fixed else ORIGINAL)
        self._load_example(entry, "python", CODE / "scenarios" / (NORMAL_CASE if normal else PAIR_CASE))

    def _open_reports(self):
        if (self._busy or self._editor is not None or self._reports is not None
                or self._comparison and self._comparison.winfo_manager()):
            return
        self._reports = ReportCenter(self, RUNS_ROOT)
        self._home.pack_forget()
        self._reports.pack(fill="both", expand=True)

    def _open_archive(self):
        if self._busy or self._editor is not None or self._reports is not None:
            return
        if self._archive is None:
            self._archive = ArchivePanel(self, CODE, RUNS_ROOT.parent)
        self._home.pack_forget()
        self._archive.pack(fill="both", expand=True)
        if not self._archive.directory.get():
            self._archive.choose()

    def _open_notepad(self):
        if self._busy or self._editor is not None or self._reports is not None:
            return
        if self._notepad is None:
            self._notepad = NotepadPanel(self, CODE, RUNS_ROOT.parent)
        self._home.pack_forget()
        self._notepad.pack(fill="both", expand=True)
        if not self._notepad.directory.get():
            self._notepad.choose()

    def _open_comparison(self):
        if self._busy or self._editor is not None or self._reports is not None:
            return
        if self._comparison is None:
            self._comparison = ComparisonPanel(self, CODE, RUNS_ROOT.parent / "comparisons")
        self._home.pack_forget()
        self._comparison.pack(fill="both", expand=True)

    def _load_validation(self, app, kind):
        if self._busy:
            return
        file = CODE / "scenarios" / f"verify-{app}-{kind}.json"
        if app == "student":
            if not self._load_student("validation", case_file=file):
                return
        else:
            self._load_example(CODE.parent / "demo_target" / ORIGINAL, "python", file)
        expected = "断言失败" if kind == "assertion" else "流程未完成"
        self._notice_line(f"演示用例刻意设置了反例，预计显示“{expected}”，不计入崩溃。", AMBER)

    def _load_student(self, key, *, case_file=None):
        if self._busy:
            return
        project = CODE.parent / "StudentManager"
        exe = project / "bin" / "StudentManager.exe"
        if not exe.is_file():
            messagebox.showinfo("需要先构建 StudentManager",
                                f"请先运行以下脚本生成独立应用，再选择此示例。\n\n{project / 'build.cmd'}",
                                parent=self)
            return
        filename = "editor-student.json" if key == "editor" else f"student-{key}.json"
        self._load_example(exe, "exe", case_file or CODE / "scenarios" / filename, "--demo")
        if self._scenario is not None:
            self._notice_line("StudentManager.exe　/　演示模式　/　每次使用相同的 12 名虚构学生，关闭时清空本次修改。")
            if key == "editor":
                self._open_editor()
            return True

    def _load_sumatra(self):
        if self._busy:
            return
        default = CODE.parent.parent / "probe-fuzz-lab" / "SumatraPDF-3.6.1-x64"
        selected = filedialog.askdirectory(parent=self, title="选择 SumatraPDF 便携版的解压目录",
                                           initialdir=str(default) if default.is_dir() else None)
        if not selected:
            return
        try:
            entry = reader_entry(Path(selected))
            session = ReaderSession.new(entry, RUNS_ROOT.parent / "reader")
        except (OSError, ValueError) as exc:
            messagebox.showerror("无法载入 SumatraPDF", str(exc), parent=self)
            return
        self._load_example(entry, "exe", CODE / "scenarios" / "sumatra-navigation.json", session.command_line)
        if self._scenario is not None:
            self._reader = session
            screen = "副屏" if session.area else "单屏"
            self._notice_line(f"SumatraPDF　/　{screen}　/　独立配置和两页 PDF 副本。检查页码与缩放比例，共 7 项断言。")

    def _load_example(self, entry, kind, file, fixed=""):
        if self._busy:
            return
        self._reset_config()
        self._dir_var.set(str(entry.parent))
        self._scan()
        try:
            self._entry_combo.current(self._candidates.index((entry, kind)))
        except ValueError:
            messagebox.showerror("无法载入示例", f"未找到示例入口 {entry.name}。", parent=self)
            return
        self._fixed_var.set(fixed)
        self._load_case(file)

    def _browse_scenario(self):
        folder = CODE / "data" / "scenarios"
        path = filedialog.askopenfilename(title="打开图形用例", filetypes=[("JSON", "*.json")], parent=self,
                                          initialdir=folder if folder.is_dir() else CODE / "scenarios")
        if path:
            self._load_case(Path(path))

    def _load_case(self, path):
        try:
            case = load_scenario(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("用例无法读取", str(exc), parent=self)
            return
        self._mode_var.set("gui")
        self._policy.set("case")
        self._scenario = case
        self._scenario_path = path
        self._scenario_var.set(path.name)
        self._config_changed()

    def _clear_scenario(self):
        self._scenario = None
        self._scenario_path = None
        self._scenario_var.set("")
        self._config_changed()

    def _open_editor(self, *, control_index=None, step_index=None):
        chosen = self._selected()
        if (self._busy or self._editor is not None or self._reports is not None or self._mode_var.get() != "gui"
                or self._comparison and self._comparison.winfo_manager()):
            return
        if not chosen or chosen[1] not in ("exe", "python"):
            self._notice_line("请先选择图形程序入口，或载入示例。", AMBER)
            return
        self._editor = CaseEditor(self, chosen[0].name, self._scenario, self._scenario_path,
                                  self._snapshots, CODE / "data" / "scenarios", control_index, step_index)
        self._home.pack_forget()
        self._editor.pack(fill="both", expand=True)

    def _pick_snapshot(self, event=None):
        selection = self._controls.selection()
        if event and event.num == 1:
            item = self._controls.identify_row(event.y)
            selection = [item] if item else []
        if selection and self._snapshots:
            self._open_editor(control_index=self._controls.index(selection[0]))

    def _edit_step(self, event):
        row = self._steps.identify_row(event.y)
        if row and self._scenario:
            self._open_editor(step_index=self._steps.index(row))

    def _leave_editor(self, path=None):
        self._editor.destroy()
        self._editor = None
        self._home.pack(fill="both", expand=True)
        if path is not None:
            self._load_case(path)
            if self._scenario_path == path:
                self._notice_line(f"已载入 {path.name}　·　共 {len(self._scenario.steps)} 步，可开始测试。", GOOD)
        self._update_buttons()

    def _browse_seeds(self):
        paths = filedialog.askopenfilenames(title="选择 UTF-8 文本文件", parent=self)
        if not paths:
            return
        if len(paths) > 32:
            messagebox.showerror("文件数超出限制", "最多 32 个文件。", parent=self)
            return
        self._seed_paths = list(paths)
        self._seed_files_var.set(f"{len(paths)} 个文件 · {Path(paths[0]).name[:24]}")
        self._config_changed()

    def _clear_seeds(self):
        self._seed_paths = []
        self._seed_files_var.set("使用默认种子")
        self._config_changed()

    def _advanced(self):
        if self._busy:
            return
        dialog = tk.Toplevel(self, background=PAPER)
        dialog.title("更多运行参数")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.geometry(f"+{self.winfo_rootx()+75}+{self.winfo_rooty()+115}")
        pane = ttk.Frame(dialog, padding=20)
        pane.pack()
        fixed, seed = tk.StringVar(value=self._fixed_var.get()), tk.StringVar(value=self._seed_var.get())
        for text, var in (("固定参数（含空格的路径请用双引号）", fixed), ("随机种子", seed)):
            label(pane, text, font=BOLD).pack(anchor="w", pady=(0, 4))
            ttk.Entry(pane, textvariable=var, font=TEXT, width=41).pack(fill="x", pady=(0, 12))

        def save():
            try:
                value = int(seed.get())
            except ValueError:
                messagebox.showerror("随机种子", "请输入整数。", parent=dialog)
                return
            self._fixed_var.set(fixed.get().strip())
            self._seed_var.set(value)
            dialog.destroy()
            self._config_changed()
        self._button(pane, "保存参数", save, "Primary").pack(side="right", padx=(10, 0))
        self._button(pane, "取消", dialog.destroy).pack(side="right")
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.grab_set()

    def _set_enabled(self, button, enabled):
        button.state(["!disabled" if enabled else "disabled"])

    def _update_buttons(self, *_):
        idle = not self._busy
        chosen = self._selected()
        gui = self._mode_var.get() == "gui"
        valid = chosen and (not gui or chosen[1] in ("exe", "python"))
        policy = self._policy.get()
        can_run = (not gui or policy == "observe" or (policy == "case" and self._scenario)
                   or (policy == "allow" and self._allowed_var.get().strip(" ,，\t")))
        self._set_enabled(self._btn_start, idle and valid and can_run)
        self._set_enabled(self._btn_inspect, idle and valid and gui)
        self._set_enabled(self._edit_button, idle and valid and gui)
        self._set_enabled(self._case_edit, idle and valid and gui)
        self._set_enabled(self._pick_button, idle and valid and gui and self._controls.selection())
        self._set_enabled(self._case_button, idle and valid)
        self._set_enabled(self._case_clear, idle and self._scenario is not None)
        self._set_enabled(self._seed_clear, idle and self._seed_paths)
        self._set_enabled(self._sample_button, idle)
        self._set_enabled(self._compare_button, idle)
        self._set_enabled(self._reports_button, idle)
        self._set_enabled(self._btn_open_dir, self._storage is not None)
        self._set_enabled(self._btn_summary, idle and self._storage and
                          (self._storage.run_dir / "summary.html").is_file())
        self._set_enabled(self._btn_stop, self._state in ("preparing", "running", "confirming", "minimizing"))
        finding = bool(self._tree.selection() and self._storage)
        self._set_enabled(self._btn_detail, idle and finding)
        self._set_enabled(self._btn_replay, idle and finding)
        if self._busy and not self._replaying:
            self._btn_start.grid_remove()
            self._btn_inspect.grid_remove()
            self._btn_stop.grid()
        else:
            self._btn_stop.grid_remove()
            self._btn_start.grid()
            if gui:
                self._btn_inspect.grid()
            else:
                self._btn_inspect.grid_remove()

    def _lock_config(self, lock):
        def visit(widget):
            for child in widget.winfo_children():
                if isinstance(child, (ttk.Entry, ttk.Button, ttk.Radiobutton)):
                    self._set_enabled(child, not lock)
                visit(child)
        visit(self._config)
        self._update_buttons()

    def _config_changed(self, *, target_changed=False):
        if self._busy:
            return
        gui = self._mode_var.get() == "gui"
        case = gui and self._policy.get() == "case"
        for panel in (self._gui_fields, self._cli_fields, self._case_fields, self._observe_fields, self._allow_fields):
            panel.pack_forget()
        if gui:
            self._gui_fields.pack(before=self._parameters, fill="x")
            panel = {"case": self._case_fields, "observe": self._observe_fields, "allow": self._allow_fields}
            panel[self._policy.get()].pack(fill="x")
        else:
            self._cli_fields.pack(before=self._parameters, fill="x")
        self._advanced_btn.configure(text="更多参数  ·  已设置" if self._fixed_var.get() or self._seed_var.get() != 42
                                     else "更多参数…")
        self._limit_label.configure(text=("用例步数" if case else "最大步骤") if gui else "最大用例数")
        self._limit_entry.configure(textvariable=self._case_size if case else self._max_cases_var,
                                    state="readonly" if case else "normal")
        self._timeout_label.configure(text="启动超时（秒）" if gui else "单次超时（秒）")
        self._case_size.set(str(len(self._scenario.steps)) if self._scenario else "—")
        name = self._scenario_var.get()
        display = Path(name).stem if name else ""
        if int(self.tk.call("font", "measure", TEXT, display)) > 127:
            display = display[:5] + "…" + display[-3:]
        self._case_button.configure(text="  " + (display or "打开用例…"))
        self._case_edit.configure(text="  " + ("编辑用例" if self._scenario else "新建用例"))
        self._case_hint.configure(text="双击右侧步骤可修改，也可打开其他文件。" if self._scenario
                                  else "从控件创建步骤，或打开已有用例。")
        if target_changed:
            self._snapshots.clear()
            self._show_controls([])
        self._storage = self._campaign = None
        self._state = "idle"
        self._clear_result()
        self._preview()
        self._tab.set("steps")
        self._state_label.configure(text="尚未开始", bg=PALE, fg=MUTED)
        chosen = self._selected()
        if not chosen:
            self._notice_line("浏览待测目录并选择程序入口，或载入自带示例。")
        elif gui and chosen[1] == "batch":
            self._notice_line("图形模式只支持 .py 和 .exe 文件，请更换入口或模式。", AMBER)
        elif case and not self._scenario:
            self._notice_line("点击“新建用例”选择控件和操作，或打开已有用例。")
        else:
            self._notice_line(f"待测程序　{chosen[0].name}　 / 　{self._method()}　 / 　开始前请核对配置。")
        self._update_buttons()

    def _method(self):
        mode = self._mode_var.get()
        if mode == "gui":
            return POLICIES[self._policy.get()]
        return "标准输入 stdin" if mode == "stdin" else "命令行参数 argv"

    def _preview(self):
        self._steps.delete(*self._steps.get_children())
        if self._scenario:
            self._steps_empty.grid_remove()
            self._steps_title.configure(text=self._scenario.name)
            for i, step in enumerate(self._scenario.steps, 1):
                self._steps.insert("", "end", iid=str(i), tags=("even" if i % 2 == 0 else "odd",),
                                   values=(f"  {i:02d}", OP_LABELS[step.op], control_label(step.target),
                                           step_value(step), "等待执行"))
        else:
            self._steps_empty.grid()
            self._steps_empty.tkraise()
            if not self._selected():
                caption = "选择待测程序"
                hint = "在左侧配置测试，或从下方预览用例。右上角可载入更多示例。"
            elif self._mode_var.get() != "gui":
                caption = self._method()
                hint = "执行进度和输入记录将显示在实时日志中。"
            else:
                caption, hint = {
                    "case": ("创建测试步骤", "点击左侧“新建用例”，采集控件并设置操作或断言。"),
                    "observe": ("仅观察目标窗口", "不会点击或输入。运行事件会显示在实时日志中。"),
                    "allow": ("指定控件操作", "仅在允许列表中选择按钮和输入框，动作记录可在日志查看。"),
                }[self._policy.get()]
            self._welcome_title.configure(text=caption)
            self._welcome_hint.configure(text=hint)
            if self._selected():
                self._demo_box.grid_remove()
            else:
                self._demo_box.grid()

    def _clear_result(self):
        self._findings.clear()
        self._replay_results.clear()
        self._summary = {}
        self._tree.delete(*self._tree.get_children())
        self._tabs["bugs"].configure(text="问题列表  0")
        self._bug_note.configure(text="暂无问题记录")
        self._trace.grid_remove()
        self._log_text.configure(state="normal")
        self._log_text.delete("1.0", "end")
        self._log_text.configure(state="disabled")
        self._timer.configure(text="  00:00")
        self._progress.configure(bg=BLUE)
        self._on_progress(0, len(self._scenario.steps) if self._scenario else 0)
        self._stat("result", "待执行", MUTED)
        self._stat("findings", "0")
        self._stat("replay", "未重放", MUTED)

    def _start(self, *, inspect_only=False, editor=None, prefix=None):
        chosen = self._selected()
        if (self._busy or not chosen or editor is not self._editor or self._reports is not None
                or self._comparison and self._comparison.winfo_manager()):
            return
        entry, kind = chosen
        folder = Path(self._dir_var.get().strip())
        mode = self._mode_var.get()
        gui = mode == "gui"
        if (inspect_only and not gui) or (gui and kind not in ("python", "exe")):
            return
        if not entry.is_file() or not validate_entry(folder, entry):
            messagebox.showerror("无法启动", "入口不存在或已离开所选目录，请重新扫描。", parent=self)
            return
        scenario = None
        reader = self._reader
        try:
            if reader is not None:
                if entry != reader.entry or not gui or self._fixed_var.get() != reader.command_line:
                    raise ValueError("阅读器示例需要独立配置和文档副本，请重新载入示例，或重新选择目录进行自定义测试。")
                if reader.folder.exists():
                    fresh = ReaderSession.new(entry, RUNS_ROOT.parent / "reader")
                    if fresh.area != reader.area:
                        raise ValueError("显示器工作区已变化，请重新载入 SumatraPDF 示例。")
                    self._reader = reader = fresh
                    # Only the per-launch paths changed. Keep the previous inspection for the editor.
                    self._previous_arguments = reader.command_line
                    self._fixed_var.set(reader.command_line)
            target = TargetSpec(folder, entry, kind, mode, parse_fixed_args(self._fixed_var.get()))
            timeout = self._timeout_var.get()
            if not math.isfinite(timeout) or timeout <= 0:
                raise ValueError("超时应为大于零的有限秒数。")
            seed = self._seed_var.get()
            if gui:
                names, text = [], ""
                if inspect_only:
                    steps = 1
                elif editor is not None:
                    scenario = prefix
                    steps = len(scenario.steps)
                elif self._policy.get() == "case":
                    scenario = self._scenario
                    if not scenario:
                        raise ValueError("请选择用例文件。")
                    steps = len(scenario.steps)
                else:
                    steps = self._max_cases_var.get()
                    if self._policy.get() == "allow":
                        names = [x.strip() for x in self._allowed_var.get().replace("，", ",").split(",") if x.strip()]
                        if not names:
                            raise ValueError("请输入允许控件的精确名称。")
                        text = self._gui_text_var.get()
                config = GuiConfig(max_steps=steps, startup_timeout=timeout, random_seed=seed,
                                   allowed_names=names, input_text=text, close_window=reader is not None)
            else:
                steps = self._max_cases_var.get()
                if steps <= 0:
                    raise ValueError("最大用例数应为正整数。")
                config = CampaignConfig(max_cases=steps, timeout_seconds=timeout, random_seed=seed,
                                        seed_inputs=load_seed_inputs(self._seed_paths, input_mode=mode))
        except (tk.TclError, OSError, ValueError, AssertionError, OverflowError) as exc:
            messagebox.showerror("运行参数无效", str(exc) or "检查次数和超时，均须大于零。", parent=self)
            return

        task = "检查控件" if inspect_only else self._method()
        if gui:
            if editor is not None and scenario:
                task = "试跑并采集"
                action = (f"将从头执行「{scenario.name}」的前 {steps} 步，可能修改数据。"
                          "\n全部通过后采集当前窗口的控件。")
            elif scenario:
                action = f"将执行 {steps} 步用例「{scenario.name}」，可能修改数据。"
            elif config.allowed_names:
                action = "允许操作以下名称的控件，可能修改数据。\n" + "、".join(config.allowed_names)
            else:
                action = "仅检查可见控件，不会自动点击或输入。"
            if reader is not None:
                display = "副屏" if reader.area else "当前屏幕（未识别到副屏）"
                action += f"\n将在{display}打开课程 PDF 副本，每次使用新的阅读器配置。"
            if not messagebox.askyesno(
                    f"确认{task}", f"{entry}\n固定参数　{self._fixed_var.get() or '无'}\n\n{action}\n\n"
                    "将在当前会话启动目标，保存控件信息并在结束时关闭本次启动的进程。是否继续？", parent=self):
                return
        try:
            if reader is not None:
                reader.prepare()
            storage = RunStorage(RUNS_ROOT)
        except (OSError, ValueError) as exc:
            messagebox.showerror("无法创建运行目录", str(exc), parent=self)
            return
        if editor is not None:
            editor.start_trial(target, config, storage, scenario)
            return
        self._storage = storage
        self._inspect_only = inspect_only
        self._clear_result()
        self._preview()
        if inspect_only:
            self._snapshots.clear()
            self._show_controls([])
            self._control_note.configure(text="正在检查目标窗口…")
        self._tab.set("controls" if inspect_only else "steps" if scenario else "log")
        self._on_progress(0, steps)
        self._notice_line(f"{entry.name}　 / 　{task}　 / 　正在启动目标程序…", BLUE)
        self._log(f"{task} · {entry}", "info")
        worker = GuiCampaign if gui else Campaign
        params = dict(scenario=scenario, inspect_only=inspect_only, on_controls=self._post(self._on_inspection),
                      on_event=self._post(self._on_event)) if gui else {}
        self._campaign = worker(target=target, config=config, storage=storage, on_log=self._post(self._log),
                                on_finding=self._post(self._on_finding), on_state=self._post(self._set_state),
                                on_progress=self._post(self._on_progress), **params)
        self._started = time.monotonic()
        self._set_state("preparing")
        self._lock_config(True)
        self._campaign.start()

    def _stop(self):
        if self._notepad is not None and self._notepad.running:
            self._notepad.stop()
            return
        if self._archive is not None and self._archive.running:
            self._archive.stop()
            return
        if self._comparison is not None and self._comparison.running:
            self._comparison.stop()
            return
        if self._campaign and self._busy and not self._replaying and self._state != "stopping":
            self._set_state("stopping")
            self._campaign.stop()

    def _tick(self):
        elapsed = int(time.monotonic() - self._started)
        self._timer.configure(text=f"  {elapsed // 60:02d}:{elapsed % 60:02d}")

    def _stat(self, key, value, color=INK):
        self._stats[key].configure(text=value, fg=color)

    def _on_progress(self, current, total):
        self._steps_done, self._total = current, total
        if current and total:
            self._progress.place(relwidth=min(1, current / total), relheight=1)
        else:
            self._progress.place_forget()
        self._stat("progress", f"{current} / {total}" if total else "—", BLUE if total else MUTED)

    def _step_status(self, step, text, tag):
        key = str(step)
        if self._steps.exists(key):
            self._steps.set(key, "status", text)
            self._steps.item(key, tags=(tag,))
            self._steps.see(key)
            bounds = self._steps.bbox(key)
            if bounds and bounds[1] + bounds[3] > self._steps.winfo_height():
                self._steps.yview_scroll(1, "units")

    def _on_event(self, event):
        kind = event["kind"]
        if kind == "scenario_step_started":
            step = event["step"]
            op = event["specification"]["op"]
            self._step_status(step, "执行中", "active")
            self._notice_line(f"第 {step} 步　{OP_LABELS[op]}　·　{control_label(event['specification']['target'])}", BLUE)
        elif kind == "scenario_step_ended":
            result = event["status"]
            if result in ("passed", "performed"):
                info = event.get("control", {})
                if info.get("name") and info.get("control_type") in ("Button", "ComboBox", "Edit"):
                    self._steps.set(str(event["step"]), "control", control_label(info))
                self._step_status(event["step"], "通过" if result == "passed" else "已执行", "ok")
            else:
                self._step_status(event["step"], "未完成", "error")
        elif kind == "option_ready":
            self._log(f"步骤 {event['step']} · 选项已可用　{event['control']['name']}", "good")
        elif kind == "state":
            self._notice_line(f"第 {event['step']} 步　·　可见按钮和输入框 {len(event['controls'])} 项")
            self._log(f"观察窗口 · 步骤 {event['step']}，可见按钮和输入框 {len(event['controls'])} 项")

    def _set_state(self, state):
        if self._started is None and state not in STARTABLE_STATES:
            return  # Ignore a stop notification queued after the terminal callback.
        if self._state == "stopping" and state not in STARTABLE_STATES:
            state = "stopping"
        self._state = state
        if state not in STARTABLE_STATES:
            self._state_label.configure(text=TASK_LABELS[state], bg=TINT, fg=BLUE)
            self._stat("result", "进行中" if state != "stopping" else "停止中", BLUE)
            self._update_buttons()
            return
        if self._started is not None:
            self._tick()
        self._started = None
        try:
            summary = json.loads((self._storage.run_dir / "summary.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            summary = {"status": "failed", "error": f"无法读取结果文件。{exc}"}
        self._summary = summary
        self._refresh_bug_table()
        result = outcome(summary)
        status = summary.get("scenario_status")
        color = GOOD
        if self._findings or status == "assertion_failed":
            color = BAD
        elif state != "finished" or summary["status"] == "failed":
            color = AMBER
        self._progress.configure(bg=color)
        self._state_label.configure(text=task_label({**summary, "status": state}), fg=color, bg={
            GOOD: "#E3F7EF", BAD: "#FFECEF", AMBER: "#FFF5DC"}[color])
        self._stat("result", result, color)
        self._on_progress(summary.get("completed_steps", summary.get("total_cases", self._steps_done)), self._total)
        if self._inspect_only and not self._findings:
            if state == "finished":
                text = f"已采集 {len(self._controls.get_children())} 个可见控件。双击控件可创建用例步骤。"
            else:
                text = summary.get("error") or "检查已停止"
                self._control_note.configure(text="控件检查未完成，请查看实时日志。")
        elif self._findings:
            finding = self._findings[0]
            step = summary.get("last_action_step")
            text = (f"第 {step} 步后 · " if step else "") + self._brief(finding) + "　·　可查看详情或重放。"
            if status == "crashed":
                self._step_status(step, "异常退出", "error")
            self._tab.set("bugs")
        elif state == "stopped":
            text = "测试已停止，已保存本次运行记录。"
        elif status == "assertion_failed":
            self._step_status(summary.get("current_step"), "断言失败", "error")
            text = summary.get("error")
        else:
            text = summary.get("error") or "本次运行结束。点击“查看报告”核对操作记录和结果。"
        self._notice_line(text, color)
        self._log(f"{result} · {text}", "good" if color == GOOD else "error")
        self._lock_config(False)
        self._select_finding()

    def _on_inspection(self, controls):
        # Subsequent runs own a different directory even when the target stays the same.
        self._snapshots[:] = [Snapshot((), controls, self._storage.run_dir)]
        self._show_controls(controls, directory=self._storage.run_dir)

    def _show_controls(self, controls, *, directory=None):
        self._snapshot_dir = directory
        self._set_enabled(self._btn_snapshot, directory is not None)
        self._controls.delete(*self._controls.get_children())
        for i, control in enumerate(controls):
            actions = "、".join(OP_LABELS[op] for op in control.get("operations", [])) or "—"
            self._controls.insert("", "end", values=(
                control["window_name"], control["name"] or "—", control["control_type"],
                control["automation_id"] or "—", control["parent_id"] or "—", actions),
                tags=("even" if i % 2 else "odd",))
        self._tabs["controls"].configure(text=f"控件快照  {len(controls)}" if controls else "控件快照")
        self._control_note.configure(text=f"最近一次检查  ·  {len(controls)} 个控件  ·  gui_controls.json"
                                    if directory else "选择图形程序后，点击左下方的“检查控件”。")

    @staticmethod
    def _brief(finding):
        if finding.kind == "unhandled_exception":
            return finding.title.removeprefix("Unhandled Exception: ")
        return finding.title

    def _on_finding(self, finding: Finding):
        self._findings = [f for f in self._findings if f.finding_id != finding.finding_id]
        self._findings.append(finding)
        self._stat("findings", str(len(self._findings)), BAD)
        self._tabs["bugs"].configure(text=f"问题列表  {len(self._findings)}")
        self._refresh_bug_table()

    def _refresh_bug_table(self):
        prev = self._tree.selection()
        for f in self._findings:
            latest = self._replay_results.get(f.finding_id)
            status = REPLAY_LABELS.get(latest, "自动确认" if f.is_confirmed else "待验证")
            step = self._summary.get("last_action_step")
            position = f"第 {step} 步" if step else f"用例 {f.first_case_id}"
            if isinstance(self._campaign, GuiCampaign) and not step:
                position = "进程退出"
            values = (f.finding_id.removeprefix("finding-"), KIND_LABELS.get(f.kind, f.kind),
                      self._brief(f), position, status)
            if self._tree.exists(f.finding_id):
                self._tree.item(f.finding_id, values=values)
            else:
                self._tree.insert("", "end", iid=f.finding_id, values=values)
        if self._findings and not prev:
            self._tree.selection_set(self._findings[0].finding_id)

    def _size_trace(self, event):
        lines = max(2, min(8, (event.height - 150) // 35))
        if self._trace.cget("height") != lines:
            self._trace.configure(height=lines)
            self._trace.see("end-1c")

    def _select_finding(self, *_):
        self._update_buttons()
        selected = self._tree.selection()
        if selected:
            finding = next((f for f in self._findings if f.finding_id == selected[0]), None)
            if finding:
                first = finding.first_result
                self._bug_note.configure(text=f"首次异常　 / 　退出码 {first.return_code}　 / 　耗时 {first.duration_ms} ms")
                lines = (first.stderr.strip() or finding.title).splitlines()
                self._trace.grid()
                self._trace.configure(state="normal")
                self._trace.delete("1.0", "end")
                if len(lines) > 1:
                    self._trace.insert("end", "\n".join(lines[-40:-1]) + "\n")
                self._trace.insert("end", lines[-1], "exception")
                self._trace.configure(state="disabled")
                self._trace.see("end-1c")

    def _replay_selected(self):
        selected = self._tree.selection()
        if self._busy or not self._storage or not selected:
            return
        if isinstance(self._campaign, GuiCampaign) and not messagebox.askyesno(
                "确认图形重放", f"重新启动 {self._campaign.target.entry_path.name} 并重放已记录的步骤？"
                "\n操作可能修改数据，结束时关闭本次启动的程序。", parent=self):
            return
        key = selected[0]
        directory = self._storage.get_finding_dir(key)
        self._replaying = True
        self._lock_config(True)
        self._stat("replay", "重放中", BLUE)
        self._tree.set(key, "replay", "重放中")
        self._notice_line("正在独立重放选中问题，原任务的运行结果将保留。", BLUE)
        self._log(f"开始重放 {key}", "info")

        def run():
            try:
                result = replay_finding(directory)
            except Exception as exc:
                result = {"status": "Replay failed", "message": str(exc)}
            self._post(self._on_replayed)(key, result)
        threading.Thread(target=run, daemon=True).start()

    def _on_replayed(self, key, result):
        self._replaying = False
        status = result["status"]
        self._replay_results[key] = status
        self._summary.setdefault("replays", {})[key] = status
        if result.get("replay_info"):
            self._summary.setdefault("replay_runs", {})[key] = result["replay_info"]
        else:
            self._summary.get("replay_runs", {}).pop(key, None)
        caption = REPLAY_LABELS[status]
        self._stat("replay", caption, GOOD if status == "Reproduced" else AMBER)
        self._refresh_bug_table()
        self._lock_config(False)
        short = result["message"].split("；重放目录")[0]
        self._notice_line(f"问题 {key.removeprefix('finding-')}  ·  {caption}　{short}",
                          GOOD if status == "Reproduced" else AMBER)
        self._log(f"{key} · {caption} · {result['message']}", "good" if status == "Reproduced" else "error")
        if result.get("warning"):
            self._notice_line(f"{caption} · {result['warning']}", AMBER)
            self._log(result["warning"], "error")

    def _log(self, msg, tag=""):
        box = self._log_text
        box.configure(state="normal")
        box.insert("end", time.strftime("%H:%M:%S  "), "time")
        box.insert("end", msg + "\n", tag)
        if int(box.index("end-1c").split(".")[0]) > 2500:
            box.delete("1.0", "501.0")
        box.see("end")
        box.configure(state="disabled")

    def _copy_log(self):
        text = self._log_text.get("1.0", "end-1c")
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
            self._notice_line("已复制当前日志。分享前请检查输入文本和本地路径。")

    def _open_path(self, path):
        try:
            if not path.exists():
                raise FileNotFoundError(f"记录尚未生成或文件已移动。\n{path}")
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror("无法打开", str(exc), parent=self)

    def _open_run_dir(self):
        if self._storage:
            self._open_path(self._storage.run_dir)

    def _open_snapshot_dir(self):
        if self._snapshot_dir:
            self._open_path(self._snapshot_dir)

    def _open_summary(self):
        if self._storage and not self._busy:
            self._open_path(self._storage.run_dir / "summary.html")

    def _open_report(self, event=None):
        if self._storage and not self._busy:
            selected = self._tree.selection()
            item = self._tree.identify_row(event.y) if event else selected[0] if selected else None
            if item:
                self._open_path(self._storage.run_dir / "findings" / item / "report.html")
