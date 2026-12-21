"""Shared labels for the desktop workspace and offline reports."""
from __future__ import annotations

TASK_LABELS = {
    "idle": "尚未开始", "preparing": "正在准备", "running": "运行中", "confirming": "复验中",
    "minimizing": "缩减输入中", "stopping": "停止中", "stopped": "已停止",
    "finished": "已结束", "failed": "异常结束",
}
SCENARIO_LABELS = {
    "passed": "用例通过", "assertion_failed": "断言失败", "incomplete": "流程未完成",
    "crashed": "目标崩溃", "stopped": "已停止", "interrupted": "提前退出", "running": "执行中",
}
REPLAY_LABELS = {
    "Reproduced": "已重放复现", "Not reproduced": "重放未复现", "Replay failed": "重放未完成",
}
KIND_LABELS = {"crash": "异常退出", "unhandled_exception": "未处理异常", "timeout": "执行超时"}
DIRECTIONS = {"up": "向上", "down": "向下", "left": "向左", "right": "向右"}
CONTROL_LABELS = {
    "Button": "按钮", "Edit": "输入框", "ComboBox": "下拉框", "List": "列表",
    "ListItem": "列表项", "Text": "文本", "Window": "窗口", "CheckBox": "复选框",
    "RadioButton": "单选按钮", "MenuItem": "菜单项", "TabItem": "选项卡", "Pane": "窗格",
    "StatusBar": "状态栏",
}


def control_label(info):
    kind = info.get("control_type", "")
    caption = CONTROL_LABELS.get(kind, kind)
    ident = info.get("automation_id")
    name = info.get("name")
    return (name or info.get("class_name") or caption) + (f"  ·  #{ident}" if ident else "")


def step_value(step):
    if step.direction:
        return DIRECTIONS[step.direction]
    if step.text is not None:
        return step.text if step.text else "空文本"
    return "—"


def task_label(summary):
    """An unmet check is a completed test attempt, independent of a target crash."""
    if summary.get("status") == "failed" and summary.get("scenario_status") in ("assertion_failed", "incomplete"):
        return "未通过"
    return TASK_LABELS.get(summary.get("status"), "未知")


def outcome(summary):
    """Read the original task independently of any later manual replay."""
    status = summary.get("status")
    if status == "stopped":
        return "已停止"
    if summary.get("mode") == "gui" and summary.get("findings"):
        return "目标崩溃"
    scenario = summary.get("scenario_status")
    if scenario:
        return SCENARIO_LABELS.get(scenario, scenario)
    if status == "failed":
        return "运行失败"
    if summary.get("inspect_only"):
        return "检查完成"
    if summary.get("findings") or summary.get("total_findings"):
        return "发现问题"
    return "未发现异常"
