"""Editor invariants, independent of the Windows desktop or the Tk event loop."""
import json
from pathlib import Path

import pytest

from app import scenario_editor as editor
from app.gui_campaign import GuiCampaign, GuiConfig
from app.gui_scenarios import GuiScenario, load_scenario
from app.models import TargetSpec
from app.storage import RunStorage

SAMPLES = Path(__file__).resolve().parents[1] / "scenarios"
ROW = dict(name="软件二班", control_type="ListItem", window_name="新增学生", automation_id="",
           parent_id="StudentGroup", enabled=True, operations=["select"])
TEXT = dict(name="13", control_type="Text", automation_id="ResultCount", window_name="名册",
            parent_id="", enabled=True, operations=[])
STATUS = {"control_type": "Text", "automation_id": "ResultCount"}
WAIT = editor.make_step("wait", STATUS, 3)
CHECK = editor.make_step("assert_text", STATUS, "1.5", "13")


def test_roundtrip_all_bundled_scenarios_and_readable_preview(tmp_path):
    paths = sorted(SAMPLES.glob("*.json"))
    assert len(paths) >= 8
    for path in paths:
        case = load_scenario(path)
        assert editor.Timeline(case.steps).scenario(case.name) == case
        file = editor.save_case(case, tmp_path)
        assert file.read_bytes() == editor.encode_case(case)
        assert load_scenario(file) == case
        data = json.loads(file.read_bytes())
        assert all(None not in step.values() for step in data["steps"])


def test_selectors_prefer_id_and_disambiguate_parent_and_dialog():
    assert editor.suggest_selector(TEXT, [TEXT]) == STATUS
    assert editor.matches({**TEXT, "name": "14"}, STATUS)
    other = dict(ROW, window_name="名册", parent_id="Filter")
    items = [dict(ROW, operations=[], parent_id="", window_name=""), ROW, other]
    locator = editor.suggest_selector(ROW, items)
    assert locator == {"control_type": "ListItem", "name": "软件二班",
                       "parent_id": "StudentGroup", "window_name": "新增学生"}
    editor.check_selection(ROW, locator, items, "select")
    assert not editor.matches(other, locator)
    twin = dict(TEXT, name="总计")
    assert editor.suggest_selector(TEXT, [TEXT, twin]) == {**STATUS, "name": "13"}


def test_filter_and_sort_do_not_change_indices_or_hide_duplicate_locators():
    disabled = dict(ROW, enabled=False)
    items = [disabled, TEXT, ROW]
    assert list(editor.filter_controls(items, "软件二班 生 group", "active")) == [(2, ROW)]
    assert list(editor.filter_controls(items, "文本 ReSULT", "Text")) == [(1, TEXT)]
    assert not list(editor.filter_controls(items, "13", "Button"))
    assert sorted(editor.filter_controls(items), key=editor.library_order)[0] == (2, ROW)
    with pytest.raises(ValueError, match="匹配到 2"):
        editor.check_selection(ROW, editor.suggest_selector(ROW, items), items, "select")
    with pytest.raises(ValueError, match="找不到"):
        editor.check_selection(ROW, {**STATUS, "name": "13"}, [TEXT, ROW], "select")


def test_unavailable_or_unaddressable_controls_cannot_create_actions():
    for control in (dict(ROW, enabled=False), dict(ROW, operations=[]), TEXT):
        assert editor.operations(control) == ["assert_text", "wait"]
        with pytest.raises(ValueError, match="支持此操作"):
            editor.check_selection(control, editor.suggest_selector(control, [control]), [control], "select")
    for name in ("", "   ", "abc\nxyz", "\0", "a" * 257):
        empty = dict(ROW, name=name)
        with pytest.raises(ValueError, match="ID"):
            editor.check_selection(empty, editor.suggest_selector(empty, [empty]), [empty], "wait")


def test_edit_form_applies_only_relevant_parameters():
    assert editor.make_step("wait", STATUS, 3, "ignore", "up") == WAIT
    assert editor.make_step("scroll", STATUS, 0.1, "ignore", "left").direction == "left"
    assert editor.make_step("set_text", STATUS, 15, "").text == ""
    assert editor.make_step("assert_text", STATUS, 5, "  中文  ").text == "  中文  "
    for seconds in ("", "NaN", "inf", 0.01, 16, None, "一"):
        with pytest.raises(ValueError, match="等待时间"):
            editor.make_step("wait", STATUS, seconds)
    for op, text in (("unknown", ""), ("set_text", "a" * 257), ("assert_text", "a\nb"), ("scroll", "")):
        with pytest.raises(ValueError):
            editor.make_step(op, STATUS, "3", text, "invalid")


