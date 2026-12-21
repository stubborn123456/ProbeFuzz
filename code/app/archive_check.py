"""Round-trip course files through a user-selected copy of 7-Zip and Python's ZIP reader."""
from __future__ import annotations

import hashlib
import json
import subprocess
import threading
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.archive_driver import ArchiveDriver
from app.classifier import CRASH_CODES
from app.discovery import validate_entry
from app.gui_campaign import GuiCampaign, GuiConfig
from app.gui_scenarios import load_scenario
from app.models import TargetSpec
from app.report_library import read_record, verify_run
from app.storage import RunStorage
from app.windowing import secondary_work_area

CODE = Path(__file__).resolve().parents[1]
STAGES = (
    ("zip", "7-Zip 创建并还原 ZIP", "创建、列出、测试、解压"),
    ("py_read", "Python 读取 ZIP", "独立核对 7-Zip 生成的 ZIP"),
    ("py_write", "7-Zip 读取 Python ZIP", "列出、测试、解压并比对"),
    ("seven", "7-Zip 创建并还原 7z", "创建、列出、测试、解压"),
    ("browse", "文件管理器", "浏览子目录并切换选中项"),
)
RESULT = {"waiting": "待验证", "running": "验证中", "passed": "通过", "stopped": "已停止",
          "mismatch": "结果不符", "incomplete": "未完成", "crashed": "目标崩溃", "skipped": "未启用"}


class Mismatch(ValueError):
    """A measured functional result differs from the course fixture."""


class ProcessCrash(RuntimeError):
    """A fresh target exited with a recognized Windows crash code."""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_directory(folder: Path, with_gui=True):
    folder = folder.resolve()
    required = ["7z.exe", "7z.dll"] + (["7zFM.exe"] if with_gui else [])
    for name in required:
        path = folder / name
        if not path.is_file() or path.is_symlink() or not validate_entry(folder, path):
            raise ValueError(f"所选目录缺少可用的 {name}，请选择 7-Zip 的程序目录。")
    return folder


def course_files():
    return {
        "课程 Readme.txt": "ProbeFuzz 7-Zip 功能验证\nOnly course samples.\n".encode(),
        "成绩表.csv": b"Student,Score\nA,82\nB,48\n",
        "资料/实验记录.txt": "目录层级与简体中文文件名\n".encode(),
        "资料/empty.txt": b"",
        "资料/pattern.bin": bytes(range(256)) * 16,
        "资料/课程报告.pdf": (CODE.parent / "output/pdf/ProbeFuzz-Desktop-Study.pdf").read_bytes(),
    }


def file_manifest(files):
    return {name: {"bytes": len(data), "sha256": digest(data)} for name, data in sorted(files.items())}


def verify_files(expected, actual):
    missing = sorted(expected.keys() - actual.keys())
    extra = sorted(actual.keys() - expected.keys())
    changed = sorted(k for k in expected.keys() & actual.keys() if expected[k] != actual[k])
    if missing or extra or changed:
        parts = [name + " " + "、".join(items) for name, items in
                 (("缺少", missing), ("多出", extra), ("内容不同", changed)) if items]
        raise Mismatch("，".join(parts))


def read_tree(folder):
    if not folder.is_dir() or folder.is_symlink():
        raise Mismatch("未生成预期的输出目录。")
    files, directories = {}, set()
    for path in folder.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise Mismatch("测试输出中出现非预期链接。")
        key = path.relative_to(folder).as_posix()
        if path.is_dir():
            directories.add(key)
        elif path.is_file():
            files[key] = path.read_bytes()
    if directories != {"资料"}:
        raise Mismatch("输出目录结构与样本不一致。")
    return files


def listing_names(output):
    # -slt -ba emits one Path field per entry, without the archive header.
    return [line[7:].replace("\\", "/").rstrip("/") for line in output.splitlines() if line.startswith("Path = ")]


def verify_listing(names, expected):
    if Counter(names) != Counter(["资料", *expected]):
        raise Mismatch("压缩包条目与预期的目录和文件清单不一致。")


