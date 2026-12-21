"""
test_campaign.py — Campaign 集成测试

使用 demo_target/parser_demo.py 运行一个小型 campaign，
验证最终至少发现一个稳定的 unhandled_exception。
"""
import sys
import re
import time
import threading
import shutil
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from app.campaign import Campaign
from app.models import CampaignConfig, TargetSpec, Finding
from app.storage import RunStorage

DEMO_TARGET = Path(__file__).parent.parent.parent / "demo_target" / "parser_demo.py"


@pytest.mark.skipif(not DEMO_TARGET.exists(), reason="demo_target/parser_demo.py 不存在")
def test_campaign_finds_overflow():
    """运行小型 campaign，应能发现 OverflowError。"""
    tmp_dir = Path(tempfile.mkdtemp())
    try:
        runs_root = tmp_dir / "runs"
        storage = RunStorage(runs_root)

        target = TargetSpec(
            target_dir=DEMO_TARGET.parent,
            entry_path=DEMO_TARGET,
            entry_kind="python",
            input_mode="stdin",
            fixed_args=[],
        )
        config = CampaignConfig(
            max_cases=150,          # 足够多以确保触发
            timeout_seconds=5.0,
            random_seed=42,
            confirm_runs=2,
            minimize_budget=15,
        )

        findings: list = []
        done_event = threading.Event()

        def on_finding(f: Finding):
            findings.append(f)

        def on_state(state: str):
            if state in ("finished", "failed", "stopped"):
                done_event.set()

        campaign = Campaign(
            target=target,
            config=config,
            storage=storage,
            on_finding=on_finding,
            on_state=on_state,
        )
        campaign.start()

        # 最多等 150 秒
        done_event.wait(timeout=150)
        if campaign.is_running():
            campaign.stop()
            done_event.wait(timeout=10)

        # 验证：至少一个 confirmed unhandled_exception
        confirmed = [f for f in findings if f.is_confirmed and f.kind == "unhandled_exception"]
        assert len(confirmed) >= 1, (
            f"应至少找到一个 confirmed unhandled_exception，"
            f"实际 findings: {[(f.kind, f.is_confirmed) for f in findings]}"
        )

        # 验证最小化输入包含触发边界的数字
        for f in confirmed:
            if f.minimized_input:
                nums = [int(m) for m in re.findall(r'-?\d+', f.minimized_input)]
                is_overflow = any(n > 2147483647 or n < -2147483648 for n in nums)
                assert is_overflow, \
                    f"最小化输入应包含超出 INT32 范围的数字: {f.minimized_input!r}"
            break

    finally:
        # 等待后台线程结束再清理，避免文件锁冲突
        time.sleep(0.5)
        shutil.rmtree(tmp_dir, ignore_errors=True)
