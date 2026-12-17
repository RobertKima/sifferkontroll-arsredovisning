"""S14: kassaflödesanalysen mot resultat- och balansräkningen. S15: skattenotens resultat före skatt mot
resultaträkningen. Båda från piloten 2026-12-17 (issue #120 och #122); ny kod, ingen motsvarighet i det gamla pluginet.

**S14** jämför, år för år:

1. Kassaflödesanalysens Rörelseresultat och Resultat efter finansiella poster mot samma rad i resultaträkningen.
   Samma tal ska stå på båda ställena: en skillnad avviker.
2. Erhållen ränta mot ränteintäkterna i resultaträkningen och Erlagd ränta mot räntekostnaderna (raderna med
   "ränteintäkter" respektive "räntekostnader" i namnet, summerade, utan hänsyn till tecken). Kassaflödet visar
   betalda räntor och resultaträkningen periodiserade, så en skillnad kan bero på upplupna räntor och är inget fel
   i sig (beslut 2026-12-17): lika stämmer, olika kan inte kontrolleras, med skälet. Aldrig avviker.
3. Likvida medel vid årets slut mot balansräkningens kassa och bank (Summa kassa och bank, annars Kassa och bank),
   och vid årets början mot balansräkningens jämförelsekolumn. Har balansräkningen kortfristiga placeringar stämmer
   också kassa och bank plus placeringarna. Skiljer sig beloppet utan placeringar avviker det; med placeringar kan det
   inte kontrolleras (det går inte att säga vad likvida medel omfattar).

Noten Likvida medel prövas mot kassaflödesanalysen av S4 (issue #117).

**S15** jämför skattenotens "(Redovisat) resultat före skatt" med resultaträkningens Resultat före skatt. Har
resultaträkningen ingen sådan rad räknas den som Årets resultat minus raderna med skatt mellan Resultat efter
finansiella poster och Årets resultat (samma tal som Resultat efter finansiella poster plus bokslutsdispositionerna).
"""
import re

from ..belopp import formatera, normalisera_namn
from .gemensamt import cell, dokumentets_ar, hitta, jamfor, jamfor_celler, kolumn_for_ar, post, rader_i, ref

RESULTAT = (r"^rörelseresultat$", r"^resultat efter finansiella poster$")
ERHALLEN = re.compile(r"^erhållna? räntor?$|^erhållen ränta$|^räntor? erhållna?$")
ERLAGD = re.compile(r"^erlagda? räntor?$|^erlagd ränta$|^betalda? räntor?$|^räntor? (?:erlagda?|betalda?)$")
PERIODISERAT = ("betalda räntor kan skilja sig från de periodiserade i resultaträkningen (upplupna räntor), så "
                "skillnaden är inget fel i sig")


def _ar(dokument):
    ar = dokumentets_ar(dokument)
    return ((ar, 0), (ar - 1 if ar else None, 1))


def _resultatrader(dokument):
    """S14 punkt 1: kassaflödesanalysens resultatrad mot samma rad i resultaträkningen."""
    ut = []
    for monster in RESULTAT:
        kf, rr = hitta(dokument, "kassaflodesanalys", monster), hitta(dokument, "resultatrakning", monster)
        if not kf or not rr:
            continue
        for artal, lage in _ar(dokument):
            k1, k2 = kolumn_for_ar(kf[1], artal, lage), kolumn_for_ar(rr[1], artal, lage)
            if k1 is None or k2 is None:
                continue
            p = jamfor_celler("S14", *kf, k1, *rr, k2, text=f"Kassaflödesanalys: {kf[2]['text']} mot "
                                                             "resultaträkningen", vad="resultaträkningen")
            if p:
                ut.append(p)
    return ut


