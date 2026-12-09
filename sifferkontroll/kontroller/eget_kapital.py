# Idén från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/niva_a.py (årets resultat RR = BR och
# förändringar i eget kapital mot BR). Koden är omskriven mot dokument/1: kolumnerna i eget kapital-tabellen paras med
# balansräkningens rader på namn, inte på mallens nycklar.
"""S3: årets resultat i resultaträkningen = balansräkningen = eget kapital-tabellen, och eget kapital-tabellen mot
balansräkningen.

1. Årets resultat i balansräkningen mot resultaträkningen, båda åren.
2. I tabellen Förändringar i eget kapital: raden Årets resultat (kolumnen Årets resultat och Totalt) mot
   resultaträkningen; Belopp vid årets utgång per kolumn mot balansräkningen; Belopp vid årets ingång mot
   balansräkningens jämförelsekolumn.
3. Vågrätt: kolumnen Totalt är summan av de andra kolumnerna på varje rad. En rad utan Totalt (Balanseras i ny
   räkning) ska summera till noll.

Kolumnerna i eget kapital-tabellen paras med balansräkningens rader på namn ("Balanserat" = "Balanserat resultat",
"Totalt" = "Summa eget kapital"). En kolumn som inte motsvarar en rad i balansräkningen kan inte kontrolleras.

**Enheten** (issue #26). Tabellen kan stå i kronor fast årsredovisningen säger att beloppen redovisas i tusentals
kronor. Tabellens enhet bestäms som i S7 (`gemensamt.Enhet`): enheten som står vid tabellen (`enhet_kalla` i
dokument/1), annars den som delens text anger, annars kr om hela årsredovisningen står i kr, annars den enda enhet där
raderna stämmer med balans- och resultaträkningen. Går enheten inte att fastställa kan raderna inte jämföras med
räkningarna, och det sägs; den vågräta summeringen prövas ändå.
"""
import re

from ..belopp import normalisera_namn
from ..namn import namnnyckel
from .gemensamt import (Enhet, cell, dokumentets_ar, faktor, hitta, jamfor_celler, kolumn_for_ar, post, rader_i,
                        ref)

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
            ut.append(p)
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
        if abs(diff) <= tol * len(delar):
            ut.append(dict(p, status="stammer", avrundning=bool(diff)))
        else:
            ut.append(dict(p, status="avviker"))
    return ut


def _jamforelser(dokument, ar, fg, a, t, ek_rader, summa, rr):
    """(resultat, Totalt-kolumnen) för tabellen t: i tabellens ordning en kontroll som inte kunde göras, eller
    (rad, kolumn, (avsnitt, tabell, rad, kolumn) att jämföra med, vad)."""
    br_tabell = ek_rader[0][1] if ek_rader else None
    kolumner = t["kolumner"]
    totalt = [k["index"] for k in kolumner if _ar_totalt(k["namn"])]
    totalt_ki = totalt[0] if len(totalt) == 1 else None
    belopp = [r for r in t["rader"] if r["typ"] == "belopp"]
    utg = [r for r in belopp if UTGANG.match(normalisera_namn(r["text"]))]
    ing = [r for r in belopp if INGANG.match(normalisera_namn(r["text"]))]
    res = [r for r in belopp if re.match(ARETS_RESULTAT, normalisera_namn(r["text"]))]
    # Rader som avser året och jämförelseåret. Visar tabellen två år avser den sista utgången året och den
    # näst sista jämförelseåret; ingången jämförs bara när tabellen har en ingång och en utgång.
    utgangar = list(zip(reversed(utg), ((ar, 0), (fg, 1))))
    ingangar = [(ing[0], (fg, 1))] if len(ing) == 1 and len(utg) == 1 else []
    resultat = list(zip(reversed(res), ((ar, 0), (fg, 1))))
    resultat_ut = []
    for k in kolumner:
        ki = k["index"]
        br = _br_rad_for_kolumn(k["namn"], ek_rader, summa)
        for r, (artal, lage) in utgangar + ingangar:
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
        if not (ki == totalt_ki or re.match(ARETS_RESULTAT, normalisera_namn(k["namn"] or ""))):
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
                cm = cell(m[2], m[3])
                ut.append(best.anmarkning(p, cm[1] if cm[0] == "varde" else None, m[1].get("enhet") or "kr"))
    return ut


def kontrollera(dokument):
    ar = dokumentets_ar(dokument)
    fg = ar - 1 if ar else None
    return _arets_resultat(dokument, ar, fg) + _ek_tabell(dokument)
