"""Kör sifferkontrollen på en årsredovisning.

Användning:
    python -m sifferkontroll <årsredovisning.pdf|.xlsx|.txt> [--dokument dokument.json] [--ut kontroller.json]

Slutkod 0: inga avvikelser. 1: minst en avvikelse. 3: filen gick inte att läsa (orsaken skrivs ut).
"""
import argparse
import json
import sys
from pathlib import Path

from . import kontroller
from .belopp import formatera
from .inlasning import LasFel, las
from .konvertering import konvertera


def sammanfattning(dok, res):
    s = res["sammanfattning"]
    rader = [f"{Path(dok['kalla']).name}: {dok.get('bolag') or 'okänt bolag'}"
             f"{', ' + dok['orgnr'] if dok.get('orgnr') else ''}"
             f"{', räkenskapsår ' + dok['rakenskapsar']['start'] + ' – ' + dok['rakenskapsar']['slut'] if dok.get('rakenskapsar') else ''}"]
    for lag in dok.get("lagningar", []):
        rader.append(lag)
    rader.append(f"Belopp: {s['belopp_totalt']}, avprickade {s['belopp_avprickade']}, avviker {s['belopp_avviker']}, "
                 f"ej kontrollerade {s['belopp_ej_kontrollerade']}.")
    for k in res["kontroller"]:
        if k["status"] == "avviker":
            rader.append(f"  AVVIKER {k['kontroll']} sida {k['sida']}: {k['text']} ({k.get('kolumnnamn') or 'kolumn ' + str(k['kolumn'] + 1)})"
                         f" står {formatera(k['angivet'])}, beräknat {formatera(k.get('beraknat'))}"
                         f" (differens {formatera(k.get('differens'))})")
    for k in res["kontroller"]:
        if k["status"] == "kan_ej_kontrolleras":
            rader.append(f"  KAN EJ KONTROLLERAS {k['kontroll']} sida {k['sida']}: {k['text']}: {k.get('orsak')}")
    for v in dok.get("varningar", []):
        rader.append(f"  VARNING sida {v['sida']}: {v['text']}")
    return "\n".join(rader)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="sifferkontroll", description="Sifferkontroll av en årsredovisning.")
    ap.add_argument("fil")
    ap.add_argument("--dokument", help="skriv det konverterade dokumentet (dokument/1) hit")
    ap.add_argument("--ut", help="skriv kontrollerna (kontroller/1) hit")
    a = ap.parse_args(argv)
    try:
        dok = konvertera(las(a.fil))
    except LasFel as e:
        print(f"Filen går inte att läsa ({e.kod}): {e.text}")
        return 3
    res = kontroller.kor(dok)
    if a.dokument:
        Path(a.dokument).write_text(json.dumps(dok, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.ut:
        Path(a.ut).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(sammanfattning(dok, res))
    return 1 if res["sammanfattning"]["avvikelser"] else 0


if __name__ == "__main__":
    sys.exit(main())
