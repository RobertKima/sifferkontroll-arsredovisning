"""Sifferkontrollerna. Alla körs på dokument/1 och är deterministiska: samma dokument ger samma svar.

Status per kontroll: "stammer", "avviker" (med beräknat värde och differens) eller "kan_ej_kontrolleras" (med skäl).

| Kod | Kontroll |
|---|---|
| S1 | summor och delsummor i alla tabeller utom noterna och flerårsöversikten |
| S2 | balansräkningen går ihop |
| S3 | årets resultat RR = BR = eget kapital; eget kapital-tabellen mot BR och vågrätt |
| S4 | noterna mot RR/BR via notnumret på raden |
| S5 | noternas summor |
| S6 | flerårsöversikten mot RR/BR, soliditeten räknad |
| S7 | resultatdispositionen mot BR, disponerat = summa |
| S8 | jämförelsekolumnen mot fjolårets årsredovisning (bara när den anges) |
| S9 | belopp i förvaltningsberättelsens text mot RR/BR ("Nettoomsättningen uppgick till 22,4 Mkr") |
| S10 | årets avskrivningar i anläggningsnoterna mot avskrivningsraden i resultaträkningen |
| S11 | årets ingående värden i noterna mot utgående: jämförelsekolumnen i samma not, och fjolårets not när den anges |
| S12 | omklassificeringarna i noterna tar ut varandra, bland anskaffningsvärden och avskrivningar var för sig |
| S13 | delbelopp i noterna ("varav från koncernföretag", "senare än fem år") inte större än posten i RR/BR |
| S14 | kassaflödesanalysen mot RR (rörelseresultat, räntor) och BR (likvida medel) |
| S15 | skattenotens resultat före skatt mot RR |
"""
import re
from collections import Counter

from . import (avskrivningar, balans, disposition, eget_kapital, enheter, flerar, ingaende, jamforelse, lopande_text, noter,
               notsummor, summor)
from . import delbelopp, kassaflode, omklassificeringar

KONTROLLER = {
    "S1": summor.kontrollera,
    "S2": balans.kontrollera,
    "S3": eget_kapital.kontrollera,
    "S4": noter.kontrollera,
    "S5": lambda dokument: notsummor.kontrollera(dokument) + noter.vagrata_balanser(dokument),
    "S6": flerar.kontrollera,
    "S7": disposition.kontrollera,
    "S8": jamforelse.kontrollera,
    "S9": lopande_text.kontrollera,
    "S10": avskrivningar.kontrollera,
    "S11": ingaende.kontrollera,
    "S12": omklassificeringar.kontrollera,
    "S13": delbelopp.kontrollera,
    "S14": kassaflode.kontrollera,
    "S15": kassaflode.skattenot,
}


def _inblandade(k):
    """(egen cell, [celler som kontrollen omfattar]) som nycklar (tabell, rad, kolumn) i det kontrollerade
    dokumentet. Celler i fjolårets årsredovisning räknas inte. En kontroll som stämmer utan att pricka av beloppet
    (ej_avprickad, S13: delen är inte större än posten) omfattar bara den egna cellen: posten berörs inte."""
    egen = (k["tabell"], k["rad"], k["kolumn"])
    if k.get("ej_avprickad"):
        return egen, []
    delar = [(k["tabell"], r, k["kolumn"]) for r in k.get("rader", [])]
    delar += [tuple(d) for d in k.get("delar", [])]
    mot = k.get("mot")
    if mot and mot.get("dokument") != "fjolar":
        delar.append((mot["tabell"], mot["rad"], mot.get("kolumn", k["kolumn"])))
    return egen, delar


def _roller(k):
    """(prövade, termer) för en kontroll, som nycklar (tabell, rad, kolumn) (issue #43). Prövad är cellen som
    kontrollen gäller (summan i en summakontroll, noten, flerårsöversiktens rad, jämförelsetalet) och motparten i
    samma dokument som den jämförs med. Termer är raderna som en summa omfattar (rader) och övriga delar (delar):
    kolumnerna i en vågrät summa, balansraderna som en not jämförs med summan av, eget kapital och summa tillgångar
    i soliditeten. En term är inte prövad av att summan stämmer."""
    egen, delar = _inblandade(k)
    termer = [(k["tabell"], r, k["kolumn"]) for r in k.get("rader", [])] + [tuple(d) for d in k.get("delar", [])]
    return [egen] + [d for d in delar if d not in termer], termer


def _enda_term(k, provade, termer):
    """En summa med en enda term och inget annat att jämföras med: summan upprepar bara termen."""
    return len(set(termer)) == 1 and len(provade) == 1 and not k.get("jamfort_med")


