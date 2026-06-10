"""死代码分析器 — AST 解析 + 符号追踪"""

from __future__ import annotations

import ast
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# Python 3.9 兼容
if sys.version_info >= (3, 11):
    def _try_parse(source: bytes, filename: str) -> ast.Module:
        return ast.parse(source, filename=filename)
else:
    def _try_parse(source: bytes, filename: str) -> ast.Module:
        return ast.parse(source, filename=filename)


@dataclass
class Symbol:
    """一个可删除的代码单元"""
    name: str                # 函数/类名
    qualified_name: str      # 全限定名，如 module.Class.method
    kind: str                # function / class / method / async_function
    file: str
    line: int
    col: int = 0
    docstring: str = ""
    is_public: bool = False  # 是否对外暴露（__init__.py 导出 或 非 _ 开头）
    references: int = 0      # 被引用次数
    last_touched: str = ""   # git blame 最后修改日期
    last_touched_days: int = 9999  # 最后修改距今多少天
    death_score: float = 0.0       # 0-100，越高越可能是死代码


@dataclass
class AnalysisReport:
    """分析结果"""
    root: str
    files_scanned: int = 0
    symbols_found: int = 0
    potentially_dead: list[Symbol] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class SymbolTracker(ast.NodeVisitor):
    """AST 遍历器：收集符号定义和引用"""

    def __init__(self, filepath: str, module_name: str):
        self.filepath = filepath
        self.module_name = module_name
        self.definitions: dict[str, Symbol] = {}  # qualified_name → Symbol
        self.references: set[str] = set()          # set of names referenced
        self._current_class: list[str] = []        # 类名栈
        self._import_map: dict[str, str] = {}      # local_name → qualified_name

    def _qualify(self, name: str) -> str:
        if self._current_class:
            return f"{self.module_name}.{'.'.join(self._current_class)}.{name}"
        return f"{self.module_name}.{name}"

    def visit_ClassDef(self, node: ast.ClassDef):
        qname = self._qualify(node.name)
        self.definitions[qname] = Symbol(
            name=node.name,
            qualified_name=qname,
            kind="class",
            file=self.filepath,
            line=node.lineno,
            col=node.col_offset,
            docstring=ast.get_docstring(node) or "",
            is_public=not node.name.startswith("_"),
        )
        # 记录类名被引用（类自己可能被继承/实例化）
        self.references.add(node.name)
        # 基类引用
        for base in node.bases:
            if isinstance(base, ast.Name):
                self.references.add(base.id)
        self._current_class.append(node.name)
        self.generic_visit(node)
        self._current_class.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef):
        qname = self._qualify(node.name)
        self.definitions[qname] = Symbol(
            name=node.name,
            qualified_name=qname,
            kind="function",
            file=self.filepath,
            line=node.lineno,
            col=node.col_offset,
            docstring=ast.get_docstring(node) or "",
            is_public=not node.name.startswith("_"),
        )
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        qname = self._qualify(node.name)
        self.definitions[qname] = Symbol(
            name=node.name,
            qualified_name=qname,
            kind="async_function",
            file=self.filepath,
            line=node.lineno,
            col=node.col_offset,
            docstring=ast.get_docstring(node) or "",
            is_public=not node.name.startswith("_"),
        )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        """函数调用 — 记录被调用的名字"""
        if isinstance(node.func, ast.Name):
            self.references.add(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            # obj.method() → 记录 method
            self.references.add(node.func.attr)
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute):
        """属性访问 — 记录属性名"""
        self.references.add(node.attr)
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name):
        """变量名引用（用于装饰器等场景）"""
        if isinstance(node.ctx, ast.Load):
            self.references.add(node.id)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            self._import_map[name] = alias.name
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        if node.module:
            for alias in node.names:
                name = alias.asname or alias.name
                self._import_map[name] = f"{node.module}.{alias.name}"
        self.generic_visit(node)


def _get_module_name(filepath: str, root: str) -> str:
    """从文件路径推断模块名"""
    rel = os.path.relpath(filepath, root)
    parts = Path(rel).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def analyze_directory(root: str) -> AnalysisReport:
    """分析目录下所有 Python 文件，找出疑似死代码"""
    report = AnalysisReport(root=os.path.abspath(root))

    if not os.path.isdir(root):
        report.errors.append(f"目录不存在: {root}")
        return report

    # 收集所有 .py 文件
    py_files: list[str] = []
    skip_dirs = {"__pycache__", ".git", ".venv", "venv", "node_modules",
                 ".tox", "dist", "build", "egg-info", ".eggs"}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs and not d.startswith(".")]
        for f in filenames:
            if f.endswith(".py"):
                py_files.append(os.path.join(dirpath, f))

    report.files_scanned = len(py_files)

    # 第一遍：收集所有定义
    all_defs: dict[str, Symbol] = {}
    all_refs: set[str] = set()
    per_file_trackers: dict[str, SymbolTracker] = {}

    for fpath in py_files:
        try:
            with open(fpath, "rb") as f:
                source = f.read()
            tree = _try_parse(source, fpath)
            module = _get_module_name(fpath, root)
            tracker = SymbolTracker(fpath, module)
            tracker.visit(tree)
            per_file_trackers[fpath] = tracker
            all_defs.update(tracker.definitions)
            all_refs.update(tracker.references)
        except SyntaxError as e:
            report.errors.append(f"语法错误 {fpath}: {e}")
        except Exception as e:
            report.errors.append(f"解析失败 {fpath}: {e}")

    report.symbols_found = len(all_defs)

    # 第二遍：计算引用
    for tracker in per_file_trackers.values():
        for sym in tracker.definitions.values():
            qname = sym.qualified_name
            # 检查是否在全局引用中被用到
            # 直接名字匹配 或 全限定名匹配
            ref_count = 0
            if sym.name in all_refs:
                ref_count += 1
            if qname in all_refs:
                ref_count += 1
            # 跨文件引用：如果有 import，也计数
            # （简化处理：检查是否有其他文件 import 了同模块名）
            sym.references = ref_count

        # 处理 __init__.py 中导出的符号
        if fpath.endswith("__init__.py"):
            for sym in tracker.definitions.values():
                sym.is_public = True

    # 合并跨文件引用
    # 简单策略：如果一个名字在其他模块被 import 了，标记为引用
    imported_names: set[str] = set()
    for tracker in per_file_trackers.values():
        for local, full in tracker._import_map.items():
            imported_names.add(local)
            imported_names.add(full.split(".")[-1])

    # 找出疑似死代码
    dead: list[Symbol] = []
    for qname, sym in all_defs.items():
        # 公开接口、被引用、是 import 目标 → 不是死代码
        if sym.is_public:
            continue
        if sym.references > 1:  # >1 因为自身定义就算一次
            continue
        if sym.name in imported_names:
            continue
        # 特殊方法（__init__, __str__ 等）不算死代码
        if sym.name.startswith("__") and sym.name.endswith("__"):
            continue
        # 测试文件中的不算
        if "test" in sym.file.lower():
            continue
        # 入口函数（main, cli, app 等常见入口名）
        if sym.name in {"main", "app", "cli", "run", "handler", "create_app"}:
            continue
        # 未引用或引用很少 → 疑似死代码
        if sym.references <= 1:
            dead.append(sym)

    # 计算初始 death_score（未引用程度）
    for sym in dead:
        ref_penalty = min(sym.references * 15, 50)
        sym.death_score = 80 - ref_penalty  # 未引用 = 80分，有一处引用 = 65分

    # 按 death_score 降序排列
    dead.sort(key=lambda s: -s.death_score)
    report.potentially_dead = dead

    return report