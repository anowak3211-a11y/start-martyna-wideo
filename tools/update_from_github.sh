#!/usr/bin/env bash
set -euo pipefail

REPO_SLUG="anowak3211-a11y/start-martyna-wideo"
BRANCH="main"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$HOME/.martyna_env"

export PATH="$HOME/.local/bin:$HOME/.martyna_ai_venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if [[ -f "$ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$ENV_FILE"
fi

TOKEN="${GITHUB_UPDATE_TOKEN:-${GH_TOKEN:-${GITHUB_TOKEN:-}}}"

echo "=========================================================="
echo "  AKTUALIZACJA PAKIETU START_MARTYNA_WIDEO Z GITHUBA"
echo "=========================================================="

TMP_DIR="$(mktemp -d)"
cleanup() { rm -rf "$TMP_DIR"; }
trap cleanup EXIT

TAR_PATH="$TMP_DIR/latest.tar.gz"
DOWNLOADED=0

if [[ -n "$TOKEN" ]]; then
  if curl -fsSL \
    -H "Accept: application/vnd.github+json" \
    -H "Authorization: Bearer $TOKEN" \
    "https://api.github.com/repos/${REPO_SLUG}/tarball/${BRANCH}" \
    -o "$TAR_PATH"; then
    DOWNLOADED=1
  fi
fi

if [[ "$DOWNLOADED" -eq 0 ]] && command -v gh >/dev/null 2>&1; then
  if gh api "repos/${REPO_SLUG}/tarball/${BRANCH}" > "$TAR_PATH" 2>/dev/null; then
    DOWNLOADED=1
  fi
fi

if [[ "$DOWNLOADED" -eq 0 ]]; then
  # Fallback dla publicznego repo lub zapisanych poświadczeń HTTPS
  if curl -fsSL "https://codeload.github.com/${REPO_SLUG}/tar.gz/refs/heads/${BRANCH}" -o "$TAR_PATH" 2>/dev/null; then
    DOWNLOADED=1
  fi
fi

if [[ "$DOWNLOADED" -eq 0 ]]; then
  echo "BLAD: Brak dostepu do prywatnego repozytorium ${REPO_SLUG}."
  echo "Wklej swoj klucz odczytu GITHUB_UPDATE_TOKEN (od Jakuba) - zostanie zapisany na stale w ~/.martyna_env:"
  printf "  -> GITHUB_UPDATE_TOKEN: "
  read -rs NEW_TOK || true
  echo ""
  if [[ -z "${NEW_TOK// /}" ]]; then
    echo "Przerwano (brak klucza)."
    exit 1
  fi
  touch "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  grep -v "^export GITHUB_UPDATE_TOKEN=" "$ENV_FILE" > "$TMP_DIR/env.clean" || true
  printf 'export GITHUB_UPDATE_TOKEN=%q\n' "$NEW_TOK" >> "$TMP_DIR/env.clean"
  mv "$TMP_DIR/env.clean" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  TOKEN="$NEW_TOK"
  curl -fsSL \
    -H "Accept: application/vnd.github+json" \
    -H "Authorization: Bearer $TOKEN" \
    "https://api.github.com/repos/${REPO_SLUG}/tarball/${BRANCH}" \
    -o "$TAR_PATH"
fi

mkdir -p "$TMP_DIR/unpacked"
tar -xzf "$TAR_PATH" -C "$TMP_DIR/unpacked" --strip-components=1

# Synchronizacja plikow silnika, Biblii i narzedzi (BEZ dotykania 00_ORYGINALY, 01_ROBOCZE, gotowych MP4 Martyny i ~/.martyna_env!)
for item in VERSION.txt 00_WELCOME_PACK_START.md BIBLIA_EDYCJI_WIDEO_MARTYNA.md CLAUDE.md GEMINI.md AKTUALIZUJ_Z_GITHUBA.command; do
  if [[ -f "$TMP_DIR/unpacked/$item" ]]; then
    cp -f "$TMP_DIR/unpacked/$item" "$ROOT_DIR/$item"
  fi
done

mkdir -p "$ROOT_DIR/tools" "$ROOT_DIR/assets/fonts" "$ROOT_DIR/assets/bgm" "$ROOT_DIR/assets/wzory_przed_i_po"
cp -Rf "$TMP_DIR/unpacked/tools/"* "$ROOT_DIR/tools/"
cp -Rf "$TMP_DIR/unpacked/assets/fonts/"* "$ROOT_DIR/assets/fonts/" 2>/dev/null || true
cp -Rf "$TMP_DIR/unpacked/assets/bgm/"* "$ROOT_DIR/assets/bgm/" 2>/dev/null || true
if [[ -f "$TMP_DIR/unpacked/assets/wzory_przed_i_po/index.html" ]]; then
  cp -f "$TMP_DIR/unpacked/assets/wzory_przed_i_po/index.html" "$ROOT_DIR/assets/wzory_przed_i_po/index.html"
fi

chmod +x "$ROOT_DIR/tools/"*.sh "$ROOT_DIR/tools/"*.py "$ROOT_DIR/AKTUALIZUJ_Z_GITHUBA.command" 2>/dev/null || true
xattr -dr com.apple.quarantine "$ROOT_DIR/tools" "$ROOT_DIR/AKTUALIZUJ_Z_GITHUBA.command" 2>/dev/null || true

# Jesli to swieza instalacja z samego GitHuba i brakuje plikow MP4 we wzory_przed_i_po, pobierz je jednorazowo z GitHub Release
if [[ ! -f "$ROOT_DIR/assets/wzory_przed_i_po/FL-01_PO.mp4" ]]; then
  echo "[1-RAZOWO] Pobieranie paczki wideo referencyjnych Przed/Po z GitHub Release..."
  REL_JSON="$TMP_DIR/release.json"
  AUTH_ARGS=()
  [[ -n "$TOKEN" ]] && AUTH_ARGS=(-H "Authorization: Bearer $TOKEN")
  if curl -fsSL "${AUTH_ARGS[@]}" "https://api.github.com/repos/${REPO_SLUG}/releases/latest" -o "$REL_JSON" 2>/dev/null; then
    ASSET_URL="$(python3 -c '
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
for a in d.get("assets") or []:
    if a.get("name") == "wzory_przed_i_po_mp4.zip":
        print(a.get("url", ""))
        break
' "$REL_JSON" 2>/dev/null || true)"
    if [[ -n "$ASSET_URL" ]]; then
      WZ_ZIP="$TMP_DIR/wzory.zip"
      if curl -fsSL -L "${AUTH_ARGS[@]}" -H "Accept: application/octet-stream" "$ASSET_URL" -o "$WZ_ZIP"; then
        unzip -qo "$WZ_ZIP" -d "$ROOT_DIR/assets/wzory_przed_i_po/"
        echo "[OK] Wzory wideo Przed/Po rozpakowane."
      fi
    fi
  fi
fi

echo ""
echo "[AKTUALIZACJA ZAKONCZONA POMYSLNIE]"
if [[ -f "$ROOT_DIR/VERSION.txt" ]]; then
  echo "Aktualna wersja: $(cat "$ROOT_DIR/VERSION.txt")"
fi
echo "Twoje foldery robocze i klucze ~/.martyna_env pozostaly nietkniete."
