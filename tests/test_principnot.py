"""Principnoten (issue #69): tal i noten om redovisnings- och värderingsprinciper är inga belopp och tas inte med.
Det fiktiva testbolaget HAN-REN. Inga verkliga årsredovisningar används."""
from conftest import text

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BREDD = 113  # högerkanten för årets kolumn i HAN-REN:s noter


def _rad(namn, belopp):
    return namn + " " * (BREDD - len(namn) - len(belopp)) + belopp + "\n"


# Rader som en tabell: etikett och ett tal i beloppskolumnen (avskrivningstid, procent, ett restvärde).
TAL = _rad("Byggnader, avskrivningstid i år", "25") + _rad("Inventarier, avskrivning per år i procent", "20") \
    + _rad("Restvärde inventarier", "1 500 000")
RAD = "Inventarier, verktyg och installationer skrivs av över 5 år.\n"


def _kor(tmp_path, t):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    return dok, kontroller.kor(dok)


def test_tal_i_principnoten_ger_inga_belopp(tmp_path):
    assert RAD in HAN
    _, bas = _kor(tmp_path, HAN)
    dok, med = _kor(tmp_path, HAN.replace(RAD, RAD + TAL, 1))
    assert med["sammanfattning"] == bas["sammanfattning"]
    assert len(med["belopp"]) == len(bas["belopp"])
    assert not any(t["not"] == "1" for a in dok["avsnitt"] for t in a["tabeller"])


def test_testet_ser_talen_utan_filtret(tmp_path, monkeypatch):
    from sifferkontroll.konvertering import motor
    monkeypatch.setattr(motor, "ar_principnot", lambda rubrik: False)
    _, bas = _kor(tmp_path, HAN)
    _, med = _kor(tmp_path, HAN.replace(RAD, RAD + TAL, 1))
    assert med["sammanfattning"]["belopp_totalt"] > bas["sammanfattning"]["belopp_totalt"]


def test_rubriken_avgor_inte_numret(tmp_path):
    t = HAN.replace("Not 1 Redovisningsprinciper", "Not 1 Redovisnings- och värderingsprinciper", 1)
    _, bas = _kor(tmp_path, t)
    _, med = _kor(tmp_path, t.replace(RAD, RAD + TAL, 1))
    assert med["sammanfattning"] == bas["sammanfattning"]


def test_ljusare_bla_och_teckenforklaring():
    r, g, b = (int(rapport.RANDIG[i:i + 2], 16) for i in (0, 2, 4))
    assert min(r, g, b) >= 0xC0  # ljus nog för svarta siffror, på skärm och i utskrift
