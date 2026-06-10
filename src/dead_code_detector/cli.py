"""dead-code-detector CLI"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Windows terminal UTF-8 fix
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import typer

from .analyzer import analyze_directory
from .git_blame import enrich_with_blame, is_git_repo
from .display import print_report, print_json, console

app = typer.Typer(
    name="deadcode",
    help="Smart dead code detector — AST analysis + git blame recency",
    add_completion=False,
)


@app.callback()
def common():
    pass


@app.command()
def check(
    paths: list[str] = typer.Argument(
        None,
        help="Directories or files to scan (default: current directory)",
    ),
    top: int = typer.Option(
        20, "--top", "-n",
        help="Show top N results",
        min=1, max=200,
    ),
    json_output: bool = typer.Option(
        False, "--json", "-j",
        help="JSON output for scripting/CI",
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v",
        help="Show all details including parse errors",
    ),
    skip_blame: bool = typer.Option(
        False, "--skip-blame",
        help="Skip git blame (faster, but less accurate scores)",
    ),
):
    """Scan Python files for potentially dead (unused) code"""
    targets = list(paths) if paths else [os.getcwd()]
    targets = [os.path.abspath(os.path.expanduser(p)) for p in targets]

    for target in targets:
        if not os.path.exists(target):
            console.print(f"❌ Path not found: {target}", style="bold red")
            continue

        report = analyze_directory(target)

        # Enrich with git blame
        if not skip_blame:
            repo_root = target
            # Find git root
            if is_git_repo(target):
                repo_root = target
            else:
                # Walk up to find git root
                parent = os.path.dirname(target)
                while parent and parent != os.path.dirname(parent):
                    if is_git_repo(parent):
                        repo_root = parent
                        break
                    parent = os.path.dirname(parent)

            if is_git_repo(repo_root):
                report.potentially_dead = enrich_with_blame(
                    report.potentially_dead, repo_root
                )

        if json_output:
            print_json(report)
        else:
            print_report(report, top_n=top, verbose=verbose)


def main():
    app()


if __name__ == "__main__":
    main()