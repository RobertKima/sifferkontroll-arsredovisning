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
