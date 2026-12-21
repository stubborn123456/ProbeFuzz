"""Portable-reader setup and UIA readings, without launching any application."""
import subprocess
import sys
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from app import sumatra_demo
from app.discovery import parse_fixed_args
from app.gui_campaign import UiaDriver
from app.gui_results import summarize_execution
from app.gui_scenarios import (ACTION_OPS, CHECK_OPS, GuiScenario, ScenarioAssertionFailed, ScenarioIncomplete,
                               load_scenario, wait_for_control)
from app.report_library import _check_steps
from app.scenario_editor import make_step, operations, save_case, suggest_selector
from app.sumatra_demo import ReaderSession, reader_entry, reader_settings

EDIT = {"control_type": "Edit", "name": "/ 2", "parent_id": "1010"}
PANE = {"control_type": "Pane", "class_name": "SumatraWgDefaultWinClass"}
AREA = (1920, -66, 4480, 1462)


def test_argument_boundaries():
    args = ["-view", "single page", "本地 目录/课程实验 Report.pdf", "", "a&b"]
    if sys.platform == "win32":
        args.extend(['D:\\我的 实验\\', 'x"y', r"D:\A\B.pdf"])
    assert parse_fixed_args(subprocess.list2cmdline(args)) == args
    assert parse_fixed_args("    ") == []
    for char in ("\n", "\0", "\r"):
        with pytest.raises(ValueError):
            parse_fixed_args("a" + char + "b")


def test_pick_one_explicit_reader(tmp_path):
    for file in ("SumatraPDF-3.6.1-64-install.exe", "uninstall.exe", "SumatraPDF.bat", "PDF.exe"):
        (tmp_path / file).touch()
    with pytest.raises(ValueError):
        reader_entry(tmp_path)
    reader = tmp_path / "SumatraPDF-3.6.1-64.exe"
    reader.touch()
    assert reader_entry(tmp_path) == reader.resolve()
    second = tmp_path / "SumatraPDF.exe"
    second.touch()
    with pytest.raises(ValueError):
        reader_entry(tmp_path)
    reader.unlink()
    assert reader_entry(tmp_path) == second.resolve()


@pytest.mark.parametrize("area", [AREA, (-1920, 0, 0, 1032), (0, -900, 1440, -40)])
def test_position_fits_secondary_work_area(area):
    line = next(s for s in reader_settings(area).splitlines() if s.startswith("WindowPos"))
    x, y, width, height = map(int, line.split("=")[1].split())
    assert area[0] < x < x + width < area[2] and area[1] < y < y + height < area[3]
    assert "WindowPos" not in reader_settings(None)
    with pytest.raises(ValueError):
        reader_settings((0, 0, 240, 360))


def test_independent_session_and_display_change(tmp_path, monkeypatch):
    entry = tmp_path / "SumatraPDF.exe"
    root = tmp_path / "独立 配置"
    monkeypatch.setattr(sumatra_demo, "reader_work_area", lambda: AREA)
    session = ReaderSession.new(entry, root)
    assert not root.exists() and session.source.is_file()
    assert parse_fixed_args(session.command_line) == session.arguments
    assert session.arguments[-1] == str(session.document)
    assert ReaderSession.new(entry, root).folder != session.folder
    session.prepare()
    assert session.document.read_bytes() == session.source.read_bytes()
    settings = (session.folder / "SumatraPDF-settings.txt").read_text(encoding="utf-8")
    assert "WindowPos = 2510 -42 1380 1480" in settings
    assert "ZoomIncrement = 25" in settings and "ReuseInstance = false" in settings
    with pytest.raises(FileExistsError):
        session.prepare()
    next_session = ReaderSession.new(entry, root)
    monkeypatch.setattr(sumatra_demo, "reader_work_area", lambda: None)
    with pytest.raises(ValueError, match="显示器"):
        next_session.prepare()
    assert not next_session.folder.exists()


def test_reader_case_roundtrips_in_editor(tmp_path):
    case = load_scenario(Path(__file__).parents[1] / "scenarios" / "sumatra-navigation.json")
    assert len(case.steps) == 12
    assert [s.text for s in case.steps if s.op in CHECK_OPS] == ["1", "2", "1", "缩放: 100%", "1", "缩放: 80%", "1"]
    assert [s.op for s in case.steps if s.op in ACTION_OPS] == ["invoke"] * 4
    assert load_scenario(save_case(case, tmp_path)) == case
    assert "assert_value" in operations({**EDIT, "operations": ["assert_value"]})
    assert "assert_value" not in operations(EDIT)
    pane = {**PANE, "name": "缩放: 80%"}
    assert suggest_selector(pane, [pane]) == PANE
    assert suggest_selector(pane, [pane, {**PANE, "name": "other"}])["name"] == pane["name"]
    for op, target in (("invoke", PANE), ("assert_value", PANE), ("assert_value", {"control_type": "Text", "name": "1"}),
                       ("assert_text", {**EDIT, "class_name": "anything"})):
        with pytest.raises(ValueError):
            make_step(op, target, 1)


def test_only_unique_readable_value_can_pass():
    handle = object()
    def check(expected, read, count=1):
        return wait_for_control(lambda: (True, [(EDIT, handle)] * count), EDIT, 0, Event(), lambda: None,
                                text=expected, value_reader=read)
    assert check("2", lambda c: "2" if c is handle else None)[0]["value"] == "2"
    assert check("", lambda c: "")[0]["value"] == ""
    assert "value" not in EDIT
    with pytest.raises(ScenarioIncomplete, match="无法读取"):
        check("/ 2", lambda c: None)
    with pytest.raises(ScenarioIncomplete, match="匹配控件"):
        check("2", lambda c: pytest.fail("ambiguous value read"), 2)
    with pytest.raises(ScenarioAssertionFailed) as failure:
        check("/ 2", lambda c: "2")
    assert failure.value.observed == "2"


def test_value_scope_and_length():
    driver = object.__new__(UiaDriver)
    driver.pid = 123
    info = SimpleNamespace(process_id=123, control_type="Edit", element=SimpleNamespace(CurrentIsPassword=False))
    ctrl = SimpleNamespace(element_info=info, iface_value=SimpleNamespace(CurrentValue="2"), is_visible=lambda: True)
    assert driver.read_value(ctrl) == "2"
    for key, value in (("process_id", 124), ("control_type", "Text")):
        previous = getattr(info, key)
        setattr(info, key, value)
        assert driver.read_value(ctrl) is None
        setattr(info, key, previous)
    info.element.CurrentIsPassword = True
    assert driver.read_value(ctrl) is None
    info.element.CurrentIsPassword = False
    for value in (None, "first\nsecond", "x" * 257):
        ctrl.iface_value.CurrentValue = value
        assert driver.read_value(ctrl) is None
    ctrl.iface_value.CurrentValue = "2"
    ctrl.is_visible = lambda: False
    assert driver.read_value(ctrl) is None


def test_report_checks_observed_value_independently_of_label():
    case = GuiScenario("页码", (make_step("assert_value", EDIT, 1, "2"),))
    data = {"scenario_status": "passed", "status": "finished", "pid": 14}
    control = {**EDIT, "value": "2"}
    events = [{"kind": "scenario_step_started", "step": 1},
              {"kind": "scenario_step_ended", "step": 1, "control": control, "status": "passed"}]
    summarize_execution(data, case, events, False)
    assert data["checks_total"] == data["checks_passed"] == 1
    assert data["step_results"][0]["actual"] == "2"
    _check_steps(case, events, data)
    control["value"] = "1"
    with pytest.raises(ValueError, match="实际读数"):
        _check_steps(case, events, data)
