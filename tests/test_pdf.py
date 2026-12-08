"""Hela kedjan från pdf: testårsredovisningarna satta som pdf med proportionellt typsnitt."""
import json

import pytest
from conftest import KORPUS, RENA, text
from test_konvertering import FACIT, FIL, _kontrollera_mot_facit
from varianter import plantera

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

pytest.importorskip("reportlab")
from pdfbygge import bygg_pdf  # noqa: E402


def _kor_pdf(t, tmp_path, namn="ar.pdf"):
    dok = konvertera(las(bygg_pdf(t, tmp_path / namn)))
    return dok, kontroller.kor(dok)


@pytest.mark.parametrize("bolag,fil", RENA)
def test_ren_pdf_ger_inga_larm(bolag, fil, tmp_path):
    dok, res = _kor_pdf(text(bolag, fil), tmp_path)
    assert dok["format"] == "pdf"
    fel = [k for k in res["kontroller"] if k["status"] != "stammer"]
    assert fel == [], [(k["text"], k["status"], k.get("orsak")) for k in fel]
    bas = kontroller.kor(konvertera(las(KORPUS / bolag / fil)))  # samma årsredovisning som textfil
    assert res["sammanfattning"]["belopp_avprickade"] == bas["sammanfattning"]["belopp_avprickade"]


@pytest.mark.parametrize("fall", sorted(FACIT))
def test_pdf_mot_facit(fall, tmp_path):
    dok, _ = _kor_pdf(text(fall, FIL["ar"]), tmp_path)
    _kontrollera_mot_facit(dok, FACIT[fall]["ar"])


def test_planterat_fel_i_pdf(tmp_path):
    t, _ = plantera(text("FAS-REN", "arsredovisning_2026.txt"), "Övriga externa kostnader", 1, -7000)
    _, res = _kor_pdf(t, tmp_path)
    assert [(k["text"], k["kolumn"]) for k in res["kontroller"] if k["status"] == "avviker"] == [
        ("Summa rörelsekostnader", 1)]


def test_dokumentet_gar_att_spara_som_json(tmp_path):
    dok, res = _kor_pdf(text("HAN-REN", "arsredovisning_2026.txt"), tmp_path)
    assert json.loads(json.dumps(dok, ensure_ascii=False))["schema"] == "dokument/1"
    assert json.loads(json.dumps(res, ensure_ascii=False))["schema"] == "kontroller/1"


@pytest.mark.parametrize("bolag", ["KON-REN", "HAN-REN", "FAS-REN", "HOL-REN"])
def test_ren_pdf_med_fjolar_ger_inga_larm(bolag, tmp_path):
    """S8 med båda årens årsredovisningar som pdf."""
    dok = konvertera(las(bygg_pdf(text(bolag, "arsredovisning_2026.txt"), tmp_path / "ar.pdf")))
    fjol = konvertera(las(bygg_pdf(text(bolag, "fg_arsredovisning_2025.txt"), tmp_path / "fjol.pdf")))
    res = kontroller.kor(dok, fjolar=fjol)
    fel = [k for k in res["kontroller"] if k["status"] != "stammer"]
    assert fel == [], [(k["text"], k["status"], k.get("orsak")) for k in fel]
    assert any(k["kontroll"] == "S8" for k in res["kontroller"])


def test_testpaketets_kanda_fel_i_pdf(tmp_path):
    dok = konvertera(las(bygg_pdf(text("k2-testpaket", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")))
    fjol = konvertera(las(bygg_pdf(text("k2-testpaket", "fg_arsredovisning_2025.txt"), tmp_path / "fjol.pdf")))
    res = kontroller.kor(dok, fjolar=fjol)
    assert [(k["kontroll"], k["angivet"], k["beraknat"]) for k in res["kontroller"] if k["status"] == "avviker"] == [
        ("S1", -7760000, -7770000), ("S6", 8540, 8450), ("S6", 47.6, 58.0), ("S8", 1100000, 1080000),
        ("S8", 35000, 55000), ("S8", 450, 410)]


@pytest.mark.parametrize("variant", ["smala_mellanslag", "utan_tusental", "tusentalspunkt", "typografiskt_minus",
                                     "sidfot", "sidfot_oneflow", "signeringssida", "sidhuvud",
                                     "sidhuvud_tva_rader"])
def test_program_och_signeringsvarianter_i_pdf(variant, tmp_path):
    """Skillnaderna från systemkartläggningen 2026-12, satta som pdf: inga larm och samma avprickning."""
    from varianter import VARIANTER

    t = text("HAN-REN", "fg_arsredovisning_2025.txt")
    _, res = _kor_pdf(VARIANTER[variant](t), tmp_path)
    fel = [k for k in res["kontroller"] if k["status"] != "stammer"]
    assert fel == [], [(k["text"], k["status"], k.get("orsak")) for k in fel]
    bas = kontroller.kor(konvertera(las(KORPUS / "HAN-REN" / "fg_arsredovisning_2025.txt")))
    assert res["sammanfattning"]["belopp_avprickade"] == bas["sammanfattning"]["belopp_avprickade"]
