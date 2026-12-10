"""Vizuális bemutató: kevés szöveg, színes kulcsok, hét jelenet.

Minden kulcsot egy színcsík jelöl (a kulcs első bájtjaiból). Ugyanaz a csík = ugyanaz a kulcs,
más csík = más kulcs. Így ránézésre látszik, hogy Alice és Bob ugyanarra a titokra jut,
és hogy minden üzenet más kulccsal megy. A háttérben ugyanaz a kód fut, mint a csevegőben,
és minden állítást ellenőrzünk is (assert): ha valami nem stimmel, a program hibával áll le.

    python -m demo.vizualis              mind a hét jelenet, Enterre lép tovább
    python -m demo.vizualis --jelenet 4  csak egy jelenet
    python -m demo.vizualis --folyamatos szünet nélkül (teszthez)
"""
from __future__ import annotations

import argparse
import copy
import os
import re
import sys

from e2ee import primitives as p
from e2ee.account import Account, ProtocolError
from e2ee.ratchet import RatchetError, kdf_ck
from e2ee.x3dh import PreKeyBundle, X3DHError, initiate, respond, safety_number

from demo.bemutato import World

COLOR = sys.stdout.isatty() or os.environ.get("E2EE_SZIN") == "1"


def _c(code: str) -> str:
    return f"\033[{code}m" if COLOR else ""


RESET, BOLD, DIM = _c("0"), _c("1"), _c("2")
RED, GREEN, YELLOW, BLUE, GREY = _c("1;31"), _c("1;32"), _c("1;33"), _c("1;34"), _c("90")
W = 30                     # egy oszlop szélessége
FAILS = (p.CryptoError, RatchetError, ProtocolError, X3DHError)


# -- rajzoló segédek -----------------------------------------------------------
def sw(data: bytes, n: int = 6) -> str:
    """Színcsík egy kulcshoz: n színes négyzet a kulcs első n bájtjából."""
    if not COLOR:
        return "[" + data[:3].hex() + "]"
    return "".join(f"\033[48;5;{16 + b % 216}m  " for b in data[:n]) + RESET


def _vlen(text: str) -> int:
    return len(re.sub(r"\033\[[0-9;]*m", "", text))


def _pad(text: str, width: int = W) -> str:
    return text + " " * max(0, width - _vlen(text))


def row(alice: str = "", server: str = "", bob: str = "") -> None:
    print(f"  {_pad(alice)}{GREY}│{RESET} {_pad(server)}{GREY}│{RESET} {bob}")


def scene(number: int, title: str, sub: str, columns: bool = True) -> None:
    if COLOR and sys.stdout.isatty():
        print("\033[2J\033[H", end="")
    line = "━" * 96
    print(f"{GREY}{line}{RESET}")
    print(f"  {BOLD}{number}/7  {title}{RESET}")
    print(f"  {GREY}{sub}{RESET}")
    print(f"{GREY}{line}{RESET}")
    if columns:
        row(f"{BLUE}ALICE{RESET}", f"{GREY}SZERVER (nem megbízható){RESET}", f"{GREEN}BOB{RESET}")
        row()
    else:
        print()


def ok(text: str) -> str:
    return f"{GREEN}✔ {text}{RESET}"


def no(text: str) -> str:
    return f"{RED}✘ {text}{RESET}"


def takeaway(text: str) -> None:
    print()
    print(f"  {YELLOW}➜ {text}{RESET}")


def fails(action) -> bool:
    try:
        action()
    except FAILS:
        return True
    return False


# -- a jelenetek -----------------------------------------------------------------
def s1_register() -> None:
    scene(1, "Regisztráció", "Bob előre feltölti a publikus kulcsait, aztán nyugodtan offline lehet.")
    w = World()
    bob = w.bob
    rec = w.server.users["bob"]
    row("", "◀── Bob kulcscsomagja", "")
    row("", f"IK   {sw(p.unb64(rec['ik_dh']))}", f"IK   {sw(bob.identity.dh_pub)} {GREY}+privát{RESET}")
    row("", f"SPK  {sw(p.unb64(rec['spk']))} ✍", f"SPK  {sw(bob.spk.pub)} {GREY}+privát{RESET}")
    opks = " ".join(sw(p.unb64(k), 1) for k in rec["opks"].values())
    row("", f"OPK  {opks}", f"OPK  ×{len(bob.opks)} {GREY}+privát{RESET}")
    row()
    row("", f"{GREY}csak publikus kulcsok{RESET}", f"{GREY}(offline){RESET}")
    assert all(len(p.unb64(k)) == 32 for k in rec["opks"].values())
    takeaway("A szerver egyetlen privát kulcsot sem kap. Az SPK-t Bob aláírta (✍), így nem hamisítható.")


