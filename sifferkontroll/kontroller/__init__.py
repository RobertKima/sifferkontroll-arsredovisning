"""Sifferkontrollerna. Alla körs på dokument/1 och är deterministiska: samma dokument ger samma svar.

Status per kontroll: "stammer", "avviker" (med beräknat värde och differens) eller "kan_ej_kontrolleras" (med skäl).
"""
from collections import Counter

from . import balans, summor

KONTROLLER = {"S1": summor.kontrollera, "S2": balans.kontrollera}


def _avprickning(dokument, kontroller):
    """Status per belopp: "stammer" när beloppet ingår i en kontroll som stämmer (som summa eller del av den),
    "avviker" när det är summan i en kontroll som avviker, annars "ej_kontrollerad"."""
    status = {}
    for k in kontroller:
        if k["kontroll"] != "S1" and k["kontroll"] != "S2":
            continue
        nyckel = (k["tabell"], k["rad"], k["kolumn"])
        if k["status"] == "avviker":
            status[nyckel] = "avviker"
        elif k["status"] == "stammer":
            status.setdefault(nyckel, "stammer")
            for rnr in k.get("rader", []):
                status.setdefault((k["tabell"], rnr, k["kolumn"]), "stammer")
            if "mot" in k:
                status.setdefault((k["mot"]["tabell"], k["mot"]["rad"], k["kolumn"]), "stammer")
    celler = []
    for a in dokument["avsnitt"]:
        if not a.get("kontrolleras"):
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                for c in r.get("celler", []):
                    if c["varde"] is None and not c["osaker"]:
                        continue
                    s = status.get((t["id"], r["nr"], c["kolumn"]), "ej_kontrollerad")
                    celler.append({"avsnitt": a["id"], "avsnittstyp": a["typ"], "tabell": t["id"], "rad": r["nr"],
                                   "sida": r["sida"], "text": r["text"], "kolumn": c["kolumn"], "belopp": c["text"],
                                   "status": s})
    return celler


def kor(dokument, valda=None):
    kontroller = []
    for kod, fn in KONTROLLER.items():
        if valda is None or kod in valda:
            kontroller.extend(fn(dokument))
    celler = _avprickning(dokument, kontroller)
    antal = Counter(k["status"] for k in kontroller)
    beloppstatus = Counter(c["status"] for c in celler)
    return {
        "schema": "kontroller/1",
        "kalla": dokument["kalla"],
        "kontroller": kontroller,
        "belopp": celler,
        "sammanfattning": {
            "kontroller": dict(antal),
            "avvikelser": antal.get("avviker", 0),
            "belopp_totalt": len(celler),
            "belopp_avprickade": beloppstatus.get("stammer", 0),
            "belopp_avviker": beloppstatus.get("avviker", 0),
            "belopp_ej_kontrollerade": beloppstatus.get("ej_kontrollerad", 0),
        },
    }
