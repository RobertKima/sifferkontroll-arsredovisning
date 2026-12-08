import sys
from pathlib import Path

import pytest

ROT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

KORPUS = ROT / "tests" / "testkorpus"
BOLAG = ["k2-testpaket", "KON-REN", "HAN-REN", "FAS-REN", "HOL-REN"]
RENA = [(b, f) for b in BOLAG for f in ("arsredovisning_2026.txt", "fg_arsredovisning_2025.txt")
        if not (b == "k2-testpaket" and f == "arsredovisning_2026.txt")]  # testpaketets år har ett planterat fel


@pytest.fixture
def kor(tmp_path):
    """Kör hela kedjan på en text i layoutläge. Returnerar (dokument, resultat)."""
    from sifferkontroll import kontroller
    from sifferkontroll.inlasning import las
    from sifferkontroll.konvertering import konvertera

    def _kor(text, namn="ar.txt"):
        p = tmp_path / namn
        p.write_text(text, encoding="utf-8")
        dok = konvertera(las(p))
        return dok, kontroller.kor(dok)

    return _kor


def text(bolag, fil):
    return (KORPUS / bolag / fil).read_text(encoding="utf-8")
