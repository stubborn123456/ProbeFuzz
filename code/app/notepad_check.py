"""Run a three-tab edit session followed by independent file checks and a read-only session."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.gui_campaign import GuiCampaign, GuiConfig
from app.gui_scenarios import CHECK_OPS, load_scenario
from app.models import TargetSpec
from app.notepad_driver import NotepadDriver
from app.notepad_files import (FILES, PHASES, PLAN, FileDifference, arguments, compare, entry_path, examples,
                               expected, read_documents, summary)
from app.report_library import read_record, verify_run
from app.storage import RunStorage
from app.windowing import fixed_secondary_area

CODE = Path(__file__).resolve().parents[1]


def editor_work_area():
    return fixed_secondary_area(physical=False)


class EditorCrash(RuntimeError):
    """A crash was captured by the normal desktop campaign."""


def load_case(phase):
    if phase not in PLAN:
        raise ValueError("未知的编辑器用例。")
    case = load_scenario(CODE / "scenarios" / f"notepad-{phase}.json")
    if (len(case.steps), sum(step.op in CHECK_OPS for step in case.steps)) != PLAN[phase]:
        raise ValueError("内置的 Notepad++ 用例步数或断言数与验证计划不符。")
    return case


class NotepadExperiment:
    def __init__(self, directory, data_root, *, language="zh-cn", area=None, demo=False, on_stage=None, on_step=None):
        self.directory = Path(directory).resolve()
        self.data_root = Path(data_root).resolve()
        self.language = language
        self.area = area
        self.demo = demo
        self.on_stage = on_stage or (lambda phase, status, detail: None)
        self.on_step = on_step or (lambda phase, number, info: None)
        self._stop = threading.Event()
        self._campaign = None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.folder = self.data_root / "notepad" / f"notepad-{stamp}-{uuid4().hex[:8]}"
        self.originals = self.folder / "原件"
        self.documents = self.folder / "课程 文档"
        self.data = {
            "id": self.folder.name, "directory": str(self.directory), "language": language, "demo": demo,
            "status": "waiting", "error": "", "sessions": {}, "checks": {},
            "input": summary(examples()), "expected": summary(expected()),
            "phases": {key: {"status": "waiting", "detail": ""} for key, _ in PHASES},
        }

    def stop(self):
        self._stop.set()
        current = self._campaign
        if current:
            current.stop()

    def _cancelled(self):
        if self._stop.is_set():
            raise InterruptedError("用户已停止验证。")

    def _notify(self, phase, status, detail):
        self.data["phases"][phase].update(status=status, detail=detail)
        self.on_stage(phase, status, detail)

    def _session(self, phase):
        readonly = phase == "reopen"
        case = load_case(phase)
        executable = entry_path(self.directory, self.language)
        args = arguments(self.folder / ("profile-" + phase), self.documents, self.language, readonly, self.area)
        compare(expected() if readonly else examples(), read_documents(self.documents))
        if self.area is not None and self.area != editor_work_area():
            raise RuntimeError("副屏工作区发生变化，已取消启动。")
        target = TargetSpec(self.directory, executable, "exe", "gui", args)
        config = GuiConfig(max_steps=len(case.steps), close_window=True,
                           secondary_window_class="Notepad++" if self.area else "")
        store = RunStorage(self.data_root / "runs")
        evidence = self.data["sessions"][phase] = {"run_id": store.run_id, "total_steps": len(case.steps)}

        def driver(pid):
            return NotepadDriver(pid, self.documents, self.language, readonly, config, self._stop, evidence)

        def event(row):
            if row["kind"] == "scenario_step_ended":
                self.on_step(phase, row["step"], row)
                if self.demo and row["status"] in ("passed", "performed"):
                    self._stop.wait(.45)

        job = GuiCampaign(target, config, store, driver_factory=driver, scenario=case, on_event=event)
        self._campaign = job
        try:
            self._cancelled()
            job.run()
        finally:
            self._campaign = None
        report = json.loads((store.run_dir / "summary.json").read_text(encoding="utf-8"))
        evidence.update({key: report[key] for key in ("pid", "scenario_status", "checks_total", "checks_passed",
                                                       "completed_steps", "duration_ms", "findings", "error")})
        events = [json.loads(row) for row in (store.run_dir / "gui_events.jsonl").read_text(encoding="utf-8").splitlines()]
        evidence["closed"] = any(e["kind"] == "window_closed" and e.get("pid") == report["pid"]
                                 and e.get("return_code") == 0 for e in events)
        evidence["secondary_rect"] = next((e["rect"] for e in events if e["kind"] == "secondary_window"), None)
        self._cancelled()
        if report["findings"]:
            raise EditorCrash("检测到编辑器异常退出，请查看独立问题记录。")
        if report["scenario_status"] == "assertion_failed":
            raise FileDifference(report["error"])
        if report["scenario_status"] != "passed":
            raise RuntimeError(report["error"] or "图形用例未完成。")
        verify_run(read_record(store.run_dir))
        if not evidence["closed"] or self.area and not evidence["secondary_rect"]:
            raise RuntimeError("缺少正常关闭或副屏位置记录。")
        if set(evidence["views"]) != set(FILES) or any(view["readonly"] != readonly or view["modified"]
                                                      for view in evidence["views"].values()):
            raise RuntimeError("未核对三个标签页的读写状态。")
        return f'{report["completed_steps"]} 步完成，{report["checks_passed"]} 条断言通过，正常关闭'

    def _check_files(self, phase):
        actual = read_documents(self.documents)
        self.data["checks"][phase] = summary(actual)
        compare(expected(), actual)
        compare(examples(), read_documents(self.originals))
        if phase == "unchanged":
            if self.data["checks"]["bytes"] != self.data["checks"]["unchanged"]:
                raise FileDifference("只读重开前后文件发生变化。")
            return "三份文件保持一致，三份原件未改动"
        return "正文、编码、BOM 与换行格式逐字节一致"

    def run(self):
        from app.notepad_report import write_report
        start = time.monotonic()
        self.folder.mkdir(parents=True, exist_ok=False)
        self.data.update(started_at=datetime.now(timezone.utc).isoformat(), status="running")
        phase = "edit"
        try:
            self._cancelled()
            entry_path(self.directory, self.language)
            for folder in (self.originals, self.documents):
                folder.mkdir()
                for name, data in examples().items():
                    (folder / name).write_bytes(data)
            for phase, title in PHASES:
                self._cancelled()
                self._notify(phase, "running", title)
                result = self._session(phase) if phase in PLAN else self._check_files(phase)
                self._cancelled()
                self._notify(phase, "passed", result)
            self.data["status"] = "passed"
        except Exception as exc:
            status = ("stopped" if self._stop.is_set() else "crashed" if isinstance(exc, EditorCrash)
                      else "mismatch" if isinstance(exc, FileDifference) else "incomplete")
            self.data.update(status=status, error=str(exc))
            self._notify(phase, status, str(exc))
        self.data["duration_ms"] = round((time.monotonic() - start) * 1000)
        (self.folder / "results.json").write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        write_report(self.folder, self.data)
        return self.data
