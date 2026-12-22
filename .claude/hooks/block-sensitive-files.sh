#!/usr/bin/env bash
# PreToolUse hook: block edits to secrets and lockfiles.
# Exit 2 → blocks the tool call; stderr is surfaced to Claude.

set -euo pipefail

FILE="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("tool_input",{}).get("file_path",""))' 2>/dev/null || true)"

[[ -n "$FILE" ]] || exit 0

BASENAME="$(basename "$FILE")"

case "$BASENAME" in
  .env|.env.*)
    echo "Blocked: refusing to edit '$FILE' (secrets file). If you really need to change .env, do it manually." >&2
    exit 2
    ;;
  uv.lock)
    echo "Blocked: refusing to edit '$FILE'. Update lockfiles via 'uv lock' or 'uv add', not by hand-editing." >&2
    exit 2
    ;;
  package-lock.json)
    echo "Blocked: refusing to edit '$FILE'. Update lockfiles via 'npm install', not by hand-editing." >&2
    exit 2
    ;;
esac

exit 0
