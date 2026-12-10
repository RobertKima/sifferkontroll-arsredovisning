"""Hjälp för testerna av skannade pdf:er: en pdf med bara sidbilder, och läsningar i avläsarens format.

Läsningarna görs ur facit-texten, inte ur bilden: testerna prövar jämförelsen och kedjan efter avläsningen, inte
hur väl Claude läser en bild.
"""
from PIL import Image, ImageDraw

from sifferkontroll.inlasning.las import SIDMARKERING
from sifferkontroll.konvertering import rader as rd


def sidor(text):
    """{sida: [rader]} ur layouttext med sidmarkeringar."""
    ut, nr = {}, 1
    for rad in text.splitlines():
        m = SIDMARKERING.match(rad)
        if m:
            nr = int(m.group(1))
            ut[nr] = []
            continue
        ut.setdefault(nr, []).append(rad.rstrip())
    return ut


def skannad_pdf(text, path, bara=None):
    """Pdf där sidorna (alla, eller sidorna i bara) är bilder av texten och resten saknas. Sidorna blir 150 dpi A4."""
    bilder = []
    for nr, rader in sidor(text).items():
        if bara is not None and nr not in bara:
            continue
        im = Image.new("L", (1240, 1754), 255)
        d = ImageDraw.Draw(im)
        for i, r in enumerate(rader):
            d.text((40, 40 + i * 18), r, fill=0)
        bilder.append(im)
    bilder[0].save(path, save_all=True, append_images=bilder[1:], resolution=150)
    return path


def till_lasning(rader):
    """En sidas layoutrader i avläsarens format: tabellrader och kolumnrubriker med | mellan fälten, tomma celler som
    tomma fält. Kolumnerna räknas ur beloppens högerkanter på sidan, som en avläsare ser dem."""
    tolkade = [rd.tolka_rad(1, i, r) for i, r in enumerate(rader, start=1)]

    def har_varden(t):
        return bool(t.falt) and (any(f.typ in ("belopp", "not") for f in t.falt[1:]) or rd.ar_kolumnhuvud(t))

    def varden(t):
        return t.falt if rd.ar_kolumnhuvud(t) and t.falt[0].typ != "text" else t.falt[1:]

    kanter = sorted({f.slut for t in tolkade if har_varden(t) for f in varden(t)})
    kolumner = []  # högerkanter grupperade, inom 3 tecken
    for k in kanter:
        if kolumner and k - kolumner[-1][-1] <= 3:
            kolumner[-1].append(k)
        else:
            kolumner.append([k])
    ut = []
    for r, t in zip(rader, tolkade):
        if not har_varden(t):
            ut.append(" ".join(r.split()))
            continue
        rest = varden(t)
        etikett = t.falt[0].text if rest is not t.falt else ""
        celler = [""] * len(kolumner)
        for f in rest:
            i = next(i for i, g in enumerate(kolumner) if g[0] - 3 <= f.slut <= g[-1] + 3)
            celler[i] = f.text
        forsta = next((i for i, c in enumerate(celler) if c), len(celler))
        ut.append(" | ".join([etikett] + celler[min(forsta, max(0, len(celler) - 2)):]))
    return ut


def lamna_in(mapp, lasningar, vag=("A", "B")):
    """Skriver och lämnar in läsningarna som en avläsare gör: läsning A av alla sidor, kör (ta_emot), läsning B, kör.
    lasningar: {sida: (text A, text B)}. vag: vilka läsningar som skrivs."""
    import json

    from sifferkontroll import avlasning

    upp = json.loads((mapp / "uppdrag.json").read_text(encoding="utf-8"))
    for x in vag:
        for nr, par in lasningar.items():
            (mapp / f"sida{nr:02d}_{x}.txt").write_text(par["AB".index(x)], encoding="utf-8")
        avlasning.ta_emot(upp, mapp)
