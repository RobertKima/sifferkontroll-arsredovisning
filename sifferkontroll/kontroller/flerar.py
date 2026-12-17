# Idén och de vanliga benämningarna från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/
# jamforelse.py (FLERAR_POSTER) och niva_a.py (soliditet, flr_namn, jamfor_belopp). Ändrat: raderna paras med
# resultat- och balansräkningens egna rader på namn, inte med mallens nycklar; soliditetens andel av obeskattade
# reserver läses ur årsredovisningens egen definition i stället för byråns nyckeltalsfil.
"""S6: flerårsöversikten mot resultat- och balansräkningen.

Årets och jämförelseårets kolumn i översikten jämförs med räkningarna. Raderna paras på namn med några vanliga
benämningar (Balansomslutning = Summa tillgångar, Eget kapital = Summa eget kapital, Res. efter fin. poster =
Resultat efter finansiella poster). Översikten är ofta i tkr och räkningarna i kr; då räknas kronbeloppet om och en
tkr godtas.

Soliditeten räknas om: (eget kapital + andel av obeskattade reserver) / summa tillgångar. Andelen läses ur
årsredovisningens egen definition ("eget kapital och 79,4 % av obeskattade reserver"; "justerat eget kapital" är
eget kapital och obeskattade reserver efter skatt). Saknas definitionen (K2 kräver ingen) räknas soliditeten med den
vanliga definitionen (eget kapital och obeskattade reserver efter uppskjuten skatt, med årets skattesats i
kolumnen: 20,6 % från 2021, 21,4 % 2019 till 2020, 22 % 2013 till 2018) och med enbart eget kapital. Stämmer någon
blir soliditeten avprickad med en anmärkning om vilken; annars avviker den, och texten visar vad varje definition
gav. Är skattesatsen för året okänd och ingen definition stämmer kan soliditeten inte kontrolleras.

Äldre år i översikten finns inte i räkningarna. De stäms av mot fjolårets årsredovisning (S8).

**Enheten** (issue #33). Översikten kan stå i kronor utan egen enhetsrubrik fast årsredovisningen säger att
beloppen redovisas i tusentals kronor. Översiktens enhet bestäms då som i S3 och S7 (`gemensamt.Enhet`): enheten som
står vid tabellen, annars den som översiktens text anger, annars kr om hela årsredovisningen står i kr, annars den
enda enhet där raderna stämmer med räkningarna. Går enheten inte att fastställa kan raderna inte jämföras med
räkningarna, och det sägs. Soliditeten är en procentsats och berörs inte.
"""
import re

from ..belopp import formatera, normalisera_namn
from ..namn import jamforelsenamn
from .gemensamt import (Enhet, cell, dokumentets_ar, hitta, hitta_namn, jamfor, jamfor_celler, kolumn_for_ar, post,
                        ref)

# Vanliga benämningar i flerårsöversikten -> (del, mönster för raden i räkningen).
BENAMNINGAR = [
    (r"^(?:balansomslutning|summa tillgångar|totala tillgångar|tillgångar)$", "balansrakning", r"^summa tillgångar$"),
    (r"^(?:eget kapital|summa eget kapital)$", "balansrakning", r"^summa eget kapital$"),
    (r"^(?:rörelsens intäkter|rörelseintäkter|summa rörelseintäkter|intäkter)$", "resultatrakning",
     r"^summa rörelseintäkter"),
    (r"^årets resultat$", "resultatrakning", r"^årets resultat$"),
]
SOLIDITET = re.compile(r"^soliditet")
VANLIG_ANDEL = 0.794  # 1 - bolagsskatten 20,6 %: obeskattade reserver efter skatt
# Bolagsskattesatsen per räkenskapsår (obeskattade reserver räknas efter uppskjuten skatt): 20,6 % från 2021,
# 21,4 % 2019 till 2020, 22 % 2013 till 2018. Före 2013 och när året saknas anges ingen sats.
SKATTESATSER = [(2021, 0.206), (2019, 0.214), (2013, 0.22)]
ANDEL = re.compile(r"(\d{1,3}(?:[,.]\d+)?)\s*%\s*(?:av\s+)?(?:de\s+)?obeskattade reserver", re.I)


