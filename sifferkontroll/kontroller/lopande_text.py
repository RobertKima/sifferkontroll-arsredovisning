# Idén från granskningsstod-arsredovisning 0.5.34 (belopp_i_text.py): belopp i förvaltningsberättelsens text mot
# resultat- och balansräkningen. Koden är ny: den läser bara meningar där texten själv säger vilken post beloppet
# gäller, och jämför med hänsyn till hur texten avrundar.
"""S9: belopp i förvaltningsberättelsens löptext mot resultat- och balansräkningen.

Förvaltningsberättelsen anger ofta nyckeltal i text: "Nettoomsättningen uppgick till 22,4 Mkr (20,9 Mkr)". S9
jämför sådana belopp med raden i resultat- eller balansräkningen, årets belopp med årets kolumn och beloppet inom
parentes med jämförelsekolumnen.

Bara säkra fall kontrolleras, så att kontrollen inte ger falska larm:
- Texten ska nämna posten (nettoomsättning, rörelseresultat, resultat efter finansiella poster, resultat före skatt,
  årets resultat, balansomslutning, eget kapital) och direkt därefter beloppet med enhet, förbundna med "uppgick
  till", "blev", "var", "om", ett kolon eller inget alls. "Ökade med 1,2 Mkr" är en förändring och jämförs inte.
- Ett ägande före posten ("dotterbolagets nettoomsättning", "koncernens") gör att meningen inte gäller bolagets egna
  räkningar; den jämförs inte. Noterna läses inte alls (där beskrivs ofta dotterföretag med samma ord).
- Texten avrundar: "22,4 Mkr" stämmer med allt från 22 350 000 till 22 449 999 kr. Står räkningarna i tkr läggs
  deras egen avrundning till.
- "Förlust" eller minustecken i texten jämförs med tecknet; annars jämförs beloppen utan tecken.

Resultaten gäller ingen cell i årets tabeller (beloppet står i texten), så de färgar inga belopp i rapporten.
"""
import re

from ..belopp import MINUS, formatera, normalisera_namn
from .gemensamt import cell, dokumentets_ar, faktor, hitta, kolumn_for_ar, ref

VISAS = {"kr": "kr", "tkr": "tkr", "mkr": "Mkr"}
POSTER = [  # (mönster i texten, del, raden i räkningen); längst först
    (r"resultat(?:et)? efter finansiella poster", "resultatrakning", r"^resultat efter finansiella poster$"),
    (r"resultat(?:et)? före skatt", "resultatrakning", r"^resultat före skatt$"),
    (r"rörelseresultat(?:et)?", "resultatrakning", r"^rörelseresultat$"),
    (r"nettoomsättning(?:en)?", "resultatrakning", r"^nettoomsättning$"),
    (r"årets resultat", "resultatrakning", r"^årets resultat$"),
    (r"balansomslutning(?:en)?", "balansrakning", r"^summa tillgångar$"),
    (r"(?:det )?egna kapitalet|eget kapital", "balansrakning", r"^summa eget kapital$"),
]
POST = re.compile(r"(?<![a-zåäö])(" + "|".join(m for m, _, _ in POSTER) + r")(?![a-zåäö])", re.I)
ENHET = r"miljoner kronor|tusen kronor|mkr|msek|mnkr|tkr|tsek|ksek|kkr|kronor|kr|sek"
ENHETER = {"miljoner kronor": "mkr", "mkr": "mkr", "msek": "mkr", "mnkr": "mkr", "tusen kronor": "tkr", "tkr": "tkr",
           "tsek": "tkr", "ksek": "tkr", "kkr": "tkr", "kronor": "kr", "kr": "kr", "sek": "kr"}
TAL = rf"(?P<minus>[{MINUS}])?\s?(?P<tal>\d{{1,3}}(?: \d{{3}})+(?:,\d+)?|\d+(?:,\d+)?)"
BELOPP = re.compile(rf"{TAL}\s*(?P<enhet>{ENHET})(?![a-zåäö])", re.I)
FJOL = re.compile(rf"\s*\(\s*(?:föregående år|fg år|fjolåret|\d{{4}}(?:/\d{{2,4}})?)?:?\s*{TAL}\s*(?P<enhet>{ENHET})?"
                  r"(?![a-zåäö])\s*\)", re.I)

_VERB = r"(?:uppgick|uppgår|har uppgått|blev|var|landade|hamnade|ökade|minskade|steg|sjönk)"
_UNDER = r"(?: under (?:året|räkenskapsåret|perioden))?"
_RESULTAT = r"(?:vinst|förlust|överskott|underskott|positivt resultat|negativt resultat)"
MELLAN = re.compile(
    r"(?:för (?:året|räkenskapsåret|perioden) )?(?:"
    rf"{_VERB}{_UNDER} (?:till|på)"                                              # uppgick till, ökade till
    rf"|(?:uppgick|uppgår|har uppgått|blev|var){_UNDER}"                         # var 869 tkr
    rf"|(?:{_VERB}{_UNDER} (?:till )?)?(?:en |ett )?{_RESULTAT}(?: (?:om|på|med))?"  # blev en förlust om
    r"|om|på|:|)$")
NEGATIV = re.compile(r"\b(?:förlust|underskott|negativt)\b")
POSITIV = re.compile(r"\b(?:vinst|överskott|positivt)\b")
AGARE = re.compile(r"^(?:dotter\w*|koncern\w*|intresse\w*|moder\w*|ägar\w*|segment\w*)s$|^\w+ens$")
EJ_EK = re.compile(r"(?:bundet|fritt|justerat|summa|och|mot)\s+$")


