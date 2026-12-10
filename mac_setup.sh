#!/usr/bin/env bash
# Egyszeri előkészítés macOS-en: virtuális környezet, függőségek, tesztek, forgatókönyv-ellenőrzés.
# Futtatás:  ./mac_setup.sh
set -euo pipefail
cd "$(dirname "$0")"

PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then
  echo "Nincs python3. Telepítsd: xcode-select --install  (vagy: brew install python)"; exit 1
fi
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' \
  || { echo "Python 3.9 vagy újabb kell, ez: $("$PY" --version)"; exit 1; }

[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt

echo "== Tesztek"
.venv/bin/python -m pytest -q
echo "== Forgatókönyv (csendben lefuttatva)"
.venv/bin/python -m demo.bemutato > /dev/null && echo "Mind a 10 lépés rendben."
echo
echo "Kész. Élő demó: ./mac_demo.sh    Forgatókönyv: ./mac_demo.sh forgatokonyv"
