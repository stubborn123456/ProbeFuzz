"""Opt-in 7-Zip course experiment. Run from code/ with an explicit target directory."""
import argparse
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))


def main():
    from app.archive_check import ArchiveExperiment, RESULT, check_directory
    from app.windowing import secondary_work_area

    parser = argparse.ArgumentParser(description="运行 7-Zip 压缩、浏览与还原测试，所有样本由平台生成。")
    parser.add_argument("directory", type=Path, help="你确认可信的 7-Zip 程序目录")
    parser.add_argument("--files-only", action="store_true", help="仅运行后台文件测试，不打开文件管理器")
    parser.add_argument("--require-secondary", action="store_true", help="未检测到副屏时停止")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("需要 Windows。")
    area = secondary_work_area()
    if args.require_secondary and not area:
        parser.error("未检测到副屏，未启动 7-Zip。")

    def progress(key, status, message):
        print(f"{key:10s}　{RESULT[status]}　{message}", flush=True)

    try:
        folder = check_directory(args.directory, not args.files_only)
        job = ArchiveExperiment(folder, CODE / "data", with_gui=not args.files_only, area=area, on_update=progress)
        result = job.run()
        observation = result["stages"]["browse"].get("observation", {})
        if observation.get("different"):
            print(f'兼容性观察　列表选中 {len(observation["selected"])} 项，状态栏显示“{observation["status_bar"]}”。')
        print(f"验证报告　{job.folder / 'index.html'}")
        return 0 if result["status"] == "passed" else 1
    except (ValueError, OSError) as exc:
        print(f"未完成　{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
