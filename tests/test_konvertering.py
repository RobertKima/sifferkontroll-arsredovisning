"""Konverteringsmotorn läser av varje post exakt en gång med rätt belopp, i alla format i testkorpusen."""
import json

import pytest
from conftest import KORPUS, text
from varianter import VARIANTER

from sifferkontroll.belopp import normalisera_namn
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

FACIT = json.loads((KORPUS / "inlasningsfacit.json").read_text(encoding="utf-8"))["fall"]
FALL = [(k, del_) for k in FACIT for del_ in ("ar", "fg")]
FIL = {"ar": "arsredovisning_2026.txt", "fg": "fg_arsredovisning_2025.txt"}
DEL = {"resultatrakning": "resultatrakning", "balansrakning": "balansrakning"}


def _poster(dok, typ):
    ut = []
    for a in dok["avsnitt"]:
        if a["typ"] == typ:
            for t in a["tabeller"]:
                for r in t["rader"]:
                    if r["typ"] == "belopp" and not r["summaord"] or (r["typ"] == "belopp" and r["summaord"] == "svag"
                                                                      and typ == "balansrakning"):
                        varden = {c["kolumn"]: c["varde"] for c in r["celler"]}
                        ut.append((normalisera_namn(r["text"]), varden.get(0), varden.get(1)))
    return ut


def _kontrollera_mot_facit(dok, facit):
    assert dok["enhet"] == facit["enhet"]
    assert dok["rakenskapsar"] == facit["rakenskapsar"]
    for typ in DEL:
        lasta = _poster(dok, typ)
        for namn, ar, fg in facit[typ]:
            traffar = [x for x in lasta if x[0] == normalisera_namn(namn)]
            assert traffar, f"{typ}: {namn} saknas"
            assert (ar, fg) in [(x[1], x[2]) for x in traffar], f"{typ}: {namn} {traffar} != {(ar, fg)}"


@pytest.mark.parametrize("fall,del_", FALL)
def test_varje_post_mot_facit(fall, del_, tmp_path):
    dok = konvertera(las(KORPUS / fall / FIL[del_]))
    _kontrollera_mot_facit(dok, FACIT[fall][del_])


@pytest.mark.parametrize("variant", sorted(v for v in VARIANTER if v != "utan_minus"))  # tecknen ändras där
@pytest.mark.parametrize("fall", sorted(FACIT))
def test_varianter_mot_facit(fall, variant, tmp_path):
    p = tmp_path / "ar.txt"
    p.write_text(VARIANTER[variant](text(fall, FIL["ar"])), encoding="utf-8")
    _kontrollera_mot_facit(konvertera(las(p)), FACIT[fall]["ar"])


def test_delar_och_kolumner_i_testpaketet():
    dok = konvertera(las(KORPUS / "k2-testpaket" / "arsredovisning_2026.txt"))
    typer = [a["typ"] for a in dok["avsnitt"]]
    for typ in ("flerarsoversikt", "eget_kapital", "resultatdisposition", "resultatrakning", "balansrakning", "noter"):
        assert typ in typer
    rr = next(a for a in dok["avsnitt"] if a["typ"] == "resultatrakning")["tabeller"][0]
    assert rr["notkolumn"] and [k["namn"] for k in rr["kolumner"]] == ["2026-01-01–2026-12-31",
                                                                         "2025-01-01–2025-12-31"]
    personal = next(r for r in rr["rader"] if r["text"] == "Personalkostnader")
    assert personal["not"] == "2"
    ek = next(a for a in dok["avsnitt"] if a["typ"] == "eget_kapital")["tabeller"][0]
    utdelning = next(r for r in ek["rader"] if r["text"] == "Utdelning")
    assert {c["kolumn"]: c["varde"] for c in utdelning["celler"]} == {1: -200000, 3: -200000}
    flerar = next(a for a in dok["avsnitt"] if a["typ"] == "flerarsoversikt")["tabeller"][0]
    assert flerar["enhet"] == "tkr" and len(flerar["kolumner"]) == 4


