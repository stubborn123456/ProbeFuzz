"""Standalone offline report for one Gradebook comparison directory."""
from html import escape

from app.gradebook_comparison import CHECKPOINTS, EXPECTED, LABELS
from app.presentation import REPLAY_LABELS

_STYLE = """
:root{--navy:#11233f;--ink:#162942;--blue:#2258c9;--dim:#536982;--line:#dce4ef;--soft:#f2f6fb}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--soft);
font:15px/1.64 "Microsoft YaHei UI","Segoe UI",sans-serif;overflow-wrap:anywhere}
header{background:var(--navy);color:white;padding:32px 0}
main,header>div,footer{max-width:1160px;margin:auto;padding:0 28px}
header small{color:#bad2fa;letter-spacing:.16em}h1{font-size:32px;margin:6px 0}
header p{margin:4px 0;color:#cfdef8}h2{font-size:22px;margin:26px 0 10px}h3{margin:0;font-size:17px}
p{margin:7px 0 12px}.strip{display:flex;flex-wrap:wrap;gap:12px;align-items:center;
justify-content:space-between;margin:20px 0 0;padding:20px 22px}
section,article,details{border-radius:14px;background:white;border:1px solid var(--line)}
section{overflow:auto}section>p{margin:12px 20px;color:var(--dim)}
table{border-collapse:collapse;text-align:left;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:12px 17px;border-bottom:1px solid var(--line);vertical-align:middle}
tr:last-child td{border-bottom:0}th{background:#eaf0fa;color:#375275;font-size:14px;white-space:nowrap}
.key{background:#f3f7ff}b{font-weight:650}.hero{font-size:20px}
.good{color:#066954}.bad{color:#b52d43}.mute{color:var(--dim)}.busy{color:var(--blue)}
a{color:var(--blue);text-underline-offset:4px;text-decoration-color:#b2c6ed;white-space:nowrap}
a:hover{text-decoration-color:currentColor}a+a{margin-left:14px}
details{margin-top:14px;padding:12px 18px}summary{font-weight:600;cursor:pointer}
code{font:14px/1.6 Consolas,monospace;word-break:break-all}.path{color:var(--dim);font-size:13px}
.split{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
article{padding:18px 20px}footer{padding-top:18px;padding-bottom:36px;color:var(--dim)}
@media(max-width:780px){.split{grid-template-columns:1fr}main,header>div,footer{padding-left:14px;padding-right:14px}
td,th{padding:10px;min-width:100px}h1{font-size:25px}}
@media print{body,header{background:white;color:black}section{overflow:visible}
header small,header p{color:var(--dim)}tr,article{break-inside:avoid}}
"""


def _link(job, row, name, text):
    if not row.run_id or not (job.directory / row.run_id / name).is_file():
        return ""
    return f'<a href="{escape(row.run_id)}/{name}">{text}</a>'


def _row(job, row):
    links = _link(job, row, "summary.html", "报告") + _link(job, row, "gui_events.jsonl", "事件")
    color = ("bad" if row.status == "crashed" and row.key != "replay" else
             "good" if row.matched else "mute" if row.status in ("waiting", "skipped") else "bad")
    progress = f"{row.completed} / {row.total}" if row.run_id else "—"
    return (f'<tr><td><b>{escape(row.title)}</b><br><span class="path">{escape(row.entry)}</span></td>'
            f'<td>{row.pid or "—"}</td><td>{progress}</td><td class="{color}"><b>{escape(row.label)}</b></td>'
            f'<td>{row.actions if row.run_id else "—"}</td><td>{links or "—"}</td></tr>')


