"""Bygger pluginet som en zip-fil att dela med slutanvändare, på samma sätt som det gamla pluginet
granskningsstod-arsredovisning delades ut.

Zippen har pluginet överst (.claude-plugin/, commands/, skills/) och programkoden inuti skillens mapp, så att
skillen fungerar för sig själv. Användaren laddar upp zippen i Claude och behöver varken terminal, Python-installation
eller GitHub; körmiljön i Claude måste ha pypdf och openpyxl (det gamla pluginet krävde samma sak).

Användning:
    python verktyg/bygg_plugin.py [utmapp]     (standard: dist/)

Resultatet är utmapp/sifferkontroll-arsredovisning-<version>.zip. Mappen dist/ är undantagen i .gitignore.
"""
import json
import sys
import zipfile
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
HOPPA_OVER = {"__pycache__", ".pytest_cache"}


def _filer(mapp):
    for f in sorted(Path(mapp).rglob("*")):
        if f.is_file() and not HOPPA_OVER.intersection(f.parts) and f.suffix != ".pyc":
            yield f


def bygg(utmapp=ROT / "dist"):
    manifest = json.loads((ROT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    utmapp = Path(utmapp)
    utmapp.mkdir(parents=True, exist_ok=True)
    zipfil = utmapp / f"{manifest['name']}-{manifest['version']}.zip"
    innehall = [(ROT / ".claude-plugin" / "plugin.json", ".claude-plugin/plugin.json")]
    for mapp in ("commands", "skills"):
        innehall += [(f, f.relative_to(ROT).as_posix()) for f in _filer(ROT / mapp)]
    innehall += [(f, "skills/sifferkontroll/" + f.relative_to(ROT).as_posix()) for f in _filer(ROT / "sifferkontroll")]
    with zipfile.ZipFile(zipfil, "w", zipfile.ZIP_DEFLATED) as z:
        for kalla, namn in innehall:
            z.write(kalla, namn)
    return zipfil


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    zipfil = bygg(sys.argv[1] if len(sys.argv) > 1 else ROT / "dist")
    print(f"Pluginet är byggt: {zipfil}")
