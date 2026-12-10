"""Issue #64 (prototyp, inte beslutat): notnumret blir grönt när notkopplingen (S4) mot en post i resultat- eller
balansräkningen stämmer, i stället för att beloppet blir grönt. Växeln `notnummer_gront` (kommandoraden
`--notnummer-gront`) är av som standard, och med växeln av är allt som förut.

Med växeln på:
- en S4-kontroll som stämmer gör inte posten i räkningen prövad; beloppet färgas av övriga kontroller (oftast Bara i
  summa) och får statusen notkopplad (ofärgat) när bara notkopplingen prövade det;
- notnumrets cell är grön när notkopplingen stämmer för alla år som prövades, annars ofärgad;
- en S4-kontroll som avviker eller inte kunde göras ändrar ingenting.

Bara påhittade bolag och belopp: testkorpusens fiktiva bolag."""
import json
import re

import pytest
from conftest import BOLAG, KORPUS, text
from openpyxl import load_workbook

from sifferkontroll import kontroller, rapport
from sifferkontroll.__main__ import main
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

AR, FJOL = "arsredovisning_2026.txt", "fg_arsredovisning_2025.txt"
GRON = "00C6EFCE"
HAN = text("HAN-REN", AR)


def _dok(bolag, fil=AR):
    return konvertera(las(KORPUS / bolag / fil))


def _kor(dok, fjolar=None, **kw):
    return kontroller.kor(dok, fjolar=fjolar, **kw)


def _fil(tmp_path, t, namn="ar.txt"):
    p = tmp_path / namn
    p.write_text(t, encoding="utf-8")
    return konvertera(las(p))


def _andra_redovisat_varde(t, ar_kolumn, nytt):
    """Byt Redovisat värde i not 3 i HAN-REN i kolumnen 0 (året) eller 1 (jämförelseåret)."""
    m = re.search(r"^Redovisat värde +(\d[\d ]*\d) +(\d[\d ]*\d)$", t, re.M)
    assert m, "Redovisat värde-raden finns inte"
    rad = m.group(0)
    ny = rad.replace(m.group(1 + ar_kolumn), nytt, 1) if ar_kolumn == 0 else rad[::-1].replace(
        m.group(2)[::-1], nytt[::-1], 1)[::-1]
    assert ny != rad
    return t.replace(rad, ny, 1)


def _rapport(tmp_path, dok, res, namn="r.xlsx"):
    return load_workbook(rapport.skriv(dok, res, tmp_path / namn))["Årsredovisning"]


def _rader(ws, radtext):
    """Raderna (cellerna A..) i fliken Årsredovisning vars text (kolumn B) börjar med radtext."""
    return [r for r in ws.iter_rows(min_row=4) if isinstance(r[1].value, str) and r[1].value.startswith(radtext)]


def _fyllning(cell):
    return cell.fill.fgColor.rgb if cell.fill.fill_type == "solid" else None


# ---------- växeln av: allt som förut ----------

@pytest.mark.parametrize("bolag", BOLAG)
@pytest.mark.parametrize("fjolar", [False, True])
def test_standard_ar_oforandrat(bolag, fjolar):
    dok = _dok(bolag)
    fdok = _dok(bolag, FJOL) if fjolar else None
    res = _kor(dok, fdok)
    assert "notmarkering" not in res
    assert "belopp_notkopplade" not in res["sammanfattning"]
    assert all(b["status"] != "notkopplad" for b in res["belopp"])
    assert json.dumps(_kor(dok, fdok, notnummer_gront=False), sort_keys=True) == json.dumps(res, sort_keys=True)


@pytest.mark.parametrize("bolag", BOLAG)
def test_standardrapporten_har_inga_grona_notnummer(bolag, tmp_path):
    dok = _dok(bolag)
    ws = _rapport(tmp_path, dok, _kor(dok))
    for rad in ws.iter_rows(min_row=4):
        assert _fyllning(rad[2]) != GRON, rad[1].value
        assert rad[2].comment is None


# ---------- växeln på ----------

