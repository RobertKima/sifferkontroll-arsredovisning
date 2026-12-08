"""Bygger en fristående skill-mapp för Claude Chat: skillen och sifferkontrollens programkod i samma mapp.

I Claude Code installeras hela pluginet och skriptet hittar programkoden i pluginets rot. I Claude Chat laddar var
och en upp en egen skill (Anpassa > Skills > Ladda upp), och då måste programkoden ligga i skillens mapp.

Användning:
    python verktyg/bygg_skill.py [utmapp]     (standard: dist/)

Resultatet är utmapp/sifferkontroll/ med SKILL.md, scripts/kor.py och paketet sifferkontroll/. Mappen dist/ är
undantagen i .gitignore.
"""
import shutil
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent


def bygg(utmapp=ROT / "dist"):
    mal = Path(utmapp) / "sifferkontroll"
    if mal.exists():
        shutil.rmtree(mal)
    shutil.copytree(ROT / "skills" / "sifferkontroll", mal, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROT / "sifferkontroll", mal / "sifferkontroll", ignore=shutil.ignore_patterns("__pycache__"))
    return mal


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    mal = bygg(sys.argv[1] if len(sys.argv) > 1 else ROT / "dist")
    print(f"Skill-mappen är byggd: {mal}")
