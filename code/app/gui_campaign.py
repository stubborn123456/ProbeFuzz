"""Process-scoped Windows GUI observation, scenarios and reporting."""
from __future__ import annotations

import hashlib
import json
import random
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from app.classifier import classify, compute_fingerprint, make_title, to_unsigned32_hex
from app.discovery import build_command, validate_entry
from app.executor import MAX_OUTPUT_BYTES, _read_stream
from app.gui_combo import expand_combo
from app.gui_results import summarize_execution
from app.gui_scenarios import (ACTION_OPS, CHECK_OPS, OP_LABELS, GuiScenario, ScenarioAssertionFailed, ScenarioIncomplete,
                               ScenarioInterrupted, parse_scenario, wait_for_control)
from app.models import CampaignConfig, ExecutionResult, Finding, TargetSpec
from app.reporter import generate_finding_report, generate_gui_report, save_replay_result
from app.storage import RunStorage
from app.windowing import gui_startup_info, secondary_startup_info, show_on_secondary
from app.windows_crash_events import read_application_error


# An allowlist is not sufficient to make an action safe. Block obvious high-risk
# labels even if explicitly named; users should also use an isolated account/VM.
BLOCKED_LABELS = (
    "delete", "remove", "uninstall", "install", "purchase", "pay", "send",
    "login", "log in", "sign in", "sign up", "register", "authorize", "logout",
    "删除", "移除", "卸载", "安装", "购买", "支付", "付款", "发送", "提交",
    "登录", "注册", "授权", "注销", "退出登录", "确认支付",
)


@dataclass
class GuiConfig:
    max_steps: int = 20
    startup_timeout: float = 15.0
    interval: float = 0.5
    allowed_names: list[str] = field(default_factory=list)
    input_text: str = "ProbeFuzz test"
    random_seed: int = 42
    close_window: bool = False
    secondary_window_class: str = ""

    def __post_init__(self):
        if not 1 <= self.max_steps <= 500 or not 0.2 <= self.interval <= 10 or not 1 <= self.startup_timeout <= 120:
            raise ValueError("图形模式参数超出允许范围")
        if len(self.input_text) > 256 or any(c in self.input_text for c in "\r\n\x00"):
            raise ValueError("图形输入必须是最多 256 字符的单行文本")
        self.allowed_names = list(dict.fromkeys(name.strip() for name in self.allowed_names if name.strip()))


def allowed_control(name: str, control_type: str, allowed_names: list[str]) -> bool:
    folded = name.strip().casefold()
    return bool(folded and control_type in {"Button", "Edit"}
                and folded in {item.casefold() for item in allowed_names}
                and not any(word in folded for word in BLOCKED_LABELS))


