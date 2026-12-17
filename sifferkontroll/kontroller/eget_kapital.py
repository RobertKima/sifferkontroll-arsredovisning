# Idén från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/niva_a.py (årets resultat RR = BR och
# förändringar i eget kapital mot BR). Koden är omskriven mot dokument/1: kolumnerna i eget kapital-tabellen paras med
# balansräkningens rader på namn, inte på mallens nycklar.
"""S3: årets resultat i resultaträkningen = balansräkningen = eget kapital-tabellen, och eget kapital-tabellen mot
balansräkningen.

1. Årets resultat i balansräkningen mot resultaträkningen, båda åren.
2. I tabellen Förändringar i eget kapital: raden Årets resultat (kolumnen Årets resultat och Totalt) mot
   resultaträkningen; Belopp vid årets utgång per kolumn mot balansräkningen; Belopp vid årets ingång mot
   balansräkningens jämförelsekolumn. Kolumnen Årets resultat på ingångs-, utgångs- och daterade rader jämförs
   också med resultaträkningen för det år raden avser, så att rapporten visar båda jämförelserna på cellen
   (issue #63). Punkt 1 gör samma avstämning mellan räkningarna, men syns inte på raden i tabellen.
3. Vågrätt: kolumnen Totalt är summan av de andra kolumnerna på varje rad. En rad utan Totalt (Balanseras i ny
   räkning) ska summera till noll.

En daterad rad ("Eget kapital 2025-12-31", "Eget kapital 2026-01-01") avser utgången av det år som datumet anger:
räkenskapsårets sista dag eller dagen efter. Den jämförs med balansräkningens kolumn för det året, så att en tabell
över två år prövas rad för rad (issue #40).

Kolumnerna i eget kapital-tabellen paras med balansräkningens rader på namn ("Balanserat" = "Balanserat resultat",
"Totalt" = "Summa eget kapital"). En kolumn som inte motsvarar en rad i balansräkningen kan inte kontrolleras.

**Enheten** (issue #26). Tabellen kan stå i kronor fast årsredovisningen säger att beloppen redovisas i tusentals
kronor. Tabellens enhet bestäms som i S7 (`gemensamt.Enhet`): enheten som står vid tabellen (`enhet_kalla` i
dokument/1), annars den som delens text anger, annars kr om hela årsredovisningen står i kr, annars den enda enhet där
raderna stämmer med balans- och resultaträkningen. Går enheten inte att fastställa kan raderna inte jämföras med
räkningarna, och det sägs; den vågräta summeringen prövas ändå.
"""
import re
from datetime import date, timedelta

from ..belopp import normalisera_namn
from ..namn import namnnyckel
from .gemensamt import (Enhet, arvd_enhet, cell, dokumentets_ar, faktor, hitta, jamfor_celler, kolumn_for_ar, post, rader_i,
                        ref, summatolerans)

ARETS_RESULTAT = r"^årets (?:resultat|vinst|förlust)$"
SUMMA_EK = r"^summa eget kapital$"
TOTALT = re.compile(r"^(?:totalt|summa|total|summaegetkapital|totaltegetkapital|egetkapitaltotalt)$")


def _ar_totalt(namn):
    """Kolumnen Totalt. Mellanslagen räknas inte, så att en rubrik som brutits mitt i ordet ("To" / "talt") känns
    igen, som radnamnen i namnnyckel."""
    return bool(TOTALT.match(normalisera_namn(namn or "").replace(" ", "")))
INGANG = re.compile(r"^(?:belopp vid (?:årets|räkenskapsårets|periodens) (?:ingång|början)|ingående (?:balans|eget kapital"
                    r"|belopp)|eget kapital vid (?:årets|räkenskapsårets) (?:ingång|början)|ingående)")
