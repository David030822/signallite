"""A fiók állapotának titkosított tárolása a helyi gépen.

A fájlban ott vannak a hosszú távú privát kulcsok és a ratchet állapota, ezért jelszóval védjük:

    kulcs = scrypt(jelszó, salt)                    (3. előadás: jelszó alapú kulcsszármaztatás)
    fájl  = "E2EE1" || salt || nonce || ChaCha20-Poly1305(kulcs, nonce, állapot JSON)

Minden mentéskor új salt és új nonce készül. Rossz jelszó vagy módosított fájl esetén az AEAD
ellenőrzés elbukik, így hibás állapot soha nem töltődik be.
"""
from __future__ import annotations

import json
import os

from . import primitives as p
from .account import Account

_MAGIC = b"E2EE1"
_SALT_LEN = 16


def save(path: str, password: str, account: Account) -> None:
    salt, nonce = os.urandom(_SALT_LEN), os.urandom(p.NONCE_LEN)
    key = p.password_key(password, salt)
    plaintext = json.dumps(account.to_dict()).encode("utf-8")
    blob = _MAGIC + salt + nonce + p.aead_encrypt(key, nonce, plaintext, _MAGIC)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:           # előbb ideiglenes fájlba, hogy félkész mentés ne maradjon
        f.write(blob)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load(path: str, password: str) -> Account:
    with open(path, "rb") as f:
        blob = f.read()
    if not blob.startswith(_MAGIC):
        raise p.CryptoError("ismeretlen fájlformátum")
    salt = blob[len(_MAGIC):len(_MAGIC) + _SALT_LEN]
    nonce = blob[len(_MAGIC) + _SALT_LEN:len(_MAGIC) + _SALT_LEN + p.NONCE_LEN]
    ciphertext = blob[len(_MAGIC) + _SALT_LEN + p.NONCE_LEN:]
    key = p.password_key(password, salt)
    plaintext = p.aead_decrypt(key, nonce, ciphertext, _MAGIC)    # rossz jelszó -> CryptoError
    return Account.from_dict(json.loads(plaintext.decode("utf-8")))
