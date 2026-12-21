"""Build GUI cases from inspected controls in the existing Tk workspace."""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.gui_campaign import GuiCampaign
from app.gui_scenarios import load_scenario
from app.presentation import CONTROL_LABELS, DIRECTIONS, control_label, step_value
from app.scenario_editor import (EDITOR_OPS, FIELDS, Snapshot, Timeline, case_data, check_selection,
                                 filter_controls, library_order, make_step, matches, operations,
                                 primary_action, save_case, suggest_selector, valid_field)
from app.ui_editor_layout import EditorView
from app.ui_theme import AMBER, BAD, BLUE, GOOD, MUTED, PALE, PAPER, TEXT

HELP = {
    "wait": "等待唯一匹配的控件出现在界面中。",
    "assert_text": "精确比对控件名称，留空表示期望空文本。",
    "assert_value": "只读选中输入框的实际值。手动填写预期，留空表示期望空值。",
    "assert_selected": "读取条目或标签页的选中状态。填写“已选中”或“未选中”。",
    "invoke": "调用一次控件的点击操作。",
    "set_text": "替换输入框的内容。留空可清空原内容。",
    "expand": "展开后试跑到这一步，采集下拉选项。",
    "select": "选中这一项。下拉选项需要先展开。",
    "collapse": "收起已展开的列表。",
    "scroll": "按所选方向滚动一行。",
}


