import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.gui_campaign import GuiCampaign, GuiConfig, UiaDriver, allowed_control, replay_gui_finding
from app.models import TargetSpec
from app.storage import RunStorage


def test_allowlist_is_exact_and_blocks_high_risk_actions():
    assert not allowed_control("Open", "Button", [])
    assert allowed_control("Open", "Button", ["Open"])
    assert not allowed_control("Open file", "Button", ["Open"])
    assert not allowed_control("Send", "Button", ["Send"])
    assert not allowed_control("删除文件", "Button", ["删除文件"])
    assert not allowed_control("Open", "MenuItem", ["Open"])


def test_gui_parameters_are_bounded():
    with pytest.raises(ValueError):
        GuiConfig(max_steps=501)
    with pytest.raises(ValueError):
        GuiConfig(input_text="line1\nline2")


def test_observe_only_waits_for_window_and_never_performs(tmp_path):
    target_file = tmp_path / "target.py"
    target_file.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    seen = []

    class Driver:
        def __init__(self, pid):
            self.scans = 0

        def scan(self):
            self.scans += 1
            if self.scans < 3:
                return False, []
            return True, [({"name": "Open", "control_type": "Button", "automation_id": "1"}, object())]

        def perform(self, control, action):
            seen.append(action)

        def close(self):
            pass

    storage = RunStorage(tmp_path / "runs")
    target = TargetSpec(tmp_path, target_file, "python", "gui")
    runner = GuiCampaign(target, GuiConfig(max_steps=1, startup_timeout=5, interval=0.2), storage, driver_factory=Driver)
    runner.run()
    assert runner.status == "finished"
    assert seen == []
    events = [json.loads(line) for line in (storage.run_dir / "gui_events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(event["kind"] == "state" for event in events)
    assert not storage.all_findings()


def test_driver_rechecks_control_process():
    class Info:
        process_id = 100

    class Control:
        element_info = Info()

        def invoke(self):
            pytest.fail("must not operate on another process")

    driver = UiaDriver.__new__(UiaDriver)
    driver.pid = 200
    with pytest.raises(RuntimeError, match="不属于"):
        driver.perform(Control(), {"control_type": "Button"})


def test_parent_scope_stops_at_process_boundary_and_does_not_reuse_previous_scan():
    driver = UiaDriver.__new__(UiaDriver)
    driver.pid = 22
    foreign = SimpleNamespace(process_id=33, control_type="Window", name="Other app")
    parent = SimpleNamespace(process_id=22, runtime_id=[10, 20], control_type="Pane",
                             automation_id="Form", parent=foreign)
    snapshot = {}
    assert driver._parent_scope(foreign, "Roster", snapshot) == ("", "Roster")
    assert driver._parent_scope(parent, "Roster", snapshot) == ("Form", "Roster")
    parent.parent = SimpleNamespace(process_id=22, control_type="Window", name="New student")
    assert driver._parent_scope(parent, "Roster", {}) == ("Form", "New student")
    parent.parent = parent
    assert driver._parent_scope(parent, "Roster", {}) == ("Form", "Roster")


@pytest.mark.parametrize("ambiguous", [False, True])
def test_replay_rejects_changed_text_and_ambiguous_controls(tmp_path, ambiguous):
    target_file = tmp_path / "target.py"
    target_file.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    descriptor = {"name": "Input", "control_type": "Edit", "automation_id": "1"}
    expected = {**descriptor, "action": "set_text", "text": "ProbeFuzz test" if ambiguous else "changed"}
    actions = []

    class Driver:
        def __init__(self, pid):
            pass

        def scan(self):
            controls = [(descriptor, object())]
            return True, controls * (2 if ambiguous else 1)

        def perform(self, control, action):
            actions.append(action)

        def close(self):
            pass

    storage = RunStorage(tmp_path / "runs")
    runner = GuiCampaign(TargetSpec(tmp_path, target_file, "python", "gui"),
                         GuiConfig(max_steps=1, interval=0.2, allowed_names=["Input"]),
                         storage, replay_actions=[expected], driver_factory=Driver)
    runner.run()
    assert runner.status == "failed"
    assert not actions


@pytest.mark.desktop
@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows UI Automation and an interactive desktop")
def test_native_demo_crash_and_replay(tmp_path):
    target_dir = Path(__file__).resolve().parents[2] / "demo_target"
    target = TargetSpec(target_dir, target_dir / "gui_demo.py", "python", "gui")
    storage = RunStorage(tmp_path / "runs")
    config = GuiConfig(max_steps=3, startup_timeout=15, interval=0.5, allowed_names=["ProbeFuzz Crash"])
    runner = GuiCampaign(target, config, storage)
    runner.run()
    assert runner.status == "finished", runner.error
    findings = storage.all_findings()
    assert len(findings) == 1
    assert findings[0].kind == "crash"
    assert not findings[0].is_confirmed
    assert findings[0].confirmation_count == 0
    replay = replay_gui_finding(storage.get_finding_dir(findings[0].finding_id))
    assert replay["status"] == "Reproduced", replay["message"]
