# Källa: granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/sidklass.py. Ändrat: pdftext importeras ur paketet.
"""Klassa varje sida i en PDF som text, bild eller tom (skannade pdf:er, steg 3, 2026-11-19).

En sida är
- "text" när textlagret har minst TECKENGRANS tecken (blanksteg räknas inte). En signeringsstämpel räknas inte: inte
  samma stämpel på flera sidor (0.6.51), och på en sida som en bild täcker inte heller rader som bara är
  signeringsrader (issue #94),
- "bild" när den har färre tecken och inbäddade bilder som tillsammans täcker minst BILDANDEL av sidan (en skannad
  sida, även i remsor eller som inline-bild, 0.6.46), eller när den är en skanning med ett OCR-lager (0.6.46),
- "tom" annars (tom sida, eller bara en liten bild som en logotyp).

Hela pdf:en får inlasning
- "text" när ingen sida är en bildsida (allt läses som i dag),
- "bildavlasning" när ingen sida har text men minst en är en bildsida (skannad pdf),
- "blandad" när både text- och bildsidor finns.

Klassningen läser bara pdf:ens struktur med pypdf; inga bilder avkodas och inga nya bibliotek behövs.

Användning:
    python sidklass.py <in.pdf> [--text ar.txt] [--ut sidklassning.json]
Slutkod 3 (FRÅGA) med kod textlager när textlagret inte går att läsa och sidorna inte heller är skannade, och med
kod pdf-losenord, pdf-krypterad eller pdf-trasig när pdf:en inte går att öppna (0.6.46). Annars slutkod 0.
En skannad eller blandad pdf ger en OBS-rad: bildsidorna läses med bildavläsning (steg 8, 2026-11-19).
"""
import argparse
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

TECKENGRANS = 20   # färre tecken i textlagret: sidan har ingen läsbar text
BILDANDEL = 0.5    # bilder som tillsammans täcker minst halva sidan räknas som sidbild
RUTNAT = 60        # bildtäckningen räknas i ett rutnät med 60 x 60 rutor över sidan
TEXTOPS = (b"Tj", b"TJ", b"'", b'"')


def _mult(a, b):
    """Matrisprodukt för PDF:ens 3x3-matriser skrivna som [a b c d e f]."""
    return [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]]


