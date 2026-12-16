"""S4 för noten Skulder som avser flera poster.

Noten visar hur ett lån (eller en annan skuld) fördelas på raderna i balansräkningen, oftast en lång och en kort
del. Den speglar ofta raderna men behöver inte göra det: ett separat kort lån finns till exempel inte med i noten.
Därför blir noten aldrig grön för att den är lika med balansräkningen, och olika belopp är inget fel. Två saker
prövas:

1. Varje rad i noten paras med raden i balansräkningen som har samma namn (`namn.py`). Står namnet flera gånger i
   balansräkningen avgör rubriken ovanför raden i noten ("Långfristiga skulder"). En rad i noten som heter som en
   rubrik i balansräkningen paras med rubrikens summarad ("Summa långfristiga skulder"). Är notens belopp större än
   balansradens avviker det; annars ger prövningen inget resultat. Hittas ingen rad säkert kan raden inte
   kontrolleras, och det sägs.
2. Står ett totalbelopp i notens inledande text ("Bolagets banklån om 1 250 000 kr redovisas under följande poster
   i balansräkningen") ska summan av notens rader vara det beloppet, per år. Inledande text är notens text före dess
   tabell; text efter tabellen (säkerheter, villkor) läses inte (issue #71). Beloppet läses ut bara i säkra fall:
   meningen har ett enda belopp med enhet, eventuellt jämförelseårets inom parentes direkt efter ("om 1 250 000
   kronor (1 500 000 kronor)", "om 1 250 tkr (1 500)"), och säger att det är det som fördelas ("följande",
   "nedan", "fördelas", "totalt", "sammanlagt", "flera poster"). Beloppet före parentesen prövas mot årets kolumn
   och beloppet i parentesen mot jämförelseårets (issue #49). Parentesen är aldrig ett minustecken här. Texten får
   avrunda ("1,3 Mkr"), som i S9. Stämmer summan är notens rader avstämda mot texten.
   Har den inledande texten ett belopp som inte kan läsas ut säkert (utan enhet, flera belopp, en kreditram, ett
   beviljat belopp, en amortering, en ränta eller en säkerhet, en del av skulden ("av", "varav"), eller inget ord
   om att beloppet fördelas) kan summan inte kontrolleras mot texten, och skälet sägs, för årets kolumn (issue #71).
   Det blir aldrig en avvikelse. Text utan belopp, och en not utan inledande text, ger ingen jämförelse.

**Brutto och avdrag** (pilotfynd 2026-12-16). Noten kan visa skulden före ett avdrag och summan efter det, per block:
"Övriga skulder till kreditinstitut 399 750", "Förutbetalda låneomkostnader -492" och en namnlös summarad 399 258.
När blockets summarad är lika med summan av blockets rader är det summaraden som prövas mot balansraden (punkt 1),
en gång per block och år, och avdragsraden (bara belopp noll eller mindre) prövas inte för sig. Texten anger då
oftast bruttot (punkt 2): summan räknas utan raderna som dras av, och summan efter avdrag godtas också. Stämmer
summaraden inte med blockets rader prövas raderna som förut.

**Enheten** (issue #33). Noten kan stå i kronor utan egen enhetsrubrik fast årsredovisningen säger tusental. Notens
enhet bestäms som i S3 och S7 (`gemensamt.Enhet`), och raderna som är lika med sin rad i balansräkningen är det enda
underlaget för härledningen (aldrig texten, som noten sedan prövas mot). Går enheten inte att fastställa:

- är raden större än balansraden också läst i kr avviker den (den är för stor i varje enhet); är den större bara i
  dokumentets enhet kan den inte kontrolleras; annars ger prövningen inget resultat, som förut;
- kan summan inte prövas mot texten, och det sägs, utom när summan är fel i varje enhet noten kan stå i (kr, tkr,
  Mkr): då avviker den. Enheten som står i meningen ("kronor", "tkr") är en uppgift om meningens belopp, inte om
  tabellens; meningen står ofta i kronor och tabellen i tkr. Den görs därför aldrig till tabellens enhet, och
  enheten väljs aldrig så att summan stämmer med texten (issue #49).
"""
import re

