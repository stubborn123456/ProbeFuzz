"""
check_project.py — 项目完整性检查脚本

检查关键文件是否存在、依赖是否可导入、demo target 是否可运行，
并通过集成测试对 demo target 执行一次 campaign 验证发现能力。
"""
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent  # probe-fuzz/
CODE = ROOT / "code"
STUDENTS = ROOT / "StudentManager"
sys.path.insert(0, str(CODE))

REQUIRED_FILES = [
    ROOT / "README.md",
    ROOT / "LICENSE",
    ROOT / ".gitignore",
    CODE / "main.py",
    CODE / "ProbeFuzz.cmd",
    CODE / "pytest.ini",
    CODE / "app" / "__init__.py",
    CODE / "app" / "models.py",
    CODE / "app" / "discovery.py",
    CODE / "app" / "executor.py",
    CODE / "app" / "classifier.py",
    CODE / "app" / "mutation.py",
    CODE / "app" / "corpus.py",
    CODE / "app" / "minimizer.py",
    CODE / "app" / "storage.py",
    CODE / "app" / "campaign.py",
    CODE / "app" / "gui_campaign.py",
    CODE / "app" / "gui_combo.py",
    CODE / "app" / "gui_scenarios.py",
    CODE / "app" / "gui_results.py",
    CODE / "app" / "gui_html.py",
    CODE / "app" / "report_library.py",
    CODE / "app" / "report_brief.py",
    CODE / "app" / "ui_reports.py",
    CODE / "app" / "gradebook_comparison.py",
    CODE / "app" / "compare_report.py",
    CODE / "app" / "ui_comparison.py",
    CODE / "app" / "scenario_editor.py",
    CODE / "app" / "sumatra_demo.py",
    CODE / "scripts" / "check_sumatra.py",
    CODE / "scenarios" / "sumatra-navigation.json",
    CODE / "tests" / "test_sumatra_demo.py",
    CODE / "app" / "archive_check.py",
    CODE / "app" / "archive_driver.py",
    CODE / "app" / "archive_report.py",
    CODE / "app" / "ui_archive.py",
    CODE / "scripts" / "check_7zip.py",
    CODE / "scenarios" / "7zip-browse.json",
    CODE / "tests" / "test_archive_check.py",
    CODE / "app" / "notepad_files.py",
    CODE / "app" / "notepad_driver.py",
    CODE / "app" / "notepad_check.py",
    CODE / "app" / "notepad_report.py",
    CODE / "app" / "ui_notepad.py",
    CODE / "scripts" / "check_notepad.py",
    CODE / "scenarios" / "notepad-edit.json",
    CODE / "scenarios" / "notepad-reopen.json",
    CODE / "tests" / "test_notepad_check.py",
    CODE / "app" / "windows_crash_events.py",
    CODE / "scenarios" / "gradebook.json",
    CODE / "scenarios" / "gradebook-empty-average.json",
    CODE / "scenarios" / "gradebook-comparison.json",
    CODE / "scenarios" / "editor-student.json",
    *(CODE / "scenarios" / f"verify-{app}-{variant}.json" for app in ("gradebook", "student")
      for variant in ("assertion", "missing")),
    CODE / "app" / "reporter.py",
    CODE / "app" / "replay.py",
    CODE / "app" / "ui.py",
    CODE / "app" / "ui_editor.py",
    CODE / "app" / "ui_editor_layout.py",
    CODE / "app" / "ui_layout.py",
    CODE / "app" / "ui_theme.py",
    CODE / "app" / "windowing.py",
    CODE / "app" / "presentation.py",
    CODE / "tests" / "test_ui_workspace.py",
    CODE / "tests" / "test_gradebook_comparison.py",
    CODE / "tests" / "test_gui_reports.py",
    CODE / "tests" / "test_scenario_editor.py",
    CODE / "tests" / "test_gui_combo.py",
    CODE / "tests" / "test_student_manager.py",
    CODE / "tests" / "test_windowing.py",
    CODE / "requirements.txt",
    ROOT / "demo_target" / "parser_demo.py",
    ROOT / "demo_target" / "gui_demo.py",
    ROOT / "demo_target" / "gradebook.py",
    ROOT / "demo_target" / "gradebook_fixed.py",
    ROOT / "video" / "README.md",
    CODE / "scripts" / "check_submission.py",
    CODE / "tests" / "test_submission.py",
    *(ROOT / "video" / name for name in (
        "index.html", "demo.mp4", "demo.srt", "poster.jpg", "brief.html", "evidence.json",
    )),
    ROOT / "prompt" / "index.html",
    ROOT / "prompt" / "transcripts" / "index.json",
    ROOT / "docs" / "SUBMISSION.md",
    ROOT / "prompt" / "00_master_prompt.md",
    ROOT / "prompt" / "README.md",
    ROOT / "docs" / "architecture.md",
    ROOT / "docs" / "testing.md",
    ROOT / "docs" / "PROGRESS.md",
    ROOT / "docs" / "ROADMAP.md",
    ROOT / "docs" / "CHANGELOG.md",
    ROOT / "docs" / "TEST_RESULTS.md",
    ROOT / "docs" / "HANDOVER.md",
    ROOT / "docs" / "comparison.md",
    ROOT / "docs" / "reports.md",
    ROOT / "docs" / "reports" / "desktop-brief.html",
    ROOT / "docs" / "sumatra.md",
    ROOT / "docs" / "reports" / "sumatra-brief.html",
    ROOT / "docs" / "reports" / "sumatra-study.html",
    ROOT / "docs" / "7zip.md",
    ROOT / "docs" / "reports" / "7zip-brief.html",
    ROOT / "docs" / "reports" / "7zip-study.html",
    ROOT / "prompt" / "14_round09b.md",
    ROOT / "docs" / "notepad.md",
    ROOT / "docs" / "reports" / "notepad-brief.html",
    ROOT / "docs" / "reports" / "notepad-study.html",
    ROOT / "prompt" / "15_round09c.md",
    *(ROOT / "docs" / "images" / f"notepad-{item}.png" for item in ("uppercase", "readonly", "passed", "control")),
    *(ROOT / "docs" / "images" / f"7zip-{item}.png" for item in ("root", "inside", "passed", "control")),
    ROOT / "output" / "pdf" / "ProbeFuzz-Desktop-Study.pdf",
    *(ROOT / "docs" / "images" / f"sumatra-{item}.png" for item in ("page1", "page2", "zoom", "passed", "control")),
    STUDENTS / "README.md",
    STUDENTS / "build.cmd",
    STUDENTS / "Start.cmd",
    STUDENTS / "Demo.cmd",
    STUDENTS / "sample.csv",
    STUDENTS / "tests" / "DomainTests.cs",
    STUDENTS / "tests" / "StudentGestures.cs",
    *(STUDENTS / "src" / source for source in (
        "Domain.cs", "Storage.cs", "Program.cs", "MainView.cs", "Analysis.cs", "Dialogs.cs", "WindowLayout.cs",
        "Theme.xaml", "Main.xaml", "Editor.xaml", "Confirm.xaml", "Transfer.xaml",
    )),
    *(CODE / "scenarios" / f"student-{name}.json" for name in (
        "enroll", "analysis", "validation", "archive", "import", "scores",
    )),
]

