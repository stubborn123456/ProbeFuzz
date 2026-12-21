"""Exercise the real Tk controls with the bundled offline target in temporary run directories."""
import gc
import json
import shutil
import sys
import time
import weakref
from pathlib import Path

import pytest

from app import ui
from app.presentation import REPLAY_LABELS
from app.ui_layout import STUDENT_EXAMPLES

pytestmark = [pytest.mark.desktop, pytest.mark.skipif(sys.platform != "win32", reason="Windows workspace")]


@pytest.fixture(scope="module")
def desktop():
    # Tk owns one interpreter/event loop for the lifetime of the application.
    window = ui.ProbeFuzzApp()
    window.geometry("980x655")
    if ui.secondary_work_area():
        # Keep only this unattended test window out of the foreground and task switcher.
        # The normal editor still accepts keyboard input and appears on the taskbar.
        import win32con
        import win32gui
        window.update_idletasks()
        root = win32gui.GetAncestor(window.winfo_id(), win32con.GA_ROOT)
        style = win32gui.GetWindowLong(root, win32con.GWL_EXSTYLE)
        style = (style | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOOLWINDOW) & ~win32con.WS_EX_APPWINDOW
        win32gui.SetWindowLong(root, win32con.GWL_EXSTYLE, style)
    window.update()
    yield window
    window.destroy()
    gc.collect()


@pytest.fixture
def app(desktop, tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda *a, **kw: True)
    errors = []
    for dialog in ("showerror", "showwarning"):
        monkeypatch.setattr(ui.messagebox, dialog, lambda *a, **kw: errors.append(str(a)))
    w = desktop
    w._reset_config()
    w.report_callback_exception = lambda kind, value, tb: errors.append(str(value))
    w.update()
    try:
        yield w
    finally:
        if w._reports is not None:
            w._reports.leave()
        if w._editor is not None:
            if w._editor.job:
                w._editor.stop()
                wait_for(w, lambda: w._editor.job is None)
            w._leave_editor()
        if w._busy:
            w._stop()
            wait_for(w, lambda: not w._busy)
        if w._notepad is not None:
            w._notepad.leave()
            w._notepad.destroy()
            w._notepad = None
        if w._archive is not None:
            w._archive.leave()
            w._archive.destroy()
            w._archive = None
        if w._comparison is not None:
            w._comparison.leave()
            w._comparison.destroy()
            w._comparison = None
        assert not errors


def wait_for(w, predicate, timeout=65):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, (w._state, w._notice_text)
        w.update()
        time.sleep(0.025)
    w.update()


def test_cross_framework_reports(app, tmp_path, student_project, monkeypatch):
    """The same directory picker and campaign run Win32 and WPF from relocated folders."""
    from collections import Counter

    from app.gui_campaign import GuiCampaign
    from app.gui_scenarios import load_scenario
    from app.presentation import SCENARIO_LABELS
    from app.report_library import catalog, verify_run

    root = tmp_path / "程序 测试"
    code = root / "code"
    shutil.copytree(ui.CODE / "scenarios", code / "scenarios")
    demo = root / "demo_target"
    demo.mkdir()
    for file in ("gradebook.py", "gradebook_fixed.py"):
        shutil.copy2(ui.CODE.parent / "demo_target" / file, demo / file)
    student = root / "StudentManager" / "bin" / "StudentManager.exe"
    student.parent.mkdir(parents=True)
    shutil.copy2(student_project / "StudentManager" / "bin" / student.name, student)
    monkeypatch.setattr(ui, "CODE", code)
    original, fixed = demo / "gradebook.py", demo / "gradebook_fixed.py"
    targets = [(original, "gradebook.json", "passed"),
               (original, "verify-gradebook-assertion.json", "assertion_failed"),
               (original, "verify-gradebook-missing.json", "incomplete"),
               (original, "gradebook-comparison.json", "crashed"),
               (fixed, "gradebook-comparison.json", "passed"),
               (student, "editor-student.json", "passed"),
               (student, "verify-student-assertion.json", "assertion_failed"),
               (student, "verify-student-missing.json", "incomplete")]
    for i, row in enumerate((1, 2, 6, 7)):
        entry, name, _ = targets[row]
        app._validation_menu.invoke(i)
        app.update()
        assert app._selected()[0] == entry and app._scenario_path.name == name
        assert app._fixed_var.get() == ("--demo" if entry == student else "")
        assert not ui.RUNS_ROOT.exists()

    for i, (entry, name, expected) in enumerate(targets):
        monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: str(entry.parent))
        app._browse_dir()
        app.update()
        assert app._selected() is None and not app._fixed_var.get() and app._scenario is None
        app._entry_combo.current(next(j for j, item in enumerate(app._candidates) if item[0] == entry))
        app._entry_combo.event_generate("<<ComboboxSelected>>")
        app.update()
        if entry == student:
            app._fixed_var.set("--demo")
        path = code / "scenarios" / name
        monkeypatch.setattr(ui.filedialog, "askopenfilename", lambda **kw: str(path))
        app._case_button.invoke()
        assert app._scenario == load_scenario(path)
        if i in (0, 5):
            app._btn_inspect.invoke()
            wait_for(app, lambda: not app._busy, timeout=120)
            assert app._summary["run_type"] == "inspect" and app._summary["controls_count"] > 0
            assert app._summary["actions"] == 0
        app._btn_start.invoke()
        assert app._busy and app._reports_button.instate(["disabled"])
        wait_for(app, lambda: not app._busy, timeout=150)
        data = app._summary
        assert type(app._campaign) is GuiCampaign and data["pid"] == app._campaign.pid
        assert data["scenario_status"] == expected, data.get("error")
        assert data["run_type"] == "case" and data["entry"] == entry.name
        assert data["findings"] == len(app._tree.get_children()) == int(expected == "crashed")
        assert data["completed_steps"] == app._steps_done
        assert app._stats["result"]["text"] == SCENARIO_LABELS[expected]
        if expected in ("assertion_failed", "incomplete"):
            assert data["current_step"] == (8 if entry == student else 4)
            failed = data["step_results"][data["current_step"] - 1]
            assert failed["status"] == expected
            if expected == "assertion_failed":
                assert failed["actual"] == ("13" if entry == student else "Count: 1 | Average: 82.0")
            else:
                assert failed["actual"] is None
            assert app._state_label["text"] == "未通过"
            assert all(s["status"] == "not_run" for s in data["step_results"][data["current_step"]:])
        if expected == "crashed":
            app._btn_replay.invoke()
            wait_for(app, lambda: not app._busy)
            assert app._stats["replay"]["text"] == "已重放复现"
            assert app._summary["replay_runs"]["finding-001"]["pid"]
        report = (app._storage.run_dir / "summary.html").read_text(encoding="utf-8")
        assert SCENARIO_LABELS[expected] in report and str(data["pid"]) in report
        assert 'id="step-1"' in report and 'href="summary.json"' in report

    records, skipped = catalog(ui.RUNS_ROOT)
    assert skipped == 0 and Counter(r.kind for r in records) == {"case": 8, "replay": 1, "inspect": 2}
    assert sum(r.data["findings"] for r in records if r.kind == "case") == 1
    for item in records:
        if item.kind == "case":
            verify_run(item)
    context = (app._selected(), app._scenario, app._storage)
    app._reports_button.invoke()
    app.update()
    panel = app._reports
    assert panel.winfo_ismapped() and not app._home.winfo_ismapped()
    assert [m["text"] for m in panel.metrics.values()] == ["8", "3", "2", "2", "1"]
    assert panel.tree.bbox(panel.tree.get_children()[-1])
    panel.kind.set("独立重放")
    app.update()
    assert len(panel.filtered) == 1 and panel.export_btn.instate(["disabled"])
    panel.kind.set("正式用例")
    panel.query.set("studentmanager")
    panel.result.set("断言失败")
    app.update()
    assert len(panel.filtered) == 1 and "99" in panel.detail["text"] and "13" in panel.detail["text"]
    opened = []
    monkeypatch.setattr(app, "_open_path", opened.append)
    panel.report_btn.invoke()
    panel.folder_btn.invoke()
    assert opened[0] == opened[1] / "summary.html" and opened[0].is_file()
    panel.result.set("全部结论")
    panel.query.set("")
    panel.select_btn.invoke()
    app.update()
    assert len(panel._selected()) == 8 and panel.report_btn.instate(["disabled"])
    panel.export_btn.invoke()
    app.update()
    assert panel.latest is not None, panel.notice["text"]
    panel.preview_btn.invoke()
    result = panel.latest.read_text(encoding="utf-8")
    assert opened[-1] == panel.latest and "3 个程序入口的 8 次图形测试" in result
    assert result.count("已重放复现") == 1
    for token in ("StudentManager", "gradebook", "陆明远", "S1013", "ResultCount", str(tmp_path), "run-", "href="):
        assert token not in result
    panel.back_btn.invoke()
    app.update()
    assert context == (app._selected(), app._scenario, app._storage)
    app._reports_button.invoke()
    app.update()
    assert app._reports.latest == panel.latest