from ..belopp import formatera, normalisera_namn
from ..namn import jamforelsenamn, samma_namn
from .gemensamt import FAKTOR, Enhet, cell, faktor, kolumn_for_ar, kolumnnamn, post, ref, storre_an
from .lopande_text import BELOPP, ENHETER, FJOL, VISAS, _tal

RUBRIK = re.compile(r"\bskulder som avser flera poster\b")
# Ord som säger att beloppet är det som fördelas på notens poster.
SIGNAL = re.compile(r"\b(?:följande|nedan|nedanstående|fördela\w*|fördelning\w*|uppdela\w*|delas upp|totalt|"
                    r"sammanlagt|totala|flera poster)\b")
# Ord som säger att beloppet är något annat än skulden som fördelas (issue #71): en ram, en del eller ett villkor.
BEGRANSNING = re.compile(r"\b(?:\w*kreditram\w*|ram|ramen|\w*limit\w*|bevilja\w*|outnyttja\w*|amortering\w*|"
                         r"amortera\w*|ränt\w*|säkerhet\w*|ställda|pant\w*|\w*inteckning\w*|per år|årlig\w*)\b")
DEL = re.compile(r"^\s*(?:av|därav|varav)\b|\b(?:varav|därav)\b")
# Ett belopp med tusentalsavgränsning men utan enhet ("om 1 250 redovisas"): kan inte läsas ut säkert.
UTAN_ENHET = re.compile(r"(?<![\d,])\d{1,3}(?: \d{3})+(?:,\d+)?(?![\d,])")


def ar_flerpostnot(rubrik):
    return bool(RUBRIK.search(normalisera_namn(rubrik or "")))


def _ar_summarad(r):
    return r.get("summaord") == "stark" or not jamforelsenamn(r["text"])


def _ar_rubrikrad(x):
    """En rubrikrad, också när notnumret står på den ("Långfristiga skulder  9") och raden därför läses som en
    beloppsrad utan belopp (issue #85)."""
    return x["typ"] == "rubrik" or (x["typ"] == "belopp" and x.get("not") and not x["celler"])


def _rubrik_ovanfor(t, r):
    """Närmaste rubrikrad (utan belopp) ovanför raden i samma tabell, eller None."""
    fore = [x for x in t["rader"] if x["nr"] < r["nr"] and _ar_rubrikrad(x)]
    return fore[-1] if fore else None


def _balansrader(dokument):
    return [(a, t, r) for a in dokument["avsnitt"] if a["typ"] == "balansrakning" for t in a["tabeller"]
            for r in t["rader"]]


def _samma_rubrik(t, r, rubrik):
    ovanfor = _rubrik_ovanfor(t, r)
    return ovanfor is not None and samma_namn(ovanfor["text"], rubrik["text"])


def _para(dokument, t, r):
    """((avsnitt, tabell, rad) i balansräkningen, rubriken ovanför den eller None) för notens rad, eller
    (None, skäl)."""
    br = _balansrader(dokument)
    lika = [x for x in br if x[2]["typ"] == "belopp" and samma_namn(x[2]["text"], r["text"])]
    rubrik = _rubrik_ovanfor(t, r)
    antal = len(lika)
    if antal > 1 and rubrik is not None:
        lika = [x for x in lika if _samma_rubrik(x[1], x[2], rubrik)]
        if not lika:  # raden finns flera gånger men ingen rubrik i balansräkningen passar (issue #85)
            return None, (f"{r['text']} står {antal} gånger i balansräkningen och rubriken {rubrik['text']} går "
                          "inte att para med någon av rubrikerna ovanför raderna där")
    if len(lika) == 1:
        rub = _rubrik_ovanfor(lika[0][1], lika[0][2])
        return lika[0], (rub["text"] if rub else None)
    if not lika:  # raden heter som en rubrik i balansräkningen: jämför med rubrikens summarad
        rubriker = [x for x in br if x[2]["typ"] == "rubrik" and samma_namn(x[2]["text"], r["text"])]
        if len(rubriker) == 1:
            a, bt, rub = rubriker[0]
            namn = jamforelsenamn(rub["text"])
            summa = [x for x in bt["rader"] if x["nr"] > rub["nr"] and x["typ"] == "belopp"
                     and jamforelsenamn(x["text"]) == f"summa {namn}"]
            if len(summa) == 1:
                return (a, bt, summa[0]), None
        return None, f"det finns ingen rad som heter {r['text']} i balansräkningen"
    return None, (f"{r['text']} står {len(lika)} gånger i balansräkningen och det går inte att säga vilken rad i "
                  "balansräkningen beloppet hör till")


