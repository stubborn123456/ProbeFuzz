"""An offline classroom handout built from an explicit allowlist, with no raw run text."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import count
from pathlib import Path

from app.gui_html import page, stats
from app.gui_scenarios import OP_LABELS
from app.presentation import REPLAY_LABELS, SCENARIO_LABELS
from app.report_library import RunRecord, verify_run


@dataclass(frozen=True)
class BriefRow:
    program: int
    status: str
    completed: int
    total: int
    passed: int
    checks: int
    findings: int
    observed_at: int | None
    last_action: int | None
    replay: str | None
    operations: tuple[str, ...]


def prepare_brief(records: list[RunRecord]):
    if not records or len({r.folder for r in records}) != len(records):
        raise ValueError("请先选择不重复的正式用例。")
    programs, rows = {}, []
    for record in sorted(records, key=lambda r: r.folder.name):
        try:
            target, replay = verify_run(record)
            d = record.data
            counts = (d["completed_steps"], d["total_steps"], d["checks_passed"], d["checks_total"], d["findings"])
            if any(type(n) is not int or not 0 <= n <= 30 for n in counts):
                raise ValueError("计数无效。")
            step, action = d["current_step"], d["last_action_step"]
            if any(n is not None and (type(n) is not int or not 1 <= n <= counts[1]) for n in (step, action)):
                raise ValueError("步骤位置无效。")
            # Values used for grouping never leave this function.
            number = programs.setdefault(target, len(programs) + 1)
            operations = tuple(s["op"] for s in d["step_results"] if s["status"] in ("passed", "performed"))
            rows.append(BriefRow(number, d["scenario_status"], *counts, step, action, replay, operations))
        except (OSError, TypeError, KeyError, ValueError, IndexError, AttributeError, OverflowError) as exc:
            raise ValueError(f"{record.folder.name} 的证据核对未通过。{exc}") from exc
    return rows


def _cells(i, row):
    state = row.status
    css = "good" if state == "passed" else "bad" if state in ("assertion_failed", "crashed") else "warn-text"
    focus = "全部完成" if state == "passed" else f"第 {row.observed_at} 步" if row.observed_at else "启动阶段"
    if state == "crashed" and row.last_action:
        focus += f'<small class="sub">最后操作为第 {row.last_action} 步</small>'
    replay = REPLAY_LABELS.get(row.replay, "未重放" if row.findings else "—")
    return (f'<tr><td>{i:02d}</td><td>程序 {row.program:02d}</td><td class="state {css}">{SCENARIO_LABELS[state]}</td>'
            f'<td>{row.completed} / {row.total}</td><td>{row.passed} / {row.checks}</td><td>{focus}</td>'
            f'<td>{row.findings}</td><td>{replay}</td></tr>')


def render_brief(rows):
    counts = Counter(r.status for r in rows)
    programs = sorted({r.program for r in rows})
    title = f"{len(programs)} 个程序入口的 {len(rows)} 次图形测试"
    cards = [("用例通过", counts["passed"], "good"), ("断言失败", counts["assertion_failed"], "bad"),
             ("流程未完成", counts["incomplete"], "warn-text"), ("目标崩溃", counts["crashed"], "bad")]
    if counts["stopped"] + counts["interrupted"]:
        cards.append(("停止或提前退出", counts["stopped"] + counts["interrupted"], "warn-text"))
    body = [stats(cards), '<h2>运行结果</h2><section><table><thead><tr><th>序号</th><th>入口</th>'
            '<th>运行结论</th><th>完成步骤</th><th>断言通过 / 计划</th><th>观察位置</th>'
            '<th>问题数</th><th>最近重放</th></tr></thead><tbody>']
    body.extend(_cells(i, r) for i, r in enumerate(rows, 1))
    body.append('</tbody></table></section><p class="note">按原始运行先后排序。每个不同入口按首次出现顺序编号。'
                '独立重放、控件检查、试跑和修复对照不计入正式运行次数。问题数按单次运行统计，跨运行可能重复。</p>')
    body.append('<h2>各入口完成的操作和检查</h2><section class="text">')
    for number in programs:
        ops = Counter(op for r in rows if r.program == number for op in r.operations)
        labels = "　·　".join(f"{name} {ops[op]} 次" for op, name in OP_LABELS.items() if ops[op])
        body.append(f'<p><b>程序 {number:02d}</b>　{labels or "没有完成的步骤"}</p>')
    body.append('</section><h2>如何理解结果</h2><section class="text">'
                '<p><b>用例通过</b>　指定步骤和断言已完成，只覆盖本次用例。</p>'
                '<p><b>断言失败</b>　控件已找到，实际文本与预期不一致。需要核对预期与程序行为。</p>'
                '<p><b>流程未完成</b>　未能完成所需操作或定位控件。缺少结果时，不能判为通过。</p>'
                '<p><b>目标崩溃</b>　进程异常退出并留下问题记录。重放结论单独列出，'
                '最后操作与平台观察到退出可能位于不同步骤。</p></section>')
    return page(title, "图形测试简报", "仅展示所选正式用例　 /　 由本机运行记录核对生成", "".join(body),
                "已省略程序名、路径、用例名、控件内容、输入、PID、时间、指纹和堆栈。原始证据保留在本机。")


def export_brief(records, folder: Path):
    rows = prepare_brief(records)
    content = render_brief(rows)
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    # Adjacent exports may share one clock tick. The report center sorts by
    # filename, so the suffix must sort after the original ".html".
    for index in count():
        suffix = f"_{index:06d}" if index else ""
        dest = folder / f"brief-{now}{suffix}.html"
        try:
            stream = dest.open("x", encoding="utf-8")
        except FileExistsError:
            continue
        with stream:
            stream.write(content)
        return dest
