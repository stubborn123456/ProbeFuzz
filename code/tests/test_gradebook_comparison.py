"""Acceptance criteria for the two versions of the offline Gradebook sample."""
import json
import re
import shutil
import sys
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from app.gradebook_comparison import (
    EARLY, EXPECTED, FIXED, NORMAL, NORMAL_CASE, ORIGINAL, PAIR_CASE, STAGES, TRIGGER_CASE,
    GradebookComparison, Observation, load_cases, meets_requirement, observe, verdict,
)
from app.gui_campaign import GuiCampaign, GuiConfig
from app.gui_scenarios import GuiScenario, load_scenario
from app.models import TargetSpec
from app.storage import RunStorage

CODE = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def copy_setup(folder):
    code = folder / "code"
    (code / "scenarios").mkdir(parents=True)
    (folder / "demo_target").mkdir()
    for name in (NORMAL_CASE, PAIR_CASE, TRIGGER_CASE):
        shutil.copyfile(CODE / "scenarios" / name, code / "scenarios" / name)
    for name in (ORIGINAL, FIXED):
        shutil.copyfile(CODE.parent / "demo_target" / name, folder / "demo_target" / name)
    return code


def test_case_preserves_trigger_and_verifies_recovery_after_the_new_message():
    regression, normal = load_cases(CODE)
    trigger = load_scenario(CODE / "scenarios" / TRIGGER_CASE)
    assert len(normal.steps) == 14
    assert regression.steps[:10] == trigger.steps
    assert regression.steps[9].target["automation_id"] == "109"
    assert regression.steps[8].text != regression.steps[10].text == "No grades to average"
    assert [s.text for s in regression.steps if s.op == "set_text"] == ["48", "82"]
    assert regression.steps[-1].text == "Average: 65.0" and len(EXPECTED) == 8


@pytest.mark.parametrize("index,text", [(10, "No grades match"), (11, "83"), (21, "Average: 82.0")])
def test_changed_expectations_or_inputs_fail_before_launch(tmp_path, index, text):
    code = copy_setup(tmp_path)
    path = code / "scenarios" / PAIR_CASE
    data = read(path)
    data["steps"][index]["text"] = text
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="步骤或预期"):
        GradebookComparison(code, tmp_path / "results")
    assert not (tmp_path / "results").exists()


def observations():
    rows = [Observation(*stage, same_case=True, pid=i, run_id=f"run-{i}") for i, stage in enumerate(STAGES, 1)]
    for r in rows[:2]:
        r.status, r.exception, r.exit_code = "crashed", "ZeroDivisionError", 1
        r.fingerprint = "unhandled_exception|0x00000001|ZeroDivisionError|ZeroDivisionError: division by zero"
        r.total, r.completed, r.current_step, r.last_action = 22, 10, 11, 10
        r.actions, r.findings, r.checks = 7, 1, dict(EARLY)
    rows[1].total, rows[1].replay = 11, "Reproduced"
    for r in rows[2:]:
        fixed = r.key == "fixed"
        r.status = "passed"
        r.completed = r.total = 22 if fixed else 14
        r.actions, r.checks = (14, dict(EXPECTED)) if fixed else (9, dict(NORMAL))
    return rows


def test_five_phases_required_and_exit_can_be_observed_during_click_or_next_wait():
    rows = observations()
    assert verdict(rows)[0] == "verified"
    rows[0] = replace(rows[0], current_step=10, completed=9)
    rows[1] = replace(rows[1], total=10, current_step=10, completed=9)
    assert verdict(rows)[0] == "verified"
    assert verdict(rows[2:])[0] == "unverified"
    assert verdict([replace(rows[0], status="stopped"), *rows[1:]])[0] == "stopped"