def storre_an_posten(best, nt, d, bt, b, skal):
    """Del mot helhet (S4) när notens enhet bestäms med gemensamt.Enhet: (status, differens, orsakens tillägg,
    notens enhet) när delen d är större än helheten b, annars None. Går enheten inte att fastställa prövas delen i den enhet tabellen
    har fått (dokumentets) och i kr: större också i kr avviker (för stor i varje enhet), större bara i dokumentets
    enhet kan inte kontrolleras med skälet."""
    if best.enhet is not None:
        over = storre_an(d, best.enhet, b, bt.get("enhet"))
        return None if over is None else ("avviker", over, None, best.enhet)
    over = storre_an(d, nt.get("enhet"), b, bt.get("enhet"))
    if over is None:
        return None
    over_kr = storre_an(d, "kr", b, bt.get("enhet"))
    if over_kr is not None:
        return "avviker", over_kr, "också om noten står i kr", "kr"
    return ("kan_ej_kontrolleras", None,
            best.orsak(f"{skal}; läst i {nt.get('enhet') or 'kr'} vore noten större än posten, läst i kr inte"), None)


def belopp_med_enhet(v, enhet, annan):
    """"1 300 000 kr" när enheten skiljer sig från den andra sidans, annars bara beloppet."""
    return f"{formatera(abs(v))} {enhet}" if (enhet or "kr") != (annan or "kr") else formatera(abs(v))


def notens_del(avsnitt, nr):
    """Notens egen del av avsnittet Noter för gemensamt.Enhet: delens rubrik och notens text. En enhet som en annan
    not anger gäller inte den här."""
    return {"rubrik": avsnitt.get("rubrik"), "stycken": [{"text": t} for _, t in _notens_text(avsnitt, nr)]}


def _jamforelser(dokument, ar, fg, nt, rader):
    """[(rad, kolumn, balansrad, dess tabell, dess kolumn)] för notens rader och deras rader i balansräkningen."""
    ut = []
    for r in rader:
        par, _ = _para(dokument, nt, r)
        if par is None:
            continue
        for artal, lage in ((ar, 0), (fg, 1)):
            nk, bk = kolumn_for_ar(nt, artal, lage), kolumn_for_ar(par[1], artal, lage)
            if nk is not None and bk is not None:
                ut.append((r, nk, par[2], par[1], bk))
    return ut


def _block(nt, r):
    """(notens rader i samma block som r, blockets namnlösa summarad) när blocket slutar med en namnlös summarad,
    annars None. Ett block är beloppsraderna mellan en rubrik (eller en tidigare summarad) och summaraden."""
    rader = sorted(nt["rader"], key=lambda x: x["nr"])
    i = next(k for k, x in enumerate(rader) if x is r)
    start = i
    while start > 0 and rader[start - 1]["typ"] == "belopp" and not _ar_summarad(rader[start - 1]):
        start -= 1
    slut = i
    while slut + 1 < len(rader) and rader[slut + 1]["typ"] == "belopp" and not _ar_summarad(rader[slut + 1]):
        slut += 1
    if slut + 1 >= len(rader):
        return None
    s = rader[slut + 1]
    if s["typ"] != "belopp" or jamforelsenamn(s["text"]):
        return None
    return rader[start:slut + 1], s


def _delsumma(nt, r, nk):
    """(blockets rader, summaraden) när r står i ett block med flera rader och blockets namnlösa summarad är lika
    med summan av raderna i kolumnen nk, annars None. Det är noten som visar en skuld före och efter ett avdrag
    ("Övriga skulder till kreditinstitut 399 750", "Förutbetalda låneomkostnader -492", summarad 399 258): det är
    summaraden, inte bruttoraden, som är beloppet i balansräkningen."""
    block = _block(nt, r)
    if block is None or len(block[0]) < 2:
        return None
    rader, s = block
    celler = [cell(x, nk) for x in rader]
    sc = cell(s, nk)
    if sc[0] != "varde" or any(c[0] not in ("varde", "tom") for c in celler):
        return None
    if abs(sum(c[1] for c in celler if c[0] == "varde") - sc[1]) > 1e-6:
        return None
    return rader, s


