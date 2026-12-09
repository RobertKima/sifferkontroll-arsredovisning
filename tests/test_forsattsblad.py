"""Försättsblad utan bolagsnamn och räkenskapsår som bara årtal (issue #18, #19).

Från piloten: försättsbladet hade bara "Org nr …" och "Årsredovisning för räkenskapsåret 2025". Bolagsnamnet stod
i sidhuvudet, som inläsningen tar bort, och rapporten fick "räkenskapsåret 2025" som bolagsnamn. Året kändes inte
igen, så årets årsredovisning tolkades som 2024 och jämförelsen med fjolåret uteblev. Alla bolag och belopp är
påhittade (tests/testkorpus).

Varianten forsattsblad_utan_bolagsnamn ligger här och inte i varianter.py, så att den följer med vid en
sammanslagning med övriga testvarianter (issue #21).
"""
import re

import pytest
from conftest import text
from varianter import _forstasidan, _sidor, _text

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las, rensning
from sifferkontroll.konvertering import konvertera
from sifferkontroll.konvertering.motor import _bolagsnamn
from sifferkontroll.kontroller.gemensamt import dokumentets_ar, kolumnens_ar
from sifferkontroll.kontroller.jamforelse import _samma_bolag


def forsattsblad_utan_bolagsnamn(t, sidhuvud=True, ar_som_artal=True):
    """Försättsbladet har bara organisationsnumret och "Årsredovisning för räkenskapsåret ÅÅÅÅ". Bolagsnamnet
    står i ett sidhuvud på varje sida (när sidhuvud=True), utan organisationsnummer."""
    sidor = _sidor(t)
    bolag, orgnr, ar = _forstasidan(sidor)
    sidor[0][1][:5] = [f"Org nr {orgnr}",
                       f"Årsredovisning för räkenskapsåret {ar}" if ar_som_artal
                       else f"Årsredovisning för räkenskapsåret {ar}-01-01 – {ar}-12-31", ""]
    if sidhuvud:
        for s in sidor:
            s[1][:0] = [bolag.ljust(70) + f"Sida {s[0]}", ""]
    return _text(sidor), bolag


def _las(tmp_path, t, namn):
    p = tmp_path / namn
    p.write_text(t, encoding="utf-8")
    return konvertera(las(p))


# ---------- #18: bolagsnamnet ----------

@pytest.mark.parametrize("rad", [
    "Årsredovisning för räkenskapsåret 2025",
    "Årsredovisning för räkenskapsåret 2025-01-01 – 2025-12-31",
    "Årsredovisning för perioden 2025-01-01 – 2025-12-31",
    "Årsredovisning för tiden 2025-07-01 – 2026-06-30",
    "Årsredovisning för 2025",
    "Årsredovisning för 2025-01-01 – 2025-12-31",
])
def test_period_eller_artal_ar_inget_bolagsnamn(rad):
    assert _bolagsnamn(["Org nr 559999-0012", rad]) is None
    assert _bolagsnamn(["Org nr 559999-0012", rad], ["Handelsbolaget Exempel Tolv AB"]) == "Handelsbolaget Exempel Tolv AB"


def test_namn_pa_forsattsbladet_gar_fore_sidhuvudet():
    assert _bolagsnamn(["Årsredovisning för Exempelbolaget Fem AB"], ["Något Annat AB"]) == "Exempelbolaget Fem AB"


@pytest.mark.parametrize("huvud", ["559999-0012", "Årsredovisning 2026", "Handelsbolaget Exempel Tolv AB 559999-0012",
                                   "räkenskapsåret 2026", "2026-12-31", "Belopp i kr"])
def test_sidhuvud_som_inte_ar_ett_namn_godtas_inte(huvud):
    assert _bolagsnamn(["Årsredovisning för räkenskapsåret 2026"], [huvud]) is None


def test_bolagsnamn_ur_sidhuvudet_i_hela_kedjan(tmp_path):
    t, bolag = forsattsblad_utan_bolagsnamn(text("HAN-REN", "arsredovisning_2026.txt"))
    dok = _las(tmp_path, t, "a.txt")
    assert dok["bolag"] == bolag == "Handelsbolaget Exempel Tolv AB"
    assert dok["orgnr"] == "559999-0012"
    assert any("sidhuvud" in x for x in dok["lagningar"])


def test_namnet_ar_okant_utan_namn_pa_forsattsbladet_och_utan_sidhuvud(tmp_path):
    t, _ = forsattsblad_utan_bolagsnamn(text("HAN-REN", "arsredovisning_2026.txt"), sidhuvud=False)
    dok = _las(tmp_path, t, "a.txt")
    assert dok["bolag"] is None  # rapporten skriver "okänt"
    assert "räkenskapsåret" not in str(dok["bolag"])


def test_rapporten_visar_bolagsnamnet_ur_sidhuvudet(tmp_path):
    from openpyxl import load_workbook

    from sifferkontroll import rapport
    t, bolag = forsattsblad_utan_bolagsnamn(text("HAN-REN", "arsredovisning_2026.txt"))
    dok = _las(tmp_path, t, "a.txt")
    ut = tmp_path / "rapport.xlsx"
    rapport.skriv(dok, kontroller.kor(dok), ut)
    celler = [c.value for ws in load_workbook(ut) for rad in ws.iter_rows() for c in rad]
    assert bolag in celler
    assert not any(isinstance(c, str) and c.startswith("räkenskapsåret") for c in celler)


