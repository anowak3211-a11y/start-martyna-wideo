#!/usr/bin/env bash
set -euo pipefail

echo "=========================================================="
echo "  KONFIGURACJA STANOWISKA AI WIDEO - MARTYNA (ZERO SUDO)"
echo "=========================================================="

mkdir -p "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$HOME/.martyna_ai_venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

# 1. Claude Code CLI (user-space, zero hasla Admina)
if ! command -v claude >/dev/null 2>&1; then
  echo "[1/4] Instalacja Claude Code w folderze domowym..."
  curl -fsSL https://claude.ai/install.sh | bash || echo "Uwaga: pominiecie instalatora CLI (masz aplikacje Claude Desktop)."
else
  echo "[1/4] Claude Code jest juz zainstalowany."
fi

# 2. Natywny FFmpeg + FFprobe (arm64 dla M1-M4 / amd64 dla Intela) bez pytania o Rosette i Admina
need_ff=0
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  need_ff=1
elif ! ffmpeg -version >/dev/null 2>&1 || ! ffprobe -version >/dev/null 2>&1; then
  need_ff=1
fi

if [[ "$need_ff" -eq 1 ]]; then
  ARCH="$(uname -m)"
  if [[ "$ARCH" == "arm64" ]]; then
    FF_ARCH="arm64"
  else
    FF_ARCH="amd64"
  fi
  echo "[2/4] Pobieranie natywnego FFmpeg + FFprobe ($FF_ARCH) do ~/.local/bin..."
  TMP_FF="$(mktemp -d)"
  curl -fL "https://ffmpeg.martin-riedl.de/redirect/latest/macos/${FF_ARCH}/release/ffmpeg.zip" -o "$TMP_FF/ffmpeg.zip"
  curl -fL "https://ffmpeg.martin-riedl.de/redirect/latest/macos/${FF_ARCH}/release/ffprobe.zip" -o "$TMP_FF/ffprobe.zip"
  unzip -qo "$TMP_FF/ffmpeg.zip" -d "$HOME/.local/bin/"
  unzip -qo "$TMP_FF/ffprobe.zip" -d "$HOME/.local/bin/"
  chmod +x "$HOME/.local/bin/ffmpeg" "$HOME/.local/bin/ffprobe"
  xattr -d com.apple.quarantine "$HOME/.local/bin/ffmpeg" "$HOME/.local/bin/ffprobe" 2>/dev/null || true
  rm -rf "$TMP_FF"
  "$HOME/.local/bin/ffmpeg" -version >/dev/null
  "$HOME/.local/bin/ffprobe" -version >/dev/null
  echo "[2/4] FFmpeg ($FF_ARCH) zweryfikowany pomyslnie."
else
  echo "[2/4] FFmpeg i FFprobe dzialaja poprawnie."
fi

# 3. Samodzielny Python 3.11 przez uv (ZERO wywolywania /usr/bin/python3 i ZERO popupu Xcode CLT z haslem Admina!)
if ! command -v uv >/dev/null 2>&1; then
  echo "[3/4] Pobieranie menedzera uv do ~/.local/bin..."
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" sh
fi

echo "[3/4] Instalacja samodzielnego Pythona 3.11 i bibliotek AI w ~/.martyna_ai_venv..."
"$(command -v uv || echo "$HOME/.local/bin/uv")" python install 3.11
if [[ ! -x "$HOME/.martyna_ai_venv/bin/python" ]]; then
  "$(command -v uv || echo "$HOME/.local/bin/uv")" venv --python 3.11 "$HOME/.martyna_ai_venv"
fi
"$(command -v uv || echo "$HOME/.local/bin/uv")" pip install --python "$HOME/.martyna_ai_venv/bin/python" \
  requests pillow numpy opencv-python-headless rapidocr_onnxruntime onnxruntime faster-whisper modal

# 4. Ukryty zapis kluczy API w ~/.martyna_env (chmod 600, BEZ eksportowania kluczy do ogolnego .zshrc!)
ENV_FILE="$HOME/.martyna_env"
touch "$ENV_FILE"
chmod 600 "$ENV_FILE"

echo ""
echo "[4/4] Podpiecie kluczy API (znaki nie wyswietlaja sie podczas wklejania - wklej i nacisnij Enter; puste = bez zmian):"
printf "  -> Wklej ELEVENLABS_API_KEY i nacisnij Enter: "
read -rs EL_KEY || true
echo ""
printf "  -> Wklej MODAL_TOKEN_ID (ak-...) i nacisnij Enter: "
read -rs MD_ID || true
echo ""
printf "  -> Wklej MODAL_TOKEN_SECRET (as-...) i nacisnij Enter: "
read -rs MD_SEC || true
echo ""
printf "  -> Wklej GITHUB_UPDATE_TOKEN (github_pat_... do auto-aktualizacji z GitHuba) i nacisnij Enter: "
read -rs GH_UPD || true
echo ""

"$HOME/.martyna_ai_venv/bin/python" - "$ENV_FILE" "$EL_KEY" "$MD_ID" "$MD_SEC" "$GH_UPD" <<'PY'
import os, shlex, sys

env_path, el_key, md_id, md_sec, gh_upd = sys.argv[1:6]
vals = {}
if os.path.exists(env_path):
    for line in open(env_path, encoding="utf-8"):
        line = line.strip()
        if line.startswith("export ") and "=" in line:
            k, v = line[7:].split("=", 1)
            if k != "PATH":
                vals[k] = v

if el_key.strip():
    vals["ELEVENLABS_API_KEY"] = shlex.quote(el_key.strip())
if md_id.strip():
    vals["MODAL_TOKEN_ID"] = shlex.quote(md_id.strip())
if md_sec.strip():
    vals["MODAL_TOKEN_SECRET"] = shlex.quote(md_sec.strip())
if gh_upd.strip():
    vals["GITHUB_UPDATE_TOKEN"] = shlex.quote(gh_upd.strip())

with open(env_path, "w", encoding="utf-8") as f:
    for k, v in sorted(vals.items()):
        f.write(f"export {k}={v}\n")
os.chmod(env_path, 0o600)
PY

# Do powloki dopisujemy wylacznie sam PATH narzedzi (klucze wczytuja bezposrednio skrypty z ~/.martyna_env)
for rc in "$HOME/.zshrc" "$HOME/.zprofile" "$HOME/.bashrc"; do
  touch "$rc"
  if ! grep -q ".martyna_ai_venv/bin" "$rc" 2>/dev/null; then
    printf '\nexport PATH="$HOME/.local/bin:$HOME/.martyna_ai_venv/bin:$PATH"\n' >> "$rc"
  fi
done

echo ""
echo "GOTOWE! Zamknij i otworz ponownie Terminal / Claude / Antigravity."
echo "Wszystkie narzedzia (ffmpeg arm64, python 3.11, whisper, modal L4, elevenlabs) sa aktywne."

ROOT_PACK="$(cd "$(dirname "$0")/.." && pwd)"
chmod +x "$ROOT_PACK/AKTUALIZUJ_Z_GITHUBA.command" "$ROOT_PACK/tools/"*.sh "$ROOT_PACK/tools/"*.py 2>/dev/null || true
xattr -dr com.apple.quarantine "$ROOT_PACK" 2>/dev/null || true