class UiaDriver:
    """UIA access is limited to windows and controls of the launched PID."""

    def __init__(self, pid: int, *, stop=None):
        if sys.platform != "win32":
            raise RuntimeError("图形测试仅支持 Windows")
        try:
            import comtypes
            comtypes.CoInitialize()
            self._comtypes = comtypes
            from pywinauto.controls.uiawrapper import UIAWrapper
            from pywinauto.uia_element_info import UIAElementInfo
            self._wrap_window = lambda handle: UIAWrapper(UIAElementInfo(handle))
        except Exception as exc:
            raise RuntimeError(f"无法初始化 Windows UI Automation: {exc}") from exc
        self.pid = pid
        self._stop = stop if stop is not None else threading.Event()

    def close(self):
        self._comtypes.CoUninitialize()

    def scan(self):
        return self._scan(detailed=False)

    def scan_controls(self, *, include_patterns=False):
        return self._scan(detailed=True, include_patterns=include_patterns)

    def _parent_scope(self, parent, root_name, cache):
        """Resolve a control's immediate parent ID and nearest same-process Window."""
        if parent is None or parent.process_id != self.pid:
            return "", root_name
        key = tuple(parent.runtime_id or ())
        if key and key in cache:
            return cache[key]
        # WPF can expose an owned dialog under its owner before its own HWND
        # is enumerated. The first top-level handle may therefore be the owner.
        title = root_name
        node = parent
        for _ in range(32):
            if node.control_type == "Window":
                title = node.name or ""
                break
            node = node.parent
            if node is None or node.process_id != self.pid:
                break
        scope = (parent.automation_id or "", title)
        if key:
            cache[key] = scope
        return scope

    def _scan(self, *, detailed, include_patterns=False):
        import pywintypes
        import win32gui
        import win32process

        handles = []

        def collect_window(handle, _):
            try:
                if win32gui.IsWindowVisible(handle) and win32process.GetWindowThreadProcessId(handle)[1] == self.pid:
                    handles.append(handle)
            except pywintypes.error:
                pass  # A window may close during enumeration.
            return True

        win32gui.EnumWindows(collect_window, None)
        controls = []
        runtime_ids = set()
        seen_window = False
        for handle in handles:
            try:
                window = self._wrap_window(handle)
                if window.element_info.process_id != self.pid:
                    continue
                seen_window = True
                if detailed:
                    root_name = window.element_info.name or ""
                    scopes = {}  # Do not reuse runtime IDs between snapshots.
                for item in window.descendants():
                    try:
                        info = item.element_info
                        if info.process_id != self.pid or (not detailed and info.control_type not in ("Button", "Edit")):
                            continue
                        if not item.is_visible() or (not detailed and not item.is_enabled()):
                            continue
                        if (detailed or info.control_type == "Edit") and bool(info.element.CurrentIsPassword):
                            continue
                        if detailed:
                            runtime_id = tuple(info.runtime_id or ())
                            if runtime_id and runtime_id in runtime_ids:
                                continue
                        name = (info.name or "").strip()
                        descriptor = {"name": name, "control_type": info.control_type,
                                      "automation_id": info.automation_id or ""}
                        if detailed:
                            if info.control_type == "Pane" and getattr(info, "class_name", ""):
                                descriptor["class_name"] = info.class_name
                            parent_id, title = self._parent_scope(info.parent, root_name, scopes)
                            descriptor.update(window_name=title, parent_id=parent_id,
                                              enabled=item.is_enabled())
                            if include_patterns:
                                descriptor["operations"] = self._available_operations(item, descriptor)
                        if detailed or name:
                            controls.append((descriptor, item))
                            if detailed and runtime_id:
                                runtime_ids.add(runtime_id)
                        if len(controls) == 200:
                            return seen_window, controls
                    except Exception:
                        continue
            except Exception:
                continue
        return seen_window, controls

    @staticmethod
    def _available_operations(control, descriptor):
        from comtypes import COMError
        from pywinauto.uia_defines import NoPatternInterfaceError

        enabled = descriptor["enabled"]
        name_blocked = any(word in descriptor["name"].casefold() for word in BLOCKED_LABELS)
        if not enabled or name_blocked:
            return []
        patterns = {"invoke": "invoke", "select": "selection_item", "expand": "expand_collapse",
                    "collapse": "expand_collapse", "scroll": "scroll"}
        if descriptor["control_type"] == "Edit":
            patterns["set_text"] = "value"
        supported = []
        for operation, pattern in patterns.items():
            try:
                if getattr(control, f"iface_{pattern}") is not None:
                    supported.append(operation)
            except (NoPatternInterfaceError, COMError):
                continue
        if "set_text" in supported:
            supported.append("assert_value")
        if "select" in supported and descriptor["control_type"] in ("ListItem", "DataItem", "TreeItem", "TabItem"):
            supported.append("assert_selected")
        return supported

    def read_selection(self, control):
        """Query actual selection. A focused item or highlighted label alone is insufficient."""
        try:
            info = control.element_info
            if (info.process_id != self.pid or info.control_type not in ("ListItem", "DataItem", "TreeItem", "TabItem")
                    or not control.is_visible() or info.element.CurrentIsPassword):
                return None
            selected = control.iface_selection_item.CurrentIsSelected
            if selected is not None:
                return "已选中" if selected else "未选中"
        except Exception:
            return None

    def read_value(self, control):
        """Read only the edit explicitly selected by this step. None means no reliable value."""
        try:
            info = control.element_info
            if (info.process_id != self.pid or info.control_type != "Edit" or not control.is_visible()
                    or info.element.CurrentIsPassword):
                return None
            value = control.iface_value.CurrentValue
        except Exception:
            # UIA providers may become unavailable as a toolbar is redrawn.
            return None
        if not isinstance(value, str) or len(value) > 256 or any(c in value for c in "\0\r\n"):
            return None
        return value

    def perform_step(self, control, step):
        info = control.element_info
        if info.process_id != self.pid:
            raise RuntimeError("控件不属于目标进程")
        if (not control.is_visible() or not control.is_enabled() or info.element.CurrentIsPassword
                or any(word in (info.name or "").casefold() for word in BLOCKED_LABELS)):
            raise RuntimeError("控件当前不可操作，或被操作规则排除")
        if step.op == "invoke":
            control.iface_invoke.Invoke()
        elif step.op == "set_text" and info.control_type == "Edit":
            control.iface_value.SetValue(step.text)
        elif step.op == "select":
            control.iface_selection_item.Select()
        elif step.op == "expand":
            if info.control_type == "ComboBox":
                return expand_combo(control, self.pid, self._stop, step.timeout)
            control.iface_expand_collapse.Expand()
        elif step.op == "collapse":
            control.iface_expand_collapse.Collapse()
        elif step.op == "scroll":
            control.scroll(step.direction, "line", count=1)
        else:
            raise ValueError("控件不支持此操作")

    def perform(self, control, action: dict):
        if control.element_info.process_id != self.pid:
            raise RuntimeError("控件不属于目标进程")
        if action["control_type"] == "Button":
            control.invoke()
        else:
            control.set_edit_text(action["text"])