UTGANG = re.compile(r"^(?:belopp vid (?:årets|räkenskapsårets|periodens) (?:utgång|slut)|utgående (?:balans|eget kapital"
                    r"|belopp)|eget kapital vid (?:årets|räkenskapsårets) (?:utgång|slut)|utgående)")
# En rad som anger balansdagen i stället för ingång eller utgång ("Eget kapital 2025-12-31", "Ingående balans
# 2026-01-01", "Belopp per 2026-12-31"), efter normalisera_namn (bindestrecken i datumet blir mellanslag). Issue #40.
DATUMRAD = re.compile(r"^(?:eget kapital|belopp|balans|(?:ingående|utgående) (?:balans|eget kapital|belopp))"
                      r"(?: (?:per|den|vid))? ((?:19|20)\d\d) (\d\d) (\d\d)$")


def _arets_slut(dokument):
    """(månad, dag) då räkenskapsåret slutar: ur försättsbladet, annars ur balansräkningens datumrubriker när alla
    anger samma dag, annars 31 december."""
    rar = dokument.get("rakenskapsar") or {}
    if rar.get("slut"):
        return int(rar["slut"][5:7]), int(rar["slut"][8:10])
    dagar = {(int(m.group(1)), int(m.group(2))) for a in dokument["avsnitt"] if a["typ"] == "balansrakning"
             for t in a["tabeller"] for k in t["kolumner"]
             for m in [re.fullmatch(r"(?:19|20)\d\d-(\d\d)-(\d\d)", (k["namn"] or "").strip())] if m}
    return dagar.pop() if len(dagar) == 1 else (12, 31)


def balansar(dokument, text):
    """Året vars utgående eget kapital en daterad rad avser, som ("ar", 2025); ("okant", "2026-06-30") när datumet
    varken är räkenskapsårets sista dag eller dagen efter; None när raden inte är daterad. "Eget kapital
    2025-12-31" och "Eget kapital 2026-01-01" avser samma balans, fjolårets utgång = årets ingång."""
    m = DATUMRAD.match(normalisera_namn(text or ""))
    if not m:
        return None
    iso = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    try:
        d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return ("okant", iso)
    slut = _arets_slut(dokument)
    fore = d - timedelta(days=1)
    if (d.month, d.day) == slut:
        return ("ar", d.year)
    if (fore.month, fore.day) == slut:
        return ("ar", fore.year)
    return ("okant", iso)


def _varde(r, ki):
    c = cell(r, ki)
    return c[1] if c[0] == "varde" else None


def _arets_resultat(dokument, ar, fg):
    ut = []
    rr = hitta(dokument, "resultatrakning", ARETS_RESULTAT, sista=True)
    br = hitta(dokument, "balansrakning", ARETS_RESULTAT)
    if not rr or not br:
        return ut
    for artal, lage in ((ar, 0), (fg, 1)):
        k_br = kolumn_for_ar(br[1], artal, lage)
        k_rr = kolumn_for_ar(rr[1], artal, lage)
        if k_br is None or k_rr is None:
            continue
        p = jamfor_celler("S3", *br, k_br, *rr, k_rr, text="Årets resultat i balansräkningen mot resultaträkningen",
                          vad="resultaträkningen")
        if p:
            ut.append(arvd_enhet(dokument, p, (br[1], _varde(br[2], k_br), "balansräkningen", False),
                                 (rr[1], _varde(rr[2], k_rr), "resultaträkningen", False)))
    return ut


def _ek_rader_i_br(dokument):
    """Balansräkningens rader till och med Summa eget kapital."""
    summa = hitta(dokument, "balansrakning", SUMMA_EK)
    rader = rader_i(dokument, "balansrakning")
    if summa is None:
        return rader, None
    i = next(i for i, x in enumerate(rader) if x[2] is summa[2])
    return rader[:i + 1], summa


