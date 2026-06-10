# 💀 dead-code-detector

**Smart dead code finder** — AST parsing + git blame recency to surface code you can safely delete.

Scans Python files, builds a symbol table, cross-references every function/class/method against actual usage, then ranks them by how likely they are to be dead code. Integrates with `git blame` to boost the score of code that hasn't been touched in years.

## Install

```bash
pip install dead-code-detector
```

## Usage

```bash
# Scan current directory
deadcode check

# Scan specific project
deadcode check /path/to/project

# Top 50 results with git blame
deadcode check . -n 50

# Fast mode (skip git blame)
deadcode check . --skip-blame

# JSON output for CI
deadcode check . --json
```

## How it works

1. **AST parse** all `.py` files in the directory
2. **Index** every function, class, method definition
3. **Track** every call site, attribute access, import
4. **Diff** defined-but-unreferenced = potentially dead
5. **Git blame** to check last modification date
6. **Score**: `death_score = 80 (unreferenced) + staleness bonus (up to 15)`

Excluded from results:
- Public APIs (`__init__.py` exports, non-`_` prefixed)
- Special methods (`__init__`, `__str__`, etc.)
- Test files
- Common entrypoints (`main`, `app`, `cli`, `handler`)

## Example output

```
💀 dead-code-detector — /path/to/project
  Scanned 156 files, found 1203 symbols, 47 potentially dead

┌────┬───────┬──────────┬──────────────────────┬─────────────────┬────────────┐
│  # │ Score │ Type     │ Symbol               │ File:Line        │ Last Touch │
├────┼───────┼──────────┼──────────────────────┼─────────────────┼────────────┤
│  1 │ 💀 95 │ function │ old_migration_helper │ utils/db.py:142  │ 2022-03-15 │
│  2 │ 💀 85 │ class    │ DeprecatedParser     │ parsers/old.py:8 │ 2021-11-02 │
│  3 │ ⚠️ 65 │ method   │ _legacy_transform    │ core.py:230      │ 2024-01-20 │
└────┴───────┴──────────┴──────────────────────┴─────────────────┴────────────┘
```

## Limitations

- Python only in v1. JS/TS support planned.
- Cross-file reference tracking is conservative (won't catch all dynamic imports).
- Always manually verify before deleting — no static analysis is perfect.

## License

MIT