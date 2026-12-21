"""Offline integrity checks for the published course materials. No desktop or Git required."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRT_TIME = re.compile(r"^(\d{2}):(\d{2}):(\d{2}),(\d{3})$")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def text(path):
    return path.read_text(encoding="utf-8")


def data(path):
    return json.loads(text(path))


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def member(root, name):
    path = (root / name).resolve()
    require(path.is_relative_to(root.resolve()) and path.is_file(), f"文件缺失或位置错误 {name}")
    return path


def verify_files(root, entries):
    names = set()
    for entry in entries:
        name = entry["file"]
        require(name not in names, f"清单中出现重复路径 {name}")
        names.add(name)
        path = member(root, name)
        require(sha256(path) == entry["sha256"], f"文件内容与归档不一致 {name}")
    return names


def to_ms(code):
    matched = SRT_TIME.fullmatch(code)
    require(matched, f"无效时间码 {code}")
    hours, minutes, seconds, ms = map(int, matched.groups())
    require(minutes < 60 and seconds < 60, f"无效时间码 {code}")
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + ms


def subtitles(srt, player, media):
    cues = srt.strip().split("\n\n")
    require(len(cues) == media["captions"] > 0, "字幕数量与时间表不符")
    last, starts = 0, set()
    for n, cue in enumerate(cues, 1):
        lines = cue.splitlines()
        require(len(lines) >= 3 and lines[0] == str(n), f"字幕序号或正文有误 {n}")
        start, end = map(to_ms, lines[1].split(" --> "))
        require(start == last < end, f"字幕时间不连续 {n}")
        require(lines[2].strip() and lines[2] in player, f"播放页缺少第 {n} 句字幕")
        starts.add(start)
        last = end
    require(last == round(1000 * media["duration"]), "字幕结束时间与录像不符")
    chapters = [round(c["start"] * 1000) for c in media["chapters"]]
    require(chapters and chapters[0] == 0 and chapters == sorted(set(chapters)), "章节时间错误")
    for t in chapters:
        require(t in starts and f'data-at="{t / 1000:.2f}"' in player, f"缺少章节 {t} ms")


def check_video(root):
    folder = root / "video"
    proof = data(folder / "evidence.json")
    files = verify_files(folder, proof["assets"])
    require(files == {"demo.mp4", "demo.srt", "brief.html", "poster.jpg"}, "视频清单不齐")
    with (folder / "demo.mp4").open("rb") as movie:
        require(movie.read(12)[4:8] == b"ftyp", "MP4 文件头错误")
    media = proof["media"]
    require(media["frames"] == round(media["fps"] * media["duration"]), "帧数与时长不符")
    player = text(folder / "index.html")
    require(all(name in player for name in files), "播放页链接不齐")
    subtitles(text(folder / "demo.srt"), player, media)
    for source in proof["sources"]:
        member(root, source)
    cases = proof["formal"]
    actual = Counter(row["scenario_status"] for row in cases)
    require(actual == {"passed": 3, "crashed": 1} and sum(r["findings"] for r in cases) == 1,
            "正式用例计数不符")
    require(len({r["run_id"] for r in cases}) == 4 and len({r["entry"] for r in cases}) == 3,
            "程序入口或正式运行记录重复")
    crash = next(r for r in cases if r["scenario_status"] == "crashed")
    replay = proof["crash"]
    require(replay["replay_result"] == "Reproduced" and replay["same_fingerprint"]
            and replay["replay"]["run_id"] != crash["run_id"], "缺少独立重放")
    for r in (crash, replay["replay"]):
        require((r["last_action_step"], r["current_step"], r["exit_code"]) == (10, 11, 1),
                "崩溃位置或退出码不符")
    stages = proof["comparison"]["stages"]
    require(len(stages) == 5 and all(s["matched"] for s in stages)
            and proof["comparison"]["status"] == "verified", "修复对照记录不符")
    note = proof["notepad"]
    require(len(note["expected"]) == 3 and set(note["checks"]) == {"bytes", "unchanged"}
            and all(batch == note["expected"] for batch in note["checks"].values()), "文档比对不符")
    display = proof["display"]
    require(display["secondary"] and len(display["records"]) == 5
            and all(row["samples"] > 0 and not (row["primary"] or row["outside"] or row["foreground"])
                    for row in display["records"]), "副屏记录不符")
    return f'{media["duration"]:.2f} 秒，{media["captions"]} 条字幕，{len(cases)} 次正式运行'


def check_transcripts(root):
    folder = root / "prompt"
    index = data(folder / "transcripts" / "index.json")
    reader = folder / "index.html"
    require(sha256(reader) == index["reader_sha256"], "对话阅读页与索引不符")
    payload = text(reader).split('<script type="application/json" id="history-data">', 1)
    require(len(payload) == 2, "阅读页缺少对话数据")
    raw = payload[1].split("</script>", 1)[0]
    require(hashlib.sha256(raw.encode("utf-8")).hexdigest() == index["payload_sha256"],
            "阅读页数据摘要错误")
    archive = json.loads(raw)
    for key in ("cutoff", "zone", "attachments", "stats"):
        require(archive[key] == index[key], f"阅读页与清单不符 {key}")
    verify_files(folder / "transcripts", index["sections"])
    files = verify_files(folder, index["attachments"])
    stats = index["stats"]
    require(len(files) == stats["attachments"] == 3, "对话附件不齐")
    require(len(index["sections"]) == len(archive["sections"]) == stats["chapters"], "对话章节不符")
    roles = Counter()
    linked = set()
    turns = count = 0
    for spec, section in zip(index["sections"], archive["sections"]):
        name = spec["file"]
        require(section["file"] == name and len(section["turns"]) == spec["turns"], f"会话段不符 {name}")
        md = text(folder / "transcripts" / name)
        bodies = re.findall(r"^~~~text\n(.*?)\n~~~$", md, re.M | re.S)
        messages = []
        for turn in section["turns"]:
            turns += 1
            require(turn["id"] == f"T{turns:02d}" and f'## {turn["id"]}\n' in md, f"会话段编号错误 {name}")
            for msg in turn["messages"]:
                count += 1
                require(msg["id"] == f"M{count:04d}" and f'### {msg["id"]}　' in md, f"消息编号错误 {name}")
                roles[msg["role"]] += 1
                messages.append("\n".join(s.rstrip() for s in msg["text"].strip("\n").split("\n")))
                for ix in msg.get("attachments", []):
                    require(0 <= ix < len(index["attachments"]), f"附件编号错误 {name}")
                    target = index["attachments"][ix]["file"]
                    require(f"](../{target})" in md, f"附件未链接 {target}")
                    linked.add(target)
        require(messages == bodies and len(messages) == spec["messages"], f"两版消息正文不符 {name}")
    require(linked == files and turns == stats["turns"] and count == stats["messages"]
            and roles == stats["roles"], "会话总数、角色或附件与索引不符")
    return f'{turns} 个会话段，{count} 条消息，{len(linked)} 份附件'


def check_release_tree(root):
    """Use only on a fresh source export, before builds or test runs generate local data."""
    blocked = {"private", "node_modules", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
    extensions = {".exe", ".dll", ".log", ".pyc", ".zip", ".bundle", ".pem", ".key"}
    for p in root.rglob("*"):
        name = p.relative_to(root)
        if name.parts[0] == ".git":
            continue
        bad = (p.is_symlink() or p.name.lower() in blocked or p.suffix.lower() in extensions
               or p.name.lower().startswith(".env") or ".git" in name.parts
               or name.parts[:2] in {("code", "data"), ("StudentManager", "bin"), ("StudentManager", "obj")})
        require(not bad, f"待发布目录含本机文件或生成物 {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", action="store_true", help="额外检查干净的发布副本中是否混有生成物")
    options = parser.parse_args()
    try:
        for item in ("README.md", "LICENSE", "code/main.py", "video/README.md", "prompt/README.md"):
            require(member(ROOT, item).stat().st_size, f"空文件 {item}")
        print("录像与实录数据通过", check_video(ROOT))
        print("对话与附件通过", check_transcripts(ROOT))
        if options.release:
            check_release_tree(ROOT)
            print("发布目录检查通过")
    except (OSError, KeyError, TypeError, ValueError, IndexError) as exc:
        print(f"提交材料检查失败  {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
