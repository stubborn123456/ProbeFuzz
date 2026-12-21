"""Cross-check GUI evidence, links, result semantics and text-free handouts."""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from app.gui_html import generate_gui_report
from app.gui_results import summarize_execution
from app.gui_scenarios import load_scenario, parse_scenario
from app.presentation import SCENARIO_LABELS, outcome
from app.report_brief import export_brief, prepare_brief
from app.report_library import catalog, read_record, verify_run

SAMPLES = Path(__file__).resolve().parents[1] / "scenarios"
SECRET = "Private_97<&>名字"


@pytest.mark.parametrize("status,inspection", [("finished", False), ("failed", True)])
def test_process_finding_has_priority_over_non_case_labels(status, inspection):
    result = {"mode": "gui", "status": status, "findings": 1, "inspect_only": inspection}
    assert outcome(result) == "目标崩溃"
    assert outcome({**result, "status": "stopped"}) == "已停止"


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("target,base,number", [
    ("gradebook", "gradebook.json", 4), ("student", "editor-student.json", 8),
])
@pytest.mark.parametrize("kind", ["assertion", "missing"])
def test_each_control_experiment_changes_one_field(target, base, number, kind):
    pos = load_scenario(SAMPLES / base)
    neg = load_scenario(SAMPLES / f"verify-{target}-{kind}.json")
    assert pos.name != neg.name and len(pos.steps) == len(neg.steps)
    for i, (a, b) in enumerate(zip(pos.steps, neg.steps), 1):
        if i != number:
            assert a == b
        elif kind == "assertion":
            assert a.text != b.text and asdict(a) == {**asdict(b), "text": a.text}
        else:
            assert a.text == b.text and a.target["automation_id"] != b.target["automation_id"]
            assert a.target == {**b.target, "automation_id": a.target["automation_id"]}
    if target == "student":
        assert neg.steps[0].text == "演示模式"


def simulated(root, n=1, status="passed", *, actual="", program="demo", run_type="case"):
    run_id = f"run-20261220-133000-{n:06d}"
    folder = root / run_id
    folder.mkdir(parents=True)
    field = {"control_type": "Text", "automation_id": "Private_97_ResultLabel", "window_name": SECRET}
    plan = parse_scenario({"name": SECRET, "steps": [
        {"op": "assert_text", "target": field, "text": "" if status == "passed" else SECRET},
        {"op": "wait", "target": field},
    ]})
    target = dict(input_mode="gui", entry_path=str(root / (program + SECRET + ".exe")), fixed_args=[SECRET])
    cfg = dict(run_id=run_id, scenario=asdict(plan), target=target)
    events = [dict(kind="started", pid=3177321)]
    ok = status == "passed"
    events.append(dict(kind="scenario_step_started", step=1, specification=asdict(plan.steps[0])))
    end = dict(kind="scenario_step_ended", step=1, status="passed" if ok else "not_completed", duration_ms=10)
    if ok:
        end["control"] = {**field, "name": "fallback", "text": actual}
    elif status == "assertion_failed":
        end.update(assertion_failed=True, observed=actual, detail=SECRET)
    events.append(end)
    if ok:
        events.extend([dict(kind="scenario_step_started", step=2, specification=asdict(plan.steps[1])),
                       dict(kind="scenario_step_ended", step=2, status="passed", control={**field, "name": SECRET})])
    else:
        events.append(dict(kind="error", scenario_status=status, message=SECRET))
    d = dict(report_version=2, mode="gui", run_id=run_id, pid=3177321, events=len(events),
             status="finished" if ok else "stopped" if status == "stopped" else "failed",
             scenario_status=status, entry=program + SECRET + ".exe", actions=0, current_step=2 if ok else 1,
             last_action_step=None, findings=0, scenario=plan.name, completed_steps=2 if ok else 0,
             total_steps=2, duration_ms=145, error="" if ok else SECRET, inspect_only=False,
             capture_after=run_type == "trial", replay_of="parent" if run_type == "replay" else None)
    summarize_execution(d, plan, events, False)
    save(folder / "campaign.json", cfg)
    save(folder / "summary.json", d)
    save(folder / "findings.json", [])
    (folder / "gui_events.jsonl").write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    generate_gui_report(folder, d, [], events)
    return read_record(folder)


@pytest.mark.parametrize("status,actual,step_state", [
    ("passed", "", "passed"), ("assertion_failed", "", "assertion_failed"),
    ("assertion_failed", "<script>oops()</script>", "assertion_failed"),
    ("incomplete", None, "incomplete"), ("stopped", None, "stopped"),
])
def test_report_shows_observations_and_escapes_local_data(tmp_path, status, actual, step_state):
    record = simulated(tmp_path, status=status, actual=actual)
    rows = record.data["step_results"]
    assert rows[0]["actual"] == actual and rows[0]["status"] == step_state
    assert rows[1]["status"] == ("passed" if status == "passed" else "not_run")
    assert record.data["checks_failed"] == int(status == "assertion_failed")
    assert record.data["exit_code"] is None
    html = (record.folder / "summary.html").read_text(encoding="utf-8")
    assert SECRET not in html and "Private_97&lt;&amp;&gt;" in html and "<script>" not in html
    assert SCENARIO_LABELS[status] in html and 'id="step-1"' in html
    if actual == "":
        assert "空文本" in html
    if status != "passed":
        assert "未执行" in html
    verify_run(record)


