"""Fjolårets fil är skannad eller har bara en signeringsstämpel i textlagret (issue #42): årets kontroller körs och
rapporten skrivs, S8 uteblir med ett skäl, och avläsningen av fjolårets sidor är ett val (--avlas-fjolar)."""
import json

import pytest
from openpyxl import load_workbook

from conftest import text
from sifferkontroll import avlasning
from sifferkontroll.__main__ import main
from sifferkontroll.inlasning import las
from skanning import sidor, skannad_pdf, till_lasning

pytest.importorskip("PIL")
pytest.importorskip("reportlab")

STAMPEL = "Transaktion 09222115557123456789 Signerat QA, ZB, XC"  # påhittad, ingen verklig signering


def _stamplad_pdf(txt, path):
    """Skannad pdf där textlagret bara är en signeringsstämpel i sidfoten, som Scrive skriver den."""
    from PIL import Image, ImageDraw
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=(595, 842))
    for nr, rader in sidor(txt).items():
        im = Image.new("L", (1240, 1754), 255)
        d = ImageDraw.Draw(im)
        for i, r in enumerate(rader):
            d.text((40, 40 + i * 18), r, fill=0)
        c.drawImage(ImageReader(im), 0, 0, width=595, height=842)
        c.setFont("Helvetica", 7)
        c.drawString(40, 20, STAMPEL)
        c.showPage()
    c.save()
    return path


def _skriv_lasningar(txt, mapp):
    for nr, rader in sidor(txt).items():
        for x in "AB":
            (mapp / f"sida{nr:02d}_{x}.txt").write_text("\n".join(till_lasning(rader)), encoding="utf-8")


def _fjolar_pdf(sort, tmp_path):
    txt = text("HAN-REN", "fg_arsredovisning_2025.txt")
    return (_stamplad_pdf if sort == "stampel" else skannad_pdf)(txt, tmp_path / "fjol.pdf")


def _ars(tmp_path, bolag="HAN-REN"):
    fil = tmp_path / "ar.txt"
    fil.write_text(text(bolag, "arsredovisning_2026.txt"), encoding="utf-8")
    return fil


def test_textlager_med_bara_en_signeringsstampel_ar_skannat(tmp_path):
    """sidklass tar bort stämpeln (samma text på minst hälften av sidorna) innan den räknar tecken; sidorna blir
    bild och måste läsas av."""
    pdf = _fjolar_pdf("stampel", tmp_path)
    from pypdf import PdfReader
    assert all(STAMPEL in (p.extract_text() or "") for p in PdfReader(pdf).pages)  # stämpeln finns i textlagret
    inl = las(pdf)
    assert inl.skannade_sidor == sorted(sidor(text("HAN-REN", "fg_arsredovisning_2025.txt")))


@pytest.mark.parametrize("sort", ["bild", "stampel"])
def test_skannad_fjolar_ger_arets_rapport_utan_s8(sort, tmp_path, capsys):
    fjol = _fjolar_pdf(sort, tmp_path)
    ars = _ars(tmp_path)
    ut_json = tmp_path / "res.json"
    argv = [str(ars), "--fjolar", str(fjol), "--rapport", str(tmp_path / "r.xlsx"), "--avlasning",
            str(tmp_path / "avl"), "--ut", str(ut_json)]
    assert main(argv) == 6  # klart, inga avvikelser, men utan jämförelse med fjolåret
    ut = capsys.readouterr().out
    antal = len(las(fjol).skannade_sidor)
    assert "Fjolårets fil är skannad och har inte lästs av" in ut and f"{antal} sidor" in ut
    assert "--avlas-fjolar" in ut and "jämförelsen med fjolåret (s8) gjordes inte" in ut.lower().replace("\n", " ")
    assert (tmp_path / "r.xlsx").is_file()
    assert not (tmp_path / "avl" / "fjol_avlasning").exists()  # inga sidbilder tas ut utan att användaren valt det
    # beloppen är desamma som när ingen fjolårsfil anges: varken gröna eller avvikande av att fjolåret saknas
    res = json.loads(ut_json.read_text(encoding="utf-8"))
    main([str(ars), "--ut", str(tmp_path / "utan.json")])
    utan = json.loads((tmp_path / "utan.json").read_text(encoding="utf-8"))
    assert [b["status"] for b in res["belopp"]] == [b["status"] for b in utan["belopp"]]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8"]
    assert len(s8) == 1 and s8[0]["status"] == "kan_ej_kontrolleras" and "skannad" in s8[0]["orsak"]
    ws = load_workbook(tmp_path / "r.xlsx")["Översikt"] if "Översikt" in load_workbook(tmp_path / "r.xlsx").sheetnames \
        else load_workbook(tmp_path / "r.xlsx").worksheets[0]
    celler = " ".join(str(c.value) for r in ws.iter_rows() for c in r if c.value)
    assert "skannad" in celler and "inte lästs av" in celler


