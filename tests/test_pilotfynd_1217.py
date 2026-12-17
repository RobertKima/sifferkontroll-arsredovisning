"""Pilotens fynd 2026-12-17 (issues #115-#122) på det fiktiva fastighetsbolaget i LAG-REN.

Varje issue prövas åt två håll: den rena filen ger grönt (stämmer), och en planterad ändring ger det utfall som
beslutades: rött där siffrorna ska vara lika, grått med orsak där de får skilja sig (räntorna i kassaflödesanalysen).

Bara påhittade bolag och belopp."""
import re

import pytest
from conftest import KORPUS

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

LAG = (KORPUS / "LAG-REN" / "arsredovisning_2026.txt").read_text(encoding="utf-8")


def _kor(tmp_path, t=LAG):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    return kontroller.kor(konvertera(las(p)))


def _byt(t, gammal, ny):
    """Byt en hel rad (som står exakt en gång) och behåll radens bredd så att kolumnerna ligger kvar."""
    assert t.count(gammal) == 1, gammal
    assert len(ny) == len(gammal), (gammal, ny)
    return t.replace(gammal, ny)


def _rader(res, kontroll, text):
    return [k for k in res["kontroller"] if k["kontroll"] == kontroll and text in k["text"]]


@pytest.fixture(scope="module")
def ren(tmp_path_factory):
    return _kor(tmp_path_factory.mktemp("lag"))


def test_ren_fil_har_inga_avvikelser(ren):
    s = ren["sammanfattning"]
    assert s["belopp_avviker"] == 0
    assert not [k for k in ren["kontroller"] if k["status"] == "avviker"]
    assert s["belopp_avprickade"] / s["belopp_totalt"] >= 0.90


# --- #115: Utgående restvärde enligt plan är notens redovisade värde --------------------------------------------

def test_115_restvarde_enligt_plan_mot_balansrakningen(ren):
    k = _rader(ren, "S4", "Not 2: Utgående restvärde enligt plan mot Förvaltningsfastigheter")
    assert [x["status"] for x in k] == ["stammer", "stammer"]


