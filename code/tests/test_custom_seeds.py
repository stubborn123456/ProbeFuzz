import json
from dataclasses import asdict

import pytest

from app.campaign import Campaign
from app.executor import run_target
from app.models import CampaignConfig, TargetSpec
from app.mutation import DEFAULT_SEEDS
from app.storage import RunStorage
from app.ui import load_seed_inputs


def test_custom_seed_files_preserve_whole_multiline_input(tmp_path):
    first = tmp_path / "first.xml"
    second = tmp_path / "empty.txt"
    first.write_bytes(b"<root>\n  <item/>\n</root>")
    second.write_text("", encoding="utf-8")
    assert load_seed_inputs([first, second]) == ["<root>\n  <item/>\n</root>", ""]


def test_seed_file_rejects_oversized_invalid_utf8_and_argv_nul(tmp_path):
    seed = tmp_path / "seed.txt"
    seed.write_bytes(b"12345")
    with pytest.raises(ValueError, match="超过"):
        load_seed_inputs([seed], max_bytes=4)
    seed.write_bytes(b"\xff")
    with pytest.raises(UnicodeDecodeError):
        load_seed_inputs([seed])
    seed.write_bytes(b"a\x00b")
    with pytest.raises(ValueError, match="NUL"):
        load_seed_inputs([seed], input_mode="argv")
    assert load_seed_inputs([seed], input_mode="stdin") == ["a\x00b"]


def test_config_seed_round_trip_and_limits():
    config = CampaignConfig(seed_inputs=["<root/>", ""])
    assert CampaignConfig.from_dict(asdict(config)).seed_inputs == config.seed_inputs
    with pytest.raises(ValueError):
        CampaignConfig(seed_inputs=["a"] * 33)
    with pytest.raises(ValueError):
        CampaignConfig(max_input_bytes=2, seed_inputs=["abc"])
    with pytest.raises(ValueError):
        CampaignConfig(seed_inputs=[123])


def test_campaign_uses_custom_seeds_and_preserves_defaults(tmp_path):
    target = TargetSpec(tmp_path, tmp_path / "dummy.py", "python", "stdin")
    for index, seeds in enumerate((["<root/>", "<empty/>"] , [])):
        storage = RunStorage(tmp_path / f"runs{index}")
        campaign = Campaign(target, CampaignConfig(seed_inputs=seeds), storage, on_log=lambda _: None)
        campaign._prepare()
        expected = seeds or DEFAULT_SEEDS
        assert [entry.input_text for entry in campaign._corpus._entries] == expected
        saved = json.loads((storage.run_dir / "campaign.json").read_text(encoding="utf-8"))
        assert saved["config"]["seed_inputs"] == seeds


def test_launch_error_stops_after_first_attempt_and_saves_failure_report(tmp_path):
    target = TargetSpec(tmp_path, tmp_path / "missing.exe", "exe", "stdin")
    storage = RunStorage(tmp_path / "runs")
    states = []
    campaign = Campaign(target, CampaignConfig(max_cases=200), storage,
                        on_log=lambda _: None, on_state=states.append)
    campaign.start()
    campaign._thread.join(timeout=10)
    assert not campaign.is_running()
    assert states[-1] == "failed"
    summary = json.loads((storage.run_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "failed"
    assert summary["total_cases"] == 0
    assert summary["total_executions"] == 1
    assert summary["total_findings"] == 0
    assert len(summary["program_errors"]) == 1
    record = json.loads((storage.run_dir / "cases.jsonl").read_text(encoding="utf-8").strip())
    assert record["classification"] == "launch_error"
    assert record["launch_error"]
    assert (storage.run_dir / "summary.html").is_file()


def test_invalid_argv_is_not_reported_as_target_launch_error(tmp_path):
    import sys
    result = run_target(1, "a\x00b", [sys.executable], "argv", 5, tmp_path)
    assert result.return_code is None
    assert result.launch_error is None