def _rantor(dokument):
    """S14 punkt 2: betalda räntor mot resultaträkningens ränteintäkter och räntekostnader."""
    ut = []
    for monster, ord_, vad in ((ERHALLEN, "ränteintäkter", "ränteintäkterna"),
                               (ERLAGD, "räntekostnader", "räntekostnaderna")):
        kf = [x for x in rader_i(dokument, "kassaflodesanalys") if monster.match(normalisera_namn(x[2]["text"]))]
        rr = [x for x in rader_i(dokument, "resultatrakning") if ord_ in normalisera_namn(x[2]["text"])
              and x[2].get("summaord") != "stark" and not normalisera_namn(x[2]["text"]).startswith("summa")]
        if len(kf) != 1 or not rr:
            continue
        a, t, r = kf[0]
        for artal, lage in _ar(dokument):
            ki = kolumn_for_ar(t, artal, lage)
            if ki is None or cell(r, ki)[0] == "tom":
                continue
            mot = [(x, kolumn_for_ar(x[1], artal, lage)) for x in rr]
            celler = [cell(x[2], k) if k is not None else ("tom",) for x, k in mot]
            if all(c[0] == "tom" for c in celler):
                continue
            namn = ", ".join(x[2]["text"] for x, _ in mot)
            p = post("S14", a, t, r, ki, text=f"Kassaflödesanalys: {r['text']} mot {vad} i resultaträkningen",
                     mot=ref(*mot[0][0], mot[0][1]), jamfort_med="resultaträkningen")
            if len(mot) > 1:
                p["delar"] = [[x[1]["id"], x[2]["nr"], k] for x, k in mot if k is not None]
                p["anmarkning"] = f"{vad} är summan av {namn}"
            if cell(r, ki)[0] == "osaker" or any(c[0] == "osaker" for c in celler):
                ut.append(dict(p, status="kan_ej_kontrolleras", orsak="ett av beloppen kunde inte läsas säkert"))
                continue
            enheter = {x[1].get("enhet") for x, _ in mot}
            if len(enheter) > 1:
                continue
            summa = sum(c[1] for c in celler if c[0] == "varde")
            j = jamfor(cell(r, ki)[1], t.get("enhet"), summa, mot[0][0][1].get("enhet"), tecken_fritt=True)
            if j["status"] == "stammer":
                ut.append(dict(p, **j))
            else:
                ut.append(dict(p, **{**j, "status": "kan_ej_kontrolleras",
                                     "orsak": f"{r['text']} ({formatera(cell(r, ki)[1])}) skiljer sig från {vad} i "
                                              f"resultaträkningen ({formatera(j['beraknat'])}); {PERIODISERAT}"}))
    return ut


def _kassa(dokument):
    """Balansräkningens kassa och bank och kortfristiga placeringar: (kassa, placeringar eller None)."""
    kassa = (hitta(dokument, "balansrakning", r"^summa kassa och bank$")
             or hitta(dokument, "balansrakning", r"^kassa och bank$")
             or hitta(dokument, "balansrakning", r"^likvida medel$"))
    plac = (hitta(dokument, "balansrakning", r"^summa kortfristiga placeringar$")
            or hitta(dokument, "balansrakning", r"^(?:övriga )?kortfristiga placeringar$"))
    return kassa, plac


def _likvida(dokument):
    """S14 punkt 3: likvida medel vid årets slut och början mot balansräkningens kassa och bank."""
    kassa, plac = _kassa(dokument)
    if not kassa:
        return []
    ut = []
    ar, fg = _ar(dokument)
    for monster, fall in ((r"^likvida medel vid (?:årets|periodens|räkenskapsårets) (?:slut|utgång)$",
                           ((ar, ar), (fg, fg))),
                          (r"^likvida medel vid (?:årets|periodens|räkenskapsårets) (?:början|ingång)$", ((ar, fg),))):
        kf = hitta(dokument, "kassaflodesanalys", monster)
        if not kf:
            continue
        a, t, r = kf
        for (artal, lage), (br_ar, br_lage) in fall:
            ki, kk = kolumn_for_ar(t, artal, lage), kolumn_for_ar(kassa[1], br_ar, br_lage)
            if ki is None or kk is None:
                continue
            p = jamfor_celler("S14", a, t, r, ki, *kassa, kk, text=f"Kassaflödesanalys: {r['text']} mot "
                                                                  "balansräkningen", vad="balansräkningen")
            if p is None or p["status"] != "avviker":
                if p:
                    ut.append(p)
                continue
            kp = kolumn_for_ar(plac[1], br_ar, br_lage) if plac else None
            if kp is not None and cell(plac[2], kp)[0] == "varde" and cell(kassa[2], kk)[0] == "varde":
                summa = cell(kassa[2], kk)[1] + cell(plac[2], kp)[1]
                j = jamfor(cell(r, ki)[1], t.get("enhet"), summa, kassa[1].get("enhet"))
                q = dict(p, **j, delar=[[plac[1]["id"], plac[2]["nr"], kp]],
                         anmarkning=f"likvida medel är {kassa[2]['text']} och {plac[2]['text']}")
                if j["status"] != "stammer":
                    q = dict(q, status="kan_ej_kontrolleras",
                             orsak=f"likvida medel stämmer varken med {kassa[2]['text']} eller med den och "
                                   f"{plac[2]['text']} tillsammans; det går inte att säga vad likvida medel omfattar")
                ut.append(q)
            else:
                ut.append(p)
    return ut


