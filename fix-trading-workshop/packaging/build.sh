#!/usr/bin/env bash
#
# Build standalone executables for the workshop so participants don't need
# Python or a C++ toolchain -- they just download and run the binary.
#
# Produces (in dist/, for the CURRENT operating system only):
#   fix-exchange   the exchange. When run, it seeds a `student/` folder next to
#                  itself with the two editable TODO files (dispatcher.py,
#                  matching_engine.py) and loads them at launch -- so
#                  participants edit those plain files and re-run, no rebuild.
#   fix-client     the trading client. Nothing to edit; just run it (optionally
#                  --host <exchange-ip>) and trade.
#
# PyInstaller only builds for the OS you run it on. Run this on macOS for the
# mac binaries; run the same script on Windows (Git Bash / WSL) for fix-*.exe,
# and on Linux for Linux binaries.
#
# Usage:   bash packaging/build.sh
# The Python used must have `quickfix` installed (it gets bundled into the
# binary). Override which Python to use with:  PYTHON=/path/to/python bash packaging/build.sh
set -euo pipefail

# Run from the project root (this script lives in packaging/).
cd "$(dirname "$0")/.."

# Pick a Python that has quickfix installed: $PYTHON, else a nearby venv, else python3.
if [[ -n "${PYTHON:-}" ]]; then
  PY="$PYTHON"
elif [[ -x "../.venv/bin/python" ]]; then
  PY="../.venv/bin/python"
elif [[ -x ".venv/bin/python" ]]; then
  PY=".venv/bin/python"
else
  PY="python3"
fi
echo "Using Python: $PY"

# quickfix must be importable by this Python (it is bundled into the binary).
if ! "$PY" -c "import quickfix" 2>/dev/null; then
  echo "ERROR: 'quickfix' is not installed for $PY. Install it first:" >&2
  echo "       $PY -m pip install -r requirements.txt" >&2
  exit 1
fi

# Ensure PyInstaller is available.
"$PY" -m pip install --quiet --upgrade pyinstaller

# --add-data uses ':' on macOS/Linux and ';' on Windows.
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) SEP=";" ;;
  *) SEP=":" ;;
esac

rm -rf build dist ./*.spec

common_flags=(--onefile --clean --noconfirm --paths . --collect-all quickfix)

echo ">>> Building fix-exchange (editable-TODO) ..."
"$PY" -m PyInstaller "${common_flags[@]}" --name fix-exchange \
  --add-data "config/acceptor.cfg${SEP}config" \
  --add-data "exchange/spec/FIX44.xml${SEP}exchange/spec" \
  --add-data "exchange/dispatcher.py${SEP}student_template" \
  --add-data "exchange/matching_engine.py${SEP}student_template" \
  packaging/exchange_entry.py

echo ">>> Building fix-client ..."
"$PY" -m PyInstaller "${common_flags[@]}" --name fix-client \
  --add-data "config/client.cfg.template${SEP}config" \
  --add-data "exchange/spec/FIX44.xml${SEP}exchange/spec" \
  packaging/client_entry.py

echo ""
echo "Done. Executables are in dist/:"
ls -la dist/ | sed 's/^/  /'
echo ""
echo "macOS note: the binaries are unsigned, so Gatekeeper will block them on"
echo "first launch. Clear the quarantine flag before handing them out, e.g.:"
echo "  xattr -dr com.apple.quarantine dist/fix-exchange dist/fix-client"
