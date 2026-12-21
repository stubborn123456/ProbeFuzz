"""Replay a finding using the target configuration saved with its campaign."""
from __future__ import annotations

import json
from pathlib import Path

from app.classifier import classify, compute_fingerprint
from app.discovery import build_command, validate_entry
from app.executor import run_target
from app.models import Finding, TargetSpec
from app.reporter import save_replay_result


def replay_finding(finding_dir: Path, case_id: int = 9999) -> dict:
    finding_dir = Path(finding_dir)
    result = None
    finding = None
    try:
        meta = json.loads((finding_dir / "metadata.json").read_text(encoding="utf-8"))
        finding = Finding.from_dict(meta)
        campaign = meta if "target" in meta and "config" in meta else json.loads((finding_dir.parent.parent / "campaign.json").read_text(encoding="utf-8"))
        target = TargetSpec.from_dict(campaign["target"])
        if target.input_mode == "gui":
            from app.gui_campaign import replay_gui_finding
            return replay_gui_finding(finding_dir)
        timeout = float(campaign["config"]["timeout_seconds"])
        if not target.target_dir.is_dir() or not target.entry_path.is_file():
            raise ValueError("目标目录或入口文件不存在")
        if not validate_entry(target.target_dir, target.entry_path) or timeout <= 0:
            raise ValueError("目标入口或超时配置无效")
        replay_input = finding.minimized_input if finding.minimized_input is not None else finding.original_input
        result = run_target(
            case_id=case_id, input_text=replay_input,
            command=build_command(target.entry_path, target.entry_kind, target.fixed_args),
            input_mode=target.input_mode, timeout_seconds=timeout,
            work_dir=target.entry_path.parent,
        )
        if result.return_code is None and not result.timed_out:
            raise RuntimeError(result.stderr or "目标启动失败")
        kind = classify(result)
        legacy = compute_fingerprint(finding.kind, finding.first_result, legacy=True) == finding.fingerprint
        reproduced = kind == finding.kind and compute_fingerprint(kind, result, legacy=legacy) == finding.fingerprint
        status = "Reproduced" if reproduced else "Not reproduced"
        message = f"{'成功复现' if reproduced else '结果不同'} (kind={kind}, rc={result.return_code})"
    except Exception as exc:
        status, message = "Replay failed", str(exc)

    return save_replay_result(finding_dir, finding, status, message, result)
