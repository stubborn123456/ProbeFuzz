"""Run the bundled Gradebook regression with the normal UI Automation engine."""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app.classifier import extract_exception_type
from app.gui_campaign import GuiCampaign, GuiConfig, replay_gui_finding
from app.gui_scenarios import ACTION_OPS, GuiScenario, load_scenario, parse_scenario
from app.models import TargetSpec
from app.presentation import REPLAY_LABELS, SCENARIO_LABELS
from app.storage import RunStorage

ORIGINAL = "gradebook.py"
FIXED = "gradebook_fixed.py"
PAIR_CASE = "gradebook-comparison.json"
NORMAL_CASE = "gradebook.json"
TRIGGER_CASE = "gradebook-empty-average.json"
STAGES = (
    ("original", "缺陷版", ORIGINAL),
    ("replay", "独立重放", ORIGINAL),
    ("fixed", "修复版", FIXED),
    ("normal_original", "缺陷版 · 正常流程", ORIGINAL),
    ("normal_fixed", "修复版 · 正常流程", FIXED),
)
CHECKPOINTS = (
    (3, "录入 48 分"), (5, "计算平均分"), (9, "仅显示及格成绩"),
    (10, "空列表求平均分"), (11, "检查空列表提示"),
    (14, "再录入 82 分"), (16, "仅及格成绩均分"),
    (20, "恢复全部成绩"), (22, "两条成绩均分"),
)
EXPECTED = {
    3: "Count: 1 | Average: 48.0", 5: "Average: 48.0", 9: "No grades match",
    11: "No grades to average", 14: "Count: 1 | Average: 82.0", 16: "Average: 82.0",
    20: "Count: 2 | Average: 65.0", 22: "Average: 65.0",
}
EARLY = {n: v for n, v in EXPECTED.items() if n < 10}
NORMAL = {4: "Count: 1 | Average: 82.0", 7: "Count: 2 | Average: 65.0",
          10: "Selected grade: 82", 14: "Count: 1 | Average: 82.0"}
LABELS = {**SCENARIO_LABELS, "waiting": "等待执行", "skipped": "未执行", "failed": "运行失败",
          "running": "运行中", "verified": "修复验证通过", "unverified": "未通过验证"}


@dataclass
class Observation:
    key: str
    title: str
    entry: str
    status: str = "waiting"
    run_id: str = ""
    pid: int | None = None
    completed: int = 0
    total: int = 0
    actions: int = 0
    findings: int = 0
    last_action: int | None = None
    current_step: int | None = None
    checks: dict[int, str] = field(default_factory=dict)
    exception: str = ""
    fingerprint: str = ""
    exit_code: int | None = None
    replay: str = ""
    same_case: bool = False
    detail: str = ""
    matched: bool = False

    @property
    def label(self):
        if self.key == "replay" and self.replay and self.status not in ("failed", "stopped"):
            if self.matched:
                return "同指纹复现"
            if self.replay == "Reproduced":
                return "重放证据不符"
            return REPLAY_LABELS.get(self.replay, self.replay)
        if self.status == "crashed" and self.exception:
            return self.exception
        return LABELS.get(self.status, self.status)

    def value_at(self, step):
        if self.status == "crashed" and self.last_action == step:
            return self.exception or "异常退出"
        if step == 10 and self.last_action and self.last_action >= 10 and self.completed >= 10:
            return "已执行"
        if step in self.checks:
            return self.checks[step]
        if self.current_step == step and self.status == "assertion_failed":
            return "断言失败"
        return "—"


def _now():
    return datetime.now(timezone.utc)


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _assertions(case):
    return {i: s.text for i, s in enumerate(case.steps, 1) if s.op == "assert_text"}


def _actions(case):
    return [(s.op, s.target.get("automation_id") or s.target.get("name"), s.text)
            for s in case.steps if s.op in ACTION_OPS]


def load_cases(code: Path):
    """Keep the ten original actions/checks and verify the independent business expectations."""
    folder = code / "scenarios"
    regression = load_scenario(folder / PAIR_CASE)
    normal = load_scenario(folder / NORMAL_CASE)
    trigger = load_scenario(folder / TRIGGER_CASE)
    average = ("invoke", "109", None)
    apply = ("invoke", "107", None)
    expand = ("expand", "104", None)
    add = ("invoke", "102", None)
    actions = [("set_text", "101", "48"), add, average, expand, ("select", "Passing grades", None),
               apply, average, ("set_text", "101", "82"), add, average, expand, ("select", "All grades", None),
               apply, average]
    if (len(regression.steps) != 22 or regression.steps[:10] != trigger.steps
            or _actions(regression) != actions or _assertions(regression) != EXPECTED
            or len(normal.steps) != 14 or len(_actions(normal)) != 9 or _assertions(normal) != NORMAL):
        raise ValueError("内置用例与对照实验的步骤或预期不符，请检查示例文件。")
    return regression, normal


