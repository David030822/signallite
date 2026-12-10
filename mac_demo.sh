#!/usr/bin/env bash
# Bemutató macOS-en.
#   ./mac_demo.sh               élő csevegés: szerver, Bob és Alice három Terminal ablakban, egymás mellett
#   ./mac_demo.sh vizualis      a vizuális bemutató: 7 jelenet színes kulcsokkal (Enterre lép); egy jelenet: ./mac_demo.sh vizualis 4
#   ./mac_demo.sh forgatokonyv  a 10 lépéses forgatókönyv (Enterre lép tovább); pl. csak egy lépés: ./mac_demo.sh forgatokonyv 9
# Az első futtatáskor a macOS engedélyt kérhet, hogy a Terminal vezérelje a Terminalt: engedélyezd.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-8080}"
cd "$DIR"
[ -x .venv/bin/python ] || { echo "Előbb futtasd: ./mac_setup.sh"; exit 1; }

if [ "${1:-}" = "vizualis" ]; then
  if [ -n "${2:-}" ]; then exec .venv/bin/python -m demo.vizualis --jelenet "$2"; fi
  exec .venv/bin/python -m demo.vizualis
fi

if [ "${1:-}" = "forgatokonyv" ]; then
  if [ -n "${2:-}" ]; then exec .venv/bin/python -m demo.bemutato --lepes "$2"; fi
  exec .venv/bin/python -m demo.bemutato --szunet
fi

# Tiszta kezdés: a szerver mindent a memóriában tart, ezért a régi állapotfájlok nem illenének hozzá.
rm -f allapot_*.bin
OLD="$(lsof -ti tcp:"$PORT" || true)"
if [ -n "$OLD" ]; then echo "A $PORT porton már fut valami (PID $OLD), leállítom."; kill $OLD; sleep 1; fi

PRE="cd '$DIR' && source .venv/bin/activate && export E2EE_JELSZO=demo && clear && "
URL="http://127.0.0.1:$PORT"

open_window() {   # $1 = parancs, $2 = oszlop (0, 1, 2)
  osascript - "$1" "$2" <<'OSA' >/dev/null
on run argv
  set cmd to item 1 of argv
  set col to (item 2 of argv) as integer
  tell application "Finder" to set sb to bounds of window of desktop
  set w to (item 3 of sb) div 3
  set h to item 4 of sb
  tell application "Terminal"
    activate
    do script cmd
    set bounds of front window to {col * w, 25, (col + 1) * w, h}
  end tell
end run
OSA
}

open_window "${PRE}python -m e2ee.server --port $PORT" 0
for _ in $(seq 1 50); do nc -z 127.0.0.1 "$PORT" 2>/dev/null && break; sleep 0.2; done
nc -z 127.0.0.1 "$PORT" 2>/dev/null || { echo "A szerver nem indult el a $PORT porton."; exit 1; }
open_window "${PRE}python -m e2ee.cli bob --reszletes --szerver $URL" 1
sleep 1.5   # Bob regisztráljon, mielőtt Alice lekéri a kulcscsomagját
open_window "${PRE}python -m e2ee.cli alice --reszletes --szerver $URL" 2

cat <<'TXT'
Elindult: szerver (bal), Bob (közép), Alice (jobb).
Alice ablakában:  /chat bob   majd írj üzenetet.
Hasznos parancsok:  /szam (biztonsági szám, a két ablakban egyeznie kell)  /allapot  /szerver  /kilep
Betűméret: Cmd + a Terminal ablakokban.
TXT