def test_report_center_empty_and_damaged_history(app):
    damaged = ui.RUNS_ROOT / "run-incomplete"
    damaged.mkdir(parents=True)
    (damaged / "summary.json").write_text("{", encoding="utf-8")
    app._reports_button.invoke()
    app.update()
    panel = app._reports
    filters = [weakref.ref(var) for var in (panel.kind, panel.result, panel.query)]
    assert panel.skipped == 1 and panel.empty.winfo_ismapped()
    assert all(button.instate(["disabled"]) for button in
               (panel.export_btn, panel.report_btn, panel.select_btn, panel.folder_btn, panel.preview_btn))
    panel.refresh_btn.invoke()
    panel.back_btn.invoke()
    app.update()
    assert app._reports is None and app._home.winfo_ismapped()
    assert all(ref() is None for ref in filters)
    assert (damaged / "summary.json").read_text(encoding="utf-8") == "{"


def test_closing_editor_releases_its_tk_variables_on_the_ui_thread(app):
    app._load_demo(False)
    app._open_editor()
    app.update()
    editor = app._editor
    fields = [weakref.ref(var) for var in (editor.case_name, editor.query, editor.timeout,
                                          editor.value, *editor.flags.values())]
    editor.back_btn.invoke()
    app.update()
    assert app._editor is None and app._home.winfo_ismapped()
    assert all(ref() is None for ref in fields)