@pytest.mark.parametrize("bolag", BOLAG)
@pytest.mark.parametrize("fjolar", [False, True])
def test_pa_andrar_bara_posterna_som_notkopplingen_provade(bolag, fjolar):
    """Kontrollerna är desamma. Beloppen som ändras går från stämmer till bara i summa eller notkopplad, och
    de avprickade beloppen tillsammans är lika många som förut."""
    dok = _dok(bolag)
    fdok = _dok(bolag, FJOL) if fjolar else None
    av, pa = _kor(dok, fdok), _kor(dok, fdok, notnummer_gront=True)
    assert av["kontroller"] == pa["kontroller"]
    andrade = 0
    for x, y in zip(av["belopp"], pa["belopp"]):
        assert (x["tabell"], x["rad"], x["kolumn"]) == (y["tabell"], y["rad"], y["kolumn"])
        if x["status"] != y["status"]:
            andrade += 1
            assert x["status"] == "stammer" and y["status"] in ("bara_i_summa", "notkopplad"), (x["text"], y["status"])
            assert x["avsnittstyp"] in ("resultatrakning", "balansrakning")
        else:
            assert x == y
    a, p = av["sammanfattning"], pa["sammanfattning"]
    assert p["belopp_provade"] + p["belopp_bara_i_summa"] + p["belopp_notkopplade"] \
        == a["belopp_provade"] + a["belopp_bara_i_summa"]
    assert p["belopp_provade"] == a["belopp_provade"] - andrade
    assert p["belopp_avviker"] == a["belopp_avviker"] and p["belopp_ej_kontrollerade"] == a["belopp_ej_kontrollerade"]
    assert p["avvikelser"] == a["avvikelser"]


def test_notnumret_ar_gront_och_beloppet_inte(tmp_path):
    dok = _dok("HOL-REN")
    for flagga in (False, True):
        ws = _rapport(tmp_path, dok, _kor(dok, notnummer_gront=flagga), f"r{flagga}.xlsx")
        for radtext in ("Övriga ränteintäkter och liknande", "Andelar i koncernföretag", "Fordringar hos koncernföretag"):
            rad = _rader(ws, radtext)[0]
            assert (_fyllning(rad[2]) == GRON) is flagga, radtext
            assert (_fyllning(rad[3]) == GRON) is (not flagga), radtext


def test_notnumrets_kommentar_namnger_notens_resultat_per_ar(tmp_path):
    dok = _dok("HOL-REN")
    ws = _rapport(tmp_path, dok, _kor(dok, _dok("HOL-REN", FJOL), notnummer_gront=True))
    c = _rader(ws, "Andelar i koncernföretag")[0][2].comment
    assert c and "not 4" in c.text and "stämmer" in c.text
    assert c.text.count("stämmer.") >= 3  # raden som helhet och båda åren


def test_belopp_som_bara_notkopplingen_provade_ar_ofargat(tmp_path):
    """En post utanför varje summa som bara noten prövar: ofärgad, med förklaringen på notnumret."""
    rad = "Övrig post".ljust(88) + "3".ljust(14) + "739 000".rjust(11) + "685 000".rjust(24) + "\n"
    t = re.sub(r"^(Årets resultat +520 774 +468 370\n)", lambda m: m.group(1) + rad, HAN, count=1, flags=re.M)
    assert rad in t
    dok = _fil(tmp_path, t)
    av, pa = _kor(dok), _kor(dok, notnummer_gront=True)
    assert [b["status"] for b in av["belopp"] if b["text"] == "Övrig post"] == ["stammer", "stammer"]
    assert [b["status"] for b in pa["belopp"] if b["text"] == "Övrig post"] == ["notkopplad", "notkopplad"]
    ws = _rapport(tmp_path, dok, pa)
    r = _rader(ws, "Övrig post")[0]
    assert _fyllning(r[3]) is None and r[3].fill.fill_type is None
    assert _fyllning(r[2]) == GRON
    assert "Markeras på notnumret" in r[3].comment.text


# ---------- växeln på: avvikelser ----------

