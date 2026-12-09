# Idén från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/niva_a.py (resultatdispositionen mot
# balansräkningen). Koden är omskriven mot dokument/1: raderna paras med balansräkningens rader på namn.
"""S7: resultatdispositionen mot balansräkningen, och dess summor.

Dispositionen har två delar: medlen som står till förfogande (Balanserat resultat, Årets resultat, ... Summa) och
hur de disponeras (utdelning, i ny räkning ... och ibland en egen Summa). Gränsen är den första Summa-raden.
Dispositionens summor kontrolleras här och inte av S1, eftersom strukturen är given: S1 letar i en tabell med en
kolumn efter rader som ger summan och kan inte avgöra vilka rader som avses när summan är fel.

1. Varje rad före den första summan jämförs med raden med samma namn i balansräkningens eget kapital, årets kolumn
   ("Balanserad vinst" = "Balanserat resultat", "Årets vinst" = "Årets resultat").
2. Summa till förfogande = raderna före den.
3. Det disponerade beloppet = summa till förfogande. Har dispositionen en egen Summa-rad ska den vara summan av
   raderna ovanför och lika med summan till förfogande.

En rad med belopp men utan text (bara ett streck och beloppet, som en del program skriver) räknas som en Summa-rad:
i en disposition kan en sådan rad inte vara något annat. En disposition utan Summa-rad jämförs bara mot
balansräkningen, för de rader som finns där.

**Enheten** (issue #23). Dispositionen står ofta i kronor fast årsredovisningen säger att beloppen redovisas i
tusentals kronor; den meningen gäller räkningarna och noterna. Dispositionens enhet tas därför i den här ordningen:

1. Tabellens egen enhet, när den skiljer sig från dokumentets (en rubrik "Belopp i kr" vid tabellen).
2. Enheten som dispositionens text anger ("vinstmedel (kr):", "belopp i tkr"). Anger texten flera enheter går den
   inte att fastställa.
3. Står hela årsredovisningen i kronor är dispositionen i kronor.
4. Annars den enda enhet (kr, tkr, mkr) där de rader som skiljer enheterna åt stämmer med balansräkningen. En rad
   som stämmer i alla enheter (0) skiljer inte; en rad som inte stämmer i någon är fel i alla och skiljer inte heller.
   Stämmer ingen rad, eller flera enheter, går enheten inte att fastställa.

Går enheten inte att fastställa kan raderna inte jämföras med balansräkningen, och det sägs; dispositionens egna
summor prövas ändå. Beloppen räknas om till den grövre enheten och en enhets avrundning godtas, som i alla
kontroller (`gemensamt.jamfor`). Kommentaren säger vad som räknades om ("5 265 tkr = 5 265 000 kr") och varifrån
enheten kom.
"""
import re

from ..belopp import formatera
from .gemensamt import (FAKTOR, cell, dokumentets_ar, faktor, hitta, hitta_namn, jamfor, jamfor_celler, kolumn_for_ar,
                        post, ref)

_ENHET = r"(hela kronor|kronor|kr|sek|tkr|ksek|tusen(?:tals)? kronor|mkr|msek|miljoner kronor)"
ENHET_I_TEXT = [re.compile(rf"\({_ENHET}\)", re.I), re.compile(rf"\bbelopp i {_ENHET}(?![a-zåäö])", re.I),
                re.compile(rf"(?<![a-zåäö]){_ENHET}\s*:\s*$", re.I)]
ENHETSORD = {"tkr": "tkr", "ksek": "tkr", "tusen kronor": "tkr", "tusentals kronor": "tkr",
             "mkr": "mkr", "msek": "mkr", "miljoner kronor": "mkr"}

SUMMA_EK = r"^summa eget kapital$"


def _ar_summa(r):
    """Summa-rad: kallar sig summa, eller har belopp men ingen text."""
    return r.get("summaord") == "stark" or (not r["text"].strip() and bool(r.get("summaord")))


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


def _enheter_i(text):
    return {ENHETSORD.get(m.group(1).lower(), "kr") for r in ENHET_I_TEXT for m in r.finditer(text or "")}


def _angiven_enhet(dokument, a, t):
    """(enhet, varifrån) när dispositionen anger sin enhet (punkt 1–3 i modulens beskrivning), annars (None, skäl
    eller None)."""
    dok = dokument.get("enhet") or "kr"
    if (t.get("enhet") or "kr") != dok:
        return t.get("enhet") or "kr", "tabellens rubrik"
    hittade = set()
    for text in [a.get("rubrik"), t.get("rubrik")] + [x["text"] for x in a.get("stycken", [])]:
        hittade |= _enheter_i(text)
    if len(hittade) == 1:
        return hittade.pop(), "dispositionens text"
    if hittade:
        return None, f"dispositionens text anger flera enheter ({', '.join(sorted(hittade))})"
    if dok == "kr":
        return "kr", None
    return None, None