def test_gradebook_comparison_workspace(app, monkeypatch, tmp_path):
    from app.gradebook_comparison import EARLY, EXPECTED, NORMAL, FIXED, ORIGINAL

    previous = tmp_path / "comparisons" / "compare-20240101-000000" / "index.html"
    previous.parent.mkdir(parents=True)
    previous.write_text("earlier", encoding="utf-8")
    prompts, links = [], []
    monkeypatch.setattr(app, "_open_path", links.append)
    for index, (entry, count) in enumerate(((ORIGINAL, 22), (FIXED, 22), (FIXED, 14))):
        app._version_menu.invoke(index)
        app.update()
        assert app._selected() == (ui.CODE.parent / "demo_target" / entry, "python")
        assert len(app._scenario.steps) == count
        if index == 0:
            common = app._scenario
        if index == 1:
            assert app._scenario == common
    saved = (app._selected(), app._scenario, app._scenario_path)
    app._compare_button.invoke()
    app.update()
    panel = app._comparison
    assert panel.winfo_ismapped() and not app._home.winfo_ismapped()
    assert panel.points.bbox("22") and panel.back_btn.instate(["!disabled"])
    panel.report_btn.invoke()
    assert links.pop() == previous and "最近" in panel.report_btn["text"]
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda *a, **kw: False)
    panel.run_btn.invoke()
    assert panel.job is None and not ui.RUNS_ROOT.exists()
    assert list(panel.root.iterdir()) == [previous.parent]

    def approve(title, message, **kw):
        prompts.append(message)
        return True

    monkeypatch.setattr(ui.messagebox, "askyesno", approve)
    panel.run_btn.invoke()
    assert panel.running and app._busy and panel.back_btn.instate(["disabled"])
    panel.start()
    panel.leave()
    app._open_editor()
    assert panel.winfo_ismapped() and app._editor is None and panel.report_btn.instate(["disabled"])
    wait_for(app, lambda: not panel.running, timeout=200)
    assert len(prompts) == 1 and ORIGINAL in prompts[0] and FIXED in prompts[0]
    job = panel.job
    assert job.status == "verified", (job.message, job.records)
    assert all(r.matched and r.same_case and r.pid for r in job.records)
    original, replay, fixed, normal_a, normal_b = job.records
    assert original.status == replay.status == "crashed"
    assert original.last_action == replay.last_action == 10
    assert original.checks == replay.checks == EARLY and replay.replay == "Reproduced"
    assert original.exit_code == replay.exit_code == 1
    assert original.fingerprint == replay.fingerprint and "ZeroDivisionError" in original.fingerprint
    assert fixed.checks == EXPECTED and normal_a.checks == normal_b.checks == NORMAL
    assert panel.points.set("10", "original") == "ZeroDivisionError"
    assert panel.points.set("11", "original") == "—"
    assert panel.points.set("11", "fixed") == "No grades to average"
    assert panel.points.set("22", "fixed") == "Average: 65.0"
    assert "通过" in panel.metrics["result"][0]["text"]
    assert "同指纹" in panel.phase["replay"]["text"]

    def read(path):
        return json.loads((job.directory / path).read_text(encoding="utf-8"))

    assert read("comparison.json")["status"] == "verified"
    assert read(original.run_id + "/campaign.json")["scenario"] == read(fixed.run_id + "/campaign.json")["scenario"]
    finding = job.directory / original.run_id / "findings" / "finding-001"
    assert "ZeroDivisionError: division by zero" in (finding / "first_stderr.txt").read_text(encoding="utf-8")
    assert read(finding / "replay_result.json")["status"] == "Reproduced"
    evidence = read(finding / "gui_evidence.json")
    assert evidence["pid"] == original.pid and evidence["last_action_step"] == 10
    assert evidence["scenario_step"] == original.current_step
    assert any(c["name"] == "No grades match" for c in evidence["snapshot"]["controls"])
    html = (job.directory / "index.html").read_text(encoding="utf-8")
    assert original.fingerprint in html and "Average: 65.0" in html
    for button in (panel.report_btn, panel.trace_btn, panel.folder_btn, *panel.links.values()):
        assert button.instate(["!disabled"])
        button.invoke()
    assert links == [job.directory / "index.html", finding / "report.html", job.directory,
                     *(job.directory / r.run_id / "summary.html" for r in job.records)]
    assert all(p.exists() for p in links)
    assert previous.read_text(encoding="utf-8") == "earlier"
    panel.back_btn.invoke()
    app.update()
    assert app._home.winfo_ismapped() and not app._busy and not ui.RUNS_ROOT.exists()
    assert saved == (app._selected(), app._scenario, app._scenario_path)
    app._compare_button.invoke()
    assert app._comparison.job is job


def test_gradebook_comparison_stop_in_replay(app):
    app._compare_button.invoke()
    panel = app._comparison
    panel.run_btn.invoke()
    wait_for(app, lambda: panel.rows["replay"].status == "running" or not panel.running)
    assert panel.running
    panel.stop_btn.invoke()
    assert panel.stop_btn.instate(["disabled"])
    wait_for(app, lambda: not app._busy)
    assert panel.job.status == "stopped"
    assert panel.rows["original"].matched and panel.rows["replay"].status == "stopped"
    assert all(r.status == "skipped" and not r.pid for r in panel.job.records[2:])
    assert panel.report_btn.instate(["!disabled"]) and panel.run_btn.instate(["!disabled"])
    assert "停止" in panel.metrics["result"][0]["text"]
    assert "通过" not in panel.metrics["result"][0]["text"]
    assert not ui.RUNS_ROOT.exists()


def test_workspace_and_advanced_follow_same_monitor(app):
    import win32api

    def display(window):
        handle = win32api.MonitorFromWindow(window.winfo_id(), 2)
        return win32api.GetMonitorInfo(handle)

    workspace = display(app)
    if ui.secondary_work_area():
        import win32con
        import win32gui
        root = win32gui.GetAncestor(app.winfo_id(), win32con.GA_ROOT)
        assert not workspace["Flags"] & 1
        assert win32gui.GetWindowLong(root, win32con.GWL_EXSTYLE) & win32con.WS_EX_NOACTIVATE
    app._advanced()
    app.update()
    dialog, = [child for child in app.winfo_children() if isinstance(child, ui.tk.Toplevel)]
    try:
        assert display(dialog)["Device"] == workspace["Device"]
    finally:
        dialog.destroy()


def test_destroying_external_panels_releases_tk_fields_on_main_thread(app, monkeypatch):
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: "")
    for opener, attr, names in (
        (app._open_notepad, "_notepad", ("directory", "language", "demo")),
        (app._open_archive, "_archive", ("directory", "mode")),
    ):
        opener()
        app.update()
        panel = getattr(app, attr)
        fields = [weakref.ref(getattr(panel, name)) for name in names]
        panel.back_btn.invoke()
        assert all(ref() is not None for ref in fields)  # The page can still be reused.
        panel.destroy()
        setattr(app, attr, None)
        assert all(ref() is None for ref in fields)


def test_notepad_panel_validates_language_and_keeps_workspace(app, monkeypatch, tmp_path):
    app._load_demo(False)
    before = app._selected(), app._scenario
    menu = app._sample_menu
    index = next(i for i in range(menu.index("end") + 1)
                 if menu.type(i) == "command" and "Notepad++" in menu.entrycget(i, "label"))
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: "")
    menu.invoke(index)
    app.update()
    panel = app._notepad
    assert panel.winfo_ismapped() and not panel.directory.get()
    panel.run_btn.invoke()
    assert "请先选择" in panel.notice["text"]
    folder = tmp_path / "编辑器 工具"
    folder.mkdir()
    (folder / "notepad++.exe").touch()
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: str(folder))
    prompts = []
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda title, message, **kw: prompts.append(message))
    panel.choose_btn.invoke()
    panel.run_btn.invoke()
    assert not prompts and "简体中文" in panel.notice["text"]
    panel.languages.winfo_children()[1].invoke()
    panel.demo_btn.invoke()
    panel.run_btn.invoke()
    assert panel.demo.get() and panel.language.get() == "en"
    assert len(prompts) == 1 and "English" in prompts[0] and "独立配置" in prompts[0]
    assert not app._busy and panel.job is None and panel.report_btn.instate(["disabled"])
    assert not (tmp_path / "notepad").exists() and not ui.RUNS_ROOT.exists()
    panel.back_btn.invoke()
    app.update()
    assert app._home.winfo_ismapped() and (app._selected(), app._scenario) == before