def observe(item: Observation, folder: Path, expected: GuiScenario):
    """Read actual persisted UIA observations, rather than the expected text in the case."""
    item.run_id = folder.name
    config = _read(folder / "campaign.json")
    summary = _read(folder / "summary.json")
    actual = parse_scenario(config["scenario"])
    item.total = summary["total_steps"]
    if item.key == "replay":
        expected = GuiScenario(expected.name, expected.steps[:item.total])
    item.same_case = (expected == actual and len(actual.steps) == item.total
                      and Path(config["target"]["entry_path"]).name == item.entry
                      and not config["target"]["fixed_args"] and summary["entry"] == item.entry)
    item.status = summary.get("scenario_status") or summary["status"]
    if summary["status"] == "stopped":
        item.status = "stopped"
    elif summary["status"] != "finished" and item.status == "passed":
        item.status = "failed"
    item.detail = summary.get("error", "")
    item.completed = summary["completed_steps"]
    item.actions = summary["actions"]
    item.findings = summary["findings"]
    item.current_step = summary["current_step"]
    item.last_action = summary["last_action_step"]
    started, completed, actions = [], [], []
    item.checks.clear()
    for line in (folder / "gui_events.jsonl").read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event["kind"] == "started":
            item.pid = event["pid"]
        elif event["kind"] == "scenario_step_started":
            started.append(event["step"])
            if event["specification"] != asdict(actual.steps[event["step"] - 1]):
                item.same_case = False
        elif event["kind"] == "scenario_action_started":
            actions.append(event["step"])
        elif event["kind"] == "scenario_step_ended" and event["status"] in ("passed", "performed"):
            number = event["step"]
            completed.append(number)
            if actual.steps[number - 1].op == "assert_text":
                control = event["control"]
                item.checks[number] = control.get("text", control.get("name", ""))
    planned_actions = [i for i, s in enumerate(actual.steps, 1) if s.op in ACTION_OPS]
    if (started != list(range(1, (item.current_step or 0) + 1))
            or completed != list(range(1, item.completed + 1))
            or actions != planned_actions[:item.actions] or len(actions) != item.actions
            or (actions[-1] if actions else None) != item.last_action):
        raise ValueError("步骤事件与运行摘要不一致。")
    if item.findings:
        finding = folder / "findings" / "finding-001"
        meta = _read(finding / "metadata.json")
        evidence = _read(finding / "gui_evidence.json")
        item.fingerprint = meta["fingerprint"]
        item.exit_code = evidence["exit_code"]
        item.exception = extract_exception_type(meta["first_result"]["stderr"]) or ""
        if (evidence["pid"] != item.pid or evidence["last_action_step"] != item.last_action
                or evidence["scenario_step"] != item.current_step or evidence["entry"] != config["target"]["entry_path"]
                or item.exit_code != meta["first_result"]["return_code"] or evidence["classification"] != meta["kind"]):
            raise ValueError("异常现场与本次进程或动作记录不一致。")


def expected_crash(item):
    return (item.same_case and item.status == "crashed" and item.findings == 1
            and item.actions == 7 and item.current_step in (10, 11) and item.completed in (9, 10)
            and item.last_action == 10 and item.exception == "ZeroDivisionError" and item.exit_code == 1
            and item.fingerprint.startswith("unhandled_exception|") and item.checks == EARLY)


def meets_requirement(item, original):
    if not item.same_case or not item.pid:
        return False
    if item.key == "original":
        return item.total == 22 and expected_crash(item)
    if item.key == "replay":
        return (item.total == original.current_step and expected_crash(item) and item.replay == "Reproduced"
                and item.fingerprint == original.fingerprint and item.run_id != original.run_id)
    if item.status != "passed" or item.findings or item.completed != item.total:
        return False
    if item.key == "fixed":
        return item.total == 22 and item.checks == EXPECTED and item.actions == 14
    return item.total == 14 and item.checks == NORMAL and item.actions == 9


def verdict(records):
    """A clean candidate alone cannot establish that the defect was reproduced."""
    if any(row.status == "stopped" for row in records):
        return "stopped", "对照已停止，保留已完成的记录。"
    if [r.key for r in records] != [key for key, _, _ in STAGES]:
        return "unverified", "对照记录不完整。"
    reasons = ("缺陷版未在第 10 步后出现预期的除零异常。", "未独立复现相同的异常指纹。",
               "修复版未通过全部 22 步和 8 次文本断言。", "缺陷版正常流程未通过。", "修复版正常流程未通过。")
    for row, reason in zip(records, reasons):
        if not meets_requirement(row, records[0]):
            return "unverified", reason
    if len({r.run_id for r in records if r.run_id}) != len(STAGES):
        return "unverified", "缺少相互独立的运行记录。"
    return "verified", "除零异常已复现。修复版通过 22 步，两版的 14 步正常流程均通过。"


