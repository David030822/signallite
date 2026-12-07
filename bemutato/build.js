const pptxgen = require("pptxgenjs");
const { applyTheme } = require("/root/.claude/skills/synced/74a292fe-e211-49f2-ab09-b69d9c85083e_d8c673e6-0f7f-45d3-8ca4-4bae464aef93/pptx/scripts/apply_theme.js");

const THEME = {
  name: "E2EE",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: "1B2326", lt1: "FAFAFA", dk2: "12343B", lt2: "E8F1F0",
    accent1: "1D7A7A", accent2: "E0A526", accent3: "C4472D", accent4: "5B6B70",
    accent5: "2E9E6B", accent6: "FBEFCF", hlink: "1D7A7A", folHlink: "5B6B70",
  },
};
const HAIR = "D3DCDB";          // hairline colour for table borders (hex-only option)
const MONO = "Courier New";

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";    // 10 x 5.625 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Végpontok között titkosított üzenetküldő";
pres.author = "Demeter Dávid";
const C = pres.SchemeColor;

// ---- layouts ---------------------------------------------------------------
pres.defineSlideMaster({
  title: "CIM", background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.25, w: 8.8, h: 1.5, fontSize: 40, bold: true, color: C.background1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.9, w: 8.8, h: 0.6, fontSize: 20, color: C.background2, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "TARTALOM", background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 1.0, fontSize: 30, bold: true, color: C.text1, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 9.0, y: 5.22, w: 0.5, h: 0.25, fontSize: 10, color: C.accent4, align: "right" },
});
pres.defineSlideMaster({
  title: "SOTET", background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 1.0, fontSize: 30, bold: true, color: C.background1, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 9.0, y: 5.22, w: 0.5, h: 0.25, fontSize: 10, color: C.background2, align: "right" },
});

// ---- helpers ---------------------------------------------------------------
let uid = 0;
const name = (base) => `${base}_${++uid}`;
function text(slide, str, o) {
  slide.addText(str, { isTextBox: true, margin: 0, color: C.text1, fontSize: 14, valign: "top", objectName: name("szoveg"), ...o });
}
function box(slide, x, y, w, h, o = {}) {
  slide.addShape(pres.ShapeType.roundRect, { x, y, w, h, rectRadius: 0.06, fill: { color: o.fill || C.background2 }, line: o.line ? { color: o.line, width: 1 } : { type: "none" }, objectName: name("kartya") });
}
function label(slide, str, x, y, w, h, o = {}) {   // a box with centred text in it
  slide.addText(str, { shape: pres.ShapeType.roundRect, rectRadius: 0.06, x, y, w, h, fill: { color: o.fill || C.background2 }, line: o.line ? { color: o.line, width: 1 } : { type: "none" }, color: o.color || C.text1, fontSize: o.fontSize || 12, bold: o.bold !== false, fontFace: o.mono ? MONO : undefined, align: "center", valign: "middle", margin: 2, objectName: name("cimke") });
}
function circle(slide, str, x, y, d, o = {}) {
  slide.addText(str, { shape: pres.ShapeType.ellipse, x, y, w: d, h: d, fill: { color: o.fill || C.accent1 }, line: { type: "none" }, color: o.color || C.background1, fontSize: o.fontSize || 14, bold: true, align: "center", valign: "middle", margin: 0, objectName: name("szam") });
}
function arrow(slide, x1, y1, x2, y2, o = {}) {
  const line = { color: o.color || C.accent4, width: o.width || 1.25, endArrowType: "triangle", dashType: o.dash ? "dash" : "solid" };
  if (o.noHead) delete line.endArrowType;
  slide.addShape(pres.ShapeType.line, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipH: x2 < x1, flipV: y2 < y1, line, objectName: name("nyil") });
}

