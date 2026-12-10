"""Avläsningen avbryts efter underskrifterna (issue #60): en efterhängd revisionsberättelse och signeringstjänstens logg
läses inte in och ger inga rader i rapporten, och rapporten säger efter vilken sida avläsningen avbröts.

Pilotfilen finns inte i repot. Allt här bygger på syntetiska varianter (tests/varianter.py) av påhittade bolag."""
import json

import pytest
from openpyxl import load_workbook

from conftest import BOLAG, text
from sifferkontroll import avlasning, kontroller, rapport
from sifferkontroll.__main__ import main
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera
from varianter import (VARIANTER, revisionsberattelse_efter, revisionsberattelse_och_logg,
                       revisionsberattelse_samma_sida, signeringssida, _sidor)

AR = "arsredovisning_2026.txt"
EFTER = ["revisionsberattelse_efter", "revisionsberattelse_samma_sida", "revisionsberattelse_och_logg",
         "signeringssida"]
# Det som bara står efter underskrifterna i varianterna: ska aldrig synas i dokumentet eller rapporten.
EFTERHANGT = ("Efterhängd testpost", "Kontrollerade poster", "999 111", "Dokument-ID", "Händelselogg", "BankID")


def _dok(tmp_path, txt, namn="ar.txt"):
    p = tmp_path / namn
    p.write_text(txt, encoding="utf-8")
    dok = konvertera(las(p))
    return dok, kontroller.kor(dok)


def _alla_texter(dok):
    ut = []
    for a in dok["avsnitt"]:
        ut += [r["text"] for t in a["tabeller"] for r in t["rader"]] + [x["text"] for x in a["text"]]
        ut += [x["text"] for x in a["stycken"]]
    return ut


def _sista_sida(txt):
    return _sidor(txt)[-1][0]


@pytest.mark.parametrize("bolag", BOLAG)
def test_rena_arsredovisningar_avbryts_inte(bolag, tmp_path):
    """Underskrifterna är sista sidan i korpusen: inget efter dem, inget avbrott och ingen rad i rapporten om det."""
    dok, _ = _dok(tmp_path, text(bolag, AR))
    assert dok["avbrott"] is None


@pytest.mark.parametrize("variant", EFTER)
@pytest.mark.parametrize("bolag", BOLAG)
def test_efter_underskrifterna_laser_inget_och_resultatet_ar_detsamma(bolag, variant, tmp_path):
    ren = text(bolag, AR)
    dok0, res0 = _dok(tmp_path, ren, "ren.txt")
    dok, res = _dok(tmp_path, VARIANTER[variant](ren))
    assert dok["avbrott"] is not None
    assert dok["avbrott"]["efter_sida"] == _sista_sida(ren)
    assert dok["avbrott"]["text"].startswith(f"Avläsningen avbröts efter underskrifterna på sida {_sista_sida(ren)}")
    assert res["sammanfattning"] == res0["sammanfattning"]
    assert [k for k in res["kontroller"] if k["status"] == "avviker"] == \
           [k for k in res0["kontroller"] if k["status"] == "avviker"]
    alla = " | ".join(_alla_texter(dok))
    for ord_ in EFTERHANGT:
        assert ord_ not in alla
    assert all(v["sida"] is None or v["sida"] <= _sista_sida(ren) for v in dok["varningar"])
    assert {r for a in dok["avsnitt"] for r in a["sidor"]} <= set(range(1, _sista_sida(ren) + 1))


@pytest.mark.parametrize("variant", ["revisionsberattelse_efter", "revisionsberattelse_och_logg"])
def test_sidorna_efter_ar_angivna_och_tas_inte_in(variant, tmp_path):
    ren = text("HAN-REN", AR)
    sista = _sista_sida(ren)
    dok, _ = _dok(tmp_path, VARIANTER[variant](ren))
    a = dok["avbrott"]
    assert a["forsta_avskuren"] == sista + 1
    assert a["avskurna_sidor"][0] == sista + 1 and a["avkortad_sida"] is None
    assert f"sida {sista + 1}" in a["text"] and "lästes inte" in a["text"]


