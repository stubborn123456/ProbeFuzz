"""Data and validation for the visual case editor. No Tk or process access."""
from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.gui_scenarios import ACTION_OPS, OP_LABELS, GuiScenario, GuiStep, parse_scenario
from app.presentation import CONTROL_LABELS

EDITOR_OPS = {
    "invoke": "点击", "set_text": "输入文本", "expand": "展开", "select": "选择",
    "collapse": "收起", "scroll": "滚动", "assert_text": "断言文本", "assert_value": "断言输入框值",
    "assert_selected": "断言选中状态", "wait": "等待出现",
}
FIELDS = ("automation_id", "name", "window_name", "parent_id", "class_name")


def step_data(step: GuiStep) -> dict:
    row = {"op": step.op, "target": dict(step.target), "timeout": step.timeout}
    if step.text is not None:
        row["text"] = step.text
    if step.direction is not None:
        row["direction"] = step.direction
    return row


def case_data(name, steps):
    return {"name": name, "steps": [step_data(step) for step in steps]}


def encode_case(case: GuiScenario) -> bytes:
    """Keep the preview identical to the on-disk representation and load limit."""
    data = case_data(case.name, case.steps)
    parse_scenario(data)
    body = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if len(body) > 65_536:
        raise ValueError("用例文件超过 64 KiB，请减少步骤或缩短输入内容。")
    return body


def save_case(case: GuiScenario, folder: Path, *, destination: Path | None = None) -> Path:
    """Quick save creates a new file. Only an explicit Save As may replace a file."""
    body = encode_case(case)
    if destination is None:
        folder.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", case.name).strip(" .") or "未命名用例"
        if re.fullmatch(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", stem, re.I):
            stem = "_" + stem
        for i in range(1, 10001):
            file = folder / (stem + (f"-{i}" if i > 1 else "") + ".json")
            try:
                stream = file.open("xb")
            except FileExistsError:
                continue
            try:
                with stream:
                    stream.write(body)
            except OSError:
                file.unlink(missing_ok=True)
                raise
            return file
        raise ValueError("同名文件太多，请修改用例名称。")
    if destination.suffix.lower() != ".json":
        raise ValueError("请选择 .json 文件。")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False, suffix=".tmp") as stream:
            temp = Path(stream.name)
            stream.write(body)
        os.replace(temp, destination)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return destination


def matches(control, selector):
    return all(control.get(field) == value for field, value in selector.items())


