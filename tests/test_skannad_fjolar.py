"""Fjolårets fil är skannad eller har bara en signeringsstämpel i textlagret.

Issue #42: årets kontroller körs och rapporten skrivs fast fjolårets fil är skannad; S8 uteblir med ett skäl.
Issue #94 (pilotens krav G1 och G3): avläsningen av fjolårets sidor startar utan att användaren ber om det, och
ingen rapport skrivs förrän fjolåret är avläst (slutkod 5 tills dess). Misslyckas avläsningen blir det slutkod 3
utan rapport. Med --utan-avlasning-fjolar (användaren avstår själv) uteblir S8 och inga sidbilder tas ut. En sida
vars textlager bara är en signeringsrad är en bild, också när raden skiljer sig mellan sidorna."""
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
    from skanning import lamna_in
    lamna_in(mapp, {nr: ("\n".join(till_lasning(r)),) * 2 for nr, r in sidor(txt).items()})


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
    """Användaren vill inte läsa av fjolåret (--utan-avlasning-fjolar): klart utan S8, som i issue #42."""
    fjol = _fjolar_pdf(sort, tmp_path)
    ars = _ars(tmp_path)
    ut_json = tmp_path / "res.json"
    argv = [str(ars), "--fjolar", str(fjol), "--utan-avlasning-fjolar", "--rapport", str(tmp_path / "r.xlsx"),
            "--avlasning", str(tmp_path / "avl"), "--ut", str(ut_json)]
    assert main(argv) == 6  # klart, inga avvikelser, men utan jämförelse med fjolåret
    ut = capsys.readouterr().out
    antal = len(las(fjol).skannade_sidor)
    assert "Fjolårets fil är skannad och har inte lästs av" in ut and f"{antal} sidor" in ut
    assert "utan --utan-avlasning-fjolar" in ut
    assert "jämförelsen med fjolåret (s8) gjordes inte" in ut.lower().replace("\n", " ")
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
    assert main([str(ars), "--fjolar", str(fjol), "--utan-avlasning-fjolar", "--avlasning",
                 str(tmp_path / "avl")]) == 1
    ut = capsys.readouterr().out
    assert "AVVIKER S1" in ut and "inte lästs av" in ut


@pytest.mark.parametrize("sort", ["bild", "stampel"])
def test_skannad_fjolar_lases_av_utan_kommando(sort, tmp_path, capsys):
    """Issue #94: utan flagga startar avläsningen av fjolåret (slutkod 5). Ingen rapport skrivs förrän fjolåret är
    avläst; då ger samma kommando hela kontrollen med S8."""
    fjol = _fjolar_pdf(sort, tmp_path)
    ars = _ars(tmp_path)
    ut_json = tmp_path / "res.json"
    argv = [str(ars), "--fjolar", str(fjol), "--rapport", str(tmp_path / "r.xlsx"), "--avlasning",
            str(tmp_path / "avl"), "--ut", str(ut_json)]
    assert main(argv) == 5
    ut = capsys.readouterr().out
    assert "SKANNADE SIDOR: fjol.pdf" in ut and "sida02_A.txt" in ut and "sida02_B.txt" not in ut
    assert (tmp_path / "avl" / "fjol_avlasning" / "uppdrag.json").is_file()
    assert not (tmp_path / "r.xlsx").exists() and not ut_json.exists()
    # läsningarna lämnas in; sedan ger samma kommando hela kontrollen med S8
    _skriv_lasningar(text("HAN-REN", "fg_arsredovisning_2025.txt"), tmp_path / "avl" / "fjol_avlasning")
    capsys.readouterr()
    assert main(argv) == 0
    ut = capsys.readouterr().out
    assert "Jämförelsetalen kontrolleras mot fjol.pdf" in ut and "inte lästs av" not in ut
    assert (tmp_path / "r.xlsx").is_file()
    s8 = [k for k in json.loads(ut_json.read_text(encoding="utf-8"))["kontroller"] if k["kontroll"] == "S8"]
    assert s8 and not [k for k in s8 if k["status"] == "avviker"]