def _ruta(m):
    """Rutan (x0, y0, x1, y1) som enhetskvadraten hamnar i med matrisen m."""
    horn = [(m[0] * u + m[2] * v + m[4], m[1] * u + m[3] * v + m[5]) for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
    xs, ys = [h[0] for h in horn], [h[1] for h in horn]
    return min(xs), min(ys), max(xs), max(ys)


def _innehall(sida, reader, ctm=None, djup=0, tr=0, ut=None, tolkade=None, strom=None):
    """Går igenom sidans innehåll (även formulär-XObject) en gång (0.6.46).

    Returnerar {"bilder": [...], "text": [...]}. Varje bild: {"px": (bredd, höjd), "pt": (bredd, höjd),
    "ruta": (x0, y0, x1, y1) i sidans punkter, "matris": CTM, "ogenomskinlig": bool, "nyckel": namnet i pypdf:s
    page.images (bara direkt på sidan, annars None), "ordning": n}. Varje textoperation: {"dold": Tr 3 eller 7
    (osynlig text, som ett OCR-lager), "ordning": n}. Inline-bilder (BI ... ID ... EI) kommer med; förut räknades
    bara bild-XObject.

    tolkade: strömmarna som pdftext.oppna() redan har tolkat ur samma fil, per objektnummer (issue #73). En ström som
    finns där tolkas inte en gång till. strom: formulärets referens i föräldern, för uppslaget."""
    from pypdf.generic import ContentStream

    from . import pdftext

    if ut is None:
        ut = {"bilder": [], "text": [], "ordning": 0, "inline": 0}
    res = sida.get("/Resources")
    res = res.get_object() if res is not None else {}
    xobj = res.get("/XObject")
    xobj = xobj.get_object() if xobj is not None else {}
    ref = sida.get("/Contents") if hasattr(sida, "get_contents") else strom
    k = pdftext.nyckel(ref) if tolkade and ref is not None else None
    if k is not None and k in tolkade:
        ops = tolkade[k]
    else:
        innehall = sida.get_contents() if hasattr(sida, "get_contents") else sida
        if innehall is None:
            return ut
        try:
            ops = ContentStream(innehall, reader).operations
        except Exception:  # trasig innehållsström: räkna inte innehållet hellre än att krascha
            return ut
    ctm, stack = ctm or [1, 0, 0, 1, 0, 0], []

    def bild(px, ogenomskinlig, nyckel):
        ut["ordning"] += 1
        ut["bilder"].append({"px": px, "pt": ((ctm[0] ** 2 + ctm[1] ** 2) ** 0.5, (ctm[2] ** 2 + ctm[3] ** 2) ** 0.5),
                             "ruta": _ruta(ctm), "matris": list(ctm), "ogenomskinlig": ogenomskinlig,
                             "nyckel": nyckel, "ordning": ut["ordning"]})
    for operander, op in ops:
        if op == b"q":
            stack.append((ctm, tr))
        elif op == b"Q":
            ctm, tr = stack.pop() if stack else (ctm, tr)
        elif op == b"cm" and len(operander) == 6:
            try:
                ctm = _mult([float(x) for x in operander], ctm)
            except (TypeError, ValueError):
                pass
        elif op == b"Tr" and operander:
            try:
                tr = int(operander[0])
            except (TypeError, ValueError):
                pass
        elif op in TEXTOPS:
            ut["ordning"] += 1
            ut["text"].append({"dold": tr in (3, 7), "ordning": ut["ordning"]})
        elif op == b"INLINE IMAGE" and isinstance(operander, dict):
            inst = operander.get("settings", {})
            try:
                px = (int(inst.get("/W", inst.get("/Width", 0)) or 0), int(inst.get("/H", inst.get("/Height", 0)) or 0))
            except (TypeError, ValueError):
                px = (0, 0)
            mask = bool(inst.get("/IM", inst.get("/ImageMask", False)))
            bild(px, not mask, f"~{ut['inline']}~" if not djup else None)
            ut["inline"] += 1
        elif op == b"Do" and operander:
            obj = xobj.get(operander[0]) if xobj else None
            if obj is None:
                continue
            obj = obj.get_object()
            typ = obj.get("/Subtype")
            if typ == "/Image":
                # En bild ritas i enhetskvadraten; CTM:s kolumner ger ritad bredd och höjd i punkter. En bild med
                # mjuk mask, mask eller bildmask kan vara genomskinlig (t.ex. en stämpel) och döljer inte texten.
                ogenomskinlig = not any(k in obj for k in ("/SMask", "/Mask")) and not obj.get("/ImageMask", False)
                bild((int(obj.get("/Width", 0)), int(obj.get("/Height", 0))), ogenomskinlig,
                     str(operander[0]) if not djup else None)
            elif typ == "/Form" and djup < 3:
                m = _mult([float(x) for x in obj.get("/Matrix", [1, 0, 0, 1, 0, 0])], ctm)
                _innehall(obj, reader, m, djup + 1, tr, ut, tolkade, xobj.raw_get(operander[0]))
    return ut


def _bilder(sida, reader, ctm=None, djup=0):
    """Ger (bredd_px, hojd_px, bredd_pt, hojd_pt) för varje bild som ritas på sidan (även i formulär-XObject och,
    från 0.6.46, inline-bilder)."""
    return [(b["px"][0], b["px"][1], b["pt"][0], b["pt"][1]) for b in _innehall(sida, reader, ctm, djup)["bilder"]]


def _tackning(bilder, box):
    """Andelen av sidan som bilderna täcker tillsammans (0.6.46): en skanning i remsor (flera bilder, var och en
    under halva sidan) räknas nu som en sidbild. Bara rutor i rutnätet som en bild täcker helt räknas."""
    x0, y0 = float(box.left), float(box.bottom)
    b, h = abs(float(box.width)) or 1.0, abs(float(box.height)) or 1.0
    rb, rh = b / RUTNAT, h / RUTNAT
    rutor = set()
    for bi in bilder:
        rx0, ry0, rx1, ry1 = bi["ruta"]
        for i in range(max(0, int((rx0 - x0) / rb)), min(RUTNAT, int((rx1 - x0) / rb) + 1)):
            for j in range(max(0, int((ry0 - y0) / rh)), min(RUTNAT, int((ry1 - y0) / rh) + 1)):
                if (rx0 - 0.5 <= x0 + i * rb and x0 + (i + 1) * rb <= rx1 + 0.5
                        and ry0 - 0.5 <= y0 + j * rh and y0 + (j + 1) * rh <= ry1 + 0.5):
                    rutor.add((i, j))
    return round(len(rutor) / RUTNAT ** 2, 3)


def _ocr_lager(inn, sidyta):
    """True när sidan är en skanning med ett OCR-lager (0.6.46): en ogenomskinlig bild täcker minst BILDANDEL av
    sidan och all text är dold, antingen osynlig (Tr 3, som Adobe Scan och ocrmypdf skriver) eller ritad före
    bilden så att bilden ligger över den (som "text under bilden")."""
    stora = [b for b in inn["bilder"] if b["ogenomskinlig"] and b["pt"][0] * b["pt"][1] >= BILDANDEL * sidyta]
    if not stora or not inn["text"]:
        return False
    forsta = min(b["ordning"] for b in stora)
    return all(t["dold"] or t["ordning"] < forsta for t in inn["text"])


TILLATNA = set(".,;:!?-–—()[]{}%/&+*=<>'\"”’“‘§|_#@€$£°")


def _textkvalitet(texter):
    """Orsak när textlagret inte går att läsa trots att det har tecken (0.6.46), annars None.

    - "skrap": mer än en femtedel av tecknen är varken bokstäver, siffror eller vanliga skiljetecken.
    - "aao": minst 800 tecken text utan ett enda å, ä eller ö. Så blir det när typsnitten saknar teckentabell
      (/ToUnicode): bokstäverna utanför grundalfabetet försvinner eller blir andra tecken."""
    alla = "".join("".join(t.split()) for t in texter)
    if len(alla) < 800:
        return None
    if sum(1 for c in alla if not (c.isalnum() or c in TILLATNA)) > 0.2 * len(alla):
        return "skrap"
    if not any(c in "åäöÅÄÖ" for c in alla):
        return "aao"
    return None


def sidtexter_fran_txt(text):
    """Texten per sida ur en ar.txt med "=== SIDA n ===" (samma text som extrahera_text.py gav)."""
    delar = re.split(r"^=== SIDA (\d+) ===$", text, flags=re.M)
    return {int(delar[i]): delar[i + 1] for i in range(1, len(delar) - 1, 2)}


def klassa(pdf_path, sidtexter=None, tolkade=None):
    """Klassar sidorna. sidtexter = {sidnr: text} från extrahera_text.py; saknas den läses texten med pypdf.
    En pdf som inte går att öppna ger pdftext.PdfFel (0.6.46). tolkade: strömmar som pdftext.oppna() redan har
    tolkat ur samma fil (reader.tolkade), så att de inte tolkas en gång till (issue #73)."""
    from . import pdftext

    reader = pdftext.las_pdf(pdf_path)
    sidor, texter = [], {}
    alla = [sidtexter.get(nr, "") if sidtexter is not None else (sida.extract_text() or "")
            for nr, sida in enumerate(reader.pages, start=1)]
    # 0.6.51: en signeringsstämpel på varje sida räknas inte som text. Scrive skriver "Transaktion … Signerat …"
    # ovanpå skannade sidor; sidorna blev textsidor och bildavlästes aldrig.
    stampel = pdftext.stamplar(alla)
    for nr, sida in enumerate(reader.pages, start=1):
        text = pdftext.utan_stamplar(alla[nr - 1], stampel)
        box = sida.mediabox
        sidyta = abs(float(box.width) * float(box.height)) or 1.0
        inn = _innehall(sida, reader, tolkade=tolkade)
        bilder = [(b["px"][0], b["px"][1], b["pt"][0], b["pt"][1]) for b in inn["bilder"]]
        storsta = max(bilder, key=lambda b: b[2] * b[3]) if bilder else None
        andel = round(min(storsta[2] * storsta[3] / sidyta, 1.0), 3) if storsta else 0.0
        delar = False
        if storsta and andel < BILDANDEL and len(bilder) > 1:
            tackt = _tackning([b for b in inn["bilder"] if b["ogenomskinlig"]], box)
            if tackt > andel:
                andel, delar = tackt, True
        if storsta and andel >= BILDANDEL:
            # Issue #94: en skannad sida vars textlager bara är en signeringsrad är en bild, också när raden skiljer
            # sig mellan sidorna (sidnummer eller id per sida) och stamplar() därför inte känner igen den.
            text = pdftext.utan_stampelrader(text)
        tecken = len("".join(text.split()))
        ocr = tecken >= TECKENGRANS and _ocr_lager(inn, sidyta)
        if ocr:
            typ = "bild"  # 0.6.46: OCR-lagret används inte; sidan läses med bildavläsning som en skanning
        elif tecken >= TECKENGRANS:
            typ = "text"
            texter[nr] = text
        elif storsta and andel >= BILDANDEL:
            typ = "bild"
        else:
            typ = "tom"
        rad = {"sida": nr, "typ": typ, "tecken": tecken, "bildandel": andel}
        if ocr:
            rad["ocr"] = True
        if storsta:
            # Upplösningen i punkter per tum, som stöd för sidbildsuttaget (steg 4).
            rad["bild"] = {"bredd": storsta[0], "hojd": storsta[1],
                           "dpi": round(storsta[0] / (storsta[2] / 72)) if storsta[2] else None}
            if delar:
                rad["bild"]["delar"] = len(bilder)  # sidbilder.py sätter ihop bilderna (remsor)
        sidor.append(rad)
    text_s = [s["sida"] for s in sidor if s["typ"] == "text"]
    bild_s = [s["sida"] for s in sidor if s["typ"] == "bild"]
    if bild_s and text_s:
        inlasning = "blandad"
    elif bild_s:
        inlasning = "bildavlasning"
    else:
        inlasning = "text"
    k = {"fil": Path(pdf_path).name, "antal_sidor": len(sidor), "inlasning": inlasning,
         "textsidor": text_s, "bildsidor": bild_s,
         "tomma_sidor": [s["sida"] for s in sidor if s["typ"] == "tom"],
         "teckengrans": TECKENGRANS, "bildandel": BILDANDEL, "sidor": sidor}
    ocr_s = [s["sida"] for s in sidor if s.get("ocr")]
    if ocr_s:
        k["ocr_sidor"] = ocr_s
    kvalitet = _textkvalitet(list(texter.values()))
    if kvalitet:
        # Dubbelkoll mot layouttexten, som las_arsredovisning läser: textutdraget (ar.txt) kan sakna å, ä och ö
        # fast layoutläget har dem (regressionskontrollen 2026-12-02, llPDFLib-filer). Bara när båda brister stoppas.
        try:
            lagad = pdftext.oppna(pdf_path)
            kvalitet = _textkvalitet([pdftext.layouttext(lagad.pages[nr - 1]) for nr in texter]) and kvalitet
        except Exception:
            pass
    if kvalitet:
        k["textlager"] = kvalitet
    elif sidor and not text_s and not bild_s:
        k["textlager"] = "saknas"  # varken text eller skannade bilder (t.ex. text som vektorgrafik)
    return k


def sidlista(nr):
    """[1, 2, 3, 5] -> "1–3, 5"."""
    delar, i = [], 0
    while i < len(nr):
        j = i
        while j + 1 < len(nr) and nr[j + 1] == nr[j] + 1:
            j += 1
        delar.append(str(nr[i]) if i == j else f"{nr[i]}–{nr[j]}")
        i = j + 1
    return ", ".join(delar)


def sammanfattning(k):
    """En rad för logg och utskrift."""
    t = f"{k['fil']}: {k['antal_sidor']} sidor, inläsning {k['inlasning']}"
    if k["bildsidor"]:
        t += f"; skannade sidor {sidlista(k['bildsidor'])}"
    if k.get("ocr_sidor"):
        t += f" (OCR-lager på {sidlista(k['ocr_sidor'])} används inte)"
    if k.get("textlager"):
        t += f"; textlagret går inte att läsa ({k['textlager']})"
    return t


TEXTLAGER = {
    "aao": "textlagret saknar bokstäverna å, ä och ö (typsnitten saknar teckentabell, så bokstäver utanför "
           "grundalfabetet går inte att läsa ut)",
    "skrap": "textlagret består till stor del av okända tecken (typsnitten saknar teckentabell)",
    "saknas": "sidorna har varken läsbar text eller skannade bilder (texten är troligen sparad som vektorgrafik, "
              "eller bilderna har ett format som inte känns igen)",
}


def bedom(k):
    """(fragetext, obs) för klassningen. Sedan steg 8 (2026-11-19) läses skannade sidor med bildavläsning
    (sidbilder.py och bildavlasning.py); obs säger vilka sidor som bildavläses. fragetext (0.6.46) när textlagret
    inte går att läsa och sidorna inte heller är skannade; koden står då i k["fragekod"] (textlager)."""
    fraga = obs = None
    if k.get("textlager"):
        k["fragekod"] = "textlager"
        fraga = (f"{k['fil']} går inte att läsa: {TEXTLAGER[k['textlager']]}. Verktyget kan inte göra om sådana "
                 "sidor till bilder. Be användaren om en ny pdf ur programmet där årsredovisningen gjordes, en "
                 "skannad version (skanna den, eller skriv ut den som bild till en ny pdf, t.ex. i Adobe Acrobat "
                 "Reader: Skriv ut, Avancerat, Skriv ut som bild; en sådan pdf läses med bildavläsning), ett "
                 "Excel-utkast, eller granska inte bolaget.")
        return fraga, obs
    ocr = (f" Sidorna {sidlista(k['ocr_sidor'])} har ett OCR-lager (text som skannern har tolkat); det används "
           "inte, eftersom det inte är kontrollerat." if k.get("ocr_sidor") else "")
    if k["inlasning"] == "bildavlasning":
        obs = (f"OBS: {k['fil']} är en skannad PDF ({len(k['bildsidor'])} av {k['antal_sidor']} sidor är sidbilder). "
               "Sidorna läses med bildavläsning (sidbilder.py och bildavlasning.py); säg det till användaren." + ocr)
    elif k["inlasning"] == "blandad":
        obs = (f"OBS: {k['fil']} har skannade sidor ({sidlista(k['bildsidor'])}). De läses med bildavläsning "
               "(sidbilder.py och bildavlasning.py), övriga sidor ur pdf:ens textlager; säg det till användaren."
               + ocr)
    return fraga, obs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--text", help="ar.txt från extrahera_text.py (samma sidtext som kedjan läser)")
    ap.add_argument("--ut", help="skriv klassningen som JSON hit")
    a = ap.parse_args()
    if Path(a.pdf).suffix.lower() != ".pdf":
        sys.exit(f"{Path(a.pdf).name}: bara .pdf kan klassas.")
    sidtexter = sidtexter_fran_txt(Path(a.text).read_text(encoding="utf-8")) if a.text else None
    from . import pdftext
    try:
        k = klassa(a.pdf, sidtexter)
    except pdftext.PdfFel as e:
        print(f"FRÅGA ({e.kod}): {e.text}")
        sys.exit(3)
    fraga, obs = bedom(k)
    if a.ut:
        Path(a.ut).write_text(json.dumps(k, ensure_ascii=False, indent=2), encoding="utf-8")
    print(sammanfattning(k))
    if obs:
        print(obs)
    if fraga:
        print(f"FRÅGA ({k.get('fragekod', 'avlasning')}): {fraga}")
        sys.exit(3)


if __name__ == "__main__":
    main()
