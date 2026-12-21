import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import gui_combo
from app.gui_campaign import GuiCampaign, GuiConfig, UiaDriver
from app.gui_scenarios import ScenarioIncomplete, ScenarioInterrupted, load_scenario, parse_scenario
from app.models import TargetSpec
from app.storage import RunStorage


def combo(expand, state=0):
    return SimpleNamespace(iface_expand_collapse=SimpleNamespace(
        Expand=expand, CurrentExpandCollapseState=state))


@pytest.mark.parametrize("state", (True, False, None))
def test_combo_checks_result_and_never_retries_custom_controls(monkeypatch, state):
    calls = []

    def message(ctrl, pid, *, show):
        assert pid == 123
        if show:
            calls.append("show")
        return True if "show" in calls else state

    monkeypatch.setattr(gui_combo, "_combo_message", message)
    control = combo(lambda: calls.append("uia"))
    if state is None:
        with pytest.raises(ScenarioIncomplete, match="仍未展开"):
            gui_combo.expand_combo(control, 123, threading.Event(), 0.1)
    else:
        assert gui_combo.expand_combo(control, 123, threading.Event(), 0.1) == ("uia" if state else "win32")
    assert calls == (["uia", "show"] if state is False else ["uia"])


def test_stop_while_expanding_prevents_follow_up_request(monkeypatch):
    stop = threading.Event()
    monkeypatch.setattr(gui_combo, "_combo_message", lambda *a, **k: pytest.fail("operation after stop"))
    with pytest.raises(ScenarioInterrupted):
        gui_combo.expand_combo(combo(stop.set), 123, stop, 0.1)


def test_native_combo_stays_closed_is_not_success(monkeypatch):
    shows = []

    def closed(ctrl, pid, *, show):
        if show:
            shows.append(pid)
        return False

    monkeypatch.setattr(gui_combo, "_combo_message", closed)
    with pytest.raises(ScenarioIncomplete, match="未执行选项"):
        gui_combo.expand_combo(combo(lambda: None), 41, threading.Event(), 0.1)
    assert shows == [41]


@pytest.mark.parametrize("expanded", [False, True])
def test_expansion_failure_and_missing_item_have_distinct_evidence(tmp_path, expanded):
    target = tmp_path / "idle.py"
    target.write_text("import time\ntime.sleep(20)\n", encoding="utf-8")
    selector = {"control_type": "ComboBox", "automation_id": "104"}
    case = parse_scenario({"name": "Dropdown", "steps": [
        {"op": "expand", "target": selector},
        {"op": "select", "target": {"control_type": "ListItem", "name": "Missing"}, "timeout": 0.1},
    ]})

    class Driver:
        def __init__(self, _):
            pass

        def scan_controls(self):
            return True, [({**selector, "window_name": "Test form"}, object())]

        def perform_step(self, control, step):
            assert step.op == "expand"
            if not expanded:
                raise ScenarioIncomplete("下拉框仍未展开")
            return "uia"

        def close(self):
            pass

    storage = RunStorage(tmp_path / "runs")
    runner = GuiCampaign(TargetSpec(tmp_path, target, "python", "gui"), GuiConfig(), storage,
                         driver_factory=Driver, scenario=case)
    runner.run()
    assert runner.scenario_status == "incomplete" and not storage.all_findings()
    assert "Test form" in runner.error
    assert ("第 2 步" in runner.error and "选项仍不可用" in runner.error) if expanded else (
        "第 1 步" in runner.error and "仍未展开" in runner.error)
    events = (storage.run_dir / "gui_events.jsonl").read_text(encoding="utf-8")
    assert ("combo_expanded" in events) == expanded and "option_ready" not in events


@pytest.mark.skipif(sys.platform != "win32", reason="Windows controls")
def test_native_fallback_checks_pid_and_class_before_messaging(monkeypatch):
    import win32gui
    import win32process

    control = SimpleNamespace(element_info=SimpleNamespace(handle=123, control_type="ComboBox", process_id=12))
    monkeypatch.setattr(win32gui, "SendMessageTimeout", lambda *a: pytest.fail("not a matching combo"))
    monkeypatch.setattr(win32gui, "IsWindow", lambda hwnd: True)
    monkeypatch.setattr(win32process, "GetWindowThreadProcessId", lambda hwnd: (0, 13))
    with pytest.raises(ScenarioIncomplete, match="当前进程"):
        gui_combo._combo_message(control, 12, show=True)
    monkeypatch.setattr(win32process, "GetWindowThreadProcessId", lambda hwnd: (0, 12))
    monkeypatch.setattr(win32gui, "GetClassName", lambda hwnd: "CustomPanel")
    assert gui_combo._combo_message(control, 12, show=True) is None


@pytest.mark.desktop
@pytest.mark.skipif(sys.platform != "win32", reason="Requires the native Gradebook window")
def test_native_combo_recovers_silent_expand_and_selects_real_option(tmp_path):
    """Only the initial provider no-op is simulated. The popup and every other action are real."""
    root = Path(__file__).resolve().parents[2]
    demo = root / "demo_target"
    target = TargetSpec(demo, demo / "gradebook.py", "python", "gui")
    scenario = load_scenario(root / "code/scenarios/gradebook.json")

    class NoOpExpand(UiaDriver):
        def perform_step(self, control, step):
            if step.op == "expand":
                control = SimpleNamespace(
                    element_info=control.element_info, is_visible=control.is_visible, is_enabled=control.is_enabled,
                    iface_expand_collapse=SimpleNamespace(Expand=lambda: None))
            return super().perform_step(control, step)

    storage = RunStorage(tmp_path / "runs")
    runner = GuiCampaign(target, GuiConfig(startup_timeout=20), storage,
                         scenario=scenario, driver_factory=NoOpExpand)
    runner.run()
    assert runner.scenario_status == "passed", runner.error
    events = [json.loads(line) for line in (storage.run_dir / "gui_events.jsonl").read_text(
        encoding="utf-8").splitlines()]
    assert [e["method"] for e in events if e["kind"] == "combo_expanded"] == ["win32"]
    assert [e["control"]["name"] for e in events if e["kind"] == "option_ready"] == ["Passing grades"]
    assert runner.completed_steps == 14