// ============================================================================
// 1. Címdia
// ============================================================================
pres.addSection({ title: "Bevezetés" });
{
  const s = pres.addSlide({ masterName: "CIM", sectionTitle: "Bevezetés" });
  s.addText("Végpontok között titkosított üzenetküldő", { placeholder: "title" });
  s.addText("X3DH és Double Ratchet megvalósítása Pythonban", { placeholder: "body" });
  // motif: the chain of keys, from identity keys to the per-message key
  const keys = ["IK", "SPK", "OPK", "EK"], y = 4.0;
  keys.forEach((k, i) => label(s, k, 0.6 + i * 0.78, y, 0.66, 0.38, { fill: C.accent1, color: C.background1, mono: true, fontSize: 13 }));
  arrow(s, 3.72, y + 0.19, 4.12, y + 0.19, { color: C.background2 });
  ["SK", "RK", "CK"].forEach((k, i) => {
    label(s, k, 4.22 + i * 1.18, y, 0.66, 0.38, { fill: C.accent6, color: C.text1, mono: true, fontSize: 13 });
    arrow(s, 4.9 + i * 1.18, y + 0.19, 5.3 + i * 1.18, y + 0.19, { color: C.background2 });
  });
  label(s, "MK", 7.76, y, 0.66, 0.38, { fill: C.accent2, color: C.text1, mono: true, fontSize: 13 });
  text(s, "Demeter Dávid  ·  Haladó kriptográfia és számítógépbiztonság  ·  2026. december", { x: 0.6, y: 4.95, w: 8.8, h: 0.3, fontSize: 12, color: C.background2 });
  s.addNotes("Köszöntés. A projekt egy Signal-típusú, végpontok között titkosított üzenetküldő. Az alsó sor a kulcsok útját mutatja: a hosszú távú és az prekey-kből közös titok (SK) lesz, abból gyökérkulcs, lánckulcs, végül üzenetenként egy üzenetkulcs. Erről szól az egész előadás.");
}

// ============================================================================
// 2. Miről lesz szó
// ============================================================================
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Bevezetés" });
  s.addText("Miről lesz szó", { placeholder: "title" });
  const items = [
    ["A feladat", "üzenetküldés nem megbízható szerveren át"],
    ["Építőkövek", "hat primitív, ahogy az előadásokon szerepeltek"],
    ["X3DH", "közös titok akkor is, ha a címzett offline"],
    ["Double Ratchet", "új kulcs minden üzenethez"],
    ["Megvalósítás és élő demó", "Python, szerver és két kliens"],
    ["Támadások és tanulságok", "mit bír ki a rendszer, és mit nem"],
  ];
  items.forEach(([head, sub], i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = 0.5 + col * 4.6, y = 1.3 + row * 1.25;
    box(s, x, y, 4.4, 1.05);
    circle(s, String(i + 1), x + 0.22, y + 0.3, 0.45);
    text(s, head, { x: x + 0.88, y: y + 0.2, w: 3.4, h: 0.32, fontSize: 16, bold: true });
    text(s, sub, { x: x + 0.88, y: y + 0.54, w: 3.4, h: 0.4, fontSize: 13, color: C.accent4 });
  });
  s.addNotes("Hat pont. Előbb a feladat és az elmélet, amit a kód használ, utána maga a projekt élő demóval, a végén a támadások eredménye és a tanulságok.");
}

