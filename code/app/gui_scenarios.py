"""Declarative Windows UI test cases and their bounded step runner."""
from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass
from pathlib import Path


OP_LABELS = {"wait": "等待控件", "invoke": "点击", "set_text": "填值", "select": "选择",
             "expand": "展开", "collapse": "收起", "scroll": "滚动", "assert_text": "检查文本",
             "assert_value": "检查输入框值", "assert_selected": "检查选中状态"}
CHECK_OPS = {"assert_text", "assert_value", "assert_selected"}
ACTION_OPS = set(OP_LABELS) - CHECK_OPS - {"wait"}
SELECTOR_FIELDS = {"automation_id", "control_type", "name", "parent_id", "window_name", "class_name"}


@dataclass(frozen=True)
class GuiStep:
    op: str
    target: dict[str, str]
    timeout: float = 3.0
    text: str | None = None
    direction: str | None = None


@dataclass(frozen=True)
class GuiScenario:
    name: str
    steps: tuple[GuiStep, ...]


def _text(value, limit):
    return isinstance(value, str) and len(value) <= limit and not any(c in value for c in "\x00\r\n")


def parse_scenario(data: dict) -> GuiScenario:
    if not isinstance(data, dict) or set(data) != {"name", "steps"}:
        raise ValueError("用例需要 name 和 steps")
    if not _text(data["name"], 80) or not data["name"].strip():
        raise ValueError("用例名称必须是 1–80 字符的单行文本")
    if not isinstance(data["steps"], (list, tuple)) or not 1 <= len(data["steps"]) <= 30:
        raise ValueError("用例需要 1–30 个步骤")
    steps = []
    for index, raw in enumerate(data["steps"], 1):
        try:
            steps.append(_parse_step(raw))
        except ValueError as exc:
            raise ValueError(f"步骤 {index}：{exc}") from exc
    return GuiScenario(data["name"], tuple(steps))


def _parse_step(raw: dict) -> GuiStep:
    if not isinstance(raw, dict) or not isinstance(raw.get("op"), str) or raw["op"] not in OP_LABELS:
        raise ValueError("不支持的操作")
    step = GuiStep(raw["op"], raw.get("target"), raw.get("timeout", 3.0), raw.get("text"), raw.get("direction"))
    if set(raw) - {"op", "target", "timeout", "text", "direction"}:
        raise ValueError("包含未知字段")
    target = step.target
    if (not isinstance(target, dict) or set(target) - SELECTOR_FIELDS or not target.get("control_type")
            or not all(_text(value, 256) and value.strip() for value in target.values())):
        raise ValueError("控件选择器需要 control_type 以及 automation_id 或 name")
    # Dynamic status panes may expose a class and changing text, but no stable ID.
    if "class_name" in target and (target["control_type"] != "Pane" or step.op not in ("wait", "assert_text")):
        raise ValueError("窗口类名仅用于等待或检查状态窗格的文本。")
    if not any(target.get(k) for k in ("automation_id", "name", "class_name")):
        raise ValueError("控件选择器需要 control_type 以及 automation_id 或 name")
    if step.op == "assert_value" and target["control_type"] != "Edit":
        raise ValueError("检查输入框值仅支持 Edit 控件。")
    if step.op == "assert_selected":
        if target["control_type"] not in ("ListItem", "DataItem", "TreeItem", "TabItem"):
            raise ValueError("检查选中状态仅支持列表项、数据项、树节点或标签页。")
        if step.text not in ("已选中", "未选中"):
            raise ValueError("请填写“已选中”或“未选中”。")
    if type(step.timeout) not in (int, float) or not 0.1 <= step.timeout <= 15 or not math.isfinite(step.timeout):
        raise ValueError("等待时间必须在 0.1–15 秒之间")
    if step.op == "assert_text" and target.get("class_name") == "Scintilla":
        # Line endings are part of the observable value of this editor pane.
        if not isinstance(step.text, str) or len(step.text) > 256 or "\x00" in step.text:
            raise ValueError("编辑区正文最多 256 个字符，不接受 NUL。")
    elif step.op == "set_text" or step.op in CHECK_OPS:
        if not _text(step.text, 256):
            raise ValueError("text 必须是最多 256 字符的单行文本")
    elif step.text is not None:
        raise ValueError("此操作不接受 text")
    if step.op == "scroll":
        if step.direction not in ("up", "down", "left", "right"):
            raise ValueError("滚动需要 up、down、left 或 right")
    elif step.direction is not None:
        raise ValueError("此操作不接受 direction")
    return step


def load_scenario(path: Path) -> GuiScenario:
    with path.open("rb") as stream:
        data = stream.read(65_537)
    if len(data) > 65_536:
        raise ValueError("GUI 用例文件最多 64 KiB")
    return parse_scenario(json.loads(data.decode("utf-8-sig")))


class ScenarioIncomplete(RuntimeError):
    pass


class ScenarioAssertionFailed(RuntimeError):
    def __init__(self, message, *, observed=None):
        super().__init__(message)
        self.observed = observed


class ScenarioInterrupted(RuntimeError):
    pass


def check_reading(op, control):
    """The UIA label and ValuePattern can report different strings for the same edit."""
    if op == "assert_value":
        return control.get("value")
    if op == "assert_selected":
        return control.get("selection")
    return control.get("text", control.get("name"))


def wait_for_control(scan, target, timeout, stop, poll, *, text=None, enabled=False, interval=0.15,
                     value_reader=None, selection_reader=None):
    """Resolve a unique control in fresh snapshots and optionally check its text."""
    deadline = time.monotonic() + timeout
    found_different_text = False
    observed = None
    unavailable = False
    while not stop.is_set():
        if poll() is not None:
            raise ScenarioInterrupted("目标进程在用例完成前退出")
        _, controls = scan()
        matches = [(info, control) for info, control in controls
                   if all(info.get(key) == value for key, value in target.items())]
        if len(matches) > 1:
            locations = [(info.get("window_name"), info.get("parent_id")) for info, _ in matches[:5]]
            raise ScenarioIncomplete(f"定位到 {len(matches)} 个匹配控件：{target}，窗口和父控件：{locations}")
        if matches and (not enabled or matches[0][0].get("enabled", True)):
            info, control = matches[0]
            if text is None:
                return info, control
            if selection_reader is not None:
                actual = selection_reader(control)
                info = {**info, "selection": actual}
            elif value_reader is not None:
                # Never collect input contents during discovery or from an ambiguous match.
                actual = value_reader(control)
                info = {**info, "value": actual}
            else:
                actual = check_reading("assert_text", info)
            if isinstance(actual, str):
                if actual == text:
                    return info, control
                found_different_text = True
                observed = actual
            else:
                unavailable = True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            if found_different_text:
                field = "选中状态" if selection_reader else "输入框值" if value_reader else "文本"
                raise ScenarioAssertionFailed(f"期望{field} {text!r}，实际 {observed!r}", observed=observed)
            if unavailable:
                raise ScenarioIncomplete("找到了控件，但无法读取所需的值。")
            raise ScenarioIncomplete(f"等待控件超时：{target}")
        stop.wait(min(interval, remaining))
    raise ScenarioInterrupted("用户停止测试")
