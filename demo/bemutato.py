"""Forgatókönyv szerinti bemutató: a protokoll lépései és a támadások egy folyamatban, hálózat nélkül.

Ugyanazt a kódot futtatja, mint a csevegő (fiók, X3DH, Double Ratchet, a szerver logikája),
csak a szervert közvetlenül hívja, nem HTTP-n. Minden lépés kiírja, mi történik, és ellenőrzi
is az elvárt eredményt: ha valami nem úgy sül el, a program hibával áll le.

    python -m demo.bemutato              az összes lépés egymás után
    python -m demo.bemutato --szunet     minden lépés után Enterre vár (élő bemutatóhoz)
    python -m demo.bemutato --lepes 7    csak a 7. lépés
"""
from __future__ import annotations

import argparse
import copy
import sys

from e2ee import primitives as p
from e2ee.account import Account, ProtocolError
from e2ee.ratchet import RatchetError, RatchetState
from e2ee.server import RelayState, canonical
from e2ee.x3dh import PreKeyBundle, X3DHError, respond, safety_number

BOLD, DIM, GREEN, RED, RESET = (
    ("\033[1m", "\033[2m", "\033[32m", "\033[31m", "\033[0m") if sys.stdout.isatty() else ("",) * 5
)


def title(number: int, text: str) -> None:
    print(f"\n{BOLD}{number}. {text}{RESET}")


def ok(text: str) -> None:
    print(f"   {GREEN}✔{RESET} {text}")


def info(text: str) -> None:
    print(f"   {text}")


def must_fail(action, label: str) -> None:
    """A támadásnak el kell buknia; ha mégis sikerül, az hiba a megvalósításban."""
    try:
        action()
    except (p.CryptoError, RatchetError, ProtocolError, X3DHError) as exc:
        ok(f"{label}: elutasítva ({exc})")
        return
    raise SystemExit(f"{RED}HIBA: {label} nem bukott el!{RESET}")


class World:
    """A szereplők: Alice, Bob és a (nem megbízható) szerver."""

    def __init__(self, verbose: bool = False, opk_count: int = 5):
        self.server = RelayState(verbose=False)
        self.alice = Account.create("alice", opk_count)
        self.bob = Account.create("bob", opk_count)
        if verbose:
            self.alice.on_event = self.bob.on_event = lambda text: print(f"   {DIM}{text}{RESET}")
        for account in (self.alice, self.bob):
            self.register(account)

    def register(self, account: Account) -> None:
        body = account.registration()
        body["sig"] = p.b64(account.sign(canonical(body)))
        code, reply = self.server.register(body)
        assert code == 200, reply

    def bundle(self, user: str) -> PreKeyBundle:
        code, reply = self.server.bundle(user)
        assert code == 200, reply
        return PreKeyBundle.from_dict(reply)

    def send(self, sender: Account, to: str, text: str) -> dict:
        """Titkosít, és átadja a szervernek. Visszaadja, amit a szerver (és egy lehallgató) lát."""
        message = sender.encrypt(to, text)
        self.server.send({"to": to, "message": message})
        return message

    def deliver(self, receiver: Account) -> list[tuple[str, str]]:
        """A címzett letölti és visszafejti a várakozó üzeneteit."""
        messages, self.server.queues[receiver.name] = self.server.queues[receiver.name], []
        return [receiver.decrypt(m) for m in messages]

    def connect(self) -> None:
        """Alice munkamenetet nyit Bobbal, és váltanak egy-egy üzenetet."""
        self.alice.start_session("bob", self.bundle("bob"))
        self.send(self.alice, "bob", "Szia Bob!")
        self.deliver(self.bob)
        self.send(self.bob, "alice", "Szia Alice!")
        self.deliver(self.alice)


# ---------------------------------------------------------------------------
# A lépések
# ---------------------------------------------------------------------------
def step_register() -> None:
    title(1, "Regisztráció: a kulcscsomagok feltöltése")
    w = World()
    record = w.server.users["bob"]
    info(f"Bob feltöltötte: IK={p.short(p.unb64(record['ik_dh']))}, SPK={p.short(p.unb64(record['spk']))} "
         f"(aláírva), {len(record['opks'])} db OPK")
    info("A szerveren csak publikus kulcsok vannak. Bob ezután akár offline is lehet.")
    assert all(len(p.unb64(k)) == 32 for k in record["opks"].values())
    ok("a szerver egyetlen privát kulcsot sem ismer")