def _ar_avdrag(r, nk):
    """En rad som dras av i sitt block (Förutbetalda låneomkostnader): beloppet i kolumnen är mindre än noll."""
    c = cell(r, nk)
    return c[0] == "varde" and c[1] < 0


def _ar_avdragsrad(r):
    """Raden har bara belopp som är noll eller mindre, och minst ett som är mindre än noll."""
    varden = [c[1] for c in (cell(r, x["kolumn"]) for x in r.get("celler", [])) if c[0] == "varde"]
    return bool(varden) and all(v <= 0 for v in varden) and any(v < 0 for v in varden)


def _mot_balansraden(dokument, ar, fg, nr, na, nt, r, best, gjorda=None):
    ut = []
    gjorda = set() if gjorda is None else gjorda
    par, rubrik = _para(dokument, nt, r)  # utan par är rubrik skälet
    for artal, lage in ((ar, 0), (fg, 1)):
        nk = kolumn_for_ar(nt, artal, lage)
        if nk is None or cell(r, nk)[0] == "tom":
            continue
        text = f"Not {nr}: {r['text']}"
        delsumma = _delsumma(nt, r, nk)
        if par is None:
            if delsumma is not None and _ar_avdragsrad(r):
                continue  # avdraget ingår i blockets summarad, som prövas mot balansräkningen
            ut.append(dict(post("S4", na, nt, r, nk, text=text), status="kan_ej_kontrolleras", orsak=rubrik))
            continue
        ba, bt, br = par
        bk = kolumn_for_ar(bt, artal, lage)
        b = cell(br, bk) if bk is not None else ("tom",)
        namn = f"{br['text']} under {rubrik}" if rubrik else br["text"]
        if delsumma is not None:
            s = delsumma[1]
            if (s["nr"], nk) in gjorda:
                continue
            gjorda.add((s["nr"], nk))
            d = cell(s, nk)
            p = post("S4", na, nt, s, nk, text=f"{text} efter avdrag (notens summarad) mot {namn} i balansräkningen",
                     mot=ref(ba, bt, br, bk), jamfort_med="balansräkningen")
        else:
            d = cell(r, nk)
            p = post("S4", na, nt, r, nk, text=f"{text} mot {namn} i balansräkningen", mot=ref(ba, bt, br, bk),
                     jamfort_med="balansräkningen")
        if b[0] == "tom":
            ut.append(dict(p, status="kan_ej_kontrolleras",
                           orsak=f"{namn} har inget belopp för året i balansräkningen"))
            continue
        if d[0] == "osaker" or b[0] == "osaker":
            ut.append(dict(p, status="kan_ej_kontrolleras", orsak="ett av beloppen kunde inte läsas säkert"))
            continue
        storre = storre_an_posten(best, nt, d[1], bt, b[1], "ingen av notens rader är lika med sin rad i "
                                                             "balansräkningen")
        if storre is None:
            continue
        status, over, tillagg, enhet = storre
        if status == "kan_ej_kontrolleras":
            ut.append(dict(p, status=status, orsak=tillagg))
            continue
        eb = bt.get("enhet") or "kr"
        ut.append(dict(p, status="avviker", beraknat=None, differens=over,
                       orsak=f"noten ({belopp_med_enhet(d[1], enhet, eb)}) är större än {namn} i balansräkningen "
                             f"({belopp_med_enhet(b[1], eb, enhet)}){', ' + tillagg if tillagg else ''}; noten kan "
                             "visa en del av raden men inte mer än den"))
    return ut


def _notens_textrader(avsnitt, nr):
    """Notens textrader från rubriken fram till nästa not: [(sida, radnr eller None, text)]."""
    rubriker = {n["rubrik"] for n in avsnitt.get("noter", [])}
    egen = next((n for n in avsnitt.get("noter", []) if str(n["nr"]) == str(nr)), None)
    if egen is None:
        return []
    rader, inne = [], False
    for s in avsnitt.get("text") or []:
        t = " ".join(str(s.get("text", "")).split())
        if inne and t in rubriker:
            break
        if inne and t:
            rader.append((s.get("sida"), s.get("radnr"), t))
        if t == egen["rubrik"]:
            inne = True
    return rader


