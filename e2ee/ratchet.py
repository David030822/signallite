"""Double Ratchet: minden üzenethez új kulcs.

Két ratchet dolgozik együtt:

  * Szimmetrikus ratchet: a lánckulcsból (chain key, CK) HMAC-kel üzenetkulcs (message key, MK)
    és a következő lánckulcs lesz. Egyirányú, visszafelé nem számolható: ez adja a
    forward secrecy tulajdonságot.

  * DH ratchet: valahányszor megfordul a beszélgetés iránya, a küldő új X25519 kulcspárt
    generál. Az új DH titok bekerül a gyökérkulcsba (root key, RK), így aki egyszer
    megszerezte az állapotot, az hamar kiesik: ez a post-compromise security ("öngyógyítás").

Az állapot mezői a Signal specifikáció nevei szerint: DHs, DHr, RK, CKs, CKr, Ns, Nr, PN,
MKSKIPPED.
"""
from __future__ import annotations

import copy
import struct
from dataclasses import dataclass, field
from typing import Callable, Optional

from . import primitives as p

MAX_SKIP = 50                     # ennyi kihagyott üzenetkulcsot tárolunk legfeljebb egy láncon
_INFO_RK = b"SapiE2EE-RK-v1"
_INFO_MSG = b"SapiE2EE-MSG-v1"


class RatchetError(Exception):
    """Az üzenet nem dolgozható fel (pl. túl sok kihagyott üzenet, hiányzó lánc)."""


@dataclass
class Header:
    """Az üzenet nyílt fejléce. Nincs titkosítva, de az AEAD hitelesíti (associated data)."""
    dh: bytes      # a küldő aktuális ratchet publikus kulcsa
    pn: int        # az előző küldő lánc hossza (previous chain length)
    n: int         # az üzenet sorszáma a jelenlegi láncon

    def encode(self) -> bytes:
        return self.dh + struct.pack(">II", self.pn, self.n)

    def to_dict(self) -> dict:
        return {"dh": p.b64(self.dh), "pn": self.pn, "n": self.n}

    @classmethod
    def from_dict(cls, d: dict) -> "Header":
        return cls(p.unb64(d["dh"]), int(d["pn"]), int(d["n"]))


def kdf_rk(rk: bytes, dh_out: bytes) -> tuple[bytes, bytes]:
    """Gyökérlánc lépés: (új gyökérkulcs, új lánckulcs) = HKDF(salt=RK, ikm=DH kimenet)."""
    out = p.hkdf(dh_out, salt=rk, info=_INFO_RK, length=64)
    return out[:32], out[32:]


def kdf_ck(ck: bytes) -> tuple[bytes, bytes]:
    """Szimmetrikus lánc lépés: (következő lánckulcs, üzenetkulcs), két külön HMAC-kel."""
    return p.hmac_sha256(ck, b"\x02"), p.hmac_sha256(ck, b"\x01")


def _message_cipher(mk: bytes) -> tuple[bytes, bytes]:
    """Az üzenetkulcsból AEAD kulcs és nonce. Egy MK csak egyszer él, így a nonce nem ismétlődik."""
    out = p.hkdf(mk, salt=b"\x00" * 32, info=_INFO_MSG, length=p.KEY_LEN + p.NONCE_LEN)
    return out[:p.KEY_LEN], out[p.KEY_LEN:]


