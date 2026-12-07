"""X3DH (Extended Triple Diffie-Hellman): aszinkron kulcsegyeztetés.

Cél: Alice és Bob közös titkot (SK) hozzon létre úgy, hogy Bob közben nincs online.
Bob ezért előre feltölt a szerverre egy kulcscsomagot (prekey bundle); Alice ebből és a saját
kulcsaiból számolja ki a titkot, Bob pedig később, Alice első üzenetéből ugyanazt.

Jelölések (a diagrammal egyezően):
    IK   identity key        hosszú távú azonosító kulcs
    SPK  signed prekey       közepes élettartamú, az IK-val aláírt prekey
    OPK  one-time prekey     egyszer használatos prekey
    EK   ephemeral key       Alice egyszeri kulcsa ehhez a kapcsolatfelvételhez

Eltérés a Signal specifikációtól: ott egyetlen identitáskulcs van, amellyel alá is írnak
(XEdDSA). Itt az egyszerűség kedvéért az identitás két kulcsból áll: egy X25519 kulcsból a
DH-hoz (ik_dh) és egy Ed25519 kulcsból az aláíráshoz (ik_sig). Az SPK aláírása az ik_dh-t is
lefedi, így a kettő össze van kötve.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional

from . import primitives as p

INFO = b"SapiE2EE-X3DH-v1"
_SPK_CONTEXT = b"SapiE2EE-SPK"


class X3DHError(Exception):
    """A kulcsegyeztetés megszakadt (pl. érvénytelen aláírás a kulcscsomagon)."""


@dataclass
class IdentityKeys:
    """Hosszú távú identitás: DH kulcspár + aláíró kulcspár."""
    dh_priv: bytes
    dh_pub: bytes
    sig_priv: bytes
    sig_pub: bytes

    @classmethod
    def generate(cls) -> "IdentityKeys":
        dh_priv, dh_pub = p.dh_keypair()
        sig_priv, sig_pub = p.sign_keypair()
        return cls(dh_priv, dh_pub, sig_priv, sig_pub)


@dataclass
class SignedPreKey:
    id: int
    priv: bytes
    pub: bytes
    signature: bytes

    @classmethod
    def generate(cls, identity: IdentityKeys, key_id: int) -> "SignedPreKey":
        priv, pub = p.dh_keypair()
        signature = p.sign(identity.sig_priv, _SPK_CONTEXT + identity.dh_pub + pub)
        return cls(key_id, priv, pub, signature)


@dataclass
class OneTimePreKey:
    id: int
    priv: bytes
    pub: bytes

    @classmethod
    def generate(cls, key_id: int) -> "OneTimePreKey":
        priv, pub = p.dh_keypair()
        return cls(key_id, priv, pub)


@dataclass
class PreKeyBundle:
    """Amit a szerver Bobról kiad: csak publikus kulcsok és az aláírás."""
    ik_dh: bytes
    ik_sig: bytes
    spk_id: int
    spk: bytes
    spk_sig: bytes
    opk_id: Optional[int] = None
    opk: Optional[bytes] = None

    def to_dict(self) -> dict:
        return {
            "ik_dh": p.b64(self.ik_dh), "ik_sig": p.b64(self.ik_sig),
            "spk_id": self.spk_id, "spk": p.b64(self.spk), "spk_sig": p.b64(self.spk_sig),
            "opk_id": self.opk_id, "opk": p.b64(self.opk) if self.opk else None,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "PreKeyBundle":
        return cls(
            p.unb64(d["ik_dh"]), p.unb64(d["ik_sig"]), int(d["spk_id"]),
            p.unb64(d["spk"]), p.unb64(d["spk_sig"]),
            d.get("opk_id"), p.unb64(d["opk"]) if d.get("opk") else None,
        )


def verify_bundle(bundle: PreKeyBundle) -> bool:
    """Az SPK-t valóban az identitáskulcs tulajdonosa írta alá?"""
    return p.verify(bundle.ik_sig, bundle.spk_sig, _SPK_CONTEXT + bundle.ik_dh + bundle.spk)


def _derive_sk(dh_outputs: list[bytes]) -> bytes:
    """SK = HKDF(F || DH1 || DH2 || DH3 [|| DH4]).

    F = 32 darab 0xFF bájt (a specifikáció szerinti elválasztó X25519 esetén),
    a salt 32 nulla bájt, az info az alkalmazás neve.
    """
    return p.hkdf(b"\xff" * 32 + b"".join(dh_outputs), salt=b"\x00" * 32, info=INFO, length=32)


@dataclass
class InitiatorResult:
    sk: bytes                 # a közös titok
    ad: bytes                 # associated data: IK_A || IK_B
    ek_pub: bytes             # Alice efemer publikus kulcsa (megy az első üzenetben)
    spk_id: int
    opk_id: Optional[int]


def initiate(alice: IdentityKeys, bundle: PreKeyBundle) -> InitiatorResult:
    """Alice oldala: Bob kulcscsomagjából kiszámolja a közös titkot."""
    if not verify_bundle(bundle):
        raise X3DHError("az prekey (SPK) aláírása érvénytelen, a kulcsegyeztetés megszakad")

    ek_priv, ek_pub = p.dh_keypair()
    dhs = [
        p.dh(alice.dh_priv, bundle.spk),    # DH1 = DH(IK_A, SPK_B): Alice hitelesítése
        p.dh(ek_priv, bundle.ik_dh),        # DH2 = DH(EK_A, IK_B):  Bob hitelesítése
        p.dh(ek_priv, bundle.spk),          # DH3 = DH(EK_A, SPK_B): forward secrecy
    ]
    if bundle.opk is not None:
        dhs.append(p.dh(ek_priv, bundle.opk))   # DH4 = DH(EK_A, OPK_B): egyszeri frissesség
    sk = _derive_sk(dhs)
    # az efemer privát kulcsra és a DH kimenetekre többé nincs szükség: itt megszűnnek
    del ek_priv, dhs
    return InitiatorResult(sk, alice.dh_pub + bundle.ik_dh, ek_pub, bundle.spk_id, bundle.opk_id)


def respond(bob: IdentityKeys, spk: SignedPreKey, opk: Optional[OneTimePreKey],
            ik_a: bytes, ek_a: bytes) -> tuple[bytes, bytes]:
    """Bob oldala: Alice első üzenetéből ugyanazt a titkot számolja ki. Vissza: (SK, AD)."""
    dhs = [
        p.dh(spk.priv, ik_a),               # DH1
        p.dh(bob.dh_priv, ek_a),            # DH2
        p.dh(spk.priv, ek_a),               # DH3
    ]
    if opk is not None:
        dhs.append(p.dh(opk.priv, ek_a))    # DH4
    return _derive_sk(dhs), ik_a + bob.dh_pub


def safety_number(ik_one: bytes, ik_two: bytes) -> str:
    """Biztonsági szám a két identitáskulcsból; mindkét félnél ugyanaz jelenik meg.

    A szerver nem megbízható, tehát kicserélhetné a kulcsokat (MITM). Ha a két
    fél egy másik csatornán (pl. személyesen) összeveti ezt a számot, a csere kiderül.
    """
    digest = hashlib.sha256(b"SapiE2EE-ujjlenyomat" + b"".join(sorted([ik_one, ik_two]))).digest()
    digits = str(int.from_bytes(digest, "big") % 10**30).zfill(30)
    return " ".join(digits[i:i + 5] for i in range(0, 30, 5))