def _notens_text(avsnitt, nr):
    """Notens textrader från rubriken fram till nästa not: [(sida, text)]."""
    return [(s, t) for s, _, t in _notens_textrader(avsnitt, nr)]


def _inledning(avsnitt, nr, tabeller):
    """Notens text före dess tabell: [(sida, text)] (issue #71). Text efter tabellen (säkerheter, villkor) är ingen
    inledning. Saknar texten eller tabellen radnummer läses all notens text."""
    rader = _notens_textrader(avsnitt, nr)
    lagen = [(r["sida"], r["radnr"]) for _, t in tabeller for r in t["rader"]
             if r.get("sida") is not None and r.get("radnr") is not None]
    if not lagen or any(rn is None or s is None for s, rn, _ in rader):
        return [(s, t) for s, _, t in rader]
    forsta = min(lagen)
    return [(s, t) for s, rn, t in rader if (s, rn) < forsta]


def _sida(rader, tal):
    return next((s for s, t in rader if tal in t), rader[0][0] if rader else None)


def _osakerhet(mening, belopp, ovriga, utan_enhet):
    """Skälet till att meningens belopp inte kan läsas ut säkert som notens totalbelopp, eller None."""
    sma = mening.lower()
    if utan_enhet:
        return "beloppet i texten står utan enhet (kr, tkr, Mkr)"
    if ovriga:
        return "texten har flera belopp, och det går inte att säga vilket som är notens summa"
    if BEGRANSNING.search(sma):
        return ("texten anger en kreditram, ett beviljat belopp, en amortering, en ränta eller en säkerhet, inte "
                "nödvändigtvis det som fördelas på posterna i noten")
    if DEL.search(sma):
        return "texten anger en del av skulden, inte det som fördelas på posterna i noten"
    if belopp[0].group("minus"):
        return "beloppet i texten har minustecken"
    if not SIGNAL.search(sma):
        return ('texten säger inte att beloppet är det som fördelas på posterna i noten ("följande poster", '
                '"totalt", "fördelas")')
    return None


def _totalbelopp(avsnitt, nr, tabeller=()):
    """Totalbeloppet i notens inledande text (issue #71). (sida, utdrag, årets träff, fjolårets träff eller None)
    när texten säkert anger det; {sida, utdrag, orsak} när texten har ett belopp som inte kan läsas ut säkert;
    None när texten inte har något belopp, eller noten ingen inledande text."""
    rader = _inledning(avsnitt, nr, tabeller)
    text = " ".join(t for _, t in rader)
    osaker = []
    for mening in re.split(r"(?<=[.!?])\s+(?=[A-ZÅÄÖ])", text):
        belopp = list(BELOPP.finditer(mening))
        fj = FJOL.match(mening, belopp[0].end()) if belopp else None
        tackt = [(x.start(), x.end()) for x in belopp] + ([(fj.start(), fj.end())] if fj else [])
        utan_enhet = [x for x in UTAN_ENHET.finditer(mening) if not any(a <= x.start() < b for a, b in tackt)]
        if not belopp and not utan_enhet:
            continue
        ovriga = [x for x in belopp[1:] if not (fj and x.start() < fj.end())]
        orsak = _osakerhet(mening, belopp, ovriga, utan_enhet)
        if orsak is None:
            slut = fj.end() if fj else belopp[0].end()
            return _sida(rader, belopp[0].group("tal")), mening[:slut].strip(), belopp[0], fj
        tal = belopp[0].group("tal") if belopp else utan_enhet[0].group(0)
        # en mening som säger "följande" eller "totalt" går före en som inte gör det
        osaker.append((not SIGNAL.search(mening.lower()), len(osaker),
                       {"sida": _sida(rader, tal), "utdrag": mening.strip(), "orsak": orsak}))
    return min(osaker)[2] if osaker else None


def _summa_mot_text(varde, dec, enhet_text, summa, enhet_not):
    """(stämmer, differens i kr, beräknat i textens enhet) för summan av notens rader läst i enhet_not mot textens
    belopp. Texten får avrunda, och står noten i tkr eller mkr läggs dess egen avrundning till."""
    f_text, f_not = faktor(enhet_text), faktor(enhet_not)
    summa_kr = summa * f_not
    tol = 0.5 * f_text * 10 ** -dec + (0.5 * f_not if f_not > 1 else 0)
    diff = varde * f_text - summa_kr
    i_enhet = summa_kr / f_text
    return abs(diff) <= tol + 1e-6, diff, round(i_enhet, dec) if dec else int(round(i_enhet))


