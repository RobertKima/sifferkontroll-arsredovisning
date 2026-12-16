"""Issue #70, från piloten: i noter med ingående och utgående värden ska årets ingående värde stämmas av mot
fjolårets utgående (S11). Två avstämningar: inom årets fil mot jämförelsekolumnens utgående rad i samma not, och mot
fjolårets utgående rad i fjolårets not när fjolårets årsredovisning anges.

Återskapat på det fiktiva testbolaget HAN-REN; inga verkliga årsredovisningar används. HAN-REN:s not 3 Inventarier,
verktyg och installationer har anskaffningsvärden (ingående 1 555 000, utgående i fjol 1 555 000) och ackumulerade
avskrivningar (ingående -870 000, utgående i fjol -870 000). Fallen nedan ändrar beloppen så att notens egna summor
(S5) och avskrivningarna mot resultaträkningen (S10) står kvar, och prövar bara S11."""
import re

import pytest
from conftest import RENA, text
from test_avskrivningar import _satt
from test_disposition_enhet import _byt

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera
from sifferkontroll.kontroller import ingaende

HAN = text("HAN-REN", "arsredovisning_2026.txt")
HAN_FG = text("HAN-REN", "fg_arsredovisning_2025.txt")
NOT3 = "Not 3 Inventarier, verktyg och installationer"


def _notrad(t, namn):
    """Raden i not 3 som börjar med namn."""
    i = t.index(NOT3)
    return re.search(rf"^{re.escape(namn)} .*$", t[i:], flags=re.M).group()


def _andra(t, namn, varden):
    """Byt beloppen på raden namn i not 3 mot varden (i år, i fjol), där de gamla stod."""
    rad = _notrad(t, namn)
    return _byt(t, rad, _satt(rad, varden))


def _kor(tmp_path, t, fjol=None):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    fj = None
    if fjol is not None:
        f = tmp_path / "fjol.txt"
        f.write_text(fjol, encoding="utf-8")
        fj = konvertera(las(f))
    return dok, kontroller.kor(dok, fjolar=fj)


