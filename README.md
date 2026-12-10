# SignalLite – E2EE üzenetküldő: X3DH + Double Ratchet

Projekt a *Haladó kriptográfia és számítógépbiztonság* tárgyhoz (Sapientia, 2026 ősz).

Két felhasználó egy **nem megbízható szerveren** keresztül cseveg úgy, hogy a szerver csak
rejtjelezett adatot lát. A megvalósítás a Signal protokoll két építőkövét követi:

- **X3DH** (Extended Triple Diffie-Hellman): aszinkron kulcsegyeztetés az első kapcsolatfelvételkor,
- **Double Ratchet**: minden üzenethez új kulcs (forward secrecy és post-compromise security).

A protokoll-logika saját kód; a kriptográfiai primitíveket a `cryptography` könyvtár adja.

## Telepítés

Python 3.9 vagy újabb kell.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Futtatás

**Tesztek** (35 teszt, néhány másodperc):

```bash
python -m pytest -q
```

**Forgatókönyv szerinti bemutató** (hálózat nélkül; a protokoll lépései és a támadások):

```bash
python -m demo.bemutato            # mind a 10 lépés
python -m demo.bemutato --szunet   # minden lépés után Enterre vár
python -m demo.bemutato --lepes 9  # csak egy lépés
```

**Élő csevegés** három terminálban:

```bash
python -m e2ee.server                    # 1. terminál: a szerver, kiírja, mit lát
python -m e2ee.cli bob --reszletes       # 2. terminál
python -m e2ee.cli alice --reszletes     # 3. terminál, majd:  /chat bob
```

A csevegő parancsai: `/chat <név>`, `/szam` (biztonsági szám), `/allapot` (a ratchet állapota),
`/szerver` (mit látott a szerver), `/segitseg`, `/kilep`. A `--reszletes` kapcsoló kiírja a
protokoll lépéseit (X3DH, DH ratchet lépés, üzenetkulcsok eleje). Az állapot jelszóval titkosítva
az `allapot_<név>.bin` fájlba kerül; a jelszó megadható az `E2EE_JELSZO` környezeti változóban is.

## Bemutató macOS-en

```bash
./mac_setup.sh               # egyszer: .venv, függőségek, 35 teszt, a forgatókönyv csendes futtatása
./mac_demo.sh vizualis       # vizuális bemutató: 7 jelenet, színes kulcsokkal, Enterre lép (képek: bemutato/demo_kepek/)
./mac_demo.sh                # élő csevegés: szerver, Bob, Alice három Terminal ablakban egymás mellett
./mac_demo.sh forgatokonyv   # a 10 lépéses forgatókönyv, Enterre lép tovább
./mac_demo.sh forgatokonyv 9 # csak egy lépés
```

A `mac_demo.sh` törli a régi `allapot_*.bin` fájlokat, leállítja a 8080-as porton maradt szervert,
és beállítja az `E2EE_JELSZO=demo` jelszót. Az első futtatáskor a macOS engedélyt kérhet, hogy a
Terminal vezérelje a Terminalt.

## Felépítés

| Fájl | Feladat |
|---|---|
| `e2ee/primitives.py` | az összes primitív-hívás egy helyen: X25519, Ed25519, HKDF-SHA256, HMAC-SHA256, ChaCha20-Poly1305, scrypt |
| `e2ee/x3dh.py` | kulcsok és kulcscsomag, a 3-4 DH számítás mindkét oldalon, biztonsági szám |
| `e2ee/ratchet.py` | Double Ratchet: gyökérlánc, küldő és fogadó lánc, DH ratchet lépés, kihagyott üzenetek |
| `e2ee/account.py` | fiók és munkamenetek: az X3DH és a ratchet összekötése, üzenetformátum |
| `e2ee/storage.py` | a helyi állapot titkosított mentése (scrypt + AEAD) |
| `e2ee/server.py` | nem megbízható közvetítő: kulcscsomagok, egyszeri OPK-kiadás, üzenetsor |
| `e2ee/client.py` | a szerver hívása a kliensből |
| `e2ee/cli.py` | parancssoros csevegő |
| `demo/bemutato.py` | a bemutató forgatókönyve, támadásokkal |
| `demo/vizualis.py` | vizuális bemutató: 7 jelenet, a kulcsok színcsíkként |
| `tests/` | egységtesztek és teljes rendszerteszt valódi HTTP szerverrel |
| `diagrams/` | az X3DH és a Double Ratchet ábrája |
| `bemutato/` | a bemutató diáinak forrása (`build.js`) és PowerPoint-másolata |
| `mac_setup.sh`, `mac_demo.sh` | előkészítés és a bemutató indítása macOS-en |

## A protokoll röviden