def test_skannad_fjolar_med_avvikelser_i_arets_fil_ger_slutkod_1(tmp_path, capsys):
    fjol = _fjolar_pdf("bild", tmp_path)
    ars = _ars(tmp_path, "k2-testpaket")
    assert main([str(ars), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl")]) == 1
    ut = capsys.readouterr().out
    assert "AVVIKER S1" in ut and "inte lästs av" in ut


def test_val_att_lasa_av_fjolaret_kor_kedjan_som_forut(tmp_path, capsys):
    fjol = _fjolar_pdf("bild", tmp_path)
    ars = _ars(tmp_path, "k2-testpaket")
    argv = [str(ars), "--fjolar", str(fjol), "--avlas-fjolar", "--avlasning", str(tmp_path / "avl")]
    assert main(argv) == 5
    ut = capsys.readouterr().out
    assert "SKANNADE SIDOR: fjol.pdf" in ut and "sida02_A.txt, sida02_B.txt" in ut
    mapp = tmp_path / "avl" / "fjol_avlasning"
    _skriv_lasningar(text("HAN-REN", "fg_arsredovisning_2025.txt"), mapp)
    assert avlasning.saknade(avlasning.forbered(las(fjol), mapp), mapp) == []
    assert main(argv) in (0, 1)  # jämförelsen gjordes
    ut = capsys.readouterr().out
    assert "Jämförelsetalen kontrolleras mot fjol.pdf" in ut and "inte lästs av" not in ut


def test_skannad_arsfil_kraver_fortfarande_avlasning(tmp_path, capsys):
    ars = skannad_pdf(text("HAN-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    assert main([str(ars), "--avlasning", str(tmp_path / "avl")]) == 5
    assert "SKANNADE SIDOR: ar.pdf" in capsys.readouterr().out


def test_skannad_arsfil_och_skannad_fjolar_ber_bara_om_arets_sidor(tmp_path, capsys):
    ars = skannad_pdf(text("HAN-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    fjol = _fjolar_pdf("bild", tmp_path)
    assert main([str(ars), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl")]) == 5
    ut = capsys.readouterr().out
    assert "SKANNADE SIDOR: ar.pdf" in ut and "SKANNADE SIDOR: fjol.pdf" not in ut


def test_skriptet_ger_slutkod_6_och_dokumenterar_den(tmp_path):
    import os
    import subprocess
    import sys

    from conftest import ROT

    skript = ROT / "skills" / "sifferkontroll" / "scripts" / "kor.py"
    fjol = _fjolar_pdf("bild", tmp_path)
    r = subprocess.run([sys.executable, str(skript), str(_ars(tmp_path)), "--fjolar", str(fjol)], cwd=tmp_path,
                       capture_output=True, encoding="utf-8", env={**os.environ, "SIFFERKONTROLL_UTMAPP": str(tmp_path)})
    assert r.returncode == 6, r.stdout + r.stderr
    assert (tmp_path / "ar_sifferkontroll_UTKAST.xlsx").is_file() and "--avlas-fjolar" in r.stdout
    for fil in (skript, ROT / "skills" / "sifferkontroll" / "SKILL.md"):
        assert "6" in fil.read_text(encoding="utf-8") and "--avlas-fjolar" in fil.read_text(encoding="utf-8")
