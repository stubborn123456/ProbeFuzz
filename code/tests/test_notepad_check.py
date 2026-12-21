"""Offline regression tests. No installed Notepad++ or interactive desktop is required."""
import codecs
import json
import sys
import threading
from dataclasses import replace
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest

from app import notepad_check as checker
from app import notepad_driver as driver
from app.gui_campaign import UiaDriver
from app.gui_scenarios import GuiStep, ScenarioIncomplete, parse_scenario
from app.notepad_check import EditorCrash, NotepadExperiment, load_case
from app.notepad_files import (CHECKS, COMPARISONS, FILES, PLAN, STEPS, FileDifference, arguments,
                               compare, describe, entry_path, examples, expected, read_documents)
from app.notepad_report import totals, verdict


@pytest.fixture
def folder(tmp_path):
    directory = tmp_path / "编辑器 便携版"
    directory.mkdir()
    (directory / "notepad++.exe").touch()
    return directory


def test_entry_requires_editor_and_localization(folder):
    with pytest.raises(ValueError, match="程序目录"):
        entry_path(folder.parent, "en")
    with pytest.raises(ValueError, match="简体中文语言文件"):
        entry_path(folder, "zh-cn")
    with pytest.raises(ValueError, match="简体中文或英文"):
        entry_path(folder, "other")
    assert entry_path(folder, "en") == folder / "notepad++.exe"
    (folder / "localization").mkdir()
    (folder / "localization/chineseSimplified.xml").touch()
    assert entry_path(folder, "zh-cn") == entry_path(folder, "en")


def test_arguments_isolate_profiles_and_open_original_tab_last(tmp_path):
    documents = tmp_path / "课程 文档"
    editable, readonly = tmp_path / "首次 设置", tmp_path / "重开"
    args = arguments(editable, documents, "zh-cn", False, (1920, 0, 3840, 1080))
    assert args[:4] == ["-multiInst", "-nosession", "-noPlugin", "-Lzh-cn"]
    assert args[-3:] == [str(documents / name) for name in reversed(FILES)]
    assert "-ro" not in args and "-settingsDir=" + str(editable) in args
    assert "-x2260" in args and "-y140" in args
    second = arguments(readonly, documents, "en", True, (-1600, -120, 0, 900))
    assert "-Len" in second and "-ro" in second and second[-3:] == args[-3:]
    assert not any(s.startswith("-x") or s.startswith("-y") for s in second)
    root = ElementTree.parse(readonly / "config.xml")
    settings = {item.attrib["name"]: item for item in root.findall(".//GUIConfig")}
    assert settings["RememberLastSession"].text == "no" and settings["noUpdate"].text == "yes"
    assert settings["Backup"].attrib["isSnapshotMode"] == "no"
    assert int(settings["AppPosition"].attrib["x"]) < 0
    with pytest.raises(FileExistsError):
        arguments(readonly, documents, "en", True, None)
    with pytest.raises(ValueError, match="副屏"):
        arguments(tmp_path / "tiny", documents, "en", False, (1920, 0, 2380, 410))
    assert not (tmp_path / "tiny").exists()


def test_examples_cover_text_bom_surrogate_pair_and_eol():
    original, output = examples(), expected()
    a, b, c = FILES
    assert [len(original[n]) for n in FILES] == [65, 39, 34]
    assert [len(output[n]) for n in FILES] == [63, 46, 25]
    assert output[a] == original[a].decode().upper().replace("\r\n", "\n").encode()
    assert original[b].startswith(codecs.BOM_UTF8) and output[b].startswith(codecs.BOM_UTF16_LE)
    assert "😃" in output[b].decode("utf-16")
    assert output[b].decode("utf-16") == original[b].decode("utf-8-sig").replace("\n", "\r\n")
    assert output[c].startswith(codecs.BOM_UTF8) and original[c].startswith(codecs.BOM_UTF16_LE)
    assert original[c].decode("utf-16") == output[c].decode("utf-8-sig")
    assert describe(b"\r\n\n\r")["eol"] == "CRLF+LF+CR"
    assert describe(b"")["eol"] == "无"
    assert describe(output[b][:-1])["text"] is None
    assert describe(b"\xff")["encoding"] == "无法按预期解码"


def test_directory_must_contain_three_small_regular_files(tmp_path):
    for name, data in expected().items():
        (tmp_path / name).write_bytes(data)
    assert read_documents(tmp_path) == expected()
    (tmp_path / FILES[0]).write_bytes(b"a" * 4097)
    with pytest.raises(FileDifference, match="大小"):
        read_documents(tmp_path)
    (tmp_path / "extra").touch()
    with pytest.raises(FileDifference, match="清单"):
        read_documents(tmp_path)


