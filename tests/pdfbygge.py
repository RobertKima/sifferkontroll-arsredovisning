"""Bygg en riktig pdf av en testårsredovisning i layoutläge, som ett bokslutsprogram gör.

Etiketter och rubriker sätts vänsterställda med proportionellt typsnitt (Helvetica). Belopp och kolumnrubriker
sätts högerställda vid sin kolumn. Då testas hela kedjan, från pdf:ens textlager till dokument/1, och inte bara
textfilerna. Kräver reportlab (bara för testerna).
"""
from sifferkontroll.konvertering.rader import tolka_rad

PUNKTER_PER_TECKEN = 4.1  # 140 tecken bred layouttext blir ungefär en A4-bredd
VANSTER = 40
RADHOJD = 11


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
