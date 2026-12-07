"""Kriptográfiai primitívek egy helyen.

A projekt a protokoll-logikát valósítja meg (X3DH, Double Ratchet); magukat a primitíveket
a `cryptography` könyvtár adja. Minden primitív-hívás ebben a modulban van, így egy helyen
látszik, pontosan mit használunk:

    X25519              Diffie-Hellman kulcscsere elliptikus görbén (6. előadás: DH kulcscsere)
    Ed25519             digitális aláírás; Schnorr-típusú séma görbén (6. előadás: Schnorr aláírás)
    HKDF-SHA256         kulcsszármaztatás hash függvényből (a hash függvények a 2-3. előadás témája)
    HMAC-SHA256         hash alapú üzenethitelesítő kód, itt a láncok léptetésére
    ChaCha20-Poly1305   hitelesített titkosítás, AEAD (4. előadás)
    scrypt              jelszóból kulcs a helyi állapot védelméhez (3. előadás)

A kulcsok mindenhol nyers bájtsorozatok (32 bájt), hogy könnyű legyen őket tárolni és kiírni.
"""
from __future__ import annotations

import base64
import hashlib
import hmac as _hmac

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

KEY_LEN = 32
NONCE_LEN = 12

_RAW = serialization.Encoding.Raw
_RAW_PRIV = serialization.PrivateFormat.Raw
_RAW_PUB = serialization.PublicFormat.Raw
_NO_ENC = serialization.NoEncryption()


class CryptoError(Exception):
    """Hitelesítési vagy visszafejtési hiba (pl. módosított üzenet, rossz kulcs)."""


# ---------------------------------------------------------------------------
# X25519: Diffie-Hellman
# ---------------------------------------------------------------------------
def dh_keypair() -> tuple[bytes, bytes]:
    """Új X25519 kulcspár: (privát, publikus)."""
    priv = X25519PrivateKey.generate()
    return (
        priv.private_bytes(_RAW, _RAW_PRIV, _NO_ENC),
        priv.public_key().public_bytes(_RAW, _RAW_PUB),
    )


def dh(private: bytes, public: bytes) -> bytes:
    """Közös titok: DH(saját privát kulcs, a másik fél publikus kulcsa)."""
    try:
        return X25519PrivateKey.from_private_bytes(private).exchange(
            X25519PublicKey.from_public_bytes(public)
        )
    except ValueError as exc:  # pl. érvénytelen (alacsony rendű) publikus kulcs
        raise CryptoError("érvénytelen DH kulcs") from exc


# ---------------------------------------------------------------------------
# Ed25519: digitális aláírás
# ---------------------------------------------------------------------------
def sign_keypair() -> tuple[bytes, bytes]:
    """Új Ed25519 aláíró kulcspár: (privát, publikus)."""
    priv = Ed25519PrivateKey.generate()
    return (
        priv.private_bytes(_RAW, _RAW_PRIV, _NO_ENC),
        priv.public_key().public_bytes(_RAW, _RAW_PUB),
    )


def sign(private: bytes, message: bytes) -> bytes:
    return Ed25519PrivateKey.from_private_bytes(private).sign(message)


def verify(public: bytes, signature: bytes, message: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(public).verify(signature, message)
        return True
    except (InvalidSignature, ValueError):
        return False


# ---------------------------------------------------------------------------
# HKDF és HMAC
# ---------------------------------------------------------------------------
def hkdf(ikm: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    """HKDF-SHA256: tetszőleges bemenő titokból `length` bájtnyi egyenletes kulcsanyag."""
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def hmac_sha256(key: bytes, data: bytes) -> bytes:
    return _hmac.new(key, data, hashlib.sha256).digest()


# ---------------------------------------------------------------------------
# ChaCha20-Poly1305: hitelesített titkosítás társított adattal (AEAD)
# ---------------------------------------------------------------------------
def aead_encrypt(key: bytes, nonce: bytes, plaintext: bytes, ad: bytes) -> bytes:
    """Titkosít és hitelesít. Az `ad` (associated data) nincs titkosítva, de hitelesítve van."""
    return ChaCha20Poly1305(key).encrypt(nonce, plaintext, ad)


def aead_decrypt(key: bytes, nonce: bytes, ciphertext: bytes, ad: bytes) -> bytes:
    """Ellenőrzi a Poly1305 címkét, és csak siker esetén ad vissza nyílt szöveget."""
    try:
        return ChaCha20Poly1305(key).decrypt(nonce, ciphertext, ad)
    except InvalidTag as exc:
        raise CryptoError("a hitelesítés sikertelen: az üzenet módosult vagy rossz a kulcs") from exc


# ---------------------------------------------------------------------------
# scrypt: jelszóból kulcs
# ---------------------------------------------------------------------------
def password_key(password: str, salt: bytes) -> bytes:
    """Memóriaigényes kulcsszármaztatás, hogy a jelszó próbálgatása drága legyen."""
    return Scrypt(salt=salt, length=KEY_LEN, n=2**15, r=8, p=1).derive(password.encode("utf-8"))


# ---------------------------------------------------------------------------
# Segédfüggvények
# ---------------------------------------------------------------------------
def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)


def short(data: bytes | None, n: int = 4) -> str:
    """Rövid, olvasható kulcs-azonosító a kiírásokhoz (az első n bájt hexában)."""
    return "–" if data is None else data[:n].hex() + "…"
