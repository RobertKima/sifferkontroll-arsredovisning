"""Excel-rapporten och kommandoraden."""
import pytest
from conftest import KORPUS
from openpyxl import load_workbook

from sifferkontroll import kontroller, rapport
from sifferkontroll.__main__ import main
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

AR = KORPUS / "k2-testpaket" / "arsredovisning_2026.txt"
FJOL = KORPUS / "k2-testpaket" / "fg_arsredovisning_2025.txt"
FARG = {"stammer": rapport.GRON, "avviker": rapport.ROD, "ej_kontrollerad": rapport.GRA,
        "bara_i_summa": rapport.RANDIG}


@pytest.fixture(scope="module")
def testpaket(tmp_path_factory):
    dok, fjol = konvertera(las(AR)), konvertera(las(FJOL))
    res = kontroller.kor(dok, fjolar=fjol)
    p = rapport.skriv(dok, res, tmp_path_factory.mktemp("rapport") / "rapport.xlsx")
    return dok, res, load_workbook(p)


def test_flikar_och_utkast(testpaket):
    _, _, wb = testpaket
    assert wb.sheetnames == ["Översikt", "Årsredovisning", "Kontroller"]
    for ws in wb.worksheets:
        assert ws["A1"].value.startswith("UTKAST")
        assert "revisionsuppfattning" in ws["A1"].value


def test_oversikten_har_antalen(testpaket):
    _, res, wb = testpaket
    ws = wb["Översikt"]
    varden = {ws.cell(row=r, column=1).value: ws.cell(row=r, column=3).value for r in range(1, 40)}
    s = res["sammanfattning"]
    assert varden["Belopp i årsredovisningen"] == s["belopp_totalt"]
    assert varden["Belopp som är prövade och stämmer"] == s["belopp_provade"]  # issue #43
    assert varden["Belopp bara i summa"] == s["belopp_bara_i_summa"]
    assert varden["Avprickade belopp tillsammans"] == s["belopp_avprickade"]
    assert varden["Belopp som avviker"] == s["belopp_avviker"] == 8
    assert varden["Belopp som inte kunde kontrolleras (helt)"] == s["belopp_ej_kontrollerade"]
    texter = [ws.cell(row=r, column=1).value for r in range(1, ws.max_row + 1)]
    assert "Kontroller som avviker (8)" in texter and "Kontroller som inte kunde göras (1)" in texter
    assert any(t and t.startswith("Listorna nedan räknar kontroller, inte belopp") for t in texter)


def test_varje_belopp_har_fargen_for_sin_status(testpaket):
    dok, res, wb = testpaket
    ws = wb["Årsredovisning"]
    sett = {}
    for row in ws.iter_rows(min_row=4):
        for c in row:
            if c.fill.fgColor.rgb and c.fill.fgColor.rgb[-6:] in FARG.values() and c.column >= 4:
                sett[c.fill.fgColor.rgb[-6:]] = sett.get(c.fill.fgColor.rgb[-6:], 0) + 1
                if c.fill.fgColor.rgb[-6:] == rapport.ROD:
                    assert any(x in c.comment.text for x in ("beräknat", "i fjolårets årsredovisning",  # #93
                                                             "finns inte i årsredovisningen"))
                if c.fill.fgColor.rgb[-6:] == rapport.GRA:
                    assert c.comment.text.startswith(("Ej kontrollerat:", "Ej helt kontrollerat:"))  # issue #45
    s = res["sammanfattning"]
    assert sett.get(rapport.GRON, 0) == s["belopp_provade"]  # issue #43: termer i summor har egen markering
    assert sett.get(rapport.RANDIG, 0) == s["belopp_bara_i_summa"]
    assert sett.get(rapport.ROD, 0) == s["belopp_avviker"]
    assert sett.get(rapport.GRA, 0) == s["belopp_ej_kontrollerade"]


def test_avvikelserna_lankar_till_beloppet(testpaket):
    _, _, wb = testpaket
    ws = wb["Översikt"]
    lankar = [ws.cell(row=r, column=3).hyperlink for r in range(1, ws.max_row + 1)
              if ws.cell(row=r, column=3).hyperlink]
    assert len(lankar) == 8  # 6 avvikelser och 2 som inte kunde kontrolleras gäller en cell i årets fil
    ref = lankar[0].location or lankar[0].target
    flik, cell = ref.lstrip("#").split("!")
    assert flik == "'Årsredovisning'"
    assert wb["Årsredovisning"][cell].value == -7760000


def test_kommandoraden_skriver_rapport(tmp_path, capsys):
    ut = tmp_path / "rapport.xlsx"
    kod = main([str(AR), "--fjolar", str(FJOL), "--rapport", str(ut)])
    assert kod == 1 and ut.exists()
    text = capsys.readouterr().out
    assert "AVVIKER S8" in text and "Rapport (utkast)" in text


def test_ren_fil_ger_slutkod_0(tmp_path):
    ar = KORPUS / "HAN-REN" / "arsredovisning_2026.txt"
    fjol = KORPUS / "HAN-REN" / "fg_arsredovisning_2025.txt"
    assert main([str(ar), "--fjolar", str(fjol), "--rapport", str(tmp_path / "r.xlsx")]) == 0


def test_fil_som_inte_gar_att_lasa(tmp_path):
    p = tmp_path / "x.docx"
    p.write_bytes(b"inte en arsredovisning")
    assert main([str(p)]) == 3
