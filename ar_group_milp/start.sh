#!/usr/bin/env bash
set -euo pipefail

# Simple launcher for the Simple Team Selection MILP app
# - Creates/uses a Python venv in .venv
# - Installs requirements (unless --skip-install)
# - Prints detected MILP solver (CBC/GLPK)
# - Starts Streamlit on $PORT (default 8501)

cd "$(dirname "$0")"

SKIP_INSTALL=0
REINSTALL=0
for arg in "$@"; do
  case "$arg" in
    --skip-install|--no-install) SKIP_INSTALL=1 ;;
    --reinstall) REINSTALL=1 ;;
  esac
done

VENV_DIR=".venv"
PYTHON_BIN="python3"

if [[ ! -d "$VENV_DIR" ]]; then
  echo "[setup] Creating virtualenv at $VENV_DIR"
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

source "$VENV_DIR/bin/activate"

if [[ $REINSTALL -eq 1 ]]; then
  echo "[setup] Reinstall requested: upgrading pip and reinstalling deps"
  python -m pip install --upgrade pip
  pip install --force-reinstall -r requirements.txt
elif [[ $SKIP_INSTALL -eq 1 ]]; then
  echo "[setup] Skipping dependency install per flag"
else
  echo "[setup] Installing/upgrading dependencies"
  python -m pip install --upgrade pip
  pip install -r requirements.txt
fi

echo "[check] Detecting MILP solver (SCIP)"
python - <<'PY'
from model import _detect_solver
name, _ = _detect_solver()
if name:
    print(f"[solver] Detected: {name}")
else:
    print("[solver] Warning: No SCIP solver detected. Install SCIP.")
PY

PORT="${PORT:-8501}"
echo "[run] Starting Streamlit on http://localhost:${PORT}"
exec streamlit run app.py --server.port "${PORT}" --server.headless true
