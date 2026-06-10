"""Rich 渲染 — 死代码报告"""

from __future__ import annotations

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

from .analyzer import Symbol, AnalysisReport

console = Console()


def _score_color(score: float) -> str:
    if score >= 80:
        return "bold red"
    elif score >= 60:
        return "bold yellow"
    return "dim"


def _score_icon(score: float) -> str:
    if score >= 80:
        return "💀"
    elif score >= 60:
        return "⚠️"
    return "🤔"


def print_report(report: AnalysisReport, top_n: int = 20, verbose: bool = False):
    """打印死代码分析报告"""
    console.print()
    console.print(Panel(
        f"💀 dead-code-detector — {report.root}",
        style="bold",
    ))
    console.print(
        f"  扫描 {report.files_scanned} 个文件，"
        f"发现 {report.symbols_found} 个符号，"
        f"[bold red]{len(report.potentially_dead)}[/] 个疑似死代码",
    )
    console.print()

    if report.errors and verbose:
        for e in report.errors[:5]:
            console.print(f"  ⚠️ {e}", style="dim")

    if not report.potentially_dead:
        console.print("  ✅ 没有发现疑似死代码！", style="bold green")
        return

    # 表格
    table = Table(box=box.ROUNDED, show_header=True, header_style="bold")
    table.add_column("#", width=4, justify="right")
    table.add_column("死亡分", width=6, justify="right")
    table.add_column("类型", width=8)
    table.add_column("符号", ratio=1)
    table.add_column("文件:行号", width=40)
    table.add_column("最后修改", width=12)

    candidates = report.potentially_dead[:top_n]
    for i, sym in enumerate(candidates, 1):
        color = _score_color(sym.death_score)
        icon = _score_icon(sym.death_score)
        touched = sym.last_touched if sym.last_touched else (
            f"{sym.last_touched_days}d ago" if sym.last_touched_days < 9999 else "?"
        )
        table.add_row(
            str(i),
            Text(f"{icon} {sym.death_score:.0f}", style=color),
            sym.kind,
            Text(sym.name, style="bold"),
            f"{sym.file}:{sym.line}",
            touched,
        )

    console.print(table)
    console.print()

    # 摘要
    high = sum(1 for s in report.potentially_dead if s.death_score >= 80)
    mid = sum(1 for s in report.potentially_dead if 60 <= s.death_score < 80)
    low = sum(1 for s in report.potentially_dead if s.death_score < 60)

    summary = Text.assemble(
        ("  💀 高概率死代码 (≥80): ", "bold"), (f"{high}  ", "bold red"),
        ("⚠️ 疑似 (60–79): ", "bold"), (f"{mid}  ", "bold yellow"),
        ("🤔 低概率 (<60): ", "bold"), (f"{low}", "dim"),
    )
    console.print(summary)
    console.print()
    console.print("  💡 建议从高分开始人工确认后删除。运行 [bold]git blame[/] 确认最后修改时间。", style="dim")


def print_json(report: AnalysisReport):
    """JSON 输出"""
    import json
    output = {
        "root": report.root,
        "files_scanned": report.files_scanned,
        "symbols_found": report.symbols_found,
        "potentially_dead": [
            {
                "name": s.name,
                "qualified_name": s.qualified_name,
                "kind": s.kind,
                "file": s.file,
                "line": s.line,
                "death_score": s.death_score,
                "last_touched": s.last_touched,
                "last_touched_days": s.last_touched_days,
                "references": s.references,
            }
            for s in report.potentially_dead
        ],
        "errors": report.errors,
    }
    console.print(json.dumps(output, ensure_ascii=False, indent=2))