def test_record_catalog_distinguishes_runs_and_handles_old_or_missing_data(tmp_path):
    root = tmp_path / "runs"
    simulated(root, 1)
    simulated(root, 2, run_type="trial")
    simulated(root, 3, run_type="replay")
    simulated(tmp_path / "comparisons/compare-test", 4)
    for n, value in enumerate([{"mode": "gui", "status": "finished", "actions": 1},
                               {"mode": "console"}, {"mode": "gui", "scenario": ["invalid"]},
                               {"mode": "gui", "replays": "invalid"}, {"mode": "gui", "checks_total": 2}], 1):
        folder = root / f"run-legacy-{n}"
        folder.mkdir()
        save(folder / "summary.json", value)
    (root / "run-broken").mkdir()
    (root / "run-broken/summary.json").write_text("{", encoding="utf-8")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*.json")}
    records, skipped = catalog(root)
    assert skipped == 4 and sorted(r.kind for r in records) == ["case", "comparison", "legacy", "replay", "trial"]
    assert sum(r.exportable for r in records) == 1
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*.json")}


def test_brief_is_standalone_and_contains_only_approved_values(tmp_path):
    normal = simulated(tmp_path, 1)
    wrong = simulated(tmp_path, 2, "assertion_failed", actual="Private_97 unexpected name")
    missing = simulated(tmp_path, 3, "incomplete", program="other")
    rows = [missing, normal, wrong]
    assert [r.program for r in prepare_brief(rows)] == [1, 1, 2]
    a = export_brief(rows, tmp_path / "exports")
    b = export_brief(list(reversed(rows)), tmp_path / "exports")
    assert a != b and a.read_bytes() == b.read_bytes()
    content = a.read_text(encoding="utf-8")
    for private in ("Private_97", str(tmp_path), "3177321", "demo", "20261220", "run-", "href=", "src=", "<script"):
        assert private not in content
    assert "3 次图形测试" in content and "程序 02" in content and "错误预期" not in content
    assert all(r.result in content for r in rows)
    with pytest.raises(ValueError):
        prepare_brief([normal, normal])
    with pytest.raises(ValueError):
        prepare_brief([])
    with pytest.raises(ValueError):
        prepare_brief([simulated(tmp_path, 4, run_type="trial")])


def test_same_clock_tick_keeps_each_brief_and_latest_order(tmp_path):
    rows = [simulated(tmp_path)]
    folder = tmp_path / "exports"
    folder.mkdir()
    first = folder / "brief-20261221-103100-123000.html"
    first.write_bytes(b"existing report")
    with patch("app.report_brief.datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 21, 10, 31, 0, 123000, tzinfo=timezone.utc)
        saved = [export_brief(rows, folder) for _ in range(12)]
    assert first.read_bytes() == b"existing report"
    assert len(set(saved)) == 12
    assert sorted(folder.glob("brief-*.html")) == [first, *saved]
    assert len({p.read_bytes() for p in saved}) == 1


@pytest.mark.parametrize("problem", ["pid", "name", "steps", "events", "result", "count", "findings", "control",
                                     "replay", "wrong-readout", "event-order", "changed-after-selection"])
def test_export_rejects_inconsistent_evidence_before_creating_files(tmp_path, problem):
    rec = simulated(tmp_path / "runs")
    base = rec.folder
    data = read(base / "summary.json")
    log = base / "gui_events.jsonl"
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    if problem == "pid":
        data["pid"] += 111
    elif problem == "name":
        data["entry"] = "another.exe"
    elif problem == "steps":
        data["step_results"][0]["actual"] = "not observed"
    elif problem == "events":
        events.pop()
    elif problem == "event-order":
        events[1], events[2] = events[2], events[1]
    elif problem == "result":
        data["scenario_status"] = "incomplete"
    elif problem == "count":
        data["checks_passed"] = 0
    elif problem == "findings":
        save(base / "findings.json", [{}])
    elif problem == "control":
        events[2]["control"]["automation_id"] = "another control"
    elif problem == "replay":
        data["replays"] = {"finding-001": "Reproduced"}
    elif problem == "wrong-readout":
        events[2]["control"]["text"] = "not expected"
        data["step_results"][0]["actual"] = "not expected"
    else:
        data["duration_ms"] += 10
    log.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    save(base / "summary.json", data)
    if problem != "changed-after-selection":
        rec = read_record(base)
    with pytest.raises(ValueError, match="证据核对未通过"):
        export_brief([rec], tmp_path / "exports")
    assert not (tmp_path / "exports").exists()


def test_failed_status_badge_and_stopped_are_distinct(tmp_path):
    first = simulated(tmp_path, 1, "assertion_failed", actual="different")
    second = simulated(tmp_path, 2, "stopped")
    one = (first.folder / "summary.html").read_text(encoding="utf-8")
    two = (second.folder / "summary.html").read_text(encoding="utf-8")
    assert "未通过" in one and "异常结束" not in one and "断言失败" in one
    assert "已停止" in two and "目标崩溃" not in two


def test_failed_assertion_needs_an_actual_reading_even_if_summary_matches(tmp_path):
    rec = simulated(tmp_path / "runs", status="assertion_failed", actual=None)
    with pytest.raises(ValueError, match="失败断言没有证据支持"):
        export_brief([rec], tmp_path / "exports")
    assert not (tmp_path / "exports").exists()


def test_export_does_not_accept_a_stale_selection(tmp_path):
    item = simulated(tmp_path / "runs")
    (item.folder / "gui_events.jsonl").unlink()
    with pytest.raises(ValueError, match="证据核对未通过"):
        export_brief([item], tmp_path / "exports")
    assert not (tmp_path / "exports").exists()