def s2_x3dh() -> None:
    scene(2, "X3DH: közös titok, miközben Bob offline", "Ugyanaz a színcsík = ugyanaz a kulcs.")
    w = World()
    bundle = w.bundle("bob")
    row("Bob csomagja ◀──", f"IK, SPK ✍, OPK #{bundle.opk_id}", f"{GREY}(offline){RESET}")
    row(ok("aláírás rendben"), f"{GREY}OPK #{bundle.opk_id} törölve{RESET}", "")
    result = initiate(w.alice.identity, bundle)
    row(f"EK   {sw(result.ek_pub)} {GREY}új{RESET}", "", "")
    row(f"4 × DH  →  HKDF", "", "")
    row(f"{BOLD}SK   {sw(result.sk)}{RESET}", "", "")
    row()
    row("első üzenet ──▶", "IK_A, EK_A + rejtjelezett", "──▶ (online lesz)")
    opk = w.bob.opks[bundle.opk_id]
    sk_bob, _ = respond(w.bob.identity, w.bob.spk, opk, w.alice.identity.dh_pub, result.ek_pub)
    row("", f"{GREY}az SK-t sosem látja{RESET}", "4 × DH  →  HKDF")
    row("", "", f"{BOLD}SK   {sw(sk_bob)}{RESET}")
    assert sk_bob == result.sk
    takeaway("Két külön számítás, ugyanaz a titok: Alice és Bob soha nem küldte el egymásnak az SK-t.")


def s3_server_view() -> None:
    scene(3, "Mit lát a szerver?", "Ugyanaz az üzenet három helyen.")
    w = World()
    w.alice.start_session("bob", w.bundle("bob"))
    secret = "A PIN-kódom 4921."
    w.send(w.alice, "bob", secret)
    seen = w.server.seen[-1]
    received = w.deliver(w.bob)[0][1]
    ct = seen["ct"]
    row(f"„{secret}”", f"alice → bob, {seen['bytes']} bájt", f"„{received}”")
    for i in range(0, min(len(ct), 78), 26):
        row("", f"{GREY}{ct[i:i + 26]}{RESET}", "")
    row()
    row(ok("titkosítva"), ok("olvashatatlan"), ok("visszafejtve"))
    assert secret.encode() not in p.unb64(ct) and received == secret
    takeaway("A szerver csak metaadatot lát: ki, kinek, mikor, mekkorát. A tartalmat nem.")


def s4_new_key_per_message() -> None:
    scene(4, "Double Ratchet: minden üzenethez új kulcs",
          "MK = üzenetkulcs (mindig más)   RK = gyökérkulcs (irányváltáskor új)", columns=False)
    w = World()
    w.alice.start_session("bob", w.bundle("bob"))
    script = [(w.alice, "bob", "Szia!"), (w.alice, "bob", "Itt vagy?"), (w.bob, "alice", "Igen!"),
              (w.alice, "bob", "5-kor?"), (w.bob, "alice", "Rendben.")]
    print(f"  {GREY}{'':4}{'üzenet':<26}{'MK (üzenetkulcs)':<22}{'RK (gyökérkulcs)'}{RESET}")
    seen_mk, last_rk = set(), None
    for sender, to, text in script:
        receiver = w.bob if to == "bob" else w.alice
        state = sender.sessions[to].ratchet
        mk = kdf_ck(state.cks)[1]                      # ezt a kulcsot fogja használni ez az üzenet
        w.send(sender, to, text)
        assert w.deliver(receiver) == [(sender.name, text)]
        rk = w.alice.sessions["bob"].ratchet.rk
        arrow = f"{BLUE}A → B{RESET}" if sender is w.alice else f"{GREEN}B → A{RESET}"
        mark = f" {YELLOW}új{RESET}" if last_rk is not None and rk != last_rk else ""
        print(f"  {arrow}  {_pad(text, 18)}  {sw(mk)}         {sw(rk)}{mark}")
        assert mk not in seen_mk
        seen_mk.add(mk)
        last_rk = rk
    takeaway("Minden MK más (szimmetrikus ratchet). Ha megfordul az irány, új RK (DH ratchet).")


