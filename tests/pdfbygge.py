"""Bygg en riktig pdf av en testårsredovisning i layoutläge, som ett bokslutsprogram gör.

Etiketter och rubriker sätts vänsterställda med proportionellt typsnitt (Helvetica). Belopp och kolumnrubriker
sätts högerställda vid sin kolumn. Då testas hela kedjan, från pdf:ens textlager till dokument/1, och inte bara
textfilerna. Kräver reportlab (bara för testerna).
"""
from sifferkontroll.konvertering.rader import tolka_rad

PUNKTER_PER_TECKEN = 4.1  # 140 tecken bred layouttext blir ungefär en A4-bredd
VANSTER = 40
RADHOJD = 11


def skala_textmatris(sokvag, mal, k=10.56):
    """Skriver om pdf:en så att teckenstorleken blir 1/k och textmatrisen skalar med k i stället: samma
    uppställning, satt som de pdf:er en del bokslutsprogram gör ("/TT1 1 Tf" med "10.56 0 0 10.56 x y Tm").
    Geometrin är densamma, bara skriven på ett annat sätt. Används för att pröva att inläsningen räknar om den
    (issue #16).

    Med k=None blir varje teckenstorlek 1 och textmatrisen bär storleken, som i pilotfilen: rubriker i 15,36
    och 11,52, brödtext i 10,56, alla med "/TT1 1 Tf". Då skalar matriserna olika på samma sida (issue #21)."""
    import pypdf
    from pypdf.generic import ContentStream, FloatObject, NameObject

    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        ops = ContentStream(sida.get_contents(), None).operations
        nya = []
        storlek = 1.0
        for operander, op in ops:
            if k is None:
                if op == b"Tf" and len(operander) == 2:
                    storlek = float(operander[1])
                    nya.append(([operander[0], FloatObject(1)], op))
                    continue
                if op == b"TL" and len(operander) == 1:
                    nya.append(([FloatObject(float(operander[0]) / storlek)], op))
                    continue
            kk = storlek if k is None else k
            if op == b"Tm" and len(operander) == 6:
                a, b, c, d, e, f = (float(v) for v in operander)
                nya.append(([FloatObject(a * kk), FloatObject(b), FloatObject(c), FloatObject(d * kk),
                             FloatObject(e), FloatObject(f)], op))
            elif op == b"Tf" and len(operander) == 2:
                nya.append(([operander[0], FloatObject(float(operander[1]) / k)], op))
            elif op == b"TL" and len(operander) == 1:
                nya.append(([FloatObject(float(operander[0]) / k)], op))
            else:
                nya.append((operander, op))
        ny = ContentStream(None, None)
        ny.operations = nya
        sida[NameObject("/Contents")] = ny
        w.add_page(sida)
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


def som_formular(sokvag, mal, matris=(1.04, 0, 0, 1.04, 0, 0.79)):
    """Lägger varje sidas innehåll i ett formulärobjekt som sidan ritar med en matris nära identitet, som
    pilotfilen i issue #16 (/Fm1 Do med [1.04 0 0 1.04 0 0.79])."""
    import pypdf
    from pypdf.generic import (ArrayObject, ContentStream, DecodedStreamObject, DictionaryObject, FloatObject,
                               NameObject)

    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        ny = w.add_page(sida)
        res = ny["/Resources"].get_object()
        form = DecodedStreamObject()
        form.set_data(ny.get_contents().get_data())
        form.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Form"),
            NameObject("/BBox"): ArrayObject([FloatObject(float(v)) for v in ny.mediabox]),
            NameObject("/Matrix"): ArrayObject([FloatObject(v) for v in matris]),
            NameObject("/Resources"): res,
        })
        ref = w._add_object(form)
        nyres = DictionaryObject({NameObject("/XObject"): DictionaryObject({NameObject("/Fm1"): ref})})
        ny[NameObject("/Resources")] = nyres
        innehall = ContentStream(None, None)
        innehall.operations = [([], b"q"), ([NameObject("/Fm1")], b"Do"), ([], b"Q")]
        ny[NameObject("/Contents")] = w._add_object(innehall)
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


