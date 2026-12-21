"""7-Zip workflow regressions. No installed archiver or desktop is needed here."""
import json
import subprocess
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app import archive_check as ac, archive_driver as nav
from app.archive_report import write_report
from app.gui_campaign import UiaDriver
from app.gui_scenarios import (CHECK_OPS, GuiStep, ScenarioAssertionFailed, ScenarioIncomplete,
                               ScenarioInterrupted, check_reading, load_scenario, wait_for_control)
from app.scenario_editor import make_step, save_case
from app.windowing import secondary_bounds

CASE = ac.CODE / "scenarios" / "7zip-browse.json"
TARGET = {"control_type": "ListItem", "parent_id": "1001", "name": "资料"}


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "压缩工具 便携版"
    path.mkdir()
    for name in ("7z.exe", "7z.dll", "7zFM.exe"):
        (path / name).touch()
    return path


def test_required_files_depend_on_mode(tmp_path, folder):
    assert ac.check_directory(folder) == folder
    (folder / "7zFM.exe").unlink()
    assert ac.check_directory(folder, False) == folder
    with pytest.raises(ValueError, match="7zFM.exe"):
        ac.check_directory(folder)
    (folder / "7z.dll").unlink()
    with pytest.raises(ValueError, match="7z.dll"):
        ac.check_directory(folder, False)
    with pytest.raises(ValueError, match="7z.exe"):
        ac.check_directory(tmp_path)


def test_course_zip_and_structure_round_trip(tmp_path):
    files = ac.course_files()
    assert len(files) == 6 and files["资料/empty.txt"] == b""
    assert files["资料/pattern.bin"] == bytes(range(256)) * 16
    assert files["资料/课程报告.pdf"].startswith(b"%PDF-")
    archive = tmp_path / "互读 样本.zip"
    ac.write_zip(archive, files)
    assert ac.read_zip(archive, files) == files
    with pytest.raises(FileExistsError):
        ac.write_zip(archive, files)
    out = tmp_path / "课程 副本"
    with zipfile.ZipFile(archive) as package:
        package.extractall(out)
    assert ac.read_tree(out) == files
    (out / "空目录").mkdir()
    with pytest.raises(ac.Mismatch, match="结构"):
        ac.read_tree(out)


def test_listing_compares_directories_and_preserves_duplicate_counts():
    names = ac.listing_names("Path = 资料\r\nSize = 0\r\nPath = 资料\\实验记录.txt\r\nPath = a b.csv\r\n")
    expected = {"a b.csv", "资料/实验记录.txt"}
    ac.verify_listing(names, expected)
    for wrong in (names * 2, names[1:], names[:-1], names + ["资料/额外文件"]):
        with pytest.raises(ac.Mismatch, match="清单"):
            ac.verify_listing(wrong, expected)


def test_missing_extra_and_changed_have_distinct_reasons():
    with pytest.raises(ac.Mismatch, match="缺少 a，多出 c，内容不同 b"):
        ac.verify_files({"a": b"1", "b": b"2"}, {"b": b"3", "c": b"4"})


def imitation(job, *, change=False):
    """Use ZIP for both simulated formats to exercise orchestration, never execute a fixture."""
    def command(stage, cwd, op, *args):
        calls.append((stage, op))
        if op == "a":
            ac.write_zip(args[1], ac.read_tree(cwd))
        if op == "l":
            with zipfile.ZipFile(args[-1]) as arc:
                return "\n".join("Path = " + name for name in arc.namelist())
        if op == "x":
            target = Path(args[1][2:])
            with zipfile.ZipFile(args[0]) as arc:
                arc.extractall(target)
            if change:
                path = target / "成绩表.csv"
                path.write_bytes(path.read_bytes().replace(b"A,82", b"A,83"))
        return ""
    calls = []
    job._command = command
    return calls


def test_file_run_preserves_originals_and_records_all_comparisons(tmp_path, folder):
    progress = []
    job = ac.ArchiveExperiment(folder, tmp_path, with_gui=False, on_update=lambda *row: progress.append(row))
    calls = imitation(job)
    data = job.run()
    assert data["status"] == "passed" and len(calls) == 11
    assert [op for _, op in calls] == list("altxltxaltx")
    assert [stage for stage, status, _ in progress if status == "passed"] == ["zip", "py_read", "py_write", "seven"]
    assert data["stages"]["browse"]["status"] == "skipped" and not (tmp_path / "runs").exists()
    assert ac.read_tree(job.source) == ac.course_files() and len(data["checks"]) == 4
    assert all(items == data["files"] for items in data["checks"].values())
    assert json.loads((job.folder / "results.json").read_text(encoding="utf-8")) == data
    html = (job.folder / "index.html").read_text(encoding="utf-8")
    assert "24 / 24" in html and "4 / 4" in html and "未启用" in html
    assert "summary.html" not in html
    with pytest.raises(FileExistsError):
        job.run()


