# Idén från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/niva_a.py (resultatdispositionen mot
# balansräkningen). Koden är omskriven mot dokument/1: raderna paras med balansräkningens rader på namn.
"""S7: resultatdispositionen mot balansräkningen, och dess summor.

Dispositionen har två delar: medlen som står till förfogande (Balanserat resultat, Årets resultat, ... Summa) och
hur de disponeras (utdelning, i ny räkning ... och ibland en egen Summa). Gränsen är den första Summa-raden.

Dispositionens summor kontrolleras här och inte av S1, eftersom strukturen är given: S1 letar i en tabell med en
kolumn efter rader som ger summan och kan inte avgöra vilka rader som avses när summan är fel.

**Utan summa för medlen** (issue #95). I ett första verksamhetsår är medlen ofta en enda rad (årets vinst) utan egen
summarad, och den första summaraden kommer efter dispositionen. Gränsen är då rubriken "disponeras så att" (eller
"... disponeras enligt följande"), och den första summaraden hör till dispositionen. Är medlen en enda rad är raden
själv summan till förfogande. Är de flera rader utan summa jämförs dispositionens summa med medlens.

1. Varje rad före den första summan jämförs med raden med samma namn i balansräkningens eget kapital, årets kolumn
   ("Balanserad vinst" = "Balanserat resultat", "Årets vinst" = "Årets resultat").
2. Summa till förfogande = raderna före den.
3. Det disponerade beloppet = summa till förfogande. Har dispositionen en egen Summa-rad ska den vara summan av
   raderna ovanför och lika med summan till förfogande.

En rad med belopp men utan text (bara ett streck och beloppet, som en del program skriver), eller med bara enheten
som text ("kronor"), räknas som en Summa-rad:
i en disposition kan en sådan rad inte vara något annat. En disposition utan Summa-rad jämförs bara mot
balansräkningen, för de rader som finns där.

**Enheten** (issue #23, #25). Dispositionen står ofta i kronor fast årsredovisningen säger att beloppen redovisas i
tusentals kronor; den meningen gäller räkningarna och noterna. Dispositionens enhet bestäms som i S3
(`gemensamt.Enhet`): enheten som står vid tabellen (`enhet_kalla` i dokument/1), annars den som dispositionens text
anger ("vinstmedel (kr):"), annars kr om hela årsredovisningen står i kr, annars den enda enhet där raderna stämmer
med balansräkningen.

Går enheten inte att fastställa kan raderna inte jämföras med balansräkningen, och det sägs; dispositionens egna
summor prövas ändå. Beloppen räknas om till den grövre enheten och en enhets avrundning godtas, som i alla
kontroller (`gemensamt.jamfor`). Kommentaren säger vad som räknades om ("5 265 tkr = 5 265 000 kr") och varifrån
enheten kom.
"""
import re

from ..belopp import normalisera_namn
from ..namn import ar_dispositionsrubrik
from .gemensamt import (Enhet, arvd_enhet, cell, dokumentets_ar, faktor, hitta, hitta_namn, jamfor_celler, kolumn_for_ar, post,
                        ref)

SUMMA_EK = r"^summa eget kapital$"


BARA_ENHET = re.compile(r"^(?:kronor|kr|sek|tkr|ksek)$")


def _ar_summa(r):
    """Summa-rad: kallar sig summa, har belopp men ingen text, eller har bara enheten som text ("kronor" framför
    summan, som en del program skriver)."""
    return (r.get("summaord") == "stark" or (not r["text"].strip() and bool(r.get("summaord")))
            or bool(BARA_ENHET.match(normalisera_namn(r["text"]))))


def _summa(a, t, summa, delar, ki, text):
    """summa = summan av delar."""
    s = cell(summa, ki)
    if s[0] == "tom" or not delar:
        return None
    p = post("S7", a, t, summa, ki, text=text, rader=[r["nr"] for r in delar])
    v = [cell(r, ki) for r in delar]
    if s[0] == "osaker" or any(c[0] == "osaker" for c in v):
        return dict(p, status="kan_ej_kontrolleras", orsak="ett belopp i dispositionen kunde inte läsas säkert")
    beraknat = sum(c[1] for c in v if c[0] == "varde")
    diff = s[1] - beraknat
    tol = 0 if faktor(t.get("enhet")) == 1 else len(delar)
    ok = abs(diff) <= tol
    return dict(p, status="stammer" if ok else "avviker", beraknat=beraknat, differens=diff,
                avrundning=bool(diff) and ok)


def _delar(t):
    """(medel, summa, summan prövas, disposition, avgränsad) för en disposition.

    medel är raderna som står till förfogande och jämförs med balansräkningen. summa är raden med summan till
    förfogande (None om den saknas), och "summan prövas" säger om den ska vara summan av medlen (inte när medlen är en
    enda rad som själv är summan). disposition är raderna efter summan eller rubriken. avgränsad säger om medlen är
    kända (det finns en gräns), så att en rad som saknas i balansräkningen ska sägas."""
    alla = t["rader"]
    belopp = [r for r in alla if r["typ"] == "belopp"]
    skilje = next((i for i, r in enumerate(alla) if r["typ"] == "rubrik" and ar_dispositionsrubrik(r["text"])
                   and any(x["typ"] == "belopp" for x in alla[:i])), None)
    fore = [r for r in alla[:skilje] if r["typ"] == "belopp"] if skilje is not None else belopp
    forsta = next((i for i, r in enumerate(fore) if _ar_summa(r)), None)
    if forsta is not None:
        return fore[:forsta], fore[forsta], True, belopp[forsta + 1:], True
    if skilje is None:
        return belopp, None, False, [], False
    efter = belopp[len(fore):]
    return fore, fore[0] if len(fore) == 1 else None, False, efter, True