def test_revisionsberattelse_pa_samma_sida_kapar_sidan_vid_rubriken(tmp_path):
    ren = text("HAN-REN", AR)
    dok, _ = _dok(tmp_path, revisionsberattelse_samma_sida(ren))
    a = dok["avbrott"]
    assert a["efter_sida"] == a["avkortad_sida"] == _sista_sida(ren)
    assert a["avskurna_sidor"] == []
    assert "samma sida" in a["text"]


def test_rapporten_anger_avbrottet_pa_oversikten(tmp_path):
    dok, res = _dok(tmp_path, revisionsberattelse_och_logg(text("HAN-REN", AR)))
    rapport.skriv(dok, res, tmp_path / "r.xlsx")
    wb = load_workbook(tmp_path / "r.xlsx")
    oversikt = [str(c.value) for rad in wb["Översikt"].iter_rows() for c in rad if c.value]
    assert any("Avläsningen avbröts efter underskrifterna på sida 7" in t for t in oversikt)
    for ws in wb:  # inga rader från sidorna efter underskrifterna någonstans i rapporten
        alla = " ".join(str(c.value) for rad in ws.iter_rows() for c in rad if c.value)
        assert "Kontrollerade poster" not in alla and "999 111" not in alla and "Händelselogg" not in alla


def test_utskriften_namner_avbrottet(tmp_path, capsys):
    p = tmp_path / "ar.txt"
    p.write_text(revisionsberattelse_efter(text("HAN-REN", AR)), encoding="utf-8")
    main([str(p), "--rapport", str(tmp_path / "r.xlsx")])
    assert "Avläsningen avbröts efter underskrifterna på sida 7" in capsys.readouterr().out


def test_underskrifter_fore_noterna_avbryter_inte(tmp_path):
    """Skyddet: en ort-och-datum-rad före noterna är inte slutet. Noterna efter den läses fortfarande."""
    ren = text("HAN-REN", AR)
    sidor = _sidor(ren)
    i = next(i for i, (_, rader) in enumerate(sidor) if any(r.strip() == "Noter" or r.startswith("Not 1") for r in rader))
    sidor[i][1][:0] = ["Underskrifter", "Örebro den 19 mars 2027", "", "________________________________",
                       "Lars Exempelsson", "Styrelseordförande", ""]
    txt = "\n".join(f"=== SIDA {n} ===\n" + "\n".join(r) for n, r in sidor) + "\n"
    dok, res = _dok(tmp_path, txt)
    ren_dok, ren_res = _dok(tmp_path, ren, "ren.txt")
    assert res["sammanfattning"]["belopp_totalt"] == ren_res["sammanfattning"]["belopp_totalt"]


def test_ingen_underskrift_ger_inget_avbrott(tmp_path):
    ren = text("HAN-REN", AR)
    sidor = _sidor(ren)
    sidor[-1][1] = [r for r in sidor[-1][1] if "den" not in r.split()[:1]]
    txt = "\n".join(f"=== SIDA {n} ===\n" + "\n".join(r) for n, r in sidor) + "\n"
    txt = txt.replace("Underskrifter", "Avslutande text").replace("Örebro den 19 mars 2027", "Örebro 2027")
    dok, _ = _dok(tmp_path, txt)
    assert dok["avbrott"] is None


def test_pdf_med_revisionsberattelse_och_logg(tmp_path):
    """Samma sak i en riktig pdf med textlager."""
    pytest.importorskip("reportlab")
    from pdfbygge import bygg_pdf
    ren = text("HAN-REN", AR)
    pdf = bygg_pdf(revisionsberattelse_och_logg(ren), tmp_path / "ar.pdf")
    dok = konvertera(las(pdf))
    assert dok["avbrott"]["efter_sida"] == _sista_sida(ren)
    assert "Kontrollerade poster" not in " ".join(_alla_texter(dok))