def kontrollera(dokument):
    return _resultatrader(dokument) + _rantor(dokument) + _likvida(dokument)


# ---------- S15 ----------

FORE_SKATT = r"^(?:redovisat )?resultat före skatt$"


def _rr_fore_skatt(dokument, artal, lage):
    """(värde, [(avsnitt, tabell, rad, kolumn)], hur) för resultaträkningens resultat före skatt, eller None."""
    rad = hitta(dokument, "resultatrakning", r"^resultat före skatt$")
    if rad:
        k = kolumn_for_ar(rad[1], artal, lage)
        c = cell(rad[2], k) if k is not None else ("tom",)
        return (c[1], [(*rad, k)], None) if c[0] == "varde" else None
    rader = rader_i(dokument, "resultatrakning")
    efter = next((i for i, x in enumerate(rader) if normalisera_namn(x[2]["text"]) == "resultat efter finansiella poster"),
                 None)
    slut = next((i for i, x in enumerate(rader) if re.match(r"^årets (?:resultat|vinst|förlust)$",
                                                             normalisera_namn(x[2]["text"]))), None)
    if efter is None or slut is None or slut <= efter:
        return None
    skatt = [x for x in rader[efter + 1:slut] if "skatt" in normalisera_namn(x[2]["text"])
             and x[2].get("summaord") != "stark" and not normalisera_namn(x[2]["text"]).startswith("summa")]
    if not skatt:
        return None
    a, t, r = rader[slut]
    k = kolumn_for_ar(t, artal, lage)
    celler = [cell(r, k) if k is not None else ("tom",)] + [
        cell(x[2], kolumn_for_ar(x[1], artal, lage)) if kolumn_for_ar(x[1], artal, lage) is not None else ("tom",)
        for x in skatt]
    if celler[0][0] != "varde" or any(c[0] == "osaker" for c in celler):
        return None
    varde = celler[0][1] - sum(c[1] for c in celler[1:] if c[0] == "varde")
    delar = [(a, t, r, k)] + [(*x, kolumn_for_ar(x[1], artal, lage)) for x in skatt]
    hur = f"räknat som {r['text']} minus {', '.join(x[2]['text'] for x in skatt)}"
    return varde, delar, hur


def skattenot(dokument):
    """S15: skattenotens resultat före skatt mot resultaträkningen (issue #120)."""
    ut = []
    for a, t, r in rader_i(dokument, "noter"):
        if not re.match(FORE_SKATT, normalisera_namn(r["text"])):
            continue
        for artal, lage in _ar(dokument):
            ki = kolumn_for_ar(t, artal, lage)
            if ki is None or cell(r, ki)[0] == "tom":
                continue
            rr = _rr_fore_skatt(dokument, artal, lage)
            if rr is None:
                continue
            varde, delar, hur = rr
            (ra, rt, rrad, rk) = delar[0]
            p = post("S15", a, t, r, ki, text=f"Skattenot: {r['text']} mot resultaträkningen", mot=ref(ra, rt, rrad, rk),
                     jamfort_med="resultaträkningen")
            if hur:
                p["delar"] = [[x[1]["id"], x[2]["nr"], x[3]] for x in delar[1:] if x[3] is not None]
                p["anmarkning"] = f"resultaträkningen har ingen rad Resultat före skatt; {hur}"
            if cell(r, ki)[0] == "osaker":
                ut.append(dict(p, status="kan_ej_kontrolleras", orsak="beloppet kunde inte läsas säkert"))
                continue
            ut.append(dict(p, **jamfor(cell(r, ki)[1], t.get("enhet"), varde, rt.get("enhet"))))
    return ut