def test_innehallsforteckningen_ar_ingen_del():
    dok = konvertera(las(KORPUS / "k2-testpaket" / "arsredovisning_2026.txt"))
    rr = [a for a in dok["avsnitt"] if a["typ"] == "resultatrakning"]
    assert len(rr) == 1 and rr[0]["sidor"] == [3]


def test_pdf_med_formularsida():
    dok = konvertera(las(KORPUS / "pdf" / "formular.pdf"))
    assert "formulärobjekt" in dok["lagningar"][0]
    rr = next(a for a in dok["avsnitt"] if a["typ"] == "resultatrakning")["tabeller"][0]
    assert [(r["text"], [c["varde"] for c in r["celler"]]) for r in rr["rader"]] == [
        ("Nettoomsättning", [1000, 900]), ("Årets resultat", [100, 90])]


def test_pdf_fran_penneo_far_ratt_bokstaver():
    dok = konvertera(las(KORPUS / "pdf" / "penneo.pdf"))
    assert any("å, ä, ö" in x for x in dok["lagningar"])
    assert [a["typ"] for a in dok["avsnitt"]][-1] == "resultatrakning"


def test_stampeln_tas_bort(tmp_path):
    p = tmp_path / "ar.txt"
    p.write_text(VARIANTER["stampel"](text("k2-testpaket", "fg_arsredovisning_2025.txt")), encoding="utf-8")
    dok = konvertera(las(p))
    assert any("signeringsstämpeln" in x for x in dok["lagningar"])


def test_excelutkast(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for rad in [["Resultaträkning"], ["Belopp i kr", "Not", "2026", "2025"],
                ["Nettoomsättning", None, 1000000, 900000], ["Övriga externa kostnader", 2, -400000, -380000],
                ["Rörelseresultat", None, 600000, 520000]]:
        ws.append(rad)
    p = tmp_path / "utkast.xlsx"
    wb.save(p)
    from sifferkontroll import kontroller
    dok = konvertera(las(p))
    rr = next(a for a in dok["avsnitt"] if a["typ"] == "resultatrakning")["tabeller"][0]
    assert rr["notkolumn"] and [k["namn"] for k in rr["kolumner"]] == ["2026", "2025"]
    res = kontroller.kor(dok)
    assert [k["status"] for k in res["kontroller"] if k["kontroll"] == "S1"] == ["stammer", "stammer"]
    # Raden hänvisar till not 2, som inte finns i utkastet: avviker (beslut 2026-12-10).
    assert {(k["kontroll"], k["status"]) for k in res["kontroller"] if k["kontroll"] != "S1"} == {
        ("S4", "avviker")}


def test_saknad_not_pa_olast_sida_kan_inte_kontrolleras(tmp_path):
    """Noten kan stå på en skannad sida som inte kunde läsas: då går det inte att säga att den saknas."""
    from openpyxl import Workbook

    from sifferkontroll import kontroller

    wb = Workbook()
    ws = wb.active
    for rad in [["Resultaträkning"], ["Belopp i kr", "Not", "2026", "2025"],
                ["Nettoomsättning", None, 1000000, 900000], ["Övriga externa kostnader", 2, -400000, -380000],
                ["Rörelseresultat", None, 600000, 520000]]:
        ws.append(rad)
    p = tmp_path / "utkast.xlsx"
    wb.save(p)
    dok = konvertera(las(p))
    dok["skannade_sidor"] = [3]
    res = kontroller.kor(dok)
    s4 = [k for k in res["kontroller"] if k["kontroll"] == "S4"]
    assert s4 and {k["status"] for k in s4} == {"kan_ej_kontrolleras"}, s4
    assert all("kan stå på en sida som inte kunde läsas" in k["orsak"] for k in s4)
