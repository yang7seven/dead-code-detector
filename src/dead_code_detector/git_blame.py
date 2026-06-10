"""Git blame 集成 — 获取代码最后修改时间"""

from __future__ import annotations

import subprocess
import os
from datetime import datetime, timezone, timedelta
from typing import Optional

from .analyzer import Symbol


def git(*args: str, cwd: str = ".", timeout: int = 10) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git"] + list(args),
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        errors="replace",
    )


def is_git_repo(path: str) -> bool:
    r = git("rev-parse", "--git-dir", cwd=path, timeout=5)
    return r.returncode == 0


def get_last_touched(filepath: str, line: int, repo_root: str) -> Optional[tuple[str, int]]:
    """
    获取指定文件指定行的最后修改日期和距今多少天。
    返回 (日期字符串, 天数) 或 None。
    """
    r = git("blame", "--date=short", "-L", f"{line},{line}", filepath, cwd=repo_root, timeout=10)
    if r.returncode != 0 or not r.stdout.strip():
        return None

    # 输出格式: commit_hash (author date line_num) code
    line_out = r.stdout.strip().splitlines()[0]
    # 提取日期部分
    parts = line_out.split()
    date_str = ""
    for i, p in enumerate(parts):
        if len(p) == 10 and p[4] == "-" and p[7] == "-":
            date_str = p
            break

    if not date_str:
        return None

    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        days = (now - dt).days
        return date_str, days
    except ValueError:
        return None


def enrich_with_blame(symbols: list[Symbol], repo_root: str) -> list[Symbol]:
    """为符号列表添加 git blame 信息并重新计算 death_score"""
    if not is_git_repo(repo_root):
        return symbols

    for sym in symbols:
        result = get_last_touched(sym.file, sym.line, repo_root)
        if result:
            sym.last_touched = result[0]
            sym.last_touched_days = result[1]
            # staleness 加分：超过 365 天 +15，超过 180 天 +10
            if result[1] > 365:
                sym.death_score = min(100, sym.death_score + 15)
            elif result[1] > 180:
                sym.death_score = min(100, sym.death_score + 10)

    # 按最终 death_score 重排
    symbols.sort(key=lambda s: -s.death_score)
    return symbols