def test_notepad_panel_file_comparison_focus_and_report(app, monkeypatch, tmp_path):
    from app.notepad_check import NotepadExperiment
    from app.notepad_files import FILES, expected

    folder = tmp_path / "编辑器"
    folder.mkdir()
    (folder / "notepad++.exe").touch()
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: str(folder))

    def different(job, phase):
        assert phase == "edit"
        for name, data in expected().items():
            (job.documents / name).write_bytes(data[:-1] if name == FILES[1] else data)
        return "编辑完成"

    monkeypatch.setattr(NotepadExperiment, "_session", different)
    app._open_notepad()
    panel = app._notepad
    panel.language.set("en")
    assert panel.preview[0][1]["text"].count("\n") == 2 and "\r" not in panel.preview[0][1]["text"]
    assert "预期结果" in panel.preview[1][0]["text"]
    panel.run_btn.invoke()
    assert app._busy and panel.stop_btn.instate(["!disabled"]) and panel.back_btn.instate(["disabled"])
    wait_for(app, lambda: not app._busy)
    assert panel.metrics["result"]["text"] == "结果不符" and panel.metrics["files"]["text"] == "2 / 6"
    assert panel.files.selection() == (FILES[1],) and panel.subtitle["text"] == FILES[1]
    assert "无法按预期解码" in panel.preview[1][1]["text"]
    assert panel.latest.is_file() and panel.report_btn.instate(["!disabled"])
    opened = []
    monkeypatch.setattr(app, "_open_path", opened.append)
    panel.report_btn.invoke()
    panel.folder_btn.invoke()
    assert opened == [panel.latest, panel.job.folder]


def test_archive_panel_preserves_workspace_and_requires_confirmation(app, monkeypatch, tmp_path):
    app._load_demo(False)
    before = app._selected(), app._scenario
    menu = app._sample_menu
    item = next(i for i in range(menu.index("end") + 1)
                if menu.type(i) == "command" and "7-Zip" in menu.entrycget(i, "label"))
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: "")
    menu.invoke(item)
    app.update()
    panel = app._archive
    assert panel.winfo_ismapped() and not panel.directory.get()
    panel.run_btn.invoke()
    assert "请先选择" in panel.notice["text"]
    folder = tmp_path / "工具 7-Zip"
    folder.mkdir()
    for name in ("7z.exe", "7z.dll"):
        (folder / name).touch()
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: str(folder))
    prompts = []
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda title, message, **kw: prompts.append(message))
    panel.choose_btn.invoke()
    panel.run_btn.invoke()
    assert not prompts and "7zFM.exe" in panel.notice["text"]
    panel.mode.set("files")
    panel.run_btn.invoke()
    (folder / "7zFM.exe").touch()
    panel.mode.set("full")
    panel.run_btn.invoke()
    assert len(prompts) == 2 and "不启动文件管理器" in prompts[0] and "启动 7zFM.exe" in prompts[1]
    assert not (tmp_path / "archives").exists() and not ui.RUNS_ROOT.exists()
    assert not app._busy and panel.job is None and panel.report_btn.instate(["disabled"])
    panel.back_btn.invoke()
    app.update()
    assert app._home.winfo_ismapped() and (app._selected(), app._scenario) == before


def test_archive_editor_selection_is_kept_in_a_new_case(app, tmp_path):
    entry = tmp_path / "7zFM.exe"
    entry.touch()
    original = ui.CODE / "scenarios" / "7zip-browse.json"
    app._load_example(entry, "exe", original)
    app._edit_button.invoke()
    app.update()
    editor = app._editor
    editor.folder = tmp_path / "saved"
    editor.mark_step(2)
    editor.edit_selected()
    app.update()
    assert editor.value.get() == "已选中" and editor.value_entry.winfo_ismapped()
    assert not editor.current_btn.winfo_ismapped()
    editor.value.set("未选中")
    editor.commit_btn.invoke()
    editor.use_btn.invoke()
    app.update()
    assert app._scenario_path.parent == editor.folder
    assert app._scenario.steps[2].op == "assert_selected" and app._scenario.steps[2].text == "未选中"
    assert ui.load_scenario(original).steps[2].text == "已选中"
    assert not ui.RUNS_ROOT.exists()


def test_reader_example_is_explicit_and_does_not_write_before_confirmation(app, monkeypatch, tmp_path):
    folder = tmp_path / "阅读器 便携版"
    folder.mkdir()
    entry = folder / "SumatraPDF-3.6.1-64.exe"
    entry.touch()
    menu = app._sample_menu
    item = next(i for i in range(menu.index("end") + 1)
                if menu.type(i) == "command" and "SumatraPDF" in menu.entrycget(i, "label"))
    app._load_demo(False)
    original = app._selected()
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: "")
    menu.invoke(item)
    assert app._selected() == original
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: str(folder))
    menu.invoke(item)
    app.update()
    session = app._reader
    assert app._selected() == (entry, "exe")
    assert len(app._scenario.steps) == 12 and app._fixed_var.get() == session.command_line
    prompts = []
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda title, message, **kw: prompts.append(message))
    app._btn_inspect.invoke()
    app._btn_start.invoke()
    assert len(prompts) == 2 and all(str(session.document) in message for message in prompts)
    assert not session.folder.exists() and not ui.RUNS_ROOT.exists() and not app._busy
    app._load_demo(False)
    assert app._reader is None and app._fixed_var.get() == ""


def test_reader_editor_preserves_pane_and_value_assertions(app, monkeypatch, tmp_path):
    (tmp_path / "SumatraPDF.exe").touch()
    monkeypatch.setattr(ui.filedialog, "askdirectory", lambda **kw: str(tmp_path))
    app._load_sumatra()
    original = app._scenario_path
    app._edit_button.invoke()
    app.update()
    editor = app._editor
    editor.folder = tmp_path / "my-cases"
    editor.mark_step(7)
    editor.edit_selected()
    app.update()
    assert editor.flags["class_name"].get() and editor.value.get() == "缩放: 100%"
    assert editor.boxes["class_name"].winfo_ismapped()
    editor.mark_step(3)
    editor.edit_selected()
    app.update()
    assert not editor.boxes["class_name"].winfo_ismapped()
    assert editor.value.get() == "2" and not editor.current_btn.winfo_ismapped()
    editor.value.set("1")
    editor.commit_btn.invoke()
    editor.use_btn.invoke()
    app.update()
    assert app._scenario_path.parent == editor.folder and app._reader is not None
    assert app._scenario.steps[3].op == "assert_value" and app._scenario.steps[3].text == "1"
    assert ui.load_scenario(original).steps[3].text == "2"
    assert not ui.RUNS_ROOT.exists()


