#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_DIR"

# Zsynchronizuj najnowszy panel recenzji Frame.io z silnika Jakuba (bez dlugich myslnikow i bez usun wzorzec)
if [[ -f "/Users/jakubcabanowski/Projects/video-worker/review_panel_frameio.py" ]]; then
  cp -f "/Users/jakubcabanowski/Projects/video-worker/review_panel_frameio.py" "$REPO_DIR/tools/review_panel_frameio.py"
fi

STAMP="$(date '+%Y-%m-%d %H:%M')"
MSG="${1:-Aktualizacja pakietu Martyny ($STAMP)}"
echo "V11.7 ($STAMP) - $MSG" > "$REPO_DIR/VERSION.txt"

# Kontrola bezpieczenstwa: zero kluczy API przed pushem
if grep -rnE "sk_[a-zA-Z0-9]{20,}|ak-[a-zA-Z0-9]{15,}|as-[a-zA-Z0-9]{15,}|EAA[a-zA-Z0-9]{20,}|ghp_[a-zA-Z0-9]{20,}|github_pat_[a-zA-Z0-9_]{20,}" "$REPO_DIR" --exclude-dir=.git; then
  echo "BLOKADA BEZPIECZENSTWA: Wykryto klucz API w plikach! Przerwano push." >&2
  exit 2
fi

git add -A
if git diff --cached --quiet; then
  echo "[INFO] Brak nowych zmian do wypchniecia."
else
  git commit -m "$MSG"
  git push origin main
  echo "[OK] Wypchnieto na GitHub (anowak3211-a11y/start-martyna-wideo): $MSG"
fi
