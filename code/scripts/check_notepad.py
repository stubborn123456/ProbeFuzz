"""Opt-in Notepad++ desktop exercise. All test documents are generated in a new directory."""
import argparse
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))


def main():
    from app.notepad_check import NotepadExperiment, editor_work_area
    from app.notepad_files import LANGUAGES, STATUS, entry_path

    parser = argparse.ArgumentParser(description="在两次独立的 Notepad++ 运行中编辑、保存并只读重开课程文档。")
    parser.add_argument("directory", type=Path, help="可信的 Notepad++ 程序目录")
    parser.add_argument("--language", choices=LANGUAGES, default="zh-cn", help="测试实例的界面语言")
    parser.add_argument("--require-secondary", action="store_true", help="无副屏时不启动编辑器")
    parser.add_argument("--demo", action="store_true", help="每个界面步骤结束后停顿，便于观察")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("需要 Windows。")
    area = editor_work_area()
    if args.require_secondary and not area:
        parser.error("未检测到副屏，未启动编辑器。")

    def report(phase, status, detail):
        print(f"{phase:10s}　{STATUS[status]}　{detail}", flush=True)

    try:
        entry = entry_path(args.directory, args.language)
        job = NotepadExperiment(entry.parent, CODE / "data", language=args.language, area=area,
                                demo=args.demo, on_stage=report)
        data = job.run()
        print(f"验证报告　{job.folder / 'index.html'}")
        return 0 if data["status"] == "passed" else 1
    except (ValueError, OSError) as exc:
        print(f"未完成　{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