REQUIRED_DIRS = [
    CODE / "tests",
    STUDENTS / "src",
    STUDENTS / "tests",
    ROOT / "docs",
    ROOT / "prompt",
    ROOT / "video",
]

errors = []
warnings = []


def check(condition: bool, msg: str, is_warning=False):
    if not condition:
        if is_warning:
            warnings.append(f"  WARN  {msg}")
        else:
            errors.append(f"  FAIL  {msg}")
    else:
        print(f"  OK    {msg}")


print("=" * 60)
print("ProbeFuzz 项目完整性检查")
print("=" * 60)

# ── 1. 文件检查 ──
print("\n[1] 必要文件检查")
for f in REQUIRED_FILES:
    check(f.is_file() and f.stat().st_size > 0, str(f.relative_to(ROOT)))

print("\n[2] 必要目录检查")
for d in REQUIRED_DIRS:
    check(d.exists() and d.is_dir(), str(d.relative_to(ROOT)))

# ── 2. 依赖导入 ──
print("\n[3] 模块导入检查")
modules = [
    "app.models", "app.discovery", "app.executor", "app.classifier",
    "app.mutation", "app.corpus", "app.minimizer", "app.storage",
    "app.campaign", "app.gui_campaign", "app.gui_combo", "app.gui_scenarios", "app.windows_crash_events",
    "app.reporter", "app.replay", "app.presentation", "app.ui_theme", "app.ui_layout", "app.ui", "app.windowing",
    "app.scenario_editor", "app.ui_editor_layout", "app.ui_editor", "app.sumatra_demo",
    "app.archive_check", "app.archive_driver", "app.archive_report", "app.ui_archive",
    "app.notepad_files", "app.notepad_driver", "app.notepad_check", "app.notepad_report", "app.ui_notepad",
    "app.gradebook_comparison", "app.compare_report", "app.ui_comparison",
    "app.gui_results", "app.gui_html", "app.report_library", "app.report_brief", "app.ui_reports",
]
for mod in modules:
    try:
        __import__(mod)
        print(f"  OK    import {mod}")
    except Exception as e:
        errors.append(f"  FAIL  import {mod}: {e}")