def _br_rad_for_kolumn(kolnamn, ek_rader, summa):
    """Balansräkningens rad som kolumnen i eget kapital-tabellen avser, eller None."""
    n = normalisera_namn(kolnamn or "")
    if not n:
        return None
    if _ar_totalt(n):
        return summa
    nyckel = namnnyckel(kolnamn)
    for kandidat in (nyckel, "summa" + nyckel):
        traff = [x for x in ek_rader if namnnyckel(x[2]["text"]) == kandidat]
        if len(traff) == 1:
            return traff[0]
    # Kolumnen Fritt (eller Bundet) eget kapital när balansräkningen har rubriken men summan under den står utan
    # namn (bara ett streck och beloppet): summaraden utan text närmast under rubriken, före nästa rubrik.
    for a, t in {id(x[1]): (x[0], x[1]) for x in ek_rader}.values():
        rader = t["rader"]
        rubrik = [i for i, r in enumerate(rader) if r["typ"] == "rubrik" and namnnyckel(r["text"]) == nyckel]
        if len(rubrik) != 1:
            continue
        for r in rader[rubrik[0] + 1:]:
            if r["typ"] == "rubrik" or (summa is not None and r is summa[2]):
                break
            if r["typ"] == "belopp" and not r["text"].strip() and r.get("summaord"):
                return (a, t, r)
    # Kolumnrubriken kan vara avkortad ("Balanserat" för "Balanserat resultat").
    traff = [x for x in ek_rader if normalisera_namn(x[2]["text"]).startswith(n + " ")
             and not normalisera_namn(x[2]["text"]).startswith("summa")]
    return traff[0] if len(traff) == 1 else None


def _vagratt(a, t, totalt_ki):
    """Totalt = summan av de andra kolumnerna, rad för rad."""
    ut = []
    tol = 0 if faktor(t.get("enhet")) == 1 else 1
    for r in t["rader"]:
        if r["typ"] != "belopp":
            continue
        delar = [c for c in r.get("celler", []) if c["kolumn"] != totalt_ki]
        if not delar:
            continue
        refs = [[t["id"], r["nr"], c["kolumn"]] for c in delar]
        tot = cell(r, totalt_ki)
        p = post("S3", a, t, r, totalt_ki, text=f"{r['text']}: Totalt = summan av kolumnerna", delar=refs)
        if tot[0] == "osaker" or any(c["osaker"] or c["varde"] is None for c in delar):
            ut.append(dict(p, status="kan_ej_kontrolleras", orsak="ett belopp på raden kunde inte läsas säkert"))
            continue
        summa = sum(c["varde"] for c in delar)
        angivet = tot[1] if tot[0] == "varde" else 0
        diff = angivet - summa
        p.update(angivet=angivet, beraknat=summa, differens=diff)
        if tot[0] == "tom":
            p["tom"] = True  # ingen Totalt-cell: raden ska summera till noll
        if abs(diff) <= summatolerans(tol, len(delar)):
            ut.append(dict(p, status="stammer", avrundning=bool(diff)))
        else:
            ut.append(dict(p, status="avviker"))
    return ut


def _utan_rubriker(a, t):
    """Kolumnrubrikerna gick inte att para säkert med beloppen: vilken kolumn som är Totalt är okänt, så den
    vågräta summeringen kan inte göras. Varje belopp får skälet i stället för att stå utan kontroll (issue #40)."""
    ut = []
    for r in t["rader"]:
        celler = r.get("celler", [])
        if r["typ"] != "belopp" or not celler:
            continue
        ki = celler[-1]["kolumn"]
        ut.append(dict(post("S3", a, t, r, ki, text=f"{r['text']}: Totalt = summan av kolumnerna"),
                       status="kan_ej_kontrolleras",
                       omfattar=[[t["id"], r["nr"], c["kolumn"]] for c in celler if c["kolumn"] != ki],
                       orsak="kolumnrubrikerna kunde inte paras säkert med beloppen, så det går inte att avgöra "
                             "vilken kolumn som är Totalt eller vad kolumnerna motsvarar i balansräkningen"))
    return ut