def step_x3dh() -> None:
    title(2, "X3DH: Alice kiszámolja a közös titkot, miközben Bob offline van")
    w = World(verbose=True)
    bundle = w.bundle("bob")
    info(f"A szerver kiadta Bob csomagját, benne az OPK #{bundle.opk_id}; ezt az OPK-t rögtön törölte is.")
    w.alice.start_session("bob", bundle)
    info("Alice ellenőrizte az SPK aláírását, generált egy efemer kulcsot (EK), és kiszámolta:")
    info("   DH1 = DH(IK_A, SPK_B)   DH2 = DH(EK_A, IK_B)   DH3 = DH(EK_A, SPK_B)   DH4 = DH(EK_A, OPK_B)")
    info("   SK  = HKDF(DH1 ‖ DH2 ‖ DH3 ‖ DH4)")
    first = w.send(w.alice, "bob", "Szia Bob, ez az első üzenet!")
    info(f"Az első üzenet viszi az X3DH-hoz kellő publikus adatokat: IK_A, EK_A, SPK #{first['spk_id']}, OPK #{first['opk_id']}")
    info("Bob most jön online, és ugyanazt a négy DH-t számolja ki a saját privát kulcsaival:")
    received = w.deliver(w.bob)
    assert received == [("alice", "Szia Bob, ez az első üzenet!")]
    ok(f"Bob visszafejtette: „{received[0][1]}” – tehát mindketten ugyanazt az SK-t kapták")
    assert first["opk_id"] not in w.bob.opks
    ok("Bob törölte a felhasznált OPK privát részét")


def step_server_view() -> None:
    title(3, "Mit lát a szerver?")
    w = World()
    w.alice.start_session("bob", w.bundle("bob"))
    secret = "A PIN-kódom 4921."
    w.send(w.alice, "bob", secret)
    seen = w.server.seen[-1]
    info(f"Alice ezt küldte: „{secret}”")
    info(f"A szerver ezt tárolja: feladó={seen['from']}, címzett={seen['to']}, típus={seen['type']}, "
         f"{seen['bytes']} bájt")
    info(f"   ct = {seen['ct']}")
    assert secret.encode() not in p.unb64(seen["ct"])
    ok("a nyílt szöveg nem szerepel a tárolt adatban; a szerver csak metaadatot ismer (ki, kinek, mikor, mekkorát)")


def step_ratchet() -> None:
    title(4, "Double Ratchet: minden üzenethez új kulcs")
    w = World(verbose=True)
    w.alice.start_session("bob", w.bundle("bob"))
    script = [(w.alice, "bob", "Szia!"), (w.alice, "bob", "Itt vagy?"), (w.bob, "alice", "Igen, szia!"),
              (w.alice, "bob", "Találkozunk 5-kor?"), (w.bob, "alice", "Rendben.")]
    for sender, to, text in script:
        receiver = w.bob if to == "bob" else w.alice
        info(f"{BOLD}{sender.name} → {to}: „{text}”{RESET}")
        w.send(sender, to, text)
        assert w.deliver(receiver) == [(sender.name, text)]
    info("Alice állapota a végén:  " + w.alice.sessions["bob"].ratchet.describe())
    info("Bob állapota a végén:    " + w.bob.sessions["alice"].ratchet.describe())
    ok("ugyanazon a láncon a szimmetrikus ratchet lépett; irányváltáskor DH ratchet lépés történt (új gyökérkulcs)")


def step_out_of_order() -> None:
    title(5, "Kimaradt és felcserélt sorrendű üzenetek")
    w = World()
    w.connect()
    sent = [w.alice.encrypt("bob", f"{i}. üzenet") for i in (1, 2, 3)]
    info("Alice három üzenetet küld, de a hálózat a harmadikat hozza meg először.")
    assert w.bob.decrypt(sent[2]) == ("alice", "3. üzenet")
    kept = len(w.bob.sessions["alice"].ratchet.skipped)
    ok(f"Bob elolvasta a 3. üzenetet, és {kept} kihagyott üzenetkulcsot félretett")
    assert w.bob.decrypt(sent[0]) == ("alice", "1. üzenet")
    assert w.bob.decrypt(sent[1]) == ("alice", "2. üzenet")
    assert not w.bob.sessions["alice"].ratchet.skipped
    ok("a késve érkező 1. és 2. üzenet is olvasható; a félretett kulcsok használat után törlődtek")