RAKNINGAR = ("resultatrakning", "balansrakning")


def _rakningstabeller(dokument):
    """Id för tabellerna i resultat- och balansräkningen."""
    return {t["id"] for a in dokument["avsnitt"] if a["typ"] in RAKNINGAR for t in a["tabeller"]}


def _notkoppling(k, rak):
    """True för en S4-kontroll som stämmer och vars motpart är en post i resultat- eller balansräkningen. Gäller bara
    när notmarkeringen är på (rak är då inte tom): kontrollen prövar då notkopplingen, och den markeras på notnumret
    i stället för på beloppet (issue #64, prototyp)."""
    return bool(rak) and k["kontroll"] == "S4" and k["status"] == "stammer"


def _provade(kontroller, orsak, rak=frozenset()):
    """Cellerna som är prövade och stämmer i någon kontroll (issue #43). En summa med en enda term upprepar termen:
    de två beloppen är samma tal, så är det ena prövat på annat sätt (och inte grått) är båda det. En enda del som
    jämförs med en annan plats är motparten och prövad."""
    provade, par = set(), []
    for k in kontroller:
        if k.get("tabell") is None or k["status"] != "stammer" or k.get("ej_avprickad"):
            continue
        p, t = _roller(k)
        if _enda_term(k, p, t):
            par.append((p[0], t[0]))
        else:
            # med notmarkeringen på prövar notkopplingen noten, inte posten i räkningen (issue #64)
            provade.update(x for x in p if not (_notkoppling(k, rak) and x[0] in rak))
            if k.get("jamfort_med") and len(set(t)) == 1:
                # en enda del jämförd med en annan plats (S10 med en enda anläggningsnot): delen är motparten,
                # samma tal som det prövade beloppet, och alltså själv prövad (issue #43, #48)
                provade.update(t)
    andrat = True
    while andrat:
        andrat = False
        for a, b in par:
            for x, y in ((a, b), (b, a)):
                if x in provade and not orsak.get(x) and y not in provade:
                    provade.add(y)
                    andrat = True
    return provade


def _standardskal(avsnittstyp, fjolar, fjolar_skal=None):
    if avsnittstyp == "flerarsoversikt" and not fjolar:
        if fjolar_skal:
            return f"äldre år i flerårsöversikten kontrolleras mot fjolårets årsredovisning: {fjolar_skal}"
        return "äldre år i flerårsöversikten kontrolleras mot fjolårets årsredovisning, som inte angavs"
    return "ingen kontroll omfattar beloppet"