def valid_field(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 256 and not any(
        ch in value for ch in "\r\n\x00")


def suggest_selector(control: dict, controls: list[dict]) -> dict:
    """Prefer stable IDs. Avoid using changing text as a locator when possible."""
    target = {"control_type": control["control_type"]}
    if (control["control_type"] == "Pane" and not control.get("automation_id")
            and "scroll" not in control.get("operations", ()) and valid_field(control.get("class_name"))):
        by_class = {**target, "class_name": control["class_name"]}
        if sum(matches(c, by_class) for c in controls) == 1:
            return by_class
    for key in ("automation_id", "name"):
        if valid_field(control.get(key)):
            target[key] = control[key]
            break
    # Scope list items to their actual list, especially duplicate WPF popups.
    # Scope dialog controls to the dialog when several windows are present.
    if control["control_type"] == "ListItem" and valid_field(control.get("parent_id")):
        target["parent_id"] = control["parent_id"]
    if valid_field(control.get("window_name")) and len({c.get("window_name") for c in controls
                                                       if c.get("window_name")}) > 1:
        target["window_name"] = control["window_name"]
    candidates = [c for c in controls if matches(c, target)]
    for key in ("parent_id", "window_name", "name"):
        if len(candidates) <= 1:
            break
        if key not in target and valid_field(control.get(key)):
            narrowed = [c for c in candidates if c.get(key) == control[key]]
            if len(narrowed) < len(candidates):
                target[key] = control[key]
                candidates = narrowed
    return target


def operations(control):
    supported = control.get("operations", ()) if control.get("enabled", True) else ()
    return [op for op in EDITOR_OPS if op in supported or op in ("wait", "assert_text")]


def primary_action(control):
    return next((EDITOR_OPS[op] for op in operations(control) if op in ACTION_OPS), None)


def library_order(hit):
    """Prioritize usable widgets; keep original snapshot indices for selection."""
    index, item = hit
    has_id = valid_field(item.get("automation_id"))
    if not has_id and not valid_field(item.get("name")):
        return 5, index
    if item["control_type"] in ("TitleBar", "MenuBar") or item.get("parent_id") == "MenuBar":
        return 5, index
    if primary_action(item):
        return (0 if has_id or item.get("parent_id") else 1), index
    if has_id:
        return 2, index
    return (3 if item.get("parent_id") else 4), index


def check_selection(control, target, controls, op):
    if not (target.get("automation_id") or target.get("name") or target.get("class_name")):
        raise ValueError("请选择控件 ID 或名称作为定位条件。")
    hits = sum(matches(item, target) for item in controls)
    if hits > 1:
        raise ValueError(f"匹配到 {hits} 个控件，请勾选窗口、父 ID 或名称区分。")
    if not hits or not matches(control, target):
        raise ValueError("当前快照中找不到这个控件，请重新选择。")
    if op not in operations(control):
        raise ValueError("快照没有显示该控件支持此操作，请先采集它可用时的界面。")


def filter_controls(controls, query="", category="all"):
    words = query.casefold().split()
    for index, item in enumerate(controls):
        kind = item["control_type"]
        if category == "active" and not primary_action(item):
            continue
        if category not in ("all", "active", kind):
            continue
        keys = [kind, CONTROL_LABELS.get(kind, ""), primary_action(item) or "仅检查",
                *(item.get(k, "") for k in FIELDS)]
        haystack = " ".join(keys).casefold()
        if all(word in haystack for word in words):
            yield index, item


def make_step(op, target, seconds, text="", direction="down"):
    if op not in OP_LABELS:
        raise ValueError("请选择操作。")
    try:
        timeout = float(seconds)
    except (ValueError, TypeError):
        raise ValueError("等待时间需要填写 0.1–15 之间的秒数。") from None
    spec = {"op": op, "target": dict(target), "timeout": timeout}
    if op in ("set_text", "assert_text", "assert_value", "assert_selected"):
        spec["text"] = text
    if op == "scroll":
        spec["direction"] = direction
    try:
        return parse_scenario({"name": "校验", "steps": [spec]}).steps[0]
    except ValueError as exc:
        raise ValueError(str(exc).removeprefix("步骤 1：")) from exc


@dataclass
class Snapshot:
    prefix: tuple[GuiStep, ...]
    controls: list[dict]
    directory: Path | None = None

    def applies_to(self, steps):
        return self.prefix == tuple(steps[:len(self.prefix)])

    @property
    def label(self):
        return f"第 {len(self.prefix)} 步后" if self.prefix else "启动界面"


class Timeline:
    """Immutable versions make move, delete, duplicate and undo atomic."""
    def __init__(self, steps=()):
        self.steps = tuple(steps)
        self._undo = []
        self._redo = []

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    def _update(self, steps):
        if tuple(steps) == self.steps:
            return
        if steps:
            encode_case(GuiScenario("校验", tuple(steps)))
        self._undo.append(self.steps)
        self._undo = self._undo[-60:]
        self.steps = tuple(steps)
        self._redo.clear()

    def put(self, step, at=None):
        steps = list(self.steps)
        if at is None:
            steps.append(step)
        else:
            steps[at] = step
        self._update(steps)

    def move(self, at, delta):
        dest = at + delta
        if not 0 <= dest < len(self.steps):
            return at
        steps = list(self.steps)
        steps.insert(dest, steps.pop(at))
        self._update(steps)
        return dest

    def duplicate(self, at):
        steps = list(self.steps)
        steps.insert(at + 1, steps[at])
        self._update(steps)
        return at + 1

    def delete(self, at):
        steps = list(self.steps)
        steps.pop(at)
        self._update(steps)

    def undo(self):
        if self._undo:
            self._redo.append(self.steps)
            self.steps = self._undo.pop()

    def redo(self):
        if self._redo:
            self._undo.append(self.steps)
            self.steps = self._redo.pop()

    def scenario(self, name, count=None):
        if not self.steps:
            raise ValueError("请先添加至少一个步骤。")
        case = parse_scenario(case_data(name, self.steps[:count]))
        encode_case(case)
        return case
