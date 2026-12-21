"""Build checks plus an independent black-box test using an isolated, persistent profile."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from app.discovery import scan_directory
from app.gui_campaign import GuiCampaign, GuiConfig, UiaDriver
from app.gui_scenarios import load_scenario, parse_scenario
from app.models import TargetSpec
from app.storage import RunStorage
from app.ui_layout import STUDENT_EXAMPLES

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"


def test_student_cases_match_menu_and_always_check_mode_first():
    keys = [key for key, _ in STUDENT_EXAMPLES]
    assert len(set(keys)) == len(keys) == 6
    assert {p.stem for p in SCENARIOS.glob("student-*.json")} == {"student-" + key for key in keys}
    for key in keys:
        case = load_scenario(SCENARIOS / f"student-{key}.json")
        first = case.steps[0]
        assert first.op == "assert_text" and first.text == "演示模式"
        assert first.target == {"control_type": "Text", "automation_id": "ModeLabel"}
        for step in case.steps:
            if step.op == "select":
                assert step.target.get("parent_id"), "Disambiguate dropdown popups and rows"


def test_student_domain_and_clean_build(student_project):
    folder = student_project / "StudentManager"
    result = subprocess.run([os.environ["COMSPEC"], "/d", "/c", "build.cmd", "test"],
                            cwd=folder, capture_output=True, timeout=60)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert b"StudentManager domain checks passed:" in result.stdout
    assert scan_directory(folder / "bin") == [(folder / "bin" / "StudentManager.exe", "exe")]


@pytest.mark.desktop
def test_student_wpf_routed_events(student_project):
    folder = student_project / "StudentManager"
    result = subprocess.run([os.environ["COMSPEC"], "/d", "/c", "build.cmd", "test-ui"],
                            cwd=folder, capture_output=True, timeout=60)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert b"WPF event checks passed: 15" in result.stdout
    assert scan_directory(folder / "bin") == [(folder / "bin" / "StudentManager.exe", "exe")]


@pytest.mark.desktop
def test_student_dialog_scope_when_only_owner_is_enumerated(student_project, tmp_path):
    """An owned WPF dialog can appear in the UIA tree before the next EnumWindows call."""
    import win32api
    import win32con
    import win32gui
    from app.windowing import secondary_work_area

    directory = student_project / "StudentManager" / "bin"
    target = TargetSpec(directory, directory / "StudentManager.exe", "exe", "gui", ["--demo"])
    windows = set()

    def main_only(pid):
        driver = UiaDriver(pid)
        wrap = driver._wrap_window

        def wrap_main(handle):
            # Only restrict which top-level handles the scanner starts from.
            # All child controls and operations come from the real WPF process.
            title = win32gui.GetWindowText(handle)
            if title == "新增学生" or title.startswith("StudentManager"):
                monitor = win32api.GetMonitorInfo(win32api.MonitorFromWindow(handle, 2))
                style = win32gui.GetWindowLong(handle, win32con.GWL_EXSTYLE)
                windows.add((title, monitor["Device"], bool(monitor["Flags"] & 1),
                             bool(style & win32con.WS_EX_NOACTIVATE)))
            if not title.startswith("StudentManager"):
                raise LookupError("Owned window not in the initial handle list")
            return wrap(handle)

        driver._wrap_window = wrap_main
        return driver

    case = json.loads((SCENARIOS / "student-enroll.json").read_text(encoding="utf-8"))
    case["steps"] = case["steps"][:7] + [
        {"op": "invoke", "target": {"control_type": "Button", "automation_id": "CancelEdit",
                                    "window_name": "新增学生"}},
        {"op": "assert_text", "target": {"control_type": "Text", "automation_id": "ResultCount"}, "text": "12"},
    ]
    job = GuiCampaign(target, GuiConfig(startup_timeout=20), RunStorage(tmp_path / "runs"),
                      driver_factory=main_only, scenario=parse_scenario(case))
    job.run()
    assert job.scenario_status == "passed", job.error
    assert job.completed_steps == 9
    assert len({title for title, _, _, _ in windows}) == 2
    assert len({device for _, device, _, _ in windows}) == 1
    if secondary_work_area():
        assert all(not primary and quiet for _, _, primary, quiet in windows)


@pytest.mark.desktop
def test_student_local_restart_and_demo_guard(student_project, tmp_path):
    directory = student_project / "StudentManager" / "bin"
    target = TargetSpec(directory, directory / "StudentManager.exe", "exe", "gui",
                        ["--data-dir", str(tmp_path / "本地名册 01")])

    def run(case):
        storage = RunStorage(tmp_path / "runs")
        job = GuiCampaign(target, GuiConfig(startup_timeout=20), storage, scenario=case)
        job.run()
        summary = json.loads((storage.run_dir / "summary.json").read_text(encoding="utf-8"))
        assert summary["findings"] == 0
        return summary

    # The bundled scenarios must refuse to mutate a persistent profile, even when a user
    # manually chooses the example JSON but forgets its startup argument.
    guarded = run(load_scenario(SCENARIOS / "student-enroll.json"))
    assert guarded["scenario_status"] == "assertion_failed" and guarded["actions"] == 0
    assert guarded["current_step"] == 1

    def step(operation, kind, automation_id, text=None):
        spec = {"op": operation, "target": {"control_type": kind, "automation_id": automation_id}}
        if text is not None:
            spec["text"] = text
        return spec

    added = run(parse_scenario({"name": "本地保存", "steps": [
        step("assert_text", "Text", "ResultCount", "12"),
        step("invoke", "Button", "NewStudent"),
        step("set_text", "Edit", "StudentName", "顾星澜"),
        step("invoke", "Button", "SaveStudent"),
        step("assert_text", "Text", "ResultCount", "13"),
    ]}))
    assert added["scenario_status"] == "passed", added
    reopened = run(parse_scenario({"name": "重新打开名册", "steps": [
        step("assert_text", "Text", "ResultCount", "13"),
        step("set_text", "Edit", "SearchBox", "S1013"),
        step("assert_text", "Text", "DetailName", "顾星澜"),
        step("assert_text", "Text", "DetailStatus", "待录入"),
    ]}))
    assert reopened["scenario_status"] == "passed", reopened
