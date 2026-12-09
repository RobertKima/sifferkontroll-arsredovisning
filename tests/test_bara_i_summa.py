"""Issue #43: grönt betyder att beloppet självt är prövat och stämmer. Ett belopp som bara ingår som term i summor
som stämmer, och inte är prövat på något annat sätt, får statusen bara_i_summa ("Bara i summa"), med en egen
randig markering i rapporten.

Prövat är beloppet när det är summan i en summakontroll, eller när det jämförs med en annan plats: en not, en annan
del av årsredovisningen, fjolårets årsredovisning. En term i en summa är inte prövad av summan: att summan går ihop
visar att termerna och summan hänger ihop, inte att något av beloppen är rätt.

Särfall:
- En delsumma som stämmer är prövad (den är summan i sin egen kontroll), också när den ingår i en större summa.
- Balansräkningen går ihop (S2): båda summorna är prövade, mot varandra.
- Eget kapital-tabellens vågräta summa: Totalt är prövad, kolumnernas belopp är termer.
- En summa med en enda rad upprepar raden: de två beloppen är samma tal. Är det ena prövat på annat sätt (raden mot
  en not, summan mot en annan del) är båda det; annars är båda bara i summa.

Det gamla måttet (avprickade = prövade + bara i summa) finns kvar oförändrat, så att golvet i conftest.py mäts som
förut. Röda och grå belopp ändras inte.

Bara påhittade bolag och belopp: testkorpusens fiktiva bolag."""
import re

import pytest
from conftest import KORPUS, RENA, text
from openpyxl import load_workbook

from sifferkontroll import kontroller, rapport
from sifferkontroll.__main__ import main
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

AR, FJOL = "arsredovisning_2026.txt", "fg_arsredovisning_2025.txt"


def _kor(bolag, fil=AR, fjolar=False):
    dok = konvertera(las(KORPUS / bolag / fil))
    fdok = konvertera(las(KORPUS / bolag / FJOL)) if fjolar else None
    return dok, kontroller.kor(dok, fjolar=fdok)


@pytest.fixture(scope="module")
def han():
    return _kor("HAN-REN")


@pytest.fixture(scope="module")
def han_fjol():
    return _kor("HAN-REN", fjolar=True)


def _status(res, avsnittstyp, radtext, kolumn=0):
    s = [b["status"] for b in res["belopp"]
         if b["avsnittstyp"] == avsnittstyp and b["text"] == radtext and b["kolumn"] == kolumn]
    assert s, (avsnittstyp, radtext, kolumn)
    return s


# ---------- vilka belopp som är prövade ----------

def test_term_som_inte_provas_annars_ar_bara_i_summa(han):
    _, res = han
    for rad in ("Övriga externa kostnader", "Handelsvaror", "Övriga rörelseintäkter", "Skatt på årets resultat"):
        assert _status(res, "resultatrakning", rad) == ["bara_i_summa"], rad
    for rad in ("Kundfordringar", "Övriga fordringar", "Leverantörsskulder", "Periodiseringsfonder"):
        assert _status(res, "balansrakning", rad) == ["bara_i_summa"], rad


def test_summan_ar_provad(han):
    _, res = han
    for rad in ("Summa rörelsekostnader", "Summa finansiella poster", "Resultat före skatt"):
        assert _status(res, "resultatrakning", rad) == ["stammer"], rad
    assert _status(res, "balansrakning", "Summa kortfristiga fordringar") == ["stammer"]


def test_delsumma_som_ingar_i_en_storre_summa_ar_provad(han):
    """Summa rörelsekostnader är en term i Rörelseresultat men summan i sin egen kontroll."""
    _, res = han
    i = [b for b in res["belopp"] if b["text"] == "Summa rörelsekostnader" and b["kolumn"] == 0][0]
    roller = [res["kontroller"][k] for k in i["kontroller"]]
    assert any(k["rad"] != i["rad"] for k in roller)  # ingår i en annan summa
    assert i["status"] == "stammer"


def test_balansrakningen_gar_ihop_provar_bada_summorna(han):
    _, res = han
    assert _status(res, "balansrakning", "SUMMA TILLGÅNGAR") == ["stammer"]
    assert _status(res, "balansrakning", "SUMMA EGET KAPITAL OCH SKULDER") == ["stammer"]


def test_term_som_stammer_mot_en_not_ar_provad(han):
    _, res = han
    assert _status(res, "balansrakning", "Inventarier, verktyg och installationer") == ["stammer"]


