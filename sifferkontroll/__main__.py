"""Kör sifferkontrollen på en årsredovisning.

Användning:
    python -m sifferkontroll <årsredovisning.pdf|.xlsx|.txt> [--fjolar <fjolårets årsredovisning>]
                             [--rapport rapport.xlsx] [--avlasning <mapp>] [--dokument dokument.json]
                             [--ut kontroller.json]

Har en pdf skannade sidor läses de av först (avlasning.py): körningen tar ut sidbilderna, skriver vilka läsningar
som behövs och slutar med slutkod 5. När läsningarna finns ger samma kommando kontrollen.

Slutkod 0: inga avvikelser. 1: minst en avvikelse. 3: filen gick inte att läsa (orsaken skrivs ut). 5: skannade
sidor behöver läsas av (vilka och hur skrivs ut).
"""
import argparse
import json
import sys
from pathlib import Path

from . import avlasning, kontroller, rapport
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
    for anm in res.get("anmarkningar", []):
        rader.append(f"Att notera: {anm}.")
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


def _dokument(fil, bas, saknas):
    """dokument/1 för filen. Har den skannade sidor utan färdig avläsning läggs de till i saknas och None returneras."""
    inl = las(fil)
    if not inl.skannade_sidor:
        return konvertera(inl)
    mapp = avlasning.mapp_for(fil, bas)
    upp = avlasning.forbered(inl, mapp)
    kvar = avlasning.saknade(upp, mapp)
    if kvar:
        saknas.append((fil, mapp, upp, kvar))
        return None
    return avlasning.konvertera_med_avlasning(inl, mapp)


def _skannade(saknas):
    rader = []
    for fil, mapp, upp, kvar in saknas:
        sidor = sorted({s for s, _, _ in kvar})
        rader.append(f"SKANNADE SIDOR: {Path(fil).name} har {len(sidor)} skannade sidor som måste läsas av innan "
                     "kontrollen kan köras.")
        rader.append(f"Mapp: {mapp.resolve()}")
        rader.append("Läs av varje sidbild två gånger, oberoende av varandra, enligt \"instruktion\" i uppdrag.json i "
                     "mappen, och skriv läsningarna till filerna nedan (i samma mapp):")
        bild = {s["sida"]: s for s in upp["sidor"]}
        for s in sidor:
            b = bild[s]
            filer = ", ".join(p.name for sida, _, p in kvar if sida == s)
            rader.append(f"  sida {s}: {b['bild']} (inzoomat: {', '.join(b['halvor'])}) -> {filer}")
        for f in upp["fel"]:
            rader.append(f"  sida {f['sida']}: sidbilden kunde inte tas ut ({f['orsak']}); sidan kontrolleras inte.")
    rader.append("Kör sedan samma kommando igen.")
    return "\n".join(rader)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="sifferkontroll", description="Sifferkontroll av en årsredovisning.")
    ap.add_argument("fil")
    ap.add_argument("--fjolar", help="fjolårets årsredovisning, för kontrollen av jämförelsetalen (S8)")
    ap.add_argument("--rapport", help="skriv Excel-rapporten (utkast) hit")
    ap.add_argument("--avlasning", help="mapp för avläsningen av skannade sidor (standard: filens egen mapp)")
    ap.add_argument("--dokument", help="skriv det konverterade dokumentet (dokument/1) hit")
    ap.add_argument("--ut", help="skriv kontrollerna (kontroller/1) hit")
    a = ap.parse_args(argv)
    try:
        saknas = []
        dok = _dokument(a.fil, a.avlasning, saknas)
        fjol = _dokument(a.fjolar, a.avlasning, saknas) if a.fjolar else None
    except LasFel as e:
        print(f"Filen går inte att läsa ({e.kod}): {e.text}")
        return 3
    if saknas:
        print(_skannade(saknas))
        return 5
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