def _harled_enhet(par):
    """Punkt 4: den enda enhet där raderna som skiljer enheterna åt stämmer med balansräkningen, eller None.
    par är [(belopp i dispositionen, belopp i balansräkningen, balansräkningens enhet)]."""
    alla = set(FAKTOR)
    skiljer = []
    for v, vb, eb in par:
        m = {e for e in alla if jamfor(v, e, vb, eb)["status"] == "stammer"}
        if m and m != alla:
            skiljer.append(m)
    if not skiljer:
        return None
    kvar = set.intersection(*skiljer)
    return kvar.pop() if len(kvar) == 1 else None


def _omraknat(vb, eb, enhet):
    """"5 265 tkr = 5 265 000 kr": balansräkningens belopp i dispositionens enhet."""
    v = vb * faktor(eb) / faktor(enhet)
    return f"{formatera(vb)} {eb} = {formatera(int(v) if float(v).is_integer() else round(v, 3))} {enhet}"


def _jamfor_med_br(dokument, ar, summa_ek, a, t, ki, rader, forsta):
    """S7 punkt 1: raderna före den första summan mot balansräkningen. Returnerar (resultat, dispositionens enhet
    eller None)."""
    par = []  # (rad, balansräkningens (avsnitt, tabell, rad), kolumn)
    ut = []
    for r in rader:
        br = hitta_namn(dokument, "balansrakning", r["text"], fore=summa_ek[2] if summa_ek else None)
        if br is None:
            if forsta is not None:
                ut.append(dict(post("S7", a, t, r, ki, text=f"{r['text']} mot balansräkningen"),
                               status="kan_ej_kontrolleras",
                               orsak="raden finns inte (eller finns flera gånger) i balansräkningens eget kapital"))
            continue
        k_br = kolumn_for_ar(br[1], ar, 0)
        if k_br is not None:
            par.append((r, br, k_br))
    enhet, kalla = _angiven_enhet(dokument, a, t)
    harledd = False
    if enhet is None and kalla is None:
        varden = [(cell(r, ki), cell(br[2], k_br), br[1].get("enhet") or "kr") for r, br, k_br in par]
        enhet = _harled_enhet([(c[1], cb[1], eb) for c, cb, eb in varden if c[0] == cb[0] == "varde"])
        harledd = enhet is not None
    dok = dokument.get("enhet") or "kr"
    for r, br, k_br in par:
        text = f"{r['text']} mot balansräkningen"
        if enhet is None:
            if cell(r, ki)[0] == "tom" or cell(br[2], k_br)[0] == "tom":
                continue
            orsak = (kalla or f"dispositionen anger ingen enhet, och årsredovisningen anger {dok} för sina belopp; "
                     "raderna stämmer inte med balansräkningen i en enda enhet (kr, tkr eller mkr)")
            ut.append(dict(post("S7", a, t, r, ki, text=text, mot=ref(*br, k_br), jamfort_med="balansräkningen"),
                           status="kan_ej_kontrolleras",
                           orsak=f"enheten i resultatdispositionen går inte att fastställa: {orsak}"))
            continue
        p = jamfor_celler("S7", a, dict(t, enhet=enhet), r, ki, *br, k_br, text=text, vad="balansräkningen")
        if not p:
            continue
        eb = br[1].get("enhet") or "kr"
        if p.get("enhetsbyte") and cell(br[2], k_br)[0] == "varde":
            if harledd:
                var = (f"dispositionen anger ingen enhet; den är i {enhet}, den enda enhet där raderna stämmer med "
                       "balansräkningen")
            else:
                var = f"{kalla} anger {enhet}" if kalla else f"årsredovisningen anger {enhet}"
            p["anmarkning"] = f"{_omraknat(cell(br[2], k_br)[1], eb, enhet)}; {var}"
        elif harledd and enhet != dok:
            p["anmarkning"] = f"dispositionen anger ingen enhet; den är i {enhet}, där raderna stämmer"
        ut.append(p)
    return ut, enhet


def kontrollera(dokument):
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
            rader = [r for r in t["rader"] if r["typ"] == "belopp"]
            forsta = next((i for i, r in enumerate(rader) if _ar_summa(r)), None)
            mot_br, enhet = _jamfor_med_br(dokument, ar, summa_ek, a, t, ki, rader[:forsta], forsta)
            ut.extend(mot_br)
            if forsta is None:
                continue
            if enhet is not None:
                t = dict(t, enhet=enhet)  # avrundningen i summorna följer dispositionens enhet
            summa = rader[forsta]
            p = _summa(a, t, summa, rader[:forsta], ki, "Summa till förfogande")
            if p:
                ut.append(p)
            resten = rader[forsta + 1:]
            andra = next((i for i, r in enumerate(resten) if _ar_summa(r)), None)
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
