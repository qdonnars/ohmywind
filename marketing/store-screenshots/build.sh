#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars
#
# Rend les visuels des fiches Google Play et App Store à partir de
# panels.html, avec un Chrome headless. Aucune dépendance Node ni Python.
#
#   ./build.sh                 # français, les deux formats
#   LANGS="fr en" ./build.sh   # plusieurs langues
#   CHROME=/chemin/chrome ./build.sh
#
# Sorties :
#   out/<langue>/play/NN.png   1080 × 1920  (Google Play, téléphone)
#   out/<langue>/play/feature.png  1024 × 500  (Google Play, image de présentation)
#   out/<langue>/ios/NN.png    1290 × 2796  (App Store, iPhone 6,7 pouces)
#   out/<langue>/ipad/NN.png   2048 × 2732  (App Store, iPad 13 pouces)
#   preview/<langue>-<format>.png  la suite entière dans chaque format, pour relire
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="file://$HERE/panels.html"
LANGS="${LANGS:-fr}"
# Panneaux par format : Google Play en accepte 8, l'App Store 10.
declare -A COUNT=([play]=8 [ios]=9 [ipad]=9)

find_chrome() {
  if [[ -n "${CHROME:-}" ]]; then echo "$CHROME"; return; fi
  local c
  for c in google-chrome google-chrome-stable chromium chromium-browser chrome; do
    if command -v "$c" >/dev/null 2>&1; then command -v "$c"; return; fi
  done
  # Le Chromium du cache Playwright (WSL sans Chrome système). Le plus récent.
  local cand
  cand="$(ls -d "$HOME"/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell \
               "$HOME"/.cache/ms-playwright/chromium-*/chrome-linux64/chrome 2>/dev/null | sort -V | tail -1 || true)"
  if [[ -n "$cand" ]]; then echo "$cand"; return; fi
  echo "Aucun Chrome trouvé : installer google-chrome ou passer CHROME=/chemin/vers/chrome" >&2
  exit 1
}

CHROME_BIN="$(find_chrome)"
echo "Chrome : $CHROME_BIN"

# --virtual-time-budget laisse le temps aux polices et aux captures de se
# charger ; --allow-file-access-from-files autorise les polices lues dans
# packages/web depuis une page ouverte en file://.
COMMON=(
  --headless
  --disable-gpu
  --no-sandbox
  --hide-scrollbars
  --allow-file-access-from-files
  --force-device-scale-factor=1
  --virtual-time-budget=6000
  --run-all-compositor-stages-before-draw
)

shoot() { # largeur hauteur sortie url
  "$CHROME_BIN" "${COMMON[@]}" --window-size="$1,$2" --screenshot="$3" "$4" 2>/dev/null
}

for lang in $LANGS; do
  mkdir -p "$HERE/out/$lang/play" "$HERE/out/$lang/ios" "$HERE/out/$lang/ipad" "$HERE/preview"
  rm -f "$HERE/out/$lang"/{play,ios,ipad}/[0-9][0-9].png
  for f in play ios ipad; do
    case $f in play) W=1080 H=1920;; ios) W=1290 H=2796;; ipad) W=2048 H=2732;; esac
    for i in $(seq 1 "${COUNT[$f]}"); do
      n="$(printf '%02d' "$i")"
      echo "→ out/$lang/$f/$n.png"
      shoot $W $H "$HERE/out/$lang/$f/$n.png" "$SRC?panel=$i&format=$f&lang=$lang"
    done
  done
  echo "→ out/$lang/play/feature.png"
  shoot 1024 500 "$HERE/out/$lang/play/feature.png" "$SRC?feature=1&lang=$lang"
  # Planche : un panneau de 400 px par capture, 14 px entre eux, 28 px de marge.
  echo "→ preview/$lang-play.png"
  shoot $((8 * 400 + 7 * 14 + 56)) $((400 * 1920 / 1080 + 56)) "$HERE/preview/$lang-play.png" "$SRC?sheet=1&w=400&format=play&lang=$lang"
  shoot $((9 * 400 + 8 * 14 + 56)) $((400 * 2796 / 1290 + 56)) "$HERE/preview/$lang-ios.png" "$SRC?sheet=1&w=400&format=ios&lang=$lang"
  shoot $((9 * 400 + 8 * 14 + 56)) $((400 * 2732 / 2048 + 56)) "$HERE/preview/$lang-ipad.png" "$SRC?sheet=1&w=400&format=ipad&lang=$lang"
done

ls -la "$HERE/preview"