def _mot_texten(a, nr, tabeller, ar, fg, enheter):
    total = _totalbelopp(a, nr, tabeller)
    if total is None:
        return []
    if isinstance(total, dict):
        return _osaker_text(a, nr, tabeller, ar, total)
    sida, utdrag, b, fj = total
    ut = []
    for artal, lage, m in ((ar, 0, b), (fg, 1, fj)):
        if m is None:
            continue
        for na, nt in tabeller:
            nk = kolumn_for_ar(nt, artal, lage)
            if nk is None:
                continue
            rader = [r for r in nt["rader"] if r["typ"] == "belopp" and not _ar_summarad(r)
                     and cell(r, nk)[0] != "tom"]
            if not rader:
                continue
            # Texten anger oftast skulden före avdrag (Förutbetalda låneomkostnader), som bruttoraderna visar.
            # Raderna som dras av i ett block med en summarad som stämmer räknas inte med i bruttot; summan efter
            # avdrag godtas också.
            brutto = [r for r in rader if not (_ar_avdrag(r, nk) and _delsumma(nt, r, nk) is not None)]
            summarader = [r for r in nt["rader"] if r["typ"] == "belopp" and r.get("summaord") == "stark"
                          and jamforelsenamn(r["text"]) in ("summa", "totalt", "")]
            egen = summarader[-1] if len(summarader) == 1 else None
            enhet = ENHETER[(m.group("enhet") or b.group("enhet")).lower()]
            res = {"kontroll": "S4", "avsnitt": a["id"], "avsnittstyp": a["typ"], "tabell": nt["id"],
                   "rad": egen["nr"] if egen else None, "sida": sida,
                   "text": f"Not {nr}: summan av noten mot beloppet i texten ({utdrag})", "kolumn": nk,
                   "kolumnnamn": kolumnnamn(nt, nk), "rader": [r["nr"] for r in rader],
                   "jamfort_med": "notens text"}
            celler = [cell(r, nk) for r in rader]
            varde, dec = _tal(m)
            angivet = varde if dec else int(varde)
            if any(c[0] != "varde" for c in celler):
                ut.append(dict(res, angivet=angivet, status="kan_ej_kontrolleras",
                               orsak="ett av notens belopp kunde inte läsas säkert"))
                continue
            best = enheter[nt["id"]]
            summa = abs(sum(c[1] for c in celler))
            if best.enhet is None:
                # Notens enhet går inte att fastställa. Meningens enhet gäller meningens belopp, inte tabellen, och
                # enheten väljs aldrig så att summan stämmer med texten som den sedan prövas mot (issue #49). Är
                # summan fel i varje enhet noten kan stå i avviker den ändå; annars kan den inte kontrolleras.
                stammer_i = [e for e in FAKTOR if _summa_mot_text(varde, dec, enhet, summa, e)[0]]
                if stammer_i:
                    ut.append(dict(res, angivet=angivet, status="kan_ej_kontrolleras", orsak=best.orsak(
                        "ingen av notens rader är lika med sin rad i balansräkningen; läst i "
                        f"{' eller '.join(VISAS[e] for e in stammer_i)} stämmer summan med texten, men enheten i "
                        "meningen gäller meningens belopp, inte notens tabell")))
                    break
                e = nt.get("enhet") or "kr"
                _, _, beraknat = _summa_mot_text(varde, dec, enhet, summa, e)
                res.update(angivet=angivet, beraknat=beraknat, status="avviker",
                           differens=round(angivet - beraknat, dec) if dec else angivet - beraknat,
                           orsak=f"texten anger {formatera(angivet, dec or None)} {VISAS[enhet]}, men notens rader "
                                 f"är tillsammans {formatera(summa)}, och det stämmer i ingen enhet som noten kan "
                                 "stå i (kr, tkr eller Mkr); notens enhet går inte att fastställa")
                ut.append(res)
                break
            nt = best.tabell(nt)
            ok, diff, beraknat = _summa_mot_text(varde, dec, enhet, summa, nt.get("enhet"))
            if len(brutto) < len(rader):
                summa_b = abs(sum(cell(r, nk)[1] for r in brutto))
                ok_b, diff_b, beraknat_b = _summa_mot_text(varde, dec, enhet, summa_b, nt.get("enhet"))
                if ok_b or not ok:
                    ok, diff, beraknat, summa = ok_b, diff_b, beraknat_b, summa_b
                    res["rader"] = [r["nr"] for r in brutto]
            res.update(angivet=angivet, beraknat=beraknat, status="stammer" if ok else "avviker",
                       differens=round(angivet - beraknat, dec) if dec else angivet - beraknat)
            if ok and diff:
                res["anmarkning"] = (f"texten avrundar till {formatera(angivet, dec or None)} {VISAS[enhet]}; "
                                     f"notens rader är tillsammans {formatera(summa)} "
                                     f"{nt.get('enhet') or 'kr'}")
            if not ok:
                res["orsak"] = (f"texten anger {formatera(angivet, dec or None)} {VISAS[enhet]}, men notens rader är "
                                f"tillsammans {formatera(beraknat, dec or None)} {VISAS[enhet]}")
            ut.append(res)
            break  # en tabell per år räcker
    return ut


