#!/usr/bin/env bash
# Avvia l'istanza del laboratorio: il worktree di valutazione, con dati propri
# e porte dedicate, così convive con l'app ordinaria (8000/5173).
set -euo pipefail

LAB="${MAPI_LAB_DIR:-/home/montesano/tesi-valutazione-20261111}"
export MAPI_BACKEND_PORT="${MAPI_BACKEND_PORT:-8100}"
export MAPI_FRONTEND_PORT="${MAPI_FRONTEND_PORT:-5273}"

if [ ! -x "$LAB/start.sh" ]; then
  echo "Worktree del laboratorio non trovato: $LAB" >&2
  exit 1
fi
echo "Laboratorio: $LAB (commit $(git -C "$LAB" rev-parse --short HEAD))"
echo "Dati: $LAB/backend/data"
cd "$LAB"
exec ./start.sh "$@"