// ============================================================================
// 3. A feladat
// ============================================================================
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Bevezetés" });
  s.addText("A szerver továbbítja az üzeneteket, de nem olvashatja őket", { placeholder: "title" });
  const y = 1.55;
  label(s, "Alice", 0.5, y, 1.7, 0.6, { fill: C.accent1, color: C.background1, fontSize: 16 });
  label(s, "Szerver (nem megbízható)", 3.55, y, 2.9, 0.6, { fill: C.accent4, color: C.background1, fontSize: 16 });
  label(s, "Bob", 7.8, y, 1.7, 0.6, { fill: C.accent5, color: C.background1, fontSize: 16 });
  arrow(s, 2.3, y + 0.3, 3.45, y + 0.3, { width: 2 });
  arrow(s, 6.55, y + 0.3, 7.7, y + 0.3, { width: 2 });
  // what the server sees / does not see
  box(s, 0.5, 2.5, 4.4, 1.45);
  text(s, "Amit a szerver lát", { x: 0.7, y: 2.62, w: 4.0, h: 0.3, fontSize: 14, bold: true });
  text(s, [
    { text: "ki, kinek, mikor, mekkora üzenetet küld", options: { bullet: true, breakLine: true } },
    { text: "a publikus kulcsokat", options: { bullet: true, breakLine: true } },
    { text: "a rejtjelezett szöveget", options: { bullet: true } },
  ], { x: 0.7, y: 2.95, w: 4.0, h: 0.95, fontSize: 14, paraSpaceAfter: 2 });
  box(s, 5.1, 2.5, 4.4, 1.45, { fill: C.accent6 });
  text(s, "Amit nem láthat", { x: 5.3, y: 2.62, w: 4.0, h: 0.3, fontSize: 14, bold: true });
  text(s, [
    { text: "az üzenetek tartalmát", options: { bullet: true, breakLine: true } },
    { text: "egyetlen privát kulcsot sem", options: { bullet: true } },
  ], { x: 5.3, y: 2.95, w: 4.0, h: 0.95, fontSize: 14, paraSpaceAfter: 2 });
  // three requirements
  const req = [
    ["Aszinkron", "Bob lehet offline, amikor Alice ír neki."],
    ["Korlátozott kár", "Egy ellopott kulcs ne nyisson meg mindent."],
    ["Hitelesség", "A kulcs tényleg Bobé legyen, ne a szerveré."],
  ];
  req.forEach(([head, sub], i) => {
    const x = 0.5 + i * 3.07;
    circle(s, String(i + 1), x, 4.3, 0.4, { fontSize: 13 });
    text(s, head, { x: x + 0.52, y: 4.24, w: 2.4, h: 0.28, fontSize: 14, bold: true });
    text(s, sub, { x: x + 0.52, y: 4.52, w: 2.4, h: 0.6, fontSize: 13, color: C.accent4 });
  });
  s.addNotes("A kiindulás: a szervert nem tekintjük megbízhatónak. Kulcscsomagokat tárol és üzeneteket továbbít, de a tartalmat nem ismerheti meg. Három követelmény: működjön offline címzettel, egy kulcslopás kára legyen korlátozott, és Alice biztos lehessen benne, hogy tényleg Bob kulcsával titkosít.");
}

// ============================================================================
// 4. Építőkövek
// ============================================================================
pres.addSection({ title: "Elmélet" });
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Elmélet" });
  s.addText("Hat kész primitívből épül; saját kód csak a protokoll", { placeholder: "title" });
  const prim = [
    ["X25519", "Diffie-Hellman kulcscsere elliptikus görbén", "6. előadás: DH kulcscsere"],
    ["Ed25519", "digitális aláírás az prekey-n", "6. előadás: Schnorr aláírás"],
    ["HKDF-SHA256", "kulcsszármaztatás a DH kimenetekből", "2-3. előadás: hash függvények"],
    ["HMAC-SHA256", "a láncok egyirányú léptetése", "hash alapú MAC; a MAC fogalma: 4. előadás"],
    ["ChaCha20-Poly1305", "hitelesített titkosítás (AEAD)", "4. előadás"],
    ["scrypt", "jelszóból kulcs a helyi állapotfájlhoz", "3. előadás: jelszótárolás"],
  ];
  prim.forEach(([head, role, ref], i) => {
    const col = i % 3, row = Math.floor(i / 3);
    const x = 0.5 + col * 3.07, y = 1.5 + row * 1.85;
    box(s, x, y, 2.87, 1.65);
    text(s, head, { x: x + 0.2, y: y + 0.18, w: 2.5, h: 0.32, fontSize: 16, bold: true, fontFace: MONO, color: C.accent1 });
    text(s, role, { x: x + 0.2, y: y + 0.55, w: 2.5, h: 0.55, fontSize: 14 });
    text(s, ref, { x: x + 0.2, y: y + 1.15, w: 2.5, h: 0.4, fontSize: 11, color: C.accent4 });
  });
  s.addNotes("A primitíveket nem én írtam, a cryptography könyvtár adja őket: a saját kriptó a leggyakoribb hibaforrás. Négy közvetlenül szerepelt az előadásokon. A HKDF és a HMAC a hash függvényekre épül; ezek és az X25519 görbe a Signal specifikációból jönnek, nem a diákról.");
}

