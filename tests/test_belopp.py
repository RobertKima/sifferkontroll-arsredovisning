import pytest

from sifferkontroll.belopp import formatera, tolka_falt
from sifferkontroll.konvertering.rader import tolka_rad


@pytest.mark.parametrize("text,varde", [
    ("1 234 567", 1234567), ("-3 900 000", -3900000), ("−45 000", -45000), ("– 1 000", None),
    ("(1 234)", -1234), ("–", 0), ("12", 12), ("47,6", 47.6), ("1234567", 1234567),
])
def test_tolka_falt(text, varde):
    t = tolka_falt(text)
    if varde is None:
        assert t["osaker"]
    else:
        assert t["varde"] == varde and not t["osaker"]


def test_flertydigt_belopp_ar_osakert():
    assert tolka_falt("1 23 456")["osaker"]


def test_hopskrivna_kolumner_gissas_inte():
    # "50 000 1 000 618" kan vara två belopp (50 000 och 1 000 618) eller tre (50 000, 1 000 och 618).
    r = tolka_rad(1, 1, "Belopp vid årets utgång      50 000 1 000 618")
    belopp = [f for f in r.falt if f.typ == "belopp"]
    assert len(belopp) == 1 and belopp[0].osaker and belopp[0].varde is None


def test_flera_noter_och_decimaltal():
    r = tolka_rad(1, 1, "Övriga externa kostnader     4, 5      -88 378      -89 634")
    assert [f.typ for f in r.falt] == ["text", "not", "belopp", "belopp"]
    r = tolka_rad(1, 1, "Soliditet (%)        47,6        52,5")
    assert [f.varde for f in r.falt[1:]] == [47.6, 52.5]


def test_formatera():
    assert formatera(-1234567) == "-1 234 567" and formatera(0) == "0" and formatera(None) == ""


@pytest.mark.parametrize("text,varde", [("1.234.567", 1234567), ("-1.234", -1234), ("(12.500)", -12500),
                                        ("22.386", 22386)])
def test_punkt_som_tusentalsavgransare(text, varde):
    f = tolka_falt(text)
    assert f["varde"] == varde and not f["osaker"]


@pytest.mark.parametrize("text", ["1.5", "31.12.2026", "1.234,5", "12.50", "1.2345"])
def test_punkt_som_inte_ar_tusental_lases_inte_som_belopp(text):
    assert tolka_falt(text)["varde"] is None