def test_term_som_stammer_mot_fjolaret_ar_provad(han_fjol):
    """Jämförelseårets belopp stämmer mot fjolårets årsredovisning (S8) och är prövat; årets belopp på samma rad
    är bara i summa."""
    _, res = han_fjol
    assert _status(res, "resultatrakning", "Övriga externa kostnader", 1) == ["stammer"]
    assert _status(res, "resultatrakning", "Övriga externa kostnader", 0) == ["bara_i_summa"]


def test_summa_med_en_enda_rad(han):
    """Summan upprepar raden. Kassa och bank prövas inte på annat sätt: båda är bara i summa. Inventarier stämmer mot
    not 3: då är också summan av den enda raden prövad, och summan av den summan."""
    _, res = han
    assert _status(res, "balansrakning", "Kassa och bank") == ["bara_i_summa"]
    assert _status(res, "balansrakning", "Summa kassa och bank") == ["bara_i_summa"]
    assert _status(res, "balansrakning", "Handelsvaror") == ["bara_i_summa"]
    assert _status(res, "balansrakning", "Summa varulager m.m.") == ["bara_i_summa"]
    assert _status(res, "balansrakning", "Summa materiella anläggningstillgångar") == ["stammer"]
    assert _status(res, "balansrakning", "Summa anläggningstillgångar") == ["stammer"]
    # Aktiekapital stämmer mot eget kapital-tabellen, och summan av den enda raden är då också prövad
    assert _status(res, "balansrakning", "Aktiekapital") == ["stammer"]
    assert _status(res, "balansrakning", "Summa bundet eget kapital") == ["stammer"]


def test_vagrat_summa_i_eget_kapital(han):
    """Totalt i raden Belopp vid årets utgång stämmer mot balansräkningen; Utdelning har bara ett belopp utöver
    Totalt, en summa med en enda rad, som inte prövas mot något annat."""
    _, res = han
    assert _status(res, "eget_kapital", "Belopp vid årets utgång", 3) == ["stammer"]
    assert _status(res, "eget_kapital", "Utdelning", 1) == ["bara_i_summa"]
    assert _status(res, "eget_kapital", "Utdelning", 3) == ["bara_i_summa"]


def test_bara_i_summa_har_inga_skal_och_bara_kontroller_som_stammer(han_fjol):
    _, res = han_fjol
    bara = [b for b in res["belopp"] if b["status"] == "bara_i_summa"]
    assert bara
    for b in bara:
        assert "orsaker" not in b and "orsak" not in b, b
        assert b["kontroller"] and all(res["kontroller"][i]["status"] == "stammer" for i in b["kontroller"]), b


# ---------- måtten ----------

@pytest.mark.parametrize("fjolar", [False, True])
@pytest.mark.parametrize("bolag", ["k2-testpaket", "KON-REN", "HAN-REN", "FAS-REN", "HOL-REN"])
def test_gamla_mattet_ar_summan_av_de_tva(bolag, fjolar):
    _, res = _kor(bolag, fjolar=fjolar)
    s = res["sammanfattning"]
    antal = {st: sum(1 for b in res["belopp"] if b["status"] == st) for st in ("stammer", "bara_i_summa")}
    assert s["belopp_provade"] == antal["stammer"]
    assert s["belopp_bara_i_summa"] == antal["bara_i_summa"]
    assert s["belopp_avprickade"] == s["belopp_provade"] + s["belopp_bara_i_summa"]
    assert (s["belopp_avprickade"] + s["belopp_avviker"] + s["belopp_ej_kontrollerade"]) == s["belopp_totalt"]


# Spärren för det nya måttet: antalet prövade belopp som stämmer per ren testfil, uppmätt 2026-12-09 när
# statusen bara_i_summa infördes (issue #43). Det får inte sjunka obemärkt. Höjs det, höj talet här.
PROVADE = {
    ("k2-testpaket", FJOL): 69,
    ("KON-REN", AR): 70,
    ("KON-REN", FJOL): 70,
    ("HAN-REN", AR): 74,
    ("HAN-REN", FJOL): 74,
    ("FAS-REN", AR): 70,
    ("FAS-REN", FJOL): 70,
    ("HOL-REN", AR): 78,
    ("HOL-REN", FJOL): 78,
}
PROVADE_MED_FJOLAR = {"KON-REN": 102, "HAN-REN": 114, "FAS-REN": 105, "HOL-REN": 109}


@pytest.mark.parametrize("bolag,fil", RENA)
def test_provade_sjunker_inte(bolag, fil, kor):
    _, res = kor(text(bolag, fil))
    assert res["sammanfattning"]["belopp_provade"] >= PROVADE[(bolag, fil)], res["sammanfattning"]


