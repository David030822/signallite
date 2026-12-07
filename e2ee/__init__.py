"""Signal-típusú, végpontok között titkosított üzenetküldő (X3DH + Double Ratchet).

Haladó kriptográfia és számítógépbiztonság, projekt. A modulok:

    primitives  a felhasznált kriptográfiai primitívek (X25519, Ed25519, HKDF, HMAC, AEAD, scrypt)
    x3dh        aszinkron kulcsegyeztetés
    ratchet     Double Ratchet
    account     fiók és munkamenetek: a kettő összekötése, üzenetformátum
    storage     a helyi állapot jelszóval titkosított tárolása
    server      nem megbízható közvetítő szerver (HTTP)
    client      a szerver elérése a kliensből
    cli         parancssoros csevegő
"""