@dataclass
class RatchetState:
    ad: bytes                               # X3DH-ból: IK_A || IK_B
    rk: bytes                               # gyökérkulcs
    dhs_priv: bytes                         # saját ratchet kulcspár
    dhs_pub: bytes
    dhr: Optional[bytes] = None             # a másik fél ratchet publikus kulcsa
    cks: Optional[bytes] = None             # küldő lánckulcs
    ckr: Optional[bytes] = None             # fogadó lánckulcs
    ns: int = 0                             # küldött üzenetek száma a jelenlegi láncon
    nr: int = 0                             # fogadott üzenetek száma a jelenlegi láncon
    pn: int = 0                             # az előző küldő lánc hossza
    skipped: dict = field(default_factory=dict)   # (dh hex, n) -> kihagyott üzenetkulcs
    on_event: Optional[Callable[[str], None]] = field(default=None, repr=False, compare=False)

    # -- létrehozás ----------------------------------------------------------
    @classmethod
    def init_initiator(cls, sk: bytes, peer_spk: bytes, ad: bytes) -> "RatchetState":
        """Alice: az X3DH titokból indul, és rögtön megteszi az első DH ratchet lépést.

        Bob első ratchet kulcsa az SPK-ja, ezért Alice azonnal tud küldő láncot nyitni.
        """
        dhs_priv, dhs_pub = p.dh_keypair()
        rk, cks = kdf_rk(sk, p.dh(dhs_priv, peer_spk))
        return cls(ad=ad, rk=rk, dhs_priv=dhs_priv, dhs_pub=dhs_pub, dhr=peer_spk, cks=cks)

    @classmethod
    def init_responder(cls, sk: bytes, spk_priv: bytes, spk_pub: bytes, ad: bytes) -> "RatchetState":
        """Bob: a gyökérkulcs maga az SK, a ratchet kulcspár az SPK. Láncai az első üzenettel nyílnak."""
        return cls(ad=ad, rk=sk, dhs_priv=spk_priv, dhs_pub=spk_pub)

    # -- küldés --------------------------------------------------------------
    def encrypt(self, plaintext: bytes) -> tuple[Header, bytes]:
        if self.cks is None:
            raise RatchetError("még nincs küldő lánc: előbb fogadni kell egy üzenetet")
        self.cks, mk = kdf_ck(self.cks)
        header = Header(self.dhs_pub, self.pn, self.ns)
        self.ns += 1
        key, nonce = _message_cipher(mk)
        self._note(f"küldés: n={header.n}, üzenetkulcs {p.short(mk)} (használat után törlődik)")
        return header, p.aead_encrypt(key, nonce, plaintext, self.ad + header.encode())

    # -- fogadás -------------------------------------------------------------
    def decrypt(self, header: Header, ciphertext: bytes) -> bytes:
        """Visszafejt egy üzenetet. Hiba esetén az állapot érintetlen marad."""
        work = copy.copy(self)
        work.skipped = dict(self.skipped)
        plaintext = work._decrypt(header, ciphertext)
        self.__dict__.update(work.__dict__)        # csak siker után vesszük át az új állapotot
        return plaintext

    def _decrypt(self, header: Header, ciphertext: bytes) -> bytes:
        ad = self.ad + header.encode()

        # 1) korábban kihagyott (később érkező) üzenet?
        key_id = (header.dh.hex(), header.n)
        if key_id in self.skipped:
            mk = self.skipped[key_id]
            key, nonce = _message_cipher(mk)
            plaintext = p.aead_decrypt(key, nonce, ciphertext, ad)
            del self.skipped[key_id]               # egy üzenetkulcs csak egyszer használható
            self._note(f"fogadás: kihagyott üzenet n={header.n} a tárolt kulccsal")
            return plaintext

        # 2) új ratchet kulcs a fejlécben: a másik fél irányt váltott -> DH ratchet lépés
        if header.dh != self.dhr:
            self._skip_until(header.pn)            # a régi lánc hiányzó kulcsait eltesszük
            self._dh_ratchet(header.dh)

        # 3) szimmetrikus ratchet a fogadó láncon
        if header.n < self.nr:
            raise RatchetError("ezt az üzenetet már feldolgoztuk (visszajátszás?)")
        self._skip_until(header.n)
        self.ckr, mk = kdf_ck(self.ckr)
        self.nr += 1
        key, nonce = _message_cipher(mk)
        plaintext = p.aead_decrypt(key, nonce, ciphertext, ad)
        self._note(f"fogadás: n={header.n}, üzenetkulcs {p.short(mk)} (használat után törlődik)")
        return plaintext

    def _skip_until(self, until: int) -> None:
        """A fogadó láncot `until`-ig lépteti, a kihagyott üzenetek kulcsait elteszi."""
        if self.ckr is None:
            return
        if until - self.nr > MAX_SKIP:
            raise RatchetError("túl sok kihagyott üzenet")
        while self.nr < until:
            self.ckr, mk = kdf_ck(self.ckr)
            self.skipped[(self.dhr.hex(), self.nr)] = mk
            self.nr += 1
        while len(self.skipped) > 4 * MAX_SKIP:    # a régi kihagyott kulcsok ne gyűljenek örökké
            del self.skipped[next(iter(self.skipped))]

    def _dh_ratchet(self, peer_dh: bytes) -> None:
        """DH ratchet lépés: új fogadó lánc a kapott kulccsal, új saját kulcspár, új küldő lánc."""
        self.pn, self.ns, self.nr = self.ns, 0, 0
        self.dhr = peer_dh
        self.rk, self.ckr = kdf_rk(self.rk, p.dh(self.dhs_priv, self.dhr))
        self.dhs_priv, self.dhs_pub = p.dh_keypair()
        self.rk, self.cks = kdf_rk(self.rk, p.dh(self.dhs_priv, self.dhr))
        self._note(f"DH ratchet lépés: új saját kulcs {p.short(self.dhs_pub)}, új gyökérkulcs {p.short(self.rk)}")

    def _note(self, text: str) -> None:
        if self.on_event:
            self.on_event(text)

    # -- mentés / betöltés ---------------------------------------------------
    def to_dict(self) -> dict:
        opt = lambda v: p.b64(v) if v is not None else None
        return {
            "ad": p.b64(self.ad), "rk": p.b64(self.rk),
            "dhs_priv": p.b64(self.dhs_priv), "dhs_pub": p.b64(self.dhs_pub),
            "dhr": opt(self.dhr), "cks": opt(self.cks), "ckr": opt(self.ckr),
            "ns": self.ns, "nr": self.nr, "pn": self.pn,
            "skipped": [[dh_hex, n, p.b64(mk)] for (dh_hex, n), mk in self.skipped.items()],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "RatchetState":
        opt = lambda v: p.unb64(v) if v is not None else None
        return cls(
            ad=p.unb64(d["ad"]), rk=p.unb64(d["rk"]),
            dhs_priv=p.unb64(d["dhs_priv"]), dhs_pub=p.unb64(d["dhs_pub"]),
            dhr=opt(d["dhr"]), cks=opt(d["cks"]), ckr=opt(d["ckr"]),
            ns=d["ns"], nr=d["nr"], pn=d["pn"],
            skipped={(dh_hex, n): p.unb64(mk) for dh_hex, n, mk in d["skipped"]},
        )

    def describe(self) -> str:
        """Az állapot rövid, emberi olvasásra szánt összefoglalója (a kulcsoknak csak az eleje)."""
        return (
            f"RK={p.short(self.rk)} | DHs={p.short(self.dhs_pub)} DHr={p.short(self.dhr)} | "
            f"CKs={p.short(self.cks)} CKr={p.short(self.ckr)} | "
            f"Ns={self.ns} Nr={self.nr} PN={self.pn} | kihagyott kulcsok: {len(self.skipped)}"
        )