// ============================================================================
// 5. X3DH
// ============================================================================
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Elmélet" });
  s.addText("X3DH: közös titok négy DH-ból, miközben Bob offline", { placeholder: "title" });
  const xa = 1.1, xs = 2.95, xb = 4.8, top = 1.5;
  label(s, "Alice", xa - 0.6, top, 1.2, 0.4, { fill: C.accent1, color: C.background1, fontSize: 13 });
  label(s, "Szerver", xs - 0.6, top, 1.2, 0.4, { fill: C.accent4, color: C.background1, fontSize: 13 });
  label(s, "Bob", xb - 0.6, top, 1.2, 0.4, { fill: C.accent5, color: C.background1, fontSize: 13 });
  [xa, xs, xb].forEach((x) => arrow(s, x, top + 0.4, x, 5.22, { noHead: true, dash: true, width: 0.75 }));
  const step = (n, str, x1, x2, y, sub) => {
    const mid = (x1 + x2) / 2, w = 2.5;
    text(s, [{ text: `${n}  `, options: { bold: true, color: C.accent1 } }, { text: str, options: { bold: true } }], { x: mid - w / 2, y: y - 0.26, w, h: 0.22, fontSize: 11, align: "center", fill: { color: C.background1 } });
    arrow(s, x1, y, x2, y);
    if (sub) text(s, sub, { x: mid - w / 2, y: y + 0.04, w, h: 0.2, fontSize: 10, color: C.accent4, align: "center", fill: { color: C.background1 } });
  };
  step("1", "kulcscsomag feltöltése", xb, xs, 2.3, "IK, aláírt SPK, több OPK");
  step("2", "csomag lekérése", xa, xs, 2.9);
  step("3", "IK, SPK, aláírás, egy OPK", xs, xa, 3.4, "a kiadott OPK törlődik");
  label(s, "4  aláírás ellenőrzése, új EK, négy DH", xa - 0.6, 3.76, 2.95, 0.32, { fill: C.accent6, fontSize: 11 });
  step("5", "első üzenet: IK, EK, ct", xa, xs, 4.42);
  step("6", "továbbítás", xs, xb, 4.72);
  label(s, "7  Bob ugyanazt az SK-t számolja ki", xs - 0.5, 4.9, 2.95, 0.32, { fill: C.background2, fontSize: 11 });
  // right: the computation
  box(s, 5.85, 1.5, 3.65, 3.65);
  text(s, "Alice számítása", { x: 6.05, y: 1.62, w: 3.3, h: 0.3, fontSize: 15, bold: true });
  const dh = [
    ["DH1 = DH(IK_A, SPK_B)", "Alice hitelesítése"],
    ["DH2 = DH(EK_A, IK_B)", "Bob hitelesítése"],
    ["DH3 = DH(EK_A, SPK_B)", "forward secrecy"],
    ["DH4 = DH(EK_A, OPK_B)", "egyszeri frissesség"],
  ];
  dh.forEach(([f, m], i) => {
    const y = 2.02 + i * 0.56;
    text(s, f, { x: 6.05, y, w: 3.3, h: 0.26, fontSize: 13, fontFace: MONO, bold: true });
    text(s, m, { x: 6.05, y: y + 0.26, w: 3.3, h: 0.24, fontSize: 11, color: C.accent4 });
  });
  label(s, "SK = HKDF(DH1‖DH2‖DH3‖DH4)", 6.05, 4.3, 3.25, 0.36, { fill: C.accent6, mono: true, fontSize: 12 });
  text(s, "AD = IK_A ‖ IK_B: minden üzenethez kötve", { x: 6.05, y: 4.76, w: 3.3, h: 0.26, fontSize: 11, color: C.accent4 });
  s.addNotes("Bob előre feltölti a kulcscsomagját, utána akár offline is lehet. Alice lekéri, ellenőrzi az SPK aláírását, új efemer kulcsot generál, és négy DH-t számol. Az első kettő a két identitást köti be, a harmadik és a negyedik rövid életű kulcsokból ad forward secrecy-t. Az első üzenetből Bob ugyanazt az SK-t számolja ki. Kód: x3dh.py, initiate és respond.");
}

