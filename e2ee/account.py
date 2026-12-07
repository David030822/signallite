"""Felhasználói fiók: összeköti az X3DH-t és a Double Ratchetet, és kezeli a munkameneteket.

Egy fiók tartalma:
    * identitáskulcsok (IK), az aláírt prekey (SPK) és az egyszer használatos prekey-k (OPK),
    * partnerenként egy munkamenet (session), benne a ratchet állapota.

Az üzenetek hálózati formátuma JSON (a bináris mezők base64-ben), hogy a bemutatón olvasható
legyen, mit lát a szerver:

    {"type": "prekey" | "msg", "from": "...", "header": {"dh", "pn", "n"}, "ct": "..."}
    "prekey" típusnál ezen felül: "ik", "ek", "spk_id", "opk_id"  (az X3DH-hoz kell Bobnak)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from . import primitives as p
from .ratchet import Header, RatchetState
from .x3dh import (IdentityKeys, OneTimePreKey, PreKeyBundle, SignedPreKey, X3DHError,
                   initiate, respond, safety_number)


class ProtocolError(Exception):
    """Az üzenet nem illik egyik munkamenethez sem, vagy az identitás megváltozott."""


@dataclass
class Session:
    peer: str
    peer_ik: bytes                           # a partner DH identitáskulcsa (ezt hitelesíti az X3DH)
    ratchet: RatchetState
    handshake_ek: str                        # melyik kapcsolatfelvételből (EK) született a munkamenet
    pending_prekey: Optional[dict] = None    # kezdeményezőnél: az első válaszig minden üzenethez csatoljuk

    def to_dict(self) -> dict:
        return {"peer": self.peer, "peer_ik": p.b64(self.peer_ik), "ratchet": self.ratchet.to_dict(),
                "handshake_ek": self.handshake_ek, "pending_prekey": self.pending_prekey}

    @classmethod
    def from_dict(cls, d: dict) -> "Session":
        return cls(d["peer"], p.unb64(d["peer_ik"]), RatchetState.from_dict(d["ratchet"]),
                   d["handshake_ek"], d["pending_prekey"])


class Account:
    def __init__(self, name: str, identity: IdentityKeys, spk: SignedPreKey,
                 opks: dict[int, OneTimePreKey], next_opk_id: int = 0):
        self.name = name
        self.identity = identity
        self.spk = spk
        self.opks = opks
        self.next_opk_id = next_opk_id
        self.sessions: dict[str, Session] = {}
        self.on_event: Optional[Callable[[str], None]] = None    # részletes kiíráshoz (demó)

    # -- létrehozás ----------------------------------------------------------
    @classmethod
    def create(cls, name: str, opk_count: int = 10) -> "Account":
        identity = IdentityKeys.generate()
        account = cls(name, identity, SignedPreKey.generate(identity, 1), {})
        account.new_one_time_prekeys(opk_count)
        return account

    def new_one_time_prekeys(self, count: int) -> list[OneTimePreKey]:
        fresh = []
        for _ in range(count):
            opk = OneTimePreKey.generate(self.next_opk_id)
            self.opks[opk.id] = opk
            self.next_opk_id += 1
            fresh.append(opk)
        return fresh

    # -- amit a szerverre feltöltünk (csak publikus adatok) --------------------
    def registration(self) -> dict:
        return {
            "user": self.name,
            "ik_dh": p.b64(self.identity.dh_pub), "ik_sig": p.b64(self.identity.sig_pub),
            "spk_id": self.spk.id, "spk": p.b64(self.spk.pub), "spk_sig": p.b64(self.spk.signature),
            "opks": [{"id": o.id, "key": p.b64(o.pub)} for o in self.opks.values()],
        }

    def sign(self, message: bytes) -> bytes:
        """Aláírás az identitáskulccsal: így igazoljuk a szervernek, hogy mi kérünk valamit."""
        return p.sign(self.identity.sig_priv, message)

    # -- munkamenet indítása (Alice) -------------------------------------------
    def start_session(self, peer: str, bundle: PreKeyBundle) -> Session:
        result = initiate(self.identity, bundle)                      # X3DH
        ratchet = RatchetState.init_initiator(result.sk, bundle.spk, result.ad)
        ratchet.on_event = self._event_for(peer)
        session = Session(peer, bundle.ik_dh, ratchet, p.b64(result.ek_pub), pending_prekey={
            "ik": p.b64(self.identity.dh_pub), "ek": p.b64(result.ek_pub),
            "spk_id": result.spk_id, "opk_id": result.opk_id,
        })
        self.sessions[peer] = session
        self._note(peer, f"X3DH kész: SK={p.short(result.sk)}, "
                         f"{'4 DH (OPK-val)' if result.opk_id is not None else '3 DH (nem maradt OPK)'}")
        return session

    # -- küldés ----------------------------------------------------------------
    def encrypt(self, peer: str, text: str) -> dict:
        session = self.sessions.get(peer)
        if session is None:
            raise ProtocolError(f"nincs munkamenet vele: {peer}")
        header, ct = session.ratchet.encrypt(text.encode("utf-8"))
        message = {"type": "msg", "from": self.name, "header": header.to_dict(), "ct": p.b64(ct)}
        if session.pending_prekey:
            message.update(session.pending_prekey, type="prekey")
        return message

    # -- fogadás ---------------------------------------------------------------
    def decrypt(self, message: dict) -> tuple[str, str]:
        """Visszafejt egy beérkező üzenetet. Vissza: (feladó, szöveg)."""
        sender = message["from"]
        header = Header.from_dict(message["header"])
        ct = p.unb64(message["ct"])
        session = self.sessions.get(sender)

        if message["type"] == "prekey":
            ik_a = p.unb64(message["ik"])
            if session is not None and session.peer_ik != ik_a:
                raise ProtocolError(f"{sender} identitáskulcsa megváltozott: az üzenetet elutasítjuk")
            if session is None or session.handshake_ek != message["ek"]:
                # új kapcsolatfelvétel: csak akkor vesszük fel a munkamenetet, ha az első üzenet
                # hitelesítése is sikerül (különben bárki "nyithatna" munkamenetet más nevében)
                session = self._accept_session(sender, ik_a, message)
                text = session.ratchet.decrypt(header, ct)
                self.sessions[sender] = session
                return sender, text.decode("utf-8")
        elif session is None:
            raise ProtocolError(f"ismeretlen feladó, nincs munkamenet: {sender}")

        text = session.ratchet.decrypt(header, ct)
        session.pending_prekey = None        # a partner már ismeri a munkamenetet, nem kell több prekey fejléc
        return sender, text.decode("utf-8")

    def _accept_session(self, sender: str, ik_a: bytes, message: dict) -> Session:
        """Bob oldala: az első (prekey) üzenetből felépíti a munkamenetet."""
        if message["spk_id"] != self.spk.id:
            raise ProtocolError("ismeretlen prekey-azonosító (SPK)")
        opk = None
        if message.get("opk_id") is not None:
            # az OPK privát részét kivesszük és soha többé nem tároljuk: egyszer használatos
            opk = self.opks.pop(message["opk_id"], None)
            if opk is None:
                raise ProtocolError("az egyszer használatos prekey (OPK) már el lett használva")
        sk, ad = respond(self.identity, self.spk, opk, ik_a, p.unb64(message["ek"]))
        ratchet = RatchetState.init_responder(sk, self.spk.priv, self.spk.pub, ad)
        ratchet.on_event = self._event_for(sender)
        self._note(sender, f"X3DH kész (válaszoló oldal): SK={p.short(sk)}")
        return Session(sender, ik_a, ratchet, message["ek"])

    # -- ellenőrzés ------------------------------------------------------------
    def safety_number(self, peer: str) -> str:
        return safety_number(self.identity.dh_pub, self.sessions[peer].peer_ik)

    # -- mentés / betöltés -----------------------------------------------------
    def to_dict(self) -> dict:
        i, s = self.identity, self.spk
        return {
            "name": self.name,
            "identity": [p.b64(i.dh_priv), p.b64(i.dh_pub), p.b64(i.sig_priv), p.b64(i.sig_pub)],
            "spk": [s.id, p.b64(s.priv), p.b64(s.pub), p.b64(s.signature)],
            "opks": [[o.id, p.b64(o.priv), p.b64(o.pub)] for o in self.opks.values()],
            "next_opk_id": self.next_opk_id,
            "sessions": [sess.to_dict() for sess in self.sessions.values()],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Account":
        identity = IdentityKeys(*[p.unb64(v) for v in d["identity"]])
        s = d["spk"]
        spk = SignedPreKey(s[0], p.unb64(s[1]), p.unb64(s[2]), p.unb64(s[3]))
        opks = {o[0]: OneTimePreKey(o[0], p.unb64(o[1]), p.unb64(o[2])) for o in d["opks"]}
        account = cls(d["name"], identity, spk, opks, d["next_opk_id"])
        for sd in d["sessions"]:
            session = Session.from_dict(sd)
            session.ratchet.on_event = account._event_for(session.peer)
            account.sessions[session.peer] = session
        return account

    # -- részletes kiírás --------------------------------------------------------
    def _event_for(self, peer: str) -> Callable[[str], None]:
        return lambda text: self._note(peer, text)

    def _note(self, peer: str, text: str) -> None:
        if self.on_event:
            self.on_event(f"[{self.name}↔{peer}] {text}")


__all__ = ["Account", "Session", "ProtocolError", "X3DHError"]