def _osaker_text(a, nr, tabeller, ar, total):
    """Notens inledande text har ett belopp som inte kan läsas ut säkert: summan kan inte prövas mot texten, och
    det sägs, för årets kolumn i notens första tabell med rader (issue #71). Aldrig en avvikelse."""
    for _, nt in tabeller:
        nk = kolumn_for_ar(nt, ar, 0)
        if nk is None:
            continue
        rader = [r for r in _rader(nt) if cell(r, nk)[0] != "tom"]
        if not rader:
            continue
        return [{"kontroll": "S4", "avsnitt": a["id"], "avsnittstyp": a["typ"], "tabell": nt["id"], "rad": None,
                 "sida": total["sida"], "text": f"Not {nr}: summan av noten mot beloppet i texten ({total['utdrag']})",
                 "kolumn": nk, "kolumnnamn": kolumnnamn(nt, nk), "rader": [r["nr"] for r in rader],
                 "jamfort_med": "notens text", "status": "kan_ej_kontrolleras",
                 "orsak": f"beloppet i notens inledande text kan inte läsas ut säkert: {total['orsak']}"}]
    return []


def _flerpostnoter(dokument, noter):
    """[(avsnitt, notnummer, [(avsnitt, tabell)])] för noterna med rubriken Skulder som avser flera poster."""
    return [(a, str(n["nr"]), noter.get(str(n["nr"]), [])) for a in dokument["avsnitt"] if a["typ"] == "noter"
            for n in a.get("noter", []) if ar_flerpostnot(n["rubrik"])]


def _rader(nt):
    return [r for r in nt["rader"] if r["typ"] == "belopp" and not _ar_summarad(r)]


def _enhet(dokument, ar, fg, na, nr, nt):
    return Enhet(dokument, notens_del(na, nr), nt, _jamforelser(dokument, ar, fg, nt, _rader(nt)), f"not {nr}",
                 f"not {nr}:s text", "balansräkningen")


def enheter(dokument, ar, fg, noter):
    """{tabellens id: gemensamt.Enhet} för noterna Skulder som avser flera poster (också för S8 och rapporten)."""
    return {nt["id"]: _enhet(dokument, ar, fg, na, nr, nt) for _, nr, tabeller in _flerpostnoter(dokument, noter)
            for na, nt in tabeller}


def kontrollera(dokument, ar, fg, noter):
    """noter = {notnummer: [(avsnitt, tabell)]}. Prövar alla noter med rubriken Skulder som avser flera poster."""
    ut = []
    for a, nr, tabeller in _flerpostnoter(dokument, noter):
        enheter = {}
        for na, nt in tabeller:
            best = _enhet(dokument, ar, fg, na, nr, nt)
            enheter[nt["id"]] = best
            gjorda = set()
            for r in _rader(nt):
                ut.extend(_mot_balansraden(dokument, ar, fg, nr, na, nt, r, best, gjorda))
        ut.extend(_mot_texten(a, nr, tabeller, ar, fg, enheter))
    return ut