// ============================================================================
// 6. Double Ratchet
// ============================================================================
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Elmélet" });
  s.addText("Double Ratchet: új kulcs minden üzenethez", { placeholder: "title" });
  const cols = [
    { x: 2.25, dh: "DH(a1, B0)", who: "Alice küldő lánca", color: C.accent1 },
    { x: 5.05, dh: "DH(b1, A1)", who: "Bob küldő lánca", color: C.accent5 },
    { x: 7.85, dh: "DH(a2, B1)", who: "Alice küldő lánca", color: C.accent1 },
  ];
  const yRoot = 1.72;
  text(s, "Gyökérlánc", { x: 0.5, y: 1.2, w: 1.3, h: 0.24, fontSize: 11, bold: true, color: C.accent4 });
  ["RK0 = SK", "RK1", "RK2", "RK3"].forEach((k, i) => {
    const x = i === 0 ? 0.5 : cols[i - 1].x + 0.85;
    const w = i === 0 ? 1.0 : 0.7;
    label(s, k, x, yRoot, w, 0.38, { fill: C.accent6, mono: true, fontSize: 11 });
  });
  cols.forEach((c, i) => {
    // chain background first, so everything else sits on top of it
    box(s, c.x - 1.1, 2.4, 2.5, 2.38, { fill: C.background2 });
    label(s, c.dh, c.x - 0.6, 1.14, 1.2, 0.3, { fill: C.background1, line: c.color, mono: true, fontSize: 10, bold: false });
    arrow(s, c.x, 1.44, c.x, yRoot - 0.02);
    label(s, "KDF_RK", c.x - 0.5, yRoot, 1.0, 0.38, { fill: C.background1, line: C.text1, fontSize: 11 });
    const from = i === 0 ? 1.5 : cols[i - 1].x + 1.55;
    arrow(s, from, yRoot + 0.19, c.x - 0.52, yRoot + 0.19);
    arrow(s, c.x + 0.5, yRoot + 0.19, c.x + 0.83, yRoot + 0.19);
    arrow(s, c.x, yRoot + 0.38, c.x, 2.56);
    // symmetric chain: CK -> MK, CK -> MK
    const xc = c.x - 0.4, base = i === 2 ? 3 : 1;
    [0, 1].forEach((r) => {
      const y = 2.58 + r * 0.7;
      label(s, "CK", xc, y, 0.8, 0.34, { fill: C.background1, line: c.color, fontSize: 11 });
      arrow(s, xc + 0.8, y + 0.17, xc + 1.08, y + 0.17);
      label(s, `MK${base + r}`, xc + 1.1, y, 0.62, 0.34, { fill: C.accent2, mono: true, fontSize: 11 });
      arrow(s, c.x, y + 0.34, c.x, y + 0.68);
    });
    text(s, "CK …", { x: xc, y: 4.0, w: 0.8, h: 0.24, fontSize: 11, bold: true, align: "center" });
    text(s, c.who, { x: c.x - 1.0, y: 4.42, w: 2.3, h: 0.26, fontSize: 12, bold: true, color: c.color });
  });
  text(s, [
    { text: "Szimmetrikus ratchet (HMAC): ", options: { bold: true } },
    { text: "egyirányú lánc, a használt kulcs törlődik → forward secrecy" },
  ], { x: 0.5, y: 4.9, w: 4.4, h: 0.5, fontSize: 12 });
  text(s, [
    { text: "DH ratchet (HKDF): ", options: { bold: true } },
    { text: "irányváltáskor új X25519 kulcs → post-compromise security" },
  ], { x: 5.1, y: 4.9, w: 3.9, h: 0.5, fontSize: 12 });
  s.addNotes("Az SK a gyökérlánc kezdőértéke. Két ratchet dolgozik. A szimmetrikus minden üzenetnél lép: a lánckulcsból HMAC-kel üzenetkulcs és új lánckulcs lesz, a régi törlődik. A DH ratchet irányváltáskor lép: új kulcspár, új DH titok a gyökérkulcsba. Az első a múltat védi, a második a jövőt. Kód: ratchet.py, kdf_ck és _dh_ratchet.");
}

