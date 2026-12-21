"""Local, read-only GUI run history inside the main ProbeFuzz window."""
from __future__ import annotations

import tkinter as tk
from collections import Counter
from tkinter import ttk

from app.gui_results import RUN_TYPES
from app.report_brief import export_brief
from app.report_library import catalog
from app.ui_layout import label, separator
from app.ui_theme import AMBER, BAD, BLUE, BODY, BOLD, FONT, GOOD, INK, MUTED, NAVY, PAPER, SMALL

_KINDS = {"全部图形记录": "", **{v: k for k, v in RUN_TYPES.items()}}
_OUTCOMES = ("全部结论", "用例通过", "断言失败", "流程未完成", "目标崩溃", "已停止", "提前退出",
             "检查完成", "发现问题", "未发现异常", "运行失败")


class ReportCenter(ttk.Frame):
    def __init__(self, app, root):
        super().__init__(app, style="Body.TFrame")
        self.app, self.root = app, root
        self.exports = root.parent / "exports"
        self.records, self.filtered = [], {}
        self.latest = None
        self.kind = tk.StringVar(self, value=RUN_TYPES["case"])
        self.result = tk.StringVar(self, value=_OUTCOMES[0])
        self.query = tk.StringVar(self)
        self._header()
        self._summary()
        self._footer()
        self._records()
        self.refresh()
        self.traces = [(v, v.trace_add("write", self._filter)) for v in (self.kind, self.result, self.query)]

    def _header(self):
        bar = ttk.Frame(self, style="Header.TFrame", padding=(18, 12))
        bar.pack(fill="x")
        button = self.app._button
        self.back_btn = button(bar, "返回测试", self.leave, "Nav", "back", "#DCE9FF")
        self.back_btn.pack(side="left")
        label(bar, "报告中心", color=PAPER, bg=NAVY, font=(FONT, -20, "bold")).pack(side="left", padx=16)
        label(bar, "图形测试  /  本机记录", color="#D4E3FC", bg=NAVY).pack(side="left")
        self.export_btn = button(bar, "导出简报", self.export, "HeaderPrimary", "report", PAPER)
        self.export_btn.pack(side="right")
        self.preview_btn = button(bar, "最近简报", self.preview, "Nav", "list", "#DCE9FF")
        self.preview_btn.pack(side="right", padx=(10, 10))
        self.refresh_btn = button(bar, "刷新", self.refresh, "Nav")
        self.refresh_btn.pack(side="right")

    def _summary(self):
        grid = ttk.Frame(self, style="Body.TFrame", padding=(16, 14, 16, 12))
        grid.pack(fill="x")
        self.metrics = {}
        for i, (key, color) in enumerate((("筛选结果", BLUE), ("用例通过", GOOD), ("断言失败", BAD),
                                          ("流程未完成", AMBER), ("目标崩溃", BAD))):
            grid.columnconfigure(i, weight=1, uniform="metric")
            card = ttk.Frame(grid, style="Card.TFrame", padding=(16, 10, 12, 10))
            card.grid(row=0, column=i, sticky="nsew", padx=(10 if i else 0, 0))
            label(card, key, color=MUTED, font=SMALL).pack(anchor="w")
            value = label(card, font=("Segoe UI", -24, "bold"), color=color)
            value.pack(anchor="w", pady=(1, 0))
            self.metrics[key] = value

    def _footer(self):
        foot = ttk.Frame(self, padding=(18, 12))
        foot.pack(side="bottom", fill="x")
        button = self.app._button
        self.report_btn = button(foot, "查看报告", self.open_report, "Primary", "report", PAPER)
        self.report_btn.pack(side="right")
        self.folder_btn = button(foot, "运行目录", self.open_folder, "Outline", "folder")
        self.folder_btn.pack(side="right", padx=(8, 10))
        self.export_folder_btn = button(foot, "简报目录", lambda: self.app._open_path(self.exports), "Soft", "folder")
        self.export_folder_btn.pack(side="right")
        self.notice = label(foot, font=SMALL, color=BODY, anchor="w", width=1)
        self.notice.pack(side="left", fill="x", expand=True, padx=(0, 10))

    def _records(self):
        panel = ttk.Frame(self, style="Card.TFrame", padding=(14, 12, 14, 12))
        panel.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)
        bar = ttk.Frame(panel)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 11))
        self.select_btn = self.app._button(bar, "全选当前", self.select_all, "Link")
        self.select_btn.pack(side="right")
        self.selected_label = label(bar, color=BLUE, font=BOLD)
        self.selected_label.pack(side="right", padx=(8, 5))
        self.kind_box = ttk.Combobox(bar, state="readonly", values=tuple(_KINDS), width=13, textvariable=self.kind)
        self.kind_box.pack(side="left")
        self.result_box = ttk.Combobox(bar, state="readonly", values=_OUTCOMES, width=12, textvariable=self.result)
        self.result_box.pack(side="left", padx=10)
        label(bar, "搜索", font=SMALL, color=MUTED).pack(side="left", padx=(6, 7))
        self.app._button(bar, "清空", lambda: self.query.set(""), "Link").pack(side="right", padx=(4, 10))
        self.search = ttk.Entry(bar, textvariable=self.query, width=12)
        self.search.pack(side="left", fill="x", expand=True)
        table, self.tree = self.app._table(panel, [
            ("history_time", "时间 · 本机", 115, False), ("entry", "程序入口", 130, True),
            ("case", "用例或任务", 150, True), ("kind", "类型", 85, False),
            ("result", "运行结论", 94, False), ("steps", "步骤", 68, False),
            ("checks", "断言", 66, False), ("issues", "问题", 56, False), ("replay", "最近重放", 96, False)],
            fit_count=8)
        table.grid(row=1, column=0, sticky="nsew")
        self.tree.configure(selectmode="extended")
        self.tree.bind("<<TreeviewSelect>>", self._selection)
        self.tree.bind("<Return>", self.open_report)
        self.tree.bind("<Double-1>", self.open_report)
        self.tree.bind("<Control-a>", self.select_all)
        self.tree.tag_configure("warning", foreground=AMBER, background="#FFFAEF")
        self.empty = label(panel, "暂无匹配的运行记录", color=MUTED)
        self.empty.grid(row=1, column=0)
        separator(panel).grid(row=2, column=0, sticky="ew", pady=(8, 8))
        self.focus_line = label(panel, font=BOLD, color=INK, anchor="w", width=1)
        self.focus_line.grid(row=3, column=0, sticky="ew")
        self.detail = label(panel, font=SMALL, color=MUTED, anchor="w", width=1)
        self.detail.grid(row=4, column=0, sticky="ew", pady=(4, 0))

    def refresh(self):
        self.records, self.skipped = catalog(self.root)
        self.latest = max(self.exports.glob("brief-*.html"), default=None) if self.exports.is_dir() else None
        self._filter()

    def _filter(self, *_):
        kind, result = _KINDS.get(self.kind.get()), self.result.get()
        query = self.query.get().strip().casefold()
        columns = tuple(c for c in self.tree["columns"] if not kind or c != "kind")
        self.tree.configure(displaycolumns=columns)
        self.tree.delete(*self.tree.get_children())
        self.filtered.clear()
        counts = Counter()
        for i, r in enumerate(self.records):
            if kind and r.kind != kind or result != _OUTCOMES[0] and r.result != result:
                continue
            if query not in f"{r.entry} {r.title} {r.folder.name}".casefold():
                continue
            key = str(i)
            self.filtered[key] = r
            counts[r.result] += 1
            tag = ("error" if r.result in ("断言失败", "目标崩溃") else "ok" if r.result == "用例通过"
                   else "warning" if r.result in ("流程未完成", "提前退出", "运行失败") else "even")
            self.tree.insert("", "end", iid=key, tags=(tag,), values=(
                r.timestamp, r.entry, r.title, RUN_TYPES[r.kind], r.result, r.ratio("completed_steps", "total_steps"),
                r.ratio("checks_passed", "checks_total"), r.data.get("findings", "—"), r.replay))
        counts["筛选结果"] = len(self.filtered)
        for key, widget in self.metrics.items():
            widget.configure(text=str(counts[key]))
        if self.filtered:
            self.empty.grid_remove()
            first = next(iter(self.filtered))
            self.tree.selection_set(first)
            self.tree.focus(first)
            self.tree.see(first)
        else:
            self.empty.configure(text="没有匹配的记录。可切换类型、结论或清空搜索。")
            self.empty.grid()
        self._selection()

    def _selected(self):
        return [self.filtered[k] for k in self.tree.selection() if k in self.filtered]

    def _selection(self, *_):
        rows = self._selected()
        row = rows[0] if len(rows) == 1 else None
        can_export = bool(rows) and all(r.exportable for r in rows)
        self.selected_label.configure(text=f"已选 {len(rows)} 项")
        enable = self.app._set_enabled
        enable(self.export_btn, can_export)
        enable(self.preview_btn, self.latest and self.latest.is_file())
        enable(self.export_folder_btn, self.exports.is_dir())
        enable(self.report_btn, row and (row.folder / "summary.html").is_file())
        enable(self.folder_btn, row and row.folder.is_dir())
        enable(self.select_btn, bool(self.filtered))
        if row:
            line = f"{row.entry}　 /　 {row.title}　 /　 PID {row.data.get('pid') or '—'}"
            detail = row.diagnostic
        elif rows:
            line = f"已选 {len(rows)} 次运行　 /　 按启动时间排序导出"
            detail = "简报用编号区分入口，省略程序名、用例名、路径、输入、控件文字和堆栈。"
        else:
            line = "运行图形用例后可在这里查阅报告"
            detail = "默认显示本版正式用例。切换到“全部图形记录”可查找试跑、重放、检查和历史记录。"
        self.focus_line.configure(text=line.replace("\n", " "))
        self.detail.configure(text=detail.replace("\n", " "))
        hint = "断言为通过数 / 计划数。按 Ctrl 或 Shift 可多选。" if can_export else "简报仅支持本版正式图形用例。"
        if self.skipped:
            hint += f"  跳过 {self.skipped} 条不完整记录。"
        self.notice.configure(text=hint, fg=MUTED)

    def select_all(self, *_):
        self.tree.selection_set(*self.tree.get_children())
        self._selection()
        return "break"

    def open_report(self, event=None):
        rows = self._selected()
        if len(rows) == 1 and (event is None or event.keysym == "Return" or self.tree.identify_row(event.y)):
            self.app._open_path(rows[0].folder / "summary.html")

    def open_folder(self):
        rows = self._selected()
        if len(rows) == 1:
            self.app._open_path(rows[0].folder)

    def export(self):
        try:
            self.latest = export_brief(self._selected(), self.exports)
        except (OSError, ValueError) as exc:
            self.notice.configure(text=f"未导出。{exc}", fg=BAD)
            return
        self.app._set_enabled(self.preview_btn, True)
        self.app._set_enabled(self.export_folder_btn, True)
        self.notice.configure(text=f"已核对并导出 {len(self._selected())} 条记录。点“最近简报”查看，原报告保留在本机。", fg=GOOD)

    def preview(self):
        if self.latest:
            self.app._open_path(self.latest)

    def destroy(self):
        # Release Tcl variables on the Tk thread, even when the whole app is closed.
        for var, key in self.traces:
            var.trace_remove("write", key)
        self.traces.clear()
        super().destroy()
        self.kind = self.result = self.query = None

    def leave(self):
        self.app._reports = None
        self.destroy()
        self.app._home.pack(fill="both", expand=True)
        self.app._update_buttons()
