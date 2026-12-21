"""
demo_run.py — 无 GUI 命令行演示脚本

对 demo_target/parser_demo.py 运行一次完整的模糊测试 Campaign，
将所有结果保存到 data/runs/ 并打印摘要。
用于演示和课程验收。
"""
import sys
import threading
import time
from pathlib import Path

# 确保 code/ 在路径中
CODE_DIR = Path(__file__).parent
sys.path.insert(0, str(CODE_DIR))

from app.campaign import Campaign
from app.models import CampaignConfig, Finding, TargetSpec
from app.reporter import generate_finding_report, generate_summary_report
from app.storage import RunStorage

DEMO_TARGET = CODE_DIR.parent / "demo_target" / "parser_demo.py"
RUNS_ROOT = CODE_DIR / "data" / "runs"


def main():
    print("=" * 65)
    print("  ProbeFuzz — Windows 控制台程序动态鲁棒性测试平台")
    print("  课程演示运行 (无 GUI 模式)")
    print("=" * 65)

    if not DEMO_TARGET.exists():
        print(f"[ERROR] 找不到演示目标: {DEMO_TARGET}")
        sys.exit(1)

    RUNS_ROOT.mkdir(parents=True, exist_ok=True)
    storage = RunStorage(RUNS_ROOT)

    print(f"\n[INFO] 运行目录: {storage.run_dir}")
    print(f"[INFO] 目标程序: {DEMO_TARGET}")

    target = TargetSpec(
        target_dir=DEMO_TARGET.parent,
        entry_path=DEMO_TARGET,
        entry_kind="python",
        input_mode="stdin",
        fixed_args=[],
    )

    config = CampaignConfig(
        max_cases=200,
        timeout_seconds=5.0,
        random_seed=42,
        confirm_runs=2,
        minimize_budget=20,
        keep_normal_artifacts=False,
    )

    findings = []
    done_event = threading.Event()
    case_count = [0]

    def on_log(msg: str):
        print(msg)

    def on_finding(f: Finding):
        findings.append(f)
        status = "CONFIRMED" if f.is_confirmed else "FLAKY"
        print(f"\n{'='*55}")
        print(f"  [{status}] BUG FOUND: {f.title}")
        print(f"  Kind      : {f.kind}")
        print(f"  Fingerprint: {f.fingerprint[:60]}")
        print(f"  Input     : {repr(f.original_input)[:60]}")
        if f.minimized_input:
            print(f"  Minimized : {repr(f.minimized_input)[:60]}")
        print(f"{'='*55}\n")

        # 生成 HTML 报告
        fd = storage.get_finding_dir(f.finding_id)
        generate_finding_report(f, fd)

    def on_state(state: str):
        print(f"[STATE] → {state}")
        if state in ("finished", "failed", "stopped"):
            done_event.set()

    def on_progress(current: int, total: int):
        case_count[0] = current
        if current % 20 == 0:
            print(f"[PROG ] {current}/{total} cases tested, {len(findings)} bugs found")

    print(f"\n[INFO] 开始模糊测试，最大用例数: {config.max_cases}，随机种子: {config.random_seed}\n")

    campaign = Campaign(
        target=target,
        config=config,
        storage=storage,
        on_log=on_log,
        on_finding=on_finding,
        on_state=on_state,
        on_progress=on_progress,
    )

    campaign.start()
    done_event.wait(timeout=300)

    if campaign.is_running():
        print("[WARN] 超时，强制停止...")
        campaign.stop()
        done_event.wait(timeout=10)

    # 生成汇总报告
    corpus_size = len(campaign._corpus)
    summary_path = storage.run_dir / "summary.html"

    print("\n" + "=" * 65)
    print("  测试完成 — 结果摘要")
    print("=" * 65)
    print(f"  总测试用例 : {case_count[0]}")
    print(f"  发现 Bug   : {len(findings)}")
    print(f"  已确认     : {sum(1 for f in findings if f.is_confirmed)}")
    print(f"  Flaky      : {sum(1 for f in findings if not f.is_confirmed)}")
    print(f"  语料库大小 : {corpus_size}")
    print(f"\n  HTML 报告  : {summary_path}")
    print(f"  运行目录   : {storage.run_dir}")
    print("=" * 65)

    if findings:
        print("\n  Bug 详情:")
        for f in findings:
            status = "[CONFIRMED]" if f.is_confirmed else "[FLAKY]   "
            min_in = repr(f.minimized_input or f.original_input)[:50]
            print(f"    {status} {f.finding_id}: {f.title}")
            print(f"               最小输入: {min_in}")
    else:
        print("\n  [WARN] 未发现 Bug（可增加 max_cases 或更换随机种子）")

    return 0 if findings else 1


if __name__ == "__main__":
    sys.exit(main())
