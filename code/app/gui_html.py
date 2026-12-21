"""Self-contained GUI reports. No template engine, browser scripts or remote resources."""
from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

from app.gui_results import RUN_TYPES, STEP_LABELS
from app.gui_scenarios import CHECK_OPS, OP_LABELS
from app.presentation import CONTROL_LABELS, DIRECTIONS, KIND_LABELS, REPLAY_LABELS, outcome, task_label

_STYLE = """
:root{--ink:#152844;--dim:#526784;--blue:#225acf;--muted:#71859d;--line:#dce5f1;--paper:white}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:#f1f5fa;overflow-wrap:anywhere;
font:15px/1.65 "Microsoft YaHei UI","Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
main,header>div,footer{width:min(1180px,94vw);margin:auto}
header{background:#112641;color:white;padding:30px 0 29px}header span{letter-spacing:.15em;color:#c3d9ff;font-size:13px}
h1{font-size:clamp(25px,4vw,33px);line-height:1.4;margin:9px 0}header p{color:#d4e3ff;margin:0}
h2{font-size:20px;margin:22px 0 11px}p{margin:5px 0 10px}
section,article,details{border:1px solid var(--line);background:var(--paper);border-radius:13px}
section{overflow:auto}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:18px 0}
article{padding:15px 19px;color:var(--dim);font-size:14px}article b{display:block;font-size:22px;color:var(--ink)}
summary{cursor:pointer;font-weight:600}details{margin-top:12px;padding:12px 18px}
.text{padding:17px 20px}.text>p:last-child{margin-bottom:0}.note,footer,small{color:var(--dim);font-size:13px}
footer{padding:21px 0 32px}.links{display:flex;gap:6px 20px;align-items:center;flex-wrap:wrap;margin:10px 0 0}
a{color:var(--blue);text-underline-offset:4px;text-decoration-color:#b3cafa}
a:hover{text-decoration-color:currentColor}code,pre,.data{font:14px/1.55 Consolas,"Microsoft YaHei UI",monospace}
code,.data{white-space:pre-wrap}pre{padding:14px 16px;border-radius:8px;background:#122742;color:#ecf4ff;white-space:pre-wrap}
table{border-collapse:collapse;width:100%;text-align:left;font-size:14px}
th,td{vertical-align:top;border-bottom:1px solid #e2eaf3;padding:12px 14px}
th{white-space:nowrap;background:#e9f0fa;color:#3d5575}tr:last-child td{border-bottom:0}
tr:nth-child(even){background:#fafcff}tr.warn{background:#fff6eb}tr.failed{background:#fff1f3}
.good{color:#08745e}.bad{color:#b02d46}.warn-text{color:#915407}.mute{color:var(--muted)}
.state{white-space:nowrap;font-weight:650}.callout{border-left:5px solid #3872dc}.callout.bad{border-color:#c03e55}
.callout.warn-text{border-color:#bb7209}.callout.good{border-color:#10856c}.message{font-size:16px;font-weight:600}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:14px}
.facts span small{display:block}.sub{display:block;color:var(--dim);font-size:12px;margin-top:3px}
.values{table-layout:fixed;min-width:830px}.values td{overflow-wrap:anywhere}.values th:first-child{width:58px}
.values th:nth-child(2){width:23%}.values th:nth-child(3),.values th:nth-child(4){width:24%}
.values th:nth-child(5){width:110px}.values th:last-child{width:90px}
@media(max-width:680px){.stats{grid-template-columns:1fr 1fr}article{padding:12px}.text{padding:14px}th,td{padding:9px}}
@media print{body,header,pre,header p,header span{background:white;color:#16263e}body{font-size:11pt}
main,footer,header>div{width:100%}header{padding:0}.stats{grid-template-columns:repeat(4,1fr)}
article b{font-size:16px}section{overflow:visible}.values{min-width:0}table,.data,code{font-size:10pt}
th,td{padding:6px 5px}.values th:nth-child(5){width:72px}.values th:last-child{width:64px}
h2{break-after:avoid}tr,.callout,article{break-inside:avoid}details,.links{display:none}}
"""


def esc(value):
    return escape(str(value)) if value is not None else "—"


def data_table(headers, rows):
    head = "".join(f"<th>{esc(title)}</th>" for title in headers)
    body = "".join("<tr>" + "".join(f"<td>{esc(value)}</td>" for value in row) + "</tr>" for row in rows)
    return f"<section><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></section>"


