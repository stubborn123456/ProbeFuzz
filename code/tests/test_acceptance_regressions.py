import json
import sys
import threading
import time
from pathlib import Path

from app.campaign import Campaign
from app.classifier import classify, compute_fingerprint
from app.corpus import Corpus, CorpusEntry
from app.executor import run_target
from app.discovery import build_command
from app.minimizer import minimize
from app.models import CampaignConfig, ExecutionResult, TargetSpec
from app.reporter import generate_summary_report
from app.storage import RunStorage


def result(text="boom", message="first"):
    return ExecutionResult(1, text, ["target"], "2026-01-01T00:00:00Z", 1, 1, "",
                           f"Traceback (most recent call last):\nValueError: {message}\n", False, False)


def test_traceback_messages_have_distinct_fingerprints():
    a, b = result(message="first"), result(message="second")
    assert compute_fingerprint(classify(a), a) != compute_fingerprint(classify(b), b)


def test_stop_terminates_current_process(tmp_path):
    stop = threading.Event()
    timer = threading.Timer(0.4, stop.set)
    timer.start()
    try:
        execution = run_target(1, "", [sys.executable, "-c", "import time; time.sleep(30)"],
                               "stdin", 20, tmp_path, cancel_event=stop)
    finally:
        timer.cancel()
    assert execution.cancelled and not execution.timed_out
    assert execution.duration_ms < 5000


def test_flaky_is_promoted_when_same_fingerprint_reappears(tmp_path, monkeypatch):
    target_file = tmp_path / "target.py"
    target_file.write_text("", encoding="utf-8")
    target = TargetSpec(tmp_path, target_file, "python", "stdin")
    storage = RunStorage(tmp_path / "runs")
    storage.save_campaign(target, CampaignConfig(confirm_runs=1))
    campaign = Campaign(target, CampaignConfig(confirm_runs=1), storage, on_log=lambda _: None)
    initial = result()
    fp = compute_fingerprint(classify(initial), initial)
    normal = ExecutionResult(2, "boom", ["target"], "", 1, 0, "", "", False, False)
    monkeypatch.setattr(campaign, "_execute_one", lambda *args, **kwargs: normal)
    monkeypatch.setattr(campaign, "_minimize_finding", lambda *args: ("boom", []))
    campaign._handle_potential_bug("unhandled_exception", fp, "boom", initial)
    assert not storage.get_finding(fp).is_confirmed
    campaign._handle_potential_bug("unhandled_exception", fp, "boom", initial)
    finding = storage.get_finding(fp)
    assert finding.is_confirmed and finding.confirmation_count == 2
    meta = json.loads((storage.get_finding_dir(finding.finding_id) / "metadata.json").read_text(encoding="utf-8"))
    assert meta["is_confirmed"] and meta["target"]["input_mode"] == "stdin"


def test_minimizer_can_try_empty_and_stop():
    original = result("x")
    fp = compute_fingerprint(classify(original), original)
    minimized, _ = minimize("x", lambda text: result(text), "unhandled_exception", fp, 10)
    assert minimized == ""
    minimized, log = minimize("x", lambda text: result(text), "unhandled_exception", fp, 10, should_stop=lambda: True)
    assert minimized == "x" and not log


def test_eviction_prefers_faster_input_when_other_factors_match():
    corpus = Corpus(_entries=[CorpusEntry("same", "a", 1, 1, 5), CorpusEntry("same", "b", 1, 2, 50)])
    corpus._evict_one()
    assert corpus._entries[0].duration_ms == 5


def test_summary_includes_escaped_program_errors(tmp_path):
    storage = RunStorage(tmp_path / "runs")
    report = generate_summary_report(storage, [], 1, 0, [{"case_id": 1, "return_code": 1, "stderr": "<script>"}])
    html = report.read_text(encoding="utf-8")
    assert "Program Errors" in html and "&lt;script&gt;" in html and "<script>" not in html


def test_target_runs_from_entry_directory(tmp_path):
    nested = tmp_path / "nested"
    nested.mkdir()
    script = nested / "target.py"
    script.write_text("from pathlib import Path\nprint(Path.cwd().name)\n", encoding="utf-8")
    campaign = Campaign(TargetSpec(tmp_path, script, "python", "stdin"), CampaignConfig(), RunStorage(tmp_path / "runs"))
    execution = campaign._execute_one("")
    assert execution.stdout.strip() == "nested"


def test_stopping_campaign_does_not_report_cancelled_process_as_bug(tmp_path):
    script = tmp_path / "slow.py"
    script.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    storage = RunStorage(tmp_path / "runs")
    running = threading.Event()
    done = threading.Event()
    states = []
    def on_state(state):
        states.append(state)
        if state == "running":
            running.set()
        if state in ("stopped", "failed"):
            done.set()
    campaign = Campaign(TargetSpec(tmp_path, script, "python", "stdin"),
                        CampaignConfig(max_cases=10, timeout_seconds=20), storage,
                        on_log=lambda _: None, on_state=on_state)
    campaign.start()
    assert running.wait(5)
    time.sleep(0.4)
    campaign.stop()
    assert done.wait(6)
    campaign._thread.join(timeout=2)
    assert states[-1] == "stopped" and not storage.all_findings()
    records = [json.loads(line) for line in (storage.run_dir / "cases.jsonl").read_text(encoding="utf-8").splitlines()]
    assert records and records[-1]["classification"] == "cancelled"


def test_batch_argument_is_not_interpreted_as_extra_command(tmp_path):
    if sys.platform != "win32":
        return
    script = tmp_path / "target.cmd"
    script.write_text("@echo off\r\necho argument=%1\r\n", encoding="utf-8")
    execution = run_target(1, "a&echo(PROBEFUZZ_MARKER)", build_command(script, "batch", []), "argv", 5, tmp_path)
    assert "\nPROBEFUZZ_MARKER\n" not in execution.stdout.replace("\r", "")


def test_batch_entry_with_spaces_and_fixed_arguments(tmp_path):
    if sys.platform != "win32":
        return
    folder = tmp_path / "folder with spaces"
    folder.mkdir()
    script = folder / "target program.cmd"
    script.write_text("@echo off\r\necho first=%1 second=%2\r\n", encoding="utf-8")
    execution = run_target(1, "input", build_command(script, "batch", ["fixed"]), "argv", 5, folder)
    assert execution.return_code == 0
    assert "first=fixed second=input" in execution.stdout


def test_batch_rejects_expansion_metacharacters(tmp_path):
    if sys.platform != "win32":
        return
    script = tmp_path / "target.cmd"
    script.write_text("@echo off\r\necho %1\r\n", encoding="utf-8")
    execution = run_target(1, "%PATH%", build_command(script, "batch", []), "argv", 5, tmp_path)
    assert execution.return_code is None
    assert "不支持的特殊字符" in execution.stderr