def test_skannad_fjolar_med_avvikelser_i_arets_fil_slutkod_5_tills_fjolaret_ar_last(tmp_path, capsys):
    fjol = _fjolar_pdf("bild", tmp_path)
    ars = _ars(tmp_path, "k2-testpaket")
    assert main([str(ars), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl")]) == 5
    ut = capsys.readouterr().out
    assert "SKANNADE SIDOR: fjol.pdf" in ut and "AVVIKER" not in ut


def test_sidbild_som_inte_gar_att_ta_ut_ger_slutkod_3_utan_rapport(tmp_path, capsys, monkeypatch):
    """Krav G3: går en sidbild inte att ta ut misslyckas avläsningen av filen. Ingen rapport, och skälet skrivs."""
    from sifferkontroll.inlasning import sidbilder
    monkeypatch.setattr(sidbilder, "ta_ut", lambda pdf, sidor, mapp: {
        "sidor": [], "fel": [{"sida": s, "orsak": "Pillow (PIL) finns inte i miljön"} for s in sidor],
        "lag_upplosning": []})
    fjol = _fjolar_pdf("bild", tmp_path)
    argv = [str(_ars(tmp_path)), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl"), "--rapport",
            str(tmp_path / "r.xlsx"), "--ut", str(tmp_path / "res.json")]
    assert main(argv) == 3
    ut = capsys.readouterr().out
    assert "Avläsningen av fjol.pdf misslyckades" in ut and "Pillow" in ut and "Ingen rapport" in ut
    assert not (tmp_path / "r.xlsx").exists() and not (tmp_path / "res.json").exists()


def test_misslyckat_uttag_gors_om_nar_orsaken_ar_borta(tmp_path, capsys, monkeypatch):
    """Ett uttag som misslyckades (till exempel saknad Pillow) sparas inte i uppdrag.json: när orsaken är borta
    görs det om, och körningen går vidare till läsningarna i stället för att stanna med det gamla felet."""
    from sifferkontroll.inlasning import sidbilder
    riktig = sidbilder.ta_ut
    monkeypatch.setattr(sidbilder, "ta_ut", lambda pdf, sidor, mapp: {
        "sidor": [], "fel": [{"sida": s, "orsak": "Pillow (PIL) finns inte i miljön"} for s in sidor],
        "lag_upplosning": []})
    fjol = _fjolar_pdf("bild", tmp_path)
    argv = [str(_ars(tmp_path)), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl")]
    assert main(argv) == 3
    assert "pip install Pillow" in capsys.readouterr().out
    monkeypatch.setattr(sidbilder, "ta_ut", riktig)
    assert main(argv) == 5
    assert "SKANNADE SIDOR: fjol.pdf" in capsys.readouterr().out


def test_sida_som_misslyckades_en_gang_tas_ut_igen_utan_att_lasningar_rors(tmp_path, capsys, monkeypatch):
    """En sidbild som inte gick att ta ut en gång (diskfel) tas ut på nytt vid nästa körning, också när läsningar
    av de andra sidorna redan finns. De läsningarna rörs inte."""
    from sifferkontroll.inlasning import sidbilder
    from skanning import lamna_in
    riktig = sidbilder.ta_ut
    txt = text("HAN-REN", "fg_arsredovisning_2025.txt")
    sista = max(sidor(txt))
    fel_en_gang = {"pa": True}

    def ta_ut(pdf, sidlista, mapp):
        ut = riktig(pdf, [s for s in sidlista if not (fel_en_gang["pa"] and s == sista)], mapp)
        if fel_en_gang["pa"] and sista in sidlista:
            ut["fel"].append({"sida": sista, "orsak": "bilden kunde inte sparas (OSError)"})
        return ut

    monkeypatch.setattr(sidbilder, "ta_ut", ta_ut)
    fjol = _fjolar_pdf("bild", tmp_path)
    argv = [str(_ars(tmp_path)), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl")]
    assert main(argv) == 5
    mapp = tmp_path / "avl" / "fjol_avlasning"
    lamna_in(mapp, {nr: ("\n".join(till_lasning(r)),) * 2 for nr, r in sidor(txt).items() if nr != sista},
             vag=("A",))
    capsys.readouterr()
    last_a = (mapp / "inlamnat" / "sida01_A.txt").read_text(encoding="utf-8")
    fel_en_gang["pa"] = False
    main(argv)
    assert (mapp / f"sida{sista:02d}.png").is_file()
    assert (mapp / "inlamnat" / "sida01_A.txt").read_text(encoding="utf-8") == last_a
    assert json.loads((mapp / "uppdrag.json").read_text(encoding="utf-8"))["fel"] == []


def test_sida_efter_underskrifterna_som_inte_gar_att_ta_ut_stoppar_inte(tmp_path, capsys, monkeypatch):
    """Sidan efter underskrifterna används aldrig; att dess sidbild inte gick att ta ut ger inte slutkod 3."""
    from sifferkontroll.inlasning import sidbilder
    from skanning import lamna_in
    riktig = sidbilder.ta_ut
    sista = max(sidor(text("HAN-REN", "fg_arsredovisning_2025.txt")))

    def ta_ut(pdf, sidlista, mapp):
        ut = riktig(pdf, sidlista, mapp)
        return {**ut, "sidor": [s for s in ut["sidor"] if s["sida"] != sista],
                "fel": [{"sida": sista, "orsak": "sidan har ingen bild som går att avkoda"}]}

    monkeypatch.setattr(sidbilder, "ta_ut", ta_ut)
    fjol = _fjolar_pdf("bild", tmp_path)
    argv = [str(_ars(tmp_path)), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl")]
    assert main(argv) == 5
    txt = text("HAN-REN", "fg_arsredovisning_2025.txt")
    lamna_in(tmp_path / "avl" / "fjol_avlasning",
             {nr: ("\n".join(till_lasning(r)),) * 2 for nr, r in sidor(txt).items() if nr != sista})
    capsys.readouterr()
    assert main(argv) != 3
    assert "Avläsningen av fjol.pdf misslyckades" not in capsys.readouterr().out


def test_inga_lika_belopp_ger_slutkod_3_utan_rapport(tmp_path, capsys):
    """Krav G3: läses inget belopp lika i båda läsningarna har avläsningen misslyckats. Ingen rapport."""
    from skanning import lamna_in
    fjol = _fjolar_pdf("bild", tmp_path)
    argv = [str(_ars(tmp_path)), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl"), "--rapport",
            str(tmp_path / "r.xlsx")]
    assert main(argv) == 5
    txt = text("HAN-REN", "fg_arsredovisning_2025.txt")
    def olast(rad):  # läsning B kunde inte läsa något belopp: inget belopp läses lika
        if "|" not in rad:
            return rad
        f = rad.split("|")
        return "|".join([f[0]] + [" [?] " if any(t.isdigit() for t in x) else x for x in f[1:]])
    lamna_in(tmp_path / "avl" / "fjol_avlasning",
             {nr: ("\n".join(till_lasning(r)), "\n".join(olast(x) for x in till_lasning(r)))
              for nr, r in sidor(txt).items()})
    capsys.readouterr()
    assert main(argv) == 3
    ut = capsys.readouterr().out
    assert "Avläsningen av fjol.pdf misslyckades" in ut and "inget av dem lästes lika" in ut
    assert not (tmp_path / "r.xlsx").exists()


def test_delvis_osakra_belopp_ger_rapport(tmp_path, capsys):
    """Några osäkra belopp ([?]) är ingen misslyckad avläsning: de blir grå och rapporten skrivs."""
    from skanning import lamna_in
    fjol = _fjolar_pdf("bild", tmp_path)
    argv = [str(_ars(tmp_path)), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl"), "--rapport",
            str(tmp_path / "r.xlsx")]
    assert main(argv) == 5
    txt = text("HAN-REN", "fg_arsredovisning_2025.txt")
    lamna_in(tmp_path / "avl" / "fjol_avlasning",
             {nr: ("\n".join(till_lasning(r)), "\n".join(till_lasning(r)).replace("Kundfordringar | ", "Kundfordringar | [?] | ", 1))
              for nr, r in sidor(txt).items()})
    capsys.readouterr()
    assert main(argv) in (0, 1)
    assert (tmp_path / "r.xlsx").is_file()


def test_gamla_flaggan_avlas_fjolar_tas_emot(tmp_path, capsys):
    """--avlas-fjolar (före issue #94) är standard nu; en äldre instruktion som anger den fungerar som förut."""
    fjol = _fjolar_pdf("bild", tmp_path)
    ars = _ars(tmp_path, "k2-testpaket")
    argv = [str(ars), "--fjolar", str(fjol), "--avlas-fjolar", "--avlasning", str(tmp_path / "avl")]
    assert main(argv) == 5
    ut = capsys.readouterr().out
    assert "SKANNADE SIDOR: fjol.pdf" in ut and "sida02_A.txt" in ut and "sida02_B.txt" not in ut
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


def test_skannad_arsfil_och_skannad_fjolar_ber_om_bada_filernas_sidor(tmp_path, capsys):
    """Båda åren läses av i samma vågor (issue #94); ingen rapport förrän årets sidor är avlästa."""
    ars = skannad_pdf(text("HAN-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    fjol = _fjolar_pdf("bild", tmp_path)
    argv = [str(ars), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl"), "--rapport", str(tmp_path / "r.xlsx")]
    assert main(argv) == 5
    ut = capsys.readouterr().out
    assert "SKANNADE SIDOR: ar.pdf" in ut and "SKANNADE SIDOR: fjol.pdf" in ut and "Årets kontroller" not in ut
    assert not (tmp_path / "r.xlsx").exists()


def test_lika_filnamn_i_tva_mappar_ger_var_sin_avlasningsmapp(tmp_path, capsys):
    """Årets och fjolårets fil heter lika (olika mappar): de får egna avläsningsmappar, så att den ena filens
    förberedelse inte rensar den andras läsningar och körningen kan bli klar."""
    (tmp_path / "2025").mkdir()
    (tmp_path / "2026").mkdir()
    ars = skannad_pdf(text("HAN-REN", "arsredovisning_2026.txt"), tmp_path / "2026" / "ar.pdf")
    fjol = skannad_pdf(text("HAN-REN", "fg_arsredovisning_2025.txt"), tmp_path / "2025" / "ar.pdf")
    argv = [str(ars), "--fjolar", str(fjol), "--avlasning", str(tmp_path / "avl")]
    assert main(argv) == 5
    capsys.readouterr()
    assert (tmp_path / "avl" / "ar_avlasning" / "sida01.png").is_file()
    assert (tmp_path / "avl" / "ar_fjolar_avlasning" / "sida01.png").is_file()
    assert main(argv) == 5  # andra körningen rensar ingenting
    assert (tmp_path / "avl" / "ar_avlasning" / "sida01.png").is_file()
    assert (tmp_path / "avl" / "ar_fjolar_avlasning" / "sida01.png").is_file()


def test_skannad_arsfil_och_skannad_fjolar_utan_fjolarsavlasning(tmp_path, capsys):
    ars = skannad_pdf(text("HAN-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    fjol = _fjolar_pdf("bild", tmp_path)
    assert main([str(ars), "--fjolar", str(fjol), "--utan-avlasning-fjolar", "--avlasning",
                 str(tmp_path / "avl")]) == 5
    ut = capsys.readouterr().out
    assert "SKANNADE SIDOR: ar.pdf" in ut and "SKANNADE SIDOR: fjol.pdf" not in ut


def test_skriptet_ger_slutkod_6_och_dokumenterar_den(tmp_path):
    import os
    import subprocess
    import sys

    from conftest import ROT

    skript = ROT / "skills" / "sifferkontroll" / "scripts" / "kor.py"
    fjol = _fjolar_pdf("bild", tmp_path)
    env = {**os.environ, "SIFFERKONTROLL_UTMAPP": str(tmp_path)}
    r = subprocess.run([sys.executable, str(skript), str(_ars(tmp_path)), "--fjolar", str(fjol),
                        "--utan-avlasning-fjolar"], cwd=tmp_path, capture_output=True, encoding="utf-8", env=env)
    assert r.returncode == 6, r.stdout + r.stderr
    assert (tmp_path / "ar_sifferkontroll_UTKAST.xlsx").is_file() and "--utan-avlasning-fjolar" in r.stdout
    for fil in (skript, ROT / "skills" / "sifferkontroll" / "SKILL.md"):
        assert "6" in fil.read_text(encoding="utf-8") and "--utan-avlasning-fjolar" in fil.read_text(encoding="utf-8")


def test_skriptet_startar_avlasningen_av_fjolaret(tmp_path):
    """Issue #94: skriptet, som skillen kör, listar utan flagga fjolårets läsningar (slutkod 5), utan rapport än."""
    import os
    import subprocess
    import sys

    from conftest import ROT

    skript = ROT / "skills" / "sifferkontroll" / "scripts" / "kor.py"
    fjol = _fjolar_pdf("stampel", tmp_path)
    env = {**os.environ, "SIFFERKONTROLL_UTMAPP": str(tmp_path)}
    r = subprocess.run([sys.executable, str(skript), str(_ars(tmp_path)), "--fjolar", str(fjol)], cwd=tmp_path,
                       capture_output=True, encoding="utf-8", env=env)
    assert r.returncode == 5, r.stdout + r.stderr
    assert "SKANNADE SIDOR: fjol.pdf" in r.stdout and not (tmp_path / "ar_sifferkontroll_UTKAST.xlsx").exists()
    assert (tmp_path / "fjol_avlasning" / "sida01.png").is_file()


def _pdf_med_signeringsrad(txt, path, rad, bakgrund=True):
    """Pdf med en sidbild per sida (eller ingen, bakgrund=False) och textlagret rad(nr, antal) i sidfoten."""
    from PIL import Image, ImageDraw
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=(595, 842))
    s = sidor(txt)
    for nr, rader in s.items():
        if bakgrund:
            im = Image.new("L", (1240, 1754), 255)
            d = ImageDraw.Draw(im)
            for i, r in enumerate(rader):
                d.text((40, 40 + i * 18), r, fill=0)
            c.drawImage(ImageReader(im), 0, 0, width=595, height=842)
        c.setFont("Helvetica", 7)
        for i, r in enumerate(rad(nr, len(s))):
            c.drawString(40, 20 + i * 9, r)
        c.showPage()
    c.save()
    return path


@pytest.mark.parametrize("rad", [
    lambda nr, n: [f"Signerat digitalt av QA, ZB och XC, sida {nr} av {n}"],
    lambda nr, n: [f"Dokument-ID 3F2A-9C1B-77D0-{nr:04d}-AB12"],
    lambda nr, n: ["Transaktion 09222115557123456789 Signerat QA, ZB", f"Sida {nr} ({n})"],
])
def test_sida_med_bara_en_signeringsrad_ar_en_bild(rad, tmp_path):
    """Issue #94: en skannad sida vars textlager bara är en signeringsrad är en bild, också när raden skiljer sig
    mellan sidorna (sidnummer, id per sida) så att den inte är samma stämpel på flera sidor. Påhittade rader."""
    txt = text("HAN-REN", "fg_arsredovisning_2025.txt")
    pdf = _pdf_med_signeringsrad(txt, tmp_path / "fjol.pdf", rad)
    from pypdf import PdfReader
    tecken = [len("".join((p.extract_text() or "").split())) for p in PdfReader(pdf).pages]
    assert min(tecken) >= 20  # textlagret har fler tecken än gränsen; stämpeln måste kännas igen för att sidan ska bli bild
    assert las(pdf).skannade_sidor == sorted(sidor(txt))


def test_textsida_med_signeringsrad_ar_fortfarande_text(tmp_path):
    """Utan sidbild är sidan en vanlig textsida också om den har en signeringsrad: bara skannade sidor berörs."""
    txt = "\n".join([f"Rad {i} med vanlig text i årsredovisningen" for i in range(8)])
    pdf = _pdf_med_signeringsrad("=== SIDA 1 ===\n" + txt + "\n=== SIDA 2 ===\n" + txt, tmp_path / "t.pdf",
                                 lambda nr, n: [txt.splitlines()[0], f"Signerat digitalt av QA, sida {nr} av {n}"],
                                 bakgrund=False)
    assert las(pdf).skannade_sidor == []
