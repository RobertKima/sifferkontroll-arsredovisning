"""Avrundningstoleransen i summor (tkr och mkr). Varje rad och summan är avrundade var för sig, så skillnaden är
mindre än (antal rader + 1) / 2 enheter. Förut godtogs en enhet per rad, och en summa av två rader fick avvika 2 tkr.
Påhittade belopp."""
import pytest

from sifferkontroll.kontroller.gemensamt import summatolerans
from sifferkontroll.kontroller.summor import kontrollera_tabell


@pytest.mark.parametrize("antal, tol", [(1, 1), (2, 1), (3, 1), (4, 2), (5, 2), (6, 3), (7, 3)])
def test_tolerans_per_antal_rader(antal, tol):
    assert summatolerans(1, antal) == tol
    assert summatolerans(0, antal) == 0


def _tabell(enhet, *rader):
    ut = []
    for nr, (text, varde, fjol) in enumerate(rader, 1):
        ut.append({"nr": nr, "sida": 1, "radnr": nr, "typ": "belopp", "text": text, "not": None,
                   "summaord": "stark" if text.startswith("Summa") else None,
                   "celler": [{"kolumn": 0, "text": str(varde), "varde": varde, "osaker": False},
                              {"kolumn": 1, "text": str(fjol), "varde": fjol, "osaker": False}]})
    return {"id": "t1", "rubrik": None, "not": None, "enhet": enhet, "notkolumn": False,
            "kolumner": [{"index": 0, "namn": "2026"}, {"index": 1, "namn": "2025"}], "rader": ut}


def _summa(enhet, summa, *poster):
    avsnitt = {"id": "a1", "typ": "balansrakning", "rubrik": "Balansräkning", "sidor": [1]}
    # Jämförelsekolumnen går jämnt ut, så att raderna summan omfattar är givna också när årets kolumn avviker.
    t = _tabell(enhet, *[(f"Post {i}", v, v) for i, v in enumerate(poster, 1)], ("Summa poster", summa, sum(poster)))
    return next(k for k in kontrollera_tabell(avsnitt, t) if k["text"] == "Summa poster" and k["kolumn"] == 0)


def test_tva_rader_i_tkr_far_avvika_en_enhet():
    assert _summa("tkr", 301, 100, 200)["status"] == "stammer"
    assert _summa("tkr", 302, 100, 200)["status"] == "avviker"


def test_fyra_rader_i_tkr_far_avvika_tva_enheter():
    assert _summa("tkr", 1002, 100, 200, 300, 400)["status"] == "stammer"
    assert _summa("tkr", 1003, 100, 200, 300, 400)["status"] == "avviker"


def test_kronor_har_ingen_tolerans():
    assert _summa("kr", 301, 100, 200)["status"] == "avviker"