def test_configuration_is_explicit_and_target_bound(app, monkeypatch):
    assert app._btn_start.instate(["disabled"]) and app._btn_inspect.instate(["disabled"])
    app._dir_var.set(str(ui.CODE.parent / "demo_target"))
    app._scan()
    assert app._entry_combo.current() == -1
    app._entry_combo.current(0)
    assert app._btn_start.instate(["disabled"]) and app._btn_inspect.instate(["!disabled"])
    app._load_demo(False)
    app.update()
    assert len(app._steps.get_children()) == 14 and app._btn_start.instate(["!disabled"])
    assert app._limit_entry.instate(["readonly"])
    # The last active row must fit even in a small window.
    for step in range(1, 15):
        app._step_status(step, "已执行", "ok")
        app.update_idletasks()
        _, y, _, height = app._steps.bbox(str(step))
        assert y + height <= app._steps.winfo_height()
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda *a, **kw: False)
    app._btn_start.invoke()
    assert app._storage is None and not ui.RUNS_ROOT.exists()
    app._entry_combo.current(1)
    assert app._scenario is None and app._btn_start.instate(["disabled"])
    app._policy.set("allow")
    assert app._btn_start.instate(["disabled"])
    app._allowed_var.set("Test")
    assert app._btn_start.instate(["!disabled"])
    app._policy.set("observe")
    assert not app._allowed_var.get() and app._btn_start.instate(["!disabled"])
    app._load_demo(True)
    app._mode_var.set("stdin")
    assert app._scenario is None and app._max_cases_var.get() == 200
    app._mode_var.set("gui")
    assert app._policy.get() == "case" and app._btn_start.instate(["disabled"])
    app._dir_var.set("")
    assert app._selected() is None and app._btn_inspect.instate(["disabled"])


def test_desktop_crash_replay_and_report_links_agree(app, monkeypatch):
    app._load_demo(True)
    app._btn_start.invoke()
    assert app._busy and app._entry_combo.instate(["disabled"])
    assert app._sample_button.instate(["disabled"])
    wait_for(app, lambda: not app._busy)
    assert app._summary["scenario_status"] == "crashed", app._notice_text
    assert app._stats["result"].cget("text") == "目标崩溃"
    assert app._tab.get() == "bugs" and app._btn_replay.instate(["!disabled"])
    assert "ZeroDivisionError" in app._trace.get("1.0", "end")
    folder = app._storage.run_dir
    issue = folder / "findings" / "finding-001"
    opened = []
    monkeypatch.setattr(ui.os, "startfile", lambda path: opened.append(Path(path)))
    app._btn_summary.invoke()
    app._btn_detail.invoke()
    app._btn_open_dir.invoke()
    assert opened == [folder / "summary.html", issue / "report.html", folder]
    app._btn_replay.invoke()
    assert app._replaying and app._btn_start.instate(["disabled"])
    wait_for(app, lambda: not app._busy)
    assert app._entry_combo.instate(["readonly", "!disabled"])
    assert app._stats["replay"].cget("text") == REPLAY_LABELS["Reproduced"], app._notice_text
    assert app._tree.set("finding-001", "replay") == REPLAY_LABELS["Reproduced"]
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    assert summary["replays"] == {"finding-001": "Reproduced"}
    assert summary["scenario_status"] == "crashed" and summary["findings"] == 1
    for path in opened[:2]:
        page = path.read_text(encoding="utf-8")
        assert "已重放复现" in page and "待重放验证" not in page
        assert "replay_result.json" in page and "重放运行报告" in page
    from app.report_library import read_record, verify_run
    record = read_record(folder)
    assert verify_run(record)[1] == "Reproduced"
    info = summary["replay_runs"]["finding-001"]
    replay = folder.parent / info["run_id"]
    replay_page = (replay / "summary.html").read_text(encoding="utf-8")
    assert folder.name in replay_page and "返回原始运行" in replay_page
    assert info["fingerprint"] in (issue / "report.html").read_text(encoding="utf-8")
    # Editing the replay's copy must not cause a false positive in a later handout.
    from app.report_brief import export_brief
    replay_summary = replay / "summary.json"
    before = json.loads(replay_summary.read_text(encoding="utf-8"))
    exports = replay.parent.parent / "exports"
    for key, value in (("termination", "cleanup"), ("exit_kind", "timeout"), ("scenario_status", "passed"),
                       ("current_step", 1), ("last_action_step", 2)):
        assert before[key] != value
        replay_summary.write_text(json.dumps({**before, key: value}), encoding="utf-8")
        with pytest.raises(ValueError, match="证据核对未通过"):
            export_brief([record], exports)
        assert not exports.exists()
    replay_summary.write_text(json.dumps(before), encoding="utf-8")
    log = replay / "gui_events.jsonl"
    unchanged = log.read_bytes()
    events = [json.loads(line) for line in unchanged.splitlines()]
    action = next(e for e in events if e["kind"] == "scenario_action_started")
    action["control"]["automation_id"] = "another-control"
    log.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
    with pytest.raises(ValueError, match="操作的控件"):
        verify_run(record)
    log.write_bytes(unchanged)
    assert verify_run(record)[1] == "Reproduced"
    result_path = issue / "replay_result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    result["replay_info"]["fingerprint"] = "different"
    result_path.write_text(json.dumps(result), encoding="utf-8")
    with pytest.raises(ValueError, match="重放进程信息不符"):
        verify_run(record)


