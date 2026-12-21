"""Run the 7-Zip compatibility experiment in the main ProbeFuzz window."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.archive_check import ArchiveExperiment, RESULT, STAGES, check_directory
from app.ui_layout import label
from app.ui_theme import AMBER, BAD, BLUE, BODY, BOLD, FONT, GOOD, INK, MUTED, NAVY, PAPER, SMALL
from app.windowing import secondary_work_area


class ArchivePanel(ttk.Frame):
    def __init__(self, app, code, data_root):
        super().__init__(app, style="Body.TFrame")
        self.app, self.data_root = app, data_root
        self.job = None
        self.running = False
        self.directory = tk.StringVar()
        self.mode = tk.StringVar(value="full")
        self.default = code.parent.parent / "probe-fuzz-lab" / "7-Zip-26.06-x64"
        if not self.default.is_dir():
            self.default = Path("C:/Program Files/7-Zip")
        self.latest = max((data_root / "archives").glob("archive-*/index.html"), default=None,
                          key=lambda path: path.stat().st_mtime)
        self.phases = {}
        self.metrics = {}
        self._header()
        self._footer()
        self._build_options()
        self._body()
        self._clear()
        self._toggle()

    def _header(self):
        bar = ttk.Frame(self, style="Header.TFrame", padding=(18, 12))
        bar.pack(fill="x")
        button = self.app._button
        self.back_btn = button(bar, "返回测试", self.leave, "Nav", "back", "#DCE9FF")
        self.back_btn.pack(side="left")
        label(bar, "7-Zip 功能与兼容性", color=PAPER, bg=NAVY,
              font=(FONT, -20, "bold")).pack(side="left", padx=16)
        self.report_btn = button(bar, "验证报告", self.open_report, "HeaderPrimary", "report", PAPER)
        self.report_btn.pack(side="right")
        self.folder_btn = button(bar, "证据目录", self.open_folder, "Nav", "folder", "#DCE9FF")
        self.folder_btn.pack(side="right", padx=10)

    def _build_options(self):
        controls = ttk.Frame(self, style="Card.TFrame", padding=(15, 12))
        controls.pack(fill="x", padx=16, pady=(14, 0))
        label(controls, "程序目录", font=BOLD).pack(side="left", padx=(0, 12))
        self.entry = ttk.Entry(controls, textvariable=self.directory)
        self.entry.pack(side="left", fill="x", expand=True)
        self.choose_btn = self.app._button(controls, "浏览", self.choose, "Outline", "folder")
        self.choose_btn.pack(side="left", padx=(9, 20))
        self.modes = self.app._segment(controls, self.mode, (("full", "文件与界面"), ("files", "仅文件")))
        self.modes.pack(side="right")
        self._mode_trace = self.mode.trace_add("write", self._mode_changed)
        bar = ttk.Frame(self, style="Body.TFrame")
        bar.pack(fill="x", padx=16, pady=12)
        bar.columnconfigure((0, 1, 2), uniform="metric", weight=1)
        for i, (key, title) in enumerate((("files", "文件内容比对"), ("gui", "文件管理器断言"), ("result", "验证结论"))):
            card = ttk.Frame(bar, style="Card.TFrame", padding=(16, 10))
            card.grid(row=0, column=i, sticky="ew", padx=(10 if i else 0, 0))
            label(card, title, color=MUTED, font=SMALL).pack(anchor="w")
            value = label(card, color=INK, font=(FONT, -21, "bold"), anchor="w", width=1)
            value.pack(fill="x", pady=(3, 1))
            self.metrics[key] = value

    def _body(self):
        body = ttk.Frame(self, style="Body.TFrame", padding=(16, 0, 16, 9))
        body.pack(expand=True, fill="both")
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, minsize=327, weight=0)
        body.rowconfigure(0, weight=1)
        main = ttk.Frame(body, style="Card.TFrame", padding=13)
        main.grid(row=0, column=0, sticky="nsew")
        main.grid_propagate(False)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)
        self.app._heading(main, "list", "文件逐项比对").grid(row=0, column=0, sticky="w", pady=(0, 9))
        frame, self.files = self.app._table(main, [
            ("archive_file", "样本文件", 168, True), ("size", "字节数", 80, True),
            ("zip", "ZIP 还原", 75, True), ("py_read", "Python 读", 84, True),
            ("py_write", "7-Zip 读", 74, True), ("seven", "7z 还原", 68, True)], fit_count=6)
        frame.grid(row=1, column=0, sticky="nsew")
        label(main, "两种格式均检查目录和文件内容。中间两列记录 ZIP 双向互读。", font=SMALL,
              color=MUTED).grid(row=2, column=0, sticky="w", pady=(10, 0))
        sidebar = ttk.Frame(body, style="Card.TFrame", padding=13, width=327)
        sidebar.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        sidebar.grid_propagate(False)
        sidebar.columnconfigure(0, weight=1)
        self.app._heading(sidebar, "check", "验证过程").grid(row=0, column=0, sticky="w", pady=(0, 4))
        for i, (key, title, _) in enumerate(STAGES, 1):
            sidebar.rowconfigure(i, weight=1, uniform="steps")
            row = ttk.Frame(sidebar)
            row.grid(row=i, column=0, sticky="ew")
            label(row, f"{i:02d}   {title}", font=BOLD, color=INK).pack(anchor="w")
            state = label(row, color=MUTED, width=1, anchor="w", font=SMALL)
            state.pack(fill="x", pady=(2, 0))
            self.phases[key] = state

    def _footer(self):
        bar = ttk.Frame(self, padding=(17, 11))
        bar.pack(side="bottom", fill="x")
        self.run_btn = self.app._button(bar, "开始验证", self.start, "Primary", "play", PAPER, width=12)
        self.stop_btn = self.app._button(bar, "停止验证", self.stop, "Danger", "stop", PAPER, width=12)
        self.notice = label(bar, color=BODY, width=1, anchor="w")
        self.notice.pack(side="left", expand=True, fill="x", padx=(0, 10))

    def _clear(self):
        self.files.delete(*self.files.get_children())
        for key, _, note in STAGES:
            self._stage(key, "waiting", note)
        self.metrics["files"].configure(text="—", fg=INK)
        self.metrics["gui"].configure(text="—", fg=INK)
        self.metrics["result"].configure(text="等待验证", fg=INK)
        self._mode_changed()

    def _mode_changed(self, *_):
        if self.mode.get() == "full":
            screen = "副屏" if secondary_work_area() else "当前屏幕"
            text = f"验证 6 个样本。文件管理器将在{screen}打开，启动时可能获得焦点。"
        else:
            text = "只运行后台文件验证，跳过文件管理器窗口。"
        self.notice.configure(text=text, fg=BODY)

    def _toggle(self):
        enable = self.app._set_enabled
        for item in (self.back_btn, self.entry, self.choose_btn, *self.modes.winfo_children()):
            enable(item, not self.running)
        self.run_btn.pack_forget()
        self.stop_btn.pack_forget()
        (self.stop_btn if self.running else self.run_btn).pack(side="right")
        enable(self.stop_btn, self.running)
        ready = not self.running and self.latest and self.latest.is_file()
        enable(self.report_btn, ready)
        enable(self.folder_btn, ready)

    def choose(self):
        chosen = filedialog.askdirectory(parent=self.app, title="选择 7-Zip 程序目录",
                                         initialdir=str(self.default) if self.default.is_dir() else None)
        if chosen:
            self.directory.set(chosen)
            self.entry.xview_moveto(1)
            self._mode_changed()

    def destroy(self):
        # A bound Tcl trace otherwise retains the entire panel after its widgets are destroyed.
        self.mode.trace_remove("write", self._mode_trace)
        super().destroy()
        self.directory = self.mode = None
        self.job = None

    def leave(self):
        if not self.running:
            self.pack_forget()
            self.app._home.pack(fill="both", expand=True)
            self.app._update_buttons()

    def open_report(self):
        if self.latest:
            self.app._open_path(self.latest)

    def open_folder(self):
        if self.latest:
            self.app._open_path(self.latest.parent)

    def start(self):
        if self.running:
            return
        with_gui = self.mode.get() == "full"
        try:
            if not self.directory.get().strip():
                raise ValueError("请先选择包含 7z.exe 的程序目录。")
            directory = check_directory(Path(self.directory.get().strip()), with_gui)
        except (ValueError, OSError) as exc:
            self.notice.configure(text=str(exc), fg=BAD)
            return
        area = secondary_work_area()
        extra = ("启动 7zFM.exe，窗口在" + ("副屏" if area else "当前屏幕") + "显示，可能获得焦点。"
                 "\n文件管理器可能按其自身设置保留最近路径和窗口位置。") if with_gui else "不启动文件管理器。"
        if not messagebox.askyesno("确认 7-Zip 功能验证", f"{directory}\n\n将用 7z.exe 创建新压缩包并解压到独立目录。"
                                   f"\n仅使用本次生成的课程样本。\n{extra}\n\n是否继续？", parent=self.app):
            return
        self._clear()
        job = self.job = ArchiveExperiment(directory, self.data_root, with_gui=with_gui,
                                           area=area, on_update=self.app._post(self._stage))
        if not with_gui:
            self._stage("browse", "skipped", "仅验证文件")
        self.running = True
        self._toggle()
        self.metrics["result"].configure(text="验证中", fg=BLUE)
        finish = self.app._post(self._finish)

        def run():
            try:
                job.run()
            except Exception as exc:
                job.data.update(status="incomplete", error=str(exc))
            finally:
                finish(job)

        threading.Thread(target=run, name="ArchiveExperiment", daemon=True).start()

    def stop(self):
        if self.running:
            self.job.stop()
            self.app._set_enabled(self.stop_btn, False)
            self.notice.configure(text="正在停止并保留已有记录…", fg=AMBER)

    def _stage(self, key, status, detail):
        color = (GOOD if status == "passed" else BLUE if status == "running" else
                 MUTED if status in ("skipped", "waiting") else BAD)
        self.phases[key].configure(text=f"{RESULT[status]}   {detail}", fg=color)
        if status == "running":
            self.notice.configure(text=detail, fg=BLUE)

    def _finish(self, job):
        self.running = False
        result = job.data
        self.latest = job.folder / "index.html"
        good = result["status"] == "passed"
        for key, phase in result["stages"].items():
            self._stage(key, phase["status"], phase["detail"])
        total = 4 * len(result["files"])
        hits = 0
        for i, (name, meta) in enumerate(result["files"].items()):
            values = []
            for key, _, _ in STAGES[:4]:
                match = result["checks"].get(key, {}).get(name) == meta
                hits += int(match)
                values.append("—" if key not in result["checks"] else "一致" if match else "不同")
            tag = "error" if "不同" in values else "even" if i % 2 else "odd"
            self.files.insert("", "end", values=(name, f'{meta["bytes"]:,}', *values), tags=(tag,))
        self.metrics["files"].configure(text=f"{hits} / {total}" if total else "—",
                                        fg=GOOD if total and hits == total else AMBER)
        gui = result.get("gui", {})
        label_text = "未执行" if job.with_gui else "未启用"
        if gui.get("checks_total"):
            label_text = f'{gui["checks_passed"]} / {gui["checks_total"]}'
        self.metrics["gui"].configure(text=label_text, fg=GOOD if gui.get("scenario_status") == "passed" else MUTED)
        color = GOOD if good else BAD
        title = RESULT[result["status"]]
        message = "本次验证完成，可查看报告。" if job.with_gui else "文件验证完成，本次未启动文件管理器。"
        observation = result["stages"]["browse"].get("observation", {})
        if good and observation.get("different"):
            color = AMBER
            title += " · 1 条观察"
            message = (f'列表选中 {len(observation["selected"])} 项，状态栏显示“{observation["status_bar"]}”。'
                       "请查看报告中的兼容性观察。")
        self.metrics["result"].configure(text=title, fg=color)
        self.notice.configure(text=result["error"] or message, fg=color)
        self._toggle()
