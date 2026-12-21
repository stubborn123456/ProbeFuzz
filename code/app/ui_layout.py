"""Tk layout. The controller owns the running jobs and sends view updates on the Tk thread."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from app.ui_theme import (BAD, BLUE, BODY, BOLD, FONT, GOOD, INK, LINE, MUTED, NAVY, PALE,
                          PAPER, SMALL, TEXT, TINT)

STUDENT_EXAMPLES = (
    ("enroll", "新增、编辑和撤销重做"),
    ("analysis", "组合筛选、成绩分布和排名回查"),
    ("validation", "表单校验、取消和空结果"),
    ("archive", "翻页、标星、归档恢复和排序"),
    ("import", "CSV 校验、整批导入和回退"),
    ("scores", "补录缺考、零分和及格线"),
)


def label(parent, text="", *, font=TEXT, color=BODY, bg=PAPER, **kw):
    return tk.Label(parent, text=text, font=font, fg=color, bg=bg, padx=0, pady=0, borderwidth=0,
                    highlightthickness=0, **kw)


def separator(parent):
    return tk.Frame(parent, background=LINE, height=1)


class WorkspaceView:
    def _button(self, parent, text, command, style="Outline", icon="", color=BLUE, **kw):
        img = (self._theme.icon(icon, color), "disabled", self._theme.icon(icon, "#91A3BE")) if icon else ""
        return ttk.Button(parent, text=("  " if img else "") + text, image=img, compound="left",
                          command=command, style=style + ".TButton", cursor="hand2", **kw)

    def _segment(self, parent, variable, items):
        group = ttk.Frame(parent, style="Segment.TFrame", padding=3)
        group.columnconfigure(tuple(range(len(items))), weight=1, uniform="parts")
        for i, (value, title) in enumerate(items):
            ttk.Radiobutton(group, variable=variable, value=value, text=title, style="Pick.TRadiobutton",
                            cursor="hand2").grid(row=0, column=i, sticky="ew")
        return group

    def _heading(self, parent, icon, text):
        img = self._theme.icon(icon, BLUE, 21)
        return label(parent, "  " + text, font=(FONT, -17, "bold"), color=INK, image=img, compound="left")

    def _build_ui(self):
        self._home = ttk.Frame(self, style="Body.TFrame")
        self._home.pack(fill="both", expand=True)
        self._header()
        body = ttk.Frame(self._home, style="Body.TFrame", padding=(20, 18, 20, 18))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, minsize=352)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(1, weight=1)
        settings = ttk.Frame(body, style="Card.TFrame", padding=(20, 15, 20, 20))
        settings.grid(row=0, column=0, rowspan=2, sticky="nsew")
        settings.grid_propagate(False)
        settings.columnconfigure(0, weight=1)
        settings.rowconfigure(0, weight=1)
        holder = ttk.Frame(settings)
        holder.grid(row=0, column=0, sticky="nsew")
        self._viewport = tk.Canvas(holder, highlightthickness=0, borderwidth=0, width=1, height=1,
                                   background=PAPER)
        self._vscroll = ttk.Scrollbar(holder, orient="vertical", command=self._viewport.yview)
        self._viewport.configure(yscrollcommand=self._vscroll.set)
        self._viewport.pack(side="left", fill="both", expand=True)
        self._config = ttk.Frame(self._viewport)
        self._form = self._viewport.create_window(0, 0, anchor="nw", window=self._config)
        self._settings(self._config)
        self._viewport.bind("<Configure>", self._form_resize)
        self._config.bind("<Configure>", self._form_resize)
        self.bind("<MouseWheel>", self._form_scroll, add=True)
        self.bind("<FocusIn>", self._reveal_field, add=True)
        self._actions(settings)
        summary = ttk.Frame(body, style="Card.TFrame", padding=(20, 14, 20, 15))
        summary.grid(row=0, column=1, padx=(16, 0), sticky="ew")
        self._overview(summary)
        workspace = ttk.Frame(body, style="Card.TFrame", padding=(1, 9, 1, 10))
        workspace.grid(row=1, column=1, sticky="nsew", padx=(16, 0), pady=(16, 0))
        workspace.grid_propagate(False)
        workspace.columnconfigure(0, weight=1)
        workspace.rowconfigure(2, weight=1)
        self._workspace(workspace)

    def _form_resize(self, _):
        width = self._viewport.winfo_width()
        height = self._config.winfo_reqheight()
        if width < 2:
            return
        self._viewport.itemconfigure(self._form, width=width)
        self._viewport.configure(scrollregion=(0, 0, width, height))
        if height > self._viewport.winfo_height():
            if not self._vscroll.winfo_manager():
                self._vscroll.pack(side="right", fill="y", padx=(4, 0))
        else:
            self._vscroll.pack_forget()
            self._viewport.yview_moveto(0)

    def _form_scroll(self, event):
        if self._vscroll.winfo_manager() and str(event.widget).startswith(str(self._viewport)):
            self._viewport.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _reveal_field(self, event):
        if self._vscroll.winfo_manager() and str(event.widget).startswith(str(self._config)):
            y = event.widget.winfo_rooty() - self._viewport.winfo_rooty()
            bottom = y + event.widget.winfo_height() - self._viewport.winfo_height()
            if y < 0 or bottom > 0:
                offset = y - 4 if y < 0 else bottom + 4
                self._viewport.yview_moveto((self._viewport.canvasy(0) + offset) / self._config.winfo_reqheight())

    def _header(self):
        bar = ttk.Frame(self._home, style="Header.TFrame", padding=(23, 14))
        bar.pack(fill="x")
        label(bar, "  ProbeFuzz", font=("Segoe UI", -23, "bold"), color=PAPER, bg=NAVY,
              image=self._theme.icon("logo", size=34), compound="left").pack(side="left")
        tk.Frame(bar, background="#405472", height=20, width=1).pack(side="left", padx=16)
        caption = label(bar, "Windows 应用测试平台", font=(FONT, -15), color="#D6E3FC", bg=NAVY)
        caption.pack(side="left")
        bar.bind("<Configure>", lambda event: caption.configure(
            text="Windows 应用测试平台" if event.width >= 1080 else "桌面测试"))
        self._btn_open_dir = self._button(bar, "运行目录", self._open_run_dir, "Nav", "folder", "#DCE9FF")
        self._btn_open_dir.pack(side="right")
        self._sample_menu = tk.Menu(self, tearoff=False, font=TEXT)
        self._sample_menu.add_command(label="  正常流程    ·    添加、选择和筛选      14 步  ",
                                      command=lambda: self._load_demo(False))
        self._sample_menu.add_command(label="  异常流程    ·    空列表计算平均分      10 步  ",
                                      command=lambda: self._load_demo(True))
        self._version_menu = tk.Menu(self._sample_menu, tearoff=False, font=TEXT)
        self._version_menu.add_command(label="  缺陷版    ·    空列表与恢复操作    22 步  ",
                                       command=lambda: self._load_gradebook_version(False))
        self._version_menu.add_command(label="  修复版    ·    空列表与恢复操作    22 步  ",
                                       command=lambda: self._load_gradebook_version(True))
        self._version_menu.add_command(label="  修复版    ·    正常流程    14 步  ",
                                       command=lambda: self._load_gradebook_version(True, normal=True))
        self._sample_menu.add_cascade(label="  Gradebook    ·    单独测试版本  ", menu=self._version_menu)
        self._sample_menu.add_separator()
        self._student_menu = tk.Menu(self._sample_menu, tearoff=False, font=TEXT)
        for key, title in STUDENT_EXAMPLES:
            self._student_menu.add_command(label=f"  {title}  ", command=lambda k=key: self._load_student(k))
        self._sample_menu.add_cascade(label="  StudentManager    ·    学生管理  ", menu=self._student_menu)
        self._validation_menu = tk.Menu(self._sample_menu, tearoff=False, font=TEXT)
        for app, title, step in (("gradebook", "Gradebook", 4), ("student", "StudentManager", 8)):
            for kind, label_text in (("assertion", "错误预期"), ("missing", "缺失控件")):
                self._validation_menu.add_command(
                    label=f"  {title}    ·    {label_text}    第 {step} 步  ",
                    command=lambda a=app, k=kind: self._load_validation(a, k))
        self._sample_menu.add_cascade(label="  失败分类演示    ·    两种桌面应用  ", menu=self._validation_menu)
        self._sample_menu.add_separator()
        self._sample_menu.add_command(label="  SumatraPDF    ·    双页阅读与缩放    12 步  ",
                                      command=self._load_sumatra)
        self._sample_menu.add_command(label="  7-Zip    ·    压缩、浏览与还原  ", command=self._open_archive)
        self._sample_menu.add_command(label="  Notepad++    ·    编辑、转码与重开  ", command=self._open_notepad)
        self._sample_menu.add_command(label="  编辑器示例    ·    新增学生与核对班级    10 步  ",
                                      command=lambda: self._load_student("editor"))
        self._sample_button = self._button(bar, "载入示例  ▾", self._samples, "Nav", "samples", "#DCE9FF")
        self._sample_button.pack(side="right", padx=(0, 10))
        self._edit_button = self._button(bar, "用例编辑器", self._open_editor, "Nav", "edit", "#DCE9FF")
        self._edit_button.pack(side="right", padx=(0, 10))
        self._compare_button = self._button(bar, "修复对照", self._open_comparison, "Nav", "compare", "#DCE9FF")
        self._compare_button.pack(side="right", padx=(0, 10))
        self._reports_button = self._button(bar, "报告中心", self._open_reports, "Nav", "report", "#DCE9FF")
        self._reports_button.pack(side="right", padx=(0, 10))

    def _settings(self, parent):
        row = ttk.Frame(parent)
        row.pack(fill="x")
        self._heading(row, "settings", "测试配置").pack(side="left")
        self._button(row, "重置", self._reset_config, "Link").pack(side="right")

        def caption(holder, title, action=None, command=None):
            row = ttk.Frame(holder)
            row.pack(fill="x", pady=(12, 5))
            label(row, title, font=BOLD, color=BODY).pack(side="left")
            if command:
                button = self._button(row, action, command, "Link")
                button.pack(side="right", pady=0)
                return button

        caption(parent, "测试模式")
        self._mode_group = self._segment(parent, self._mode_var, [
            ("gui", "图形界面"), ("stdin", "标准输入"), ("argv", "命令行")])
        self._mode_group.pack(fill="x")

        caption(parent, "待测目录", "重新扫描", self._scan)
        directory = ttk.Frame(parent)
        directory.pack(fill="x")
        self._button(directory, "浏览", self._browse_dir, "Outline", "folder").pack(side="right", padx=(7, 0))
        self._dir_entry = ttk.Entry(directory, textvariable=self._dir_var, font=TEXT, width=8)
        self._dir_entry.pack(side="left", fill="x", expand=True)
        self._dir_entry.bind("<Return>", lambda _: self._scan())
        caption(parent, "程序入口")
        self._entry_combo = ttk.Combobox(parent, textvariable=self._entry_var, state="readonly", width=9,
                                         font=TEXT, height=12)
        self._entry_combo.pack(fill="x")

        self._gui_fields = ttk.Frame(parent)
        caption(self._gui_fields, "执行方式")
        self._policy_group = self._segment(self._gui_fields, self._policy, [
            ("case", "执行用例"), ("observe", "仅观察"), ("allow", "指定控件")])
        self._policy_group.pack(fill="x")
        self._case_fields = ttk.Frame(self._gui_fields)
        self._observe_fields = ttk.Frame(self._gui_fields)
        self._allow_fields = ttk.Frame(self._gui_fields)
        self._case_clear = caption(self._case_fields, "用例文件", "清除", self._clear_scenario)
        cases = ttk.Frame(self._case_fields)
        cases.pack(fill="x")
        self._case_edit = self._button(cases, "新建用例", self._open_editor, "Soft", "edit")
        self._case_edit.pack(side="left", padx=(0, 6))
        self._case_button = self._button(cases, "打开用例…", self._browse_scenario,
                                          "Outline", "folder", BODY, width=6)
        self._case_button.pack(side="right", fill="x", expand=True)
        self._case_hint = label(self._case_fields, "载入后可在右侧预览操作步骤。", font=SMALL, color=MUTED)
        self._case_hint.pack(anchor="w", pady=(6, 0))

        label(self._observe_fields, "记录目标窗口中的可见按钮和输入框。不会点击或输入，结束时将关闭本次启动的程序。",
              color=MUTED, wraplength=297, justify="left").pack(anchor="w", pady=(14, 0))
        caption(self._allow_fields, "允许控件的精确名称（逗号分隔）")
        ttk.Entry(self._allow_fields, textvariable=self._allowed_var, font=TEXT).pack(fill="x")
        caption(self._allow_fields, "输入框测试文本")
        ttk.Entry(self._allow_fields, textvariable=self._gui_text_var, font=TEXT).pack(fill="x")

        self._cli_fields = ttk.Frame(parent)
        self._seed_clear = caption(self._cli_fields, "UTF-8 文本种子", "清除", self._clear_seeds)
        self._button(self._cli_fields, "选择文件…", self._browse_seeds, "Soft", "report").pack(fill="x")
        label(self._cli_fields, textvariable=self._seed_files_var, font=SMALL,
              color=MUTED).pack(anchor="w", pady=(6, 0))
        self._parameters = ttk.Frame(parent)
        self._parameters.pack(fill="x", pady=(13, 0))
        separator(self._parameters).pack(fill="x", pady=(0, 9))
        values = ttk.Frame(self._parameters)
        values.pack(fill="x")
        values.columnconfigure((0, 1), weight=1, uniform="params")
        self._limit_label = label(values, "步骤数", font=SMALL)
        self._limit_label.grid(row=0, column=0, sticky="w")
        self._timeout_label = label(values, "启动超时（秒）", font=SMALL)
        self._timeout_label.grid(row=0, column=1, sticky="w", padx=(6, 0))
        self._limit_entry = ttk.Entry(values, width=6, textvariable=self._case_size, font=TEXT)
        self._limit_entry.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(5, 0))
        self._timeout_entry = ttk.Entry(values, width=6, textvariable=self._timeout_var, font=TEXT)
        self._timeout_entry.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(5, 0))
        self._advanced_btn = self._button(self._parameters, "更多参数…", self._advanced, "Link")
        self._advanced_btn.pack(anchor="e", pady=(4, 0))

    def _actions(self, settings):
        actions = ttk.Frame(settings)
        actions.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        actions.columnconfigure(1, weight=1)
        self._btn_inspect = self._button(actions, "检查控件", lambda: self._start(inspect_only=True),
                                         "Inspect", "inspect")
        self._btn_inspect.grid(row=0, column=0, sticky="ew", padx=(0, 9))
        self._btn_start = self._button(actions, "开始测试", self._start, "Primary", "play", PAPER)
        self._btn_start.grid(row=0, column=1, sticky="ew")
        self._btn_stop = self._button(actions, "停止测试", self._stop, "Danger", "stop", PAPER)
        self._btn_stop.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._btn_stop.grid_remove()

    def _overview(self, card):
        head = ttk.Frame(card)
        head.pack(fill="x")
        self._heading(head, "pulse", "运行概览").pack(side="left")
        self._state_label = label(head, "尚未开始", font=(FONT, -13, "bold"), color=MUTED, bg=PALE)
        self._state_label.configure(padx=10, pady=3)
        self._state_label.pack(side="left", padx=12)
        self._btn_summary = self._button(head, "查看报告", self._open_summary, "Outline", "report")
        self._btn_summary.pack(side="right")
        self._timer = label(head, "  00:00", color=MUTED, font=("Consolas", -15),
                            image=self._theme.icon("clock", MUTED, 16), compound="left")
        self._timer.pack(side="right", padx=16)
        stats = ttk.Frame(card)
        stats.pack(fill="x", pady=(15, 10))
        self._stats = {}
        for i, (key, caption) in enumerate((("progress", "执行进度"), ("result", "运行结论"),
                                             ("findings", "发现问题"), ("replay", "最近重放"))):
            col = i * 2
            if i:
                tk.Frame(stats, width=1, background=LINE).grid(row=0, column=col-1, sticky="ns", pady=4)
            stats.columnconfigure(col, weight=1, uniform="stats")
            value_box = ttk.Frame(stats)
            value_box.grid(row=0, column=col, sticky="ew", padx=(16 if i else 0, 0))
            label(value_box, caption, font=SMALL, color=MUTED).pack(anchor="w")
            value = label(value_box, "—", font=(FONT, -19, "bold"), color=INK)
            value.pack(anchor="w", pady=(3, 0))
            self._stats[key] = value
        rail = tk.Frame(card, height=7, background="#E6EDF7")
        rail.pack(fill="x")
        self._progress = tk.Frame(rail, background=BLUE)
        self._notice = label(card, "", color=MUTED, font=SMALL, anchor="w", justify="left")
        self._notice.pack(fill="x", pady=(10, 0))
        self._notice.bind("<Configure>", self._refresh_notice)

    def _table(self, parent, columns, *, fit_count=None):
        table = ttk.Frame(parent)
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        style = columns[0][0] + ".Treeview"
        tree = ttk.Treeview(table, columns=[col[0] for col in columns], show="headings",
                            selectmode="browse", height=1, style=style)
        # Choose an integral number of visible rows, including the last row after .see().
        def fit_rows(event):
            head = next((y for y in range(80) if tree.identify_region(8, y) != "heading"), 35)
            usable = event.height - (head or 35)
            if usable >= 28:
                rows = fit_count if fit_count and usable >= 26 * fit_count else max(1, round(usable / 38))
                row_height = min(47, usable // rows)
                if self._theme.style.lookup(style, "rowheight") != row_height:
                    self._theme.style.configure(style, rowheight=row_height)
        tree.bind("<Configure>", fit_rows)
        for key, title, width, stretch in columns:
            tree.heading(key, text=title, anchor="w")
            tree.column(key, width=width, stretch=stretch, minwidth=38, anchor="w")
        scroll = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=tree.xview)

        def adjust(bar, start, end):
            bar.set(start, end)
            if float(start) <= 0 and float(end) >= 1:
                if bar.winfo_manager():
                    bar.grid_remove()
            elif not bar.winfo_manager():
                bar.grid()

        tree.configure(yscrollcommand=lambda a, b: adjust(scroll, a, b),
                       xscrollcommand=lambda a, b: adjust(horizontal, a, b))
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        for tag, fg, bg in (("ok", GOOD, PAPER), ("error", BAD, "#FFF3F5"), ("active", BLUE, TINT),
                            ("even", BODY, "#F8FAFD"), ("odd", BODY, PAPER), ("muted", MUTED, PAPER)):
            tree.tag_configure(tag, foreground=fg, background=bg)
        return table, tree

    def _workspace(self, parent):
        tabs = ttk.Frame(parent)
        tabs.grid(row=0, column=0, sticky="ew", padx=14, pady=(1, 10))
        self._tabs = {}
        self._pages = {}
        for value, caption in (("steps", "执行步骤"), ("log", "实时日志"), ("bugs", "问题列表"),
                               ("controls", "控件快照")):
            b = ttk.Radiobutton(tabs, value=value, variable=self._tab, text=caption,
                                style="Tab.TRadiobutton", cursor="hand2")
            b.pack(side="left", padx=(0, 5))
            self._tabs[value] = b
            frame = ttk.Frame(parent)
            frame.grid(row=2, column=0, sticky="nsew", padx=16, pady=(10, 4))
            frame.grid_propagate(False)
            frame.columnconfigure(0, weight=1)
            frame.rowconfigure(1, weight=1)
            self._pages[value] = frame
        separator(parent).grid(row=1, column=0, sticky="ew")
        steps = self._pages["steps"]
        self._steps_title = label(steps, "", font=BOLD, color=INK, anchor="w")
        self._steps_title.grid(row=0, column=0, sticky="ew", pady=(2, 11), padx=5)
        stage_table, self._steps = self._table(steps, [
            ("n", "序号", 58, False), ("op", "操作", 103, False), ("control", "目标控件", 125, True),
            ("value", "输入 / 预期结果", 153, True), ("status", "步骤状态", 105, False)])
        stage_table.grid(row=1, column=0, sticky="nsew")
        self._steps_empty = self._welcome(steps)

        log = self._pages["log"]
        log.columnconfigure(0, weight=1)
        bar = ttk.Frame(log)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        label(bar, "运行事件", color=INK, font=BOLD).pack(side="left", padx=4)
        self._copy_btn = self._button(bar, "复制日志", self._copy_log, "Link")
        self._copy_btn.pack(side="right")
        self._log_text = tk.Text(log, bg="#102138", fg="#DEEBFF", font=("Consolas", -14), padx=14,
                                 pady=10, spacing3=5, state="disabled", width=1, height=1,
                                 insertbackground=PAPER, borderwidth=0, highlightthickness=0, wrap="char")
        for tag, fg in (("time", "#95ACC9"), ("error", "#FF9B9B"), ("good", "#57E2BA"), ("info", "#90BEFF")):
            self._log_text.tag_configure(tag, foreground=fg)
        sb = ttk.Scrollbar(log, command=self._log_text.yview)
        sb.grid(row=1, column=1, sticky="ns")
        self._log_text.configure(yscrollcommand=sb.set)
        self._log_text.grid(row=1, column=0, sticky="nsew")

        bugs = self._pages["bugs"]
        bar = ttk.Frame(bugs)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        label(bar, "选中问题可查看详情或重放", color=MUTED, font=SMALL).pack(side="left", padx=4)
        self._btn_replay = self._button(bar, "重放选中问题", self._replay_selected, "Soft", "replay")
        self._btn_replay.pack(side="right")
        self._btn_detail = self._button(bar, "问题详情", self._open_report, "Outline", "report")
        self._btn_detail.pack(side="right", padx=8)
        table, self._tree = self._table(bugs, [
            ("id", "编号", 75, False), ("kind", "问题类型", 120, False), ("title", "异常摘要", 160, True),
            ("step", "首次位置", 96, False), ("replay", "验证状态", 122, False)])
        table.grid(row=1, column=0, sticky="nsew")
        self._tree.bind("<<TreeviewSelect>>", self._select_finding)
        self._tree.bind("<Double-1>", self._open_report)
        self._tree.bind("<Return>", lambda _: self._open_report())
        self._bug_note = label(bugs, "暂无问题记录", color=BODY, font=BOLD, anchor="w")
        self._bug_note.grid(row=2, column=0, sticky="ew", padx=4, pady=(10, 6))
        self._trace = tk.Text(bugs, font=("Consolas", -14), bg="#142743", fg="#E5EEFF",
                              state="disabled", height=6, width=1, wrap="char", padx=12, pady=9,
                              highlightthickness=0, borderwidth=0, spacing3=2)
        self._trace.tag_configure("exception", foreground="#FFACB1")
        self._trace.grid(row=3, column=0, sticky="ew")
        self._trace.grid_remove()
        bugs.bind("<Configure>", self._size_trace)

        controls = self._pages["controls"]
        bar = ttk.Frame(controls)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self._btn_snapshot = self._button(bar, "快照目录", self._open_snapshot_dir, "Link")
        self._btn_snapshot.pack(side="right")
        self._btn_snapshot.state(["disabled"])
        self._pick_button = self._button(bar, "用此控件", self._pick_snapshot, "Soft", "edit")
        self._pick_button.pack(side="right")
        self._control_note = label(bar, "选择图形程序后，点击左下方的“检查控件”。", anchor="w",
                                   font=SMALL, color=MUTED)
        self._control_note.pack(side="left", padx=4)
        table, self._controls = self._table(controls, [
            ("window", "窗口", 92, True), ("name", "名称", 130, True), ("type", "类型", 96, False),
            ("id", "控件 ID", 78, False), ("parent", "父 ID", 67, False), ("actions", "可用操作", 103, True)])
        table.grid(row=1, column=0, sticky="nsew")
        self._controls.bind("<<TreeviewSelect>>", self._update_buttons)
        self._controls.bind("<Double-1>", self._pick_snapshot)
        self._controls.bind("<Return>", self._pick_snapshot)
        self._steps.bind("<Double-1>", self._edit_step)
        self._show_tab()

    def _welcome(self, parent):
        box = ttk.Frame(parent)
        box.grid(row=0, column=0, rowspan=2, sticky="nsew")
        box.rowconfigure((0, 4), weight=1)
        box.columnconfigure(0, weight=1)
        self._welcome_title = label(box, "选择待测程序", color=INK, font=(FONT, -21, "bold"),
                                    image=self._theme.tutorial_icon(), compound="top")
        self._welcome_title.grid(row=1, column=0)
        self._welcome_hint = label(box, "在左侧配置测试，或点击右上角的“载入示例”。", font=TEXT, color=MUTED)
        self._welcome_hint.grid(row=2, column=0, pady=(8, 23))
        self._demo_box = ttk.Frame(box)
        self._demo_box.grid(row=3, column=0, sticky="ew", padx=6)
        self._demo_box.columnconfigure((0, 1, 2), weight=1, uniform="demos")
        self._tiles = []
        for i, (name, desc, glyph, color, load) in enumerate((
                ("正常流程", "录入与筛选  /  14 步", "check", GOOD, lambda: self._load_demo(False)),
                ("异常流程", "空列表求均分  /  10 步", "warning", BAD, lambda: self._load_demo(True)),
                ("学生管理", "新增与编辑  /  30 步", "samples", BLUE, lambda: self._load_student("enroll")))):
            tile = ttk.Frame(self._demo_box, style="Note.TFrame", padding=(12, 16), takefocus=True, cursor="hand2")
            tile.grid(row=0, column=i, sticky="ew", padx=4)
            tile.columnconfigure(1, weight=1)
            label(tile, image=self._theme.icon(glyph, color, 23), bg=PALE).grid(row=0, column=0)
            label(tile, name, color=INK, bg=PALE, font=(FONT, -16, "bold")).grid(
                row=0, column=1, sticky="w", padx=9)
            label(tile, image=self._theme.icon("arrow", MUTED, 15), bg=PALE).grid(row=0, column=2)
            label(tile, desc, font=SMALL, color=MUTED, bg=PALE).grid(
                row=1, column=0, columnspan=3, sticky="w", pady=(9, 0))
            for widget in (tile, *tile.winfo_children()):
                widget.bind("<Button-1>", lambda _, action=load: action())
                widget.bind("<Enter>", lambda _, f=tile: self._highlight_sample(f, True))
                widget.bind("<Leave>", lambda _, f=tile: self._highlight_sample(f, False))
            tile.bind("<Return>", lambda _, action=load: action())
            tile.bind("<space>", lambda _, action=load: action())
            tile.bind("<FocusIn>", lambda _, f=tile: self._highlight_sample(f, True))
            tile.bind("<FocusOut>", lambda _, f=tile: self._highlight_sample(f, False))
            self._tiles.append(tile)
        return box

    def _highlight_sample(self, tile, on):
        tile.configure(style="Hover.TFrame" if on else "Note.TFrame")
        for part in tile.winfo_children():
            part.configure(bg=TINT if on else PALE)
