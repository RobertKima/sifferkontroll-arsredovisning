"""Eget kapital-tabellen med högerställda kolumnrubriker på två rader och daterade rader (issue #40).

Pilotfilernas mönster, med påhittade belopp i det fiktiva testbolaget HAN-REN: tre kolumner (Aktiekapital, Fritt
eget kapital, Totalt eget kapital) vars rubriker står högerställda på två rader utan etikett till vänster, och
ingång och utgång som rader med datum ("Eget kapital 2025-12-31"). Inga verkliga årsredovisningar används.
"""
from collections import Counter

import pytest
from conftest import RENA, text
from test_kolumnrubriker import HAN, HAN_EK, _byt, _rad, _tabeller
from test_kontroller_fas2 import kor2  # noqa: F401  (fixturen)

HAN_FJOL = text("HAN-REN", "fg_arsredovisning_2025.txt")

# Rubrikerna som i ärendet: högerställda, och andra raden står inte exakt under den första.
ISSUE_HUVUD = ("                                  Aktie-      Fritt eget    Totalt eget\n"
               "                                 kapital         kapital        kapital\n")
LAGEN = [40, 56, 71]

# HAN-REN:s eget kapital i tre kolumner. Fritt eget kapital = Summa fritt eget kapital i balansräkningen.
ETT_AR = [("Eget kapital 2025-12-31", ["100 000", "5 665 474", "5 765 474"]),
          ("Utdelning", ["", "-400 000", "-400 000"]),
          ("Årets resultat", ["", "520 774", "520 774"]),
          ("Eget kapital 2026-12-31", ["100 000", "5 786 248", "5 886 248"])]

# Två år: fjolårets ingång (påhittad, 2024-12-31), fjolårets utgång = årets ingång, årets utgång.
TVA_AR = [("Eget kapital 2024-12-31", ["100 000", "5 497 104", "5 597 104"]),
          ("Utdelning", ["", "-300 000", "-300 000"]),
          ("Årets resultat", ["", "468 370", "468 370"]),
          ("Eget kapital 2025-12-31", ["100 000", "5 665 474", "5 765 474"]),
          ("Utdelning", ["", "-400 000", "-400 000"]),
          ("Årets resultat", ["", "520 774", "520 774"]),
          ("Eget kapital 2026-12-31", ["100 000", "5 786 248", "5 886 248"])]


def _ek(rader, huvud=ISSUE_HUVUD, lagen=LAGEN, rubrik="Förändringar i eget kapital", bas=HAN):
    tabell = "".join(_rad(et, {s: b for s, b in zip(lagen, belopp) if b}) + "\n" for et, belopp in rader)
    return _byt(bas, "Förändringar i eget kapital\n" + HAN_EK, f"{rubrik}\n{huvud}{tabell}")


def _ek_belopp(res):
    return [b for b in res["belopp"] if b["avsnittstyp"] == "eget_kapital"]


def _s3(res, status=None):
    return [k for k in res["kontroller"] if k["kontroll"] == "S3" and k["avsnittstyp"] == "eget_kapital"
            and (status is None or k["status"] == status)]


def _mot_br(res):
    """{(radens text, kolumnnamn): status} för jämförelserna med balansräkningen."""
    return {(k["text"], k["kolumnnamn"]): k["status"] for k in _s3(res)
            if k.get("jamfort_med") == "balansräkningen"}


# --- orsak 1: kolumnrubrikerna ---

def test_hogerstallda_rubriker_pa_tva_rader_utan_etikett_far_namn(kor):
    dok, _ = kor(_ek(ETT_AR))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == ["Aktiekapital", "Fritt eget kapital", "Totalt eget kapital"]


def test_rubrikerna_hamnar_inte_bland_tabellens_rader(kor):
    dok, _ = kor(_ek(ETT_AR))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [r["text"] for r in t["rader"]] == [et for et, _ in ETT_AR]


def test_rapportrubriken_rapport_over_forandringar(kor):
    dok, res = kor(_ek(ETT_AR, rubrik="Rapport över förändringar i eget kapital"))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]][0] == "Aktiekapital"
    assert all(b["status"] in ("stammer", "bara_i_summa") for b in _ek_belopp(res))  # avprickade; termer är bara i summa (#43)


# --- orsak 2: daterade rader ---

def test_daterade_rader_provas_mot_balansrakningen(kor):
    _, res = kor(_ek(ETT_AR))
    assert _mot_br(res) == {(et, kol): "stammer"
                            for et in ("Eget kapital 2025-12-31", "Eget kapital 2026-12-31")
                            for kol in ("Aktiekapital", "Fritt eget kapital", "Totalt eget kapital")}


