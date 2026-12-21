"""Opt-in desktop check for a user-selected SumatraPDF portable directory."""
import argparse
import json
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))


def check(directory, require_secondary):
    from app.gui_campaign import GuiCampaign, GuiConfig
    from app.gui_scenarios import load_scenario
    from app.models import TargetSpec
    from app.report_library import read_record, verify_run
    from app.storage import RunStorage
    from app.sumatra_demo import ReaderSession, reader_entry

    entry = reader_entry(directory)
    session = ReaderSession.new(entry, CODE / "data" / "reader")
    if require_secondary and session.area is None:
        raise ValueError("未检测到副屏，未启动阅读器。")
    case = load_scenario(CODE / "scenarios" / "sumatra-navigation.json")
    target = TargetSpec(entry.parent, entry, "exe", "gui", session.arguments)
    config = GuiConfig(max_steps=len(case.steps), close_window=True)
    print(f"阅读器　{entry}\n文档　{session.document}\n窗口　{session.area or '单屏'}")
    session.prepare()
    storage = RunStorage(CODE / "data" / "runs")
    campaign = GuiCampaign(target, config, storage, scenario=case)
    campaign.run()
    folder = storage.run_dir
    print(f"详细记录　{folder}")
    data = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    for row in data.get("step_results", []):
        reading = "" if row["expected"] is None else f'　预期 {row["expected"]!r}　实测 {row["actual"]!r}'
        print(f'{row["step"]:02d}　{row["op"]:<13}　{row["status"]}{reading}')
    print(f'报告　{folder / "summary.html"}')
    verify_run(read_record(folder))
    if data.get("scenario_status") != "passed" or data["checks_passed"] != 7 or data["findings"]:
        print(data.get("error") or "阅读用例未全部通过，请查看报告。")
        return 1
    events = (folder / "gui_events.jsonl").read_text(encoding="utf-8").splitlines()
    if not any(e["kind"] == "window_closed" and e["pid"] == data["pid"] and e["return_code"] == 0
               for e in map(json.loads, events)):
        print("用例通过，但未确认阅读器按关闭请求正常退出。")
        return 1
    print("双页阅读与缩放通过，7 项断言符合预期，阅读器正常关闭。")
    return 0


def main():
    parser = argparse.ArgumentParser(description="运行 SumatraPDF 便携版的双页阅读用例，需要交互式 Windows 桌面。")
    parser.add_argument("directory", type=Path, help="你确认可信的 SumatraPDF 便携版解压目录")
    parser.add_argument("--require-secondary", action="store_true", help="没有副屏时停止，不在主屏启动")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("需要 Windows 桌面。")
    try:
        return check(args.directory.resolve(), args.require_secondary)
    except (OSError, ValueError) as exc:
        print(f"检查未完成　{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