def _text(avsnitt):
    """Avsnittets löptext som en sträng och en lista (startindex, sida) för att hitta sidan för en träff."""
    delar, sidor, pos = [], [], 0
    for s in avsnitt.get("text") or avsnitt.get("stycken", []):
        t = " ".join(str(s.get("text", "")).split())
        if not t:
            continue
        if delar and delar[-1].endswith("-") and t[:1].islower():
            delar[-1] = delar[-1][:-1]  # avstavat ord över radbrytning
            pos -= 1
        else:
            t = (" " if delar else "") + t
        sidor.append((pos, s.get("sida")))
        delar.append(t)
        pos += len(t)
    return "".join(delar), sidor


def _sida(sidor, i):
    return next((s for p, s in reversed(sidor) if p <= i), None)


def _tal(m):
    t = m.group("tal").replace(" ", "")
    decimaler = len(t.split(",")[1]) if "," in t else 0
    return float(t.replace(",", ".")), decimaler


def _jamfor(a, sida, utdrag, post, ki, lage, varde, decimaler, enhet, tecken):
    _, t, r = post
    c = cell(r, ki)
    if c[0] != "varde":
        return None
    f_text, f_rr = faktor(enhet), faktor(t.get("enhet"))
    text_kr, rr_kr = varde * f_text, c[1] * f_rr
    if tecken is None:
        text_kr, rr_kr = abs(text_kr), abs(rr_kr)
    elif tecken < 0:
        text_kr = -abs(text_kr)
    tol = 0.5 * f_text * 10 ** -decimaler + (0.5 * f_rr if f_rr > 1 else 0)
    diff = text_kr - rr_kr
    ok = abs(diff) <= tol + 1e-6
    i_enhet = rr_kr / f_text
    beraknat = round(i_enhet, decimaler) if decimaler else int(round(i_enhet))
    angivet = text_kr / f_text if decimaler else int(round(text_kr / f_text))
    res = {"kontroll": "S9", "avsnitt": a["id"], "avsnittstyp": a["typ"], "tabell": None, "rad": None, "sida": sida,
           "text": f"Förvaltningsberättelsen: {utdrag}", "kolumn": None,
           "kolumnnamn": f"{'i år' if lage == 0 else 'fjolåret'}, {VISAS[enhet]}", "angivet": angivet,
           "status": "stammer" if ok else "avviker", "beraknat": beraknat,
           "differens": round(angivet - beraknat, decimaler) if decimaler else angivet - beraknat,
           "mot": ref(*post, ki), "jamfort_med": "resultaträkningen" if post[0]["typ"] == "resultatrakning"
           else "balansräkningen"}
    if ok and diff:
        res["anmarkning"] = (f"texten avrundar till {formatera(angivet, decimaler or None)} {VISAS[enhet]}; "
                             f"{r['text']} är {formatera(c[1])} {t.get('enhet') or 'kr'}")
    return res


def kontrollera(dokument):
    ar = dokumentets_ar(dokument)
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] != "forvaltningsberattelse":
            continue
        text, sidor = _text(a)
        for m in POST.finditer(text):
            fore = text[max(0, m.start() - 40):m.start()]
            ord_fore = fore.split()[-1:] if fore.strip() else []
            if ord_fore and AGARE.match(normalisera_namn(ord_fore[0]).replace(" ", "")):
                continue  # dotterbolagets, koncernens: inte bolagets egna räkningar
            ordning = next(i for i, (mo, _, _) in enumerate(POSTER) if re.fullmatch(mo, m.group(1), re.I))
            _, typ, rad = POSTER[ordning]
            if typ == "balansrakning" and rad == r"^summa eget kapital$" and (
                    EJ_EK.search(fore.lower()) or re.match(r"\s*och skulder", text[m.end():], re.I)):
                continue  # bundet eget kapital, eget kapital och skulder
            b = BELOPP.search(text, m.end(), m.end() + 80)
            if not b:
                continue
            mellan = " ".join(text[m.end():b.start()].lower().split())
            if any(ch.isdigit() for ch in mellan) or not MELLAN.fullmatch(mellan):
                continue
            post = hitta(dokument, typ, rad)
            if post is None:
                continue
            tecken = -1 if (b.group("minus") or NEGATIV.search(mellan)) else 1 if POSITIV.search(mellan) else None
            enhet = ENHETER[b.group("enhet").lower()]
            sida = _sida(sidor, m.start())
            slut = b.end()
            fj = FJOL.match(text, b.end())
            if fj:
                slut = fj.end()
            utdrag = text[m.start():slut]
            varde, dec = _tal(b)
            ki = kolumn_for_ar(post[1], ar, 0)
            if ki is not None:
                r = _jamfor(a, sida, utdrag, post, ki, 0, varde, dec, enhet, tecken)
                if r:
                    ut.append(r)
            if fj:
                kf = kolumn_for_ar(post[1], ar - 1 if ar else None, 1)
                f_enhet = ENHETER[fj.group("enhet").lower()] if fj.group("enhet") else enhet
                f_tecken = -1 if fj.group("minus") else tecken
                fv, fdec = _tal(fj)
                if kf is not None:
                    r = _jamfor(a, sida, utdrag + " (fjolåret)", post, kf, 1, fv, fdec, f_enhet, f_tecken)
                    if r:
                        ut.append(r)
    return ut