def test_alla_belopp_i_tabellen_prickas_av(kor):
    _, res = kor(_ek(ETT_AR))
    ej = [(b["text"], b["kolumn"], b["orsak"]) for b in _ek_belopp(res) if b["status"] not in ("stammer", "bara_i_summa")]
    assert ej == []
    assert [k for k in res["kontroller"] if k["status"] != "stammer"] == []


def test_vagrata_summan_provas(kor):
    _, res = kor(_ek(ETT_AR))
    vagratt = [k for k in _s3(res) if "Totalt = summan" in k["text"]]
    assert len(vagratt) == len(ETT_AR) and all(k["status"] == "stammer" for k in vagratt)


def test_utgangen_ar_summan_av_raderna_ovanfor(kor):
    """S1: utgången = ingången + årets förändringar, som när raden heter Belopp vid årets utgång."""
    _, res = kor(_ek(ETT_AR))
    s1 = [k for k in res["kontroller"] if k["kontroll"] == "S1" and k["avsnittstyp"] == "eget_kapital"]
    assert {k["text"] for k in s1} == {"Eget kapital 2026-12-31"}
    assert len(s1) == 3 and all(k["status"] == "stammer" and k["rader"] == [1, 2, 3] for k in s1)


def test_ingang_som_forsta_dagen_i_aret(kor):
    """"Eget kapital 2026-01-01" är samma balans som "Eget kapital 2025-12-31"."""
    rader = [("Eget kapital 2026-01-01", ETT_AR[0][1])] + ETT_AR[1:]
    _, res = kor(_ek(rader))
    assert {k for k, s in _mot_br(res).items() if s == "stammer"} == {
        (et, kol) for et in ("Eget kapital 2026-01-01", "Eget kapital 2026-12-31")
        for kol in ("Aktiekapital", "Fritt eget kapital", "Totalt eget kapital")}


def test_andra_daterade_namn(kor):
    for ing, utg in (("Ingående balans 2026-01-01", "Utgående balans 2026-12-31"),
                     ("Eget kapital per 2025-12-31", "Eget kapital per 2026-12-31"),
                     ("Belopp per 2025-12-31", "Belopp per 2026-12-31"),
                     ("Eget kapital   2025-12-31", "Eget kapital   2026-12-31")):  # datumet i ett eget fält
        rader = [(ing, ETT_AR[0][1])] + ETT_AR[1:3] + [(utg, ETT_AR[3][1])]
        _, res = kor(_ek(rader))
        assert len(_mot_br(res)) == 6 and set(_mot_br(res).values()) == {"stammer"}, (ing, _mot_br(res))


def test_planterat_fel_i_daterad_utgang_avviker(kor):
    rader = ETT_AR[:3] + [("Eget kapital 2026-12-31", ["100 000", "5 787 248", "5 886 248"])]
    _, res = kor(_ek(rader))
    avviker = {(k["kontroll"], k["text"], k["kolumnnamn"]) for k in res["kontroller"] if k["status"] == "avviker"}
    assert ("S3", "Eget kapital 2026-12-31", "Fritt eget kapital") in avviker
    assert ("S3", "Eget kapital 2026-12-31: Totalt = summan av kolumnerna", "Totalt eget kapital") in avviker


def test_planterat_fel_i_daterad_ingang_avviker(kor):
    rader = [("Eget kapital 2025-12-31", ["100 000", "5 665 474", "5 765 475"])] + ETT_AR[1:]
    _, res = kor(_ek(rader))
    avviker = {(k["text"], k["kolumnnamn"]) for k in _s3(res, "avviker")}
    assert ("Eget kapital 2025-12-31", "Totalt eget kapital") in avviker


def test_datum_som_varken_ar_borjan_eller_slut_kan_inte_kontrolleras(kor):
    """Ett datum mitt i året avser ingen kolumn i balansräkningen: raden gissas inte till ingång eller utgång."""
    rader = ETT_AR[:3] + [("Eget kapital 2026-06-30", ETT_AR[3][1])]
    _, res = kor(_ek(rader))
    kan_ej = [k for k in _s3(res, "kan_ej_kontrolleras") if k["text"].startswith("Eget kapital 2026-06-30")]
    assert len(kan_ej) == 3 and all("2026-06-30" in k["orsak"] for k in kan_ej), kan_ej
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


# --- två år i samma tabell ---

