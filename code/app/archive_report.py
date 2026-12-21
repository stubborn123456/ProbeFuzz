"""Offline per-run archive compatibility report. Read only data produced by this experiment."""
from __future__ import annotations

from app.archive_check import RESULT, STAGES
from app.gui_html import data_table as _table, esc, page, stats


def write_report(folder, data):
    phases = data["stages"]
    passed = sum(row["status"] == "passed" for row in phases.values())
    total = sum(row["status"] != "skipped" for row in phases.values())
    good = data["status"] == "passed"
    matched = sum(data["files"].get(k) == value for group in data["checks"].values() for k, value in group.items())
    gui = data.get("gui") or {}
    body = stats([
        ("结论", RESULT[data["status"]], "good" if good else "bad"),
        ("阶段通过", f"{passed} / {total}", ""),
        ("文件内容一致", f"{matched} / {4 * len(data['files'])}", ""),
        ("界面断言", f"{gui['checks_passed']} / {gui['checks_total']}" if gui.get("checks_total") else "—", ""),
        ("总耗时", f'{data["duration_ms"] / 1000:.2f} 秒', ""),
    ])
    links = ['<a href="results.json">原始数据与命令记录</a>']
    if data.get("gui_run"):
        report = "../../runs/" + data["gui_run"] + "/summary.html"
        if (folder / report).is_file():
            links.append(f'<a href="{esc(report)}">文件管理器逐步报告</a>')
    body += '<nav class="links">' + "".join(links) + "</nav>"
    browse = phases["browse"]
    if browse.get("method"):
        method = ("UI Automation 直接进入了资料目录。" if browse["method"] == "uia" else
                  "调用 UI Automation 后仍在根目录。重新核对窗口和选中项后，通过“文件 → 打开”进入了资料目录。")
        body += '<section class="text"><b>进入目录</b>　' + method + "</section>"
    observation = browse.get("observation")
    if observation:
        names = "、".join(observation["selected"]) or "无"
        body += (f'<section class="text"><b>关闭前读数</b>　列表选中 {len(observation["selected"])} 项'
                 f'（{esc(names)}），状态栏显示“{esc(observation["status_bar"])}”。')
        if observation["different"]:
            body += "两处计数不同，列为兼容性观察，需单独复核。此观察未计入界面断言或目标崩溃。"
        body += "</section>"
    if data["error"]:
        body += '<section class="text"><b>停止原因</b>　' + esc(data["error"]) + "</section>"
    body += "<h2>验证过程</h2>" + _table(("阶段", "结果", "证据"), [
        (title, RESULT[phases[key]["status"]], phases[key]["detail"]) for key, title, _ in STAGES])
    body += "<h2>文件逐项核对</h2>" + _table(
        ("相对路径", "原始字节数", "ZIP 还原", "Python 读 ZIP", "7-Zip 读 ZIP", "7z 还原"),
        [(name, meta["bytes"], *[
            "—" if phase not in data["checks"] else
            "一致" if data["checks"][phase].get(name) == meta else "不一致"
            for phase, _, _ in STAGES[:4]]) for name, meta in data["files"].items()])
    body += ('<p class="note">每个样本有四次独立比对。“—”表示尚未取得读数。程序另核对条目清单、目录结构、'
             '额外文件与输入是否保持原样。原始数据含 SHA-256 和进程返回码。</p>')
    body += "<h2>7z.exe 执行记录</h2>" + _table(("阶段", "操作", "进程号", "返回码", "耗时", "备注"), [
        (dict((k, title) for k, title, _ in STAGES)[cmd["stage"]],
         {"a": "创建", "l": "列出", "t": "测试", "x": "解压"}[cmd["args"][0]],
         cmd["pid"], cmd["return_code"], f'{cmd["duration_ms"]} ms', cmd["reason"] or "—")
        for cmd in data["commands"]])
    html = page("7-Zip 功能与兼容性", "压缩包验证", data["directory"] + "　/　" + data["started_at"], body,
                "仅覆盖本次生成的课程样本。原始记录含本机路径与进程号，仅供本机复查。")
    (folder / "index.html").write_text(html, encoding="utf-8")