// ============================================================================
// 7. Megvalósítás
// ============================================================================
pres.addSection({ title: "Projekt" });
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Projekt" });
  s.addText("Nyolc modul, 28 teszt, egy külső függőség", { placeholder: "title" });
  // layered architecture (left)
  const L = 0.5, W = 5.6;
  text(s, "Kliens", { x: L, y: 1.38, w: 2, h: 0.24, fontSize: 11, bold: true, color: C.accent4 });
  label(s, "cli.py  ·  client.py", L, 1.65, 3.6, 0.5, { fill: C.background2, mono: true, fontSize: 12 });
  label(s, "storage.py", L + 3.8, 1.65, 1.8, 0.5, { fill: C.background2, mono: true, fontSize: 12 });
  label(s, "account.py", L, 2.3, W, 0.5, { fill: C.background2, mono: true, fontSize: 12 });
  label(s, "x3dh.py", L, 2.95, 2.7, 0.5, { fill: C.accent1, color: C.background1, mono: true, fontSize: 12 });
  label(s, "ratchet.py", L + 2.9, 2.95, 2.7, 0.5, { fill: C.accent1, color: C.background1, mono: true, fontSize: 12 });
  label(s, "primitives.py   →   cryptography könyvtár", L, 3.6, W, 0.5, { fill: C.accent6, mono: true, fontSize: 12 });
  arrow(s, L + 1.8, 4.12, L + 1.8, 4.48, { width: 1.5 });
  text(s, "HTTP + JSON", { x: L + 1.95, y: 4.17, w: 1.6, h: 0.24, fontSize: 11, color: C.accent4 });
  label(s, "server.py  (nem megbízható közvetítő)", L, 4.5, W, 0.5, { fill: C.accent4, color: C.background1, mono: true, fontSize: 12 });
  // what each layer does (right)
  const rows = [
    ["cli, client", "csevegő és a szerver hívása"],
    ["account", "munkamenetek, üzenetformátum"],
    ["x3dh, ratchet", "a protokoll: ez a saját kód lényege"],
    ["primitives", "minden kriptográfiai hívás egy helyen"],
    ["storage", "állapotfájl: scrypt + AEAD"],
    ["server", "kulcscsomagok, egyszeri OPK, üzenetsor"],
  ];
  rows.forEach(([m, d], i) => {
    const y = 1.62 + i * 0.57;
    text(s, m, { x: 6.45, y, w: 3.05, h: 0.24, fontSize: 12, bold: true, fontFace: MONO, color: C.accent1 });
    text(s, d, { x: 6.45, y: y + 0.24, w: 3.05, h: 0.26, fontSize: 12 });
  });
  s.addNotes("Kb. 1800 sor Python, 28 teszt, egyetlen függőség. Rétegek: lent a primitívek, felette a két protokoll, azok felett a fiók, amely összeköti őket és kezeli a munkameneteket. A helyi állapot jelszóval titkosított fájlban van. A szerver külön folyamat, sima HTTP-n: szándékosan, mert a tartalmat nem a csatorna védi.");
}

// ============================================================================
// 8. Élő demó
// ============================================================================
{
  const s = pres.addSlide({ masterName: "SOTET", sectionTitle: "Projekt" });
  s.addText("Élő demó: szerver és két kliens", { placeholder: "title" });
  const term = [
    ["1. terminál", "python -m e2ee.server", "A szerver naplója: mit lát egy üzenetből?"],
    ["2. terminál", "python -m e2ee.cli bob", "Bob feltölti a kulcscsomagját, majd fogad."],
    ["3. terminál", "python -m e2ee.cli alice", "Alice munkamenetet nyit: /chat bob"],
  ];
  term.forEach(([head, cmd, sub], i) => {
    const x = 0.5 + i * 3.07;
    box(s, x, 1.5, 2.87, 1.75, { fill: C.text1 });
    text(s, head, { x: x + 0.2, y: 1.65, w: 2.5, h: 0.28, fontSize: 14, bold: true, color: C.accent2 });
    text(s, cmd, { x: x + 0.2, y: 2.0, w: 2.5, h: 0.5, fontSize: 12, fontFace: MONO, color: C.background1 });
    text(s, sub, { x: x + 0.2, y: 2.55, w: 2.5, h: 0.6, fontSize: 12, color: C.background2 });
  });
  text(s, "Mire érdemes figyelni", { x: 0.5, y: 3.6, w: 9, h: 0.3, fontSize: 16, bold: true, color: C.background1 });
  const watch = [
    "A szerver csak rejtjelezett szöveget és metaadatot naplóz.",
    "Irányváltáskor DH ratchet lépés történik: új gyökérkulcs.",
    "A biztonsági szám a két oldalon megegyezik.",
  ];
  watch.forEach((w, i) => {
    circle(s, String(i + 1), 0.5, 4.05 + i * 0.42, 0.3, { fill: C.accent2, color: C.text1, fontSize: 11 });
    text(s, w, { x: 0.95, y: 4.07 + i * 0.42, w: 8.5, h: 0.3, fontSize: 14, color: C.background1 });
  });
  s.addNotes("Itt váltok a terminálokra. Sorrend: szerver, Bob, Alice. Alice: /chat bob, üzenet. Bob: /chat alice, válasz. Mindkettő: /szam. Alice: /allapot és /szerver. Utána a támadások: python -m demo.bemutato --lepes 8, majd --lepes 10. B terv, ha a hálózatos rész elakad: python -m demo.bemutato --szunet.");
}

