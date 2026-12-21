"""Integrity checks against real release artifacts and disposable, damaged copies."""

import json
import shutil

import pytest

from scripts import check_submission as verify


def test_course_snapshot():
    assert verify.check_video(verify.ROOT)
    assert verify.check_transcripts(verify.ROOT)


def test_reject_changed_video(tmp_path):
    target = tmp_path / "video"
    shutil.copytree(verify.ROOT / "video", target)
    with (target / "demo.mp4").open("r+b") as f:
        f.seek(-1, 2)
        last = f.read(1)
        f.seek(-1, 2)
        f.write(bytes([last[0] ^ 1]))
    with pytest.raises(ValueError, match="demo.mp4"):
        verify.check_video(tmp_path)


def test_reject_subtitle_overlap():
    root = verify.ROOT / "video"
    srt = verify.text(root / "demo.srt")
    start = srt.split("\n\n")[1].splitlines()[1].split(" --> ")[0]
    broken = srt.replace(start + " --> ", "00:00:00,001 --> ", 1)
    with pytest.raises(ValueError, match="不连续"):
        verify.subtitles(broken, verify.text(root / "index.html"), verify.data(root / "evidence.json")["media"])


def test_reject_missing_attachment(tmp_path):
    target = tmp_path / "prompt"
    shutil.copytree(verify.ROOT / "prompt", target, ignore=shutil.ignore_patterns("private", "*.png"))
    with pytest.raises(ValueError, match="缺失"):
        verify.check_transcripts(tmp_path)


def test_reject_changed_message_even_with_new_markdown_hash(tmp_path):
    target = tmp_path / "prompt"
    shutil.copytree(verify.ROOT / "prompt", target, ignore=shutil.ignore_patterns("private"))
    index_path = target / "transcripts" / "index.json"
    index = verify.data(index_path)
    entry = index["sections"][0]
    chapter = index_path.parent / entry["file"]
    chapter.write_text(verify.text(chapter).replace("~~~text\n", "~~~text\nEXTRA ", 1), encoding="utf-8")
    entry["sha256"] = verify.sha256(chapter)
    index_path.write_text(json.dumps(index), encoding="utf-8")
    with pytest.raises(ValueError, match="正文不符"):
        verify.check_transcripts(tmp_path)


def test_reject_out_of_tree_reference(tmp_path):
    public = tmp_path / "public"
    public.mkdir()
    (tmp_path / "other.txt").write_text("test", encoding="utf-8")
    with pytest.raises(ValueError, match="位置错误"):
        verify.member(public, "../other.txt")


@pytest.mark.parametrize("path", ["code/data/runs", "private", "StudentManager/bin", ".env", "app.exe", "all.zip"])
def test_reject_unwanted_release_material(tmp_path, path):
    verify.check_release_tree(tmp_path)
    target = tmp_path / path
    target.parent.mkdir(exist_ok=True, parents=True)
    target.touch()
    with pytest.raises(ValueError, match="生成物"):
        verify.check_release_tree(tmp_path)