def _s11(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S11"]


def _inom(res):
    return {k["text"].split(":")[0]: k for k in res["kontroller"]
            if k["kontroll"] == "S11" and k.get("jamfort_med") == "jämförelsekolumnen i samma not"}


def _mot_fjol(res):
    return {k["text"].split(":")[0]: k for k in res["kontroller"]
            if k["kontroll"] == "S11" and (k.get("jamfort_med") or "").startswith("fjolårets")}


def _belopp(res, text, kolumn):
    return next(c for c in res["belopp"] if c["text"] == text and c["kolumn"] == kolumn and c["avsnittstyp"] == "noter")


def _ovriga_larm(res):
    # S12 räknas inte: fallen fyller ut noten med en ensam omklassificering, som saknar motpost (issue #91)
    return [(k["kontroll"], k["text"], k.get("orsak")) for k in res["kontroller"]
            if k["kontroll"] not in ("S11", "S8", "S12") and k["status"] != "stammer"]


# ---------- paren ----------

@pytest.mark.parametrize("ing,utg", [
    ("Ingående anskaffningsvärden", "Utgående anskaffningsvärden"),
    ("Ingående anskaffningsvärde", "Utgående anskaffningsvärden"),
    ("Ingående ackumulerade avskrivningar", "Utgående ackumulerade avskrivningar"),
    ("Ingående ackumulerade avskrivningar", "Utgående avskrivningar"),
    ("Ingående ackumulerade nedskrivningar", "Utgående ackumulerade nedskrivningar"),
    ("Ingående uppskrivningar", "Utgående uppskrivningar"),
    ("Ingående fordringar", "Utgående fordringar"),
    ("Ingående av- och nedskrivningar", "Utgående av- och nedskrivningar"),
])
def test_ingaende_och_utgaende_rad_med_samma_slag_ar_ett_par(ing, utg):
    a, b = ingaende._slag(ing), ingaende._slag(utg)
    assert a[0] == "ing" and b[0] == "utg" and a[1] == b[1]


@pytest.mark.parametrize("namn", ["Utgående redovisat värde", "Redovisat värde", "Inköp", "Årets avskrivningar",
                                  "Ingående", "Ingående moms", "Utgående moms", "Ingående mervärdesskatt",
                                  "Utgående mervärdesskatt"])
def test_andra_rader_ar_inga_ingaende_eller_utgaende_varden(namn):
    assert ingaende._slag(namn) is None


def test_anskaffningsvarden_paras_inte_med_avskrivningar():
    assert ingaende._slag("Ingående anskaffningsvärden")[1] != ingaende._slag("Utgående avskrivningar")[1]


# ---------- rena filer ----------

@pytest.mark.parametrize("bolag,fil", RENA)
def test_rena_filer_stammer_inom_aret(bolag, fil, tmp_path):
    _, res = _kor(tmp_path, text(bolag, fil))
    s11 = _s11(res)
    assert s11 and all(k["status"] == "stammer" for k in s11), s11
    assert all(k["jamfort_med"] == "jämförelsekolumnen i samma not" for k in s11)  # ingen fjolårsfil


def test_han_stammer_for_anskaffningsvarden_och_avskrivningar(tmp_path):
    _, res = _kor(tmp_path, HAN, HAN_FG)
    inom, fjol = _inom(res), _mot_fjol(res)
    assert set(inom) == set(fjol) == {"Ingående anskaffningsvärden", "Ingående avskrivningar"}
    for k in list(inom.values()) + list(fjol.values()):
        assert k["status"] == "stammer", k
    assert inom["Ingående anskaffningsvärden"]["angivet"] == 1555000
    assert inom["Ingående anskaffningsvärden"]["mot"]["text"] == "Utgående anskaffningsvärden"
    assert fjol["Ingående avskrivningar"]["fjolar"]["dokument"] == "fjolar"
    assert fjol["Ingående avskrivningar"]["beraknat"] == -870000


def test_stammer_prickar_av_ingaende_raden_och_utgaende_i_jamforelsekolumnen(tmp_path):
    dok, res = _kor(tmp_path, HAN)
    k = _inom(res)["Ingående anskaffningsvärden"]
    ing = _belopp(res, "Ingående anskaffningsvärden", k["kolumn"])
    utg = _belopp(res, "Utgående anskaffningsvärden", k["mot"]["kolumn"])
    assert ing["status"] == "stammer"  # var bara term i notens summa före issue #70
    assert utg["status"] == "stammer"
    assert any(res["kontroller"][i]["kontroll"] == "S11" for i in ing["kontroller"])


# ---------- avviker inom årets fil ----------

def _han_avviker_inom_aret():
    """Ingående anskaffningsvärden 1 565 000 (inköpen 230 000 så att utgående står kvar), och ingående avskrivningar
    -880 000 med en omklassificering 10 000 så att utgående står kvar; jämförelsekolumnen är oförändrad."""
    t = _andra(HAN, "Ingående anskaffningsvärden", [1565000, 1345000])
    t = _andra(t, "Inköp", [230000, 210000])
    t = _andra(t, "Ingående avskrivningar", [-880000, -698000])
    rad = _notrad(t, "Årets avskrivningar")
    omkl = "Omklassificeringar" + " " * (rad.index("-186 000") - len("Omklassificeringar") + 1) + "10 000"
    return _byt(t, rad, f"{omkl}\n{rad}")


def test_avviker_inom_aret_visas_pa_den_ingaende_raden(tmp_path):
    _, res = _kor(tmp_path, _han_avviker_inom_aret())
    inom = _inom(res)
    a, b = inom["Ingående anskaffningsvärden"], inom["Ingående avskrivningar"]
    assert a["status"] == b["status"] == "avviker"
    assert (a["angivet"], a["beraknat"], a["differens"]) == (1565000, 1555000, 10000)
    assert (b["angivet"], b["beraknat"], b["differens"]) == (-880000, -870000, -10000)
    assert _belopp(res, "Ingående anskaffningsvärden", a["kolumn"])["status"] == "avviker"
    assert _ovriga_larm(res) == []  # notens summor och avskrivningarna mot resultaträkningen står kvar


def test_avviker_inom_aret_syns_ocksa_mot_fjolaret(tmp_path):
    _, res = _kor(tmp_path, _han_avviker_inom_aret(), HAN_FG)
    fjol = _mot_fjol(res)
    assert fjol["Ingående anskaffningsvärden"]["status"] == "avviker"
    assert fjol["Ingående avskrivningar"]["status"] == "avviker"
    assert fjol["Ingående anskaffningsvärden"]["beraknat"] == 1555000


# ---------- avviker mot fjolårets fil ----------

def test_avviker_mot_fjolaret_men_stammer_inom_aret(tmp_path):
    # Fjolårets not har utgående anskaffningsvärden 1 565 000 och utgående avskrivningar -875 000 (fjolårets egna
    # summor prövas inte här). Årets fil hänger ihop med sig själv.
    fg = _andra(HAN_FG, "Utgående anskaffningsvärden", [1565000, 1345000])
    fg = _andra(fg, "Utgående avskrivningar", [-875000, -698000])
    _, res = _kor(tmp_path, HAN, fg)
    inom, fjol = _inom(res), _mot_fjol(res)
    assert all(k["status"] == "stammer" for k in inom.values())
    a, b = fjol["Ingående anskaffningsvärden"], fjol["Ingående avskrivningar"]
    assert a["status"] == b["status"] == "avviker"
    assert (a["angivet"], a["beraknat"], a["differens"]) == (1555000, 1565000, -10000)
    assert (b["angivet"], b["beraknat"], b["differens"]) == (-870000, -875000, 5000)
    assert a["fjolar"]["text"] == "Utgående anskaffningsvärden"
    assert _belopp(res, "Ingående anskaffningsvärden", a["kolumn"])["status"] == "avviker"


# ---------- saknad fjolårsfil ----------

def test_utan_fjolarsfil_gors_bara_avstamningen_inom_aret(tmp_path):
    _, res = _kor(tmp_path, HAN)
    assert _mot_fjol(res) == {}
    assert len(_inom(res)) == 2
    assert all(k["status"] == "stammer" for k in _s11(res))


def test_utan_fjolarsfil_hittas_felet_inom_aret_anda(tmp_path):
    _, res = _kor(tmp_path, _han_avviker_inom_aret())
    assert _mot_fjol(res) == {}
    assert {k["status"] for k in _inom(res).values()} == {"avviker"}


# ---------- kan inte kontrolleras ----------

def test_fjolarets_not_utan_motsvarande_rad_kan_inte_kontrolleras(tmp_path):
    # Fjolårets not 3 har ingen rad Utgående avskrivningar (raden heter något annat).
    rad = _notrad(HAN_FG, "Utgående avskrivningar")
    fg = _byt(HAN_FG, rad, rad.replace("Utgående avskrivningar", "Avskrivningar vid årets slut", 1))
    _, res = _kor(tmp_path, HAN, fg)
    fjol = _mot_fjol(res)
    assert fjol["Ingående anskaffningsvärden"]["status"] == "stammer"
    k = fjol["Ingående avskrivningar"]
    assert k["status"] == "kan_ej_kontrolleras"
    assert "ingen rad som motsvarar Ingående avskrivningar" in k["orsak"]
    assert _inom(res)["Ingående avskrivningar"]["status"] == "stammer"


def test_utgaende_rad_utan_belopp_i_jamforelsekolumnen_kan_inte_kontrolleras(tmp_path):
    rad = _notrad(HAN, "Utgående anskaffningsvärden")
    t = _byt(HAN, rad, rad[:rad.index("1 795 000") + len("1 795 000")])
    _, res = _kor(tmp_path, t)
    k = _inom(res)["Ingående anskaffningsvärden"]
    assert k["status"] == "kan_ej_kontrolleras"
    assert "inget belopp i jämförelsekolumnen" in k["orsak"]


def test_ny_not_som_inte_finns_i_fjol_ger_ingen_avstamning_mot_fjolaret(tmp_path):
    t = _byt(HAN, NOT3, "Not 3 Inventarier och datorer")
    _, res = _kor(tmp_path, t, HAN_FG)
    assert _mot_fjol(res) == {}  # S8 redovisar att noten saknas i fjol
    assert {k["status"] for k in _inom(res).values()} == {"stammer"}


def test_fjolarsfil_for_fel_ar_ger_ingen_avstamning_mot_fjolaret(tmp_path):
    _, res = _kor(tmp_path, HAN, HAN)  # samma år två gånger: S8 säger varför
    assert _mot_fjol(res) == {}


# ---------- rapporten ----------

def test_kontrollen_har_ett_namn_i_klartext():
    assert "S11" in kontroller.KONTROLLER
    assert rapport.KONTROLLNAMN["S11"][0].isupper()


def _tab(namn):
    return {"kolumner": [{"index": i, "namn": n} for i, n in enumerate(namn)]}


@pytest.mark.parametrize("namn,ar,lage,vantat", [
    (["2026", "2025"], 2026, 0, 0), (["2026", "2025"], 2025, 1, 1),
    ([None, None], 2026, 0, 0), ([None, None], 2025, 1, 1), (["", ""], 2025, 1, 1),
    (["Byggnader och mark", "Inventarier"], 2026, 0, None),  # kategorier, inte år
    (["Byggnader och mark", "Inventarier"], 2025, 1, None),
    (["Aktiekapital", "Balanserat resultat", "Summa"], 2025, 1, None),
])
def test_kolumner_med_textrubriker_utan_ar_ger_ingen_avstamning(namn, ar, lage, vantat):
    assert ingaende._arskolumn(_tab(namn), ar, lage) == vantat