# --- skannade sidor ---------------------------------------------------------------------------------------------

def _skannad(tmp_path, txt):
    pytest.importorskip("PIL")
    from skanning import sidor as sidor_, skannad_pdf, till_lasning
    pdf = skannad_pdf(txt, tmp_path / "skannad.pdf")
    inl = las(pdf)
    mapp = avlasning.mapp_for(pdf)
    upp = avlasning.forbered(inl, mapp)

    def skriv(nr):
        t = "\n".join(till_lasning(sidor_(txt)[nr]))
        (mapp / f"sida{nr:02d}_A.txt").write_text(t, encoding="utf-8")
        (mapp / f"sida{nr:02d}_B.txt").write_text(t, encoding="utf-8")
    return pdf, inl, mapp, upp, skriv


def test_skannad_underskriftssida_gor_att_sidorna_efter_inte_behover_lasas(tmp_path):
    ren = text("HAN-REN", AR)
    sista = _sista_sida(ren)
    pdf, inl, mapp, upp, skriv = _skannad(tmp_path, revisionsberattelse_och_logg(ren))
    # Ingen sida är läst än: alla behövs.
    assert {s for s, _, _ in avlasning.saknade(upp, mapp, inl)} == {s["sida"] for s in upp["sidor"]}
    for nr in range(1, sista + 1):  # läs i ordning till och med underskrifterna
        skriv(nr)
    kvar = avlasning.saknade(upp, mapp, inl)
    assert kvar == []  # sidorna efter underskrifterna (revisionsberättelsen, loggen) läses inte
    dok = avlasning.konvertera_med_avlasning(inl, mapp)
    assert dok["avbrott"]["efter_sida"] == sista
    assert dok["avbrott"]["ej_lasta_sidor"] == dok["avbrott"]["avskurna_sidor"]
    assert "är skannade och kunde inte ses" in dok["avbrott"]["text"]
    assert "Kontrollerade poster" not in " ".join(_alla_texter(dok))
    assert kontroller.kor(dok)["sammanfattning"]["belopp_totalt"] > 0


def test_skannad_fil_utan_underskrifter_i_lasningen_kraver_alla_sidor(tmp_path):
    ren = text("HAN-REN", AR)
    pdf, inl, mapp, upp, skriv = _skannad(tmp_path, ren)
    skriv(1)
    assert {s for s, _, _ in avlasning.saknade(upp, mapp, inl)} == {s["sida"] for s in upp["sidor"]} - {1}


def test_laser_alla_sidor_beraknas_avbrott_pa_lasningen_inte_pa_filerna(tmp_path):
    """Även när läsningar av sidor efter underskrifterna finns används de inte."""
    ren = text("HAN-REN", AR)
    pdf, inl, mapp, upp, skriv = _skannad(tmp_path, revisionsberattelse_efter(ren))
    for s in upp["sidor"]:
        skriv(s["sida"])
    dok = avlasning.konvertera_med_avlasning(inl, mapp)
    assert dok["avbrott"]["efter_sida"] == _sista_sida(ren)
    assert "Kontrollerade poster" not in " ".join(_alla_texter(dok))
    assert all(sida <= _sista_sida(ren) for a in dok["avsnitt"] for sida in a["sidor"])


def test_kommandot_ber_om_lasning_i_ordning_och_slutar_efter_underskrifterna(tmp_path, capsys):
    ren = text("HAN-REN", AR)
    pdf, inl, mapp, upp, skriv = _skannad(tmp_path, revisionsberattelse_efter(ren))
    assert main([str(pdf)]) == 5
    assert "sidorna efter dem behöver inte läsas av" in capsys.readouterr().out
    for nr in range(1, _sista_sida(ren) + 1):
        skriv(nr)
    kod = main([str(pdf), "--rapport", str(tmp_path / "r.xlsx")])
    ut = capsys.readouterr().out
    assert kod != 5 and "Avläsningen avbröts efter underskrifterna på sida 7" in ut