def test_115_avskrivningsraden_i_rr_gor_inte_noten_grå(ren):
    """Avskrivningar i resultaträkningen hänvisar till samma not; det får inte ge 'flera Utgående-rader'."""
    not2 = [k for k in ren["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith("Not 2")]
    assert not2 and all(k["status"] == "stammer" for k in not2)


def test_115_avvikande_restvarde_blir_rott(tmp_path):
    t = _byt(LAG, "Utgående restvärde enligt plan                                                                    60 000",
             "Utgående restvärde enligt plan                                                                    61 000")
    res = _kor(tmp_path, t)
    k = _rader(res, "S4", "Not 2: Utgående restvärde enligt plan")
    assert "avviker" in [x["status"] for x in k]


# --- #116: soliditet med en enda rad Obeskattade reserver --------------------------------------------------------

def test_116_soliditet_med_ensam_obeskattad_rad(ren):
    k = _rader(ren, "S6", "Soliditet")
    assert [x["status"] for x in k] == ["stammer", "stammer"]
    assert "obeskattade reserver" in k[0]["formel"]


def test_116_fel_soliditet_blir_rott(tmp_path):
    t = _byt(LAG, "Soliditet (%)                                                                                         29",
             "Soliditet (%)                                                                                         35")
    res = _kor(tmp_path, t)
    assert _rader(res, "S6", "Soliditet")[0]["status"] == "avviker"


# --- #117: Likvida medel-noten mot kassaflödesanalysen ----------------------------------------------------------

def test_117_likvida_medel_noten_mot_kassaflodesanalysen(ren):
    k = _rader(ren, "S4", "Not 8: Likvida medel i kassaflödesanalysen mot Likvida medel vid årets slut")
    assert [x["status"] for x in k] == ["stammer", "stammer"]
    assert {x["jamfort_med"] for x in k} == {"kassaflödesanalysen"}


def test_117_banktillgodohavanden_ar_avprickade(ren):
    b = [x for x in ren["belopp"] if x["text"] == "Banktillgodohavanden"]
    assert b and all(x["status"] == "stammer" for x in b)


def test_117_likvida_medel_i_kfa_mot_balansrakningen(ren):
    slut = _rader(ren, "S14", "Likvida medel vid årets slut")
    borjan = _rader(ren, "S14", "Likvida medel vid årets början")
    assert [x["status"] for x in slut] == ["stammer", "stammer"]
    assert [x["status"] for x in borjan] == ["stammer"]
    assert borjan[0]["mot"]["kolumn"] == 1  # årets början mot jämförelseårets balansräkning


def test_117_avvikande_likvida_medel_blir_rott(tmp_path):
    t = _byt(LAG, "Likvida medel vid årets slut                                                          8            1 500",
             "Likvida medel vid årets slut                                                          8            1 600")
    res = _kor(tmp_path, t)
    assert "avviker" in [x["status"] for x in _rader(res, "S14", "Likvida medel vid årets slut")]


# --- #118: post med två noter, specifikationsnotens summa -------------------------------------------------------

def test_118_bada_noterna_provas_mot_posten(ren):
    k3 = _rader(ren, "S4", "Not 3: Utgående redovisat värde mot Andelar i koncernföretag")
    k4 = _rader(ren, "S4", "Not 4: Summa mot Andelar i koncernföretag")
    assert [x["status"] for x in k3] == ["stammer", "stammer"]
    assert [x["status"] for x in k4] == ["stammer", "stammer"]
    assert [x["kolumnnamn"] for x in k4] == ["Bokfört värde 2026-12-31", "Bokfört värde 2025-12-31"]


def test_118_fel_i_specifikationens_summa_blir_rott(tmp_path):
    """Posten hänvisar till två noter och det räcker att en av dem har beloppet (så som förut), så felet syns i
    summakontrollen (S5) och inte i notkopplingen."""
    rad = next(r for r in LAG.splitlines() if r.strip().startswith("1 000") and r.rstrip().endswith("800"))
    t = _byt(LAG, rad, rad.replace("1 000", "1 100"))
    res = _kor(tmp_path, t)
    k = [x for x in res["kontroller"] if x["kontroll"] == "S5" and x["tabell"] == "t8"]
    assert [x["status"] for x in k] == ["avviker", "stammer"]


# --- #119: summa utan namn får en läsbar text ------------------------------------------------------------------

def test_119_delsumma_utan_namn_har_text(ren):
    k = [x for x in ren["kontroller"] if x["kontroll"] == "S5" and x["tabell"] == "t8"]
    assert k and all(x["text"].startswith("Delsumma utan namn (Dotterbolaget Exempel Ett AB") for x in k)
    assert not [x for x in ren["kontroller"] if re.search(r"Summa\s*[–-]\s*\.", x["text"])]


# --- #120: skattenotens resultat före skatt ---------------------------------------------------------------------

def test_120_skattenoten_mot_resultatrakningen(ren):
    k = _rader(ren, "S15", "Redovisat resultat före skatt")
    assert [x["status"] for x in k] == ["stammer", "stammer"]
    assert "ingen rad Resultat före skatt" in k[0]["anmarkning"]


def test_120_fel_resultat_fore_skatt_blir_rott(tmp_path):
    t = _byt(LAG, "Redovisat resultat före skatt                                                                      3 500",
             "Redovisat resultat före skatt                                                                      4 000")
    res = _kor(tmp_path, t)
    assert "avviker" in [x["status"] for x in _rader(res, "S15", "Redovisat resultat före skatt")]


# --- #121: tabell med ingående och utgående balans för uppskjuten skatt ----------------------------------------

def test_121_balanstabellen_mot_balansrakningen(ren):
    k = _rader(ren, "S4", "Not 6: Summa (Balans per")
    assert sorted((x["kolumnnamn"], x["mot"]["kolumn"], x["status"]) for x in k) == [
        ("Balans per 2026-01-01", 1, "stammer"), ("Balans per 2026-12-31", 0, "stammer")]


def test_121_balanstabellens_rader_gar_ihop(ren):
    k = _rader(ren, "S5", "förändringarna mot Balans per 2026-12-31")
    assert len(k) == 2 and all(x["status"] == "stammer" for x in k)


def test_121_fel_i_balanstabellen_blir_rott(tmp_path):
    gammal = "Summa                                                                      1 000                     200                   1 200"
    t = _byt(LAG, gammal, gammal[:-5] + "1 300")
    res = _kor(tmp_path, t)
    statusar = [x["status"] for x in _rader(res, "S4", "Not 6: Summa (Balans per 2026-12-31)")]
    statusar += [x["status"] for x in _rader(res, "S5", "Not 6: Summa, Balans per")]
    assert "avviker" in statusar


# --- #122: kassaflödesanalysens rörelseresultat och räntor mot resultaträkningen -------------------------------

def test_122_rorelseresultat_och_rantor_stammer(ren):
    for text in ("Rörelseresultat mot resultaträkningen", "Erhållen ränta", "Erlagd ränta"):
        assert [x["status"] for x in _rader(ren, "S14", text)] == ["stammer", "stammer"], text


def test_122_avvikande_rorelseresultat_blir_rott(tmp_path):
    """Rörelseresultat står både i RR och i kassaflödesanalysen; bara kassaflödesanalysens rad (sida 6) ändras."""
    delar = LAG.split("=== SIDA 6 ===")
    gammal = next(r for r in delar[1].splitlines() if r.startswith("Rörelseresultat"))
    delar[1] = delar[1].replace(gammal, gammal.replace("5 000", "5 100"), 1)
    res = _kor(tmp_path, "=== SIDA 6 ===".join(delar))
    assert "avviker" in [x["status"] for x in _rader(res, "S14", "Rörelseresultat mot resultaträkningen")]


def test_122_avvikande_ranta_blir_gra_med_orsak_aldrig_rod(tmp_path):
    t = _byt(LAG, "Erlagd ränta                                                                                      -1 300",
             "Erlagd ränta                                                                                      -1 250")
    res = _kor(tmp_path, t)
    k = _rader(res, "S14", "Erlagd ränta")
    assert [x["status"] for x in k] == ["kan_ej_kontrolleras", "stammer"]
    assert k[0]["orsak"]
    assert not [x for x in res["kontroller"] if x["kontroll"] == "S14" and x["status"] == "avviker"]