@pytest.mark.parametrize("index,changes", [
    (0, {"status": "passed", "findings": 0}), (0, {"last_action": 8}), (0, {"exit_code": 0}),
    (0, {"exception": "ValueError"}), (0, {"checks": {}}),
    (1, {"replay": "Not reproduced"}), (1, {"fingerprint": "unhandled_exception|different"}),
    (1, {"run_id": "run-1"}), (2, {"same_case": False}), (2, {"actions": 13}),
    (2, {"status": "assertion_failed"}), (2, {"status": "incomplete"}), (2, {"findings": 1}),
    (2, {"checks": {**EXPECTED, 11: "No grades match"}}), (2, {"checks": {**EXPECTED, 22: "Average: 82.0"}}),
    (3, {"status": "failed"}), (4, {"completed": 13}), (4, {"run_id": "run-3"}),
])
def test_never_report_a_fix_from_insufficient_evidence(index, changes):
    rows = observations()
    rows[index] = replace(rows[index], **changes)
    assert verdict(rows)[0] == "unverified"


def test_report_escapes_text_and_only_links_existing_evidence(tmp_path):
    job = GradebookComparison(CODE, tmp_path)
    job.directory = tmp_path
    job.records = observations()
    job.records[1].replay = "Not reproduced"
    job.records[1].detail = "<script>unexpected()</script>"
    job.records[2].checks[11] = "<stale>"
    job.status, job.message = verdict(job.records)
    (tmp_path / "run-1").mkdir()
    (tmp_path / "run-1" / "summary.html").write_text("report", encoding="utf-8")
    job._persist()
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "未通过验证" in html and "重放未复现" in html and "同指纹复现" not in html
    assert "<script>" not in html and "&lt;stale&gt;" in html
    assert set(re.findall(r'href="([^"]+)"', html)) == {"comparison.json", "run-1/summary.html"}
    assert read(tmp_path / "comparison.json")["stages"][2]["checks"]["11"] == "<stale>"


def test_changed_script_and_cancelled_run_save_no_success(tmp_path, monkeypatch):
    code = copy_setup(tmp_path)
    monkeypatch.setattr(GuiCampaign, "run", lambda self: pytest.fail("unexpected launch"))
    job = GradebookComparison(code, tmp_path / "batch")
    (code.parent / "demo_target" / FIXED).write_text("# changed", encoding="utf-8")
    job.run()
    assert job.status == "failed" and "发生变化" in job.message
    assert read(job.directory / "comparison.json")["status"] == "failed"
    with pytest.raises(RuntimeError, match="一次"):
        job.run()
    other = GradebookComparison(code, job.root)
    other.stop()
    other.run()
    assert other.status == "stopped" and all(r.status == "skipped" for r in other.records)
    assert job.directory != other.directory and (other.directory / "index.html").is_file()


def test_stop_during_start_does_not_launch_a_process(tmp_path, monkeypatch):
    monkeypatch.setattr(GuiCampaign, "run", lambda self: pytest.fail("unexpected launch"))
    job = GradebookComparison(CODE, tmp_path, on_stage=lambda r: job.stop() if r.status == "running" else None)
    job.run()
    assert job.status == "stopped" and not any(r.pid for r in job.records)
    assert all(r.status == "skipped" for r in job.records[1:])


def test_prelaunch_stop_cancels_an_already_registered_runner(tmp_path, monkeypatch):
    target = CODE.parent / "demo_target"
    runner = GuiCampaign(TargetSpec(target, target / FIXED, "python", "gui"), GuiConfig(),
                         RunStorage(tmp_path), scenario=load_cases(CODE)[0])
    monkeypatch.setattr("app.gui_campaign.subprocess.Popen", lambda *a, **kw: pytest.fail("unexpected launch"))
    runner.stop()
    runner.run()
    assert runner.status == "stopped" and runner.scenario_status == "stopped"
    assert not runner.storage.all_findings()


