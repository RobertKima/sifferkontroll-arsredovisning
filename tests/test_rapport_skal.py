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


def test_flera_skal_blir_egna_meningar():
    """Två skäl blir två meningar, utan semikolon mellan. (Förr prövat på Personalkostnader i testpaketet, som
    hänvisar till en not som saknas; den raden avviker nu i stället, se nästa test.)"""
    b = {"status": "ej_kontrollerad", "orsaker": [
        "beloppet ingår i 'Summa rörelsekostnader' (sida 3), som avviker, och det går inte att säga vilket av "
        "beloppen som är fel", "raden hänvisar till not 2, men den noten finns inte i årsredovisningen"]}
    t = rapport._ej_kontrollerat(b, [], (None, None, None))
    assert ";" not in t
    assert "som avviker, och det går inte att säga vilket av beloppen som är fel. Raden hänvisar till not 2" in t


def test_hanvisning_till_saknad_not_ar_rod(testpaket):
    """En rad som hänvisar till en not som inte finns avviker i båda åren (beslut 2026-12-10), och kommentaren
    säger varför; det finns inget beräknat belopp att visa."""
    res, wb = testpaket
    for kolumn in (0, 1):
        b = next(b for b in res["belopp"] if b["text"] == "Personalkostnader" and b["kolumn"] == kolumn)
        assert b["status"] == "avviker"
        c = _cell(wb, "Personalkostnader", kolumn)
        assert _farg(c) == rapport.ROD
        assert c.comment.text.endswith("Avviker: raden hänvisar till not 2, men den noten finns inte i "
                                       "årsredovisningen.")
        assert "beräknat" not in c.comment.text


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


def test_utskriften_ger_skalet_for_en_not_som_saknas(testpaket):
    """Terminalutskriften skriver skälet, inte ett tomt beräknat belopp, när en rad hänvisar till en not som saknas."""
    from sifferkontroll.__main__ import sammanfattning
    res, _ = testpaket
    text = sammanfattning({"kalla": "ar.txt"}, res)
    text = text if isinstance(text, str) else "\n".join(text)
    rad = next(r for r in text.splitlines() if "Personalkostnader mot not 2" in r)
    assert rad.endswith("raden hänvisar till not 2, men den noten finns inte i årsredovisningen"), rad
    assert "beräknat" not in rad
