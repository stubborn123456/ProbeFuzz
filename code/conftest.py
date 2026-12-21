"""
conftest.py — pytest 根配置

确保 code/ 目录在 sys.path 中，使得 `import app.*` 在所有测试中正常工作。
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

# code/ 目录
CODE_DIR = Path(__file__).parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))


@pytest.fixture(scope="session")
def student_project(tmp_path_factory):
    """Build the standalone Windows target from a clean copy, never a user's local binary."""
    if sys.platform != "win32":
        pytest.skip("StudentManager uses Windows Presentation Foundation")
    root = tmp_path_factory.mktemp("student") / "测试 project"
    app = root / "StudentManager"
    shutil.copytree(CODE_DIR.parent / "StudentManager", app, ignore=shutil.ignore_patterns("bin", "obj"))
    shutil.copytree(CODE_DIR / "scenarios", root / "code" / "scenarios")
    result = subprocess.run([os.environ["COMSPEC"], "/d", "/c", "build.cmd"], cwd=app,
                            capture_output=True, timeout=60)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert (app / "bin" / "StudentManager.exe").is_file()
    return root