def boundary_case(regression):
    # No scores on startup, zero as real data, empty filter, threshold, restore both scores.
    s = regression.steps
    steps = (replace(s[2], text="No grades yet"), s[9], s[10],
             replace(s[0], text="0"), s[1], replace(s[2], text="Count: 1 | Average: 0.0"),
             s[3], replace(s[4], text="Average: 0.0"), *s[5:11],
             replace(s[11], text="60"), s[12], replace(s[13], text="Count: 1 | Average: 60.0"),
             s[14], replace(s[15], text="Average: 60.0"), *s[16:19],
             replace(s[19], text="Count: 2 | Average: 30.0"), s[20], replace(s[21], text="Average: 30.0"))
    return GuiScenario("修复版 · 空名册、零分和及格线", steps)


def control_cases(regression):
    s = regression.steps
    wrong = replace(s[10], text="Average: 0.0", timeout=0.7)
    missing = replace(s[10], target={"automation_id": "9000", "control_type": "Text"}, timeout=0.5)
    return [("assertion_failed", GuiScenario("反例 · 错误的空列表文本", (*s[:10], wrong))),
            ("incomplete", GuiScenario("反例 · 控件不存在", (*s[:10], missing))),
            ("passed", boundary_case(regression))]


def run_control(code, root, case):
    target = code.parent / "demo_target"
    runner = GuiCampaign(TargetSpec(target, target / FIXED, "python", "gui"), GuiConfig(max_steps=len(case.steps)),
                         RunStorage(root), scenario=case)
    runner.run()
    folder = runner.storage.run_dir
    row = Observation("fixed", "修复版", FIXED)
    observe(row, folder, case)
    return folder, row


@pytest.mark.desktop
@pytest.mark.skipif(sys.platform != "win32", reason="native Windows Gradebook")
@pytest.mark.parametrize("expected,case", control_cases(load_cases(CODE)[0]),
                         ids=["wrong-text", "missing-control", "zero-and-threshold"])
def test_gradebook_comparison_control_cases(tmp_path, expected, case):
    folder, row = run_control(CODE, tmp_path, case)
    assert row.status == expected and row.pid and row.same_case
    assert not row.findings and not row.fingerprint
    assert not meets_requirement(row, observations()[0])
    if expected == "passed":
        assert row.completed == 25 and len(row.checks) == 10
        assert row.checks[3] == row.checks[14] == "No grades to average"
        assert row.checks[8] == "Average: 0.0" and row.checks[19] == "Average: 60.0"
        assert row.checks[25] == "Average: 30.0"
    else:
        assert row.current_step == 11 and row.completed == 10
        if expected == "assertion_failed":
            assert "No grades to average" in row.detail and "Average: 0.0" in row.detail
        else:
            assert "9000" in row.detail
    assert (folder / "summary.html").is_file()


def test_observe_depends_on_real_control_text_and_full_event_history(tmp_path):
    case = GuiScenario("one", (load_cases(CODE)[0].steps[2],))
    campaign = {"target": {"entry_path": FIXED, "fixed_args": []}, "scenario": asdict(case)}
    (tmp_path / "campaign.json").write_text(json.dumps(campaign), encoding="utf-8")
    summary = dict(total_steps=1, entry=FIXED, status="finished", scenario_status="passed",
                   completed_steps=1, actions=0, findings=0, current_step=1, last_action_step=None)
    (tmp_path / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    events = [{"kind": "started", "pid": 100}, {"kind": "scenario_step_started", "step": 1,
                                              "specification": asdict(case.steps[0])},
              {"kind": "scenario_step_ended", "step": 1, "status": "passed", "control": {"name": "observed"}}]

    def check(data):
        (tmp_path / "gui_events.jsonl").write_text("\n".join(json.dumps(e) for e in data), encoding="utf-8")
        row = Observation("fixed", "修复版", FIXED)
        observe(row, tmp_path, case)
        return row

    assert check(events).checks == {1: "observed"}
    events[1]["specification"]["text"] = "a different input"
    assert not check(events).same_case
    with pytest.raises(ValueError, match="步骤事件"):
        check(events[:-1])