def step_tamper() -> None:
    title(6, "Támadás: módosított üzenet, módosított fejléc, visszajátszás")
    w = World()
    w.connect()
    message = w.alice.encrypt("bob", "Utalj 100 lejt Carolnak.")

    flipped = dict(message)
    raw = bytearray(p.unb64(message["ct"]))
    raw[0] ^= 0x01
    flipped["ct"] = p.b64(bytes(raw))
    must_fail(lambda: w.bob.decrypt(flipped), "egy bit átbillentése a rejtjelezett szövegben")

    header = dict(message, header=dict(message["header"], n=message["header"]["n"] + 1))
    must_fail(lambda: w.bob.decrypt(header), "a fejléc sorszámának átírása (a fejléc az AEAD társított adata)")

    assert w.bob.decrypt(message) == ("alice", "Utalj 100 lejt Carolnak.")
    ok("az eredeti üzenet a sikertelen próbálkozások után is rendben megérkezik (az állapot nem sérült)")
    must_fail(lambda: w.bob.decrypt(message), "ugyanannak az üzenetnek a visszajátszása")


def step_forged_prekey() -> None:
    title(7, "Támadás: a szerver hamis prekey-t (SPK) ad ki")
    w = World()
    bundle = w.bundle("bob")
    _, evil_spk = p.dh_keypair()
    forged = PreKeyBundle(bundle.ik_dh, bundle.ik_sig, bundle.spk_id, evil_spk, bundle.spk_sig, bundle.opk_id, bundle.opk)
    info("A szerver kicseréli Bob SPK-ját a sajátjára, de Bob aláírását nem tudja hozzá elkészíteni.")
    must_fail(lambda: w.alice.start_session("bob", forged), "X3DH hamis SPK-val")


def step_mitm() -> None:
    title(8, "Támadás: MITM teljes kulcscserével, és a biztonsági szám")
    w = World()
    mallory = Account.create("bob")          # a támadó Bob nevében saját, érvényesen aláírt csomagot gyárt
    fake = PreKeyBundle.from_dict({k: v for k, v in mallory.registration().items() if k != "opks" and k != "user"})
    info("A szerver Bob csomagja helyett a támadó (Mallory) saját csomagját adja ki. Az aláírás érvényes,")
    info("hiszen Mallory a saját kulcsával írta alá, tehát az X3DH nem szakad meg:")
    w.alice.start_session("bob", fake)
    message = w.alice.encrypt("bob", "Ezt csak Bob olvashatja.")
    assert mallory.decrypt(message) == ("alice", "Ezt csak Bob olvashatja.")
    info(f"   {RED}Mallory elolvasta az üzenetet.{RESET} A protokoll önmagában ezt nem tudja megakadályozni.")
    alice_sees = w.alice.safety_number("bob")
    bob_sees = safety_number(w.bob.identity.dh_pub, w.alice.identity.dh_pub)
    info(f"   Alice képernyőjén a biztonsági szám: {alice_sees}")
    info(f"   Bob képernyőjén a biztonsági szám:   {bob_sees}")
    assert alice_sees != bob_sees
    ok("a két szám eltér: ha Alice és Bob egy másik csatornán összevetik, a támadás lelepleződik")


