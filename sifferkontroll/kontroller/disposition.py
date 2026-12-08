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
"""
from .gemensamt import cell, dokumentets_ar, faktor, hitta, hitta_namn, jamfor_celler, kolumn_for_ar, post, ref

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
            for r in rader[:forsta]:
                br = hitta_namn(dokument, "balansrakning", r["text"], fore=summa_ek[2] if summa_ek else None)
                if br is None:
                    if forsta is not None:
                        ut.append(dict(post("S7", a, t, r, ki, text=f"{r['text']} mot balansräkningen"),
                                       status="kan_ej_kontrolleras",
                                       orsak="raden finns inte (eller finns flera gånger) i balansräkningens eget "
                                             "kapital"))
                    continue
                k_br = kolumn_for_ar(br[1], ar, 0)
                if k_br is None:
                    continue
                p = jamfor_celler("S7", a, t, r, ki, *br, k_br, text=f"{r['text']} mot balansräkningen",
                                  vad="balansräkningen")
                if p:
                    ut.append(p)
            if forsta is None:
                continue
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
