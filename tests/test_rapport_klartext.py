"""Rapporten i klartext (issue #3): kommentaren säger vilken kontroll det är och vad beloppet jämfördes med, utan
kontrollkoderna S1–S9. Koderna är utvecklarens arbetsnamn och finns kvar i kontroller/1, inte i Excel."""
import re

import pytest
from conftest import KORPUS, text
from openpyxl import load_workbook

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

KOD = re.compile(r"\bS\d{1,2}\b")  # alla koder, också de som kommer senare (S13 kom med issue #92)
ETIKETT = "Skulder som förfaller senare än fem år efter balansdagen"


def _rapport(tmp_path, ar, fjol):
    p, f = tmp_path / "ar.txt", tmp_path / "fjol.txt"
    p.write_text(ar, encoding="utf-8")
    f.write_text(fjol, encoding="utf-8")
    dok = konvertera(las(p))
    res = kontroller.kor(dok, fjolar=konvertera(las(f)))
    return res, load_workbook(rapport.skriv(dok, res, tmp_path / "rapport.xlsx"))


@pytest.fixture(scope="module")
def testpaket(tmp_path_factory):
    return _rapport(tmp_path_factory.mktemp("k2"), text("k2-testpaket", "arsredovisning_2026.txt"),
                    text("k2-testpaket", "fg_arsredovisning_2025.txt"))


@pytest.fixture(scope="module")
def han(tmp_path_factory):
    return _rapport(tmp_path_factory.mktemp("han"), text("HAN-REN", "arsredovisning_2026.txt"),
                    text("HAN-REN", "fg_arsredovisning_2025.txt"))


def _cell(wb, radtext, kolumn):
    ws = wb["Årsredovisning"]
    rad = next(r for r in ws.iter_rows(min_row=4) if r[1].value == radtext)
    return rad[rapport.FORSTA_BELOPPSKOLUMN - 1 + kolumn]


def _farg(c):
    return (c.fill.fgColor.rgb or "")[-6:]


def test_alla_kontroller_har_ett_namn_i_klartext():
    assert set(rapport.KONTROLLNAMN) == set(kontroller.KONTROLLER)  # S9 kom i 0.3.5, S10 med issue #48, S11 med issue #70
    for namn in rapport.KONTROLLNAMN.values():
        assert namn[0].isupper() and not KOD.search(namn), namn


@pytest.mark.parametrize("fixture", ["testpaket", "han"])
def test_ingen_kontrollkod_syns_i_excel(fixture, request):
    _, wb = request.getfixturevalue(fixture)
    for ws in wb.worksheets:
        for rad in ws.iter_rows():
            for c in rad:
                for t in (c.value, c.comment.text if c.comment else None):
                    assert not (isinstance(t, str) and KOD.search(t)), (ws.title, c.coordinate, t)


def test_kontroll_faltet_behaller_koderna(testpaket):
    res, _ = testpaket
    assert {k["kontroll"] for k in res["kontroller"]} <= set(rapport.KONTROLLNAMN)
    assert any(k["kontroll"] == "S8" for k in res["kontroller"])


@pytest.mark.parametrize("fixture", ["testpaket", "han"])
def test_kommentaren_borjar_med_kontrollens_namn(fixture, request):
    _, wb = request.getfixturevalue(fixture)
    namn = tuple(rapport.KONTROLLNAMN.values())
    sett = set()
    for rad in wb["Årsredovisning"].iter_rows(min_row=4, min_col=rapport.FORSTA_BELOPPSKOLUMN):
        for c in rad:
            if _farg(c) in (rapport.GRON, rapport.ROD):
                assert c.comment, (c.coordinate, c.value)  # också gröna belopp säger vad som prövades
                assert c.comment.text.startswith(namn), c.comment.text
                sett.add(_farg(c))
            elif _farg(c) == rapport.GRA:
                assert c.comment.text.startswith(("Ej kontrollerat:", "Ej helt kontrollerat:"))  # issue #45
    assert rapport.GRON in sett


def test_gront_jamforelsetal_sager_vad_det_jamfordes_med(han):
    """Annas fråga: vad jämfördes beloppet i skuldnoten med när det blev grönt?"""
    c = _cell(han[1], ETIKETT, 1)
    assert c.value == 250000 and _farg(c) == rapport.GRON
    assert c.comment.text.startswith("Jämförelse med fjolårets årsredovisning")
    assert f"Samma som i fjolårets årsredovisning, {ETIKETT}, sida 6: 250 000." in c.comment.text


def test_arets_belopp_far_inte_fjolarets_forklaring(han):
    """Årets belopp på samma rad prövas inte mot fjolåret och ska inte se ut att ha gjort det."""
    c = _cell(han[1], ETIKETT, 0)
    assert _farg(c) == rapport.GRA and "fjolår" not in c.comment.text


def test_avvikande_jamforelsetal_visar_fjolarets_belopp(testpaket):
    c = _cell(testpaket[1], "Kundfordringar", 1)
    assert _farg(c) == rapport.ROD
    t = c.comment.text
    assert t.startswith("Jämförelse med fjolårets årsredovisning")
    assert "Står 1 100 000, i fjolårets årsredovisning 1 080 000" in t  # issue #93
    assert "I fjolårets årsredovisning, Kundfordringar, sida 4: 1 080 000." in t


def test_belopp_bara_i_summa_sager_vilken_summa(han):
    """Ett belopp som bara ingår i en summa som stämmer säger vilken summa, och att det inte är prövat mot något
    annat. Förr var det grönt (issue #43)."""
    res, wb = han
    inkop = next(b for b in res["belopp"] if b["text"] == "Inköp" and b["kolumn"] == 0)
    assert inkop["status"] == "bara_i_summa"
    t = _cell(wb, "Inköp", 0).comment.text
    assert t.startswith("Bara i summa: ingår i") and "som stämmer" in t, t
    assert "Beloppet är inte prövat mot något annat." in t


def test_kod_i_skalet_byts_mot_namnet(tmp_path):
    """Skälet står först och det som stämde efter, utan kontrollkoder (issue #45). Förr: "Ej kontrollerat: stämmer
    i notens summa, men inte allt kunde kontrolleras: ..."."""
    fjol = text("HAN-REN", "fg_arsredovisning_2025.txt").replace(
        "Not 3 Inventarier, verktyg och installationer", "Not 3 Maskiner och andra tekniska anläggningar", 1)
    _, wb = _rapport(tmp_path, text("HAN-REN", "arsredovisning_2026.txt"), fjol)
    c = _cell(wb, "Inköp", 1)
    assert _farg(c) == rapport.GRA
    assert c.comment.text.startswith("Ej helt kontrollerat: noten finns inte i fjolårets årsredovisning")
    assert c.comment.text.endswith("\n\nDet här prövades och stämde: ingår i summan Utgående anskaffningsvärden.")
    assert "stämmer i" not in c.comment.text
