"""
discovery.py — 目标程序发现模块

扫描用户指定目录，找出可执行入口文件（.exe / .py / .bat / .cmd）。
安全检查：解析路径后确认入口文件仍在目标目录内，防止通过符号链接或相对路径跳出。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Tuple

# 需要忽略的目录名
IGNORE_DIRS = {".git", ".venv", "node_modules", "__pycache__", "data"}

# 支持的后缀
SUPPORTED_SUFFIXES = {".exe", ".py", ".bat", ".cmd"}


def parse_fixed_args(line: str) -> List[str]:
    """Round-trip a Windows argument list, including quoted filenames and empty strings."""
    if any(c in line for c in "\0\r\n"):
        raise ValueError("固定参数必须是单行文本。")
    if not line.strip():
        return []
    if sys.platform != "win32":
        import shlex
        return shlex.split(line)
    import ctypes
    from ctypes import wintypes
    parse = ctypes.WinDLL("shell32", use_last_error=True).CommandLineToArgvW
    parse.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int))
    parse.restype = ctypes.POINTER(wintypes.LPWSTR)
    release = ctypes.WinDLL("kernel32").LocalFree
    release.argtypes = (ctypes.c_void_p,)
    release.restype = ctypes.c_void_p
    count = ctypes.c_int()
    # The first token follows special Windows executable-name rules.
    argv = parse("app.exe " + line, ctypes.byref(count))
    if not argv:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return argv[1:count.value]
    finally:
        release(argv)


def _should_ignore(path: Path) -> bool:
    """判断某个目录是否在忽略列表中（按目录名匹配）。"""
    for part in path.parts:
        if part in IGNORE_DIRS:
            return True
    return False


def scan_directory(target_dir: Path) -> List[Tuple[Path, str]]:
    """
    递归扫描目标目录，返回 (entry_path, entry_kind) 的列表。

    entry_kind:
      - "python"  : .py 文件
      - "batch"   : .bat / .cmd 文件
      - "exe"     : .exe 文件

    结果按路径排序以确保稳定性。
    """
    target_dir = target_dir.resolve()
    candidates: List[Tuple[Path, str]] = []

    for path in target_dir.rglob("*"):
        # 跳过被忽略的子目录
        try:
            rel = path.relative_to(target_dir)
        except ValueError:
            continue
        if _should_ignore(rel):
            continue

        if not path.is_file():
            continue

        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            continue

        # 解析真实路径后再次确认仍在目标目录内（防止符号链接逃逸）
        try:
            resolved = path.resolve()
            resolved.relative_to(target_dir)  # 若跳出则抛出 ValueError
        except ValueError:
            continue

        if suffix == ".py":
            kind = "python"
        elif suffix in (".bat", ".cmd"):
            kind = "batch"
        else:
            kind = "exe"

        candidates.append((resolved, kind))

    candidates.sort(key=lambda x: x[0])
    return candidates


def build_command(entry_path: Path, entry_kind: str, fixed_args: List[str]) -> List[str]:
    """
    根据入口类型构造启动命令列表（禁止 shell=True）。

    - python : [sys.executable, str(entry_path)] + fixed_args
    - batch  : ["cmd.exe", "/d", "/s", "/c", str(entry_path)] + fixed_args
    - exe    : [str(entry_path)] + fixed_args
    """
    entry_str = str(entry_path)
    if entry_kind == "python":
        return [sys.executable, entry_str] + fixed_args
    elif entry_kind == "batch":
        return ["cmd.exe", "/d", "/s", "/c", entry_str] + fixed_args
    elif entry_kind == "exe":
        return [entry_str] + fixed_args
    else:
        raise ValueError(f"Unknown entry_kind: {entry_kind!r}")


def validate_entry(target_dir: Path, entry_path: Path) -> bool:
    """
    安全检查：确认 entry_path 解析后仍在 target_dir 内部。
    返回 True 表示合法，False 表示非法（跳出目录）。
    """
    target_dir = target_dir.resolve()
    try:
        entry_path.resolve().relative_to(target_dir)
        return True
    except ValueError:
        return False