def _avprickning(dokument, kontroller, fjolar=None, fjolar_skal=None, rak=frozenset()):
    """Status per belopp: "avviker" när det är beloppet som kontrolleras i en kontroll som avviker; "stammer" när
    beloppet är prövat i en kontroll som stämmer (som summan eller som det som jämförs med en annan plats, se
    _roller) och ingen annan kontroll av det avviker eller inte kunde göras; "bara_i_summa" när beloppet på samma
    villkor bara ingår som term i summor som stämmer och inte är prövat på annat sätt (issue #43); annars
    "ej_kontrollerad" med skälen (orsaker, och orsak som text). Skälen säger bara varför beloppet inte är avprickat;
    vilka kontroller som ändå stämde står i kontrollerna som beloppet pekar på (issue #45). En kontroll som stämmer
    men inte prickar av beloppet (ej_avprickad, S13) ändrar ingen status; den ersätter bara skälet "ingen kontroll
    omfattar beloppet" med vad som prövades. Grönt betyder alltså att
    beloppet självt är prövat och att allt som prövades stämde. Varje belopp får också listan över kontrollerna som
    rör det (index i kontroller).

    rak (bara när notmarkeringen är på, issue #64): id för räkningarnas tabeller. En S4-kontroll som stämmer gör då inte
    posten i räkningen grön eller prövad; beloppet färgas av övriga kontroller, och är notkopplingen det enda som
    prövade det får det statusen "notkopplad" (ofärgat). En S4-kontroll som avviker eller inte kunde göras ändrar
    ingenting."""
    status, index, orsak, notkopplade, begransat = {}, {}, {}, set(), {}
    for i, k in enumerate(kontroller):
        if k.get("tabell") is None:
            continue
        egen, delar = _inblandade(k)
        omfattar = [tuple(c) for c in k.get("omfattar", [])]  # fler celler som samma ej gjorda kontroll gäller
        for n in [egen] + delar + omfattar:
            index.setdefault(n, []).append(i)
        if k["status"] == "avviker":
            status[egen] = "avviker"
            for d in delar:
                if k.get("tom"):  # kontrollerad cell saknas (tom Totalt): markera raden den gäller
                    status[d] = "avviker"
                else:
                    orsak.setdefault(d, []).append(f"beloppet ingår i {k['text']!r} (sida {k['sida']}), som "
                                                   "avviker, och det går inte att säga vilket av beloppen som är fel")
        elif k["status"] == "stammer" and k.get("ej_avprickad"):
            # stämmer, men prövar inte beloppet fullt ut (S13): ändrar ingen status. Är beloppet ändå inte
            # kontrollerat ersätter skälet "ingen kontroll omfattar beloppet", och rapporten säger vad som prövades.
            begransat.setdefault(egen, []).append(k["ej_avprickad"])
        elif k["status"] == "stammer":
            for n in [egen] + delar:
                if _notkoppling(k, rak) and n[0] in rak:
                    notkopplade.add(n)
                    continue
                status.setdefault(n, "stammer")
        else:
            for n in [egen] + omfattar:
                orsak.setdefault(n, []).append(k.get("orsak"))
    provade = _provade(kontroller, orsak, rak)
    antal = noter.antalsrader(dokument)  # antal anställda i noterna (issue #96)
    celler = []
    for a in dokument["avsnitt"]:
        if not a.get("kontrolleras"):
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                for c in r.get("celler", []):
                    if c["varde"] is None and not c["osaker"]:
                        continue
                    n = (t["id"], r["nr"], c["kolumn"])
                    s = status.get(n, "ej_kontrollerad")
                    if s == "ej_kontrollerad" and n[:2] in antal and not c["osaker"]:
                        # först bland skälen, och i stället för "ingen kontroll omfattar beloppet"
                        orsak[n] = [noter.ANTAL_SKAL] + orsak.get(n, [])
                    if (s == "ej_kontrollerad" and n in notkopplade and not orsak.get(n) and not c.get("orsak")
                            and not c["osaker"]):
                        s = "notkopplad"  # bara notkopplingen prövade beloppet (issue #64)
                    elif s == "stammer" and orsak.get(n):
                        s = "ej_kontrollerad"  # en kontroll stämde, men en annan kunde inte göras eller avviker
                    elif s == "stammer" and n not in provade:
                        s = "bara_i_summa"  # bara term i summor som stämmer (issue #43)
                    cl = {"avsnitt": a["id"], "avsnittstyp": a["typ"], "tabell": t["id"], "rad": r["nr"],
                          "sida": r["sida"], "text": r["text"], "kolumn": c["kolumn"], "belopp": c["text"],
                          "status": s, "kontroller": index.get(n, [])}
                    if c.get("avlast"):
                        cl["avlast"] = True
                    if s != "ej_kontrollerad" and c["osaker"]:
                        # Ett belopp som inte kunde läsas säkert men ändå avviker (till exempel mot en not som
                        # saknas, vilket inte beror på beloppet) behåller skälet, så att rapporten aldrig säger att
                        # läsningarna gav samma belopp.
                        cl["osaker"] = True
                        cl["orsaker"] = [c.get("orsak") or "beloppet kunde inte läsas säkert"]
                        cl["orsak"] = cl["orsaker"][0]
                    if s == "ej_kontrollerad":
                        skal = list(dict.fromkeys(x for x in [c.get("orsak")] + orsak.get(n, []) if x))
                        cl["orsaker"] = skal or ["beloppet kunde inte läsas säkert" if c["osaker"]
                                                 else begransat[n][0] if n in begransat
                                                 else _standardskal(a["typ"], fjolar, fjolar_skal)]
                        cl["orsak"] = "; ".join(cl["orsaker"])
                    celler.append(cl)
    return celler


def _notmarkering(dokument, kontroller, rak):
    """Notkopplingen per rad i resultat- och balansräkningen (issue #64, prototyp): för varje rad med ett notnummer och
    minst en S4-kontroll, status per kolumn (avviker före kan_ej_kontrolleras före stammer) och för raden som helhet.
    Raden är "stammer" bara när varje kolumn som prövades stämmer: samma regel som för belopp, grönt bara när allt som
    prövades stämmer. Kolumner utan belopp prövas inte och räknas inte."""
    rang = {"avviker": 0, "kan_ej_kontrolleras": 1, "stammer": 2}
    per_rad = {}
    for i, k in enumerate(kontroller):
        if k["kontroll"] != "S4" or k.get("tabell") is None:
            continue
        egen, delar = _inblandade(k)
        for n in [egen] + delar + [tuple(c) for c in k.get("omfattar", [])]:
            if n[0] not in rak:
                continue
            kol = per_rad.setdefault((n[0], n[1]), {}).setdefault(n[2], {"status": k["status"], "kontroller": []})
            if rang[k["status"]] < rang[kol["status"]]:
                kol["status"] = k["status"]
            kol["kontroller"].append(i)
    rader = []
    for a in dokument["avsnitt"]:
        for t in a["tabeller"]:
            for r in t["rader"]:
                kolumner = per_rad.get((t["id"], r["nr"]))
                if not kolumner or not r.get("not"):
                    continue
                kol = [{"kolumn": n, **v} for n, v in sorted(kolumner.items())]
                rader.append({"tabell": t["id"], "rad": r["nr"], "text": r["text"], "not": r["not"],
                              "status": min((x["status"] for x in kol), key=rang.get), "kolumner": kol})
    return {"schema": "notmarkering/1", "rader": rader}