# ── 3. Demo target 基本运行 ──
print("\n[4] Demo Target 基本运行测试")
demo = ROOT / "demo_target" / "parser_demo.py"
if demo.exists():
    try:
        r = subprocess.run(
            [sys.executable, str(demo)],
            input="parse --limit 5\n",
            capture_output=True, text=True, timeout=10,
        )
        check(r.returncode == 0, f"demo_target 正常退出 (rc={r.returncode})")
    except Exception as e:
        errors.append(f"  FAIL  demo_target 运行失败: {e}")

    # 验证 overflow 触发
    try:
        r2 = subprocess.run(
            [sys.executable, str(demo)],
            input="parse --limit 2147483648\n",
            capture_output=True, text=True, timeout=10,
        )
        check("OverflowError" in r2.stderr, "demo_target 正确触发 OverflowError")
    except Exception as e:
        errors.append(f"  FAIL  demo_target overflow 测试失败: {e}")

# ── 4. pytest ──
print("\n[5] 非桌面测试 (pytest, 控制台 Campaign 集成测试在下一步单独运行)")
try:
    r = subprocess.run(
        [sys.executable, "-m", "pytest", str(CODE / "tests"),
         "-x", "-q", "--ignore", str(CODE / "tests" / "test_campaign.py"),
         "-m", "not desktop", "--strict-markers",
         "--tb=short"],
        capture_output=True, text=True, timeout=120, cwd=str(CODE),
    )
    print(r.stdout[-2000:] if len(r.stdout) > 2000 else r.stdout)
    if r.returncode != 0:
        errors.append("  FAIL  pytest 有失败用例")
    else:
        print("  OK    所选非桌面测试通过")
except Exception as e:
    errors.append(f"  FAIL  pytest 运行失败: {e}")

print("\n[6] Demo Campaign 集成测试")
try:
    r = subprocess.run(
        [sys.executable, "-m", "pytest", str(CODE / "tests" / "test_campaign.py"), "-q", "--tb=short"],
        capture_output=True, text=True, timeout=180, cwd=str(CODE),
    )
    print(r.stdout[-2000:])
    check(r.returncode == 0, "Demo Campaign 集成测试通过")
except Exception as e:
    errors.append(f"  FAIL  Demo Campaign 集成测试失败: {e}")

# ── 汇总 ──
print("\n" + "=" * 60)
if warnings:
    print("警告:")
    for w in warnings:
        print(w)
if errors:
    print(f"\n[FAIL] 检查失败，共 {len(errors)} 项错误:")
    for e in errors:
        print(e)
    sys.exit(1)
else:
    print("[OK] 项目自检通过。桌面交互、录像播放和对话来源请按交付说明单独核对。")