def _jamforelser(dokument, ar, fg, a, t, ek_rader, summa, rr):
    """(resultat, Totalt-kolumnen) för tabellen t: i tabellens ordning en kontroll som inte kunde göras, eller
    (rad, kolumn, (avsnitt, tabell, rad, kolumn) att jämföra med, vad)."""
    br_tabell = ek_rader[0][1] if ek_rader else None
    kolumner = t["kolumner"]
    totalt = [k["index"] for k in kolumner if _ar_totalt(k["namn"])]
    totalt_ki = totalt[0] if len(totalt) == 1 else None
    belopp = [r for r in t["rader"] if r["typ"] == "belopp"]
    datum = {r["nr"]: balansar(dokument, r["text"]) for r in belopp}
    # En daterad rad säger själv vilken balansdag den avser och jämförs med balansräkningens kolumn för det året;
    # bara de rader som inte är daterade paras som ingång och utgång efter ordningen.
    utg = [r for r in belopp if not datum[r["nr"]] and UTGANG.match(normalisera_namn(r["text"]))]
    ing = [r for r in belopp if not datum[r["nr"]] and INGANG.match(normalisera_namn(r["text"]))]
    res = [r for r in belopp if re.match(ARETS_RESULTAT, normalisera_namn(r["text"]))]
    # Rader som avser året och jämförelseåret. Visar tabellen två år avser den sista utgången året och den
    # näst sista jämförelseåret; ingången jämförs bara när tabellen har en ingång och en utgång.
    utgangar = list(zip(reversed(utg), ((ar, 0), (fg, 1))))
    ingangar = [(ing[0], (fg, 1))] if len(ing) == 1 and len(utg) == 1 else []
    resultat = list(zip(reversed(res), ((ar, 0), (fg, 1))))
    # Daterade rader för året och jämförelseåret. Äldre balanser (fjolårets ingång i en tabell över två år) finns
    # inte i balansräkningen.
    balanser = [(r, (datum[r["nr"]][1], ar - datum[r["nr"]][1])) for r in belopp
                if datum[r["nr"]] and datum[r["nr"]][0] == "ar" and ar is not None and ar - datum[r["nr"]][1] in (0, 1)]
    resultat_ut = []
    for r in belopp:
        if datum[r["nr"]] and datum[r["nr"]][0] == "okant":
            for c in r.get("celler", []):
                resultat_ut.append(dict(post("S3", a, t, r, c["kolumn"]), status="kan_ej_kontrolleras",
                                        orsak=f"datumet {datum[r['nr']][1]} i radnamnet är varken räkenskapsårets "
                                              "sista dag eller dagen efter, så raden kan inte paras med en kolumn i "
                                              "balansräkningen"))
    for k in kolumner:
        ki = k["index"]
        br = _br_rad_for_kolumn(k["namn"], ek_rader, summa)
        for r, (artal, lage) in utgangar + ingangar + balanser:
            if cell(r, ki)[0] == "tom":
                continue
            if not k["namn"]:
                resultat_ut.append(dict(post("S3", a, t, r, ki), status="kan_ej_kontrolleras",
                                        orsak=f"kolumn {ki + 1} har ingen rubrik som säkert hör till den"))
                continue
            if br is None or br_tabell is None:
                resultat_ut.append(dict(post("S3", a, t, r, ki), status="kan_ej_kontrolleras",
                                        orsak=f"kolumnen {k['namn']!r} motsvarar ingen rad i balansräkningen"))
                continue
            k_br = kolumn_for_ar(br[1], artal, lage)
            if k_br is not None:
                resultat_ut.append((r, ki, (*br, k_br), "balansräkningen"))
        if rr is None:
            continue
        arets_kolumn = bool(re.match(ARETS_RESULTAT, normalisera_namn(k["namn"] or "")))
        if arets_kolumn:
            # Kolumnen Årets resultat på ingångs-, utgångs- och daterade rader är det årets resultat som raden avser
            # (ingången = jämförelseårets resultat). Den jämförs med resultaträkningen också, inte bara med
            # balansräkningen, så att rapporten visar båda på cellen (issue #63).
            for r, (artal, lage) in utgangar + ingangar + balanser:
                k_rr = kolumn_for_ar(rr[1], artal, lage)
                if k_rr is not None and cell(r, ki)[0] != "tom":
                    resultat_ut.append((r, ki, (*rr, k_rr), "resultaträkningen"))
        if not (ki == totalt_ki or arets_kolumn):
            continue
        for r, (artal, lage) in resultat:
            k_rr = kolumn_for_ar(rr[1], artal, lage)
            if k_rr is not None:
                resultat_ut.append((r, ki, (*rr, k_rr), "resultaträkningen"))
    return resultat_ut, totalt_ki


