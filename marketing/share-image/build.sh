#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars
#
# Rend l'image de partage du site, packages/web/public/partage.png
# (1200 × 630), à partir de share.html. CHROME=/chemin/chrome si besoin.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHROME="${CHROME:-$(command -v google-chrome chromium 2>/dev/null | head -1 || true)}"
# Sans Chrome système (WSL) : le plus récent du cache de Playwright.
[[ -n "$CHROME" ]] || CHROME="$(ls -d "$HOME"/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell | sort -V | tail -1)"
"$CHROME" --headless --disable-gpu --no-sandbox --hide-scrollbars --allow-file-access-from-files \
  --force-device-scale-factor=1 --virtual-time-budget=6000 --window-size=1200,630 \
  --screenshot="$HERE/../../packages/web/public/partage.png" "file://$HERE/share.html"
