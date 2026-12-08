#!/usr/bin/env bash
DIR="$(cd "$(dirname "$0")" && pwd)"
bash "$DIR/tools/update_from_github.sh"
echo ""
read -rp "Nacisnij Enter, aby zamknac to okno..." _ || true
