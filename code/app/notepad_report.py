"""Offline summary of the measured document contents and the two desktop campaigns."""
from __future__ import annotations

from app.gui_html import data_table, esc, page, stats
from app.notepad_files import CHECKS, COMPARISONS, FILES, LANGUAGES, PHASES, STATUS, STEPS


def fmt(meta):
    if not meta:
        return "—"
    return f'{meta["encoding"]} · {meta["eol"]} · {meta["bytes"]} B'


def verdict(data, stage, name):
    if stage not in data["checks"]:
        return "—"
    return "一致" if data["checks"][stage].get(name) == data["expected"][name] else "不同"


def totals(data):
    files = sum(verdict(data, phase, name) == "一致" for phase in ("bytes", "unchanged") for name in FILES)
    sessions = list(data["sessions"].values())
    return (sum(s.get("completed_steps", 0) for s in sessions), sum(s.get("checks_passed", 0) for s in sessions),
            files, sum(s.get("findings", 0) for s in sessions))


def write_report(folder, data):
    steps, checks, files, findings = totals(data)
    phases = data["phases"]
    good = data["status"] == "passed"
    content = stats([
        ("验证结论", STATUS[data["status"]], "good" if good else "bad"),
        ("界面步骤", f"{steps} / {STEPS}", ""), ("界面断言", f"{checks} / {CHECKS}", ""),
        ("文件比对", f"{files} / {COMPARISONS}", ""), ("耗时", f'{data["duration_ms"] / 1000:.2f} 秒', ""),
    ])
    links = ['<a href="results.json">原始读数和 SHA-256</a>']
    sessions = []
    for phase, title in PHASES:
        session = data["sessions"].get(phase)
        if not session:
            continue
        href = "../../runs/" + session["run_id"] + "/summary.html"
        if (folder / href).is_file():
            links.append(f'<a href="{esc(href)}">{esc(title)}的逐步报告</a>')
        sessions.append((title, session.get("pid"), f'{session.get("completed_steps", 0)} / {session["total_steps"]}',
                         session.get("checks_passed"), "正常退出" if session.get("closed") else "未确认",
                         session.get("findings")))
    content += '<nav class="links">' + "".join(links) + "</nav>"
    if data["error"]:
        content += '<section class="text callout bad"><b>停止原因</b>　' + esc(data["error"]) + "</section>"
    content += "<h2>验证过程</h2>" + data_table(("阶段", "结果", "说明"), [
        (label, STATUS[phases[key]["status"]], phases[key]["detail"] or "—") for key, label in PHASES])
    content += "<h2>文件内容与格式</h2>" + data_table(
        ("课程文档", "原件", "保存后实测", "与预期比对", "只读重开后比对"),
        [(name, fmt(data["input"][name]), fmt(data["checks"].get("bytes", {}).get(name)),
          verdict(data, "bytes", name), verdict(data, "unchanged", name)) for name in FILES])
    content += ('<p class="note">三份样本各核对两次。比较完整字节，覆盖正文、换行符、编码和文件开头的 BOM。'
                '“—”表示未取得读数。只读阶段还会检查原件是否保留。</p>')
    if sessions:
        content += "<h2>独立运行记录</h2>" + data_table(
            ("运行", "进程号", "步骤", "断言通过", "关闭状态", "崩溃记录"), sessions)
    views = data["sessions"].get("reopen", {}).get("views", {})
    if views:
        content += "<h2>重开后的实际读数</h2>" + data_table(
            ("已选中的标签", "编辑区状态", "状态栏换行", "状态栏编码"),
            [(name, "只读" if val["readonly"] else "可编辑", *val["status"][3:5]) for name, val in views.items()])
    for name in FILES:
        output = data["checks"].get("bytes", {}).get(name)
        content += f'<details><summary>{esc(name)}　原文、期望与读回内容</summary>'
        for label, value in [("原文", data["input"][name]["text"]), ("期望", data["expected"][name]["text"]),
                             ("保存后解码", (output or {}).get("text")),
                             ("重开时的编辑区", views.get(name, {}).get("text"))]:
            content += f"<p>{label}</p><pre>{esc(value)}</pre>"
        content += "</details>"
    subtitle = f'{LANGUAGES.get(data["language"], "—")}　/　{data["directory"]}　/　{data["started_at"]}'
    body = page("Notepad++ 编辑、转码与重开", "桌面应用验证", subtitle, content,
                f"仅覆盖本次生成的三份文档。共记录 {findings} 次目标崩溃。本页含本机路径和进程号，限本机复核。")
    (folder / "index.html").write_text(body.replace("\r\n", "\n"), encoding="utf-8")