def s5_tamper() -> None:
    scene(5, "Támadás: módosítás és visszajátszás", "A szerver vagy a hálózat belenyúl az üzenetbe.")
    w = World()
    w.connect()
    msg = w.alice.encrypt("bob", "Utalj 100 lejt Carolnak.")
    flipped = dict(msg)
    raw = bytearray(p.unb64(msg["ct"]))
    raw[0] ^= 1
    flipped["ct"] = p.b64(bytes(raw))
    renumbered = dict(msg, header=dict(msg["header"], n=msg["header"]["n"] + 1))
    row("„Utalj 100 lejt…” ──▶", "1 bit átírva", ok("elutasítva"))
    assert fails(lambda: w.bob.decrypt(flipped))
    row("", "sorszám átírva a fejlécben", ok("elutasítva"))
    assert fails(lambda: w.bob.decrypt(renumbered))
    row("", "eredeti üzenet", ok("„Utalj 100 lejt…”"))
    assert w.bob.decrypt(msg)[1] == "Utalj 100 lejt Carolnak."
    row("", "ugyanaz még egyszer", ok("elutasítva"))
    assert fails(lambda: w.bob.decrypt(msg))
    takeaway("A Poly1305 címke minden bitet véd, a fejlécet is. Egy üzenetkulcs csak egyszer működik.")


def s6_key_theft() -> None:
    scene(6, "Kulcslopás: mit ér a támadó Bob ellopott állapotával?",
          "forward secrecy = a múlt védett   post-compromise security = a jövő helyreáll", columns=False)
    w = World()
    w.alice.start_session("bob", w.bundle("bob"))
    old = []
    for text in ("régi 1", "régi 2"):
        old.append(w.send(w.alice, "bob", text))
        w.deliver(w.bob)
    w.send(w.bob, "alice", "ok")
    w.deliver(w.alice)
    thief = copy.deepcopy(w.bob)                       # a lopás pillanata
    old_ok = [not fails(lambda m=m: copy.deepcopy(thief).decrypt(m)) for m in old]
    m_next = w.send(w.alice, "bob", "következő")
    next_ok = not fails(lambda: copy.deepcopy(thief).decrypt(m_next))
    w.deliver(w.bob)
    w.send(w.bob, "alice", "válasz: új DH kulcs")    # Bob új, a támadó által nem ismert kulcspárral válaszol
    w.deliver(w.alice)
    m_after = w.send(w.alice, "bob", "utána")
    after_ok = not fails(lambda: thief.decrypt(m_after))
    assert w.deliver(w.bob) == [("alice", "utána")]
    assert old_ok == [False, False] and next_ok and not after_ok

    print(f"  {GREY}idő {'─' * 84}▶{RESET}")
    top = ["régi 1", "régi 2", f"{RED}▼ LOPÁS{RESET}", "következő", "Bob válaszol", "utána"]
    bottom = [ok("zárva"), ok("zárva"), "", f"{RED}! olvassa{RESET}", f"{GREY}új DH kulcs{RESET}", ok("zárva")]
    print("  " + "".join(_pad(c, 15) for c in top))
    print("  " + "".join(_pad(c, 15) for c in bottom))
    takeaway("A múlt zárva marad (forward secrecy), és egy oda-vissza váltás után a támadó kiesik (PCS).")


def s7_mitm() -> None:
    scene(7, "MITM: amit a protokoll egyedül nem tud kiszűrni", "A szerver Bob teljes kulcscsomagját kicseréli.")
    w = World()
    mallory = Account.create("bob")
    fake = PreKeyBundle.from_dict({k: v for k, v in mallory.registration().items() if k not in ("opks", "user")})
    w.alice.start_session("bob", fake)
    m = w.alice.encrypt("bob", "titok")
    assert mallory.decrypt(m)[1] == "titok"
    a_num = w.alice.safety_number("bob")
    b_num = safety_number(w.bob.identity.dh_pub, w.alice.identity.dh_pub)
    assert a_num != b_num
    row("„titok” ──▶", f"{RED}Mallory csomagja{RESET}", "")
    row("", f"{RED}Mallory elolvassa{RESET}", "")
    row()
    print(f"  Biztonsági szám Alice-nál:  {RED}{a_num}{RESET}")
    print(f"  Biztonsági szám Bobnál:     {GREEN}{b_num}{RESET}")
    print(f"  {RED}✘ nem egyezik → a MITM lelepleződik{RESET}")
    takeaway("Az aláírás itt nem segít (Mallory a sajátjával ír alá). Csak a biztonsági szám összevetése.")


SCENES = [s1_register, s2_x3dh, s3_server_view, s4_new_key_per_message, s5_tamper, s6_key_theft, s7_mitm]


def main() -> None:
    parser = argparse.ArgumentParser(description="Vizuális bemutató: X3DH + Double Ratchet")
    parser.add_argument("--jelenet", type=int, help="csak ez a jelenet (1-7)")
    parser.add_argument("--folyamatos", action="store_true", help="szünet nélkül")
    args = parser.parse_args()
    chosen = [SCENES[args.jelenet - 1]] if args.jelenet else SCENES
    for s in chosen:
        s()
        if not args.folyamatos and s is not chosen[-1]:
            input(f"\n  {GREY}[Enter]{RESET}")
    print()


if __name__ == "__main__":
    main()