def _evidence(job, row):
    links = "".join(_link(job, row, "findings/finding-001/" + name, title)
                    for name, title in [("report.html", "异常详情"), ("first_stderr.txt", "堆栈"),
                                        ("gui_evidence.json", "现场"), ("replay_result.json", "重放结果")])
    replay = REPLAY_LABELS.get(row.replay, "")
    status = f"<p>{escape(replay)}</p>" if replay else ""
    if row.fingerprint:
        status += (f'<p>退出码 {row.exit_code}　·　最后动作 {row.last_action or "—"}　·　观察到退出 {row.current_step or "—"}</p>'
                   f'<p><code>{escape(row.fingerprint)}</code></p>')
    else:
        status += f'<p class="mute">{escape(row.detail or "暂无异常指纹")}</p>'
    return f'<article><h3>{escape(row.title)}</h3>{status}{links}</article>'


def render_comparison(job):
    original, replay, fixed = job.records[:3]
    level = ("good" if job.status == "verified" else "busy" if job.status == "running"
             else "mute" if job.status == "stopped" else "bad")
    lines = []
    for n, title in CHECKPOINTS:
        css = ' class="key"' if n in (10, 11, 22) else ""
        actual, after = original.value_at(n), fixed.value_at(n)
        before_style = ' class="bad"' if original.last_action == n and original.status == "crashed" else ""
        after_style = ' class="good"' if fixed.checks.get(n) == EXPECTED.get(n) and n in EXPECTED else ""
        lines.append(f'<tr{css}><td>{n:02d}　{title}</td><td{before_style}>{escape(actual)}</td>'
                     f'<td{after_style}>{escape(after)}</td></tr>')
    details = "".join(f'<p><b>{escape(r.title)}</b>　{escape(r.detail)}</p>' for r in job.records if r.detail)
    hashes = "".join(f'<p>{escape(name)}<br><code>{escape(digest)}</code></p>' for name, digest in job.digests.items())
    stamp = escape(job.started or "")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ProbeFuzz · Gradebook 缺陷与修复对照</title><style>{_STYLE}</style></head>
<body><header><div><small>PROBEFUZZ　/　GRADEBOOK　/　教学实验</small>
<h1>筛选结果为空时计算平均分</h1>
<p>同一份 22 步用例　·　独立进程重放　·　两版各执行 14 步正常流程</p></div></header>
<main><section class="strip"><b class="hero {level}">{LABELS[job.status]}</b>
<span>{escape(job.message)}</span><a href="comparison.json">对照数据</a></section>
<h2>关键步骤</h2>
<section><table><thead><tr><th>步骤与操作</th><th>缺陷版</th><th>修复版</th></tr></thead>
<tbody>{''.join(lines)}</tbody></table>
<p>文本取自 UI Automation 实际读取的控件名称。“—”表示没有取得该项结果。第 10 步是点击动作，进程可能在第 11 步等待结果时才被发现退出。</p></section>
<h2>进程与运行报告</h2>
<section><table><thead><tr><th>阶段与入口</th><th>PID</th><th>完成步骤</th><th>运行结果</th><th>操作数</th><th>证据</th></tr></thead>
<tbody>{''.join(_row(job, r) for r in job.records)}</tbody></table>
<p>重放只执行原用例到观察到异常时的步骤。两次观察到同一异常只计作一个教学缺陷。步骤数表示已完成的操作和检查，点击完成后仍可能发生异常退出。</p></section>
<h2>异常与重放指纹</h2>
<div class="split">{_evidence(job, original)}{_evidence(job, replay)}</div>
<details><summary>判定依据和运行诊断</summary>
<p>缺陷版需在第 10 步后出现未处理的除零异常，重放须匹配原指纹。修复版需显示单独的空列表提示，继续录入 82 分后保留原来的 48 分，并通过 8 次文本断言。两版正常流程都须通过。</p>
{details or '<p>没有额外的运行诊断。</p>'}</details>
<details><summary>入口和用例校验值 · SHA-256</summary>{hashes}</details>
</main><footer>开始时间 {stamp}　·　仅验证自编教学样例的上述路径。报告可能含本地路径，分享前请核对。</footer>
</body></html>"""