def _rakningens_rad(dokument, namn):
    """(avsnitt, tabell, rad) i resultat- eller balansräkningen som flerårsraden avser, eller None."""
    n = jamforelsenamn(namn)
    for monster, typ, mal in BENAMNINGAR:
        if re.match(monster, n):
            sista = typ == "resultatrakning" and mal.startswith("^årets")
            return hitta(dokument, typ, mal, sista=sista)
    for typ in ("resultatrakning", "balansrakning"):
        x = hitta_namn(dokument, typ, namn)
        if x:
            return x
    return None


def _flerars_kolumner(tabell, ar):
    """[(kolumnindex, år, läge)] för årets och jämförelseårets kolumn i översikten."""
    ut = []
    for artal, lage in ((ar, 0), (ar - 1 if ar else None, 1)):
        ki = kolumn_for_ar(tabell, artal, lage)
        if ki is not None:
            ut.append((ki, artal, lage))
    return ut


def _andel_obeskattade(dokument):
    """Andelen av obeskattade reserver som räknas som eget kapital enligt årsredovisningens definition, 0 när
    definitionen bara nämner eget kapital, None när ingen definition finns."""
    texter = [s["text"] for a in dokument["avsnitt"] if a["typ"] in ("flerarsoversikt", "forvaltningsberattelse",
                                                                       "noter") for s in a.get("stycken", [])]
    text = " ".join(texter)
    m = ANDEL.search(text)
    if m:
        return float(m.group(1).replace(",", ".")) / 100
    n = normalisera_namn(text)
    if "justerat eget kapital" in n:
        return VANLIG_ANDEL
    if "soliditet" in n and "eget kapital" in n and "obeskattade" not in n and re.search(
            r"balansomslutning|totala tillgångar|summa tillgångar", n):
        return 0.0
    return None


def _skattesats(artal):
    """Bolagsskattesatsen för året, eller None när den inte är känd."""
    if not artal:
        return None
    return next((sats for fran, sats in SKATTESATSER if artal >= fran), None)


