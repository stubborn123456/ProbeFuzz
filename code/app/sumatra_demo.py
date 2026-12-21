"""Prepare a private copy of the course PDF and a fresh SumatraPDF profile."""
from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from app.discovery import validate_entry
from app.windowing import fixed_secondary_area

READER_NAME = re.compile(r"SumatraPDF(?:-\d+(?:\.\d+){1,3}(?:-(?:32|64|arm64))?)?\.exe", re.I)
COURSE_PDF = Path(__file__).resolve().parents[2] / "output" / "pdf" / "ProbeFuzz-Desktop-Study.pdf"


def reader_entry(folder: Path) -> Path:
    """Only consider executables in the folder explicitly chosen for this example."""
    choices = [p for p in folder.iterdir() if READER_NAME.fullmatch(p.name)
               and p.is_file() and not p.is_symlink() and validate_entry(folder, p)]
    if len(choices) != 1:
        raise ValueError("请选只含一个 SumatraPDF 阅读器入口的目录，例如解压后的便携版目录。请勿选择安装程序。")
    return choices[0].resolve()


def reader_work_area():
    """The reader's WindowPos uses physical coordinates, even for a scaled Tk host."""
    return fixed_secondary_area(physical=True)


def reader_settings(area):
    settings = [
        "UiLanguage = cn", "WindowState = 1", "RememberOpenedFiles = false",
        "RememberStatePerDocument = false", "ReuseInstance = false", "RestoreSession = false",
        "CheckForUpdates = false", "ShowToolbar = true", "ShowToc = false", "ShowStartPage = false",
        "UseTabs = false", "DefaultDisplayMode = single page", "DefaultZoom = 80", "ZoomIncrement = 25",
    ]
    if area:
        left, top, right, bottom = area
        width, height = min(1380, right - left - 64), min(1480, bottom - top - 48)
        if width < 740 or height < 520:
            raise ValueError("副屏工作区太小，无法完整显示阅读器工具栏。")
        x, y = (left + right - width) // 2, (top + bottom - height) // 2
        settings.append(f"WindowPos = {x} {y} {width} {height}")
    return "\n".join(settings) + "\n"


@dataclass(frozen=True)
class ReaderSession:
    entry: Path
    folder: Path
    source: Path
    area: tuple | None

    @classmethod
    def new(cls, entry, root):
        return cls(entry, root / uuid4().hex, COURSE_PDF, reader_work_area())

    @property
    def document(self):
        return self.folder / "课程实验 Report.pdf"

    @property
    def arguments(self):
        return ["-appdata", str(self.folder), "-new-window", "-view", "single page",
                "-page", "1", "-zoom", "80", str(self.document)]

    @property
    def command_line(self):
        return subprocess.list2cmdline(self.arguments)

    def prepare(self):
        """Write only after confirmation. Never overwrite another launch's profile."""
        if not self.source.is_file():
            raise FileNotFoundError(f"缺少随项目提供的两页 PDF：{self.source}")
        if reader_work_area() != self.area:
            raise ValueError("显示器工作区已变化，请重新载入 SumatraPDF 示例。")
        settings = reader_settings(self.area)
        self.folder.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(self.source, self.document)
        (self.folder / "SumatraPDF-settings.txt").write_text(settings, encoding="utf-8")
