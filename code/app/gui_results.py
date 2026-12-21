"""Translate process events and the original plan into one GUI run summary."""
from __future__ import annotations

from app.gui_scenarios import CHECK_OPS, GuiScenario, check_reading

RUN_TYPES = {"case": "正式用例", "inspect": "控件检查", "trial": "编辑器试跑", "replay": "独立重放",
             "observe": "仅观察", "allow": "指定控件", "comparison": "修复对照", "legacy": "历史记录"}
STEP_LABELS = {
    "passed": "通过", "performed": "已执行", "assertion_failed": "断言失败", "incomplete": "未完成",
    "interrupted": "进程退出", "stopped": "已停止", "not_run": "未执行",
}


def _steps(plan, events, summary):
    entered = {e["step"] for e in events if e["kind"] == "scenario_step_started"}
    ended = {e["step"]: e for e in events if e["kind"] == "scenario_step_ended"}
    for number, step in enumerate(plan.steps, 1):
        end = ended.get(number, {})
        state = end.get("status", "incomplete" if number in entered else "not_run")
        if state == "not_completed":
            if summary["status"] == "stopped":
                state = "stopped"
            elif summary.get("scenario_status") in ("interrupted", "crashed"):
                state = "interrupted"
            else:
                state = "assertion_failed" if end.get("assertion_failed") else "incomplete"
        control = end.get("control", {})
        actual = None
        if step.op in CHECK_OPS:
            # An empty label is an observation. None means no readable result was available.
            actual = check_reading(step.op, control) if state == "passed" else end.get("observed")
        yield {
            "step": number, "op": step.op, "target": step.target, "status": state,
            "expected": step.text if step.op in CHECK_OPS else None, "actual": actual,
            "input": step.text if step.op == "set_text" else step.direction,
            "duration_ms": end.get("duration_ms"), "detail": end.get("detail", ""),
            "control_name": control.get("name", "") if step.op not in CHECK_OPS else "",
        }


def summarize_execution(summary: dict, plan: GuiScenario | None, events: list[dict], allow: bool):
    """Preserve the original verdict. Only unprompted process exits supply an exit code."""
    purpose = ("replay" if summary.get("replay_of") else "inspect" if summary.get("inspect_only")
               else "trial" if summary.get("capture_after") else "case" if plan is not None
               else "allow" if allow else "observe")
    exit_event = next((e for e in reversed(events) if e["kind"] == "process_exit"), None)
    if exit_event:
        termination = "target_exit"
    elif not summary.get("pid"):
        termination = "not_started"
    elif summary["status"] == "stopped":
        termination = "stopped"
    else:
        termination = "cleanup"
    summary.update(run_type=purpose, termination=termination,
                   exit_code=exit_event["return_code"] if exit_event else None,
                   exit_kind=exit_event["classification"] if exit_event else None)
    if plan is not None:
        rows = list(_steps(plan, events, summary))
        checks = [r for r in rows if r["op"] in CHECK_OPS]
        summary.update(step_results=rows, checks_total=len(checks),
                       checks_passed=sum(r["status"] == "passed" for r in checks),
                       checks_failed=sum(r["status"] == "assertion_failed" for r in checks))
    for event in events:
        if event["kind"] == "inspection":
            summary["controls_count"] = event["controls"]
