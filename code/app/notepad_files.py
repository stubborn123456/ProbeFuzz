"""Small, deterministic Notepad++ documents. All paths are owned by one new experiment."""
from __future__ import annotations

import codecs
import hashlib
from pathlib import Path

from app.discovery import validate_entry
from app.windowing import secondary_bounds

FILES = ("01 课程笔记.txt", "02 编码验证.txt", "03 复习记录.txt")
LANGUAGES = {"zh-cn": "简体中文", "en": "English"}
STATUS = {"waiting": "待验证", "running": "验证中", "passed": "通过", "mismatch": "结果不符",
          "incomplete": "未完成", "crashed": "目标崩溃", "stopped": "已停止"}
PHASES = (("edit", "编辑、转换并保存"), ("bytes", "逐字节核对磁盘文件"),
          ("reopen", "新进程只读重开"), ("unchanged", "再次核对文件与原件"))
PLAN = {"edit": (30, 17), "reopen": (11, 9)}  # Steps and assertions in each bundled case.
STEPS = sum(pair[0] for pair in PLAN.values())
CHECKS = sum(pair[1] for pair in PLAN.values())
COMPARISONS = 2 * len(FILES)


class FileDifference(ValueError):
    """A supplied or saved document has unexpected bytes or structure."""


def entry_path(folder: Path, language: str) -> Path:
    if language not in LANGUAGES:
        raise ValueError("请选择简体中文或英文界面。")
    folder = folder.resolve()
    entry = folder / "notepad++.exe"
    if not entry.is_file() or entry.is_symlink() or not validate_entry(folder, entry):
        raise ValueError("请选择包含 notepad++.exe 的程序目录。")
    if language == "zh-cn" and not (folder / "localization/chineseSimplified.xml").is_file():
        raise ValueError("缺少简体中文语言文件。请保留便携版的 localization 目录，或选择 English。")
    return entry


def examples():
    return {
        FILES[0]: "ProbeFuzz Demo 2026\r\n软件测试 · 学号 A-01\r\nhello World ✔".encode(),
        FILES[1]: "资料 Beta\n第二行 12\n中文 😃".encode("utf-8-sig"),
        FILES[2]: codecs.BOM_UTF16_LE + "复习 C\r\nfinal 97 分".encode("utf-16-le"),
    }


def expected():
    # Store independent expected content. The file under test is always written by Notepad++.
    return {
        FILES[0]: "PROBEFUZZ DEMO 2026\n软件测试 · 学号 A-01\nHELLO WORLD ✔".encode(),
        FILES[1]: codecs.BOM_UTF16_LE + "资料 Beta\r\n第二行 12\r\n中文 😃".encode("utf-16-le"),
        FILES[2]: "复习 C\r\nfinal 97 分".encode("utf-8-sig"),
    }


def describe(data: bytes) -> dict:
    label, codec = ("UTF-16 LE BOM", "utf-16") if data.startswith(codecs.BOM_UTF16_LE) else (
        ("UTF-8-BOM", "utf-8-sig") if data.startswith(codecs.BOM_UTF8) else ("UTF-8", "utf-8"))
    try:
        text = data.decode(codec)
    except UnicodeError:
        label, text, ending = "无法按预期解码", None, "未知"
    else:
        crlf = text.count("\r\n")
        kinds = [name for name, count in (("CRLF", crlf), ("LF", text.count("\n") - crlf),
                                           ("CR", text.count("\r") - crlf)) if count]
        ending = "+".join(kinds) or "无"
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "encoding": label, "eol": ending, "text": text}


def summary(files):
    return {name: describe(data) for name, data in files.items()}


def read_documents(folder):
    if (not folder.is_dir() or folder.is_symlink() or getattr(folder, "is_junction", lambda: False)()
            or {p.name for p in folder.iterdir()} != set(FILES)):
        raise FileDifference("目录中的文件清单与预期的三份样本不符。")
    result = {}
    for name in FILES:
        path = folder / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 4096:
            raise FileDifference(f"{name} 的类型或大小与课程样本不符。")
        result[name] = path.read_bytes()
    return result


def compare(reference, actual):
    if set(reference) != set(actual):
        raise FileDifference("文档清单不同。")
    for name in reference:
        a, b = reference[name], actual[name]
        if a != b:
            index = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            raise FileDifference(f"{name} 第 {index + 1} 字节起不同，期望 {len(a)} 字节，实际 {len(b)} 字节。")


def arguments(settings: Path, documents: Path, language: str, readonly: bool, area):
    """Start with no shared session. The last command-line file is the active tab."""
    position = ""
    args = ["-multiInst", "-nosession", "-noPlugin", "-L" + language]
    if area is not None:
        secondary_bounds(area)  # Check minimum size before launching.
        left, top, right, bottom = area
        width, height = min(1240, right - left - 80), min(800, bottom - top - 80)
        x, y = (left + right - width) // 2, (top + bottom - height) // 2
        position = (f'<GUIConfig name="AppPosition" x="{x}" y="{y}" width="{width}" '
                    f'height="{height}" isMaximized="no" />')
        if x >= 0 and y >= 0:
            args.extend([f"-x{x}", f"-y{y}"])
    config = ('<?xml version="1.0" encoding="UTF-8" ?>\n<NotepadPlus><GUIConfigs>' + position +
              '<GUIConfig name="RememberLastSession">no</GUIConfig>'
              '<GUIConfig name="Backup" action="0" isSnapshotMode="no" />'
              '<GUIConfig name="noUpdate">yes</GUIConfig>'
              '<GUIConfig name="DarkMode" enable="no" /></GUIConfigs></NotepadPlus>')
    settings.mkdir(parents=True, exist_ok=False)
    (settings / "config.xml").write_text(config, encoding="utf-8")
    args.append("-settingsDir=" + str(settings))
    if readonly:
        args.append("-ro")
    return [*args, *(str(documents / name) for name in reversed(FILES))]