def kor(dokument, valda=None, fjolar=None, fjolar_skal=None, notnummer_gront=False):
    """Kör kontrollerna (alla, eller koderna i valda). fjolar = fjolårets årsredovisning som dokument/1, för S8.
    fjolar_skal = varför fjolåret angavs men inte kunde användas (skannad fil som inte lästs av): S8 redovisas då
    som kan_ej_kontrolleras med det skälet, och beloppen får samma status som utan fjolår.
    notnummer_gront = prototyp för issue #64, av som standard: notkopplingen (S4) mot en post i resultat- eller
    balansräkningen markeras på notnumret i stället för på beloppet. Resultatet får då nyckeln notmarkering, och
    beloppen i räkningarna får status notkopplad när bara notkopplingen prövade dem. Av: resultatet är som förut."""
    kontroller = []
    for kod, fn in KONTROLLER.items():
        if valda is not None and kod not in valda:
            continue
        if getattr(fn, "behover_fjolar", False):
            kontroller.extend(fn(dokument, fjolar=fjolar))
        else:
            kontroller.extend(fn(dokument))
    if fjolar_skal and (valda is None or "S8" in valda):
        kontroller.append(jamforelse._overgripande("Jämförelsen med fjolårets årsredovisning", fjolar_skal))
    rak = frozenset(_rakningstabeller(dokument)) if notnummer_gront else frozenset()
    celler = _avprickning(dokument, kontroller, fjolar, fjolar_skal, rak)
    antal = Counter(k["status"] for k in kontroller)
    anmarkningar = []
    if fjolar and (dokument.get("enhet") or "kr") != (fjolar.get("enhet") or "kr"):
        anmarkningar.append(f"årets årsredovisning redovisar i {dokument.get('enhet') or 'kr'}, fjolårets i "
                            f"{fjolar.get('enhet') or 'kr'}; jämförelsetalen räknades om till den grövre enheten "
                            "och en enhets avrundning godtogs")
    decimaler = list(dict.fromkeys(re.split(r":| räknad | mot ", k["text"].removeprefix("Flerårsöversikt: "))[0]
                                   for k in kontroller
                                   if k.get("decimaler") and k["status"] == "stammer"))
    if decimaler:
        anmarkningar.append(f"olika många decimaler i {', '.join(decimaler)}; skillnaden är bara avrundning och "
                            "räknas som stämmer")
    beloppstatus = Counter(c["status"] for c in celler)
    ut = {
        "schema": "kontroller/1",
        "kalla": dokument["kalla"],
        "fjolar": fjolar["kalla"] if fjolar else None,
        "fjolar_ej_last": fjolar_skal,
        "kontroller": kontroller,
        "belopp": celler,
        "anmarkningar": anmarkningar,
        "enheter": enheter.for_rapporten(dokument),
        "sammanfattning": {
            "kontroller": dict(antal),
            "avvikelser": antal.get("avviker", 0),
            "belopp_totalt": len(celler),
            # avprickade är det gamla måttet (issue #21, PLAN.md avsnitt 2): prövade och bara i summa tillsammans
            "belopp_avprickade": beloppstatus.get("stammer", 0) + beloppstatus.get("bara_i_summa", 0),
            "belopp_provade": beloppstatus.get("stammer", 0),
            "belopp_bara_i_summa": beloppstatus.get("bara_i_summa", 0),
            "belopp_avviker": beloppstatus.get("avviker", 0),
            "belopp_ej_kontrollerade": beloppstatus.get("ej_kontrollerad", 0),
        },
    }
    if notnummer_gront:
        notrader = _notmarkering(dokument, kontroller, rak)
        ut["notmarkering"] = notrader
        ut["sammanfattning"]["belopp_notkopplade"] = beloppstatus.get("notkopplad", 0)
        ut["sammanfattning"]["notnummer_garna"] = sum(1 for x in notrader["rader"] if x["status"] == "stammer")
        ut["sammanfattning"]["notnummer_totalt"] = len(notrader["rader"])
    return ut
