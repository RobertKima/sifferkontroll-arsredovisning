"""Regressionsspärr: kör en testbank med årsredovisningar och jämför utfallet med ett facit.

    python verktyg/regress.py <testbank> [--facit <fil>] [--skriv-facit <fil>]

Testbanken är en mapp UTANFÖR repot (verkliga årsredovisningar får aldrig läggas i git) med filer som heter
<namn>.ar.pdf (årets) och, om den finns, <namn>.fg.pdf (fjolårets). Facit är en json-fil med utfallet per namn från
en version som är granskad, skriven med --skriv-facit. Utan --facit används den nyaste facit-*.json i testbanken.

En fil är SÄMRE när färre belopp prickas av, när antalet avvikelser ändras eller när antalet belopp ändras. Fler
avprickade belopp med samma avvikelser är BÄTTRE. Ändrade avvikelser räknas alltid som sämre, också när de blir
färre: en avvikelse som försvinner kan vara ett fel som inte längre hittas, och ska granskas innan facit skrivs om.

Slutkod 0 när ingen fil är sämre, 1 annars, 2 när testbanken eller facit saknas.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FALT = ("belopp_totalt", "belopp_avprickade", "belopp_avviker", "avvikelser")


def kor(ar, fg):
    """Sammanfattningen för ett par, eller en text med felet."""
    with tempfile.TemporaryDirectory() as tmp:
        ut = Path(tmp) / "k.json"
        cmd = [sys.executable, "-m", "sifferkontroll", str(ar), "--ut", str(ut), "--avlasning", str(Path(tmp) / "avl")]
        if fg:
            # Banken har inga läsningar av skannade fjolårsfiler; utan flaggan skulle körningen vänta på dem (issue #94).
            cmd += ["--fjolar", str(fg), "--utan-avlasning-fjolar"]
        p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)
        if not ut.exists():
            return f"ingen sammanfattning (slutkod {p.returncode}): {p.stderr.strip()[-200:]}"
        s = json.loads(ut.read_text(encoding="utf-8"))["sammanfattning"]
        return {**{f: s[f] for f in FALT}, "kontroller": s["kontroller"]}


def bedom(facit, nu):
    """("sämre" | "bättre" | "lika" | "ny", skäl)."""
    if isinstance(nu, str):
        return "sämre", nu
    if facit is None:
        return "ny", "finns inte i facit"
    skal = [f"{f} {facit[f]} -> {nu[f]}" for f in FALT if facit[f] != nu[f]]
    if not skal:
        return "lika", ""
    samre = (nu["belopp_avprickade"] < facit["belopp_avprickade"] or nu["belopp_totalt"] != facit["belopp_totalt"]
             or nu["belopp_avviker"] != facit["belopp_avviker"] or nu["avvikelser"] != facit["avvikelser"])
    return ("sämre" if samre else "bättre"), "; ".join(skal)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("testbank")
    ap.add_argument("--facit")
    ap.add_argument("--skriv-facit", help="skriv utfallet hit som nytt facit (gör det först när utfallet är granskat)")
    a = ap.parse_args(argv)
    bank = Path(a.testbank)
    arets = sorted(bank.glob("*.ar.pdf"))
    if not arets:
        print(f"Inga filer som heter <namn>.ar.pdf i {bank}.")
        return 2
    facitfil = Path(a.facit) if a.facit else max(bank.glob("facit-*.json"), default=None, key=lambda p: p.stat().st_mtime)
    facit = json.loads(facitfil.read_text(encoding="utf-8"))["filer"] if facitfil and facitfil.exists() else None
    if facit is None and not a.skriv_facit:
        print(f"Inget facit i {bank}. Skriv ett med --skriv-facit.")
        return 2
    utfall, samre = {}, 0
    for ar in arets:
        namn = ar.name[: -len(".ar.pdf")]
        fg = bank / f"{namn}.fg.pdf"
        t = time.time()
        nu = kor(ar, fg if fg.exists() else None)
        t = time.time() - t
        utfall[namn] = nu
        dom, skal = bedom((facit or {}).get(namn), nu) if facit is not None else ("ny", "")
        samre += dom == "sämre"
        rad = nu if isinstance(nu, str) else f"{nu['belopp_avprickade']}/{nu['belopp_totalt']} avprickade, {nu['avvikelser']} avvikelser"
        print(f"{dom.upper():7s} {namn:16s} {t:4.1f} s  {rad}" + (f"  ({skal})" if skal and not isinstance(nu, str) else ""))
    for namn in sorted(set(facit or {}) - set(utfall)):
        print(f"SAKNAS  {namn:16s} finns i facit men inte i testbanken")
        samre += 1
    if a.skriv_facit:
        fel = [n for n, u in utfall.items() if isinstance(u, str)]
        if fel:
            print(f"Facit skrevs inte: {', '.join(fel)} gav ingen sammanfattning.")
            return 1
        version = re.search(r'__version__ = "([^"]+)"', (REPO / "sifferkontroll" / "__init__.py").read_text()).group(1)
        Path(a.skriv_facit).write_text(json.dumps({"version": version, "datum": time.strftime("%Y-%m-%d"),
                                                   "filer": utfall}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Facit skrivet: {a.skriv_facit}")
        return 0
    print(f"{samre} av {len(utfall)} filer är sämre än facit." if samre else f"Ingen av {len(utfall)} filer är sämre än facit.")
    return 1 if samre else 0


if __name__ == "__main__":
    sys.exit(main())
