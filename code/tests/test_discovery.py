"""
test_discovery.py — 目标发现模块单元测试
"""
import sys
from pathlib import Path
import tempfile
import os

# 确保 code/ 目录在路径中
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from app.discovery import scan_directory, validate_entry, build_command


@pytest.fixture
def tmp_target(tmp_path):
    """创建一个临时目录，包含各类型入口文件。"""
    (tmp_path / "app.py").write_text("print('hello')")
    (tmp_path / "run.bat").write_text("@echo off\necho hello")
    (tmp_path / "tool.exe").write_bytes(b"MZ")
    (tmp_path / "helper.cmd").write_text("@echo off")
    # 在 .git 子目录中放一个 py 文件（应被忽略）
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "hook.py").write_text("print('git hook')")
    # 在 .venv 中放文件（应被忽略）
    venv_dir = tmp_path / ".venv"
    venv_dir.mkdir()
    (venv_dir / "activate.py").write_text("")
    return tmp_path


def test_scan_finds_py(tmp_target):
    results = scan_directory(tmp_target)
    kinds = {p.name: k for p, k in results}
    assert "app.py" in kinds
    assert kinds["app.py"] == "python"


def test_scan_finds_bat(tmp_target):
    results = scan_directory(tmp_target)
    kinds = {p.name: k for p, k in results}
    assert "run.bat" in kinds
    assert kinds["run.bat"] == "batch"


def test_scan_finds_exe(tmp_target):
    results = scan_directory(tmp_target)
    kinds = {p.name: k for p, k in results}
    assert "tool.exe" in kinds
    assert kinds["tool.exe"] == "exe"


def test_scan_finds_cmd(tmp_target):
    results = scan_directory(tmp_target)
    kinds = {p.name: k for p, k in results}
    assert "helper.cmd" in kinds
    assert kinds["helper.cmd"] == "batch"


def test_scan_ignores_git(tmp_target):
    results = scan_directory(tmp_target)
    names = [p.name for p, _ in results]
    assert "hook.py" not in names


def test_scan_ignores_venv(tmp_target):
    results = scan_directory(tmp_target)
    names = [p.name for p, _ in results]
    assert "activate.py" not in names


def test_validate_entry_inside(tmp_target):
    entry = tmp_target / "app.py"
    assert validate_entry(tmp_target, entry) is True


def test_validate_entry_outside(tmp_target, tmp_path):
    # 另一个临时目录中的文件，不在 tmp_target 内
    other = tmp_path.parent / "other_file.py"
    other.write_text("")
    assert validate_entry(tmp_target, other) is False


def test_build_command_python(tmp_target):
    entry = tmp_target / "app.py"
    cmd = build_command(entry, "python", [])
    assert cmd[0] == sys.executable
    assert str(entry) in cmd


def test_build_command_batch(tmp_target):
    entry = tmp_target / "run.bat"
    cmd = build_command(entry, "batch", [])
    assert "cmd.exe" in cmd
    assert "/d" in cmd
    assert str(entry) in cmd


def test_build_command_exe(tmp_target):
    entry = tmp_target / "tool.exe"
    cmd = build_command(entry, "exe", ["--flag"])
    assert cmd[0] == str(entry)
    assert "--flag" in cmd