// ============================================================================
// 9. Támadások
// ============================================================================
pres.addSection({ title: "Eredmények" });
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Eredmények" });
  s.addText("Hat támadás elbukik; a hetediket csak a biztonsági szám leplezi le", { placeholder: "title" });
  const rows = [
    ["Támadás", "Eredmény", "Ami megvédi"],
    ["Egy bit átírása az üzenetben", "elutasítva", "Poly1305 címke (AEAD)"],
    ["A fejléc sorszámának átírása", "elutasítva", "a fejléc hitelesített társított adat"],
    ["Üzenet visszajátszása", "elutasítva", "egyszer használható üzenetkulcs"],
    ["Hamis SPK a szervertől", "megszakad", "Ed25519 aláírás az prekey-n"],
    ["Régi üzenetek ellopott állapottal", "elutasítva", "kulcstörlés és OPK (forward secrecy)"],
    ["Új üzenetek ellopott állapottal", "egy váltás után kiesik", "DH ratchet (post-compromise security)"],
    ["Teljes kulcscsere a szerveren (MITM)", "sikerül", "csak a biztonsági szám összevetése"],
  ];
  const none = { type: "none" }, hair = { type: "solid", pt: 0.75, color: HAIR };
  const table = rows.map((r, ri) => r.map((cell, ci) => ({
    text: cell,
    options: {
      bold: ri === 0 || ci === 0, fontSize: 12.5, color: ri === 7 && ci === 1 ? C.accent3 : C.text1,
      fill: ri === 7 ? { color: C.accent6 } : undefined,
      border: [none, none, ri === 0 ? { type: "solid", pt: 1.25, color: "5B6B70" } : hair, none],
      valign: "middle",
    },
  })));
  s.addTable(table, { x: 0.5, y: 1.55, w: 9.0, colW: [3.5, 2.0, 3.5], rowH: 0.43, objectName: "tamadasok" });
  s.addNotes("A bemutató program tíz lépése közül ezek a támadások. Az első hatot a protokoll magától elhárítja. A hetedik más: ha a szerver a teljes kulcscsomagot kicseréli a sajátjára, az X3DH hibátlanul lefut, a támadó olvas. Ezt csak az veszi észre, aki egy másik csatornán összeveti a biztonsági számot.");
}

// ============================================================================
// 10. Tanulságok
// ============================================================================
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Eredmények" });
  s.addText("Négy tanulság a megvalósításból", { placeholder: "title" });
  const items = [
    ["Az identitást a protokoll nem ellenőrzi helyettünk", "A teljes kulcscserés támadás hibátlanul átmegy az X3DH-n. A biztonsági szám összevetése nem kihagyható lépés."],
    ["Az OPK nem dísz", "OPK nélkül az ellopott IK és SPK visszafejti az első üzenetet; OPK-val nem. Ezért kell az utántöltés és az SPK cseréje."],
    ["Az állapotkezelés nehezebb, mint a kriptográfia", "A hibalehetőségek a sorrendcserénél, a kihagyott kulcsoknál és a hibás üzenet utáni visszaállásnál voltak."],
    ["A tesztek valódi hibát fogtak", "Újraregisztráláskor a már kiadott OPK visszakerült a szerverre. A szerver most csak új sorszámú OPK-t fogad el."],
  ];
  items.forEach(([head, sub], i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = 0.5 + col * 4.6, y = 1.2 + row * 2.05;
    box(s, x, y, 4.4, 1.85);
    circle(s, String(i + 1), x + 0.2, y + 0.22, 0.42);
    text(s, head, { x: x + 0.8, y: y + 0.2, w: 3.4, h: 0.55, fontSize: 15, bold: true });
    text(s, sub, { x: x + 0.8, y: y + 0.8, w: 3.4, h: 0.95, fontSize: 12.5, color: C.accent4 });
  });
  s.addNotes("Négy dolog, amit a megvalósítás közben tanultam. A második a legérdekesebb: a demó 9. lépése megmutatja, hogy OPK nélkül az ellopott hosszú távú kulcsokkal az első üzenet visszafejthető. A negyedik egy valódi hiba volt, amit a rendszerteszt fogott meg.");
}