def _soliditet(dokument, a, t, r, ki, artal, lage):
    c = cell(r, ki)
    if c[0] != "varde":
        return None if c[0] == "tom" else dict(post("S6", a, t, r, ki), status="kan_ej_kontrolleras",
                                                orsak="beloppet kunde inte läsas säkert")
    ek = hitta(dokument, "balansrakning", r"^summa eget kapital$")
    bo = hitta(dokument, "balansrakning", r"^summa tillgångar$")
    obr = hitta(dokument, "balansrakning", r"^summa obeskattade reserver$") or _ensam_obeskattad_rad(dokument)
    p = post("S6", a, t, r, ki, text=f"{r['text']} räknad ur balansräkningen")
    if not ek or not bo:
        return dict(p, status="kan_ej_kontrolleras", orsak="summa eget kapital eller summa tillgångar saknas")
    k_ek, k_bo = kolumn_for_ar(ek[1], artal, lage), kolumn_for_ar(bo[1], artal, lage)
    v_ek, v_bo = cell(ek[2], k_ek) if k_ek is not None else ("tom",), cell(bo[2], k_bo) if k_bo is not None else ("tom",)
    if v_ek[0] != "varde" or v_bo[0] != "varde" or not v_bo[1]:
        return dict(p, status="kan_ej_kontrolleras", orsak="eget kapital eller summa tillgångar kunde inte läsas")
    obes = 0
    if obr:
        k_ob = kolumn_for_ar(obr[1], artal, lage)
        v_ob = cell(obr[2], k_ob) if k_ob is not None else ("tom",)
        if v_ob[0] == "osaker":
            return dict(p, status="kan_ej_kontrolleras", orsak="summa obeskattade reserver kunde inte läsas säkert")
        obes = v_ob[1] if v_ob[0] == "varde" else 0
    elif any(normalisera_namn(x[2]["text"]).startswith("obeskattade reserver") or
             normalisera_namn(x[2]["text"]) in ("periodiseringsfonder", "ackumulerade överavskrivningar")
             for x in _alla_br_rader(dokument)):
        return dict(p, status="kan_ej_kontrolleras", orsak="obeskattade reserver finns men ingen summarad för dem")
    andel = _andel_obeskattade(dokument)
    antagen = bool(obes) and andel is None
    sats = _skattesats(artal) if antagen else None
    if antagen:
        andel = 1 - sats if sats is not None else VANLIG_ANDEL
    beraknat = (v_ek[1] + obes * (andel or 0)) / v_bo[1] * 100
    decimaler = 0 if float(c[1]).is_integer() and "," not in _celltext(r, ki) else 1
    tol = 0.5 * 10 ** -decimaler
    res = jamfor(c[1], None, beraknat, None, belopp=False, tolerans=tol)
    p["mot"] = {"avsnitt": ek[0]["id"], "tabell": ek[1]["id"], "rad": ek[2]["nr"], "sida": ek[2]["sida"],
                "text": ek[2]["text"], "kolumn": k_ek}
    p["delar"] = [[ek[1]["id"], ek[2]["nr"], k_ek], [bo[1]["id"], bo[2]["nr"], k_bo]]
    procent = formatera(round((andel or 0) * 100, 1))
    p["formel"] = (f"(eget kapital + {procent} % av obeskattade reserver) / summa tillgångar"
                   if obes else "eget kapital / summa tillgångar")
    if antagen:
        ek_enbart = v_ek[1] / v_bo[1] * 100
        res_ek = jamfor(c[1], None, ek_enbart, None, belopp=False, tolerans=tol)
        vanlig = (f"eget kapital och {procent} % av obeskattade reserver" if sats is not None
                  else "eget kapital och obeskattade reserver efter skatt")
        if sats is None:
            if res["status"] != "stammer" and res_ek["status"] != "stammer":
                return dict(p, status="kan_ej_kontrolleras", beraknat=None, differens=None,
                            orsak="årsredovisningen anger inte hur obeskattade reserver räknas in i soliditeten, och "
                                  "skattesatsen för året är inte känd")
        if res["status"] != "stammer" and res_ek["status"] == "stammer":
            res = dict(res_ek)
            res["anmarkning"] = ("ingen definition angiven; räknad utan obeskattade reserver, endast eget kapital "
                                 "i procent av summa tillgångar")
            p["formel"] = "eget kapital / summa tillgångar"
        elif res["status"] == "stammer":
            res["anmarkning"] = (f"ingen definition angiven; räknad med den vanliga definitionen, {vanlig}")
        else:
            prov = (f"{vanlig}: {formatera(round(beraknat, decimaler))}; "
                    f"enbart eget kapital: {formatera(round(ek_enbart, decimaler))}")
            res["orsak"] = f"årsredovisningen anger inte definitionen och ingen vanlig definition stämmer ({prov})"
    res["beraknat"] = round(res["beraknat"], decimaler)
    res["differens"] = round(c[1] - res["beraknat"], decimaler)
    return dict(p, **res)


def _celltext(r, ki):
    return next((c["text"] for c in r.get("celler", []) if c["kolumn"] == ki), "")


def _alla_br_rader(dokument):
    return [(a, t, r) for a in dokument["avsnitt"] if a["typ"] == "balansrakning" for t in a["tabeller"]
            for r in t["rader"]]


