"""
reporter.py — HTML 报告生成模块

生成 summary.html 和每个 Finding 的 report.html。
所有 stdout/stderr 内容均经过 HTML 转义，防止内容破坏报告页面。
不引入任何 Web 框架或数据库依赖。
"""

from __future__ import annotations

import html
import json
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from app.gui_html import generate_gui_report, gui_finding
from app.models import Finding
from app.presentation import REPLAY_LABELS
from app.storage import RunStorage


# ---------------------------------------------------------------------------
# HTML 模板工具
# ---------------------------------------------------------------------------

_CSS = """
<style>
body { font-family: 'Segoe UI', 'Microsoft YaHei UI', sans-serif; max-width: 1160px; margin: auto; padding: 28px; line-height: 1.6; overflow-wrap: anywhere;
       background: #f5f5f5; color: #333; }
h1 { color: #2c3e50; border-bottom: 2px solid #2459cf; padding-bottom: 10px; }
h2 { color: #34495e; }
.card { background: white; border-radius: 8px; padding: 16px; margin: 12px 0;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
.badge { display: inline-block; padding: 3px 10px; border-radius: 12px;
         font-size: 0.85em; font-weight: bold; margin-right: 6px; }
.crash    { background: #e74c3c; color: white; }
.unhandled_exception { background: #e67e22; color: white; }
.timeout  { background: #9b59b6; color: white; }
.confirmed { background: #27ae60; color: white; }
.flaky    { background: #f39c12; color: white; }
pre { background: #2c3e50; color: #ecf0f1; padding: 12px; border-radius: 6px;
      overflow-x: auto; font-size: 0.85em; white-space: pre-wrap; word-break: break-all; }
table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #ddd; padding: 8px 12px; text-align: left; }
th { background: #203659; color: white; }
tr:nth-child(even) { background: #f9f9f9; }
.stat { text-align: center; padding: 20px; }
.stat-num { font-size: 2.5em; font-weight: bold; color: #2459cf; }
.stat-label { color: #777; font-size: 0.9em; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
a { color: #2459cf; }
summary { cursor: pointer; }
pre { text-align: left; font-size: 14px; }
nav { display: flex; gap: 20px; flex-wrap: wrap; }
</style>
"""


