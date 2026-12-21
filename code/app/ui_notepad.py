"""Notepad++ document checks and a side-by-side reader for the three course samples."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.notepad_check import NotepadExperiment, editor_work_area
from app.notepad_files import (CHECKS, COMPARISONS, FILES, LANGUAGES, PHASES, PLAN, STATUS, STEPS,
                               entry_path, examples, expected, summary)
from app.notepad_report import totals, verdict
from app.ui_layout import label
from app.ui_theme import AMBER, BAD, BLUE, BODY, BOLD, FONT, GOOD, INK, MUTED, NAVY, PALE, PAPER, SMALL, TINT

HINTS = ("全选、转大写、撤消、恢复和格式转换", "和预期文件比对编码、换行与正文",
         "检查三个标签页、编辑区和状态栏", "核对只读前后内容与初始样本")


def format_name(meta):
    return f'{meta["encoding"]} · {meta["eol"]}' if meta else "—"


def preview_text(text):
    # Tk labels otherwise display CR and LF as separate line breaks.
    return text.replace("\r\n", "\n").replace("\r", "\n")


class NotepadPanel(ttk.Frame):
    def __init__(self, app, code, data_root):
        super().__init__(app, style="Body.TFrame")
        self.app, self.root_dir = app, data_root
        self.default = code.parent.parent / "probe-fuzz-lab" / "NotepadPlusPlus-8.9.9.1-x64"
        if not self.default.is_dir():
            self.default = Path("C:/Program Files/Notepad++")
        self.latest = max((data_root / "notepad").glob("notepad-*/index.html"), default=None,
                          key=lambda p: p.stat().st_mtime)
        self.directory = tk.StringVar()
        self.language = tk.StringVar(value="zh-cn")
        self.demo = tk.BooleanVar(value=False)
        self.job = None
        self.running = False
        self.metrics, self.stages, self.preview = {}, {}, []
        self._header()
        self._controls()
        self._footer()
        self._body()
        self._reset()
        self._toggle()

    def _header(self):
        header = ttk.Frame(self, style="Header.TFrame", padding=(18, 12))
        header.pack(fill="x")
        self.back_btn = self.app._button(header, "返回测试", self.leave, "Nav", "back", "#DCE9FF")
        self.back_btn.pack(side="left")
        label(header, "Notepad++ 文档验证", font=(FONT, -20, "bold"), bg=NAVY, color=PAPER).pack(side="left", padx=16)
        self.report_btn = self.app._button(header, "验证报告", self.open_report, "HeaderPrimary", "report", PAPER)
        self.report_btn.pack(side="right")
        self.folder_btn = self.app._button(header, "证据目录", self.open_folder, "Nav", "folder", "#DCE9FF")
        self.folder_btn.pack(side="right", padx=10)

    def _controls(self):
        card = ttk.Frame(self, style="Card.TFrame", padding=(15, 10))
        card.pack(fill="x", padx=16, pady=(13, 0))
        label(card, "程序目录", font=BOLD).pack(side="left", padx=(0, 12))
        self.entry = ttk.Entry(card, textvariable=self.directory)
        self.entry.pack(side="left", expand=True, fill="x")
        self.choose_btn = self.app._button(card, "浏览", self.choose, "Outline", "folder")
        self.choose_btn.pack(side="left", padx=(9, 22))
        self.languages = self.app._segment(card, self.language, list(LANGUAGES.items()))
        self.languages.pack(side="right")
        label(card, "编辑器语言", color=MUTED, font=SMALL).pack(side="right", padx=10)
        row = ttk.Frame(self, style="Body.TFrame")
        row.pack(fill="x", padx=16, pady=11)
        for i, (key, title) in enumerate((("steps", "界面步骤"), ("checks", "界面断言"),
                                          ("files", "文件比对"), ("result", "验证结论"))):
            row.columnconfigure(i, uniform="metrics", weight=1)
            item = ttk.Frame(row, style="Card.TFrame", padding=(15, 8))
            item.grid(row=0, column=i, sticky="ew", padx=(10 if i else 0, 0))
            label(item, title, font=SMALL, color=MUTED).pack(anchor="w")
            self.metrics[key] = label(item, width=1, anchor="w", font=(FONT, -21, "bold"))
            self.metrics[key].pack(fill="x", pady=(3, 0))

    def _footer(self):
        footer = ttk.Frame(self, padding=(17, 10))
        footer.pack(side="bottom", fill="x")
        self.run_btn = self.app._button(footer, "开始验证", self.start, "Primary", "play", PAPER, width=12)
        self.stop_btn = self.app._button(footer, "停止验证", self.stop, "Danger", "stop", PAPER, width=12)
        icon = self.app._theme.icon
        images = (icon("unchecked", "#A3B4CD", 17), "disabled selected", icon("checked", MUTED, 17),
                  "disabled", icon("unchecked", "#D3DEEB", 17), "selected", icon("checked", BLUE, 17))
        self.demo_btn = ttk.Checkbutton(footer, text=" 演示停顿", style="Field.TCheckbutton", cursor="hand2",
                                        variable=self.demo, image=images, compound="left")
        self.demo_btn.pack(side="left", padx=(0, 18))
        self.notice = label(footer, width=1, anchor="w")
        self.notice.pack(side="left", expand=True, fill="x", padx=(0, 8))

    def _body(self):
        body = ttk.Frame(self, style="Body.TFrame", padding=(16, 0, 16, 10))
        body.pack(expand=True, fill="both")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        card = ttk.Frame(body, style="Card.TFrame", padding=(14, 12))
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_propagate(False)
        card.columnconfigure(0, weight=1)
        card.rowconfigure(1, weight=1, minsize=119)
        card.rowconfigure(3, weight=2, minsize=105)
        top = ttk.Frame(card)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.app._heading(top, "list", "文档与格式").pack(side="left")
        label(top, "点选文档查看正文", font=SMALL, color=MUTED).pack(side="right")
        frame, self.files = self.app._table(card, [
            ("npp_document", "文档", 136, True), ("input", "编辑前", 150, True), ("output", "保存后", 152, True),
            ("write", "比对", 58, True), ("read", "重开", 58, True)], fit_count=3)
        frame.grid(row=1, column=0, sticky="nsew")
        self.subtitle = label(card, "", color=INK, font=BOLD, width=1, anchor="w")
        self.subtitle.grid(row=2, column=0, sticky="ew", pady=(10, 7))
        pair = ttk.Frame(card)
        pair.grid(row=3, column=0, sticky="nsew")
        pair.rowconfigure(0, weight=1)
        for i, color in enumerate([PALE, TINT]):
            pair.columnconfigure(i, weight=1, uniform="pane")
            block = tk.Frame(pair, bg=color, padx=12, pady=9)
            block.grid(row=0, column=i, sticky="nsew", padx=(9 if i else 0, 0))
            block.grid_propagate(False)
            heading = label(block, bg=color, color=BLUE if i else MUTED, width=1, anchor="w", font=BOLD)
            heading.pack(fill="x", pady=(0, 5))
            digest = label(block, bg=color, color=MUTED, width=1, anchor="w", font=SMALL)
            digest.pack(side="bottom", fill="x", pady=(5, 0))
            text = label(block, bg=color, color=INK, width=1, anchor="nw", justify="left", font=(FONT, -14))
            text.pack(expand=True, fill="both")
            self.preview.append((heading, text, digest))
        self.files.bind("<<TreeviewSelect>>", self._preview)
        side = ttk.Frame(body, width=300, style="Card.TFrame", padding=(15, 12))
        side.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        side.grid_propagate(False)
        side.columnconfigure(0, weight=1)
        self.app._heading(side, "check", "验证过程").grid(row=0, column=0, sticky="w", pady=(0, 5))
        for i, (key, caption) in enumerate(PHASES, 1):
            side.rowconfigure(i, weight=1, uniform="phases")
            box = ttk.Frame(side)
            box.grid(row=i, column=0, sticky="ew")
            label(box, f"{i:02}    {caption}", color=INK, font=BOLD).pack(anchor="w")
            self.stages[key] = label(box, color=MUTED, font=SMALL, width=1, anchor="w", justify="left", wraplength=265)
            self.stages[key].pack(fill="x", pady=(4, 0))

    def _reset(self):
        self.data = {"input": summary(examples()), "expected": summary(expected()), "sessions": {}, "checks": {}}
        self.done = self.passed = 0
        self.files.delete(*self.files.get_children())
        for i, name in enumerate(FILES):
            self.files.insert("", "end", iid=name, values=(name, format_name(self.data["input"][name]), "—", "—", "—"),
                              tags=("odd" if i % 2 == 0 else "even",))
        self.files.selection_set(FILES[0])
        for (key, _), hint in zip(PHASES, HINTS):
            self._stage(key, "waiting", hint)
        for key, value in (("steps", f"0 / {STEPS}"), ("checks", f"0 / {CHECKS}"),
                           ("files", f"0 / {COMPARISONS}"), ("result", "等待验证")):
            self.metrics[key].configure(text=value, fg=INK)
        self._preview()
        try:
            screen = "副屏" if editor_work_area() else "当前屏幕"
        except OSError as exc:
            self.notice.configure(text=str(exc), fg=BAD)
            return
        self.notice.configure(text=f"将在{screen}先编辑三份课程副本，再启动新进程只读重开。", fg=BODY)

    def _preview(self, *_):
        names = self.files.selection()
        if not names:
            return
        name = names[0]
        self.subtitle.configure(text=name)
        left = self.data["input"][name]
        right = self.data["checks"].get("bytes", {}).get(name)
        view = self.data["sessions"].get("reopen", {}).get("views", {}).get(name)
        title = "重开后实测" if view else "磁盘实测" if right else "预期结果"
        target = right or self.data["expected"][name]
        for i, (caption, meta) in enumerate((("原文", left), (title, target))):
            heading, content, digest = self.preview[i]
            text = view["text"] if i == 1 and view else meta["text"]
            heading.configure(text=f'{caption}  ·  {meta["bytes"]} 字节  ·  {meta["eol"]}')
            content.configure(text=preview_text(text) if text is not None else "无法按预期解码")
            digest.configure(text=f'SHA-256    {meta["sha256"][:16]}…')

    def _toggle(self):
        enable = self.app._set_enabled
        for widget in (self.back_btn, self.entry, self.choose_btn, self.demo_btn, *self.languages.winfo_children()):
            enable(widget, not self.running)
        self.run_btn.pack_forget()
        self.stop_btn.pack_forget()
        (self.stop_btn if self.running else self.run_btn).pack(side="right")
        enable(self.stop_btn, self.running)
        ready = not self.running and self.latest and self.latest.is_file()
        enable(self.report_btn, ready)
        enable(self.folder_btn, ready)

    def choose(self):
        chosen = filedialog.askdirectory(parent=self.app, title="选择 Notepad++ 程序目录",
                                         initialdir=str(self.default) if self.default.is_dir() else None)
        if chosen:
            self.directory.set(chosen)
            self.entry.xview_moveto(1)

    def destroy(self):
        # The widget tree and worker callbacks may outlive this frame. Release Tcl variables on the UI thread.
        super().destroy()
        self.directory = self.language = self.demo = None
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
        language = self.language.get()
        try:
            directory = self.directory.get().strip()
            if not directory:
                raise ValueError("请先选择含 notepad++.exe 的程序目录。")
            program = entry_path(Path(directory), language)
            area = editor_work_area()
        except (OSError, ValueError) as exc:
            self.notice.configure(text=str(exc), fg=BAD)
            return
        screen = "副屏" if area else "当前屏幕"
        if not messagebox.askyesno("确认 Notepad++ 功能验证",
                                   f"{program}\n\n在{screen}启动两次独立的编辑器，界面语言为{LANGUAGES[language]}。"
                                   "\n仅编辑生成的三份文档副本，再用新进程只读重开。"
                                   "\n使用独立配置，不加载原有会话或插件。"
                                   "\n\n请勿手动切换测试窗口的标签页。是否继续？", parent=self.app):
            return
        self._reset()
        job = self.job = NotepadExperiment(program.parent, self.root_dir, language=language, area=area,
                                           demo=self.demo.get(), on_stage=self.app._post(self._stage),
                                           on_step=self.app._post(self._step))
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

        threading.Thread(target=run, name="NotepadExperiment", daemon=True).start()

    def stop(self):
        if self.running:
            self.job.stop()
            self.app._set_enabled(self.stop_btn, False)
            self.notice.configure(text="正在停止并保留已完成的步骤…", fg=AMBER)

    def _stage(self, phase, status, detail):
        color = {"passed": GOOD, "waiting": MUTED, "running": BLUE, "stopped": AMBER}.get(status, BAD)
        message = STATUS[status] + "   " + " ".join(detail.split())
        if len(message) > 52:
            prefix = message.partition(" · ")[0]
            message = prefix + "，详情见验证报告" if len(prefix) < 25 else message[:40] + "…"
        self.stages[phase].configure(text=message, fg=color)
        if status == "running":
            self.notice.configure(text=detail, fg=BLUE)
        if status == "passed" and phase == "bytes":
            self.metrics["files"].configure(text=f"{len(FILES)} / {COMPARISONS}", fg=BLUE)

    def _step(self, phase, step, event):
        if event["status"] not in ("performed", "passed"):
            return
        self.done += 1
        self.passed += int(event["status"] == "passed")
        self.metrics["steps"].configure(text=f"{self.done} / {STEPS}", fg=BLUE)
        self.metrics["checks"].configure(text=f"{self.passed} / {CHECKS}", fg=BLUE)
        info = event["control"]
        note = info["name"]
        if info["control_type"] == "TabItem":
            self.files.selection_set(note)
            note = "已选中 " + note
        elif info["control_type"] == "Pane":
            note = "编辑区正文一致"
        count = PLAN[phase][0]
        self._stage(phase, "running", f"{step} / {count}　{note}")

    def _finish(self, job):
        self.running = False
        self.latest = job.folder / "index.html"
        data = self.data = job.data
        steps, checks, files, _ = totals(data)
        good = data["status"] == "passed"
        for key, stage in data["phases"].items():
            self._stage(key, stage["status"], stage["detail"])
        for i, name in enumerate(FILES):
            written = data["checks"].get("bytes", {}).get(name)
            values = (name, format_name(data["input"][name]), format_name(written),
                      verdict(data, "bytes", name), verdict(data, "unchanged", name))
            tag = "error" if "不同" in values else "even" if i % 2 else "odd"
            self.files.item(name, values=values, tags=(tag,))
        focus = FILES[0]
        if not good:
            selected = self.files.selection() or FILES
            differences = (name for name in FILES
                           if any(verdict(data, phase, name) == "不同" for phase in ("bytes", "unchanged")))
            focus = next(differences, selected[0])
        self.files.selection_set(focus)
        self._preview()
        for key, count, maximum in (("steps", steps, STEPS), ("checks", checks, CHECKS),
                                    ("files", files, COMPARISONS)):
            self.metrics[key].configure(text=f"{count} / {maximum}", fg=GOOD if count == maximum else AMBER)
        color = GOOD if good else AMBER if data["status"] == "stopped" else BAD
        self.metrics["result"].configure(text=STATUS[data["status"]], fg=color)
        message = " ".join(data["error"].split()) or "三份文档均与预期一致，只读重开后文件未变化。"
        self.notice.configure(text=message, fg=color)
        self._toggle()