def _enhet(dokument, a, t, resultat_ut):
    jamforelser = [x for x in resultat_ut if isinstance(x, tuple)]
    return Enhet(dokument, a, t, [(r, ki, m[2], m[1], m[3]) for r, ki, m, _ in jamforelser],
                 "eget kapital-tabellen", "delens text", "balans- och resultaträkningen")


def _tabeller(dokument):
    """[(avsnitt, tabell, resultat, Totalt-kolumnen, gemensamt.Enhet)] för eget kapital-tabellerna."""
    ar = dokumentets_ar(dokument)
    fg = ar - 1 if ar else None
    ek_rader, summa = _ek_rader_i_br(dokument)
    rr = hitta(dokument, "resultatrakning", ARETS_RESULTAT, sista=True)
    ut = []
    for a in [x for x in dokument["avsnitt"] if x["typ"] == "eget_kapital"]:
        for t in a["tabeller"]:
            resultat_ut, totalt_ki = _jamforelser(dokument, ar, fg, a, t, ek_rader, summa, rr)
            ut.append((a, t, resultat_ut, totalt_ki, _enhet(dokument, a, t, resultat_ut)))
    return ut


def enheter(dokument):
    """{tabellens id: gemensamt.Enhet} för eget kapital-tabellerna (också för S8 och rapporten)."""
    return {t["id"]: best for _, t, _, _, best in _tabeller(dokument)}


def _ek_tabell(dokument):
    ut = []
    for a, t, resultat_ut, totalt_ki, best in _tabeller(dokument):
        if totalt_ki is not None and len(t["kolumner"]) > 1:
            ut.extend(_vagratt(a, best.tabell(t), totalt_ki))
        elif len(t["kolumner"]) > 1 and not all(k["namn"] for k in t["kolumner"]):
            ut.extend(_utan_rubriker(a, t))
        for x in resultat_ut:
            if not isinstance(x, tuple):
                ut.append(x)
                continue
            r, ki, m, vad = x
            if best.enhet is None:
                if cell(r, ki)[0] != "tom" and cell(m[2], m[3])[0] != "tom":
                    ut.append(dict(post("S3", a, t, r, ki, mot=ref(*m), jamfort_med=vad),
                                   status="kan_ej_kontrolleras", orsak=best.orsak()))
                continue
            p = jamfor_celler("S3", a, best.tabell(t), r, ki, *m, vad=vad)
            if p:
                p = arvd_enhet(dokument, p, (best.tabell(t), _varde(r, ki), "eget kapital-tabellen", True),
                               (m[1], _varde(m[2], m[3]), vad, False))
                cm = cell(m[2], m[3])
                ut.append(best.anmarkning(p, cm[1] if cm[0] == "varde" else None, m[1].get("enhet") or "kr"))
    return ut


def kontrollera(dokument):
    ar = dokumentets_ar(dokument)
    fg = ar - 1 if ar else None
    return _arets_resultat(dokument, ar, fg) + _ek_tabell(dokument)