def _close_owned_window(proc):
    """Ask a single newly launched window to close and allow the app to save its test state."""
    if sys.platform != "win32" or proc.poll() is not None:
        return False
    import win32con
    import win32gui
    import win32process
    handles = []

    def collect(hwnd, _):
        # Win32 may also enumerate unowned tooltip and shadow windows for this PID.
        if (win32gui.IsWindowVisible(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid
                and win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE) & win32con.WS_SYSMENU
                and not win32gui.GetWindow(hwnd, win32con.GW_OWNER)):
            handles.append(hwnd)
        return True

    try:
        win32gui.EnumWindows(collect, None)
        if (len(handles) != 1 or proc.poll() is not None
                or win32process.GetWindowThreadProcessId(handles[0])[1] != proc.pid):
            return False
        win32gui.PostMessage(handles[0], win32con.WM_CLOSE, 0, 0)
        proc.wait(timeout=3)
        return True
    except (OSError, win32gui.error, subprocess.TimeoutExpired):
        return False


def _stop_owned_process(proc: subprocess.Popen):
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            pass
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


class GuiCampaign:
    def __init__(self, target: TargetSpec, config: GuiConfig, storage: RunStorage,
                 on_log: Optional[Callable] = None, on_state: Optional[Callable] = None,
                 on_progress: Optional[Callable] = None, on_finding: Optional[Callable] = None,
                 replay_actions: Optional[list[dict]] = None, driver_factory=None, *,
                 scenario: GuiScenario | None = None, inspect_only=False, on_controls: Optional[Callable] = None,
                 on_event: Optional[Callable] = None, capture_after: bool = False, replay_of: str | None = None):
        self.target, self.config, self.storage = target, config, storage
        self._on_log = on_log or (lambda message: None)
        self._on_state = on_state or (lambda state: None)
        self._on_progress = on_progress or (lambda current, total: None)
        self._on_finding = on_finding or (lambda finding: None)
        self._stop_event = threading.Event()
        self._thread = None
        self._events: list[dict] = []
        self._actions: list[dict] = []
        self._driver_factory = driver_factory or (lambda pid: UiaDriver(pid, stop=self._stop_event))
        self._on_event = on_event or (lambda event: None)
        self._replay_actions = replay_actions
        self.replay_of = replay_of
        self.pid = None
        self.scenario = scenario
        self.inspect_only = inspect_only
        if capture_after and (scenario is None or inspect_only):
            raise ValueError("执行后采集需要一条用例。")
        self.capture_after = capture_after
        self._last_snapshot = None
        self._current_step = None
        self._last_action_step = None
        self._on_controls = on_controls or (lambda controls: None)
        self.scenario_status = None
        self.completed_steps = 0
        self.status = "idle"
        self.error = ""

    def _state(self, state):
        self.status = state
        self._on_state(state)

    def _event(self, kind, **data):
        event = {"time": datetime.now(timezone.utc).isoformat(), "kind": kind, **data}
        self._events.append(event)
        with (self.storage.run_dir / "gui_events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
        self._on_event(event)

    def start(self):
        self._thread = threading.Thread(target=self.run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        self._state("stopping")

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def _wait_for_window(self, driver, proc):
        deadline = time.monotonic() + self.config.startup_timeout
        while not self._stop_event.is_set():
            if proc.poll() is not None:
                raise ScenarioIncomplete("入口进程已退出，尚未发现主窗口。请核对入口或是否已有实例")
            visible, _ = driver.scan_controls()
            if visible:
                return
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ScenarioIncomplete("启动后未发现目标进程的可访问窗口，请核对入口、会话和权限")
            self._stop_event.wait(min(0.2, remaining))
        raise ScenarioInterrupted("用户停止测试")

    def _inspect_controls(self, driver, proc):
        visible, items = driver.scan_controls(include_patterns=True)
        if self._stop_event.is_set() or proc.poll() is not None:
            raise ScenarioInterrupted("采集时测试已停止或目标进程已退出")
        if not visible or not items:
            raise ScenarioIncomplete("当前界面没有可访问的控件，未能采集快照。")
        controls = [info for info, _ in items]
        (self.storage.run_dir / "gui_controls.json").write_text(
            json.dumps(controls, ensure_ascii=False, indent=2), encoding="utf-8")
        self._event("inspection", controls=len(controls), path="gui_controls.json")
        self._on_log(f"控件检查完成，记录 {len(controls)} 个可见控件。")
        self._on_controls(controls)

    def _run_scenario(self, driver, proc):
        self.scenario_status = "running"
        self._on_log(f"开始 GUI 用例：{self.scenario.name}")
        expanded_in = None
        for index, step in enumerate(self.scenario.steps, 1):
            step_start = time.monotonic()
            self._current_step = index
            description = f"步骤 {index}/{len(self.scenario.steps)} {OP_LABELS[step.op]}"
            self._on_log(f"{description} {step.target}")
            self._event("scenario_step_started", step=index, specification=asdict(step))
            try:
                info, control = wait_for_control(
                    lambda: self._read_scenario_controls(driver, index), step.target, step.timeout, self._stop_event, proc.poll,
                    text=step.text if step.op in CHECK_OPS else None, enabled=step.op in ACTION_OPS,
                    value_reader=driver.read_value if step.op == "assert_value" else None,
                    selection_reader=driver.read_selection if step.op == "assert_selected" else None)
                if step.op == "select" and expanded_in is not None:
                    self._event("option_ready", step=index, control=info)
                expanded_in = None
                if step.op in ACTION_OPS:
                    if self._stop_event.is_set() or proc.poll() is not None:
                        raise ScenarioInterrupted("测试已停止或目标进程已退出")
                    self._actions.append(asdict(step))
                    self._last_action_step = index
                    self._event("scenario_action_started", step=index, control=info)
                    try:
                        result = driver.perform_step(control, step)
                        if step.op == "expand" and result in ("win32", "uia"):
                            expanded_in = info.get("window_name") or "目标窗口"
                            self._event("combo_expanded", step=index, method=result, window=expanded_in)
                            method = "Windows 原生控件" if result == "win32" else "UI Automation"
                            self._on_log(f"步骤 {index} · 已确认下拉框展开（{method}）。")
                    except ScenarioInterrupted:
                        raise
                    except Exception as exc:
                        if self._wait_for_post_action_exit(proc):
                            raise ScenarioInterrupted("执行动作时目标进程退出") from exc
                        window = info.get("window_name") or "目标窗口"
                        raise ScenarioIncomplete(f"{window} · {OP_LABELS[step.op]}失败：{exc}") from exc
            except (ScenarioIncomplete, ScenarioAssertionFailed, ScenarioInterrupted) as exc:
                message = str(exc)
                if expanded_in is not None and step.op == "select" and isinstance(exc, ScenarioIncomplete):
                    message = f"{expanded_in} · 已确认展开，选项仍不可用。{message}"
                message = f"第 {index} 步 · {message}"
                failure = {}
                if isinstance(exc, ScenarioAssertionFailed):
                    failure = {"observed": exc.observed, "assertion_failed": True}
                self._event("scenario_step_ended", step=index, status="not_completed", detail=message,
                            duration_ms=int((time.monotonic() - step_start) * 1000), **failure)
                raise type(exc)(message) from exc
            self.completed_steps = index
            action_step = step.op in ACTION_OPS
            self._event("scenario_step_ended", step=index, status="performed" if action_step else "passed",
                        control=info, duration_ms=int((time.monotonic() - step_start) * 1000))
            self._on_progress(index, len(self.scenario.steps))
            self._on_log(f"{description}{'已执行' if action_step else '通过'}")
        if self._last_action_step is not None and self._wait_for_post_action_exit(proc):
            raise ScenarioInterrupted("最后操作后目标进程退出")
        if self._stop_event.is_set():
            raise ScenarioInterrupted("用户停止测试")
        self.scenario_status = "passed"
        self._on_log("GUI 用例通过。")

    def _read_scenario_controls(self, driver, step):
        visible, controls = driver.scan_controls()
        if visible and controls:
            self._last_snapshot = {"step": step, "time": datetime.now(timezone.utc).isoformat(),
                                   "controls": [info for info, _ in controls]}
        return visible, controls

    def _wait_for_post_action_exit(self, proc):
        # UIA Invoke can return before the app finishes handling the action.
        deadline = time.monotonic() + 0.75
        while not self._stop_event.is_set():
            if proc.poll() is not None:
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            self._stop_event.wait(min(0.05, remaining))
        return False

    def run(self):
        proc = None
        driver = None
        stdout, stderr = [], []
        readers = []
        started = datetime.now(timezone.utc).isoformat()
        start_time = time.monotonic()
        command = []
        process_exited = False
        status = "finished"
        self._state("preparing")
        try:
            if self.target.input_mode != "gui" or self.target.entry_kind not in ("python", "exe"):
                raise ValueError("图形模式只支持 Python 脚本或 exe 入口")
            if not self.target.entry_path.is_file() or not validate_entry(self.target.target_dir, self.target.entry_path):
                raise ValueError("入口不存在或不在目标目录内")
            cfg = CampaignConfig(max_cases=self.config.max_steps, timeout_seconds=self.config.startup_timeout, random_seed=self.config.random_seed)
            metadata = {"gui_config": asdict(self.config)}
            if self.replay_of:
                metadata["replay_of"] = self.replay_of
            if self.capture_after:
                metadata["capture_after"] = True
            if self.scenario is not None:
                metadata["scenario"] = asdict(self.scenario)
            self.storage.save_campaign(self.target, cfg, metadata)
            command = build_command(self.target.entry_path.resolve(), self.target.entry_kind, self.target.fixed_args)
            if self._stop_event.is_set():
                raise ScenarioInterrupted("启动目标前已停止测试")
            proc = subprocess.Popen(command, cwd=str(self.target.entry_path.resolve().parent), shell=False,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    startupinfo=secondary_startup_info() if self.config.secondary_window_class
                                    else gui_startup_info(),
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for stream, container in ((proc.stdout, stdout), (proc.stderr, stderr)):
                reader = threading.Thread(target=_read_stream, args=(stream, container, MAX_OUTPUT_BYTES), daemon=True)
                reader.start()
                readers.append(reader)
            self.pid = proc.pid
            self._event("started", pid=proc.pid)
            if self.config.secondary_window_class:
                rect = show_on_secondary(proc, self.config.secondary_window_class, self.config.startup_timeout,
                                         self._stop_event)
                self._event("secondary_window", pid=proc.pid, rect=rect)
            self._on_log(f"图形目标已启动，PID={proc.pid}；只读取该进程的界面。")
            driver = self._driver_factory(proc.pid)
            self._state("running")
            if self.inspect_only or self.scenario is not None:
                self._wait_for_window(driver, proc)
                if self.inspect_only:
                    self._inspect_controls(driver, proc)
                    self._on_progress(1, 1)
                else:
                    self._run_scenario(driver, proc)
                    if self.capture_after and not self._stop_event.is_set():
                        self._inspect_controls(driver, proc)
            deadline = time.monotonic() + self.config.startup_timeout
            seen_window = False
            counts: dict[str, int] = {}
            rng = random.Random(self.config.random_seed)
            replay_index = 0
            step = 0
            while not self.inspect_only and self.scenario is None and step < self.config.max_steps:
                if self._stop_event.is_set() or proc.poll() is not None:
                    break
                visible, controls = driver.scan()
                if not visible:
                    if not seen_window and time.monotonic() < deadline:
                        self._stop_event.wait(min(0.3, max(0.01, deadline - time.monotonic())))
                        continue
                    if not seen_window:
                        raise RuntimeError("未发现目标进程的可访问窗口；可能是启动失败、多进程窗口或权限不匹配")
                    self._event("window_missing", step=step + 1)
                    step += 1
                    self._stop_event.wait(self.config.interval)
                    continue
                seen_window = True
                descriptors = [desc for desc, _ in controls]
                state_hash = hashlib.sha256(json.dumps(descriptors, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
                self._event("state", step=step + 1, state_hash=state_hash, controls=descriptors)
                eligible = [(desc, item) for desc, item in controls
                            if allowed_control(desc["name"], desc["control_type"], self.config.allowed_names)]
                if self._replay_actions is not None:
                    if replay_index >= len(self._replay_actions):
                        break
                    expected = self._replay_actions[replay_index]
                    eligible = [(d, item) for d, item in eligible if all(d.get(k) == expected.get(k) for k in ("name", "control_type", "automation_id"))]
                    if len(eligible) > 1:
                        raise RuntimeError("重放控件不唯一，已停止")
                if eligible:
                    if self._replay_actions is None:
                        least = min(counts.get(json.dumps(d, sort_keys=True), 0) for d, _ in eligible)
                        eligible = [(d, item) for d, item in eligible if counts.get(json.dumps(d, sort_keys=True), 0) == least]
                        desc, control = rng.choice(eligible)
                    else:
                        desc, control = eligible[0]
                    key = json.dumps(desc, sort_keys=True)
                    counts[key] = counts.get(key, 0) + 1
                    action = {**desc, "action": "invoke" if desc["control_type"] == "Button" else "set_text"}
                    if desc["control_type"] == "Edit":
                        action["text"] = self.config.input_text
                    if self._replay_actions is not None and action != expected:
                        raise RuntimeError("重放操作与允许的操作或文本不一致")
                    try:
                        driver.perform(control, action)
                        self._actions.append(action)
                        self._event("action", step=step + 1, action=action, status="performed")
                        self._on_log(f"步骤 {step + 1}: {action['action']} {desc['name']}")
                        replay_index += 1
                    except Exception as exc:
                        # A control can disappear when the action crashes the process.
                        self._actions.append(action)
                        self._event("action", step=step + 1, action=action, status="failed", detail=str(exc))
                        self._on_log(f"操作未完成: {desc['name']}: {exc}")
                        replay_index += 1
                elif self._replay_actions is not None:
                    raise RuntimeError(f"重放时未找到指定控件: {self._replay_actions[replay_index].get('name')}")
                elif step == 0:
                    self._on_log("未找到允许操作的控件；当前只观察，不会自动点击或输入。")
                self._on_progress(step + 1, self.config.max_steps)
                step += 1
                self._stop_event.wait(self.config.interval)
            process_exited = proc.poll() is not None and not self._stop_event.is_set()
        except (ScenarioIncomplete, ScenarioAssertionFailed, ScenarioInterrupted) as exc:
            process_exited = proc is not None and proc.poll() is not None and not self._stop_event.is_set()
            status = "failed"
            self.error = str(exc)
            if self.scenario is not None:
                if isinstance(exc, ScenarioAssertionFailed):
                    self.scenario_status = "assertion_failed"
                elif isinstance(exc, ScenarioInterrupted):
                    self.scenario_status = "stopped" if self._stop_event.is_set() else "interrupted"
                else:
                    self.scenario_status = "incomplete"
            self._on_log(f"图形任务未通过：{exc}")
            self._event("error", message=str(exc), scenario_status=self.scenario_status)
        except Exception as exc:
            process_exited = proc is not None and proc.poll() is not None and not self._stop_event.is_set()
            status = "failed"
            if self.scenario is not None:
                self.scenario_status = "incomplete"
            self.error = str(exc)
            self._on_log(f"[ERROR] 图形测试失败: {exc}")
            self._event("error", message=str(exc), scenario_status=self.scenario_status)
        finally:
            if driver is not None:
                try:
                    driver.close()
                except Exception as exc:
                    self._on_log(f"[WARN] 关闭 UI Automation 失败: {exc}")
            if proc is not None:
                if not process_exited:
                    if self.config.close_window and _close_owned_window(proc):
                        self._event("window_closed", pid=proc.pid, return_code=proc.returncode)
                    else:
                        _stop_owned_process(proc)
                for reader in readers:
                    reader.join(timeout=2)
                result = ExecutionResult(1, json.dumps(self._actions, ensure_ascii=False), command,
                                         started, int((time.monotonic() - start_time) * 1000), proc.returncode,
                                         (stdout[0] if stdout else b"").decode("utf-8", errors="replace"),
                                         (stderr[0] if stderr else b"").decode("utf-8", errors="replace"),
                                         False, False, self._stop_event.is_set())
                if process_exited:
                    kind = "normal" if proc.returncode == 0 else classify(result)
                    app_error = None
                    if proc.returncode != 0:
                        app_error = read_application_error(pid=proc.pid, executable=command[0],
                                                           since=datetime.fromisoformat(started),
                                                           until=datetime.now(timezone.utc))
                    classified_by_event = kind == "program_error" and app_error is not None
                    if classified_by_event:
                        kind = "crash"
                    self._event("process_exit", return_code=proc.returncode, classification=kind)
                    if kind in ("crash", "unhandled_exception"):
                        if self.scenario is not None:
                            self.scenario_status = "crashed"
                            status = "failed"
                        self._record_crash(proc.pid, kind, result, app_error, classified_by_event)
                    elif kind == "program_error":
                        self._on_log(f"目标以非零退出码结束（{proc.returncode}），未自动判为 Bug。")
                    else:
                        self._on_log("目标已正常退出；未观察到异常。")
            if self._stop_event.is_set():
                status = "stopped"
            try:
                self._write_report(status, started, int((time.monotonic() - start_time) * 1000))
            except OSError as exc:
                status = "failed"
                self.error = f"无法保存图形测试报告：{exc}"
                self._on_log(self.error)
            self._state(status)

    def _record_crash(self, pid, kind, result, app_error, classified_by_event):
        fingerprint = compute_fingerprint(kind, result)
        if classified_by_event:
            fingerprint += f"|Application Error 1000|{app_error['exception_code']}|{app_error['module']}"
        finding = Finding("finding-001", kind, fingerprint, make_title(kind, result),
                          result.input_text, None, 1, 0, 1, result, None, False)
        self.storage.upsert_finding(finding)
        self.storage.save_finding_artifacts(finding)
        directory = self.storage.get_finding_dir(finding.finding_id)
        evidence = {
            "pid": pid,
            "entry": str(self.target.entry_path),
            "launched_at": result.started_at,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "exit_code": result.return_code,
            "exit_code_hex": to_unsigned32_hex(result.return_code),
            "classification": kind,
            "windows_application_error": app_error,
            "scenario_step": self._current_step,
            "last_action_step": self._last_action_step,
            "snapshot": self._last_snapshot,
        }
        evidence_path = directory / "gui_evidence.json"
        evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        generate_finding_report(finding, directory, status_label="待重放验证")
        self._on_finding(finding)
        self._on_log(f"捕获异常退出。进程 {pid}，退出码 {result.return_code}。可重放核验。")

    def _write_report(self, status, started, duration_ms):
        findings = self.storage.all_findings()
        summary = {"mode": "gui", "status": status, "error": self.error,
                   "events": len(self._events), "actions": len(self._actions), "findings": len(findings)}
        summary.update(inspect_only=self.inspect_only, entry=self.target.entry_path.name,
                       last_action_step=self._last_action_step, current_step=self._current_step)
        summary.update(report_version=2, run_id=self.storage.run_id, pid=self.pid, started_at=started,
                       finished_at=datetime.now(timezone.utc).isoformat(), duration_ms=duration_ms,
                       replay_of=self.replay_of, entry_kind=self.target.entry_kind)
        if self.capture_after:
            summary["capture_after"] = True
        if self.scenario is not None:
            summary.update(scenario=self.scenario.name, scenario_status=self.scenario_status,
                           completed_steps=self.completed_steps, total_steps=len(self.scenario.steps))
        summarize_execution(summary, self.scenario, self._events, bool(self.config.allowed_names))
        self.storage.save_summary(summary)
        generate_gui_report(self.storage.run_dir, summary, findings, self._events)


def replay_gui_finding(finding_dir: Path, *, on_runner: Optional[Callable] = None,
                       on_event: Optional[Callable] = None) -> dict:
    """Replay a recorded GUI path in a fresh target process."""
    finding_dir = Path(finding_dir)
    original_finding = None
    replay_info = None
    try:
        meta = json.loads((finding_dir / "metadata.json").read_text(encoding="utf-8"))
        original_finding = Finding.from_dict(meta)
        campaign_data = json.loads((finding_dir.parent.parent / "campaign.json").read_text(encoding="utf-8"))
        target = TargetSpec.from_dict(campaign_data["target"])
        if target.input_mode != "gui":
            raise ValueError("不是图形测试记录")
        scenario = parse_scenario(campaign_data["scenario"]) if "scenario" in campaign_data else None
        evidence_path = finding_dir / "gui_evidence.json"
        if scenario is not None and evidence_path.is_file():
            last_step = json.loads(evidence_path.read_text(encoding="utf-8"))["scenario_step"]
            if last_step is not None:
                if type(last_step) is not int or not 1 <= last_step <= len(scenario.steps):
                    raise ValueError("图形重放的步骤范围无效")
                scenario = replace(scenario, steps=scenario.steps[:last_step])
            else:
                # Startup findings must not run actions that originally never took place.
                scenario = None
        config_data = campaign_data["gui_config"]
        actions = None
        if "scenario" not in campaign_data:
            actions = json.loads(meta["original_input"])
            if not isinstance(actions, list) or len(actions) > 500 or not all(isinstance(a, dict) for a in actions):
                raise ValueError("图形操作记录无效")
            config_data["max_steps"] = max(1, len(actions))
        elif scenario is None:
            actions = []
            config_data["max_steps"] = 1
        config = GuiConfig(**config_data)
        storage = RunStorage(finding_dir.parent.parent.parent)
        runner = GuiCampaign(target, config, storage, replay_actions=actions, scenario=scenario,
                             on_event=on_event, replay_of=finding_dir.parent.parent.name)
        if on_runner:
            on_runner(runner)
        runner.run()
        findings = storage.all_findings()
        replay_info = {"run_id": storage.run_id, "pid": runner.pid, "scenario_status": runner.scenario_status,
                       "fingerprint": findings[0].fingerprint if findings else "",
                       "current_step": runner._current_step, "last_action_step": runner._last_action_step}
        reproduced = any(f.fingerprint == meta["fingerprint"] and f.kind == meta["kind"] for f in findings)
        if runner.status == "stopped":
            status, message = "Replay failed", "重放已停止，无法完成复现判定。"
        elif runner.status == "failed" and not reproduced:
            if findings:
                status, message = "Not reproduced", "重放观察到不同的异常指纹"
            else:
                status, message = "Replay failed", runner.error
        else:
            status = "Reproduced" if reproduced else "Not reproduced"
            message = ("匹配到相同崩溃指纹" if reproduced else "未观察到相同崩溃") + f"；重放目录: {storage.run_dir}"
        result = findings[0].first_result if findings else None
    except Exception as exc:
        status, message, result = "Replay failed", str(exc), None
    return save_replay_result(finding_dir, original_finding, status, message, result, replay_info=replay_info)
