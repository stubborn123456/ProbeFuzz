"""Gradebook experiment inside the existing, monitor-aware ProbeFuzz window."""
from __future__ import annotations

import threading
from dataclasses import replace
from tkinter import messagebox, ttk

from app.gradebook_comparison import (CHECKPOINTS, FIXED, LABELS, ORIGINAL, STAGES,
                                      GradebookComparison, Observation)
from app.gui_scenarios import OP_LABELS
from app.ui_layout import label, separator
from app.ui_theme import AMBER, BAD, BLUE, BODY, BOLD, FONT, GOOD, INK, MUTED, NAVY, PAPER, SMALL

_TITLES = {key: name for key, name, _ in STAGES}


class ComparisonPanel(ttk.Frame):
    def __init__(self, app, code, root):
        super().__init__(app, style="Body.TFrame")
        self.app, self.code, self.root = app, code, root
        self.running = False
        self.job = None
        self.previous = max(root.glob("compare-*/index.html"), default=None) if root.is_dir() else None
        self.rows = {}
        self._bar()
        self._footer()
        self._cards()
        body = ttk.Frame(self, style="Body.TFrame", padding=(16, 0, 16, 12))
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=3, minsize=594)
        body.columnconfigure(1, weight=1, minsize=345)
        tables = []
        for i in range(2):
            box = ttk.Frame(body, style="Card.TFrame", padding=(15, 13, 15, 13))
            box.grid(row=0, column=i, padx=(12 if i else 0, 0), sticky="nsew")
            box.grid_propagate(False)
            box.columnconfigure(0, weight=1)
            tables.append(box)
        self._checkpoints(tables[0])
        self._phases(tables[1])
        self._clear()
        self._toggle()

    def _bar(self):
        bar = ttk.Frame(self, style="Header.TFrame", padding=(18, 12))
        bar.pack(fill="x")
        btn = self.app._button
        self.back_btn = btn(bar, "返回测试", self.leave, "Nav", "back", "#DCE9FF")
        self.back_btn.pack(side="left")
        label(bar, "缺陷与修复对照", color=PAPER, bg=NAVY, font=(FONT, -20, "bold")).pack(side="left", padx=16)
        label(bar, "Gradebook   /   空列表求平均分", color="#D4E3FC", bg=NAVY).pack(side="left")
        title = "最近报告" if self.previous else "对照报告"
        self.report_btn = btn(bar, title, self.open_report, "HeaderPrimary", "report", PAPER)
        self.report_btn.pack(side="right")
        self.folder_btn = btn(bar, "证据目录", self.open_folder, "Nav", "folder", "#DCE9FF")
        self.folder_btn.pack(side="right", padx=10)

    def _footer(self):
        bar = ttk.Frame(self, padding=(20, 12))
        bar.pack(side="bottom", fill="x")
        self.run_btn = self.app._button(bar, "开始对照", self.start, "Primary", "play", PAPER, width=15)
        self.stop_btn = self.app._button(bar, "停止对照", self.stop, "Danger", "stop", PAPER, width=15)
        self.notice = label(bar, "使用同一份 22 步用例。会重新启动目标，并在每次运行结束后关闭。", anchor="w",
                            width=1, color=BODY)
        self.notice.pack(side="left", fill="x", expand=True, padx=(0, 14))

    def _cards(self):
        box = ttk.Frame(self, style="Body.TFrame", padding=(16, 14, 16, 13))
        box.pack(fill="x")
        box.columnconfigure((0, 1, 2), weight=1, uniform="metric")
        self.metrics = {}
        for i, (key, title, icon) in enumerate((("original", "缺陷版", "warning"),
                                               ("fixed", "修复版", "check"),
                                               ("result", "对照结论", "compare"))):
            panel = ttk.Frame(box, style="Card.TFrame", padding=(17, 12, 14, 14))
            panel.grid(row=0, column=i, sticky="nsew", padx=(11 if i else 0, 0))
            label(panel, "  " + title, image=self.app._theme.icon(icon, MUTED, 17),
                  compound="left", color=MUTED, font=BOLD).pack(anchor="w")
            value = label(panel, font=(FONT, -21, "bold"), color=INK, anchor="w", width=1)
            value.pack(fill="x", pady=(3, 3))
            note = label(panel, font=SMALL, color=MUTED, anchor="w", width=1)
            note.pack(fill="x")
            self.metrics[key] = value, note

    def _checkpoints(self, panel):
        self.app._heading(panel, "list", "关键步骤对照").grid(row=0, column=0, sticky="w", pady=(0, 11))
        panel.rowconfigure(1, weight=1)
        table, self.points = self.app._table(panel, [
            ("cmp_step", "步骤与操作", 153, True), ("original", "缺陷版", 189, True),
            ("fixed", "修复版", 189, True)], fit_count=len(CHECKPOINTS))
        table.grid(row=1, column=0, sticky="nsew")
        label(panel, "第 10 步是点击动作，其余各行显示实际读取的结果。", font=SMALL,
              color=MUTED).grid(row=2, column=0, sticky="w", pady=(10, 0))

    def _phases(self, panel):
        self.app._heading(panel, "compare", "运行记录").grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.phase = {}
        self.links = {}
        for n, (key, title, _) in enumerate(STAGES, 1):
            panel.rowconfigure(n, weight=1)
            row = ttk.Frame(panel)
            row.grid(row=n, column=0, sticky="nsew")
            line = ttk.Frame(row)
            line.place(x=0, rely=.5, relwidth=1, anchor="w")
            button = self.links[key] = self.app._button(line, "报告", lambda k=key: self.open_stage(k), "Link")
            button.pack(side="right")
            label(line, f"0{n}   {title}", font=BOLD, color=INK, anchor="w").pack(fill="x")
            self.phase[key] = label(line, color=MUTED, font=SMALL, anchor="w", width=1)
            self.phase[key].pack(fill="x", pady=(3, 0))
            if n < len(STAGES):
                separator(row).pack(side="bottom", fill="x")
        self.trace_btn = self.app._button(panel, "查看缺陷版异常详情", self.open_finding, "Soft", "inspect")
        self.trace_btn.grid(row=6, column=0, sticky="ew", pady=(6, 0))

    def _metric(self, key, title, note, color=INK):
        value, hint = self.metrics[key]
        value.configure(text=title, fg=color)
        hint.configure(text=note)

    def _clear(self):
        self.rows = {key: Observation(key, title, file) for key, title, file in STAGES}
        self.points.delete(*self.points.get_children())
        for index, (step, name) in enumerate(CHECKPOINTS):
            self.points.insert("", "end", iid=str(step), tags=("even" if index % 2 else "odd",),
                               values=(f"{step:02d}    {name}", "—", "—"))
        for key, text in self.phase.items():
            text.configure(text="等待执行", fg=MUTED)
        self._metric("original", "等待测试", ORIGINAL)
        self._metric("fixed", "等待测试", FIXED)
        self._metric("result", "尚未开始", "异常重放  ·  修复检查  ·  正常流程")

    def _path(self, key=None, name="summary.html"):
        if self.job is None or self.job.directory is None:
            return None
        if key is None:
            return self.job.directory
        run_id = self.rows[key].run_id
        return self.job.directory / run_id / name if run_id else None

    def _toggle(self):
        enable = self.app._set_enabled
        self.run_btn.pack_forget()
        self.stop_btn.pack_forget()
        (self.stop_btn if self.running else self.run_btn).pack(side="right")
        enable(self.back_btn, not self.running)
        enable(self.stop_btn, self.running)
        enable(self.folder_btn, not self.running and self.root.is_dir())
        report = self._report_path()
        enable(self.report_btn, not self.running and report and report.is_file())
        finding = self._path("original", "findings/finding-001/report.html")
        enable(self.trace_btn, not self.running and finding and finding.is_file())
        for key, button in self.links.items():
            path = self._path(key)
            enable(button, not self.running and path and path.is_file())

    def leave(self):
        if not self.running:
            self.pack_forget()
            self.app._home.pack(fill="both", expand=True)
            self.app._update_buttons()

    def open_folder(self):
        self.app._open_path(self._path() or self.root)

    def _report_path(self):
        if self.job is None:
            return self.previous
        directory = self._path()
        return directory / "index.html" if directory else None

    def open_report(self):
        self.app._open_path(self._report_path())

    def open_stage(self, key):
        self.app._open_path(self._path(key))

    def open_finding(self):
        self.app._open_path(self._path("original", "findings/finding-001/report.html"))

    def start(self):
        if self.running or self.app._busy or not self.winfo_manager():
            return
        post = self.app._post(self._stage)
        try:
            job = GradebookComparison(
                self.code, self.root, on_stage=lambda row: post(replace(row, checks=dict(row.checks))),
                on_event=self.app._post(self._on_event))
        except (OSError, ValueError) as exc:
            self.notice.configure(text=f"无法读取对照文件。{exc}", fg=BAD)
            return
        if not messagebox.askyesno(
                "确认 Gradebook 对照实验",
                "将依次运行以下两个内置成绩统计器（最多 5 个独立进程）。\n\n"
                f"{self.code.parent / 'demo_target'}\n{ORIGINAL}  和  {FIXED}\n\n"
                "两版各执行同一份 22 步用例，另重放缺陷版异常，并分别执行 14 步正常流程。"
                "缺陷版预期会因空列表求平均分而退出。\n\n"
                "测试会录入示例成绩、筛选和点击按钮，保存运行记录并关闭本次启动的窗口。开始对照？",
                parent=self.app, default="no"):
            return
        self._clear()
        self.job = job
        self.report_btn.configure(text="  对照报告")
        self.running, self._stopping = True, False
        self._toggle()
        self._metric("result", "正在对照", "等待五项检查完成", BLUE)
        self.notice.configure(text="正在准备缺陷版与修复版…", fg=BLUE)
        notify = self.app._post(self._finish)

        def run():
            try:
                job.run()
            except Exception as exc:
                job.status, job.message = "failed", f"对照未完成。{exc}"
            finally:
                notify(job)

        threading.Thread(target=run, name="GradebookComparison", daemon=True).start()

    def stop(self):
        if self.running:
            self._stopping = True
            self.job.stop()
            self.app._set_enabled(self.stop_btn, False)
            self.notice.configure(text="正在停止并保存已有记录…", fg=AMBER)

    def _stage(self, row):
        key = row.key
        self.rows[key] = row
        color = (BLUE if row.status == "running" else MUTED if row.status in ("waiting", "skipped")
                 else AMBER if row.status == "stopped" else GOOD if row.matched else BAD)
        if row.status == "crashed" and key != "replay":
            color = BAD
        counts = f"   ·   {row.completed} / {row.total} 步" if row.total and row.status != "running" else ""
        self.phase[key].configure(text=row.label + counts, fg=color)
        if key not in ("original", "fixed"):
            return
        if row.status == "running":
            self._metric(key, "测试中", row.entry, BLUE)
            return
        if row.status == "crashed":
            action = f"第 {row.last_action} 步操作后" if row.last_action else "操作开始前"
            note = f"{action}   ·   退出码 {row.exit_code}"
        elif row.status == "passed":
            note = f"{row.actions} 次操作   ·   {len(row.checks)} 次断言"
        else:
            note = row.entry
        title = f"{row.completed} / {row.total} 步通过" if row.status == "passed" else row.label
        self._metric(key, title, note, color)
        for index, (step, _) in enumerate(CHECKPOINTS):
            self.points.set(str(step), key, row.value_at(step))
            if step == 10 and self.rows["original"].last_action == 10 and self.rows["original"].status == "crashed":
                tag = "active"
            elif any((r.status == "crashed" and step == r.last_action) or
                   (r.status == "assertion_failed" and step == r.current_step)
                   for r in (self.rows["original"], self.rows["fixed"])):
                tag = "error"
            elif step in self.rows["fixed"].checks and step > 10:
                tag = "ok"
            else:
                tag = "even" if index % 2 else "odd"
            self.points.item(str(step), tags=(tag,))

    def _on_event(self, key, event):
        if self._stopping or event["kind"] not in ("scenario_step_started", "scenario_step_ended"):
            return
        step = str(event["step"])
        paired = key in ("original", "fixed") and self.points.exists(step)
        if event["kind"] == "scenario_step_started":
            line = f"第 {step} 步   ·   {OP_LABELS[event['specification']['op']]}"
            self.notice.configure(text=f"{_TITLES[key]}   /   {line}", fg=BLUE)
            self.phase[key].configure(text=line, fg=BLUE)
            if paired:
                self.points.see(step)
                self.points.item(step, tags=("active",))
        elif paired and event["status"] in ("passed", "performed"):
            info = event.get("control", {})
            value = info.get("text", info.get("name", "")) if event["status"] == "passed" else "已执行"
            self.points.set(step, key, value)
            self.points.item(step, tags=("active" if step == "10" else "ok",))

    def _finish(self, job):
        self.running = False
        for row in job.records:
            self._stage(row)
        color = GOOD if job.status == "verified" else AMBER if job.status == "stopped" else BAD
        passed = sum(row.matched for row in job.records)
        note = "指纹一致   ·   两版正常流程通过" if job.status == "verified" else f"{passed} / 5 项符合预期"
        self._metric("result", LABELS[job.status], note, color)
        self.notice.configure(text=job.message, fg=color)
        self.points.yview_moveto(0)
        self._toggle()