def _page(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>{html.escape(title)}</title>{_CSS}</head>
<body>
<h1>{html.escape(title)}</h1>
{body}
</body>
</html>"""


def _badge(kind: str) -> str:
    return f'<span class="badge {html.escape(kind)}">{html.escape(kind)}</span>'


def _pre(text: str, max_chars: int = 4096) -> str:
    if len(text) > max_chars:
        text = text[:max_chars] + "\n... (truncated)"
    return f"<pre>{html.escape(text)}</pre>"


# ---------------------------------------------------------------------------
# 单个 Finding 报告
# ---------------------------------------------------------------------------

def generate_finding_report(finding: Finding, finding_dir: Path, status_label: Optional[str] = None) -> Path:
    """生成单个 Finding 的 report.html，返回文件路径。"""
    if (finding_dir / "gui_evidence.json").is_file():
        return gui_finding(finding, finding_dir, status_label)
    if status_label:
        tone = "confirmed" if status_label == REPLAY_LABELS["Reproduced"] else "flaky"
        status_badge = f'<span class="badge {tone}">{html.escape(status_label)}</span>'
    else:
        status_badge = '<span class="badge confirmed">已确认</span>' if finding.is_confirmed else (
            '<span class="badge flaky">待验证</span>')

    min_input_section = ""
    if finding.minimized_input is not None:
        min_input_section = f"""
        <div class="card">
          <h2>最小化输入</h2>
          {_pre(finding.minimized_input)}
        </div>"""

    repro_section = ""
    if finding.reproduction_result:
        rr = finding.reproduction_result
        repro_section = f"""
        <div class="card">
          <h2>确认运行结果</h2>
          <p><b>退出码:</b> {rr.return_code} &nbsp;
             <b>耗时:</b> {rr.duration_ms} ms</p>
          <h3>stdout</h3>{_pre(rr.stdout)}
          <h3>stderr</h3>{_pre(rr.stderr)}
        </div>"""

    evidence_links = ""
    for name, label in (("gui_evidence.json", "查看 GUI 退出证据和控件快照"),
                        ("replay_result.json", "查看重放结果")):
        if (finding_dir / name).is_file():
            evidence_links += f'<p><a href="{name}">{label}</a></p>'

    body = f"""
    <div class="card">
      <h2>{html.escape(finding.title)}</h2>
      <p>{_badge(finding.kind)} {status_badge}</p>
      <p><b>Finding ID:</b> {html.escape(finding.finding_id)}</p>
      <p><b>指纹:</b> <code>{html.escape(finding.fingerprint)}</code></p>
      <p><b>原始出现次数:</b> {finding.occurrence_count} &nbsp;
         <b>自动确认计数:</b> {finding.confirmation_count}</p>
      <p><b>首次发现用例编号:</b> #{finding.first_case_id}</p>
      {evidence_links}
    </div>

    <div class="card">
      <h2>原始输入</h2>
      {_pre(finding.original_input)}
    </div>

    {min_input_section}

    <div class="card">
      <h2>首次运行结果</h2>
      <p><b>退出码:</b> {finding.first_result.return_code} &nbsp;
         <b>耗时:</b> {finding.first_result.duration_ms} ms &nbsp;
         <b>超时:</b> {finding.first_result.timed_out}</p>
      <p><b>命令:</b> <code>{html.escape(' '.join(finding.first_result.command))}</code></p>
      <h3>stdout</h3>{_pre(finding.first_result.stdout)}
      <h3>stderr</h3>{_pre(finding.first_result.stderr)}
    </div>

    {repro_section}
    """

    out_path = finding_dir / "report.html"
    out_path.write_text(_page(f"Bug Report: {finding.title}", body), encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
# 汇总报告
# ---------------------------------------------------------------------------

def generate_summary_report(
    storage: RunStorage,
    findings: List[Finding],
    total_cases: int,
    corpus_size: int,
    program_errors: Optional[List[dict]] = None,
) -> Path:
    """生成 summary.html，返回文件路径。"""
    return _console_page(storage.run_dir, findings, total_cases, corpus_size, program_errors)


def _console_page(run_dir, findings, total_cases, corpus_size, program_errors, replays=None):
    replays = replays or {}
    confirmed = [f for f in findings if f.is_confirmed]
    flaky = [f for f in findings if not f.is_confirmed]
    program_errors = program_errors or []

    # 统计卡片
    stats_html = f"""
    <div class="card">
      <div class="grid">
        <div class="stat">
          <div class="stat-num">{total_cases}</div>
          <div class="stat-label">总测试用例</div>
        </div>
        <div class="stat">
          <div class="stat-num" style="color:#e74c3c">{len(confirmed)}</div>
          <div class="stat-label">已确认 Bug</div>
        </div>
        <div class="stat">
          <div class="stat-num" style="color:#f39c12">{len(flaky)}</div>
          <div class="stat-label">Flaky 问题</div>
        </div>
        <div class="stat">
          <div class="stat-num" style="color:#27ae60">{corpus_size}</div>
          <div class="stat-label">语料库大小</div>
        </div>
      </div>
    </div>"""

    def finding_row(f: Finding) -> str:
        min_in = html.escape(f.minimized_input or f.original_input)[:60]
        rel = f"findings/{html.escape(f.finding_id)}/report.html"
        latest = REPLAY_LABELS.get(replays.get(f.finding_id), "未重放")
        return (
            f"<tr>"
            f"<td>{html.escape(f.finding_id)}</td>"
            f"<td>{_badge(f.kind)}</td>"
            f"<td><code>{html.escape(f.fingerprint[:40])}</code></td>"
            f"<td><code>{min_in}</code></td>"
            f"<td>#{f.first_case_id}</td>"
            f"<td>{f.confirmation_count}</td><td>{latest}</td>"
            f"<td><a href='{rel}'>打开报告</a></td>"
            f"</tr>"
        )

    def table_html(title: str, rows: List[Finding]) -> str:
        if not rows:
            return f"<div class='card'><h2>{title}</h2><p>无</p></div>"
        row_html = "".join(finding_row(f) for f in rows)
        return f"""
        <div class="card">
          <h2>{title}</h2>
          <table>
            <tr>
              <th>ID</th><th>类型</th><th>指纹摘要</th><th>最小输入</th>
              <th>首次用例</th><th>自动确认</th><th>最近重放</th><th>报告</th>
            </tr>
            {row_html}
          </table>
        </div>"""

    error_rows = "".join(
        f"<tr><td>#{error['case_id']}</td><td>{html.escape(str(error['return_code']))}</td>"
        f"<td>{_pre(error['stderr'], 512)}</td></tr>" for error in program_errors
    )
    error_section = (f"<div class='card'><h2>普通程序错误（Program Errors）: {len(program_errors)}</h2>"
                     + (f"<table><tr><th>用例</th><th>退出码</th><th>stderr</th></tr>{error_rows}</table>" if error_rows else "<p>无</p>") + "</div>")
    body = (
        stats_html
        + f"<p><b>运行 ID:</b> {html.escape(run_dir.name)}</p>"
        + table_html("✅ 已确认 Bug（Confirmed Findings）", confirmed)
        + table_html("⚠️ 偶发问题（Flaky Findings）", flaky)
        + error_section
    )

    out_path = run_dir / "summary.html"
    out_path.write_text(_page("ProbeFuzz — 测试报告摘要", body), encoding="utf-8")
    return out_path


def save_replay_result(directory: Path, finding: Finding | None, status: str, message: str, result,
                       *, replay_info: dict | None = None) -> dict:
    """Publish the observed replay first, so the very first detail page can link to it."""
    output = {"status": status, "message": message, "result": result}
    if replay_info:
        output["replay_info"] = replay_info
    if not directory.is_dir():
        return output
    try:
        data = {**output, "result": asdict(result) if result else None}
        tmp = directory / "replay_result.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(directory / "replay_result.json")
    except OSError as exc:
        output["warning"] = f"无法保存重放结果。{exc}"
        return output
    try:
        (directory / "replay_stdout.txt").write_text(result.stdout if result else "", encoding="utf-8")
        (directory / "replay_stderr.txt").write_text(result.stderr if result else "", encoding="utf-8")
        if finding is not None:
            _update_replay_reports(directory, finding, status, replay_info)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        output["warning"] = f"报告未完全更新。{exc}"
    return output


def _update_replay_reports(directory: Path, finding: Finding, status: str, replay_info=None):
    """Persist a manual verdict separately from automatic confirmation and the original run."""
    generate_finding_report(finding, directory, status_label=REPLAY_LABELS[status])
    root = directory.parent.parent
    path = root / "summary.json"
    if not path.is_file() or not (root / "findings.json").is_file():
        return  # Standalone finding or older incomplete run.
    summary = json.loads(path.read_text(encoding="utf-8"))
    replays = summary.setdefault("replays", {})
    replays[finding.finding_id] = status
    findings = [Finding.from_dict(item) for item in json.loads((root / "findings.json").read_text(encoding="utf-8"))]
    if summary.get("mode") == "gui":
        runs = summary.setdefault("replay_runs", {})
        if replay_info:
            runs[finding.finding_id] = replay_info
        else:
            runs.pop(finding.finding_id, None)
        events = (root / "gui_events.jsonl").read_text(encoding="utf-8").splitlines()
        generate_gui_report(root, summary, findings, [json.loads(line) for line in events if line.strip()])
    else:
        _console_page(root, findings, summary["total_cases"], summary["corpus_size"],
                      summary.get("program_errors"), replays)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
