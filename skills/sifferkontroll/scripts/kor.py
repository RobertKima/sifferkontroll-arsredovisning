"""Startar sifferkontrollen från Claude Code-pluginet. Räknar inget själv: allt görs av paketet sifferkontroll.

Användning:
    python kor.py <årets årsredovisning> [--fjolar <fjolårets årsredovisning>] [--rapport <rapport.xlsx>]

Utan --rapport skrivs rapporten bredvid årets fil som <namn>_sifferkontroll_UTKAST.xlsx.
Slutkod 0: inga avvikelser. 1: minst en avvikelse. 3: filen gick inte att läsa. 4: Python-paket saknas.
"""
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[3]  # pluginets rot, där paketet sifferkontroll ligger
sys.path.insert(0, str(ROT))


def _saknade_paket():
    saknas = []
    for namn in ("pypdf", "openpyxl"):
        try:
            __import__(namn)
        except ImportError:
            saknas.append(namn)
    return saknas


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.version_info < (3, 10):
        print(f"Sifferkontrollen kräver Python 3.10 eller senare (den här är {sys.version.split()[0]}).")
        return 4
    saknas = _saknade_paket()
    if saknas:
        print("Python-paket saknas: " + ", ".join(saknas) + ". Installera dem med:\n"
              f"    python -m pip install {' '.join(saknas)}")
        return 4
    args = list(sys.argv[1:] if argv is None else argv)
    if args and not args[0].startswith("-") and "--rapport" not in args:
        fil = Path(args[0])
        args += ["--rapport", str(fil.with_name(f"{fil.stem}_sifferkontroll_UTKAST.xlsx"))]
    from sifferkontroll.__main__ import main as kor
    return kor(args)


if __name__ == "__main__":
    sys.exit(main())
