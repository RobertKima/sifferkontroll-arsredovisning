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

**Delar av posten.** En not vars beloppsrader alla säger att de är en del av posten ("varav ...", "... som avser
...", "förfaller senare än fem år", "skulder som ska betalas senare än fem år efter balansdagen") kan inte stämmas av
mot posten, men delen kan aldrig vara större än helheten. Det gäller också när noten har en egen summarad: den är
summan av delarna, inte av posten, och jämförs inte som lika (då kunde ett lika belopp bli grönt fast noten bara
visar en del). Är delen större (till beloppet) avviker den; annars ger prövningen inget resultat (beloppet förblir
grått, som andra belopp som ingen kontroll omfattar). Hänvisar en rubrik utan belopp till noten ("Långfristiga
skulder  5") är helheten summaraden för gruppen ("Summa långfristiga skulder"). Andra noter (beviljad
checkräkningskredit, ställda säkerheter, verkligt värde) kan vara större än posten och prövas inte så.

**Koncerninterna belopp.** En rad om koncernföretag ("Räntekostnader, koncernföretag") är en del av en post som
inte själv gäller koncernföretag ("Räntekostnader och liknande resultatposter"). En not med bara sådana rader prövas
som delar ovan: aldrig grön, avviker om den är större. Tar noten också med övriga räntor är den en specifikation och
jämförs som vanligt. Heter posten själv koncernföretag är noten en specifikation av den.

**Skulder som avser flera poster** prövas för sig, rad för rad mot balansräkningen och mot beloppet i notens text
(`flera_poster.py`), och aldrig som en summarad mot posten.
"""
import re

from ..belopp import formatera, normalisera_namn
from ..namn import jamforelsenamn
from . import flera_poster
from .gemensamt import cell, dokumentets_ar, jamfor_celler, kolumn_for_ar, post, ref

DELMANGD = re.compile(r"^varav\b|\bsom avser\b|\b(?:förfaller|ska betalas|skall betalas)\b.*\b(?:senare|efter|inom)\b"
                      r"|\bsenare än (?:fem|5) år\b")
# En rad om koncernföretag ("Räntekostnader, koncernföretag", "Koncerninterna räntekostnader") är en del av en post
# som inte själv gäller koncernföretag: lagen kräver bara att koncerndelen anges (issue #12).
KONCERN = re.compile(r"\bkoncern")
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


def _ar_del(text, posttext):
    """Säger raden i noten att den är en del av posten? DELMANGD, eller en rad om koncernföretag när posten själv
    inte gäller koncernföretag."""
    n = normalisera_namn(text)
    return bool(DELMANGD.search(n) or (KONCERN.search(n) and not KONCERN.search(normalisera_namn(posttext))))


def _bara_delar(tabeller, kandidater, posttext):
    """True när noten har summarader men alla andra beloppsrader är delar av posten (_ar_del)."""
    summor = {id(x[2]) for x in kandidater}
    ovriga = [r for _, t in tabeller for r in t["rader"] if r["typ"] == "belopp" and id(r) not in summor
              and r.get("summaord") != "stark" and jamforelsenamn(r["text"])]
    return bool(ovriga) and all(_ar_del(r["text"], posttext) for r in ovriga)


def _delar(tabeller, nr, artal, lage, a, t, r, ki):
    """Notens rader som är en del av posten (DELMANGD) mot posten i kolumnen ki: större till beloppet avviker,
    annars inget resultat. Notens summarader prövas inte: de är summan av delarna."""
    ut = []
    c = cell(r, ki)
    if c[0] != "varde":
        return ut
    helhet = abs(c[1])
    for na, nt, nrad in [(x, y, z) for x, y in tabeller for z in y["rader"] if z["typ"] == "belopp"]:
        if nrad.get("summaord") == "stark" or not _ar_del(nrad["text"], r["text"]):
            continue
        nk = kolumn_for_ar(nt, artal, lage)
        d = cell(nrad, nk) if nk is not None else ("tom",)
        if d[0] == "tom":
            continue
        p = post("S4", na, nt, nrad, nk, text=f"Not {nr}: {nrad['text']} är en del av {r['text']}",
                 mot=ref(a, t, r, ki), jamfort_med=r["text"])
        if d[0] == "osaker":
            ut.append(dict(p, status="kan_ej_kontrolleras", orsak="beloppet kunde inte läsas säkert"))
        elif abs(d[1]) > helhet:
            ut.append(dict(p, status="avviker", beraknat=None, differens=abs(d[1]) - helhet,
                           orsak=f"delen ({formatera(abs(d[1]))}) är större än hela posten {r['text']} "
                                 f"({formatera(helhet)}), vilket inte går"))
    return ut


def _helhet_for_rubrik(t, r):
    """Summaraden för en rubrik utan belopp ("Långfristiga skulder" -> "Summa långfristiga skulder")."""
    namn = jamforelsenamn(r["text"])
    efter = [x for x in t["rader"] if x["nr"] > r["nr"] and x["typ"] == "belopp"]
    return next((x for x in efter if jamforelsenamn(x["text"]) == f"summa {namn}"), None)


def _kontrollera_post(dokument, ar, fg, a, t, r, nr, noter, rubriker, flera=()):
    ut = []
    if nr in flera:
        return ut  # Skulder som avser flera poster: prövas av flera_poster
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
        if not kandidater or _bara_delar(noter.get(nr, []), kandidater, r["text"]):
            ut.extend(_delar(noter.get(nr, []), nr, artal, lage, a, t, r, ki))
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
    flera = {str(n["nr"]) for a in dokument["avsnitt"] if a["typ"] == "noter" for n in a.get("noter", [])
             if flera_poster.ar_flerpostnot(n["rubrik"])}
    flera |= {nr for nr, tabeller in noter.items() if any(flera_poster.ar_flerpostnot(t.get("rubrik"))
                                                          for _, t in tabeller)}
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] not in ("resultatrakning", "balansrakning"):
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                if not r.get("not"):
                    continue
                nummer = notnummer(r["not"])
                if not any(c["varde"] is not None for c in r.get("celler", [])):
                    helhet = _helhet_for_rubrik(t, r)  # rubrik med nothänvisning men utan belopp
                    if helhet is not None:
                        for nr in [x for x in nummer if x not in flera]:
                            for artal, lage in ((ar, 0), (fg, 1)):
                                ki = kolumn_for_ar(t, artal, lage)
                                if ki is not None:
                                    ut.extend(_delar(noter.get(nr, []), nr, artal, lage, a, t, helhet, ki))
                    continue
                if r["typ"] != "belopp":
                    continue
                if len(nummer) != 1:
                    resultat = []
                    for nr in nummer:
                        resultat.extend(_kontrollera_post(dokument, ar, fg, a, t, r, nr, noter, rubriker, flera))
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
                ut.extend(_kontrollera_post(dokument, ar, fg, a, t, r, nummer[0], noter, rubriker, flera))
    return ut + flera_poster.kontrollera(dokument, ar, fg, noter)
