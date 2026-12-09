"""Skälet först (issue #45). Ett belopp som ingår i flera kontroller, där någon stämmer och någon inte kunde göras
eller avviker, är inte avprickat. Kommentaren ska börja med varför, och det som prövades och stämde ska stå efter, som
en egen mening i klartext. Förr stod "stämmer i noten mot resultat- eller balansräkningen, men inte allt kunde
kontrolleras: ..." och läsaren tog den första satsen som verktygets slutsats.

Bara påhittade bolag och belopp: HAN-REN och k2-testpaketet i testkorpusen."""
import re

import pytest
from conftest import text
from openpyxl import load_workbook
from test_delnoter import _not7, _rad

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

KOD = re.compile(r"\bS[1-9]\b")
STRECK = ("–", "—")


def _kor(tmp_path, ar, fjol=None):
    p = tmp_path / "ar.txt"
    p.write_text(ar, encoding="utf-8")
    dok = konvertera(las(p))
    f = None
    if fjol is not None:
        q = tmp_path / "fjol.txt"
        q.write_text(fjol, encoding="utf-8")
        f = konvertera(las(q))
    res = kontroller.kor(dok, fjolar=f)
    return res, load_workbook(rapport.skriv(dok, res, tmp_path / "rapport.xlsx"))


def _cell(wb, radtext, kolumn, nr=0):
    ws = wb["Årsredovisning"]
    rader = [r for r in ws.iter_rows(min_row=4) if r[1].value == radtext]
    return rader[nr][rapport.FORSTA_BELOPPSKOLUMN - 1 + kolumn]


def _farg(c):
    return (c.fill.fgColor.rgb or "")[-6:]


@pytest.fixture(scope="module")
def testpaket(tmp_path_factory):
    return _kor(tmp_path_factory.mktemp("k2"), text("k2-testpaket", "arsredovisning_2026.txt"),
                text("k2-testpaket", "fg_arsredovisning_2025.txt"))


def test_annas_exempel_skalet_kommer_forst(tmp_path):
    """Noten Skulder som avser flera poster: summan stämmer med beloppet i notens text, men en rad i noten finns
    inte i balansräkningen. Kommentaren börjar med att raden inte finns, inte med att något stämmer."""
    t = _not7().replace(_rad("Övriga skulder till kreditinstitut", "250 000", "250 000"),
                        _rad("Checkräkningskredit", "250 000", "250 000"), 1)
    res, wb = _kor(tmp_path, t)
    b = next(b for b in res["belopp"] if b["text"] == "Checkräkningskredit" and b["kolumn"] == 0)
    assert b["status"] == "ej_kontrollerad"
    assert b["orsaker"] == ["det finns ingen rad som heter Checkräkningskredit i balansräkningen"]
    c = _cell(wb, "Checkräkningskredit", 0)
    assert _farg(c) == rapport.GRA
    skal, provat = c.comment.text.split("\n\n")
    assert skal == ("Ej helt kontrollerat: det finns ingen rad som heter Checkräkningskredit i "
                    "balansräkningen.")
    assert provat.startswith("Det här prövades och stämde: ") and provat.endswith(".")
    assert "beloppet i notens text" in provat, provat


def test_belopp_med_bara_skal_sager_ej_kontrollerat(testpaket):
    """Inget prövades med lyckat resultat: ingen mening om vad som stämde."""
    res, wb = testpaket
    b = next(b for b in res["belopp"] if b["text"] == "Handelsvaror" and b["kolumn"] == 0)
    assert b["status"] == "ej_kontrollerad" and not any(res["kontroller"][i]["status"] == "stammer"
                                                        for i in b["kontroller"])
    t = _cell(wb, "Handelsvaror", 0).comment.text
    assert t.startswith("Ej kontrollerat: beloppet ingår i 'Summa rörelsekostnader' (sida 3), som avviker")
    assert "stämde" not in t


def test_flera_skal_blir_egna_meningar(testpaket):
    """Personalkostnader i år ingår i en summa som avviker och hänvisar till en not som saknas: två skäl, två
    meningar, utan semikolon mellan."""
    res, wb = testpaket
    b = next(b for b in res["belopp"] if b["text"] == "Personalkostnader" and b["kolumn"] == 0)
    assert len(b["orsaker"]) == 2
    t = _cell(wb, "Personalkostnader", 0).comment.text
    assert ";" not in t
    assert "som avviker, och det går inte att säga vilket av beloppen som är fel. Raden hänvisar till not 2" in t


def test_stamde_star_efter_skalet(testpaket):
    """Personalkostnader i fjol: summan och fjolåret stämmer, men noten saknas."""
    _, wb = testpaket
    t = _cell(wb, "Personalkostnader", 1).comment.text
    assert t.startswith("Ej helt kontrollerat: raden hänvisar till not 2, men den noten finns inte i "
                        "årsredovisningen.")
    provat = t.split("\n\n")[1]
    assert provat == ("Det här prövades och stämde: ingår i summan Summa rörelsekostnader, mot fjolårets "
                      "årsredovisning."), provat


def test_kontroller_1_har_inte_kvar_den_gamla_formuleringen(testpaket):
    """orsak i kontroller/1 är bara skälen; vad som stämde står i kontrollerna som beloppet pekar på."""
    res, _ = testpaket
    graa = [b for b in res["belopp"] if b["status"] == "ej_kontrollerad"]
    assert graa
    for b in graa:
        assert "inte allt kunde kontrolleras" not in b["orsak"] and not KOD.search(b["orsak"]), b
        assert b["orsak"] == "; ".join(b["orsaker"]), b


def test_inga_koder_eller_tankstreck_i_gra_kommentarer(testpaket):
    _, wb = testpaket
    sett = 0
    for rad in wb["Årsredovisning"].iter_rows(min_row=4, min_col=rapport.FORSTA_BELOPPSKOLUMN):
        for c in rad:
            if _farg(c) == rapport.GRA:
                t = c.comment.text
                assert not KOD.search(t) and not any(s in t for s in STRECK), t
                assert t.startswith(("Ej kontrollerat: ", "Ej helt kontrollerat: ")), t
                sett += 1
    assert sett