class GradebookComparison:
    """One confirmed batch of at most five sequential, process-scoped launches."""

    def __init__(self, code, root, *, on_stage=None, on_event=None):
        self.code = Path(code)
        self.root = Path(root)
        self.directory = None
        self._targets = self.code.parent / "demo_target"
        self._files = (self._targets / ORIGINAL, self._targets / FIXED,
                       self.code / "scenarios" / PAIR_CASE, self.code / "scenarios" / NORMAL_CASE,
                       self.code / "scenarios" / TRIGGER_CASE)
        self.digests = self._digests()
        self.regression, self.normal = load_cases(self.code)
        self.records = [Observation(*stage) for stage in STAGES]
        self._on_stage = on_stage or (lambda row: None)
        self._on_event = on_event or (lambda key, event: None)
        self._cancel = threading.Event()
        self._runner = None
        self.status = "waiting"
        self.message = ""
        self.started = self.finished = None

    def _digests(self):
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self._files}

    def stop(self):
        self._cancel.set()
        runner = self._runner
        if runner is not None:
            runner.stop()

    def _register(self, runner):
        if self._cancel.is_set():
            raise InterruptedError("已停止启动后续进程。")
        self._runner = runner
        if self._cancel.is_set():
            runner.stop()

    def _execute(self, row):
        case = self.normal if row.key.startswith("normal_") else self.regression
        original = self.records[0]
        if row.key == "replay" and not original.matched:
            row.status, row.detail = "skipped", "未找到符合条件的原始异常，跳过重放。"
            return
        row.total = original.current_step if row.key == "replay" else len(case.steps)
        row.status = "running"
        self._on_stage(row)
        self._runner = None

        def progress(event):
            self._on_event(row.key, event)

        if row.key == "replay":
            folder = self.directory / original.run_id / "findings" / "finding-001"

            def register_replay(runner):
                expected = GuiScenario(case.name, case.steps[:row.total])
                target = TargetSpec(self._targets, self._targets / ORIGINAL, "python", "gui")
                if runner.target != target or runner.scenario != expected:
                    raise ValueError("重放入口或步骤与缺陷版记录不符。")
                self._register(runner)

            result = replay_gui_finding(folder, on_runner=register_replay, on_event=progress)
            row.replay = result["status"]
            if self._runner is None or result.get("warning"):
                raise ValueError(result.get("warning") or result["message"])
        else:
            target = TargetSpec(self._targets, self._targets / row.entry, "python", "gui")
            runner = GuiCampaign(target, GuiConfig(max_steps=row.total), RunStorage(self.directory),
                                 scenario=case, on_event=progress)
            self._register(runner)
            runner.run()
        observe(row, self._runner.storage.run_dir, case)
        row.matched = meets_requirement(row, original)
        self._runner = None

    def _persist(self):
        from app.compare_report import render_comparison
        data = {"status": self.status, "message": self.message, "started_at": self.started,
                "finished_at": self.finished, "sha256": self.digests, "stages": [asdict(r) for r in self.records]}
        for name, text in [("comparison.json", json.dumps(data, ensure_ascii=False, indent=2)),
                           ("index.html", render_comparison(self))]:
            temp = self.directory / (name + ".tmp")
            temp.write_text(text, encoding="utf-8")
            temp.replace(self.directory / name)

    def run(self):
        if self.started is not None:
            raise RuntimeError("一次对照只能执行一次。")
        now = _now()
        self.started = now.isoformat()
        current = None
        try:
            directory = self.root / now.strftime("compare-%Y%m%d-%H%M%S-%f")
            directory.mkdir(parents=True, exist_ok=False)
            self.directory = directory
            self.status, self.message = "running", "对照尚未结束。"
            for row in self.records:
                if self._cancel.is_set():
                    break
                if self._digests() != self.digests:
                    raise ValueError("程序或用例在对照期间发生变化，无法比较。")
                current = row
                self._execute(row)
                self._on_stage(row)
                current = None
                self._persist()
            if self._digests() != self.digests:
                raise ValueError("程序或用例在对照期间发生变化，无法比较。")
            self.status, self.message = verdict(self.records)
        except Exception as exc:
            self.status, self.message = "failed", f"无法完成对照。{exc}"
            if current is not None:
                current.status = "stopped" if self._cancel.is_set() else "failed"
                current.detail = str(exc)
                self._on_stage(current)
        finally:
            self._runner = None
            self.finished = _now().isoformat()
            if self._cancel.is_set():
                self.status, self.message = "stopped", "对照已停止，保留已完成的记录。"
            for row in self.records:
                if row.status == "waiting":
                    row.status = "skipped"
            if self.directory:
                try:
                    self._persist()
                except OSError as exc:
                    self.status, self.message = "failed", f"对照报告未能完整保存。{exc}"