def test_avvikande_not_ger_inget_gront_notnummer_och_oforandrade_belopp(tmp_path):
    """Noten avviker mot posten för året: notnumret är inte grönt, och beloppet i räkningen får samma status som utan
    växeln (grått med skäl: det är noten som blir röd, som i dag). Antalet avvikelser är detsamma."""
    dok = _fil(tmp_path, _andra_redovisat_varde(HAN, 0, "749 000"))
    av, pa = _kor(dok), _kor(dok, notnummer_gront=True)
    assert av["sammanfattning"]["avvikelser"] == pa["sammanfattning"]["avvikelser"] > 0

    def status(res, avsnittstyp, radtext, kolumn):
        return [b["status"] for b in res["belopp"] if b["avsnittstyp"] == avsnittstyp and b["text"] == radtext
                and b["kolumn"] == kolumn]

    for res in (av, pa):
        assert status(res, "balansrakning", "Inventarier, verktyg och installationer", 0) == ["ej_kontrollerad"]
        assert status(res, "noter", "Redovisat värde", 0) == ["avviker"]
    ws = _rapport(tmp_path, dok, pa)
    rad = _rader(ws, "Inventarier, verktyg och installationer")[0]
    assert _fyllning(rad[2]) is None
    assert "avviker" in rad[2].comment.text
    assert _fyllning(_rader(ws, "Redovisat värde")[0][3]) == "00FFC7CE"


def test_ett_ar_avviker_notnumret_ar_inte_gront(tmp_path):
    """Fråga 2: bara ett av två år avviker. Notnumret är grönt bara när alla prövade år stämmer, och kommentaren säger
    vilket år som avviker."""
    dok = _fil(tmp_path, _andra_redovisat_varde(HAN, 1, "695 000"))
    res = _kor(dok, notnummer_gront=True)
    (post,) = [x for x in res["notmarkering"]["rader"] if x["text"].startswith("Inventarier")]
    assert post["status"] == "avviker"
    assert sorted(k["status"] for k in post["kolumner"]) == ["avviker", "stammer"]
    ws = _rapport(tmp_path, dok, res)
    rad = _rader(ws, "Inventarier, verktyg och installationer")[0]
    assert _fyllning(rad[2]) is None
    rader = rad[2].comment.text.splitlines()
    assert any(r.endswith("stämmer.") and "2026" in r for r in rader)
    assert any("avviker" in r and "2025" in r for r in rader)


def test_ofargat_notnummer_for_not_som_inte_kunde_kontrolleras(tmp_path):
    """Testpaketet har ett planterat fel (Personalkostnader mot not 2): notnumret får aldrig grönt."""
    dok = _dok("k2-testpaket")
    res = _kor(dok, notnummer_gront=True)
    status = {x["text"]: x["status"] for x in res["notmarkering"]["rader"]}
    assert status["Personalkostnader"] != "stammer"
    ws = _rapport(tmp_path, dok, res)
    assert _fyllning(_rader(ws, "Personalkostnader")[0][2]) is None


def test_belopp_utanfor_notkopplingen_ar_oandrade():
    """Prövning mot fjolåret (S8), summor (S1) och andra delar av årsredovisningen (S3, S6, S7) gör beloppet grönt
    som förut."""
    dok, fdok = _dok("HAN-REN"), _dok("HAN-REN", FJOL)
    res = _kor(dok, fdok, notnummer_gront=True)
    kod = lambda b: {res["kontroller"][i]["kontroll"] for i in b["kontroller"] if res["kontroller"][i]["status"] == "stammer"}
    gron = [b for b in res["belopp"] if b["avsnittstyp"] in ("resultatrakning", "balansrakning") and b["status"] == "stammer"]
    assert gron
    assert all(kod(b) - {"S4"} for b in gron)  # varje grönt belopp i räkningarna har en annan prövning än noten


# ---------- kommandoraden ----------

def test_kommandoraden_vaxeln_ar_av_som_standard(tmp_path):
    ar = KORPUS / "HOL-REN" / AR
    for flagga, forvantat in (([], False), (["--notnummer-gront"], True)):
        ut = tmp_path / f"k{forvantat}.json"
        assert main([str(ar), "--ut", str(ut), "--rapport", str(tmp_path / f"{forvantat}.xlsx"), *flagga]) == 0
        res = json.loads(ut.read_text(encoding="utf-8"))
        assert ("notmarkering" in res) is forvantat
