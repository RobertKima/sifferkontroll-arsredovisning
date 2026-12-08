"""S2: summa tillgångar är lika med summa eget kapital och skulder, kolumn för kolumn.

I kronor ska de vara exakt lika. I tkr och mkr kan avrundning ge en skillnad på någon enhet; högst två enheter
blir "kan inte kontrolleras" med avrundning som skäl, inte en avvikelse.
"""
import re

from ..belopp import normalisera_namn

TILLGANGAR = re.compile(r"^summa tillgångar$")
EK_OCH_SKULDER = re.compile(r"^summa (?:eget kapital(?: avsättningar)? och skulder|skulder och eget kapital"
                            r"|eget kapital avsättningar och skulder)$")
AVRUNDNING = 2


def _hitta(dokument, monster):
    for a in dokument["avsnitt"]:
        if a["typ"] != "balansrakning":
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                if r["typ"] == "belopp" and monster.match(normalisera_namn(r["text"])):
                    return a, t, r
    return None


def kontrollera(dokument):
    t = _hitta(dokument, TILLGANGAR)
    e = _hitta(dokument, EK_OCH_SKULDER)
    if not t or not e:
        return []
    (a, tt, rt), (_, te, re_) = t, e
    tusental = tt.get("enhet") in ("tkr", "mkr")
    ek = {c["kolumn"]: c for c in re_["celler"]}
    ut = []
    for c in rt["celler"]:
        ki = c["kolumn"]
        k = {"kontroll": "S2", "avsnitt": a["id"], "avsnittstyp": "balansrakning", "tabell": tt["id"],
             "rad": rt["nr"], "sida": rt["sida"], "text": "Balansräkningen går ihop", "kolumn": ki,
             "kolumnnamn": next((x["namn"] for x in tt["kolumner"] if x["index"] == ki), None),
             "angivet": c["varde"], "mot": {"tabell": te["id"], "rad": re_["nr"], "sida": re_["sida"]}}
        motsv = ek.get(ki)
        if motsv is None:
            continue
        if c["osaker"] or motsv["osaker"] or c["varde"] is None or motsv["varde"] is None:
            ut.append(dict(k, status="kan_ej_kontrolleras", orsak="en av summorna kunde inte läsas säkert"))
            continue
        diff = c["varde"] - motsv["varde"]
        k.update(beraknat=motsv["varde"], differens=diff)
        if diff == 0:
            ut.append(dict(k, status="stammer"))
        elif tusental and abs(diff) <= AVRUNDNING:
            ut.append(dict(k, status="kan_ej_kontrolleras", orsak=f"skillnaden {diff} kan bero på avrundning"))
        else:
            ut.append(dict(k, status="avviker"))
    return ut