def bygg_pdf(text, sokvag, typsnitt="Helvetica", storlek=8.5, rubrikstorlek=None, hogerkant=None):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    from varianter import _sidor

    c = canvas.Canvas(str(sokvag), pagesize=A4)
    bredd, hojd = A4
    # Bredare layouttext än 140 tecken (indragna summarader) sätts mindre så att den ryms på sidan, som när ett
    # program sätter summorna längre ut i samma sidbredd. Teckenstorleken följer med, annars skulle etiketterna
    # skriva över beloppen, vilket ingen pdf gör.
    langst = max((len(r) for _, rader in _sidor(text) for r in rader), default=0)
    ppt = PUNKTER_PER_TECKEN * min(1.0, 140 / max(langst, 1))
    if hogerkant:  # längsta raden slutar här (punkter), så att sidan ryms även när den skalas upp
        ppt = (hogerkant - VANSTER) / max(langst, 1)
    skala = min(1.0, ppt / PUNKTER_PER_TECKEN)
    storlek *= skala
    rubrikstorlek = rubrikstorlek * skala if rubrikstorlek else None
    for _, rader in _sidor(text):
        y = hojd - 50
        rubrik = rubrikstorlek
        for rad in rader:
            if rad.strip():
                r = tolka_rad(1, 1, rad)
                # Sidans första rad (Balansräkning, Not 3 ...) i rubrikstorlek, när en sådan anges.
                grad = rubrik if rubrik and len(r.falt) == 1 else storlek
                rubrik = None
                for f in r.falt:
                    c.setFont(typsnitt, grad)
                    if f.typ in ("belopp", "not", "period") and f.start > 20:
                        c.drawRightString(VANSTER + f.slut * ppt, y, f.text)
                    else:
                        c.drawString(VANSTER + f.start * ppt, y, f.text)
            y -= RADHOJD
            if y < 40:
                break
        c.showPage()
    c.save()
    return sokvag


ESIGN_TF = 327.68
ESIGN_YTTRE = 0.75