def _ensam_obeskattad_rad(dokument):
    """Balansräkningens enda rad för obeskattade reserver när den är en beloppsrad som heter just "Obeskattade
    reserver" och ingen summarad finns (issue #116): raden är då själv summan. Står reserverna på flera rader utan
    summarad (Periodiseringsfonder, Ackumulerade överavskrivningar) är det None, som förut."""
    rader = [x for x in _alla_br_rader(dokument) if x[2]["typ"] == "belopp"
             and (normalisera_namn(x[2]["text"]).startswith("obeskattade reserver")
                  or normalisera_namn(x[2]["text"]) in ("periodiseringsfonder", "ackumulerade överavskrivningar"))]
    if len(rader) == 1 and normalisera_namn(rader[0][2]["text"]) == "obeskattade reserver":
        return rader[0]
    return None


def _mot_rakningen(a, t, r, ki, mal, mk, best):
    """Flerårsraden r i kolumnen ki mot räkningens rad, med översiktens enhet bestämd av best (gemensamt.Enhet)."""
    vad = "resultaträkningen" if mal[0]["typ"] == "resultatrakning" else "balansräkningen"
    text = f"Flerårsöversikt: {r['text']} mot {vad}"
    cm = cell(mal[2], mk)
    if best.enhet is None:
        if cell(r, ki)[0] == "tom" or cm[0] == "tom":
            return []
        return [dict(post("S6", a, t, r, ki, text=text, mot=ref(*mal, mk), jamfort_med=vad),
                     status="kan_ej_kontrolleras", orsak=best.orsak())]
    p = jamfor_celler("S6", a, best.tabell(t), r, ki, *mal, mk, text=text, vad=vad)
    if p and not best.vid_tabellen:
        p = best.anmarkning(p, cm[1] if cm[0] == "varde" else None, mal[1].get("enhet") or "kr")
    return [p] if p else []


def _tabeller(dokument):
    """[(avsnitt, tabell, kolumner, {rad: [(kolumn, räkningens (avsnitt, tabell, rad), dess kolumn)]},
    gemensamt.Enhet)] för flerårsöversikterna."""
    ar = dokumentets_ar(dokument)
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] != "flerarsoversikt":
            continue
        for t in a["tabeller"]:
            kolumner = _flerars_kolumner(t, ar)
            par = {}
            for r in t["rader"]:
                if r["typ"] != "belopp" or SOLIDITET.match(normalisera_namn(r["text"])):
                    continue
                mal = _rakningens_rad(dokument, r["text"])
                if mal is None:
                    continue  # nyckeltal och rader som inte finns i räkningarna kontrolleras inte i version 1
                for ki, artal, lage in kolumner:
                    mk = kolumn_for_ar(mal[1], artal, lage)
                    if mk is not None:
                        par.setdefault(r["nr"], []).append((ki, mal, mk))
            jamforelser = [(r, ki, m[2], m[1], mk) for r in t["rader"] for ki, m, mk in par.get(r["nr"], [])]
            best = Enhet(dokument, a, t, jamforelser, "flerårsöversikten", "flerårsöversiktens text", "räkningarna")
            ut.append((a, t, kolumner, par, best))
    return ut


def enheter(dokument):
    """{tabellens id: gemensamt.Enhet} för flerårsöversikterna (också för S8 och rapporten)."""
    return {t["id"]: best for _, t, _, _, best in _tabeller(dokument)}


def kontrollera(dokument):
    ut = []
    for a, t, kolumner, par, best in _tabeller(dokument):
        for r in t["rader"]:
            if r["typ"] != "belopp":
                continue
            if SOLIDITET.match(normalisera_namn(r["text"])):
                for ki, artal, lage in kolumner:
                    p = _soliditet(dokument, a, t, r, ki, artal, lage)
                    if p:
                        ut.append(p)
                continue
            for ki, mal, mk in par.get(r["nr"], []):
                ut.extend(_mot_rakningen(a, t, r, ki, mal, mk, best))
    return ut