def test_inspection_preserves_case_and_stop_preserves_records(app, monkeypatch):
    app._load_demo(False)
    app._btn_inspect.invoke()
    wait_for(app, lambda: not app._busy)
    assert app._summary["inspect_only"] and app._summary["actions"] == 0
    assert app._tab.get() == "controls" and app._controls.get_children()
    inspection = app._storage.run_dir
    assert (inspection / "gui_controls.json").is_file()
    assert app._scenario is not None and app._btn_start.instate(["!disabled"])
    app._policy.set("observe")
    app._btn_start.invoke()
    wait_for(app, lambda: app._state == "running")
    app._btn_stop.invoke()
    wait_for(app, lambda: not app._busy)
    assert app._summary["status"] == "stopped" and app._summary["findings"] == 0
    assert app._summary["actions"] == 0
    assert (app._storage.run_dir / "summary.html").is_file()
    assert app._btn_start.instate(["!disabled"])
    opened = []
    monkeypatch.setattr(ui.os, "startfile", lambda path: opened.append(Path(path)))
    app._btn_snapshot.invoke()
    app._btn_open_dir.invoke()
    assert inspection != app._storage.run_dir and opened == [inspection, app._storage.run_dir]
    app._dir_var.set("")
    assert app._btn_snapshot.instate(["disabled"]) and not app._controls.get_children()