def read_zip(archive, expected):
    with zipfile.ZipFile(archive) as package:
        entries = package.infolist()
        verify_listing([item.filename.rstrip("/") for item in entries], expected)
        if {item.filename for item in entries if item.is_dir()} != {"资料/"}:
            raise Mismatch("ZIP 中的目录条目与预期不一致。")
        return {item.filename: package.read(item) for item in entries if not item.is_dir()}


def write_zip(archive, files):
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr("资料/", b"")
        for path, data in files.items():
            package.writestr(path, data)


class ArchiveExperiment:
    """Own one fresh data directory. Only archives created in that directory are consumed."""

    def __init__(self, directory, data_root, *, with_gui=True, area=None, on_update=None):
        self.directory = Path(directory).resolve()
        self.data_root = Path(data_root).resolve()
        self.with_gui = with_gui
        self.area = area
        self.on_update = on_update or (lambda stage, status, detail: None)
        self._stop = threading.Event()
        self._campaign = None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.folder = self.data_root / "archives" / f"archive-{stamp}-{uuid4().hex[:8]}"
        self.source = self.folder / "样本 数据"
        self.zip_path = self.folder / "课程资料 Test.zip"
        self.seven_path = self.folder / "课程资料 Test.7z"
        self.python_path = self.folder / "Python 互读.zip"
        self.data = {
            "directory": str(self.directory), "id": self.folder.name, "status": "waiting",
            "with_gui": with_gui, "error": "", "commands": [], "files": {}, "checks": {},
            "stages": {k: {"status": "waiting", "detail": note} for k, _, note in STAGES},
        }
        if not with_gui:
            self.data["stages"]["browse"].update(status="skipped", detail="只执行后台文件验证")

    def stop(self):
        self._stop.set()
        job = self._campaign
        if job is not None:
            job.stop()

    def _cancelled(self):
        if self._stop.is_set():
            raise InterruptedError("用户已停止测试。")

    def _notify(self, stage, status, detail):
        self.data["stages"][stage].update(status=status, detail=detail)
        self.on_update(stage, status, detail)

    def _command(self, stage, cwd, *args):
        self._cancelled()
        command = [str(self.directory / "7z.exe"), *map(str, args), "-sccUTF-8", "-bd"]
        started = time.monotonic()
        task = subprocess.Popen(command, cwd=cwd, shell=False, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        reason = ""
        try:
            while True:
                try:
                    output, error = task.communicate(timeout=.15)
                    break
                except subprocess.TimeoutExpired:
                    if self._stop.is_set() or time.monotonic() - started >= 30:
                        reason = "已停止" if self._stop.is_set() else "30 秒超时"
                        task.kill()
                        output, error = task.communicate()
                        break
        finally:
            if task.poll() is None:
                task.kill()
                task.communicate()
        log = {"stage": stage, "args": command[1:], "cwd": str(cwd), "pid": task.pid, "return_code": task.returncode,
               "duration_ms": round((time.monotonic() - started) * 1000), "reason": reason,
               "stdout": output.decode("utf-8", "replace"), "stderr": error.decode("utf-8", "replace")}
        self.data["commands"].append(log)
        self._cancelled()
        if reason:
            raise TimeoutError(f"7z {args[0]} {reason}")
        if task.returncode & 0xffffffff in CRASH_CODES:
            raise ProcessCrash(f"7z {args[0]} 异常退出，退出码 0x{task.returncode & 0xffffffff:08X}")
        if task.returncode:
            raise RuntimeError(f"7z {args[0]} 返回 {task.returncode}。{log['stderr'][:160]}")
        return log["stdout"]

    def _compare(self, stage, files):
        self.data["checks"][stage] = file_manifest(files)
        verify_files(self.files, files)
        return f"{len(files)} 个文件逐字节一致，目录结构一致"

    def _extract(self, stage, archive):
        listing = self._command(stage, self.folder, "l", "-slt", "-ba", archive)
        members = listing_names(listing)
        self.data["stages"][stage]["listing"] = members
        verify_listing(members, self.files)
        self._command(stage, self.folder, "t", archive)
        dest = self.folder / ("还原 " + stage)
        dest.mkdir(exist_ok=False)
        self._command(stage, self.folder, "x", archive, "-o" + str(dest))
        return self._compare(stage, read_tree(dest))

    def _phase(self, key):
        if key in ("zip", "seven"):
            path = self.zip_path if key == "zip" else self.seven_path
            self._command(key, self.source, "a", "-t" + path.suffix[1:], path, "*")
            self.data["stages"][key]["archive_bytes"] = path.stat().st_size
            return self._extract(key, path)
        if key == "py_read":
            return self._compare(key, read_zip(self.zip_path, self.files))
        if key == "py_write":
            write_zip(self.python_path, self.files)
            self.data["stages"][key]["archive_bytes"] = self.python_path.stat().st_size
            return self._extract(key, self.python_path)
        return self._browse()

    def _browse(self):
        if self.area is not None and secondary_work_area() != self.area:
            raise RuntimeError("副屏工作区已变化，已取消窗口验证。")
        case = load_scenario(CODE / "scenarios" / "7zip-browse.json")
        target = TargetSpec(self.directory, self.directory / "7zFM.exe", "exe", "gui", [str(self.seven_path)])
        config = GuiConfig(max_steps=len(case.steps), close_window=True,
                           secondary_window_class="7-Zip::FM" if self.area else "")
        store = RunStorage(self.data_root / "runs")
        self.data["gui_run"] = store.run_id

        def progress(done, total):
            self.on_update("browse", "running", f"文件管理器已完成 {done} / {total} 步")

        def driver(pid):
            return ArchiveDriver(pid, self.seven_path, self._stop, self.data["stages"]["browse"])

        self._campaign = GuiCampaign(target, config, store, scenario=case, on_progress=progress,
                                     driver_factory=driver)
        self._cancelled()
        self._campaign.run()
        self._campaign = None
        info = json.loads((store.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.data["gui"] = {k: info.get(k) for k in ("pid", "findings", "completed_steps", "total_steps",
                                                      "checks_passed", "checks_total", "scenario_status", "error")}
        self._cancelled()
        if info.get("findings"):
            raise ProcessCrash("文件管理器异常退出，请查看平台的独立问题记录。")
        if info.get("scenario_status") == "assertion_failed":
            raise Mismatch(info["error"])
        if info.get("scenario_status") != "passed":
            raise RuntimeError(info.get("error") or "文件管理器用例未完成。")
        verify_run(read_record(store.run_dir))
        events = (store.run_dir / "gui_events.jsonl").read_text(encoding="utf-8").splitlines()
        if not any(e["kind"] == "window_closed" and e["pid"] == info["pid"] and e["return_code"] == 0
                   for e in map(json.loads, events)):
            raise RuntimeError("界面步骤已通过，未确认文件管理器正常关闭。")
        return f'{info["completed_steps"]} 步完成，{info["checks_passed"]} 项断言通过，正常关闭'

    def run(self):
        from app.archive_report import write_report
        started = time.monotonic()
        self.folder.mkdir(parents=True, exist_ok=False)
        self.data["started_at"] = datetime.now(timezone.utc).isoformat()
        self.data["status"] = "running"
        current = "zip"
        try:
            self._cancelled()
            check_directory(self.directory, self.with_gui)
            self.files = course_files()
            self.data["files"] = file_manifest(self.files)
            for name, data in self.files.items():
                path = self.source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            for key, _, note in STAGES:
                if key == "browse" and not self.with_gui:
                    continue
                current = key
                self._cancelled()
                self._notify(key, "running", note)
                detail = self._phase(key)
                self._cancelled()
                self._notify(key, "passed", detail)
            verify_files(self.files, read_tree(self.source))
            self.data["status"] = "passed"
        except Exception as exc:
            status = ("stopped" if self._stop.is_set() else "mismatch" if isinstance(exc, Mismatch)
                      else "crashed" if isinstance(exc, ProcessCrash) else "incomplete")
            self.data.update(status=status, error=str(exc))
            self._notify(current, status, str(exc))
        self.data["duration_ms"] = round((time.monotonic() - started) * 1000)
        (self.folder / "results.json").write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        write_report(self.folder, self.data)
        return self.data