def step_forward_secrecy() -> None:
    title(9, "Forward secrecy: a ma ellopott kulcsok nem nyitják a tegnapi üzeneteket")
    w = World()
    w.alice.start_session("bob", w.bundle("bob"))
    recorded = []                                      # a lehallgató mindent rögzít a hálózaton
    for sender, to, text in [(w.alice, "bob", "1. titok"), (w.alice, "bob", "2. titok"),
                             (w.bob, "alice", "3. titok"), (w.alice, "bob", "4. titok")]:
        recorded.append(w.send(sender, to, text))
        w.deliver(w.bob if to == "bob" else w.alice)
    info(f"A támadó rögzített {len(recorded)} rejtjelezett üzenetet, majd megszerzi Bob TELJES jelenlegi állapotát")
    info("(identitáskulcs, SPK, a megmaradt OPK-k, a ratchet minden kulcsa).")
    for i, message in enumerate(recorded, 1):
        if message["from"] != "alice":
            continue
        thief = copy.deepcopy(w.bob)
        must_fail(lambda: thief.decrypt(message), f"a(z) {i}. rögzített üzenet visszafejtése az ellopott állapottal")
    # a kapcsolatfelvétel újraszámolása sem megy: a DH4-hez kellő OPK privát kulcs már nem létezik
    first = recorded[0]
    assert first["opk_id"] not in w.bob.opks
    sk_without_opk, ad = respond(w.bob.identity, w.bob.spk, None, p.unb64(first["ik"]), p.unb64(first["ek"]))
    rebuilt = RatchetState.init_responder(sk_without_opk, w.bob.spk.priv, w.bob.spk.pub, ad)
    from e2ee.ratchet import Header
    must_fail(lambda: rebuilt.decrypt(Header.from_dict(first["header"]), p.unb64(first["ct"])),
              "az X3DH újraszámolása az ellopott IK-val és SPK-val (OPK nélkül)")
    ok("a felhasznált üzenetkulcsok, lánckulcsok és az OPK törlődtek, ezért a múlt zárva marad")

    info("")
    info("Ellenpróba: mi van, ha a kapcsolatfelvételkor már nem volt OPK a szerveren (csak 3 DH)?")
    w2 = World(opk_count=0)
    w2.alice.start_session("bob", w2.bundle("bob"))
    first = w2.send(w2.alice, "bob", "OPK nélküli első üzenet")
    w2.deliver(w2.bob)
    sk, ad = respond(w2.bob.identity, w2.bob.spk, None, p.unb64(first["ik"]), p.unb64(first["ek"]))
    rebuilt = RatchetState.init_responder(sk, w2.bob.spk.priv, w2.bob.spk.pub, ad)
    leaked = rebuilt.decrypt(Header.from_dict(first["header"]), p.unb64(first["ct"])).decode()
    assert leaked == "OPK nélküli első üzenet"
    info(f"   {RED}Az ellopott IK + SPK elég volt: „{leaked}”{RESET}")
    ok("tanulság: az OPK és az SPK rendszeres cseréje védi a kapcsolatfelvétel üzeneteit (itt az SPK-csere nincs megvalósítva)")


def step_post_compromise() -> None:
    title(10, "Post-compromise security: a ratchet „kigyógyul” a kulcslopásból")
    w = World()
    w.connect()
    thief = copy.deepcopy(w.bob)
    info("A támadó most lemásolja Bob teljes állapotát, és ezután csak hallgatózik.")

    m1 = w.send(w.alice, "bob", "Ezt a támadó még látja.")
    assert thief.decrypt(m1)[1] == "Ezt a támadó még látja."
    info(f"   {RED}1. üzenet (Alice → Bob): a támadó elolvasta.{RESET} Megvan hozzá Bob ratchet privát kulcsa.")
    w.deliver(w.bob)                 # Bob is megkapja; közben új, a támadó számára ismeretlen kulcspárt generál

    w.send(w.bob, "alice", "Válaszolok, ezzel új DH kulcsot küldök.")
    w.deliver(w.alice)
    info("   Bob válaszolt: a fejlécben már az új ratchet kulcsa utazott, amelynek privát részét a támadó nem ismeri.")

    m2 = w.send(w.alice, "bob", "Ezt már csak Bob olvashatja.")
    must_fail(lambda: thief.decrypt(m2), "a következő Alice → Bob üzenet visszafejtése az ellopott állapottal")
    assert w.deliver(w.bob) == [("alice", "Ezt már csak Bob olvashatja.")]
    ok("Bob továbbra is olvas, a támadó kiesett: egy oda-vissza üzenetváltás új DH titkot kevert a gyökérkulcsba")
    info("   Megjegyzés: ez passzív támadó ellen igaz. Aki az ellopott kulcsokkal aktívan Bobnak adja ki magát,")
    info("   az ellen a biztonsági szám és az identitáskulcs cseréje véd, nem a ratchet.")


STEPS = [step_register, step_x3dh, step_server_view, step_ratchet, step_out_of_order, step_tamper,
         step_forged_prekey, step_mitm, step_forward_secrecy, step_post_compromise]


def main() -> None:
    parser = argparse.ArgumentParser(description="E2EE bemutató: a protokoll lépései és a támadások")
    parser.add_argument("--lepes", type=int, help="csak ez a lépés fusson (1-10)")
    parser.add_argument("--szunet", action="store_true", help="minden lépés után Enterre vár")
    args = parser.parse_args()
    chosen = [STEPS[args.lepes - 1]] if args.lepes else STEPS
    for step in chosen:
        step()
        if args.szunet and step is not chosen[-1]:
            input(f"\n{DIM}[Enter a folytatáshoz]{RESET}")
    print(f"\n{GREEN}Minden lépés az elvárt eredményt adta.{RESET}")


if __name__ == "__main__":
    main()
