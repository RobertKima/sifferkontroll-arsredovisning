# Idén från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/niva_a.py (noternas summor mot RR/BR
# och not_hanvisning). Koden är omskriven mot dokument/1: noten hittas på notnumret som står på raden, inte via mallen.
"""S4: noterna mot resultat- och balansräkningen.

En rad i resultat- eller balansräkningen som hänvisar till en not ("Inventarier ... 3") jämförs med notens summarad,
kolumn för kolumn. Summaraden väljs i den här ordningen:

1. Redovisat värde / Bokfört värde (också "Utgående redovisat värde").
2. Summa eller Totalt.
3. En enda rad som börjar med Utgående.

Står flera rader i samma grupp stämmer posten om någon av dem har beloppet; annars jämförs den sista Redovisat
värde- eller Summa-raden. Flera Utgående-rader utan Redovisat värde kan inte kontrolleras. En not utan summarad
(Medelantal anställda, en text) är ingen specifikation av beloppet och jämförs inte. En not som raden hänvisar till
men som inte finns kan inte kontrolleras, och det sägs.

I resultaträkningen stämmer också samma belopp med omvänt tecken: noter visar ofta kostnader utan minus.
"""
import re

from ..namn import jamforelsenamn
from .gemensamt import cell, dokumentets_ar, jamfor_celler, kolumn_for_ar, post

REDOVISAT = re.compile(r"^(?:summa )?(?:redovisat|bokfört) värde(?: vid (?:årets|räkenskapsårets|periodens) "
                       r"(?:slut|utgång))?$")


def notnummer(text):
    return re.findall(r"\d{1,3}", text or "")


def _noter(dokument):
    """{notnummer: [(avsnitt, tabell)]} och mängden notnummer som har en rubrik i dokumentet."""
    tabeller, rubriker = {}, set()
    for a in dokument["avsnitt"]:
        if a["typ"] != "noter":
            continue
        for n in a.get("noter", []):
            rubriker.add(str(n["nr"]))
        for t in a["tabeller"]:
            if t.get("not"):
                tabeller.setdefault(str(t["not"]), []).append((a, t))
                rubriker.add(str(t["not"]))
    return tabeller, rubriker


def _summarader(tabeller):
    """(grupp, [(avsnitt, tabell, rad)]) för notens summarader, enligt ordningen i modulens beskrivning."""
    alla = [(a, t, r) for a, t in tabeller for r in t["rader"] if r["typ"] == "belopp"]
    redovisat = [x for x in alla if REDOVISAT.match(jamforelsenamn(x[2]["text"]))]
    if redovisat:
        return "redovisat", redovisat
    summor = [x for x in alla if x[2].get("summaord") == "stark"]
    if summor:
        return "summa", summor
    utgaende = [x for x in alla if jamforelsenamn(x[2]["text"]).startswith("utgående")]
    if utgaende:
        return "utgaende", utgaende
    return None, []


def _kontrollera_post(dokument, ar, fg, a, t, r, nr, noter, rubriker):
    ut = []
    tecken_fritt = a["typ"] == "resultatrakning"
    for artal, lage in ((ar, 0), (fg, 1)):
        ki = kolumn_for_ar(t, artal, lage)
        if ki is None or cell(r, ki)[0] == "tom":
            continue
        text = f"{r['text']} mot not {nr}"
        if nr not in rubriker:
            ut.append(dict(post("S4", a, t, r, ki, text=text), status="kan_ej_kontrolleras",
                           orsak=f"raden hänvisar till not {nr}, men den noten finns inte i årsredovisningen"))
            continue
        grupp, kandidater = _summarader(noter.get(nr, []))
        if not kandidater:
            continue  # noten är ingen specifikation av beloppet
        jamforda = []
        for na, nt, nrad in kandidater:
            nk = kolumn_for_ar(nt, artal, lage)
            if nk is None:
                continue
            p = jamfor_celler("S4", na, nt, nrad, nk, a, t, r, ki, text=f"Not {nr}: {nrad['text']} mot {r['text']}",
                              tecken_fritt=tecken_fritt, vad="resultaträkningen" if tecken_fritt else "balansräkningen")
            if p:
                jamforda.append(p)
        if not jamforda:
            continue
        traff = [p for p in jamforda if p["status"] == "stammer"]
        if traff:
            ut.append(traff[-1])
        elif any(p["status"] == "kan_ej_kontrolleras" for p in jamforda):
            ut.append(next(p for p in jamforda if p["status"] == "kan_ej_kontrolleras"))
        elif len(jamforda) == 1 or grupp in ("redovisat", "summa"):
            ut.append(jamforda[-1])
        else:
            ut.append(dict(jamforda[-1], status="kan_ej_kontrolleras",
                           orsak=f"not {nr} har flera Utgående-rader och ingen Redovisat värde; det går inte att säga "
                                 "vilken som motsvarar posten"))
    return ut


def kontrollera(dokument):
    ar = dokumentets_ar(dokument)
    fg = ar - 1 if ar else None
    noter, rubriker = _noter(dokument)
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] not in ("resultatrakning", "balansrakning"):
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                if r["typ"] != "belopp" or not r.get("not"):
                    continue
                nummer = notnummer(r["not"])
                if len(nummer) != 1:
                    resultat = []
                    for nr in nummer:
                        resultat.extend(_kontrollera_post(dokument, ar, fg, a, t, r, nr, noter, rubriker))
                    # Raden hänvisar till flera noter: det räcker att en av dem har beloppet.
                    def postens_kolumn(p):
                        return p["mot"]["kolumn"] if "mot" in p else p["kolumn"]

                    stammer = [p for p in resultat if p["status"] == "stammer"]
                    for k in sorted({postens_kolumn(p) for p in resultat}):
                        s = [p for p in stammer if postens_kolumn(p) == k]
                        if s:
                            ut.append(s[0])
                        else:
                            ovriga = [p for p in resultat if postens_kolumn(p) == k]
                            ut.append(dict(ovriga[0], status="kan_ej_kontrolleras",
                                           orsak=f"raden hänvisar till noterna {', '.join(nummer)} och ingen av dem "
                                                 "har en summarad med beloppet"))
                    continue
                ut.extend(_kontrollera_post(dokument, ar, fg, a, t, r, nummer[0], noter, rubriker))
    return ut
