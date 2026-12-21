import json
import sys

import pytest

from app.classifier import classify, compute_fingerprint
from app.executor import MAX_OUTPUT_BYTES, run_target
from app.models import CampaignConfig, Finding, TargetSpec
from app.replay import replay_finding
from app.storage import RunStorage


def test_large_output_is_drained(tmp_path):
    result = run_target(1, "", [sys.executable, "-c", "import sys; sys.stdout.write('x'*200000); sys.stderr.write('y'*200000)"], "stdin", 5, tmp_path)
    assert not result.timed_out
    assert result.return_code == 0
    assert len(result.stdout) == MAX_OUTPUT_BYTES
    assert len(result.stderr) == MAX_OUTPUT_BYTES


def test_timeout_when_target_does_not_read_stdin(tmp_path):
    result = run_target(1, "x" * 1000000, [sys.executable, "-c", "import time; time.sleep(10)"], "stdin", 0.5, tmp_path)
    assert result.timed_out
    assert result.duration_ms < 6000


@pytest.mark.parametrize("mode", ["stdin", "argv"])
def test_replay_uses_saved_target_and_fixed_arguments(tmp_path, mode):
    script = tmp_path / "target.py"
    script.write_text("import sys\nassert sys.argv[1] == '--fixed'\nvalue = sys.argv[2] if len(sys.argv) > 2 else sys.stdin.read()\nif value == 'boom': raise OverflowError('demo')\n", encoding="utf-8")
    target = TargetSpec(tmp_path, script, "python", mode, ["--fixed"])
    storage = RunStorage(tmp_path / "runs")
    storage.save_campaign(target, CampaignConfig(timeout_seconds=2))
    first = run_target(1, "boom", [sys.executable, str(script), "--fixed"], mode, 2, tmp_path)
    kind = classify(first)
    finding = Finding("finding-001", kind, compute_fingerprint(kind, first), "demo", "boom", "boom", 1, 2, 1, first, first)
    storage.upsert_finding(finding)
    storage.save_summary({"status": "finished", "total_cases": 1, "corpus_size": 2, "total_findings": 1})
    storage.save_finding_artifacts(finding)
    folder = storage.get_finding_dir(finding.finding_id)
    replay = replay_finding(folder)
    assert replay["status"] == "Reproduced"
    assert "已重放复现" in (storage.run_dir / "summary.html").read_text(encoding="utf-8")
    assert json.loads((folder / "replay_result.json").read_text(encoding="utf-8"))["status"] == "Reproduced"
    script.unlink()
    assert replay_finding(folder)["status"] == "Replay failed"
    for report in (storage.run_dir / "summary.html", folder / "report.html"):
        html = report.read_text(encoding="utf-8")
        assert "重放未完成" in html and "已重放复现" not in html
    assert json.loads((storage.run_dir / "summary.json").read_text(encoding="utf-8"))["status"] == "finished"
    assert json.loads((folder / "replay_result.json").read_text(encoding="utf-8"))["status"] == "Replay failed"


def test_broken_summary_does_not_change_observed_replay(tmp_path):
    from app.reporter import save_replay_result

    storage = RunStorage(tmp_path / "runs")
    result = run_target(1, "", [sys.executable, "-c", "raise ValueError('demo')"], "stdin", 5, tmp_path)
    kind = classify(result)
    finding = Finding("finding-001", kind, compute_fingerprint(kind, result), "demo", "", "", 1, 2, 1, result, result)
    storage.upsert_finding(finding)
    storage.save_finding_artifacts(finding)
    summary = storage.run_dir / "summary.json"
    summary.write_text("{", encoding="utf-8")
    folder = storage.get_finding_dir(finding.finding_id)
    saved = save_replay_result(folder, finding, "Reproduced", "same", result)
    assert saved["status"] == "Reproduced" and "报告未完全更新" in saved["warning"]
    assert json.loads((folder / "replay_result.json").read_text(encoding="utf-8"))["status"] == "Reproduced"
    assert summary.read_text(encoding="utf-8") == "{"