def test_byte_comparison_catches_same_length_mutation_and_suffix_loss():
    compare(expected(), expected())
    with pytest.raises(FileDifference, match="第 3 字节"):
        compare({"a": b"abc"}, {"a": b"abx"})
    with pytest.raises(FileDifference, match="第 3 字节"):
        compare({"a": b"abc"}, {"a": b"ab"})
    with pytest.raises(FileDifference, match="清单"):
        compare({"a": b""}, {})


def test_registered_cases_cover_undo_redo_and_reopen_every_tab():
    edit, reopen = load_case("edit").steps, load_case("reopen").steps
    assert len(edit) == 30 and len(reopen) == 11 and len(edit + reopen) == STEPS
    assert sum(s.op.startswith("assert_") for s in edit + reopen) == CHECKS == 26
    assert COMPARISONS == 6 and PLAN == {"edit": (30, 17), "reopen": (11, 9)}
    assert edit[1].text == edit[7].text == examples()[FILES[0]].decode()
    assert edit[5].text == edit[9].text == edit[1].text.upper()
    assert [s.target["name"] for s in reopen if s.op == "assert_selected"] == list(FILES)
    assert [s.text for s in reopen if s.target["control_type"] == "Pane"] == [
        describe(expected()[name])["text"] for name in FILES]
    assert {int(s.target["automation_id"]) for s in edit if s.op == "invoke"} == set(driver.MENU)
    assert [int(s.target["automation_id"]) for s in reopen if s.op == "invoke"] == [44087, 44086]
    with pytest.raises(ValueError, match="未知"):
        load_case("invalid")


def test_shortened_case_cannot_pass_with_fewer_checks(monkeypatch):
    case = load_case("edit")
    monkeypatch.setattr(checker, "load_scenario", lambda path: replace(case, steps=case.steps[:-1]))
    with pytest.raises(ValueError, match="验证计划"):
        load_case("edit")


def test_multiline_expectations_only_for_scintilla_text():
    def parse(text, target, op="assert_text"):
        return parse_scenario({"name": "编辑", "steps": [{"op": op, "target": target, "text": text}]})

    editor = {"control_type": "Pane", "class_name": "Scintilla"}
    assert parse("A\r\nB\n", editor).steps[0].text == "A\r\nB\n"
    for bad in ("a\x00b", "a" * 257, 33, None):
        with pytest.raises(ValueError):
            parse(bad, editor)
    for target in ({"control_type": "Pane"}, {"control_type": "Edit"}, {**editor, "class_name": "Other"}):
        with pytest.raises(ValueError):
            parse("x\ny", target)
    with pytest.raises(ValueError):
        parse("x\ny", {"control_type": "Edit"}, "set_text")
    with pytest.raises(ValueError):
        parse("已聚焦", {"control_type": "TabItem"}, "assert_selected")


def test_read_selection_rejects_unrelated_tab():
    reader = object.__new__(UiaDriver)
    reader.pid = 97
    info = SimpleNamespace(process_id=97, control_type="TabItem", element=SimpleNamespace(CurrentIsPassword=False))
    item = SimpleNamespace(element_info=info, is_visible=lambda: True,
                           iface_selection_item=SimpleNamespace(CurrentIsSelected=True))
    assert reader.read_selection(item) == "已选中"
    item.iface_selection_item.CurrentIsSelected = False
    assert reader.read_selection(item) == "未选中"
    info.process_id = 98
    assert reader.read_selection(item) is None
    info.process_id = 97
    info.element.CurrentIsPassword = True
    assert reader.read_selection(item) is None


def test_menu_scope_and_status_bar():
    a, b, c = FILES
    assert driver.menu_label("&Save\tCtrl+S") == "Save"
    assert driver.menu_label("保存(&S)\tCtrl+S") == "保存"
    assert 41006 in driver.available(a, True, False) and 41006 not in driver.available(a, False, False)
    assert 44087 not in driver.available(a, True, False)
    assert driver.available(a, False, True) == [44087] and driver.available(b, False, True) == [44086]
    assert not driver.available(c, False, True) and not driver.available(a, True, True)
    assert driver.status_text(["type", "len", "col", "Unix (LF)", "UTF-8", "INS"]) == "Unix (LF) · UTF-8"
    for parts in ([], ["A"] * 5, ["A"] * 7, ["A"] * 4 + ["", "INS"]):
        with pytest.raises(ScenarioIncomplete):
            driver.status_text(parts)


@pytest.mark.skipif(sys.platform != "win32", reason="native menu constants")
def test_command_rechecks_active_tab_enabled_state_and_save(monkeypatch):
    # No native window is touched. The driver must recheck identity immediately before dispatch.
    d = object.__new__(driver.NotepadDriver)
    d.pid, d.lang, d.readonly = 123, "en", False
    d.config = SimpleNamespace(close_window=True)
    d._stop = threading.Event()
    first, second, _ = FILES
    d.proof = {"commands": [], "views": {first: {"modified": True}}}
    dirty = (10, "*doc", first, True)
    current = (10, "second", second, False)
    d._window = lambda: current
    sent = []

    def send(*args):
        nonlocal current
        sent.append(args[-1])
        current = (10, "doc", first, False)

    save = GuiStep("invoke", {"control_type": "MenuItem", "automation_id": "41006"})
    enabled = True
    monkeypatch.setattr(driver, "_send", send)
    monkeypatch.setattr(driver, "_native_item", lambda *args: ("Save", enabled))
    with pytest.raises(ScenarioIncomplete, match="已变化"):
        d.perform_step((dirty, 41006), save)
    current, enabled = dirty, False
    with pytest.raises(ScenarioIncomplete, match="不可用"):
        d.perform_step((dirty, 41006), save)
    enabled = True
    d.readonly = True
    with pytest.raises(ScenarioIncomplete):
        d.perform_step((dirty, 41006), save)
    assert sent == [] and not d.proof["commands"]
    d.readonly = False
    d.perform_step((dirty, 41006), save)
    assert sent == [41006] and d.config.close_window
    assert d.proof["commands"][0]["confirmed"] == first and not d.proof["views"][first]["modified"]


def test_cancel_and_monitor_change_prevent_launch(folder, tmp_path, monkeypatch):
    job = NotepadExperiment(folder, tmp_path, language="en", area=(1920, 0, 3840, 1080))
    job.stop()
    assert job.run()["status"] == "stopped" and not job.originals.exists()
    monkeypatch.setattr(checker, "editor_work_area", lambda: None)
    job = NotepadExperiment(folder, tmp_path, language="en", area=(1920, 0, 3840, 1080))
    data = job.run()
    assert data["status"] == "incomplete" and "副屏" in data["error"] and not data["sessions"]
    assert not (tmp_path / "runs").exists()
    assert (job.folder / "index.html").is_file()


def test_document_comparison_records_two_independent_reads(folder, tmp_path):
    job = NotepadExperiment(folder, tmp_path, language="en")
    calls = []

    def session(phase):
        calls.append(phase)
        if phase == "edit":
            assert read_documents(job.documents) == examples()
            for name, data in expected().items():
                (job.documents / name).write_bytes(data)
        else:
            assert read_documents(job.documents) == expected()
        return "已完成"

    job._session = session
    data = job.run()
    assert data["status"] == "passed" and calls == ["edit", "reopen"]
    assert totals(data)[2:] == (6, 0)
    assert read_documents(job.originals) == examples()
    assert data["checks"]["bytes"] == data["checks"]["unchanged"] == data["expected"]
    assert data == json.loads((job.folder / "results.json").read_text(encoding="utf-8"))
    raw = (job.folder / "index.html").read_bytes()
    assert b"\r\r\n" not in raw and "中文 😃" in raw.decode("utf-8")


@pytest.mark.parametrize("stage", ["bytes", "unchanged", "original"])
def test_wrong_file_or_changed_original_cannot_pass(folder, tmp_path, stage):
    job = NotepadExperiment(folder, tmp_path, language="en")
    calls = []

    def session(phase):
        calls.append(phase)
        if phase == "edit":
            for name, data in expected().items():
                (job.documents / name).write_bytes(data)
        if (phase == "reopen") == (stage == "unchanged"):
            path = (job.originals if stage == "original" else job.documents) / FILES[2]
            path.write_bytes(b"!" + path.read_bytes()[1:])
        return "已完成"

    job._session = session
    result = job.run()
    assert result["status"] == "mismatch" and "第 1 字节" in result["error"]
    assert len(calls) == (2 if stage == "unchanged" else 1)
    assert totals(result)[3] == 0
    if stage != "original":
        assert verdict(result, stage, FILES[2]) == "不同"
    if stage != "unchanged":
        assert verdict(result, "unchanged", FILES[0]) == "—"


@pytest.mark.parametrize(("error", "status"), [
    (FileDifference, "mismatch"), (EditorCrash, "crashed"), (RuntimeError, "incomplete")])
def test_failure_classification_and_html_escaping(error, status, folder, tmp_path):
    job = NotepadExperiment(folder, tmp_path, language="en")

    def fail(phase):
        raise error("<test>&")

    job._session = fail
    data = job.run()
    assert data["status"] == data["phases"]["edit"]["status"] == status
    assert data["phases"]["reopen"]["status"] == "waiting"
    html = (job.folder / "index.html").read_text(encoding="utf-8")
    assert "<test>" not in html and "&lt;test&gt;&amp;" in html