def test_same_size_content_change_stops_before_next_phase(tmp_path, folder):
    job = ac.ArchiveExperiment(folder, tmp_path, with_gui=False)
    calls = imitation(job, change=True)
    data = job.run()
    assert data["status"] == "mismatch" and "成绩表.csv" in data["error"]
    assert len(calls) == 4 and set(data["checks"]) == {"zip"}
    expected, actual = data["files"]["成绩表.csv"], data["checks"]["zip"]["成绩表.csv"]
    assert expected["bytes"] == actual["bytes"] and expected["sha256"] != actual["sha256"]
    assert data["stages"]["py_read"]["status"] == "waiting"
    assert ac.read_tree(job.source) == ac.course_files()


@pytest.mark.parametrize("code,status,reason", [
    (2, "incomplete", "返回 2"), (-1073741819, "crashed", "0xC0000005"), (0xC0000094, "crashed", "0xC0000094"),
])
def test_return_codes_and_report_escaping(tmp_path, folder, monkeypatch, code, status, reason):
    job = ac.ArchiveExperiment(folder, tmp_path, with_gui=False)
    proc = Mock(pid=7, returncode=code)
    proc.communicate.return_value = (b"", b"<b>example & error</b>")
    launch = Mock(return_value=proc)
    monkeypatch.setattr(ac.subprocess, "Popen", launch)
    data = job.run()
    assert data["status"] == status and reason in data["error"]
    assert data["commands"][0]["return_code"] == code
    assert launch.call_args.args[0][0] == str(folder / "7z.exe") and not launch.call_args.kwargs["shell"]
    html = (job.folder / "index.html").read_text(encoding="utf-8")
    assert "<b>example & error</b>" not in html
    if code == 2:
        assert "&lt;b&gt;example &amp; error&lt;/b&gt;" in html


