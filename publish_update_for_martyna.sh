#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_DIR"

if [[ -f "/Users/jakubcabanowski/Projects/video-worker/review_panel_frameio.py" ]]; then
  cp -f "/Users/jakubcabanowski/Projects/video-worker/review_panel_frameio.py" "$REPO_DIR/tools/review_panel_frameio.py"
fi

STAMP="$(date '+%Y-%m-%d %H:%M')"
MSG="${1:-Aktualizacja pakietu Martyny ($STAMP)}"
echo "V11.7 ($STAMP) - $MSG" > "$REPO_DIR/VERSION.txt"

# Rozszerzony skaner kluczy API przed pushem (ElevenLabs, OpenAI/Anthropic, Modal, Meta, Google, Shopify, GitHub, HuggingFace)
SECRET_RX='sk_[a-zA-Z0-9]{20,}|sk-(ant|proj)-[a-zA-Z0-9_-]{18,}|ak-[a-zA-Z0-9]{15,}|as-[a-zA-Z0-9]{15,}|EAA[a-zA-Z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|shpat_[a-fA-F0-9]{24,}|gh[pousr]_[a-zA-Z0-9]{20,}|github_pat_[a-zA-Z0-9_]{20,}|hf_[a-zA-Z0-9]{20,}'
if grep -rnE "$SECRET_RX" "$REPO_DIR" --exclude-dir=.git --exclude=publish_update_for_martyna.sh; then
  echo "BLOKADA BEZPIECZENSTWA: Wykryto klucz API w plikach! Przerwano push." >&2
  exit 2
fi

git add .gitignore VERSION.txt 00_WELCOME_PACK_START.md BIBLIA_EDYCJI_WIDEO_MARTYNA.md CLAUDE.md GEMINI.md AKTUALIZUJ_Z_GITHUBA.command publish_update_for_martyna.sh tools/ assets/fonts/ assets/bgm/ assets/wzory_przed_i_po/index.html
if git diff --cached --quiet; then
  echo "[INFO] Brak nowych zmian do wypchniecia."
else
  git commit -m "$MSG"
  git push origin main
  echo "[OK] Wypchnieto na GitHub (anowak3211-a11y/start-martyna-wideo): $MSG"
fi