class CaseEditor(EditorView, ttk.Frame):
    def __init__(self, app, entry_name, scenario, path, snapshots, folder, control_index=None, step_index=None):
        super().__init__(app, style="Body.TFrame")
        self.app = app
        self.folder = folder
        self.examples = folder.parent.parent / "scenarios"
        self.snapshots = snapshots
        self.available = []
        self.job = self.report = None
        self.preview = False
        self._loading = True
        self._control = self._source = self._edit = self._initial = None
        self._notice = ""
        self._closing = False
        self.case_name = tk.StringVar(self)
        self.query = tk.StringVar(self)
        self.timeout = tk.StringVar(self, "5")
        self.value = tk.StringVar(self)
        self.flags = {key: tk.BooleanVar(self) for key in FIELDS}
        self._build(entry_name)
        self._rows = {self.controls: {}, self.steps: {}}
        for table in self._rows:
            table.bind("<Configure>", lambda event: self.fit_table(event.widget), add="+")
            table.bind("<ButtonRelease-1>", lambda event: self.fit_table(event.widget), add="+")
        self._traces = [(var, var.trace_add("write", self.refresh))
                        for var in (self.case_name, self.timeout, self.value, *self.flags.values())]
        self._traces.append((self.query, self.query.trace_add("write", self.refilter)))
        self.load(scenario, path)
        if control_index is not None and self.available:
            self.pick(control_index)
        if step_index is not None and step_index < len(self.timeline.steps):
            self.mark_step(step_index)
            self.edit_selected()

    def destroy(self):
        # A bound trace keeps the editor alive, and a worker may collect the widget cycle later.
        for var, key in self._traces:
            var.trace_remove("write", key)
        self._traces.clear()
        super().destroy()
        self.flags.clear()
        self.case_name = self.query = self.timeout = self.value = None

    def load(self, scenario=None, path=None):
        self._loading = True
        self.preview = False
        self.report = None
        self.path = path
        self.timeline = Timeline(scenario.steps if scenario else ())
        self.case_name.set(scenario.name if scenario else "新建用例")
        self.original = (self.case_name.get(), self.timeline.steps)
        self._loading = False
        self.clear_form()
        self.show_sources()
        self.draw_steps()
        self.tell("双击步骤修改。选中一步试跑，可采集执行到该步后的控件。" if scenario else
                  "选择一个控件，再设置操作或断言。" if self.available else
                  "先点“采集首页”获取目标程序的控件。采集前会请你确认启动。")

    def tell(self, message, color=MUTED):
        self._notice = " ".join(str(message).splitlines())
        self.status.configure(fg=color)
        self.fit_notice()

    def fit_notice(self, *_):
        width = max(150, self.status.winfo_width() - 4)
        self.status.configure(text=self._shorten(self._notice, width))

    def _shorten(self, text, width):
        def fits(value):
            return int(self.tk.call("font", "measure", TEXT, value)) <= width
        if fits(text):
            return text
        start, end = 0, len(text)
        while start < end:
            mid = (start + end + 1) // 2
            if fits(text[:mid] + "…"):
                start = mid
            else:
                end = mid - 1
        return text[:start] + "…"

    def fit_table(self, table):
        # Keep raw labels separate; a larger window must restore the full text.
        widths = [table.column(col, "width") - 10 for col in table["columns"]]
        for iid, cells in self._rows[table].items():
            table.item(iid, values=[self._shorten(text, width) for text, width in zip(cells, widths)])

    def fit_help(self, event):
        if event.width > 40:
            self.op_help.configure(wraplength=event.width - 2)

    def hint(self, *_):
        if self.query.get() or self.focus_get() == self.search_box:
            self.placeholder.place_forget()
        else:
            self.placeholder.configure(bg=PAPER if self.current_source is not None else PALE)
            self.placeholder.place(x=8, rely=.5, anchor="w", relwidth=.87)

    @property
    def dirty(self):
        return (self.case_name.get(), self.timeline.steps) != self.original

    def _form_values(self):
        op = self._op()
        return (self._selector(), self.operation.get(), self.timeout.get(),
                self.value.get() if op in ("set_text", "assert_text", "assert_value", "assert_selected") else None,
                self.direction_box.current() if op == "scroll" else None)

    @property
    def pending(self):
        return self._initial is not None and self._initial != self._form_values()

    def _ready(self, *, require_committed=False):
        if self.job:
            return False
        if self.pending or (require_committed and self._control is not None and self._edit is None):
            self.tell("步骤设置尚未提交，请先添加或更新步骤，也可点“取消”放弃修改。", AMBER)
            return False
        return True

    def _discard(self):
        if self.job:
            return False
        if not self.pending and not self.dirty:
            return True
        return messagebox.askyesno("放弃更改", "用例或当前步骤有未保存的更改。放弃这些更改？",
                                   parent=self.app, default="no")

    def leave(self, close_app=False):
        if self.job:
            if close_app and messagebox.askyesno("停止试跑", "试跑尚未结束。停止并在检查未保存内容后关闭？",
                                                 parent=self.app, default="no"):
                self._closing = True
                self.stop()
            return
        if not self._discard():
            return
        if close_app:
            self.app.destroy()
        else:
            self.app._leave_editor()

    def new_case(self):
        if self._discard():
            self.load()
            self.name_entry.focus_set()
            self.name_entry.selection_range(0, "end")

    def open_file(self):
        if self.job:
            return
        path = filedialog.askopenfilename(title="打开用例", parent=self.app,
                                          initialdir=self.folder if self.folder.exists() else self.examples,
                                          filetypes=[("图形用例", "*.json")])
        if not path:
            return
        try:
            case = load_scenario(Path(path))
        except (ValueError, OSError) as exc:
            self.tell(f"无法打开用例。{exc}", BAD)
            return
        if self._discard():
            self.load(case, Path(path))

    def save_as(self):
        if not self._ready(require_committed=True):
            return
        try:
            case = self.timeline.scenario(self.case_name.get())
            self.folder.mkdir(parents=True, exist_ok=True)
            path = filedialog.asksaveasfilename(title="另存用例", parent=self.app, initialdir=self.folder,
                                                confirmoverwrite=True, defaultextension=".json",
                                                filetypes=[("图形用例", "*.json")])
            if not path:
                return
            file = Path(path)
            if file.resolve().parent == self.examples.resolve() and file.exists():
                raise ValueError("该文件是随项目提供的示例，请另选文件名或位置。")
            self.path = save_case(case, self.folder, destination=file)
        except (ValueError, OSError) as exc:
            self.tell(f"未能保存。{exc}", BAD)
            return
        self.original = (case.name, case.steps)
        self.refresh()
        self.tell(f"已保存到 {self.path}", GOOD)

    def use_case(self):
        if not self._ready(require_committed=True):
            return
        try:
            case = self.timeline.scenario(self.case_name.get())
            # Never overwrite a loaded example or a file changed in another editor.
            current = None
            if not self.dirty and self.path:
                try:
                    current = load_scenario(self.path)
                except (ValueError, OSError):
                    pass  # The original file can change while this editor is open.
            if current != case:
                self.path = save_case(case, self.folder)
        except (ValueError, OSError) as exc:
            self.tell(f"未能保存，请检查设置或另存为新文件。{exc}", BAD)
            return
        self.app._leave_editor(self.path)

    @property
    def current_source(self):
        index = self.sources.current()
        return self.available[index] if 0 <= index < len(self.available) else None

    def show_sources(self, prefer=None):
        self.available = [s for s in self.snapshots if s.applies_to(self.timeline.steps)]
        self.sources.configure(values=[f"{s.label}　·　{len(s.controls)} 个控件" for s in self.available])
        if self.available:
            index = self.available.index(prefer) if prefer in self.available else 0
            self.sources.current(index)
        else:
            self.sources.set("尚未采集控件")
        self._shown = self.current_source
        self._populate_source()

    def switch_source(self, *_):
        if not self._ready():
            if self._shown in self.available:
                self.sources.current(self.available.index(self._shown))
            return
        self._shown = self.current_source
        if self._edit is None:
            self.clear_form()
        self._populate_source()
        self.refresh()

    def _populate_source(self):
        source = self.current_source
        kinds = sorted({c["control_type"] for c in source.controls}) if source else []
        self._categories = ["all", "active", *kinds]
        self.types.configure(values=["全部类型", "可操作", *(CONTROL_LABELS.get(k, k) for k in kinds)])
        self.types.current(0)
        self.query.set("")

    def refilter(self, *_):
        if self._loading:
            return
        self.hint()
        self.controls.delete(*self.controls.get_children())
        source = self.current_source
        items = source.controls if source else []
        category = self._categories[max(0, self.types.current())]
        hits = sorted(filter_controls(items, self.query.get(), category), key=library_order)
        self._rows[self.controls].clear()
        for pos, (i, control) in enumerate(hits):
            kind = control["control_type"]
            title = control["name"] or control["automation_id"] or "（未命名）"
            self._rows[self.controls][str(i)] = (title, CONTROL_LABELS.get(kind, kind), primary_action(control) or "仅检查")
            self.controls.insert("", "end", iid=str(i), tags=("odd" if pos % 2 == 0 else "even",))
        self.fit_table(self.controls)
        if hits:
            self.library_empty.grid_remove()
        else:
            self.library_empty.grid()
            self.library_empty.tkraise()
            self.library_empty.title.configure(text="没有匹配项" if items else "还没有控件")
            self.library_empty.note.configure(text="请修改关键词或类型筛选。" if items else
                                              "点击上方“采集首页”，读取当前程序的可见控件。")
        self._count_label = f"显示 {len(hits)} / {len(items)}　·　可搜索名称、类型或 ID"
        self.library_count.configure(text=self._count_label)

    def pick(self, index):
        if self.controls.exists(str(index)):
            self.controls.selection_set(str(index))
            self.controls.focus(str(index))
            self.controls.see(str(index))
            self.select_control()

    def select_control(self, *_):
        rows = self.controls.selection()
        if not rows or self.job:
            return
        index = int(rows[0])
        source = self.current_source
        if source is None or index >= len(source.controls):
            return
        control = source.controls[index]
        if self._control is control:
            return
        if not self._ready():
            self.controls.selection_remove(*rows)
            return
        editing = self._edit
        old = self.timeline.steps[editing] if editing is not None else None
        keep = old if old and old.op in operations(control) else None
        initial = self._initial
        self.setup_form(control, source, suggest_selector(control, source.controls), original=keep, index=editing)
        if editing is not None:
            self._initial = initial
            self.refresh()
        if self.problem:
            self.tell(self.problem, AMBER)
        elif editing is not None:
            self.tell(f"已更换第 {editing+1} 步的目标，请确认操作和参数，再点“更新第 {editing+1} 步”。")
        else:
            self.tell("设置操作和等待上限后，点击“添加步骤”。")

    def _op(self):
        return self._operations[self.operation.current()]

    def _selector(self):
        return {"control_type": self._control["control_type"],
                **{key: self._control[key] for key in FIELDS if self.flags[key].get()}}

    def clear_form(self):
        self._control = self._source = self._edit = self._initial = None
        self.form_title.configure(text="  步骤设置")
        self.cancel_btn.pack_forget()
        self.form.grid_remove()
        self.form_empty.note.configure(text="从左侧选取目标，或双击右侧的已有步骤进行编辑。")
        self.form_empty.grid()
        self.form_empty.tkraise()
        self.controls.selection_remove(*self.controls.selection())
        self.library_count.configure(text=getattr(self, "_count_label", ""))
        self.commit_btn.configure(text="  添加步骤")
        self.refresh()

    def setup_form(self, control, source, selector, *, original=None, index=None):
        self._loading = True
        self._control, self._source, self._edit = control, source, index
        self.form_empty.grid_remove()
        self.form.grid()
        self.form_title.configure(text="  步骤设置" if index is None else f"  编辑第 {index + 1} 步")
        self.cancel_btn.configure(text="取消" if index is None else "取消编辑")
        self.cancel_btn.pack(side="right")
        self.commit_btn.configure(text="  添加步骤" if index is None else f"  更新第 {index + 1} 步")
        kind = control["control_type"]
        self.kind_label.configure(text=CONTROL_LABELS.get(kind, kind))
        self.control_name.configure(text=control.get("name") or control.get("automation_id")
                                    or control.get("class_name") or "未命名")
        if source:
            parent = control.get("parent_id")
            if parent:
                self.library_count.configure(text="父 ID　" + parent)
            elif control.get("automation_id"):
                self.library_count.configure(text="控件 ID　" + control["automation_id"])
            else:
                self.library_count.configure(text=control.get("window_name") or self._count_label)
        for key, flag in self.flags.items():
            value = control.get(key, "")
            if key == "class_name":
                for widget in (self.boxes[key], self.captions[key]):
                    if value:
                        widget.grid()
                    else:
                        widget.grid_remove()
            flag.set(key in selector)
            self.app._set_enabled(self.boxes[key], valid_field(value) and source is not None)
            self.captions[key].configure(text=value or "—", fg=BLUE if flag.get() else MUTED)
        self._operations = operations(control)
        if original and original.op not in self._operations:
            self._operations.insert(0, original.op)
        self.operation.configure(values=[EDITOR_OPS[op] for op in self._operations])
        self.operation.current(self._operations.index(original.op) if original else 0)
        self.timeout.set(f"{original.timeout:g}" if original else "5")
        self.direction_box.current(list(DIRECTIONS).index(original.direction) if original and original.direction else 1)
        self._typed = {}
        self._last_op = None
        if original and original.text is not None:
            self._typed[original.op] = original.text
        self.choose_op()
        self._loading = False
        self._initial = self._form_values()
        self.refresh()

    def choose_op(self, *_):
        if self._control is None:
            return
        op = self._op()
        if self._last_op:
            self._typed[self._last_op] = self.value.get()
        self._last_op = op
        self.op_help.configure(text=HELP[op])
        for part in (self.value_label, self.current_btn, self.value_entry, self.direction_box):
            part.grid_remove()
        if op in ("set_text", "assert_text", "assert_value", "assert_selected"):
            self.value_label.configure(text={"set_text": "输入内容", "assert_text": "预期文本",
                                             "assert_value": "预期输入框值", "assert_selected": "预期选中状态"}[op])
            self.value_label.grid()
            self.value_entry.grid()
            if op == "assert_text" and self._source:
                self.current_btn.grid()
            default = self._control.get("name", "") if op == "assert_text" and self._source else ""
            if op == "assert_selected":
                default = "已选中"
            self.value.set(self._typed.get(op, default))
            self.value_entry.xview_moveto(0)
        elif op == "scroll":
            self.value_label.configure(text="滚动方向")
            self.value_label.grid()
            self.direction_box.grid()
        self.refresh()

    def fill_current(self):
        if self._control is not None:
            self.value.set(self._control.get("name", ""))

    def _step(self):
        target = self._selector()
        op = self._op()
        if self._source:
            check_selection(self._control, target, self._source.controls, op)
        return make_step(op, target, self.timeout.get(), self.value.get(),
                         list(DIRECTIONS)[self.direction_box.current()])

    def submit(self):
        if self.job or self._control is None:
            return
        try:
            step = self._step()
            old = self._edit
            self.timeline.put(step, old)
        except ValueError as exc:
            self.tell(exc, BAD)
            return
        index = old if old is not None else len(self.timeline.steps) - 1
        self.after_change(index)
        self.tell(f"已{'更新' if old is not None else '添加'}第 {index + 1} 步。"
                  "可继续选控件，或试跑至此步采集后续界面。", GOOD)

    def selected_step(self):
        rows = self.steps.selection()
        return int(rows[0]) if rows else None

    def mark_step(self, index):
        if index is not None and self.steps.exists(str(index)):
            self.steps.selection_set(str(index))
            self.steps.focus(str(index))
            self.steps.see(str(index))

    def select_step(self, *_):
        self.refresh()
        index = self.selected_step()
        if index is not None and not self.job and index < len(self.timeline.steps):
            step = self.timeline.steps[index]
            target = control_label(step.target)
            self.progress.configure(text=f"第 {index + 1} 步  ·  {EDITOR_OPS[step.op]}  ·  {target}", fg=BLUE)

    def resolve(self, step, index):
        for source in reversed(self.available):
            if len(source.prefix) > index:
                continue
            hits = [c for c in source.controls if matches(c, step.target)]
            if len(hits) == 1 and step.op in operations(hits[0]):
                return hits[0], source
        return dict(step.target), None

    def edit_selected(self, event=None):
        if not self._ready():
            return
        index = self.selected_step()
        if event is not None and event.num == 1:
            item = self.steps.identify_row(event.y)
            index = int(item) if item else None
            self.mark_step(index)
        if index is None:
            return
        step = self.timeline.steps[index]
        control, source = self.resolve(step, index)
        if source:
            self.sources.current(self.available.index(source))
            self._shown = source
            self._populate_source()
        self.setup_form(control, source, step.target, original=step, index=index)
        if source:
            self.pick(source.controls.index(control))
            self.tell(f"正在修改第 {index+1} 步。可从“{source.label}”改选控件。")
        else:
            self.tell("保留原定位。要查看该步的可用控件，请先采集首页或试跑至上一步。", AMBER)

    def change(self, operation):
        if not self._ready():
            return
        index = self.selected_step()
        try:
            if operation == "undo":
                self.timeline.undo()
            elif operation == "redo":
                self.timeline.redo()
            elif index is None:
                return
            elif operation == "delete":
                self.timeline.delete(index)
            elif operation == "copy":
                index = self.timeline.duplicate(index)
            else:
                index = self.timeline.move(index, -1 if operation == "up" else 1)
        except ValueError as exc:
            self.tell(exc, BAD)
            return
        if index is not None:
            index = min(index, len(self.timeline.steps) - 1)
        self.after_change(index)
        self.tell("步骤已调整，可撤销上次更改。已变化的步骤需要重新试跑才能采集对应界面。")

    def after_change(self, index):
        source = self.current_source
        self.clear_form()
        if self.available != [s for s in self.snapshots if s.applies_to(self.timeline.steps)]:
            self.show_sources(source)
        self.draw_steps(index)

    def draw_steps(self, index=None):
        self.steps.delete(*self.steps.get_children())
        for i in range(len(self.timeline.steps)):
            self.steps.insert("", "end", iid=str(i), tags=("even" if i % 2 else "odd",))
        self.label_steps()
        self.steps_empty.note.configure(text="选好目标和操作后，点击中间的“添加步骤”。")
        self.progress.configure(text="选中步骤可试跑至该步，双击可编辑。", fg=MUTED)
        self.mark_step(index)
        self.refresh()

    def label_steps(self):
        self._rows[self.steps].clear()
        for i, step in enumerate(self.timeline.steps):
            control, _ = self.resolve(step, i)
            title = step.target.get("name") or step.target.get("class_name") or ("#" + step.target["automation_id"])
            if step.op not in ("assert_text", "assert_value", "wait") and control.get("name"):
                title = control["name"]
            self._rows[self.steps][str(i)] = (f" {i+1:02d}", EDITOR_OPS[step.op], title, step_value(step))
        self.fit_table(self.steps)

    def toggle_preview(self):
        self.preview = not self.preview
        self.refresh()

    def refresh(self, *_):
        if self._loading:
            return
        count = len(self.timeline.steps)
        idle = not self.job
        index = self.selected_step()
        enable = self.app._set_enabled
        self.step_title.configure(text=f"  用例步骤  {count} / 30")
        self.saved_state.configure(text="未保存" if self.dirty or self.pending else
                                   self.path.name if self.path else "新用例",
                                   fg=AMBER if self.dirty or self.pending else MUTED)
        for widget in (self.back_btn, self.new_btn, self.open_btn, self.name_entry, self.capture_btn):
            enable(widget, idle)
        for widget in (self.save_btn, self.use_btn):
            enable(widget, idle and count)
        enable(self.undo_btn, idle and self.timeline.can_undo)
        enable(self.redo_btn, idle and self.timeline.can_redo)
        enable(self.report_btn, idle and self.report and self.report.is_file())
        enable(self.sources, idle and self.available)
        for widget in (self.types, self.search_box):
            enable(widget, idle and self.current_source is not None)
        for key, button in self.action_buttons.items():
            ok = index is not None and not self.preview and idle
            if ok:
                ok = ((key != "up" or index > 0) and (key != "down" or index < count - 1)
                      and (key != "copy" or count < 30))
            enable(button, ok)
        self.problem = ""
        if self._control is not None:
            for key, flag in self.flags.items():
                enable(self.boxes[key], idle and self._source is not None and valid_field(self._control.get(key)))
                self.captions[key].configure(fg=BLUE if flag.get() else MUTED)
            try:
                self._step()
                if self._edit is None and count >= 30:
                    raise ValueError("已达 30 步，请先删除步骤或新建用例。")
            except ValueError as exc:
                self.problem = str(exc)
            self.unique.configure(text="请检查设置" if self.problem else
                                  "唯一匹配" if self._source else "原定位", fg=BAD if self.problem else GOOD)
            help_text = HELP[self._op()]
            if self._op() == "assert_text":
                if self.flags["name"].get():
                    help_text = "按名称定位时，文本变化可能导致等待超时。优先使用控件 ID。"
                elif self._control["control_type"] == "Edit":
                    help_text = "比对输入框的可访问名称，输入的内容可能与它不同。"
            self.op_help.configure(text=self.problem or help_text, fg=BAD if self.problem else MUTED)
        for widget in (self.operation, self.seconds, self.value_entry, self.direction_box, self.current_btn, self.cancel_btn):
            enable(widget, idle)
        enable(self.commit_btn, idle and self._control and not self.problem)
        if idle:
            self.stop_btn.grid_remove()
            self.trial_btn.grid()
            n = count if self.preview or index is None else index+1
            self.trial_btn.configure(text=f"  试跑至第 {n} 步并采集" if n else "  试跑并采集")
            enable(self.trial_btn, count)
        else:
            self.trial_btn.grid_remove()
            self.stop_btn.grid()
        self.preview_btn.configure(text="返回步骤" if self.preview else "JSON 预览")
        if self.preview:
            self.code_frame.grid()
            self.code_frame.tkraise()
            self.code.configure(state="normal")
            pos = self.code.yview()[0]
            self.code.delete("1.0", "end")
            payload = case_data(self.case_name.get(), self.timeline.steps)
            self.code.insert("1.0", json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
            self.code.configure(state="disabled")
            self.code.yview_moveto(pos)
        else:
            self.code_frame.grid_remove()
            if count:
                self.steps_empty.grid_remove()
            else:
                self.steps_empty.grid()
                self.steps_empty.tkraise()

    def capture_home(self):
        if self._ready(require_committed=True):
            self.app._start(inspect_only=True, editor=self)

    def try_prefix(self):
        if not self._ready(require_committed=True):
            return
        index = None if self.preview else self.selected_step()
        try:
            case = self.timeline.scenario(self.case_name.get(), None if index is None else index + 1)
        except ValueError as exc:
            self.tell(exc, BAD)
            return
        self.app._start(editor=self, prefix=case)

    def start_trial(self, target, config, storage, scenario):
        """The workspace validated the target and obtained explicit launch confirmation."""
        self.clear_form()
        self.report = None
        self._captured = []
        self._prefix = scenario.steps if scenario else ()
        for i in range(len(self.timeline.steps)):
            self.steps.item(str(i), tags=("muted",))
        self.progress.configure(text="正在启动目标窗口…", fg=BLUE)
        self.job = GuiCampaign(target, config, storage, scenario=scenario, inspect_only=scenario is None,
                               capture_after=scenario is not None, on_event=self.app._post(self._event),
                               on_state=self.app._post(self._state), on_controls=self.app._post(self._collect))
        self.app._set_enabled(self.stop_btn, True)
        self.refresh()
        self.tell("正在采集启动界面…" if not scenario else f"正在试跑前 {len(self._prefix)} 步，成功后采集控件。", BLUE)
        self.job.start()

    def _collect(self, controls):
        self._captured = controls

    def _event(self, event):
        if event["kind"] == "scenario_step_started":
            i = event["step"]
            self.steps.item(str(i-1), tags=("active",))
            self.steps.see(str(i-1))
            self.progress.configure(text=f"试跑  {i} / {len(self._prefix)}　·　{EDITOR_OPS[self._prefix[i-1].op]}")
        elif event["kind"] == "scenario_step_ended":
            tag = "ok" if event["status"] in ("passed", "performed") else "error"
            self.steps.item(str(event["step"]-1), tags=(tag,))

    def _state(self, state):
        if state not in ("finished", "failed", "stopped") or self.job is None:
            return
        job, self.job = self.job, None
        folder = job.storage.run_dir
        self.report = folder / "summary.html"
        if state == "finished" and self._captured:
            snapshot = Snapshot(self._prefix, self._captured, folder)
            self.snapshots[:] = [s for s in self.snapshots if len(s.prefix) != len(self._prefix)]
            self.snapshots.append(snapshot)
            self.snapshots.sort(key=lambda s: len(s.prefix))
            self.show_sources(snapshot)
            self.label_steps()
            if not self._prefix:
                self.app._show_controls(snapshot.controls, directory=folder)
            self.tell(f"{snapshot.label}已采集 {len(snapshot.controls)} 个控件。"
                      "可从左侧查找下一步要用的控件。", GOOD)
            self.progress.configure(text=(f"前 {len(self._prefix)} 步通过，已采集控件。"
                                          if self._prefix else "首页采集完成，未执行任何动作。"), fg=GOOD)
        else:
            detail = "已停止，保留上一次快照。" if state == "stopped" else (
                "目标异常退出，请查看试跑报告。" if job.scenario_status == "crashed" else
                job.error or "没有获得可用控件，保留上一次快照。")
            self.tell(detail, BAD if state != "stopped" else AMBER)
            self.progress.configure(text="试跑已停止" if state == "stopped" else "未采集新控件，请查看报告。",
                                    fg=AMBER if state == "stopped" else BAD)
        self.refresh()
        if self._closing:
            self._closing = False
            self.after_idle(lambda: self.leave(close_app=True))

    def stop(self):
        if self.job:
            self.app._set_enabled(self.stop_btn, False)
            self.job.stop()
            self.tell("正在停止本次任务…", AMBER)

    def open_report(self):
        if self.report and not self.job:
            self.app._open_path(self.report)