def test_sidhuvudets_text_lamnas_av_rensningen():
    sidor = [(1, ["Exempelbolaget Fem AB   Sida 1", "", "text"]), (2, ["Exempelbolaget Fem AB   Sida 2", "", "mer"])]
    ut, lag, huvuden = rensning.utan_sidhuvud_och_texter(sidor)
    assert len(huvuden) >= 1 and all("Exempelbolaget Fem AB" in h for h in huvuden)
    assert rensning.utan_sidhuvud(sidor) == (ut, lag)


# ---------- #19: räkenskapsåret som bara årtal ----------

def test_rakenskapsaret_som_bara_artal(tmp_path):
    t, _ = forsattsblad_utan_bolagsnamn(text("HAN-REN", "arsredovisning_2026.txt"))
    dok = _las(tmp_path, t, "a.txt")
    assert dokumentets_ar(dok) == 2026
    assert dok["rakenskapsar"]["start"] is None and dok["rakenskapsar"]["ar"] == 2026


def test_datumspannet_ger_samma_ar_som_artalet(tmp_path):
    t, _ = forsattsblad_utan_bolagsnamn(text("HAN-REN", "arsredovisning_2026.txt"), ar_som_artal=False)
    dok = _las(tmp_path, t, "a.txt")
    assert dok["rakenskapsar"] == {"start": "2026-01-01", "slut": "2026-12-31"}
    assert dokumentets_ar(dok) == 2026


def test_artal_i_loptext_ar_inte_rakenskapsaret(tmp_path):
    """Ett årtal efter "räkenskapsåret" långt in i texten (en jämförelse bakåt) styr inte året när försättsbladet
    anger ett annat."""
    t, _ = forsattsblad_utan_bolagsnamn(text("HAN-REN", "arsredovisning_2026.txt"))
    t = t.replace("Styrelsen avger", "Under räkenskapsåret 2024 var läget annorlunda. Styrelsen avger", 1)
    assert dokumentets_ar(_las(tmp_path, t, "a.txt")) == 2026


@pytest.mark.parametrize("namn,ar", [
    ("2026", 2026), ("2026-12-31", 2026), ("2025-07-01–2026-06-30", 2026), ("2025-07-01 – 2026-06-30", 2026),
    ("2025/26", 2026), ("Not 2026", 2026), ("", None), (None, None), ("Not", None),
    ("2025-12-31 2024-12-31", None),  # hopklistrad rubrik: inget tyst val
    ("2025 2024", None),
    ("2025-12-31  2024-12-31  2023-12-31", None),
])
def test_kolumnens_ar(namn, ar):
    assert kolumnens_ar(namn) == ar


def _dok(*tabeller, **mer):
    return {"avsnitt": [{"typ": typ, "tabeller": [{"kolumner": [{"index": i, "namn": n} for i, n in enumerate(k)]}
                                                  for k in kols]} for typ, kols in tabeller], **mer}


def test_dokumentets_ar_tar_det_storsta_aret_over_alla_tabeller():
    dok = _dok(("balansrakning", [["Not", "2025-12-31 2024-12-31"], ["", "2025-12-31", "2024-12-31"]]))
    assert dokumentets_ar(dok) == 2025
    dok = _dok(("resultatrakning", [["", "2024-12-31"]]), ("balansrakning", [["", "2025-12-31", "2024-12-31"]]))
    assert dokumentets_ar(dok) == 2025


def test_hopklistrad_rubrik_i_forsta_tabellen_ger_ratt_ar():
    dok = _dok(("balansrakning", [["Not", "2025-12-31 2024-12-31"], ["", "2025-12-31", "2024-12-31"]]))
    assert dokumentets_ar(dok) == 2025


def test_enbart_hopklistrade_rubriker_ger_inget_ar():
    assert dokumentets_ar(_dok(("balansrakning", [["Not", "2025-12-31 2024-12-31"]]))) is None


def test_rapporten_sager_vad_filerna_lastes_som_nar_aret_inte_gar_att_faststa():
    ar = _dok(("balansrakning", [["Not", "2025-12-31 2024-12-31"]]), orgnr="559999-0012")
    fjol = _dok(("balansrakning", [["", "2024-12-31", "2023-12-31"]]), orgnr="559999-0012")
    fel = _samma_bolag(ar, fjol, dokumentets_ar(ar))
    assert "årets årsredovisning" in fel and "fjolårets" in fel
    assert "okänt" in fel and "2024" in fel
    assert "jämförelsen" in fel.lower() and "gjordes därför inte" in fel


def test_rakenskapsar_som_artal_jamfors_som_fullt_datumspann(tmp_path):
    def kor(ar_som_artal):
        a, _ = forsattsblad_utan_bolagsnamn(text("HAN-REN", "arsredovisning_2026.txt"), ar_som_artal=ar_som_artal)
        f, _ = forsattsblad_utan_bolagsnamn(text("HAN-REN", "fg_arsredovisning_2025.txt"), ar_som_artal=ar_som_artal)
        res = kontroller.kor(_las(tmp_path, a, "a.txt"), fjolar=_las(tmp_path, f, "f.txt"))
        return [(k["kontroll"], k["status"], k["text"]) for k in res["kontroller"]]
    artal, spann = kor(True), kor(False)
    assert any(k[0] == "S8" and k[1] == "stammer" for k in artal), "S8 kördes inte"
    assert not any("avser" in x[2] for x in artal)
    assert artal == spann
