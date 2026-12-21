"""Visual layout for the case editor. All panels live inside the main window."""
import tkinter as tk
from tkinter import ttk

from app.presentation import DIRECTIONS
from app.ui_layout import label, separator
from app.ui_theme import BLUE, BODY, BOLD, FONT, INK, MUTED, NAVY, PALE, PAPER, SMALL, TEXT


class EditorView:
    def _button(self, parent, title, command, *args, **kwargs):
        return self.app._button(parent, title, command, *args, **kwargs)

    def _build(self, target):
        self._bar(target)
        self._footer()
        content = ttk.Frame(self, style="Body.TFrame", padding=(16, 0, 16, 12))
        content.pack(fill="both", expand=True)
        content.rowconfigure(0, weight=1)
        panels = []
        for col, (minimum, weight) in enumerate(((267, 28), (282, 24), (349, 48))):
            content.columnconfigure(col, minsize=minimum, weight=weight)
            box = ttk.Frame(content, style="Card.TFrame", padding=(14, 11, 14, 14))
            box.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 11, 0))
            box.grid_propagate(False)
            box.columnconfigure(0, weight=1)
            panels.append(box)
        self._library(panels[0])
        self._form_panel(panels[1])
        self._timeline_panel(panels[2])

    def _bar(self, target):
        bar = ttk.Frame(self, style="Header.TFrame", padding=(18, 12))
        bar.pack(fill="x")
        self.back_btn = self._button(bar, "返回测试", self.leave, "Nav", "back", "#DCE9FF")
        self.back_btn.pack(side="left")
        label(bar, "用例编辑器", color=PAPER, bg=NAVY, font=(FONT, -20, "bold")).pack(side="left", padx=16)
        self.use_btn = self._button(bar, "保存并使用", self.use_case, "HeaderPrimary", "check", PAPER)
        self.use_btn.pack(side="right")
        self.save_btn = self._button(bar, "另存为…", self.save_as, "Nav")
        self.save_btn.pack(side="right", padx=9)
        self.open_btn = self._button(bar, "打开…", self.open_file, "Nav", "folder", "#DCE9FF")
        self.open_btn.pack(side="right")
        self.new_btn = self._button(bar, "新建", self.new_case, "Nav", "plus", "#DCE9FF")
        self.new_btn.pack(side="right", padx=9)
        label(bar, target, bg=NAVY, color="#CBDCF6", font=TEXT, anchor="w").pack(side="left", fill="x", expand=True)

        row = ttk.Frame(self, style="Body.TFrame", padding=(19, 13, 17, 13))
        row.pack(fill="x")
        bg = self.app.cget("background")
        label(row, "用例名称", font=BOLD, color=INK, bg=bg).pack(side="left")
        self.name_entry = ttk.Entry(row, textvariable=self.case_name, font=TEXT, width=30)
        self.name_entry.pack(side="left", padx=11)
        self.redo_btn = self._button(row, "重做", lambda: self.change("redo"), "History")
        self.redo_btn.pack(side="right")
        self.undo_btn = self._button(row, "撤销", lambda: self.change("undo"), "History")
        self.undo_btn.pack(side="right", padx=(0, 7))
        self.saved_state = label(row, color=MUTED, bg=bg, font=SMALL, anchor="w")
        self.saved_state.pack(side="left", fill="x", expand=True, padx=4)

    def _footer(self):
        footer = ttk.Frame(self, padding=(18, 6))
        footer.pack(side="bottom", fill="x")
        self.report_btn = self._button(footer, "试跑报告", self.open_report, "Link", "report")
        self.report_btn.pack(side="right", padx=(10, 0))
        self.status = label(footer, "", font=TEXT, anchor="w", width=1)
        self.status.pack(side="left", fill="x", expand=True)
        self.status.bind("<Configure>", self.fit_notice)

    def _library(self, panel):
        panel.rowconfigure(3, weight=1)
        row = ttk.Frame(panel)
        row.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.app._heading(row, "inspect", "控件库").pack(side="left")
        self.capture_btn = self._button(row, "采集首页", self.capture_home, "Soft", "reload")
        self.capture_btn.pack(side="right")
        self.sources = ttk.Combobox(panel, font=TEXT, state="readonly", width=4, height=10)
        self.sources.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.sources.bind("<<ComboboxSelected>>", self.switch_source)
        search = ttk.Frame(panel)
        search.grid(row=2, column=0, sticky="ew", pady=(0, 9))
        search.columnconfigure(0, weight=1)
        self.search_box = ttk.Entry(search, textvariable=self.query, font=TEXT, width=1)
        self.search_box.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.placeholder = label(self.search_box, "搜索名称或 ID", color=MUTED, font=SMALL, cursor="xterm", anchor="w")
        self.placeholder.bind("<Button-1>", lambda _: self.search_box.focus_set())
        self.search_box.bind("<FocusIn>", self.hint)
        self.search_box.bind("<FocusOut>", self.hint)
        self.search_box.bind("<Escape>", lambda _: self.query.set(""))
        self.types = ttk.Combobox(search, width=8, font=SMALL, state="readonly", height=12)
        self.types.grid(row=0, column=1, sticky="ew")
        self.types.bind("<<ComboboxSelected>>", self.refilter)
        table, self.controls = self.app._table(panel, [
            ("lib_caption", "名称 / ID", 97, True), ("type", "类型", 64, False),
            ("action", "主要操作", 77, False)])
        table.grid(row=3, column=0, sticky="nsew")
        self.controls.bind("<<TreeviewSelect>>", self.select_control)
        self.controls.bind("<Return>", lambda _: self.commit_btn.invoke())
        self.library_empty = self._empty(panel, 3, "inspect", "还没有控件")
        self.library_count = label(panel, color=MUTED, font=SMALL, anchor="w", width=1)
        self.library_count.grid(row=4, column=0, sticky="ew", pady=(9, 0))

    def _form_panel(self, panel):
        panel.rowconfigure(1, weight=1)
        row = ttk.Frame(panel)
        row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.form_title = self.app._heading(row, "settings", "步骤设置")
        self.form_title.pack(side="left", pady=5)
        self.cancel_btn = self._button(row, "取消编辑", self.clear_form, "Link")
        self.cancel_btn.pack(side="right")
        form = self.form = ttk.Frame(panel)
        form.grid(row=1, column=0, sticky="nsew")
        form.columnconfigure(0, weight=1)
        form.rowconfigure(5, weight=1)
        summary = ttk.Frame(form, style="Note.TFrame", padding=(10, 6))
        summary.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        summary.columnconfigure(1, weight=1)
        self.kind_label = label(summary, color=BLUE, bg=PALE, font=BOLD, anchor="w")
        self.kind_label.grid(row=0, column=0, sticky="w")
        self.control_name = label(summary, bg=PALE, color=INK, font=BOLD, anchor="w", width=1)
        self.control_name.grid(row=0, column=1, sticky="ew", padx=(7, 0))
        row = ttk.Frame(form)
        row.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        label(row, "定位条件", font=BOLD, color=INK).pack(side="left")
        self.unique = label(row, font=SMALL, color=MUTED)
        self.unique.pack(side="right")
        self.boxes, self.captions = {}, {}
        fields = ttk.Frame(form)
        fields.grid(row=2, column=0, sticky="ew")
        fields.columnconfigure(1, weight=1)
        icon = self.app._theme.icon
        images = (icon("unchecked", "#A3B4CD", 17), "disabled selected", icon("checked", MUTED, 17),
                  "disabled", icon("unchecked", "#D3DEEB", 17), "selected", icon("checked", BLUE, 17))
        for i, (key, title) in enumerate((("automation_id", "控件 ID"), ("name", "名称"),
                                          ("window_name", "窗口"), ("parent_id", "父 ID"),
                                          ("class_name", "类名"))):
            check = self.boxes[key] = ttk.Checkbutton(fields, text=" " + title, image=images, compound="left",
                                                      style="Field.TCheckbutton", variable=self.flags[key], cursor="hand2")
            check.grid(row=i, column=0, sticky="w", pady=1)
            value = self.captions[key] = label(fields, color=BODY, font=SMALL, anchor="w", width=1)
            value.grid(row=i, column=1, sticky="ew", padx=(7, 0))
        separator(form).grid(row=3, column=0, sticky="ew", pady=6)
        pair = ttk.Frame(form)
        pair.grid(row=4, column=0, sticky="ew")
        pair.columnconfigure(0, weight=1)
        label(pair, "操作或断言", font=BOLD, color=INK).grid(row=0, column=0, sticky="w", pady=(0, 5))
        label(pair, "超时（秒）", font=BOLD, color=INK).grid(row=0, column=1, sticky="w", pady=(0, 5))
        self.operation = ttk.Combobox(pair, state="readonly", font=TEXT, width=6, height=8)
        self.operation.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.operation.bind("<<ComboboxSelected>>", self.choose_op)
        self.seconds = ttk.Entry(pair, textvariable=self.timeout, width=7, font=TEXT)
        self.seconds.grid(row=1, column=1, sticky="ew")
        extra = ttk.Frame(form)
        extra.grid(row=5, column=0, sticky="nsew", pady=(5, 0))
        extra.columnconfigure(0, weight=1)
        self.value_label = label(extra, font=BOLD, color=INK)
        self.value_label.grid(row=0, column=0, sticky="w", pady=(0, 5))
        self.current_btn = self._button(extra, "用当前值", self.fill_current, "Link")
        self.current_btn.grid(row=0, column=0, sticky="e")
        self.value_entry = ttk.Entry(extra, font=TEXT, width=5, textvariable=self.value)
        self.value_entry.grid(row=1, column=0, sticky="ew")
        self.direction_box = ttk.Combobox(extra, state="readonly", font=TEXT, values=list(DIRECTIONS.values()))
        self.direction_box.grid(row=1, column=0, sticky="ew")
        self.direction_box.bind("<<ComboboxSelected>>", self.refresh)
        self.op_help = label(extra, color=MUTED, font=SMALL, anchor="w", justify="left", wraplength=225)
        self.op_help.grid(row=2, column=0, sticky="ew", pady=(5, 0))
        extra.bind("<Configure>", self.fit_help)
        self.commit_btn = self._button(panel, "添加步骤", self.submit, "Primary", "plus", PAPER)
        self.commit_btn.grid(row=2, column=0, sticky="ew", pady=(7, 0))
        self.form_empty = self._empty(panel, 1, "settings", "选择一个控件")

    def _timeline_panel(self, panel):
        panel.rowconfigure(1, weight=1)
        row = ttk.Frame(panel)
        row.grid(row=0, column=0, sticky="ew", pady=(0, 7))
        self.step_title = self.app._heading(row, "list", "用例步骤")
        self.step_title.pack(side="left")
        self.preview_btn = self._button(row, "JSON 预览", self.toggle_preview, "Link")
        self.preview_btn.pack(side="right")
        table, self.steps = self.app._table(panel, [
            ("seq", "序号", 51, False), ("op", "操作", 82, False),
            ("control", "目标控件", 88, True), ("value", "输入 / 预期", 90, True)])
        self.step_table = table
        table.grid(row=1, column=0, sticky="nsew")
        self.steps.bind("<<TreeviewSelect>>", self.select_step)
        self.steps.bind("<Double-1>", self.edit_selected)
        self.steps.bind("<Return>", self.edit_selected)
        self.steps.bind("<Delete>", lambda _: self.change("delete"))
        self.steps_empty = self._empty(panel, 1, "list", "添加第一个步骤")
        self.code_frame = ttk.Frame(panel)
        self.code_frame.grid(row=1, column=0, sticky="nsew")
        self.code_frame.columnconfigure(0, weight=1)
        self.code_frame.rowconfigure(0, weight=1)
        self.code = tk.Text(self.code_frame, wrap="char", background="#11233F", foreground="#D8E9FF",
                            height=1, width=1, relief="flat", font=("Consolas", -14), padx=11, pady=10,
                            state="disabled", selectbackground="#34588B", selectforeground="white")
        self.code.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self.code_frame, command=self.code.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.code.configure(yscrollcommand=scroll.set)
        self.code_frame.grid_remove()
        row = ttk.Frame(panel)
        row.grid(row=2, column=0, sticky="ew", pady=(8, 5))
        row.columnconfigure(tuple(range(5)), weight=1, uniform="ops")
        self.action_buttons = {}
        for i, (key, title, action) in enumerate((
                ("up", "上移", lambda: self.change("up")), ("down", "下移", lambda: self.change("down")),
                ("edit", "编辑", self.edit_selected), ("copy", "复制", lambda: self.change("copy")),
                ("delete", "删除", lambda: self.change("delete")))):
            button = self.action_buttons[key] = self._button(row, title, action, "Outline", width=2)
            button.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 4, 0))
        self.progress = label(panel, color=MUTED, font=SMALL, anchor="w", width=1)
        self.progress.grid(row=3, column=0, sticky="ew", pady=(3, 9))
        self.trial_btn = self._button(panel, "试跑并采集", self.try_prefix, "Inspect", "play")
        self.trial_btn.grid(row=4, column=0, sticky="ew")
        self.stop_btn = self._button(panel, "停止试跑", self.stop, "Danger", "stop", PAPER)
        self.stop_btn.grid(row=4, column=0, sticky="ew")
        self.stop_btn.grid_remove()

    def _empty(self, panel, row, glyph, title):
        box = ttk.Frame(panel)
        box.grid(row=row, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure((0, 4), weight=1)
        label(box, image=self.app._theme.icon(glyph, BLUE, 30)).grid(row=1, column=0)
        box.title = label(box, title, color=INK, font=(FONT, -16, "bold"))
        box.title.grid(row=2, column=0, pady=(8, 6))
        box.note = label(box, color=MUTED, font=SMALL, justify="center", wraplength=211)
        box.note.grid(row=3, column=0)
        return box