def _par(dokument, ar, summa_ek, a, t, ki, rader, avgransad):
    """(par, resultat): medlen med sin rad i balansräkningen [(rad, (avsnitt, tabell, rad), kolumn)], och kontroller
    för rader som inte finns där."""
    par, ut = [], []
    for r in rader:
        br = hitta_namn(dokument, "balansrakning", r["text"], fore=summa_ek[2] if summa_ek else None)
        if br is None:
            if avgransad:
                ut.append(dict(post("S7", a, t, r, ki, text=f"{r['text']} mot balansräkningen"),
                               status="kan_ej_kontrolleras",
                               orsak="raden finns inte (eller finns flera gånger) i balansräkningens eget kapital"))
            continue
        k_br = kolumn_for_ar(br[1], ar, 0)
        if k_br is not None:
            par.append((r, br, k_br))
    return par, ut


def _enhet(dokument, a, t, ki, par):
    return Enhet(dokument, a, t, [(r, ki, br[2], br[1], k_br) for r, br, k_br in par], "dispositionen",
                 "dispositionens text", "balansräkningen")


def _jamfor_med_br(dokument, a, t, ki, par, best):
    """S7 punkt 1: medlen mot balansräkningen, med dispositionens enhet bestämd av best."""
    ut = []
    for r, br, k_br in par:
        text = f"{r['text']} mot balansräkningen"
        if best.enhet is None:
            if cell(r, ki)[0] == "tom" or cell(br[2], k_br)[0] == "tom":
                continue
            ut.append(dict(post("S7", a, t, r, ki, text=text, mot=ref(*br, k_br), jamfort_med="balansräkningen"),
                           status="kan_ej_kontrolleras", orsak=best.orsak()))
            continue
        p = jamfor_celler("S7", a, best.tabell(t), r, ki, *br, k_br, text=text, vad="balansräkningen")
        if not p:
            continue
        cb = cell(br[2], k_br)
        c = cell(r, ki)
        p = arvd_enhet(dokument, p, (best.tabell(t), c[1] if c[0] == "varde" else None, "dispositionen", True),
                       (br[1], cb[1] if cb[0] == "varde" else None, "balansräkningen", False))
        ut.append(best.anmarkning(p, cb[1] if cb[0] == "varde" else None, br[1].get("enhet") or "kr"))
    return ut


def _tabeller(dokument):
    """[(avsnitt, tabell, kolumn, _delar, par, resultat, gemensamt.Enhet)] för dispositionerna."""
    ar = dokumentets_ar(dokument)
    summa_ek = hitta(dokument, "balansrakning", SUMMA_EK)
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] != "resultatdisposition":
            continue
        for t in a["tabeller"]:
            if len(t["kolumner"]) != 1:
                continue  # en disposition har en beloppskolumn; annat är inte en disposition vi kan läsa säkert
            ki = t["kolumner"][0]["index"]
            delar = _delar(t)
            par, ej = _par(dokument, ar, summa_ek, a, t, ki, delar[0], delar[-1])
            ut.append((a, t, ki, delar, par, ej, _enhet(dokument, a, t, ki, par)))
    return ut


def enheter(dokument):
    """{tabellens id: gemensamt.Enhet} för dispositionerna (också för rapporten)."""
    return {x[1]["id"]: x[-1] for x in _tabeller(dokument)}


def kontrollera(dokument):
    ut = []
    for a, t, ki, (medel, summa, provas, resten, avgransad), par, ej, best in _tabeller(dokument):
        ut.extend(ej + _jamfor_med_br(dokument, a, t, ki, par, best))
        if not avgransad:
            continue
        if best.enhet is not None:
            t = dict(t, enhet=best.enhet)  # avrundningen i summorna följer dispositionens enhet
        if provas:
            p = _summa(a, t, summa, medel, ki, "Summa till förfogande")
            if p:
                ut.append(p)
        andra = next((i for i, r in enumerate(resten) if _ar_summa(r)), None)
        if summa is None:  # flera rader medel utan summa: dispositionens summa mot dem och mot dess rader
            if andra is not None:
                for p in (_summa(a, t, resten[andra], resten[:andra], ki, "Summa disponerat"),
                          _summa(a, t, resten[andra], medel, ki, "Disponerat belopp = summa till förfogande")):
                    if p:
                        ut.append(p)
            continue
        if andra is None:
            p = _summa(a, t, summa, resten, ki, "Disponerat belopp = summa till förfogande")
            if p:
                ut.append(dict(p, mot=ref(a, t, resten[-1], ki)) if resten else p)
            continue
        p = _summa(a, t, resten[andra], resten[:andra], ki, "Summa disponerat")
        if p:
            ut.append(p)
        p = jamfor_celler("S7", a, t, resten[andra], ki, a, t, summa, ki,
                          text="Disponerat belopp = summa till förfogande", vad="summan till förfogande")
        if p:
            ut.append(p)
    return ut
