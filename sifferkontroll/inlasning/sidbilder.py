# Källa: granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/sidbilder.py (förenklad).
"""Tar ut sidbilderna ur de skannade sidorna i en pdf, så att de kan läsas av (se avlasning.py).

Varje sida sparas som gråskale-PNG, plus en övre och en nedre halva som överlappar, för inzoomad läsning. Den
största inbäddade bilden är sidbilden; en sida skannad i remsor sätts ihop. Sidans /Rotate tillämpas. Bara pypdf
och Pillow används.
"""
from pathlib import Path

MAXPX = 3600     # längsta sida i pixlar; A4 i 300 dpi är 3508
LAGDPI = 150     # under detta blir avläsningen osäkrare (en varning, inget stopp)
OVERLAPP = 0.04  # halvorna överlappar med 4 % av sidhöjden, så att ingen rad delas mitt itu


class SidbildFel(ValueError):
    pass


def _storsta_bild(sida):
    try:
        nycklar = list(sida.images.keys())
    except Exception as e:
        raise SidbildFel(f"bilderna på sidan kunde inte läsas ({type(e).__name__})") from e
    kandidater, fel = [], None
    for k in nycklar:
        try:
            kandidater.append(sida.images[k].image)
        except Exception as e:  # t.ex. JBIG2 eller JPEG 2000 utan avkodare
            fel = fel or e
    if not kandidater:
        raise SidbildFel("sidan har ingen bild som går att avkoda" + (f" ({type(fel).__name__})" if fel else ""))
    return max(kandidater, key=lambda im: im.size[0] * im.size[1])


def _remsor(sida, reader):
    """Sidbilden ihopsatt av flera bilder som tillsammans täcker sidan, eller None när en bild räcker."""
    from PIL import Image

    from . import sidklass

    inn = sidklass._innehall(sida, reader)
    box = sida.mediabox
    sidyta = abs(float(box.width) * float(box.height)) or 1.0
    bilder = [b for b in inn["bilder"] if b["ogenomskinlig"]]
    if len(bilder) < 2 or max(b["pt"][0] * b["pt"][1] for b in bilder) >= sidklass.BILDANDEL * sidyta:
        return None
    if sidklass._tackning(bilder, box) < sidklass.BILDANDEL:
        return None
    delar = [b for b in bilder if b["nyckel"]]
    if not delar:
        raise SidbildFel("bilderna på sidan kunde inte sättas ihop (de ligger i formulärobjekt)")
    x0, y0, bredd, hojd = float(box.left), float(box.bottom), abs(float(box.width)), abs(float(box.height))
    skala = min(max(b["px"][0] / b["pt"][0] for b in delar if b["pt"][0] > 0), MAXPX / max(bredd, hojd))
    duk = Image.new("L", (max(1, round(bredd * skala)), max(1, round(hojd * skala))), 255)
    for b in delar:
        m = b["matris"]
        if abs(m[1]) > 1e-6 or abs(m[2]) > 1e-6:
            raise SidbildFel("en del av sidbilden är vriden och kan inte sättas ihop")
        im = sida.images[b["nyckel"]].image.convert("L")
        if m[0] < 0:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if m[3] < 0:
            im = im.transpose(Image.FLIP_TOP_BOTTOM)
        rx0, ry0, rx1, ry1 = b["ruta"]
        im = im.resize((max(1, round((rx1 - rx0) * skala)), max(1, round((ry1 - ry0) * skala))), Image.LANCZOS)
        duk.paste(im, (round((rx0 - x0) * skala), round((y0 + hojd - ry1) * skala)))
    return duk


def ta_ut(pdf_path, sidor, utmapp):
    """Sparar sidbilderna för sidorna (1-baserade) i utmapp.

    Returnerar {"sidor": [{sida, bild, halvor, dpi}], "fel": [{sida, orsak}], "lag_upplosning": [sidor]}."""
    utmapp = Path(utmapp)
    utmapp.mkdir(parents=True, exist_ok=True)
    ut = {"sidor": [], "fel": [], "lag_upplosning": []}
    try:
        from PIL import Image
    except ImportError:
        ut["fel"] = [{"sida": s, "orsak": "Pillow (PIL) finns inte i miljön"} for s in sidor]
        return ut
    from . import pdftext

    try:
        reader = pdftext.las_pdf(pdf_path)
    except pdftext.PdfFel as e:
        ut["fel"] = [{"sida": s, "orsak": e.text} for s in sidor]
        return ut
    for nr in sidor:
        sida = reader.pages[nr - 1]
        try:
            bild = _remsor(sida, reader) or _storsta_bild(sida)
            bild = bild.convert("L")
            rot = int(sida.get("/Rotate", 0) or 0) % 360
            if rot:
                bild = bild.rotate(-rot, expand=True)  # /Rotate vrider medurs, PIL moturs
            if max(bild.size) > MAXPX:
                f = MAXPX / max(bild.size)
                bild = bild.resize((max(1, round(bild.size[0] * f)), max(1, round(bild.size[1] * f))), Image.LANCZOS)
            box = sida.mediabox
            bredd_pt = abs(float(box.height if rot in (90, 270) else box.width))
            dpi = round(bild.size[0] / (bredd_pt / 72)) if bredd_pt else None
            namn = f"sida{nr:02d}.png"
            bild.save(utmapp / namn)
            b, h = bild.size
            o = int(h * OVERLAPP)
            halvor = [f"sida{nr:02d}_ovre.png", f"sida{nr:02d}_nedre.png"]
            bild.crop((0, 0, b, h // 2 + o)).save(utmapp / halvor[0])
            bild.crop((0, h // 2 - o, b, h)).save(utmapp / halvor[1])
        except Exception as e:  # varje fel får sidnummer och orsak, aldrig en krasch
            orsak = str(e) if isinstance(e, SidbildFel) else f"bilden kunde inte sparas ({type(e).__name__})"
            ut["fel"].append({"sida": nr, "orsak": orsak})
            continue
        ut["sidor"].append({"sida": nr, "bild": namn, "halvor": halvor, "dpi": dpi})
        if dpi is not None and dpi < LAGDPI:
            ut["lag_upplosning"].append(nr)
    return ut