def test_tva_ar_i_tabellen(kor):
    """Fjolårets utgång (= årets ingång) mot balansräkningens jämförelsekolumn, årets utgång mot årets kolumn,
    och båda årens resultat mot resultaträkningen. Fjolårets ingång finns inte i balansräkningen."""
    _, res = kor(_ek(TVA_AR))
    assert [k for k in res["kontroller"] if k["status"] != "stammer"] == []
    assert set(_mot_br(res)) == {(et, kol) for et in ("Eget kapital 2025-12-31", "Eget kapital 2026-12-31")
                                 for kol in ("Aktiekapital", "Fritt eget kapital", "Totalt eget kapital")}
    mot_rr = [(k["text"], k["kolumnnamn"], k["mot"]["kolumn"]) for k in _s3(res)
              if k.get("jamfort_med") == "resultaträkningen"]
    assert len(mot_rr) == 2 and {kol for _, _, kol in mot_rr} == {0, 1}, mot_rr
    s1 = {(k["text"], k["status"]) for k in res["kontroller"] if k["kontroll"] == "S1"
          and k["avsnittstyp"] == "eget_kapital"}
    assert s1 == {("Eget kapital 2025-12-31", "stammer"), ("Eget kapital 2026-12-31", "stammer")}
    ej = [(b["text"], b["kolumn"]) for b in _ek_belopp(res) if b["status"] not in ("stammer", "bara_i_summa")]
    assert ej == []


def test_tva_ar_med_fel_i_fjolarets_utgang_avviker(kor):
    rader = TVA_AR[:3] + [("Eget kapital 2025-12-31", ["100 000", "5 665 474", "5 765 475"])] + TVA_AR[4:]
    _, res = kor(_ek(rader))
    assert ("Eget kapital 2025-12-31", "Totalt eget kapital") in {(k["text"], k["kolumnnamn"])
                                                                  for k in _s3(res, "avviker")}


# --- rubriker som inte går att para säkert ---

def test_fler_belopp_an_rubriker_kan_inte_kontrolleras_med_skal(kor):
    """Tre rubriker men fyra belopp på raderna: vilken rubrik som hör till vilket belopp går inte att avgöra.
    Tabellen prövas inte mot fel kolumn, och beloppen står inte tysta som okontrollerade: varje belopp får skälet."""
    lagen = [40, 56, 71, 86]
    rader = [("Eget kapital 2025-12-31", ["100 000", "5 197 104", "468 370", "5 765 474"]),
             ("Utdelning", ["", "-400 000", "", "-400 000"]),
             ("Balanseras i ny räkning", ["", "468 370", "-468 370", ""]),
             ("Årets resultat", ["", "", "520 774", "520 774"]),
             ("Eget kapital 2026-12-31", ["100 000", "5 265 474", "520 774", "5 886 248"])]
    dok, res = kor(_ek(rader, lagen=lagen))
    (t,) = _tabeller(dok, "eget_kapital")
    assert not any(k["namn"] for k in t["kolumner"]), t["kolumner"]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]
    belopp = _ek_belopp(res)
    assert belopp and all(b["status"] == "ej_kontrollerad" for b in belopp)
    tysta = [(b["text"], b["kolumn"]) for b in belopp if "ingen kontroll omfattar" in b["orsak"]]
    assert tysta == []
    assert all("rubrik" in b["orsak"] for b in belopp), [b["orsak"] for b in belopp]


# --- testkorpusen: samma kontroller som med namngivna rader ---

@pytest.mark.parametrize("bolag,fil", RENA)
def test_varianten_ger_samma_kontroller_som_namngivna_rader(bolag, fil, kor):
    """Varianten ek_tva_rader_datum i alla rena filer: lika många S1- och S3-kontroller i eget kapital-tabellen som
    med "Belopp vid årets ingång/utgång". Avprickningen räcker inte som mått: den vågräta summeringen prickar av
    varje belopp också när ingång och utgång aldrig jämförs med balansräkningen."""
    from varianter import ek_tva_rader_datum

    def per_kontroll(res):
        return Counter((k["kontroll"], k.get("jamfort_med"), k["status"]) for k in res["kontroller"]
                       if k["avsnittstyp"] == "eget_kapital")

    _, bas = kor(text(bolag, fil), namn="bas.txt")
    _, res = kor(ek_tva_rader_datum(text(bolag, fil)))
    assert per_kontroll(res) == per_kontroll(bas)


# --- S8: årets ingång mot fjolårets utgång ---

def test_daterade_rader_mot_fjolarets_tabell(kor2):
    from varianter import ek_tva_rader_datum

    for ar, fjol in ((ek_tva_rader_datum(HAN), ek_tva_rader_datum(HAN_FJOL)),
                     (ek_tva_rader_datum(HAN), HAN_FJOL), (HAN, ek_tva_rader_datum(HAN_FJOL))):
        res = kor2(ar, fjol)
        s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "eget_kapital"]
        assert len(s8) == 4 and all(k["status"] == "stammer" for k in s8), s8
        assert [k for k in res["kontroller"] if k["status"] != "stammer"] == []
