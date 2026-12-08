"""Kör sifferkontrollen på en årsredovisning.

Användning:
    python -m sifferkontroll <årsredovisning.pdf|.xlsx|.txt> [--fjolar <fjolårets årsredovisning>]
                             [--rapport rapport.xlsx] [--dokument dokument.json] [--ut kontroller.json]

Slutkod 0: inga avvikelser. 1: minst en avvikelse. 3: filen gick inte att läsa (orsaken skrivs ut).
"""
import argparse
import json
import sys
from pathlib import Path

from . import kontroller, rapport
from .belopp import formatera
from .inlasning import LasFel, las
from .konvertering import konvertera


def _tal(k, falt):
    """Beloppet som det står; procent och nyckeltal med en decimal."""
    return formatera(k.get(falt), 1 if isinstance(k.get("angivet"), float) else None)


def _var(k):
    return f"sida {k['sida']}" if k.get("sida") else "fjolårets årsredovisning" if k.get("fjolar") else "dokumentet"


def sammanfattning(dok, res):
    s = res["sammanfattning"]
    rader = [f"{Path(dok['kalla']).name}: {dok.get('bolag') or 'okänt bolag'}"
             f"{', ' + dok['orgnr'] if dok.get('orgnr') else ''}"
             f"{', räkenskapsår ' + dok['rakenskapsar']['start'] + ' – ' + dok['rakenskapsar']['slut'] if dok.get('rakenskapsar') else ''}"]
    for lag in dok.get("lagningar", []):
        rader.append(lag)
    if res.get("fjolar"):
        rader.append(f"Jämförelsetalen kontrolleras mot {Path(res['fjolar']).name}.")
    rader.append(f"Belopp: {s['belopp_totalt']}, avprickade {s['belopp_avprickade']}, avviker {s['belopp_avviker']}, "
                 f"ej kontrollerade {s['belopp_ej_kontrollerade']}.")
    for k in res["kontroller"]:
        if k["status"] == "avviker":
            kol = k.get("kolumnnamn") or ("kolumn " + str(k["kolumn"] + 1) if k.get("kolumn") is not None else "")
            rader.append(f"  AVVIKER {k['kontroll']} {_var(k)}: {k['text']} ({kol})"
                         f" står {_tal(k, 'angivet')}, beräknat {_tal(k, 'beraknat')}"
                         f" (differens {_tal(k, 'differens')})")
    for k in res["kontroller"]:
        if k["status"] == "kan_ej_kontrolleras":
            kol = f" ({k['kolumnnamn']})" if k.get("kolumnnamn") else ""
            rader.append(f"  KAN EJ KONTROLLERAS {k['kontroll']} {_var(k)}: {k['text']}{kol}: {k.get('orsak')}")
    for v in dok.get("varningar", []):
        rader.append(f"  VARNING sida {v['sida']}: {v['text']}")
    return "\n".join(rader)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="sifferkontroll", description="Sifferkontroll av en årsredovisning.")
    ap.add_argument("fil")
    ap.add_argument("--fjolar", help="fjolårets årsredovisning, för kontrollen av jämförelsetalen (S8)")
    ap.add_argument("--rapport", help="skriv Excel-rapporten (utkast) hit")
    ap.add_argument("--dokument", help="skriv det konverterade dokumentet (dokument/1) hit")
    ap.add_argument("--ut", help="skriv kontrollerna (kontroller/1) hit")
    a = ap.parse_args(argv)
    try:
        dok = konvertera(las(a.fil))
        fjol = konvertera(las(a.fjolar)) if a.fjolar else None
    except LasFel as e:
        print(f"Filen går inte att läsa ({e.kod}): {e.text}")
        return 3
    res = kontroller.kor(dok, fjolar=fjol)
    if a.dokument:
        Path(a.dokument).write_text(json.dumps(dok, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.ut:
        Path(a.ut).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.rapport:
        rapport.skriv(dok, res, a.rapport)
    print(sammanfattning(dok, res))
    if a.rapport:
        print(f"Rapport (utkast): {Path(a.rapport).resolve()}")
    return 1 if res["sammanfattning"]["avvikelser"] else 0


if __name__ == "__main__":
    sys.exit(main())