// ============================================================================
// 11. Korlátok
// ============================================================================
{
  const s = pres.addSlide({ masterName: "TARTALOM", sectionTitle: "Eredmények" });
  s.addText("Oktatási megvalósítás: ami az éles rendszerhez hiányzik", { placeholder: "title" });
  const rows = [
    ["Ebben a projektben", "A valódi Signalban"],
    ["két identitáskulcs: X25519 és Ed25519", "egy kulcs, XEdDSA aláírással"],
    ["nincs SPK-csere", "az SPK rendszeresen cserélődik"],
    ["a szerver látja a metaadatot, sima HTTP", "TLS és sealed sender"],
    ["egy fiók, egy eszköz", "több eszköz, eszközönként külön munkamenet"],
    ["klasszikus X3DH", "PQXDH: posztkvantum kiegészítés (2023)"],
    ["Python: a kulcs törlése nem garantált", "memóriabiztos megvalósítás, független audit"],
  ];
  const none = { type: "none" }, hair = { type: "solid", pt: 0.75, color: HAIR };
  const table = rows.map((r, ri) => r.map((cell) => ({
    text: cell,
    options: { bold: ri === 0, fontSize: 13, color: C.text1, border: [none, none, ri === 0 ? { type: "solid", pt: 1.25, color: "5B6B70" } : hair, none], valign: "middle" },
  })));
  s.addTable(table, { x: 0.5, y: 1.55, w: 9.0, colW: [4.5, 4.5], rowH: 0.46, objectName: "korlatok" });
  text(s, "A jobb oldali oszlop nem az előadások anyaga, hanem a Signal nyilvános dokumentációjából származik.", { x: 0.5, y: 4.95, w: 8.3, h: 0.3, fontSize: 11, color: C.accent4 });
  s.addNotes("Ez oktatási megvalósítás, senki nem auditálta. A legfontosabb eltérések: két identitáskulcs az XEdDSA helyett, nincs SPK-csere, a metaadat látszik, és Pythonban a kulcsok tényleges törlése a memóriából nem garantált. Ha kevés az idő, ez a dia kihagyható.");
}

// ============================================================================
// 12. Összefoglalás
// ============================================================================
{
  const s = pres.addSlide({ masterName: "SOTET", sectionTitle: "Eredmények" });
  s.addText("Összefoglalás", { placeholder: "title" });
  const items = [
    ["X3DH", "Hitelesített közös titkot ad akkor is, ha a címzett offline."],
    ["Double Ratchet", "Üzenetenként új kulcs: egy kulcslopás kára a múlt és a jövő felé is korlátozott."],
    ["A felhasználó szerepe", "A primitívek az előadásokról ismertek, de a biztonság azon is múlik, hogy a felek ellenőrzik-e egymás kulcsát."],
  ];
  items.forEach(([head, sub], i) => {
    const y = 1.35 + i * 1.05;
    circle(s, String(i + 1), 0.5, y + 0.05, 0.5, { fill: C.accent2, color: C.text1, fontSize: 16 });
    text(s, head, { x: 1.25, y, w: 8.2, h: 0.32, fontSize: 18, bold: true, color: C.background1 });
    text(s, sub, { x: 1.25, y: y + 0.36, w: 8.2, h: 0.55, fontSize: 14, color: C.background2 });
  });
  text(s, "Kérdések?", { x: 0.5, y: 4.6, w: 5, h: 0.5, fontSize: 24, bold: true, color: C.accent2 });
  s.addNotes("Három mondat zárásnak, utána kérdések. A várható kérdésekre a felkészülési jegyzetben vannak rövid válaszok.");
}

(async () => {
  const file = "E2EE_uzenetkuldo_bemutato.pptx";
  await pres.writeFile({ fileName: file });
  await applyTheme(file, THEME);
  console.log("written", file);
})();