def page(title, caption, subtitle, content, footer):
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · ProbeFuzz</title><style>{_STYLE}</style></head><body>
<header><div><span>PROBEFUZZ　 /　 {esc(caption)}</span><h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div></header>
<main>{content}</main><footer>{esc(footer)}</footer></body></html>"""


def stats(items):
    tiles = "".join(f'<article>{esc(k)}<b class="{css}">{esc(v)}</b></article>' for k, v, css in items)
    return f'<div class="stats">{tiles}</div>'


def _facts(items):
    lines = "".join(f'<span><small>{esc(k)}</small>{esc(v)}</span>' for k, v in items)
    return f'<section class="text facts">{lines}</section>'


def _link(root, relative, label):
    if (root / relative).is_file():
        return f'<a href="{esc(relative)}">{esc(label)}</a>'
    return ""


def _peer(root, run_id, label, *, finding=False):
    if not isinstance(run_id, str) or not re.fullmatch(r"run-\d{8}-\d{6}-\d{6}", run_id):
        return ""
    prefix = "../../../" if finding else "../"
    return _link(root, prefix + run_id + "/summary.html", label)


def _links(*items):
    return '<nav class="links">' + "".join(items) + "</nav>" if any(items) else ""


def _write(path, content):
    tmp = path.with_suffix(".html.tmp")
    tmp.write_text(content.replace("\r\n", "\n"), encoding="utf-8")
    tmp.replace(path)
    return path


def _read_optional(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (ValueError, OSError):
        return {}


def _text(value):
    return "空文本" if value == "" else esc(value)


def _step_table(rows, summary):
    table = []
    for row in rows:
        n, op, state = row["step"], row["op"], row["status"]
        target = row["target"]
        ident = target.get("automation_id")
        kind = target.get("control_type", "")
        name = target.get("name") or row["control_name"]
        locator = " · ".join(str(v) for v in (CONTROL_LABELS.get(kind, kind), name, f"#{ident}" if ident else "") if v)
        context = " / ".join(str(target[k]) for k in ("window_name", "parent_id", "class_name") if target.get(k))
        expected = row["expected"] if op in CHECK_OPS else row["input"]
        if op == "scroll":
            expected = DIRECTIONS.get(expected, expected)
        action = OP_LABELS.get(op, op)
        label = STEP_LABELS.get(state, state)
        actual = _text(row["actual"]) if op in CHECK_OPS else "—"
        if state == "passed" and op == "wait":
            actual = "控件已出现"
        css, tone = "", ""
        if state == "passed":
            tone = "good"
        elif state == "assertion_failed":
            css, tone = "failed", "bad"
        elif state in ("interrupted", "incomplete", "stopped"):
            css, tone = "warn", "warn-text"
        elif state == "not_run":
            tone = "mute"
        hint = ""
        if summary.get("scenario_status") == "crashed" and summary.get("last_action_step") == n:
            css = "failed"
            hint = '<span class="sub">退出前最后动作</span>'
        timing = "—" if row["duration_ms"] is None else f'{esc(row["duration_ms"])} ms'
        table.append(f'<tr class="{css}" id="step-{n}"><td>{n:02d}</td>'
                     f'<td><b>{esc(action)}</b><span class="sub">{esc(locator)}</span><small>{esc(context)}</small></td>'
                     f'<td class="data">{_text(expected)}</td><td class="data">{actual}</td>'
                     f'<td><span class="state {tone}">{esc(label)}</span>{hint}</td><td>{timing}</td></tr>')
    return ('<h2>执行步骤</h2><section><table class="values"><thead><tr><th>步骤</th><th>操作与控件</th>'
            '<th>输入或期望文本</th><th>实际读取</th><th>步骤状态</th><th>耗时</th></tr></thead><tbody>'
            + "".join(table) + '</tbody></table></section><p class="note">“—”表示无此项或没有读取到结果。'
            '“已执行”表示发出了操作，业务结果由后续断言核对。耗时包括查找控件和等待结果。</p>')


def _diagnosis(summary, result, tone):
    status = summary.get("scenario_status")
    step = summary.get("current_step")
    last = summary.get("last_action_step")
    details = summary.get("error") or ""
    if summary.get("status") == "stopped":
        message = "测试已停止。未执行的步骤不计入通过次数。"
    elif status == "crashed" or summary.get("findings"):
        action = f"最后操作在第 {last} 步。" if last else ""
        at = f"第 {step} 步观察到进程退出。" if step else "观察到目标进程异常退出。"
        message = action + at + "核对下方的异常类型、退出码和重放结果。"
    elif status == "assertion_failed":
        message = f"第 {step} 步找到了控件，但实际文本与预期不同。请核对业务结果或用例预期。"
    elif status == "incomplete":
        message = "流程未能继续。请核对入口、当前窗口和控件定位条件。"
    elif status == "interrupted":
        message = "完成用例前目标已退出，请核对退出记录。"
    elif summary.get("capture_after"):
        message = "编辑器试跑只覆盖所选前缀，完整用例需要单独运行。"
    elif status == "passed":
        message = "本次用例的全部步骤均完成。结论仅覆盖本次操作及已设置的断言。"
    elif summary.get("inspect_only") and summary.get("controls_count") is not None:
        message = f'已采集 {summary["controls_count"]} 个可见控件。未执行测试操作。'
    elif summary.get("status") == "failed":
        message = "测试未能完成。请核对诊断信息和原始记录。"
    else:
        message = "本轮没有执行带断言的完整用例。"
    target = step if step and summary.get("step_results") and status != "passed" else None
    if target:
        message += f' <a href="#step-{int(target)}">定位第 {int(target)} 步</a>'
    reason = f'<p class="data">{esc(details)}</p>' if details else ""
    return (f'<section class="text callout {tone}"><div class="message">{esc(result)}　{message}</div>'
            f'{reason}</section>')


def _finding_row(run_dir, summary, finding):
    tag = finding.finding_id
    if not re.fullmatch(r"finding-\d+", tag):
        return ""
    folder = f"findings/{tag}/"
    status = REPLAY_LABELS.get(summary.get("replays", {}).get(tag), "待重放验证")
    replay = summary.get("replay_runs", {}).get(tag, {})
    links = _links(_link(run_dir, folder + "report.html", "查看问题详情和证据"),
                   _link(run_dir, folder + "first_stderr.txt", "原始堆栈"),
                   _link(run_dir, folder + "gui_evidence.json", "异常现场"),
                   _link(run_dir, folder + "replay_result.json", "重放结果"),
                   _peer(run_dir, replay.get("run_id"), "重放运行报告"))
    return (f'<section class="text"><b>{esc(finding.title)}</b>　·　最近重放　<b>{esc(status)}</b>'
            f'<p><code>{esc(finding.fingerprint)}</code></p>{links}</section>')


def generate_gui_report(run_dir, summary, findings, events):
    result = outcome(summary)
    purpose = RUN_TYPES.get(summary.get("run_type"), "编辑器试跑" if summary.get("capture_after") else "图形测试")
    title = summary.get("scenario") or purpose
    tone = ("bad" if summary["findings"] or summary.get("scenario_status") == "assertion_failed"
            else "good" if summary["status"] == "finished" else "warn-text")
    tiles = [("运行结论", result, tone)]
    if "total_steps" in summary:
        tiles.append(("完成步骤", f'{summary["completed_steps"]} / {summary["total_steps"]}', ""))
    tiles.append(("操作次数", summary["actions"], ""))
    if "checks_total" in summary:
        tiles.append(("断言通过 / 计划", f'{summary["checks_passed"]} / {summary["checks_total"]}', ""))
    tiles.append(("发现问题", summary["findings"], "bad" if summary["findings"] else ""))
    parts = [stats(tiles), _diagnosis(summary, result, tone)]
    if findings:
        parts.append("<h2>异常与重放</h2>")
        parts.extend(_finding_row(run_dir, summary, f) for f in findings)
    lifecycle = {"stopped": "按停止请求清理", "not_started": "未启动进程", "target_exit": "目标自行退出",
                 "cleanup": "测试结束后由平台清理"}.get(summary.get("termination"), "未记录")
    if summary.get("exit_code") is not None:
        lifecycle += f' · 退出码 {summary["exit_code"]}'
    duration = summary.get("duration_ms")
    parts.append("<h2>运行记录</h2>" + _facts([
        ("任务状态", task_label(summary)),
        ("进程 PID", summary.get("pid")), ("进程结束方式", lifecycle),
        ("总耗时", f"{duration / 1000:.2f} 秒" if duration is not None else None),
        ("开始时间 · UTC", (summary.get("started_at") or "—")[:19].replace("T", " ")),
        ("最后操作步骤", summary.get("last_action_step")), ("最后观察步骤", summary.get("current_step")),
        ("原始事件数", len(events))]))
    source = summary.get("replay_of")
    parts.append(_links(_peer(run_dir, source, "返回原始运行"), _link(run_dir, "summary.json", "结果数据"),
                        _link(run_dir, "campaign.json", "启动配置与用例"),
                        _link(run_dir, "gui_events.jsonl", "事件日志"),
                        _link(run_dir, "gui_controls.json", "查看控件快照")))
    if summary.get("step_results"):
        parts.append(_step_table(summary["step_results"], summary))
    # Keep legacy observation results usable without loading an unbounded event log into HTML.
    if events:
        entries = "".join(f'<p><b>{esc(e["kind"])}</b></p><pre>{esc(json.dumps(e, ensure_ascii=False)[:4096])}</pre>'
                          for e in events[:100])
        parts.append(f'<details><summary>操作和状态记录（{len(events)} 条，最多预览前 100 条）</summary>'
                     f'<p>完整内容见事件日志。</p>{entries}</details>')
    subtitle = f'{summary.get("entry", "")}　 /　{run_dir.name}'
    return _write(run_dir / "summary.html", page(title, f"图形测试报告　 /　 {purpose}", subtitle, "".join(parts),
                  "本机详细报告可能包含控件文字、输入和本机路径。演示时可从报告中心导出简报。"))


def gui_finding(finding, directory: Path, status_label):
    evidence = _read_optional(directory / "gui_evidence.json")
    latest = _read_optional(directory / "replay_result.json")
    info = latest.get("replay_info") or {}
    first = finding.first_result
    kind = KIND_LABELS.get(finding.kind, finding.kind)
    state = status_label or REPLAY_LABELS.get(latest.get("status"), "待重放验证")
    parts = [stats([("异常类型", kind, "bad"), ("退出码", first.return_code, "bad"),
                    ("原进程 PID", evidence.get("pid"), ""), ("最近重放", state,
                     "good" if state == REPLAY_LABELS["Reproduced"] else "warn-text")])]
    parts.append(_links('<a href="../../summary.html">返回原始运行</a>',
                        _link(directory, "gui_evidence.json", "查看 GUI 退出证据和控件快照"),
                        _link(directory, "first_stderr.txt", "完整标准错误"),
                        _link(directory, "original_input.txt", "已记录的动作"),
                        _link(directory, "metadata.json", "问题数据")))
    parts.append("<h2>异常现场</h2>" + _facts([
        ("最后操作步骤", evidence.get("last_action_step")), ("观察到退出的步骤", evidence.get("scenario_step")),
        ("退出码 · 十六进制", evidence.get("exit_code_hex")), ("进程耗时", f"{first.duration_ms} ms")]))
    parts.append(f'<section class="text"><b>原始指纹</b><p><code>{esc(finding.fingerprint)}</code></p>'
                 '<p class="note">最后操作与观察到退出可能发生在不同步骤。请结合堆栈和操作顺序判断原因。</p></section>')
    if latest:
        replay_result = latest.get("result") or {}
        parts.append("<h2>最近一次独立重放</h2>" + _facts([
            ("判定", state), ("重放 PID", info.get("pid")), ("重放退出码", replay_result.get("return_code")),
            ("最后操作步骤", info.get("last_action_step"))]))
        parts.append(f'<section class="text"><b>重放指纹</b><p><code>{esc(info.get("fingerprint") or "未记录")}</code></p>'
                     f'<p>{esc(latest.get("message", ""))}</p></section>')
        parts.append(_links(_link(directory, "replay_result.json", "查看重放结果"),
                            _peer(directory, info.get("run_id"), "重放运行报告", finding=True),
                            _link(directory, "replay_stderr.txt", "重放标准错误")))
    if first.stderr:
        parts.append("<h2>标准错误与堆栈</h2><pre>" + esc(first.stderr[-8192:]) + "</pre>")
    return _write(directory / "report.html", page(finding.title, "图形测试　 /　 问题详情",
                  f"{directory.parent.parent.name}　 /　{finding.finding_id}", "".join(parts),
                  "本页保留原始异常与最近一次重放。分享前请检查程序输出、操作内容和本机路径。"))
