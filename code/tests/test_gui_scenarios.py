import json
import sys
import threading
from pathlib import Path

import pytest

from app.gui_campaign import GuiCampaign, GuiConfig, replay_gui_finding
from app.gui_scenarios import (ScenarioAssertionFailed, ScenarioIncomplete, ScenarioInterrupted, load_scenario,
                               parse_scenario, wait_for_control)
from app.models import TargetSpec
from app.storage import RunStorage


ROOT = Path(__file__).resolve().parents[2]
STATUS = {"automation_id": "108", "control_type": "Text"}


def test_case_schema_rejects_unknown_actions_and_unbounded_steps():
    step = {"op": "wait", "target": STATUS}
    for invalid in ({**step, "op": "shell"}, {**step, "timeout": 60}, {**step, "target": {}},
                    {**step, "target": {**STATUS, "coordinates": "1, 2"}}):
        with pytest.raises(ValueError, match="步骤 1"):
            parse_scenario({"name": "Example", "steps": [invalid]})


def test_control_lookup_waits_for_the_expected_text_and_checks_for_ambiguity():
    old = ({**STATUS, "name": "old"}, object())
    new = ({**STATUS, "name": "new"}, object())
    states = iter(([old], [new]))
    stop = threading.Event()
    assert wait_for_control(lambda: (True, next(states)), STATUS, 1, stop, lambda: None,
                            text="new", interval=0.01) == new
    with pytest.raises(ScenarioIncomplete, match="2 个"):
        wait_for_control(lambda: (True, [old, new]), STATUS, 0, stop, lambda: None)
    with pytest.raises(ScenarioAssertionFailed, match="old"):
        wait_for_control(lambda: (True, [old]), STATUS, 0, stop, lambda: None, text="new")
    with pytest.raises(ScenarioInterrupted, match="退出"):
        wait_for_control(lambda: (True, [new]), STATUS, 1, stop, lambda: 0)


@pytest.mark.parametrize(("selector", "expected_status"), [
    (STATUS, "assertion_failed"),
    ({"automation_id": "missing", "control_type": "Text"}, "incomplete"),
])
def test_failed_gui_steps_record_the_reason_without_a_crash_finding(tmp_path, selector, expected_status):
    entry = tmp_path / "target.py"
    entry.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")

    class Driver:
        def __init__(self, _pid):
            pass

        def scan_controls(self):
            return True, [({**STATUS, "name": "old"}, object())]

        def close(self):
            pass

    scenario = parse_scenario({"name": "Example", "steps": [
        {"op": "assert_text", "target": selector, "text": "new", "timeout": 0.1},
    ]})
    storage = RunStorage(tmp_path / "runs")
    runner = GuiCampaign(TargetSpec(tmp_path, entry, "python", "gui"), GuiConfig(max_steps=1), storage,
                         driver_factory=Driver, scenario=scenario)
    runner.run()
    report = json.loads((storage.run_dir / "summary.json").read_text(encoding="utf-8"))
    assert report["scenario_status"] == expected_status
    assert (report["completed_steps"], report["total_steps"], report["findings"]) == (0, 1, 0)
    assert report["error"]


@pytest.mark.desktop
@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows UI Automation and an interactive desktop")
def test_gradebook_inspection_and_gui_scenario(tmp_path):
    path = ROOT / "demo_target"
    target = TargetSpec(path, path / "gradebook.py", "python", "gui")
    base = tmp_path / "runs"
    inspection = RunStorage(base)
    inspector = GuiCampaign(target, GuiConfig(max_steps=1, startup_timeout=20), inspection, inspect_only=True)
    inspector.run()
    assert inspector.status == "finished", inspector.error
    controls = json.loads((inspection.run_dir / "gui_controls.json").read_text(encoding="utf-8"))
    assert any(control["automation_id"] == "101" and "set_text" in control["operations"] for control in controls)
    assert any(control["automation_id"] == "104" and "expand" in control["operations"] for control in controls)

    scenario = load_scenario(ROOT / "code" / "scenarios" / "gradebook.json")
    storage = RunStorage(base)
    runner = GuiCampaign(target, GuiConfig(max_steps=len(scenario.steps), startup_timeout=20), storage,
                         scenario=scenario)
    runner.run()
    assert runner.scenario_status == "passed", runner.error
    assert runner.completed_steps == len(scenario.steps)
    assert not storage.all_findings()
    assert (storage.run_dir / "summary.html").is_file()


@pytest.mark.desktop
@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows UI Automation and an interactive desktop")
def test_gradebook_real_exception_and_replay(tmp_path):
    entry = ROOT / "demo_target" / "gradebook.py"
    data = json.loads((ROOT / "code" / "scenarios" / "gradebook-empty-average.json").read_text(encoding="utf-8"))
    data["steps"].append({"op": "assert_text", "target": STATUS, "text": "No grades match"})
    scenario = parse_scenario(data)
    storage = RunStorage(tmp_path / "runs")
    runner = GuiCampaign(TargetSpec(entry.parent, entry, "python", "gui"),
                         GuiConfig(max_steps=len(scenario.steps), startup_timeout=20), storage, scenario=scenario)
    runner.run()
    assert runner.scenario_status == "crashed", runner.error
    finding, = storage.all_findings()
    assert finding.kind == "unhandled_exception"
    assert finding.first_result.return_code == 1
    assert "ZeroDivisionError" in finding.first_result.stderr
    directory = storage.get_finding_dir(finding.finding_id)
    evidence = json.loads((directory / "gui_evidence.json").read_text(encoding="utf-8"))
    assert evidence["last_action_step"] == 10
    assert any(control["name"] == "No grades match" for control in evidence["snapshot"]["controls"])
    replay = replay_gui_finding(directory)
    assert replay["status"] == "Reproduced", replay["message"]
    assert "已重放复现" in (directory / "report.html").read_text(encoding="utf-8")