def test_timeline_edits_revalidate_prefix_and_support_redo():
    history = editor.Timeline((WAIT, CHECK))
    snap = editor.Snapshot((WAIT,), [TEXT])
    assert snap.applies_to(history.steps) and snap.label == "第 1 步后"
    assert history.scenario("试跑", 1).steps == (WAIT,)
    assert history.move(0, -1) == 0 and not history.can_undo
    assert history.move(0, 1) == 1 and not snap.applies_to(history.steps)
    history.undo()
    assert history.steps == (WAIT, CHECK) and snap.applies_to(history.steps)
    history.redo()
    assert history.steps == (CHECK, WAIT)
    history.delete(0)
    history.put(CHECK)
    assert history.duplicate(1) == 2
    history.put(WAIT, 2)
    assert history.steps == (WAIT, CHECK, WAIT)
    history.undo()
    assert history.can_redo
    history.delete(2)
    assert not history.can_redo
    history.delete(1)
    history.delete(0)
    assert not snap.applies_to(history.steps)
    with pytest.raises(ValueError, match="至少一个"):
        history.scenario("空用例")


def test_size_and_step_limits_are_atomic(tmp_path):
    history = editor.Timeline([WAIT] * 30)
    for attempt in (lambda: history.put(CHECK), lambda: history.duplicate(0)):
        with pytest.raises(ValueError, match="30"):
            attempt()
        assert history.steps == (WAIT,) * 30 and not history.can_undo
    with pytest.raises(ValueError, match="用例名称"):
        history.scenario(" ")
    long_text = "值" * 256
    long_target = {**STATUS, "window_name": long_text, "parent_id": long_text, "name": long_text}
    big = editor.make_step("assert_text", long_target, "1", long_text)
    with pytest.raises(ValueError, match="64 KiB"):
        editor.save_case(GuiScenario("大文件", (big,) * 30), tmp_path)
    assert not list(tmp_path.iterdir())


def test_quick_save_creates_separate_safe_files_even_for_reserved_names(tmp_path):
    folder = tmp_path / "我的用例"
    for name in ("CON", "aux.txt", "NUL.", "COM3", "LPT2", "   ... ", r"..\a:/b*?|<>"):
        case = GuiScenario(name, (WAIT,))
        path = editor.save_case(case, folder)
        second = editor.save_case(case, folder)
        assert path.parent == second.parent == folder and path != second
        assert load_scenario(path) == load_scenario(second) == case


def test_explicit_save_as_is_atomic_on_failure(tmp_path, monkeypatch):
    file = tmp_path / "旧版.json"
    file.write_bytes(b"original")
    case = GuiScenario("新用例", (CHECK,))
    with pytest.raises(ValueError, match="json"):
        editor.save_case(case, tmp_path, destination=file.with_suffix(".txt"))

    def locked(*args):
        raise PermissionError("locked")

    with monkeypatch.context() as m:
        m.setattr(editor.os, "replace", locked)
        with pytest.raises(PermissionError):
            editor.save_case(case, tmp_path, destination=file)
    assert file.read_bytes() == b"original" and list(tmp_path.iterdir()) == [file]
    assert editor.save_case(case, tmp_path, destination=file) == file
    assert load_scenario(file) == case


def test_capture_requires_a_scenario_and_a_separate_inspection_mode():
    for scenario, inspect_only in ((None, False), (GuiScenario("测试", (WAIT,)), True)):
        with pytest.raises(ValueError, match="用例"):
            GuiCampaign(None, None, None, capture_after=True, inspect_only=inspect_only, scenario=scenario)


@pytest.mark.parametrize("mode,expected", [
    ("success", "passed"), ("empty", "incomplete"), ("mismatch", "assertion_failed"),
])
def test_snapshot_only_published_for_successful_trial(tmp_path, mode, expected):
    entry = tmp_path / "target.py"
    entry.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    captures = []
    calls = []

    class Driver:
        def __init__(self, pid):
            self.pid = pid

        def scan_controls(self, *, include_patterns=False):
            if include_patterns:
                calls.append("inspect")
                return (False, []) if mode == "empty" else (True, [(ROW, object())])
            return True, [(TEXT, object())]

        def close(self):
            calls.append("close")

    storage = RunStorage(tmp_path / "runs")
    step = editor.make_step("assert_text", STATUS, "0.1", "14" if mode == "mismatch" else "13")
    job = GuiCampaign(TargetSpec(tmp_path, entry, "python", "gui"), GuiConfig(max_steps=1), storage,
                      driver_factory=Driver, scenario=GuiScenario("试跑", (step,)), capture_after=True,
                      on_controls=captures.append)
    job.run()
    summary = json.loads((storage.run_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["capture_after"] and summary["scenario_status"] == expected
    assert "编辑器试跑" in (storage.run_dir / "summary.html").read_text(encoding="utf-8")
    assert summary["findings"] == 0
    assert (storage.run_dir / "gui_controls.json").exists() == (mode == "success")
    assert captures == ([[ROW]] if mode == "success" else [])
    assert calls == (["close"] if mode == "mismatch" else ["inspect", "close"])
    assert job.status == ("finished" if mode == "success" else "failed")
