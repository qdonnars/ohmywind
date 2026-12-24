#!/usr/bin/env bash
# PostToolUse hook: format + lint Python files of any package after an edit.
# Works in every worktree: the package is found from the file's own path.
# Silent on success, never blocks Claude.

set -euo pipefail

FILE="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("tool_input",{}).get("file_path",""))' 2>/dev/null || true)"

[[ "$FILE" == */packages/*/*.py && -f "$FILE" ]] || exit 0
command -v uvx >/dev/null 2>&1 || exit 0

# Same command as CI and `make fmt`; ruff reads the package's pyproject.toml.
# F401 is left alone: an import often lands one edit before the code using it.
uvx ruff check --fix --unfixable F401 "$FILE" >/dev/null 2>&1 || true
uvx ruff format "$FILE" >/dev/null 2>&1 || true

exit 0
