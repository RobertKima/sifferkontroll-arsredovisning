"""Mutationsspärr: ändrar ett belopp i taget i varje årsredovisning i testbanken och ser om kontrollerna larmar.

    python verktyg/mutation.py <testbank> [--facit <fil>] [--skriv-facit <fil>] [--lista]

Regressionsspärren (regress.py) mäter hur många belopp som prickas av. Den här mäter om avprickningen betyder något:
ett belopp som är grönt ska ge en avvikelse när det ändras. Varje belopp i det inlästa dokumentet ändras med +100 och
med +3 enheter, kontrollerna körs om, och ändringen räknas som upptäckt när minst en ny avvikelse uppstår. Fjolårets
fil ändras inte.

Testbanken är samma mapp som för regress.py (UTANFÖR repot): <namn>.ar.pdf och, om den finns, <namn>.fg.pdf. Par vars
årsfil är skannad hoppas över. Facit är en json-fil skriven med --skriv-facit; utan --facit används den nyaste
mutation-*.json i testbanken.

En fil är SÄMRE när fler avprickade belopp än i facit kan ändras utan larm, för någon av de två ändringarna.
Slutkod 0 när ingen fil är sämre, 1 annars, 2 när testbanken eller facit saknas. --lista skriver ut de avprickade
belopp som kan ändras med +100 utan larm.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ANDRINGAR = (100, 3)
AVPRICKAD = ("stammer", "bara_i_summa")


def _avvikelser(res):
    return Counter((k["kontroll"], k.get("avsnitt"), k.get("tabell"), k.get("rad"), k.get("kolumn"), k["text"])
                   for k in res["kontroller"] if k["status"] == "avviker")


def mat(dok, fjol, kor):
    """Mäter ett dokument: {"avprickade": n, "ej_upptackta": {"100": n, "3": n}, "missar": [...]}. kor är
    kontroller.kor. Dokumentet återställs efter varje ändring."""
    bas = kor(dok, fjolar=fjol)
    status = {(b["avsnitt"], b["tabell"], b["rad"], b["kolumn"]): b["status"] for b in bas["belopp"]}
    bas_avv = _avvikelser(bas)
    ut = {"avprickade": 0, "ej_upptackta": {str(d): 0 for d in ANDRINGAR}, "missar": []}
    for a in dok["avsnitt"]:
        for t in a.get("tabeller", []):
            for r in t["rader"]:
                for c in r.get("celler", []):
                    v = c.get("varde")
                    if not isinstance(v, (int, float)) or \
                            status.get((a["id"], t["id"], r["nr"], c["kolumn"])) not in AVPRICKAD:
                        continue
                    ut["avprickade"] += 1
                    for d in ANDRINGAR:
                        c["varde"] = v + d
                        try:
                            upptackt = bool(_avvikelser(kor(dok, fjolar=fjol)) - bas_avv)
                        finally:
                            c["varde"] = v
                        if not upptackt:
                            ut["ej_upptackta"][str(d)] += 1
                            if d == ANDRINGAR[0]:
                                ut["missar"].append(f"{a['typ']}, sida {r.get('sida')}: {r['text'] or '(summarad)'}, "
                                                    f"kolumn {c['kolumn'] + 1}")
    return ut


def bedom(facit, nu):
    """("sämre" | "bättre" | "lika" | "ny", skäl)."""
    if facit is None:
        return "ny", "finns inte i facit"
    skal = [f"+{d}: {facit['ej_upptackta'][d]} -> {nu['ej_upptackta'][d]} ej upptäckta"
            for d in nu["ej_upptackta"] if facit["ej_upptackta"].get(d) != nu["ej_upptackta"][d]]
    if not skal:
        return "lika", ""
    samre = any(nu["ej_upptackta"][d] > facit["ej_upptackta"].get(d, 0) for d in nu["ej_upptackta"])
    return ("sämre" if samre else "bättre"), "; ".join(skal)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("testbank")
    ap.add_argument("--facit")
    ap.add_argument("--skriv-facit", help="skriv utfallet hit som nytt facit (gör det först när utfallet är granskat)")
    ap.add_argument("--lista", action="store_true", help="skriv ut de avprickade belopp som kan ändras utan larm")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(REPO))
    from sifferkontroll import kontroller
    from sifferkontroll.__main__ import _dokument

    bank = Path(a.testbank)
    arets = sorted(bank.glob("*.ar.pdf"))
    if not arets:
        print(f"Inga filer som heter <namn>.ar.pdf i {bank}.")
        return 2
    facitfil = Path(a.facit) if a.facit else max(bank.glob("mutation-*.json"), default=None,
                                                 key=lambda p: p.stat().st_mtime)
    facit = json.loads(facitfil.read_text(encoding="utf-8"))["filer"] if facitfil and facitfil.exists() else None
    if facit is None and not a.skriv_facit:
        print(f"Inget facit i {bank}. Skriv ett med --skriv-facit.")
        return 2
    utfall, samre = {}, 0
    for ar in arets:
        namn = ar.name[: -len(".ar.pdf")]
        dok = _dokument(str(ar), None, [], [])
        if dok is None:
            print(f"{namn:16} hoppas över (skannad)")
            continue
        fg = bank / f"{namn}.fg.pdf"
        fjol = _dokument(str(fg), None, [], []) if fg.exists() else None
        nu = mat(dok, fjol, kontroller.kor)
        utfall[namn] = {k: nu[k] for k in ("avprickade", "ej_upptackta")}
        dom, skal = bedom((facit or {}).get(namn), nu) if facit is not None else ("ny", "")
        samre += dom == "sämre"
        ej = nu["ej_upptackta"]
        print(f"{namn:16} {dom:7} {nu['avprickade']:4} avprickade, ej upptäckta: "
              + ", ".join(f"+{d}: {ej[d]}" for d in ej) + (f"   {skal}" if skal else ""), flush=True)
        if a.lista:
            for m in nu["missar"]:
                print(f"    {m}")
    if a.skriv_facit:
        version = re.search(r'__version__\s*=\s*"([^"]+)"', (REPO / "sifferkontroll" / "__init__.py").read_text())
        Path(a.skriv_facit).write_text(json.dumps({"version": version.group(1) if version else None, "filer": utfall},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Facit skrivet till {a.skriv_facit}.")
    if facit is not None:
        print(f"{samre} av {len(utfall)} filer är sämre än facit." if samre else
              f"Ingen av {len(utfall)} filer är sämre än facit.")
    return 1 if samre else 0


if __name__ == "__main__":
    sys.exit(main())