**X3DH.** Bob feltölti a szerverre a kulcscsomagját: `IK_B`, az aláírt `SPK_B` és több `OPK_B`.
Alice lekéri (a szerver egy OPK-t ad ki, és azt törli), ellenőrzi az aláírást, generál egy efemer
`EK_A` kulcsot, és kiszámolja:

```
DH1 = DH(IK_A, SPK_B)      kölcsönös hitelesítés
DH2 = DH(EK_A, IK_B)       kölcsönös hitelesítés
DH3 = DH(EK_A, SPK_B)      forward secrecy
DH4 = DH(EK_A, OPK_B)      egyszeri frissesség (ha maradt OPK)
SK  = HKDF(0xFF…FF ‖ DH1 ‖ DH2 ‖ DH3 ‖ DH4)
AD  = IK_A ‖ IK_B          minden üzenet hitelesített társított adata
```

Az első üzenet viszi `IK_A`-t, `EK_A`-t és a prekey-k azonosítóit; Bob ezekből ugyanazt az
`SK`-t számolja ki, és törli az OPK privát részét.

**Double Ratchet.** Az `SK` a gyökérlánc kezdőértéke.

```
DH ratchet (irányváltáskor):  RK, CK = HKDF(salt = RK, ikm = DH(saját új kulcs, a másik kulcsa))
szimmetrikus ratchet:         CK' = HMAC(CK, 0x02),  MK = HMAC(CK, 0x01)
üzenet:                         kulcs, nonce = HKDF(MK);  ct = ChaCha20-Poly1305(kulcs, nonce, szöveg, AD ‖ fejléc)
```

A fejléc (`dh`, `pn`, `n`) nyíltan utazik, de hitelesített. A felhasznált kulcsok törlődnek; a
kimaradt üzenetek kulcsait a fogadó félreteszi (legfeljebb 50-et láncanként).

## Mit véd, és mi ellen

| Tulajdonság | Hogyan | Hol látszik |
|---|---|---|
| Bizalmasság a szerverrel és a hálózattal szemben | AEAD, a kulcsok csak a végpontokon | bemutató 3. lépés |
| Sértetlenség, hitelesség | Poly1305 címke, a fejléc és az identitáskulcsok az AD-ben | 6. lépés |
| Visszajátszás elleni védelem | minden üzenetkulcs egyszer használható | 6. lépés |
| Hamis prekey kiszűrése | az SPK aláírása | 7. lépés |
| MITM észlelése | biztonsági szám összevetése másik csatornán | 8. lépés |
| Forward secrecy | egyirányú láncok, kulcstörlés, OPK | 9. lépés |
| Post-compromise security | DH ratchet | 10. lépés |

## Korlátok és eltérések a valódi Signaltól

- Oktatási célú megvalósítás, nincs auditálva; éles használatra nem való.
- Az identitás két kulcs (X25519 a DH-hoz, Ed25519 az aláíráshoz). A Signal egy kulcsot használ
  mindkettőre (XEdDSA). Az SPK aláírása itt az `ik_dh`-t is lefedi.
- Nincs SPK-csere. A bemutató 9. lépése megmutatja, miért számít: OPK nélküli kapcsolatfelvételnél
  az ellopott `IK` + `SPK` elég az első üzenetekhez.
- A szerver látja a metaadatot (ki, kinek, mikor, mekkorát), a fejléc nincs titkosítva, és a
  kapcsolat sima HTTP. A tartalmat ez nem érinti, a forgalmi adatokat igen.
- Egy fiók egy eszköz; az egyszerre, mindkét oldalról indított kapcsolatfelvétel nincs kezelve.
- A „törlés” Pythonban a hivatkozás eldobását jelenti; a memória tényleges felülírása nem garantált.
- Nincs posztkvantum kulcscsere (a Signal 2023 óta PQXDH-t használ).

## Kapcsolódás az előadásokhoz

| Előadás | Téma | Hol jelenik meg |
|---|---|---|
| 2-3. | hash függvények, jelszótárolás (scrypt) | SHA-256 a HKDF és a HMAC alatt, scrypt az állapotfájlhoz |
| 4. | ChaCha20-Poly1305, hitelesített titkosítás, a nonce újrahasználat veszélye | minden üzenet és az állapotfájl |
| 6. | Diffie-Hellman, MITM, Schnorr aláírás | X3DH, DH ratchet, SPK aláírás, biztonsági szám |

A HKDF, a HMAC, az X25519 görbe és maga a Signal protokoll az eddigi diákon nem szerepel; ezek a
fenti témákra épülnek, a forrásuk a két Signal specifikáció.

## Források

- M. Marlinspike, T. Perrin: *The X3DH Key Agreement Protocol*, https://signal.org/docs/specifications/x3dh/
- T. Perrin, M. Marlinspike: *The Double Ratchet Algorithm*, https://signal.org/docs/specifications/doubleratchet/
- `cryptography` könyvtár, https://cryptography.io/
