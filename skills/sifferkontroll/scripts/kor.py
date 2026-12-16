"""Startar sifferkontrollen från skillen. Räknar inget själv: allt görs av paketet sifferkontroll.

Användning:
    python kor.py <årets årsredovisning> [--fjolar <fjolårets årsredovisning>] [--utan-avlasning-fjolar]
                  [--rapport <rapport.xlsx>] [--ai-kommentar]

Utan --rapport skrivs rapporten som <namn>_sifferkontroll_UTKAST.xlsx i
1. mappen i miljövariabeln SIFFERKONTROLL_UTMAPP, om den är satt;
2. /mnt/user-data/outputs, om den finns (Claude Chat: filer där kan laddas ner);
3. annars bredvid årets fil, eller i arbetsmappen om den mappen inte är skrivbar.

Skannade sidor läses av i mappen <namn>_avlasning i samma mapp som rapporten (se SKILL.md).

Är fjolårets fil skannad (eller har bara en signeringsstämpel i textlagret) läses den av utan att någon ber om det
(issue #94). Ingen rapport skrivs förrän fjolåret är avläst; när läsningarna är inlämnade ger samma kommando hela
kontrollen. Misslyckas avläsningen blir det slutkod 3 utan rapport. Med --utan-avlasning-fjolar läses fjolåret inte
av och S8 uteblir med ett skäl.

Slutkod 0: inga avvikelser. 1: minst en avvikelse (också när jämförelsen med fjolåret uteblev). 3: filen gick inte
att läsa eller läsas av (ingen rapport). 4: Python, ett paket eller sifferkontrollens programkod saknas. 5: skannade
sidor behöver läsas av (årets fil och/eller fjolårets; ingen rapport än). 6: klart och inga avvikelser, men utan
jämförelse med fjolåret eftersom fjolårets fil är skannad och --utan-avlasning-fjolar angavs. 7: en spärr stoppade
körningen (en inlämnad läsning har ändrats, eller rapporten eller avläsningen skulle hamna i ett git-repo).
"""
import os
import sys
from pathlib import Path

CHAT_UTMAPP = Path("/mnt/user-data/outputs")


def hitta_paketet():
    """Mappen som innehåller paketet sifferkontroll: närmast ovanför skriptet (pluginets rot), eller None."""
    for mapp in Path(__file__).resolve().parents:
        if (mapp / "sifferkontroll" / "__init__.py").is_file():
            return mapp
    return None


def _saknade_paket():
    saknas = []
    for namn in ("pypdf", "openpyxl"):
        try:
            __import__(namn)
        except ImportError:
            saknas.append(namn)
    return saknas


def _skrivbar(mapp):
    try:
        mapp.mkdir(parents=True, exist_ok=True)
        prov = mapp / ".sifferkontroll_prov"
        prov.write_bytes(b"")
        prov.unlink()
        return True
    except OSError:
        return False


def rapportmapp(arets_fil):
    if os.environ.get("SIFFERKONTROLL_UTMAPP"):
        return Path(os.environ["SIFFERKONTROLL_UTMAPP"])
    if CHAT_UTMAPP.is_dir():
        return CHAT_UTMAPP
    bredvid = Path(arets_fil).resolve().parent
    return bredvid if _skrivbar(bredvid) else Path.cwd()


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.version_info < (3, 10):
        print(f"Sifferkontrollen kräver Python 3.10 eller senare (den här är {sys.version.split()[0]}).")
        return 4
    rot = hitta_paketet()
    if rot is None:
        print("Sifferkontrollens programkod (mappen sifferkontroll) hittades inte ovanför skriptet. Installera hela "
              "pluginet, eller bygg skill-mappen för Claude Chat med verktyg/bygg_skill.py.")
        return 4
    sys.path.insert(0, str(rot))
    saknas = _saknade_paket()
    if saknas:
        print("Python-paket saknas: " + ", ".join(saknas) + ". Installera dem med:\n"
              f"    python -m pip install {' '.join(saknas)}")
        return 4
    args = list(sys.argv[1:] if argv is None else argv)
    if args and not args[0].startswith("-") and "--rapport" not in args:
        fil = Path(args[0])
        args += ["--rapport", str(rapportmapp(fil) / f"{fil.stem}_sifferkontroll_UTKAST.xlsx")]
    if args and not args[0].startswith("-") and "--avlasning" not in args:
        args += ["--avlasning", str(rapportmapp(Path(args[0])))]  # sidbilder och läsningar av skannade sidor
    from sifferkontroll.__main__ import main as kor
    return kor(args)


if __name__ == "__main__":
    sys.exit(main())
