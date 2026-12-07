# Tervezési döntések

Mit választottunk, miért, és melyik előadáshoz kapcsolódik. A bemutatón ezekre lehet rákérdezni.

| Döntés | Miért | Kapcsolódás |
|---|---|---|
| Python + `cryptography` könyvtár | a tárgy példái is Pythonban vannak; a könyvtár közvetlenül adja az X25519, Ed25519, HKDF és ChaCha20-Poly1305 primitíveket | 1. előadás: könyvtárcsomagok |
| A primitíveket nem írjuk meg magunk | saját görbe- vagy AEAD-megvalósítás könnyen hibás (pl. időzítéses támadás); a projekt tárgya a protokoll | 6. előadás: RSA időzítéses támadás |
| X25519 a DH-hoz | a Signal specifikáció görbéje; rövid kulcs, gyors, kevés buktató | 6. előadás: DH |
| Külön Ed25519 aláíró kulcs | az XEdDSA megvalósítása saját görbeműveleteket igényelne; a két kulcsot az aláírás köti össze | 6. előadás: Schnorr, DSA |
| HKDF-SHA256 az SK-hoz és a gyökérlánchoz | a DH kimenet nem egyenletes kulcsanyag; a HKDF kivonja és szétteríti | 2-3. előadás: hash |
| HMAC-SHA256 a szimmetrikus ratchethez | egyirányú, a lánckulcsból nem számolható vissza az előző | 2-3. előadás: hash |
| ChaCha20-Poly1305 az üzenetekhez | hitelesített titkosítás egy lépésben; a fejléc és az identitáskulcsok társított adatként hitelesítve | 4. előadás |
| Kulcs és nonce az üzenetkulcsból HKDF-fel | minden üzenetkulcs egyszer él, így a nonce biztosan nem ismétlődik | 4. előadás: nonce újrahasználat |
| Visszafejtés másolaton, átvétel csak siker után | egy hamis üzenet ne tudja elrontani a ratchet állapotát | Double Ratchet spec. |
| Legfeljebb 50 kihagyott kulcs láncanként | különben a támadó nagy sorszámmal memória- és CPU-pazarlásra kényszerítene | Double Ratchet spec. |
| Az első válaszig minden üzenet viszi az X3DH adatokat | így az is feldolgozható, ha nem az első üzenet érkezik meg először | X3DH spec. |
| A szerver az OPK-t kiadáskor törli, és csak új sorszámút fogad el | ugyanaz az OPK ne kerülhessen kétszer forgalomba | X3DH spec. |
| Aláírt regisztráció és letöltés | a szerver nem megbízható, de más nevében ne lehessen kulcsot cserélni vagy üzenetsort üríteni | 6. előadás: aláírás |
| scrypt + AEAD az állapotfájlhoz | a fájlban privát kulcsok vannak; a jelszó próbálgatása legyen drága | 3. előadás: scrypt, argon2 |
| Sima HTTP a szerver felé | szándékos: megmutatja, hogy a tartalom védelme nem a csatornán múlik | – |
| Azonosítók angolul, megjegyzések és kiírások magyarul | a szakkifejezések (ratchet, prekey, chain key) angolul egyeznek a specifikációval | – |