@pytest.mark.parametrize("bolag", sorted(PROVADE_MED_FJOLAR))
def test_provade_med_fjolar_sjunker_inte(bolag):
    _, res = _kor(bolag, fjolar=True)
    assert res["sammanfattning"]["belopp_provade"] >= PROVADE_MED_FJOLAR[bolag], res["sammanfattning"]


# ---------- rapporten och utskriften ----------

@pytest.fixture(scope="module")
def bok(han, tmp_path_factory):
    dok, res = han
    p = rapport.skriv(dok, res, tmp_path_factory.mktemp("k43") / "rapport.xlsx")
    return res, load_workbook(p)


def _cell(ws, radtext, sida, kolumn=0):
    for r in ws.iter_rows(min_row=4):
        if r[1].value == radtext and r[0].value == sida:
            return r, r[rapport.FORSTA_BELOPPSKOLUMN - 1 + kolumn]
    raise AssertionError(radtext)


def test_markeringen_ar_randig_och_skiljer_sig_fran_de_andra(bok):
    _, wb = bok
    ws = wb["Årsredovisning"]
    _, x = _cell(ws, "Övriga externa kostnader", 3)
    assert x.fill.patternType == rapport.RANDIG_MONSTER != "solid"
    assert (x.fill.fgColor.rgb or "")[-6:] == rapport.RANDIG
    assert x.border.left.style == "dashed"  # syns också där ränderna ritas som en blek yta
    assert rapport.RANDIG not in (rapport.GRON, rapport.ROD, rapport.GRA)
    _, g = _cell(ws, "Summa rörelsekostnader", 3)
    assert g.fill.patternType == "solid" and g.fill.fgColor.rgb[-6:] == rapport.GRON


def test_kontrollkolumn_och_kommentar_sager_bara_i_summa(bok):
    res, wb = bok
    ws = wb["Årsredovisning"]
    rad, x = _cell(ws, "Övriga externa kostnader", 3)
    texter = [c.value for c in rad if isinstance(c.value, str) and c.value.startswith("Bara i summa")]
    assert len(texter) == 2  # årets belopp och jämförelseåret, som inte är prövat mot fjolåret i den här körningen
    assert set(texter) == {"Bara i summa: ingår i summan Summa rörelsekostnader, som stämmer. Beloppet är inte prövat "
                           "mot något annat."}
    assert x.comment.text.startswith("Bara i summa: ingår i summan Summa rörelsekostnader")
    assert "Beloppet är inte prövat mot något annat." in x.comment.text
    for t in texter + [x.comment.text]:
        assert "–" not in t and "—" not in t and not re.search(r"\bS[1-9]\b", t)


def test_summa_med_en_enda_rad_sager_det(bok):
    _, wb = bok
    ws = wb["Årsredovisning"]
    rad, _ = _cell(ws, "Summa kassa och bank", 4)
    texter = [c.value for c in rad if isinstance(c.value, str) and c.value.startswith("Bara i summa")]
    assert texter and "är summan av en enda rad och upprepar den" in texter[0], texter


def test_forklaringsraden_och_oversikten(bok):
    res, wb = bok
    ws = wb["Årsredovisning"]
    assert "Bara i summa" in ws["A2"].value and "inte prövat mot något annat" in ws["A2"].value
    o = wb["Översikt"]
    varden = {o.cell(row=r, column=1).value: o.cell(row=r, column=3) for r in range(1, 40)}
    s = res["sammanfattning"]
    assert varden["Belopp som är prövade och stämmer"].value == s["belopp_provade"]
    bara = varden["Belopp bara i summa"]
    assert bara.value == s["belopp_bara_i_summa"] and bara.fill.patternType == rapport.RANDIG_MONSTER
    assert o.cell(row=bara.row, column=4).value == "ingår i en summa som stämmer, men är inte prövade mot något annat"
    assert varden["Avprickade belopp tillsammans"].value == s["belopp_avprickade"]


def test_utskriften_redovisar_talen_var_for_sig(tmp_path, capsys):
    ar = KORPUS / "HAN-REN" / AR
    assert main([str(ar)]) == 0
    ut = capsys.readouterr().out
    _, res = _kor("HAN-REN")
    s = res["sammanfattning"]
    assert (f"prövade och stämmer {s['belopp_provade']}, bara i summa {s['belopp_bara_i_summa']} "
            f"(avprickade tillsammans {s['belopp_avprickade']})") in ut