def esignerad(sokvag, mal, stampel="ID: 7F3C9A2E41B05D68 Status: Signerat av alla", per_textbit=False):
    """Skriver om pdf:en som e-signeringstjänsten i issue #77 (OpenPDF, modifierad med iText 5.5.8): varje sida blir
    ett formulärobjekt som speglar y och skalar 0,75 ("0.75 0 0 -0.75 0 <höjd> cm"). Texten ritas med teckenstorlek
    327,68 och en liten skala s i CTM som bär den verkliga storleken: "q s 0 0 s 0 0 cm BT /F1 327.68 Tf
    1 0 0 -1 x y Tm (...) Tj ... ET Q". På varje rad ritas textbitarna med samma storlek i samma BT, var och en med
    egen Tm. per_textbit=True ger en BT per textbit, som utdraget i issuen. Sidan ser likadan ut; bara sättet att
    skriva den skiljer. Med stampel får varje sida en sidfot med ett id, som signeringstjänstens."""
    import pypdf
    from pypdf.generic import (ArrayObject, ContentStream, DecodedStreamObject, DictionaryObject, FloatObject,
                               NameObject, NumberObject, TextStringObject)

    def tal(v):
        return FloatObject(round(v, 6))

    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        ny = w.add_page(sida)
        hojd = float(ny.mediabox.height)
        res = ny["/Resources"].get_object()
        bitar, typsnitt, storlek, tm = [], None, None, None
        for operander, op in ContentStream(ny.get_contents(), None).operations:
            if op == b"Tf" and len(operander) == 2:
                typsnitt, storlek = operander[0], float(operander[1])
            elif op == b"Tm" and len(operander) == 6:
                tm = (float(operander[4]), float(operander[5]))
            elif op == b"Tj" and tm is not None:
                bitar.append((typsnitt, storlek, tm[0], tm[1], operander[0]))
        if stampel and typsnitt is not None:
            bitar.append((typsnitt, 6.0, 40.0, 20.0, TextStringObject(stampel)))
        grupper = []  # textbitar som ritas i samma q s cm BT ... ET Q
        for b in bitar:
            if not per_textbit and grupper and grupper[-1][-1][:2] == b[:2] and grupper[-1][-1][3] == b[3]:
                grupper[-1].append(b)
            else:
                grupper.append([b])
        form_ops = [([], b"q"), ([tal(ESIGN_YTTRE), tal(0), tal(0), tal(-ESIGN_YTTRE), tal(0), tal(hojd)], b"cm")]
        for g in grupper:
            namn, grad = g[0][:2]
            s = grad / (ESIGN_YTTRE * ESIGN_TF)
            k = ESIGN_YTTRE * s
            form_ops.extend([([], b"q"), ([tal(s), tal(0), tal(0), tal(s), tal(0), tal(0)], b"cm"), ([], b"BT"),
                             ([namn, tal(ESIGN_TF)], b"Tf")])
            for _, _, x, y, txt in g:
                form_ops.append(([NumberObject(1), NumberObject(0), NumberObject(0), NumberObject(-1), tal(x / k),
                                  tal((hojd - y) / k)], b"Tm"))
                form_ops.append(([txt], b"Tj"))
            form_ops.extend([([], b"ET"), ([], b"Q")])
        form_ops.append(([], b"Q"))
        innehall = ContentStream(None, None)
        innehall.operations = form_ops
        form = DecodedStreamObject()
        form.set_data(innehall.get_data())
        form.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Form"),
            NameObject("/BBox"): ArrayObject([FloatObject(float(v)) for v in ny.mediabox]),
            NameObject("/Resources"): res,
        })
        ref = w._add_object(form)
        ny[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/XObject"): DictionaryObject({NameObject("/Xf1"): ref})})
        sidans = ContentStream(None, None)
        sidans.operations = [([], b"q"), ([NameObject("/Xf1")], b"Do"), ([], b"Q")]
        ny[NameObject("/Contents")] = w._add_object(sidans)
    w.add_metadata({"/Producer": "OpenPDF 1.3.30; modified using iText 5.5.8"})
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


WK_SKALA = 0.24
WK_FORSKJUTNING = (28.32, 813.68)


def wkhtmltopdf_lik(sokvag, mal, fetstil=True):
    """Skriver om pdf:en som wkhtmltopdf 0.12 (Qt 4.8) skriver sina sidor (issue #77, uppföljning): sidan skalar 0,24
    och speglar y ("0.24 0 0 -0.24 28.32 813.68 cm"), och varje textbit skrivs tecken för tecken i ett BT med
    teckenstorlek runt 35 till 50: "BT /F1 35.4 Tf 1 0 0 -1 0 0 Tm x y Td (N) Tj 28.27 0 Td (e) Tj ... ET".
    Mellanslag skrivs inte; nästa tecken flyttas bara längre. Med fetstil skrivs rubrikerna (en rad med ett enda fält)
    två gånger med en liten förskjutning, som Qt fejkar fetstil. Sidan ser likadan ut; bara sättet att skriva den
    skiljer."""
    import pypdf
    from pypdf.generic import ContentStream, FloatObject, NameObject, NumberObject, TextStringObject
    from reportlab.pdfbase.pdfmetrics import stringWidth

    def tal(v):
        return FloatObject(round(v, 4))

    k, (e, f) = WK_SKALA, WK_FORSKJUTNING
    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        ny = w.add_page(sida)
        bitar, typsnitt, storlek, tm = [], None, None, None
        for operander, op in ContentStream(ny.get_contents(), None).operations:
            if op == b"Tf" and len(operander) == 2:
                typsnitt, storlek = operander[0], float(operander[1])
            elif op == b"Tm" and len(operander) == 6:
                tm = (float(operander[4]), float(operander[5]))
            elif op == b"Tj" and tm is not None:
                bitar.append((typsnitt, storlek, tm[0], tm[1], str(operander[0])))
        per_rad = {}
        for b in bitar:
            per_rad.setdefault(b[3], []).append(b)
        ops = [([], b"q"), ([tal(k), tal(0), tal(0), tal(-k), tal(e), tal(f)], b"cm")]
        for b in bitar:
            namn, grad, x, y, txt = b
            tf = grad / k
            ganger = [(0.0, 0.0)]
            if fetstil and len(per_rad[y]) == 1 and not any(c.isdigit() for c in txt):
                ganger.append((0.3 / k, 0.0))  # fejkad fetstil: samma text en gång till, förskjuten
            for dx, dy in ganger:
                ops += [([], b"BT"), ([namn, tal(tf)], b"Tf"),
                        ([NumberObject(1), NumberObject(0), NumberObject(0), NumberObject(-1), NumberObject(0),
                          NumberObject(0)], b"Tm"),
                        ([tal((x - e) / k + dx), tal(-((f - y) / k + dy))], b"Td")]
                for i, c in enumerate(txt):
                    if i:
                        ops.append(([tal(stringWidth(txt[i - 1], "Helvetica", tf)), tal(0)], b"Td"))
                    ops.append(([TextStringObject(c)], b"Tj"))
                ops.append(([], b"ET"))
        ops.append(([], b"Q"))
        innehall = ContentStream(None, None)
        innehall.operations = ops
        ny[NameObject("/Contents")] = w._add_object(innehall)
    w.add_metadata({"/Producer": "Qt 4.8.7", "/Creator": "wkhtmltopdf 0.12.6.1"})
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


def ett_textobjekt(sokvag, mal, flytt="Tm"):
    """Skriver om pdf:en så att all text på en sida står i ett enda textobjekt (BT ... ET), som en del
    bokslutsprogram skriver sina sidor (issue #80). reportlab sätter varje textbit i ett eget textobjekt.

    flytt="Tm": varje textbit placeras med en egen Tm, som förut. flytt="Td": textbitarna efter den första flyttas
    med Td i förhållande till den förra placeringen, när skalan är densamma (annars står Tm kvar). Geometrin är
    densamma i båda fallen."""
    import pypdf
    from pypdf.generic import ContentStream, FloatObject, NameObject

    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        ops = ContentStream(sida.get_contents(), None).operations
        fore = [o for o in ops if o[1] == b"cm"]
        text, forra = [], None
        for operander, op in ops:
            if op in (b"BT", b"ET", b"cm") or op == b"T*":
                continue  # T* efter varje textbit flyttar bara till nästa rad, som nästa placering sätter ändå
            if op == b"Tm" and flytt == "Td":
                m = [float(v) for v in operander]
                if forra is not None and m[:4] == forra[:4]:
                    text.append(([FloatObject((m[4] - forra[4]) / m[0]), FloatObject((m[5] - forra[5]) / m[3])],
                                 b"Td"))
                    forra = m
                    continue
                forra = m
            text.append((operander, op))
        ny = ContentStream(None, None)
        ny.operations = fore + [([], b"BT")] + text + [([], b"ET")]
        sida[NameObject("/Contents")] = ny
        w.add_page(sida)
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


WK_CTM = (0.24, 0, 0, -0.24, 28.32, 813.68)  # som wkhtmltopdf: skala 0,24 och y-axeln vänd


def teckenvis(sokvag, mal, fetstil=None, forskjutning=0.4):
    """Skriver om pdf:en som wkhtmltopdf skriver sina sidor (issue #80, prövat mot en verklig fil från wkhtmltopdf
    0.12.6.1 med Qt 4.8.7): sidan har "0.24 0 0 -0.24 28.32 813.68 cm", all text står i ett textobjekt med
    "1 0 0 -1 0 0 Tm", och texten skrivs tecken för tecken, en Tj per tecken med Td till nästa. Teckenstorleken
    står i den skalade rymden (8,5 punkter blir 35,4). Geometrin är densamma som i originalet.

    fetstil(text) -> bool: text som skrivs två gånger, den andra förskjuten `forskjutning` punkter åt höger
    ("fejkad fetstil")."""
    import pypdf
    from pypdf.generic import ContentStream, FloatObject, NameObject, TextStringObject
    from reportlab.pdfbase.pdfmetrics import stringWidth

    a, _, _, d, e, f = WK_CTM
    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        ops = ContentStream(sida.get_contents(), None).operations
        ut = [([FloatObject(v) for v in WK_CTM], b"cm"), ([], b"BT"),
              ([FloatObject(v) for v in (1, 0, 0, -1, 0, 0)], b"Tm")]
        tlm = [0.0, 0.0]  # radens början i textrymden (Td räknas från den)
        storlek, typsnitt, satt = 10.0, "/F1", None
        lage = None

        def flytta(tx, ty):
            ut.append(([FloatObject(round(tx - tlm[0], 4)), FloatObject(round(ty - tlm[1], 4))], b"Td"))
            tlm[:] = [tx, ty]

        def skriv(text, x, y):
            nonlocal satt
            g = storlek / a
            if satt != (typsnitt, g):
                ut.append(([NameObject(typsnitt), FloatObject(round(g, 4))], b"Tf"))
                satt = (typsnitt, g)
            tx, ty = (x - e) / a, (y - f) / -d  # Tm [1 0 0 -1] vänder y en gång till
            for tecken in text:
                flytta(tx, ty)
                ut.append(([TextStringObject(tecken)], b"Tj"))
                tx += stringWidth(tecken, "Helvetica", g)

        for operander, op in ops:
            if op == b"Tf":
                typsnitt, storlek = str(operander[0]), float(operander[1])
            elif op == b"Tm":
                lage = (float(operander[4]), float(operander[5]))
            elif op == b"Tj" and lage:
                t = str(operander[0])
                skriv(t, *lage)
                if fetstil and fetstil(t):
                    skriv(t, lage[0] + forskjutning, lage[1])
        ut.append(([], b"ET"))
        ny = ContentStream(None, None)
        ny.operations = ut
        sida[NameObject("/Contents")] = ny
        w.add_page(sida)
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


TJ_KERNAR = (-17, 13, -6, 9, 0, -11, 4)  # små förskjutningar mellan tecknen, som e-signeringstjänstens TJ (issue #86)
TJ_LUCKA = 60.0  # punkter: en lucka mellan två fält som är bredare än så får en tom cell (ett ensamt blanktecken)


def _cid_typsnitt(w, tecken):
    """Ett Type0-typsnitt med Identity-H (två byte per tecken) och /W ur Helveticas bredder, utan inbäddad typsnittsfil.
    CID 1, 2, 3 ... är tecknen i `tecken` i tur och ordning, som i ett delmängdstypsnitt. /ToUnicode ger tecknet."""
    from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject,
                               TextStringObject)
    from reportlab.pdfbase.pdfmetrics import stringWidth

    bredder = ArrayObject([NumberObject(1), ArrayObject([NumberObject(round(stringWidth(t, "Helvetica", 1000)))
                                                         for t in tecken])])
    cmap = ["/CIDInit /ProcSet findresource begin", "12 dict begin", "begincmap",
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
            "/CMapName /Adobe-Identity-UCS def", "/CMapType 2 def", "1 begincodespacerange", "<0000> <FFFF>",
            "endcodespacerange", f"{len(tecken)} beginbfchar"]
    cmap += [f"<{i + 1:04X}> <{ord(t):04X}>" for i, t in enumerate(tecken)]
    cmap += ["endbfchar", "endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    tu = DecodedStreamObject()
    tu.set_data("\n".join(cmap).encode("ascii"))
    besk = DictionaryObject({NameObject("/Type"): NameObject("/FontDescriptor"),
                             NameObject("/FontName"): NameObject("/ABCDEF+Helvetica"),
                             NameObject("/Flags"): NumberObject(32),
                             NameObject("/FontBBox"): ArrayObject([NumberObject(v) for v in (-166, -225, 1000, 931)]),
                             NameObject("/ItalicAngle"): NumberObject(0), NameObject("/Ascent"): NumberObject(718),
                             NameObject("/Descent"): NumberObject(-207), NameObject("/CapHeight"): NumberObject(718),
                             NameObject("/StemV"): NumberObject(88)})
    cid = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/CIDFontType2"),
        NameObject("/BaseFont"): NameObject("/ABCDEF+Helvetica"),
        NameObject("/CIDSystemInfo"): DictionaryObject({NameObject("/Registry"): TextStringObject("Adobe"),
                                                        NameObject("/Ordering"): TextStringObject("Identity"),
                                                        NameObject("/Supplement"): NumberObject(0)}),
        NameObject("/FontDescriptor"): w._add_object(besk), NameObject("/DW"): NumberObject(1000),
        NameObject("/W"): bredder, NameObject("/CIDToGIDMap"): NameObject("/Identity")})
    return DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type0"),
        NameObject("/BaseFont"): NameObject("/ABCDEF+Helvetica"), NameObject("/Encoding"): NameObject("/Identity-H"),
        NameObject("/DescendantFonts"): ArrayObject([w._add_object(cid)]), NameObject("/ToUnicode"): w._add_object(tu)})