@pytest.mark.parametrize("missing", [False, True])
def test_desktop_step_failure_is_not_a_crash(app, tmp_path, missing):
    app._load_demo(False)
    case = json.loads((ui.CODE / "scenarios" / "gradebook.json").read_text(encoding="utf-8"))
    case["steps"] = case["steps"][:4]
    last = case["steps"][-1]
    last["timeout"] = 0.4
    if missing:
        last["target"]["automation_id"] = "99999"
    else:
        last["text"] = "Wrong expected text"
    file = tmp_path / "negative.json"
    file.write_text(json.dumps(case), encoding="utf-8")
    app._load_case(file)
    app._btn_start.invoke()
    wait_for(app, lambda: not app._busy)
    expect = "流程未完成" if missing else "断言失败"
    assert app._stats["result"].cget("text") == expect, app._notice_text
    assert "第 4 步" in app._notice_text and app._steps_done == 3
    assert app._steps.set("4", "status") == ("未完成" if missing else "断言失败")
    assert not app._tree.get_children() and app._summary["findings"] == 0
    assert expect in (app._storage.run_dir / "summary.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("mode", ["stdin", "argv"])
def test_console_controls_launch_and_save_results(app, tmp_path, mode):
    app._mode_var.set(mode)
    app._dir_var.set(str(tmp_path))
    entry = tmp_path / "sample.py"
    entry.write_text("import sys\nprint(sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read())\n",
                     encoding="utf-8")
    app._scan()
    app._entry_combo.current(0)
    app._max_cases_var.set(3)
    app._btn_start.invoke()
    assert app._busy and app._tab.get() == "log"
    wait_for(app, lambda: not app._busy)
    assert app._summary["status"] == "finished" and app._summary["total_cases"] == 3
    assert app._summary["total_findings"] == 0 and app._steps_done == 3
    assert app._stats["result"].cget("text") == "未发现异常"
    assert (app._storage.run_dir / "summary.html").is_file()


@pytest.mark.parametrize("index,key", [(i, item[0]) for i, item in enumerate(STUDENT_EXAMPLES)])
def test_student_menu_runs_real_window_and_checks_business_results(app, student_project, monkeypatch, index, key):
    monkeypatch.setattr(ui, "CODE", student_project / "code")
    if index == 0:
        app._tiles[2].event_generate("<Button-1>")
        app.update()
        assert app._scenario_var.get() == "student-enroll.json" and app._fixed_var.get() == "--demo"
        assert app._btn_start.instate(["!disabled"]) and not ui.RUNS_ROOT.exists()
        app._reset_config()
    app._student_menu.invoke(index)
    app.update()
    folder = student_project / "StudentManager" / "bin"
    assert app._selected() == (folder / "StudentManager.exe", "exe")
    assert app._scenario_var.get() == f"student-{key}.json" and app._fixed_var.get() == "--demo"
    assert not app._busy and not ui.RUNS_ROOT.exists()
    count = len(app._scenario.steps)
    assert len(app._steps.get_children()) == count
    app._btn_start.invoke()
    assert app._busy
    wait_for(app, lambda: not app._busy, timeout=200)
    summary = app._summary
    assert summary["scenario_status"] == "passed", summary
    assert summary["completed_steps"] == count and summary["findings"] == 0
    assert app._stats["result"].cget("text") == "用例通过"
    assert app._steps.set(str(count), "status") == "通过"
    assert not app._tree.get_children()
    directory = app._storage.run_dir
    assert "用例通过" in (directory / "summary.html").read_text(encoding="utf-8")
    events = [json.loads(line) for line in (directory / "gui_events.jsonl").read_text(
        encoding="utf-8").splitlines()]
    expansions = sum(step.op == "expand" for step in app._scenario.steps)
    assert sum(event["kind"] == "combo_expanded" for event in events) == expansions
    assert sum(event["kind"] == "option_ready" for event in events) == expansions
    app._mode_var.set("stdin")
    assert not app._fixed_var.get() and app._scenario is None


def choose_control(app, ident="", name="", parent=""):
    e = app._editor
    e.query.set(ident or name)
    app.update()
    choices = [iid for iid in e.controls.get_children()
               if all(not wanted or e.current_source.controls[int(iid)][field] == wanted
                      for field, wanted in (("automation_id", ident), ("name", name), ("parent_id", parent)))]
    assert len(choices) == 1, (ident, name, choices)
    e.controls.selection_set(choices[0])
    app.update()
    assert e._control is e.current_source.controls[int(choices[0])], e._notice


def choose_operation(app, op):
    e = app._editor
    e.operation.current(e._operations.index(op))
    e.operation.event_generate("<<ComboboxSelected>>")
    app.update()


def commit_step(app, op, text=None):
    e = app._editor
    choose_operation(app, op)
    if text is not None:
        e.value.set(text)
    count = len(e.timeline.steps)
    assert e.commit_btn.instate(["!disabled"]), e.problem
    e.commit_btn.invoke()
    app.update()
    assert len(e.timeline.steps) == count + 1, e._notice
    assert e.timeline.steps[-1].op == op and e.selected_step() == count


def run_trial(app, *, home=False, success=True):
    e = app._editor
    (e.capture_btn if home else e.trial_btn).invoke()
    assert e.job is not None, e._notice
    assert e.back_btn.instate(["disabled"]) and e.use_btn.instate(["disabled"])
    assert e.stop_btn.instate(["!disabled"])
    wait_for(app, lambda: e.job is None, 140)
    assert e.report.is_file()
    summary = json.loads((e.report.parent / "summary.json").read_text(encoding="utf-8"))
    if success:
        assert summary["status"] == "finished" and e.current_source.directory == e.report.parent, summary
        assert e.current_source.controls
        assert len(e.current_source.prefix) == summary.get("completed_steps", 0)
    else:
        assert summary["status"] == "failed" and not (e.report.parent / "gui_controls.json").exists()
    return summary


def test_editor_preserves_drafts_and_example_files(app, tmp_path, monkeypatch):
    app._load_demo(False)
    original = app._scenario_path
    saved = original.read_bytes()
    app._edit_button.invoke()
    app.update()
    e = app._editor
    assert not app._home.winfo_ismapped()
    assert e.use_btn.instate(["!disabled"]) and not e.pending and not e.dirty
    assert e.current_source is None
    e.mark_step(1)
    e.edit_selected()
    app.update()
    assert e._edit == 1 and e.value.get() == "82"
    e.value.set("81")
    assert e.pending and not e.dirty
    e.use_btn.invoke()
    assert "尚未提交" in e._notice and app._editor is e
    with monkeypatch.context() as m:
        m.setattr(ui.messagebox, "askyesno", lambda *a, **kw: False)
        e.new_btn.invoke()
        e.back_btn.invoke()
        assert app._editor is e and e.pending and e.value.get() == "81"
    e.commit_btn.invoke()
    assert not e.pending and e.dirty and e.timeline.steps[1].text == "81"
    monkeypatch.setattr(ui.filedialog, "asksaveasfilename", lambda **kw: str(original))
    e.save_btn.invoke()
    assert "示例" in e._notice and original.read_bytes() == saved
    e.folder = tmp_path / "personal"
    copy = e.folder / "我自己的用例.json"
    monkeypatch.setattr(ui.filedialog, "asksaveasfilename", lambda **kw: str(copy))
    e.save_btn.invoke()
    assert not e.dirty and ui.load_scenario(copy) == e.timeline.scenario(e.case_name.get())
    invalid = tmp_path / "无效用例.json"
    invalid.write_bytes(b"{}")
    monkeypatch.setattr(ui.filedialog, "askopenfilename", lambda **kw: str(invalid))
    e.open_btn.invoke()
    assert "无法打开" in e._notice and e.path == copy
    e.new_btn.invoke()
    assert not e.timeline.steps and e.use_btn.instate(["disabled"])
    monkeypatch.setattr(ui.filedialog, "askopenfilename", lambda **kw: str(copy))
    e.open_btn.invoke()
    e.preview_btn.invoke()
    assert str(e.code.cget("state")) == "disabled"
    assert e.code.get("1.0", "end-1c") == copy.read_text(encoding="utf-8")
    e.preview_btn.invoke()
    e.use_btn.invoke()
    app.update()
    assert app._editor is None and app._scenario_path == copy
    assert app._scenario.steps[1].text == "81" and original.read_bytes() == saved
    assert not ui.RUNS_ROOT.exists()


def test_editor_can_reorder_copy_and_undo_without_launching(app, monkeypatch):
    app._load_demo(False)
    app._edit_button.invoke()
    app.update()
    e = app._editor
    before = e.timeline.steps
    e.mark_step(1)
    app.update()
    e.action_buttons["up"].invoke()
    app.update()
    assert e.timeline.steps[:2] == before[:2][::-1] and e.selected_step() == 0
    assert e.action_buttons["up"].instate(["disabled"])
    e.action_buttons["down"].invoke()
    app.update()
    assert e.timeline.steps == before and not e.dirty
    e.action_buttons["copy"].invoke()
    app.update()
    assert len(e.timeline.steps) == len(before) + 1 and e.selected_step() == 2
    e.action_buttons["delete"].invoke()
    assert e.timeline.steps == before
    e.undo_btn.invoke()
    assert len(e.timeline.steps) == len(before) + 1
    e.redo_btn.invoke()
    assert e.timeline.steps == before
    prompts = []

    def decline(title, message, **kw):
        prompts.append((title, message))
        return False

    monkeypatch.setattr(ui.messagebox, "askyesno", decline)
    e.mark_step(2)
    e.trial_btn.invoke()
    e.capture_btn.invoke()
    assert "前 3 步" in prompts[0][1] and "不会自动点击" in prompts[1][1]
    assert not e.job and not ui.RUNS_ROOT.exists()


def test_editor_uses_real_home_row_and_keeps_snapshot_on_failure_or_stop(app, tmp_path):
    app._load_demo(False)
    app._clear_scenario()
    app._btn_inspect.invoke()
    wait_for(app, lambda: not app._busy)
    start = app._snapshots[0]
    row = next(i for i in app._controls.get_children() if app._controls.item(i, "values")[3] == "101")
    app._controls.selection_set(row)
    app.update()
    app._pick_button.invoke()
    app.update()
    e = app._editor
    e.folder = tmp_path / "personal"
    assert e._selector()["automation_id"] == "101"
    e.boxes["automation_id"].invoke()
    assert e.problem and e.commit_btn.instate(["disabled"])
    e.boxes["automation_id"].invoke()
    e.timeout.set("0")
    assert "等待时间" in e.problem
    e.timeout.set("5")
    commit_step(app, "set_text", "82")
    choose_control(app, "102")
    commit_step(app, "invoke")
    choose_control(app, "108")
    e.timeout.set("0.4")
    commit_step(app, "assert_text", "incorrect")
    failed = run_trial(app, success=False)
    assert failed["scenario_status"] == "assertion_failed" and failed["findings"] == 0
    assert e.current_source is start and "实际" in e._notice
    e.trial_btn.invoke()
    assert e.job is not None
    e.stop_btn.invoke()
    wait_for(app, lambda: e.job is None)
    assert "已停止" in e._notice and e.current_source is start
    e.mark_step(2)
    e.edit_selected()
    e.value.set("Count: 1 | Average: 82.0")
    e.timeout.set("5")
    e.commit_btn.invoke()
    app.update()
    e.mark_step(1)
    app.update()
    trial = run_trial(app)
    assert trial["completed_steps"] == 2 and trial["capture_after"]
    assert len(e.available) == 2 and e.current_source is not start
    e.mark_step(1)
    app.update()
    e.action_buttons["up"].invoke()
    assert e.available == [start]
    e.undo_btn.invoke()
    assert len(e.available) == 2
    e.mark_step(2)
    app.update()
    assert run_trial(app)["completed_steps"] == 3
    e.use_btn.invoke()
    assert app._scenario_path.is_file()
    app._fixed_var.set(app._fixed_var.get())
    assert app._snapshots
    app._fixed_var.set("--different")
    assert not app._snapshots and not app._controls.get_children()


def test_visual_authoring_from_empty_through_student_dialog(app, student_project, monkeypatch, tmp_path):
    monkeypatch.setattr(ui, "CODE", student_project / "code")
    app._load_student("enroll")
    app._clear_scenario()
    app._case_edit.invoke()
    app.update()
    e = app._editor
    e.folder = tmp_path / "mycases"
    assert not e.timeline.steps and app._fixed_var.get() == "--demo"
    e.case_name.set("新增学生与核对班级")
    assert run_trial(app, home=True)["actions"] == 0
    choose_control(app, "ModeLabel")
    assert e.value.get() == "演示模式"
    assert e.op_help.winfo_rooty() + e.op_help.winfo_height() <= e.commit_btn.winfo_rooty()
    commit_step(app, "assert_text")
    e.action_buttons["edit"].invoke()
    app.update()
    choose_control(app, "DetailName")
    assert e._edit == 0 and e.pending
    e.cancel_btn.invoke()
    assert e.timeline.steps[0].target["automation_id"] == "ModeLabel"
    choose_control(app, "NewStudent")
    commit_step(app, "invoke")
    assert run_trial(app)["completed_steps"] == 2
    choose_control(app, "StudentName")
    assert e._selector()["window_name"] == "新增学生"
    commit_step(app, "set_text", "陆明远")
    choose_control(app, "StudentGroup")
    commit_step(app, "expand")
    assert run_trial(app)["completed_steps"] == 4
    e.types.current(1)
    e.types.event_generate("<<ComboboxSelected>>")
    choose_control(app, name="软件二班", parent="StudentGroup")
    assert e._selector()["parent_id"] == "StudentGroup"
    commit_step(app, "select")
    choose_control(app, "StudentGroup")
    commit_step(app, "collapse")
    choose_control(app, "SaveStudent")
    commit_step(app, "invoke")
    assert run_trial(app)["completed_steps"] == 7
    for ident, expected in (("ResultCount", "13"), ("DetailName", "陆明远"), ("DetailMeta", "S1013  ·  软件二班")):
        choose_control(app, ident)
        choose_operation(app, "assert_text")
        e.value.set("待替换")
        e.current_btn.invoke()
        assert e.value.get() == expected
        commit_step(app, "assert_text")
    assert len(e.available) == 4
    e.use_btn.invoke()
    app.update()
    saved = app._scenario_path
    assert saved.parent == e.folder and saved.is_file()
    assert app._editor is None and not app._busy
    app._clear_scenario()
    monkeypatch.setattr(ui.filedialog, "askopenfilename", lambda **kw: str(saved))
    app._case_button.invoke()
    assert app._scenario == ui.load_scenario(saved)
    app._btn_start.invoke()
    assert app._busy
    wait_for(app, lambda: not app._busy, timeout=150)
    assert app._summary["scenario_status"] == "passed", app._summary
    assert (app._summary["completed_steps"], app._summary["actions"], app._summary["findings"]) == (10, 6, 0)
    assert not app._summary.get("capture_after")


def test_editor_menu_loads_authoring_example_and_keeps_changes_in_a_copy(app, student_project, monkeypatch, tmp_path):
    monkeypatch.setattr(ui, "CODE", student_project / "code")
    app._sample_menu.invoke("end")
    app.update()
    e = app._editor
    original = e.path
    data = original.read_bytes()
    assert original.name == "editor-student.json" and app._fixed_var.get() == "--demo"
    assert len(e.timeline.steps) == 10 and e.timeline.steps[0].text == "演示模式"
    assert e.timeline.steps[4].target["parent_id"] == "StudentGroup"
    e.folder = tmp_path / "personal"
    e.mark_step(2)
    e.edit_selected()
    e.value.set("唐晓月")
    e.commit_btn.invoke()
    e.use_btn.invoke()
    app.update()
    assert app._scenario.steps[2].text == "唐晓月" and app._scenario_path.parent == e.folder
    assert original.read_bytes() == data and not ui.RUNS_ROOT.exists()
    copy = app._scenario_path
    app._edit_button.invoke()
    app._editor.folder = copy.parent
    copy.write_bytes(b"external update")
    app._editor.use_btn.invoke()
    assert copy.read_bytes() == b"external update" and app._scenario_path != copy
    assert app._scenario.steps[2].text == "唐晓月"


def test_editor_scroll_wait_and_retarget_without_silent_draft_loss(app, tmp_path):
    app._load_demo(False)
    app._clear_scenario()
    first = dict(automation_id="A", name="记录", control_type="List", enabled=True,
                 window_name="名册", parent_id="", operations=["scroll"])
    other = dict(first, automation_id="B")
    app._snapshots[:] = [ui.Snapshot((), [first, other])]
    app._case_edit.invoke()
    app.update()
    e = app._editor
    e.folder = tmp_path / "cases"
    choose_control(app, "A")
    choose_operation(app, "scroll")
    e.direction_box.current(2)
    e.direction_box.event_generate("<<ComboboxSelected>>")
    e.commit_btn.invoke()
    assert e.timeline.steps[0].direction == "left"
    choose_control(app, "B")
    e.use_btn.invoke()
    assert app._editor is e and "尚未提交" in e._notice
    commit_step(app, "wait")
    e.mark_step(0)
    e.edit_selected()
    app.update()
    choose_control(app, "B")
    assert e.pending and e._edit == 0
    e.commit_btn.invoke()
    assert len(e.timeline.steps) == 2 and e.timeline.steps[0].direction == "left"
    assert e.timeline.steps[0].target["automation_id"] == "B"
    e.use_btn.invoke()
    assert not ui.RUNS_ROOT.exists()