def test_timeout_is_not_a_crash(tmp_path, folder, monkeypatch):
    job = ac.ArchiveExperiment(folder, tmp_path, with_gui=False)
    proc = Mock(pid=7, returncode=1)
    proc.communicate.side_effect = [subprocess.TimeoutExpired("7z", .15), (b"", b"")]
    monkeypatch.setattr(ac.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(ac, "time", SimpleNamespace(monotonic=Mock(side_effect=[0, 1, 32, 32, 32])))
    result = job.run()
    assert result["status"] == "incomplete" and result["commands"][0]["reason"] == "30 秒超时"
    proc.kill.assert_called_once_with()


def test_cancel_before_start_and_disconnect_before_gui(tmp_path, folder, monkeypatch):
    launch = Mock(side_effect=AssertionError)
    monkeypatch.setattr(ac.subprocess, "Popen", launch)
    job = ac.ArchiveExperiment(folder, tmp_path)
    job.stop()
    data = job.run()
    assert data["status"] == "stopped" and data["commands"] == []
    job = ac.ArchiveExperiment(folder, tmp_path, area=(-1080, 0, 0, 780))
    imitation(job)
    monkeypatch.setattr(ac, "secondary_work_area", lambda: None)
    data = job.run()
    assert data["status"] == "incomplete" and "副屏" in data["error"]
    assert data["stages"]["browse"]["status"] == "incomplete" and "gui_run" not in data
    launch.assert_not_called()


def test_negative_coordinates_and_undersized_monitors():
    x, y, width, height = secondary_bounds((-1920, -80, 0, 970))
    assert -1920 < x < x + width < 0 and -80 < y < y + height < 970
    for bad in (None, (1920, 0, 2300, 895), (0, 0, 1280, 400)):
        with pytest.raises(ValueError):
            secondary_bounds(bad)


def test_browse_case_and_editor_round_trip(tmp_path):
    case = load_scenario(CASE)
    assert len(case.steps) == 14 and sum(step.op in CHECK_OPS for step in case.steps) == 6
    assert case.steps[4] == make_step("assert_selected", TARGET, 5, "已选中")
    assert load_scenario(save_case(case, tmp_path)) == case
    with pytest.raises(ValueError, match="未选中"):
        make_step("assert_selected", TARGET, 1, "yes")
    with pytest.raises(ValueError, match="列表项"):
        make_step("assert_selected", dict(TARGET, control_type="Edit"), 1, "已选中")


def test_selection_reading_checks_identity_visibility_and_pattern():
    driver = object.__new__(UiaDriver)
    driver.pid = 17
    info = SimpleNamespace(process_id=17, control_type="ListItem", element=SimpleNamespace(CurrentIsPassword=False))
    control = SimpleNamespace(element_info=info, is_visible=lambda: True,
                              iface_selection_item=SimpleNamespace(CurrentIsSelected=False))
    assert driver.read_selection(control) == "未选中"
    control.iface_selection_item.CurrentIsSelected = True
    assert driver.read_selection(control) == "已选中"
    info.process_id += 1
    assert driver.read_selection(control) is None
    info.process_id -= 1
    info.element.CurrentIsPassword = True
    assert driver.read_selection(control) is None
    info.element.CurrentIsPassword = False
    control.is_visible = lambda: False
    assert driver.read_selection(control) is None
    control.is_visible = lambda: True
    del control.iface_selection_item
    assert driver.read_selection(control) is None


def test_selected_checks_are_not_label_checks():
    label = dict(TARGET, text="已选中")

    def read(value, n=1):
        return wait_for_control(lambda: (True, [(label, value)] * n), TARGET, 0, threading.Event(), lambda: None,
                                text="已选中", selection_reader=lambda c: c)
    info, _ = read("已选中")
    assert check_reading("assert_selected", info) == "已选中" and "selection" not in label
    with pytest.raises(ScenarioAssertionFailed, match="选中状态") as exc:
        read("未选中")
    assert exc.value.observed == "未选中"
    with pytest.raises(ScenarioIncomplete, match="无法读取"):
        read(None)
    with pytest.raises(ScenarioIncomplete, match="匹配控件"):
        read("已选中", 2)


def _list_rows(path, names, selected):
    return [({**TARGET, "window_name": str(path) + "/", "name": name},
             "已选中" if name in selected else "未选中") for name in sorted(names)]


def test_navigation_requires_exact_location_contents_and_unique_selection(tmp_path):
    driver = object.__new__(nav.ArchiveDriver)
    driver._stop = threading.Event()
    driver.archive = tmp_path / "课程资料.7z"
    driver.read_selection = lambda control: control
    rows = _list_rows(driver.archive, nav.ROOT_ITEMS, ["资料"])
    driver.scan_controls = lambda: (True, rows)
    assert driver._location() == "root"
    rows += [rows[0]]
    assert driver._location() is None
    rows = _list_rows(driver.archive, nav.ROOT_ITEMS, ["资料", "成绩表.csv"])
    assert driver._location() is None
    rows = _list_rows(tmp_path / "另一个.7z", nav.ROOT_ITEMS, ["资料"])
    assert driver._location() is None
    rows = _list_rows(driver.archive / "资料", nav.INSIDE_ITEMS, [])
    assert driver._location() == "inside"
    driver._stop.set()
    with pytest.raises(ScenarioInterrupted):
        driver._location()


@pytest.mark.parametrize("direct", [True, False])
def test_navigation_verifies_outcome_and_limits_menu_use(direct, monkeypatch):
    driver = object.__new__(nav.ArchiveDriver)
    driver.pid, driver.evidence = 17, {}
    driver._location = lambda: "root"
    driver._checked_window = Mock(return_value=25)
    driver._wait_inside = Mock(side_effect=[direct, True])
    operation = Mock()
    monkeypatch.setattr(UiaDriver, "perform_step", operation)
    menu = Mock()
    monkeypatch.setattr(nav, "_file_open", menu)
    item = SimpleNamespace(element_info=SimpleNamespace(name="资料"))
    step = GuiStep("invoke", TARGET)
    driver.perform_step(item, step)
    operation.assert_called_once_with(item, step)
    assert driver.evidence["method"] == ("uia" if direct else "menu")
    if direct:
        menu.assert_not_called()
    else:
        menu.assert_called_once_with(25, 17, driver._checked_window)
    driver._location = lambda: None
    with pytest.raises(ScenarioIncomplete):
        driver.perform_step(item, step)
    assert operation.call_count == 1 and menu.call_count == int(not direct)


def test_menu_label_requires_unique_match():
    assert nav._menu_index(["新建", "打开(&O)\tEnter", "打开方式"], {"打开(&O)"}) == 1
    for labels in (["另一个"], ["打开", "打开\tEnter"]):
        with pytest.raises(ScenarioIncomplete):
            nav._menu_index(labels, {"打开"})


def test_correlate_status_only_when_all_expected_items_readable(tmp_path):
    rows = _list_rows(tmp_path / "资料", nav.INSIDE_ITEMS, ["实验记录.txt"])
    status = {"name": "选定 0 / 4 个项目", "control_type": "Text", "parent_id": "1004"}
    rows.append((status, None))
    result = nav.selection_observation(rows, str)
    assert result == {"selected": ["实验记录.txt"], "status_bar": status["name"], "different": True}
    status["name"] = "选定 1 / 4 个项目"
    assert not nav.selection_observation(rows, str)["different"]
    assert nav.selection_observation(rows[:-1], str) is None
    assert nav.selection_observation(rows, lambda c: None) is None
    assert nav.selection_observation(rows[1:], str) is None


def test_report_discloses_status_and_method_without_counting_crash(tmp_path, folder):
    job = ac.ArchiveExperiment(folder, tmp_path)
    job.stop()
    data = job.run()
    data["stages"]["browse"].update(method="menu", observation={
        "selected": ["实验记录.txt"], "status_bar": "选定 0 / 4 个项目", "different": True,
    })
    write_report(job.folder, data)
    html = (job.folder / "index.html").read_text(encoding="utf-8")
    assert "文件 → 打开" in html and "列表选中 1 项" in html and "0 / 4" in html
    assert "兼容性观察" in html and "已停止" in html