def esignerad_tj(sokvag, mal):
    """Skriver om pdf:en som e-signeringstjänsten i issue #86 (samma filtyp som i #77): varje sida är ett
    formulärobjekt som speglar y och skalar 0,75, och varje textrad ritas som "q s 0 0 s 0 0 cm BT 0 Tr /F1 327.68 Tf
    1 0 0 -1 x y Tm [...] TJ ET Q" med en enda TJ för hela raden. Typsnittet är Type0 med Identity-H (två byte per
    tecken) och /W. I TJ-matrisen står en sträng per tecken med små förskjutningar emellan (TJ_KERNAR), och fälten
    på raden skiljs åt av stora negativa förskjutningar, räknade ur teckenbredderna så att varje fält börjar där det
    stod. Efter varje fält utom det sista står ett blanktecken före förskjutningen, och en lucka bredare än TJ_LUCKA
    punkter får ett ensamt blanktecken mitt i (en tom cell). Sidan ser likadan ut; bara sättet att skriva den skiljer."""
    import pypdf
    from pypdf.generic import (ArrayObject, ByteStringObject, ContentStream, DecodedStreamObject, DictionaryObject,
                               FloatObject, NameObject, NumberObject)
    from reportlab.pdfbase.pdfmetrics import stringWidth

    def tal(v):
        return FloatObject(round(v, 6))

    r = pypdf.PdfReader(str(sokvag))
    sidor = []
    for sida in r.pages:
        bitar, storlek, tm = [], None, None
        for operander, op in ContentStream(sida.get_contents(), None).operations:
            if op == b"Tf" and len(operander) == 2:
                storlek = float(operander[1])
            elif op == b"Tm" and len(operander) == 6:
                tm = (float(operander[4]), float(operander[5]))
            elif op == b"Tj" and tm is not None:
                bitar.append((storlek, tm[0], tm[1], str(operander[0])))
        sidor.append(bitar)
    tecken = sorted({t for bitar in sidor for b in bitar for t in b[3]} | {" "})
    cid = {t: i + 1 for i, t in enumerate(tecken)}

    def bredd(t):  # i tusendelar av teckenstorleken, som i /W
        return round(stringWidth(t, "Helvetica", 1000))

    w = pypdf.PdfWriter()
    for sida, bitar in zip(r.pages, sidor):
        ny = w.add_page(sida)
        hojd = float(ny.mediabox.height)
        font_ref = w._add_object(_cid_typsnitt(w, tecken))
        rader = {}
        for b in bitar:
            rader.setdefault((b[0], b[2]), []).append(b)
        form_ops = [([], b"q"), ([tal(ESIGN_YTTRE), tal(0), tal(0), tal(-ESIGN_YTTRE), tal(0), tal(hojd)], b"cm")]
        for (grad, y), falt in rader.items():
            falt.sort(key=lambda b: b[1])
            s = grad / (ESIGN_YTTRE * ESIGN_TF)
            k = ESIGN_YTTRE * s
            x0 = falt[0][1]
            matris, pos, n = [], 0.0, 0  # pos: punkter från radens början, efter det som står i matrisen

            def visa(t):
                nonlocal pos, n
                if matris and isinstance(matris[-1], ByteStringObject):
                    kern = TJ_KERNAR[n % len(TJ_KERNAR)]
                    n += 1
                    if kern:
                        matris.append(NumberObject(kern))
                        pos -= kern / 1000 * grad
                matris.append(ByteStringObject(cid[t].to_bytes(2, "big")))
                pos += bredd(t) / 1000 * grad

            def flytta(till):
                nonlocal pos
                matris.append(NumberObject(-round((till - pos) / grad * 1000)))
                pos += round((till - pos) / grad * 1000) / 1000 * grad

            for i, (_, x, _, txt) in enumerate(falt):
                if i:
                    forra_slut = pos
                    visa(" ")
                    if x - x0 - forra_slut > TJ_LUCKA:  # tom cell: ett ensamt blanktecken mitt i luckan
                        flytta((forra_slut + x - x0) / 2)
                        visa(" ")
                    flytta(x - x0)
                for t in txt:
                    visa(t)
            form_ops += [([], b"q"), ([tal(s), tal(0), tal(0), tal(s), tal(0), tal(0)], b"cm"), ([], b"BT"),
                         ([NumberObject(0)], b"Tr"), ([NameObject("/F1"), tal(ESIGN_TF)], b"Tf"),
                         ([NumberObject(1), NumberObject(0), NumberObject(0), NumberObject(-1), tal(x0 / k),
                           tal((hojd - y) / k)], b"Tm"),
                         ([ArrayObject(matris)], b"TJ"), ([], b"ET"), ([], b"Q")]
        form_ops.append(([], b"Q"))
        innehall = ContentStream(None, None)
        innehall.operations = form_ops
        form = DecodedStreamObject()
        form.set_data(innehall.get_data())
        form.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Form"),
            NameObject("/BBox"): ArrayObject([FloatObject(float(v)) for v in ny.mediabox]),
            NameObject("/Resources"): DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}),
        })
        ref = w._add_object(form)
        ny[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/XObject"): DictionaryObject({NameObject("/Xf1"): ref})})
        sidans = ContentStream(None, None)
        sidans.operations = [([], b"q"), ([NameObject("/Xf1")], b"Do"), ([], b"Q")]
        ny[NameObject("/Contents")] = w._add_object(sidans)
    w.add_metadata({"/Producer": "OpenPDF 1.3.30; modified using iText 5.5.8"})
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


def _winansi_bredder(typsnitt="Helvetica"):
    """/FirstChar 32, /LastChar 255 och /Widths för ett standardtypsnitt med WinAnsiEncoding, som ett program som
    bäddar in bredderna skriver dem."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    def bredd(kod):
        try:
            return round(stringWidth(bytes([kod]).decode("cp1252"), typsnitt, 1000))
        except UnicodeDecodeError:
            return 0
    return 32, 255, [bredd(k) for k in range(32, 256)]


def en_strang_per_rad(sokvag, mal, ordavstand=0.0, kolumner="mellanslag"):
    """Skriver om pdf:en så att kolumnerna på en textrad bara framgår av teckenbredderna inne i en textvisning
    (issue #97). Typsnittet får /Widths, som i de filer där felet hittades.

    kolumner="mellanslag": varje textrad blir en enda textsträng, "BT /F1 8.5 Tf Tw 1 0 0 1 x y Tm (Belopp vid årets
    ingång      50 000        -30 000) Tj ET". Luckan mellan två fält fylls med så många mellanslag som närmast ger
    fältets läge (minst ett). ordavstand: Tw i punkter, som gör varje mellanslag bredare, så att luckorna mellan
    kolumnerna blir några få och breda mellanslag. Fälten står högst ett halvt mellanslag från sina lägen.

    kolumner="forskjutning": som de två verkliga filerna i issuen. Sidan har "1 0 0 -1 0 h cm", teckenstorlek 1 och
    textmatrisen "g 0 0 -g x y Tm" (g är teckenstorleken). Radens första fält (radnamnet) står i ett eget textobjekt,
    och resten av fälten i ett textobjekt med en enda TJ där varje nästa fält följer efter en stor förskjutning:
    "[(50 000) -6800 (12 345)] TJ". Fälten står exakt på sina lägen."""
    if kolumner == "forskjutning":
        return _forskjutna_kolumner(sokvag, mal)
    import pypdf
    from pypdf.generic import (ArrayObject, ByteStringObject, ContentStream, FloatObject, NameObject,
                               NumberObject)
    from reportlab.pdfbase.pdfmetrics import stringWidth

    forsta, sista, bredder = _winansi_bredder()
    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        bitar, typsnitt, storlek, tm = [], None, None, None
        for operander, op in ContentStream(sida.get_contents(), None).operations:
            if op == b"Tf" and len(operander) == 2:
                typsnitt, storlek = operander[0], float(operander[1])
            elif op == b"Tm" and len(operander) == 6:
                tm = (float(operander[4]), float(operander[5]))
            elif op == b"Tj" and tm is not None:
                bitar.append((typsnitt, storlek, tm[0], tm[1], str(operander[0])))
        rader = {}
        for b in bitar:
            rader.setdefault((b[0], b[1], b[3]), []).append(b)
        ut = []
        for (typsnitt, grad, y), falt in rader.items():
            falt.sort(key=lambda b: b[2])
            mellanslag = stringWidth(" ", "Helvetica", grad) + ordavstand
            x0, pos, strang = falt[0][2], falt[0][2], ""
            for i, (_, _, x, _, t) in enumerate(falt):
                if i:
                    n = max(1, round((x - pos) / mellanslag))
                    strang += " " * n
                    pos += n * mellanslag
                strang += t
                pos += stringWidth(t, "Helvetica", grad) + t.count(" ") * ordavstand
            ut += [([], b"BT"), ([typsnitt, FloatObject(grad)], b"Tf"), ([FloatObject(ordavstand)], b"Tw"),
                   ([NumberObject(1), NumberObject(0), NumberObject(0), NumberObject(1), FloatObject(round(x0, 3)),
                     FloatObject(round(y, 3))], b"Tm"),
                   ([ByteStringObject(strang.encode("cp1252"))], b"Tj"), ([], b"ET")]
        ny = ContentStream(None, None)
        ny.operations = ut
        sida[NameObject("/Contents")] = ny
        fonter = sida["/Resources"].get_object()["/Font"].get_object()
        for ref in fonter.values():
            font = ref.get_object()
            font[NameObject("/FirstChar")] = NumberObject(forsta)
            font[NameObject("/LastChar")] = NumberObject(sista)
            font[NameObject("/Widths")] = ArrayObject([NumberObject(b) for b in bredder])
        w.add_page(sida)
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


def _forskjutna_kolumner(sokvag, mal):
    import pypdf
    from pypdf.generic import (ArrayObject, ByteStringObject, ContentStream, FloatObject, NameObject,
                               NumberObject)
    from reportlab.pdfbase.pdfmetrics import stringWidth

    def tal(v):
        return FloatObject(round(v, 6))

    forsta, sista, bredder = _winansi_bredder()
    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        hojd = float(sida.mediabox.height)
        bitar, typsnitt, storlek, tm = [], None, None, None
        for operander, op in ContentStream(sida.get_contents(), None).operations:
            if op == b"Tf" and len(operander) == 2:
                typsnitt, storlek = operander[0], float(operander[1])
            elif op == b"Tm" and len(operander) == 6:
                tm = (float(operander[4]), float(operander[5]))
            elif op == b"Tj" and tm is not None:
                bitar.append((typsnitt, storlek, tm[0], tm[1], str(operander[0])))
        rader = {}
        for b in bitar:
            rader.setdefault((b[0], b[1], b[3]), []).append(b)
        ut = [([NumberObject(1), NumberObject(0), NumberObject(0), NumberObject(-1), NumberObject(0), tal(hojd)],
               b"cm")]
        for (typsnitt, grad, y), falt in rader.items():
            falt.sort(key=lambda b: b[2])
            grupper = [falt[:1], falt[1:]] if len(falt) > 1 else [falt]
            for grupp in grupper:
                x0, pos, matris = grupp[0][2], grupp[0][2], []
                for i, (_, _, x, _, t) in enumerate(grupp):
                    if i:
                        matris.append(NumberObject(-round((x - pos) / grad * 1000)))
                        pos += round((x - pos) / grad * 1000) / 1000 * grad
                    matris.append(ByteStringObject(t.encode("cp1252")))
                    pos += stringWidth(t, "Helvetica", grad)
                ut += [([], b"BT"), ([typsnitt, NumberObject(1)], b"Tf"),
                       ([tal(grad), NumberObject(0), NumberObject(0), tal(-grad), tal(x0), tal(hojd - y)], b"Tm"),
                       ([ArrayObject(matris)], b"TJ") if len(matris) > 1 else ([matris[0]], b"Tj"), ([], b"ET")]
        ny = ContentStream(None, None)
        ny.operations = ut
        sida[NameObject("/Contents")] = ny
        for ref in sida["/Resources"].get_object()["/Font"].get_object().values():
            font = ref.get_object()
            font[NameObject("/FirstChar")] = NumberObject(forsta)
            font[NameObject("/LastChar")] = NumberObject(sista)
            font[NameObject("/Widths")] = ArrayObject([NumberObject(b) for b in bredder])
        w.add_page(sida)
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal
