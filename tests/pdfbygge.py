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
    (issue #16)."""
    import pypdf
    from pypdf.generic import ContentStream, FloatObject, NameObject

    r = pypdf.PdfReader(str(sokvag))
    w = pypdf.PdfWriter()
    for sida in r.pages:
        ops = ContentStream(sida.get_contents(), None).operations
        nya = []
        for operander, op in ops:
            if op == b"Tm" and len(operander) == 6:
                a, b, c, d, e, f = (float(v) for v in operander)
                nya.append(([FloatObject(a * k), FloatObject(b), FloatObject(c), FloatObject(d * k),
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


def bygg_pdf(text, sokvag, typsnitt="Helvetica", storlek=8.5):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    from varianter import _sidor

    c = canvas.Canvas(str(sokvag), pagesize=A4)
    bredd, hojd = A4
    for _, rader in _sidor(text):
        y = hojd - 50
        for rad in rader:
            if rad.strip():
                r = tolka_rad(1, 1, rad)
                for f in r.falt:
                    if f.typ in ("belopp", "not", "period") and f.start > 20:
                        c.setFont(typsnitt, storlek)
                        c.drawRightString(VANSTER + f.slut * PUNKTER_PER_TECKEN, y, f.text)
                    else:
                        c.setFont(typsnitt, storlek)
                        c.drawString(VANSTER + f.start * PUNKTER_PER_TECKEN, y, f.text)
            y -= RADHOJD
            if y < 40:
                break
        c.showPage()
    c.save()
    return sokvag
