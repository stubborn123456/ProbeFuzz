"""Read-only history of local GUI runs and evidence checks for presentation exports."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.gui_results import RUN_TYPES, summarize_execution
from app.gui_scenarios import ACTION_OPS, CHECK_OPS, check_reading, parse_scenario
from app.presentation import REPLAY_LABELS, outcome

RUN_ID = re.compile(r"run-[0-9]{8}-[0-9]{6}-[0-9]{6}")
SHAREABLE = {"passed", "assertion_failed", "incomplete", "crashed", "interrupted", "stopped"}


def _read(path):
    if path.stat().st_size > 2_000_000:
        raise ValueError("运行数据过大，需人工查看。")
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class RunRecord:
    folder: Path
    kind: str
    data: dict

    @property
    def entry(self):
        return self.data.get("entry") or "未知入口"

    @property
    def title(self):
        return self.data.get("scenario") or RUN_TYPES[self.kind]

    @property
    def result(self):
        return outcome(self.data)

    @property
    def replay(self):
        status = self.data.get("replays", {}).get("finding-001")
        return REPLAY_LABELS.get(status, "未重放" if self.data.get("findings") else "—")

    @property
    def timestamp(self):
        try:
            dt = datetime.strptime(self.folder.name, "run-%Y%m%d-%H%M%S-%f")
            return dt.replace(tzinfo=timezone.utc).astimezone().strftime("%m-%d  %H:%M:%S")
        except ValueError:
            return "—"

    def ratio(self, field, total):
        return f"{self.data[field]} / {self.data[total]}" if self.data.get(total) else "—"

    @property
    def exportable(self):
        return (self.kind == "case" and self.data.get("report_version") == 2
                and self.data.get("scenario_status") in SHAREABLE)

    @property
    def diagnostic(self):
        d = self.data
        if d.get("scenario_status") == "crashed":
            last = f'最后操作第 {d["last_action_step"]} 步' if d.get("last_action_step") else "操作开始前"
            return f'{last}　·　观察到退出的步骤 {d.get("current_step") or "—"}　·　退出码 {d.get("exit_code", "—")}'
        return d.get("error") or f'{d.get("actions", 0)} 次操作　·　{self.result}'


def read_record(folder: Path, *, comparison=False):
    data = _read(folder / "summary.json")
    if not isinstance(data, dict):
        raise ValueError("结果摘要不是对象。")
    if data.get("mode") != "gui":
        return None
    for field in ("entry", "scenario", "scenario_status", "status", "run_type", "error"):
        if data.get(field) is not None and not isinstance(data[field], str):
            raise ValueError("摘要字段无效。")
    for name in ("findings", "actions", "total_steps", "completed_steps", "checks_total", "checks_passed"):
        if name in data and (type(data[name]) is not int or data[name] < 0):
            raise ValueError("计数无效。")
    for count, total in (("completed_steps", "total_steps"), ("checks_passed", "checks_total")):
        if data.get(total) and (count not in data or data[count] > data[total]):
            raise ValueError("步骤计数不一致。")
    if not isinstance(data.get("replays", {}), dict) or not all(
            isinstance(value, str) for value in data.get("replays", {}).values()):
        raise ValueError("重放字段无效。")
    kind = data.get("run_type")
    if comparison:
        kind = "comparison"
    elif kind not in RUN_TYPES or data.get("report_version") != 2:
        kind = "legacy"
    return RunRecord(folder, kind, data)


def catalog(root: Path):
    """Only standard run folders. Never rewrite older files or execute historical targets."""
    records = []
    skipped = 0
    for parent, pattern, comparison in ((root, "run-*", False),
                                        (root.parent / "comparisons", "compare-*/run-*", True)):
        if not parent.is_dir():
            continue
        for folder in parent.glob(pattern):
            if not folder.is_dir():
                continue
            try:
                resolved = folder.resolve()
                if not resolved.is_relative_to(parent.resolve()) or not (folder / "summary.json").resolve().is_relative_to(resolved):
                    raise ValueError("目录不匹配。")
                record = read_record(folder, comparison=comparison)
                if record is not None:
                    records.append(record)
            except (OSError, ValueError, TypeError, RuntimeError):
                skipped += 1
    return sorted(records, key=lambda r: r.folder.name, reverse=True), skipped


def _check_replay(folder, data, original_issue):
    original = folder / "findings/finding-001"
    replay_path = original / "replay_result.json"
    status = data.get("replays", {}).get("finding-001")
    if not status and not replay_path.exists() and not data.get("replay_runs"):
        return None
    result = _read(replay_path)
    if status not in REPLAY_LABELS or result["status"] != status:
        raise ValueError("重放结论与证据不一致。")
    info = result.get("replay_info")
    if info != data.get("replay_runs", {}).get("finding-001"):
        raise ValueError("重放进程信息不符。")
    if not info:
        if status != "Replay failed" or result.get("result") is not None:
            raise ValueError("缺少独立重放记录。")
        return status
    run_id = info["run_id"]
    if not RUN_ID.fullmatch(run_id) or run_id == folder.name:
        raise ValueError("重放目录无效。")
    replay = folder.parent / run_id
    if not replay.resolve().is_relative_to(folder.parent.resolve()):
        raise ValueError("重放目录已移动。")
    other = _read(replay / "summary.json")
    if (other["run_id"] != run_id or other["run_type"] != "replay" or other["replay_of"] != folder.name
            or other["entry"] != data["entry"] or other.get("report_version") != 2 or other.get("mode") != "gui"
            or any(info[key] != other.get(key) for key in ("pid", "scenario_status", "current_step", "last_action_step"))):
        raise ValueError("重放进程与原始目录不匹配。")
    cfg = _read(folder / "campaign.json")
    actual = _read(replay / "campaign.json")
    scenario = cfg["scenario"]
    prefix = scenario["steps"][:data["current_step"]] if data["current_step"] else []
    if (actual["target"] != cfg["target"] or actual.get("replay_of") != folder.name or
            actual.get("scenario", {}).get("steps", []) != prefix):
        raise ValueError("重放的程序或步骤与原用例不一致。")
    if actual["run_id"] != run_id or bool(prefix) != ("scenario" in actual):
        raise ValueError("重放配置与运行编号不符。")
    # A startup crash can be replayed without entering the first step.
    plan = parse_scenario(actual["scenario"]) if prefix else None
    observed = _check_execution(replay, actual, other, plan)
    found = observed[0] if observed else None
    if (info["fingerprint"] != (found["fingerprint"] if found else "")
            or result["result"] != (found["first_result"] if found else None)):
        raise ValueError("重放指纹或进程结果与记录不匹配。")
    matched = bool(found and found["kind"] == original_issue["kind"]
                   and found["fingerprint"] == original_issue["fingerprint"])
    if other["status"] == "stopped" or (other["status"] == "failed" and not found):
        expected = "Replay failed"
    else:
        expected = "Reproduced" if matched else "Not reproduced"
    if status != expected:
        raise ValueError("重放指纹与结论不匹配。")
    return status


def _check_steps(case, events, data):
    ended = [e for e in events if e["kind"] == "scenario_step_ended"]
    started = [e["step"] for e in events if e["kind"] == "scenario_step_started"]
    if [e["step"] for e in ended] != started:
        raise ValueError("缺少步骤结束事件。")
    operations = []
    for index, event in enumerate(ended, 1):
        step = case.steps[index - 1]
        if event["status"] == "not_completed":
            if index != len(ended) or data["scenario_status"] == "passed":
                raise ValueError("未完成步骤之后出现多余事件。")
            if event.get("assertion_failed") and (step.op not in CHECK_OPS or not isinstance(event.get("observed"), str)
                                                  or event["observed"] == step.text):
                raise ValueError("失败断言没有证据支持。")
            continue
        control = event["control"]
        if not all(control.get(k) == value for k, value in step.target.items()):
            raise ValueError("实际控件与用例定位条件不一致。")
        if step.op in CHECK_OPS and check_reading(step.op, control) != step.text:
            raise ValueError("已通过的断言没有匹配实际读数。")
        if step.op in ACTION_OPS:
            operations.append(index)
        if event["status"] != ("performed" if step.op in ACTION_OPS else "passed"):
            raise ValueError("步骤状态不匹配。")
    attempted = []
    active = None
    for event in events:
        if event["kind"] == "scenario_step_started":
            if active is not None:
                raise ValueError("上一步尚未结束。")
            active = event["step"]
        elif event["kind"] == "scenario_step_ended":
            if event["step"] != active:
                raise ValueError("步骤事件顺序不符。")
            active = None
        elif event["kind"] == "scenario_action_started":
            if event["step"] != active:
                raise ValueError("操作不在对应的步骤内。")
            step = case.steps[event["step"] - 1]
            if not all(event["control"].get(k) == v for k, v in step.target.items()):
                raise ValueError("发出操作的控件与计划不符。")
            attempted.append(event["step"])
    if attempted != operations:
        if (not ended or ended[-1]["status"] != "not_completed" or case.steps[len(ended) - 1].op not in ACTION_OPS
                or attempted != operations + [len(ended)]):
            raise ValueError("动作序列不完整。")


def _check_issue(folder, d, item):
    problem = folder / "findings/finding-001"
    evidence = _read(problem / "gui_evidence.json")
    metadata = _read(problem / "metadata.json")
    if (item["finding_id"] != "finding-001" or d["termination"] != "target_exit" or not d["pid"]
            or d["exit_kind"] not in ("crash", "unhandled_exception")
            or evidence["pid"] != d["pid"] or evidence["exit_code"] != d["exit_code"]
            or evidence["classification"] != d["exit_kind"] or item["kind"] != d["exit_kind"]
            or evidence["last_action_step"] != d["last_action_step"] or evidence["scenario_step"] != d["current_step"]
            or item["first_result"]["return_code"] != d["exit_code"]
            or any(item[k] != metadata[k] for k in ("finding_id", "kind", "fingerprint", "first_result"))):
        raise ValueError("崩溃证据与进程、步骤或问题记录不一致。")


def _check_execution(folder, cfg, d, case):
    """Apply the same per-process evidence checks to the original and the separate replay."""
    event_path = folder / "gui_events.jsonl"
    if event_path.stat().st_size > 8_000_000:
        raise ValueError("用例事件文件过大，请人工查看。")
    events = [json.loads(line) for line in event_path.read_text(encoding="utf-8").splitlines()]
    findings = _read(folder / "findings.json")
    if (not isinstance(findings, list) or len(findings) != d["findings"] or len(findings) > 1
            or len(events) != d["events"] or sum(e["kind"] == "process_exit" for e in events) > 1
            or [e["pid"] for e in events if e["kind"] == "started"] != ([d["pid"]] if d["pid"] else [])):
        raise ValueError("进程事件或问题计数不完整。")
    expected = d.copy()
    summarize_execution(expected, case, events, False)
    if expected != d:
        raise ValueError("进程退出、控件读数或断言计数与事件不一致。")
    if findings:
        _check_issue(folder, d, findings[0])
    if case is None:
        if d["actions"] or d["current_step"] is not None or any(
                e["kind"].startswith("scenario_") or e["kind"] == "action" for e in events):
            raise ValueError("启动阶段重放不应有操作。")
        return findings
    if case.name != d["scenario"] or len(case.steps) != d["total_steps"]:
        raise ValueError("用例名称或总步数不符。")
    starts = [e for e in events if e["kind"] == "scenario_step_started"]
    done = [e["step"] for e in events if e["kind"] == "scenario_step_ended" and e["status"] in ("passed", "performed")]
    actions = [e["step"] for e in events if e["kind"] == "scenario_action_started"]
    if ([e["step"] for e in starts] != list(range(1, len(starts) + 1))
            or [e["specification"] for e in starts] != cfg["scenario"]["steps"][:len(starts)]
            or done != list(range(1, d["completed_steps"] + 1)) or len(actions) != d["actions"]
            or (actions[-1] if actions else None) != d["last_action_step"]
            or (len(starts) or None) != d["current_step"]):
        raise ValueError("进程、操作或步骤事件不完整。")
    _check_steps(case, events, d)
    status = d["scenario_status"]
    task = {"passed": "finished", "stopped": "stopped"}.get(status, "failed")
    if (len(findings) != int(status == "crashed") or task != d["status"]
            or (status == "assertion_failed") != (d["checks_failed"] == 1)):
        raise ValueError("用例结论与问题计数不一致。")
    if status == "passed" and (len(done) != len(case.steps) or d["checks_total"] != d["checks_passed"]):
        raise ValueError("通过用例缺少步骤或断言。")
    if status in ("incomplete", "interrupted", "assertion_failed") and not any(
            e["kind"] == "error" and e.get("scenario_status") == status for e in events):
        raise ValueError("没有对应的失败事件。")
    return findings


def verify_run(record):
    """Rebuild the run from its original plan and events before reducing it to safe fields."""
    if not record.exportable or not RUN_ID.fullmatch(record.folder.name):
        raise ValueError("仅支持本版正式图形用例。")
    folder = record.folder
    d = _read(folder / "summary.json")
    cfg = _read(folder / "campaign.json")
    if (d != record.data or d["run_id"] != folder.name or cfg["run_id"] != folder.name
            or d["run_type"] != "case" or d.get("replay_of") or d.get("capture_after") or d.get("inspect_only")):
        raise ValueError("记录已变化，请刷新后重选。")
    case = parse_scenario(cfg["scenario"])
    target = cfg["target"]
    entry = Path(target["entry_path"])
    if (entry.name != d["entry"] or target["input_mode"] != "gui" or cfg.get("replay_of")
            or cfg.get("capture_after")):
        raise ValueError("入口或用例不一致。")
    findings = _check_execution(folder, cfg, d, case)
    replay_status = None
    if findings:
        replay_status = _check_replay(folder, d, findings[0])
    elif d.get("replays") or d.get("replay_runs"):
        raise ValueError("没有异常却出现了重放记录。")
    return entry, replay_status
