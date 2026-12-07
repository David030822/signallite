"""Parancssoros csevegő.

Indítás (külön terminálokban):
    python -m e2ee.server
    python -m e2ee.cli alice --reszletes
    python -m e2ee.cli bob --reszletes

Parancsok a csevegőben:
    /chat <név>    partner kiválasztása (ha még nincs munkamenet, X3DH-val létrejön)
    /szam          biztonsági szám a jelenlegi partnerrel (össze kell vetni egy másik csatornán)
    /allapot       a ratchet állapota (a kulcsoknak csak az eleje látszik)
    /szerver       mit látott eddig a szerver
    /segitseg      ez a lista
    /kilep         kilépés (az állapot titkosítva elmentődik)
Minden más sor üzenetként megy a kiválasztott partnernek.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
import threading
import time
from typing import Optional

from . import storage
from .account import Account, ProtocolError
from .client import ServerClient, ServerError
from .primitives import CryptoError
from .ratchet import RatchetError
from .x3dh import X3DHError

_COLOR = sys.stdout.isatty()
DIM, GREEN, RED, RESET = ("\033[2m", "\033[32m", "\033[31m", "\033[0m") if _COLOR else ("", "", "", "")
LOW_OPK = 3            # ha ennél kevesebb OPK marad a szerveren, újakat töltünk fel


class Chat:
    def __init__(self, account: Account, server: ServerClient, state_path: str, password: str, verbose: bool):
        self.account, self.server = account, server
        self.state_path, self.password = state_path, password
        self.peer: Optional[str] = None
        self.lock = threading.Lock()
        self.running = True
        if verbose:
            account.on_event = lambda text: print(f"{DIM}    {text}{RESET}", flush=True)

    def save(self) -> None:
        storage.save(self.state_path, self.password, self.account)

    # -- bejövő üzenetek (háttérszál) --------------------------------------------
    def poll_once(self) -> None:
        with self.lock:
            messages, opks_left = self.server.fetch(self.account)
            for message in messages:
                try:
                    sender, text = self.account.decrypt(message)
                    print(f"\r{GREEN}{sender}:{RESET} {text}", flush=True)
                except (CryptoError, RatchetError, ProtocolError, X3DHError, KeyError, ValueError) as exc:
                    print(f"\r{RED}! elutasított üzenet ({message.get('from', '?')}): {exc}{RESET}", flush=True)
            if opks_left < LOW_OPK:
                self.account.new_one_time_prekeys(5)
                self.server.register(self.account)
            if messages or opks_left < LOW_OPK:
                self.save()

    def poll_loop(self) -> None:
        while self.running:
            try:
                self.poll_once()
            except ServerError as exc:
                print(f"\r{RED}! {exc}{RESET}", flush=True)
                time.sleep(3)
            time.sleep(1)

    # -- parancsok -----------------------------------------------------------------
    def select_peer(self, peer: str) -> None:
        if peer == self.account.name:
            print("Magadnak nem küldhetsz üzenetet.")
            return
        with self.lock:
            if peer not in self.account.sessions:
                bundle = self.server.fetch_bundle(peer)
                self.account.start_session(peer, bundle)
                self.save()
                print(f"Új munkamenet vele: {peer}. Biztonsági szám: {self.account.safety_number(peer)}")
            self.peer = peer
        print(f"Mostantól neki írsz: {peer}")

    def send(self, text: str) -> None:
        if self.peer is None:
            print("Előbb válassz partnert: /chat <név>")
            return
        with self.lock:
            message = self.account.encrypt(self.peer, text)
            self.server.send(self.peer, message)
            self.save()

    def show_state(self) -> None:
        with self.lock:
            if not self.account.sessions:
                print("Még nincs munkamenet.")
            for peer, session in self.account.sessions.items():
                print(f"munkamenet ({peer}): {session.ratchet.describe()}")
            print(f"Saját OPK-k (privát rész helyben): {len(self.account.opks)} db")

    def show_server(self) -> None:
        status = self.server.status()
        for user, info in status["users"].items():
            print(f"  {user}: {info['opks']} OPK a szerveren, {info['queued']} várakozó üzenet")
        for item in status["seen"][-10:]:
            print(f"  {item['from']} → {item['to']} | {item['type']} | {item['bytes']} bájt | ct={item['ct'][:32]}…")

    def handle(self, line: str) -> None:
        if not line:
            return
        if not line.startswith("/"):
            self.send(line)
            return
        command, _, arg = line.partition(" ")
        if command == "/chat" and arg.strip():
            self.select_peer(arg.strip())
        elif command == "/szam":
            if self.peer and self.peer in self.account.sessions:
                print(f"Biztonsági szám ({self.account.name} ↔ {self.peer}): {self.account.safety_number(self.peer)}")
            else:
                print("Nincs kiválasztott partner vagy még nincs vele munkamenet.")
        elif command == "/allapot":
            self.show_state()
        elif command == "/szerver":
            self.show_server()
        elif command == "/segitseg":
            print(__doc__)
        elif command == "/kilep":
            self.running = False
        else:
            print("Ismeretlen parancs. Súgó: /segitseg")


def main() -> None:
    parser = argparse.ArgumentParser(description="E2EE csevegő (X3DH + Double Ratchet)")
    parser.add_argument("nev", help="felhasználónév, pl. alice")
    parser.add_argument("--szerver", default="http://127.0.0.1:8080", help="a közvetítő szerver címe")
    parser.add_argument("--allapot", default=None, help="az állapotfájl helye (alap: ./allapot_<név>.bin)")
    parser.add_argument("--jelszo", default=None, help="jelszó az állapotfájlhoz (ha nincs megadva, rákérdez)")
    parser.add_argument("--reszletes", action="store_true", help="a protokoll lépéseinek kiírása")
    args = parser.parse_args()

    state_path = args.allapot or f"allapot_{args.nev}.bin"
    password = args.jelszo or os.environ.get("E2EE_JELSZO") or getpass.getpass("Jelszó az állapotfájlhoz: ")
    server = ServerClient(args.szerver)

    try:
        if os.path.exists(state_path):
            account = storage.load(state_path, password)
            print(f"Betöltve: {state_path} ({len(account.sessions)} munkamenet)")
        else:
            account = Account.create(args.nev)
            print(f"Új fiók: {args.nev} (identitáskulcs, SPK és {len(account.opks)} OPK generálva)")
        server.register(account)
    except CryptoError:
        sys.exit("Hibás jelszó vagy sérült állapotfájl.")
    except ServerError as exc:
        sys.exit(f"Nem sikerült a regisztráció: {exc}")

    chat = Chat(account, server, state_path, password, args.reszletes)
    chat.save()
    threading.Thread(target=chat.poll_loop, daemon=True).start()
    print("Parancsok: /chat <név>, /szam, /allapot, /szerver, /segitseg, /kilep")

    while chat.running:
        try:
            line = input().strip()
        except (EOFError, KeyboardInterrupt):
            break
        try:
            chat.handle(line)
        except (ServerError, ProtocolError, RatchetError, X3DHError, CryptoError) as exc:
            print(f"{RED}! {exc}{RESET}")
    chat.running = False
    with chat.lock:
        chat.save()
    print("Állapot elmentve, kilépés.")


if __name__ == "__main__":
    main()
