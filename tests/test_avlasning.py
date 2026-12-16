"""Skannade pdf:er: sidbilder, uppdrag, två läsningar och jämförelsen. Läsningarna görs ur facit (tests/skanning.py)."""
from dataclasses import replace

import pytest
from openpyxl import load_workbook

from conftest import text
from sifferkontroll import avlasning, kontroller, rapport
from sifferkontroll.__main__ import main
from sifferkontroll.inlasning import las
from sifferkontroll.inlasning.las import las_text
from sifferkontroll.konvertering import konvertera
from skanning import lamna_in, sidor, skannad_pdf, till_lasning

pytest.importorskip("PIL")


def _status(res):
    return sorted((k["kontroll"], k["text"], k.get("kolumn"), k["status"]) for k in res["kontroller"])


def _skriv_lasningar(txt, mapp, andra=None, vag=("A", "B")):
    """Läsning A och B ur facit-texten, inlämnade i ordning (A, sedan B). andra(sida, text) -> text ändrar läsning B."""
    par = {}
    for nr, rader in sidor(txt).items():
        t = "\n".join(till_lasning(rader))
        par[nr] = (t, andra(nr, t) if andra else t)
    lamna_in(mapp, par, vag)


def _avlast(bolag, fil, tmp_path, andra=None):
    txt = text(bolag, fil)
    pdf = skannad_pdf(txt, tmp_path / f"{bolag}_{fil}.pdf")
    inl = las(pdf)
    mapp = avlasning.mapp_for(pdf)
    upp = avlasning.forbered(inl, mapp)
    _skriv_lasningar(txt, mapp, andra)
    assert avlasning.saknade(upp, mapp) == []
    return avlasning.konvertera_med_avlasning(inl, mapp)


@pytest.mark.parametrize("bolag", ["k2-testpaket", "KON-REN", "HAN-REN", "FAS-REN", "HOL-REN"])
@pytest.mark.parametrize("fil", ["arsredovisning_2026.txt", "fg_arsredovisning_2025.txt"])
def test_lasning_i_avlasarens_format_ger_samma_resultat_som_texten(bolag, fil):
    """Avläsarens format (| mellan fälten) ger samma dokument för kontrollerna som layouttexten."""
    inl = las_text(__import__("conftest").KORPUS / bolag / fil)
    lasta = avlasning.rendera({nr: till_lasning(r) for nr, r in inl.sidor})
    dok = konvertera(replace(inl, sidor=[(nr, lasta[nr]) for nr, _ in inl.sidor]))
    assert _status(kontroller.kor(dok)) == _status(kontroller.kor(konvertera(inl)))


def test_rendera_staller_beloppen_i_samma_kolumner_fran_hoger():
    ut = avlasning.rendera({1: ["| Not | 2026 | 2025", "Kundfordringar | 3 | 1 000 | 900", "Övriga fordringar | 50 | 60",
                                "Förutbetalda kostnader | 20 |", "Rubrik utan belopp"]})[1]
    kanter = [[r.rfind(x) + len(x) for x in ("2026", "2025")] for r in ut[:1]]
    assert ut[1].rfind("1 000") + 5 == ut[2].rfind("50") + 2 == ut[3].rfind("20") + 2 == kanter[0][0]
    assert ut[1].rfind("900") + 3 == ut[2].rfind("60") + 2 == kanter[0][1]
    assert ut[4] == "Rubrik utan belopp"


def test_skannad_pdf_utan_lasningar_ger_uppdrag_och_slutkod_5(tmp_path, capsys):
    pdf = skannad_pdf(text("HAN-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    assert main([str(pdf), "--avlasning", str(tmp_path / "avl")]) == 5
    ut = capsys.readouterr().out
    assert "SKANNADE SIDOR: ar.pdf" in ut and "sida 2: läsning A ur sida02.png -> sida02_A.txt" in ut
    assert "_B.txt" not in ut  # läsning B lämnas ut först när läsning A är inlämnad
    mapp = tmp_path / "avl" / "ar_avlasning"
    upp = __import__("json").loads((mapp / "uppdrag.json").read_text(encoding="utf-8"))
    assert [s["sida"] for s in upp["sidor"]] == sorted(sidor(text("HAN-REN", "arsredovisning_2026.txt")))
    assert all((mapp / s["bild"]).is_file() and all((mapp / h).is_file() for h in s["halvor"]) for s in upp["sidor"])
    assert "Gissa aldrig" in upp["instruktion"]


@pytest.mark.parametrize("bolag", ["KON-REN", "HAN-REN", "FAS-REN", "HOL-REN"])
def test_skannad_ren_arsredovisning_med_lika_lasningar_ger_inga_larm(bolag, tmp_path):
    dok = _avlast(bolag, "arsredovisning_2026.txt", tmp_path)
    res = kontroller.kor(dok)
    fel = [k for k in res["kontroller"] if k["status"] != "stammer"]
    assert fel == [], [(k["text"], k["status"], k.get("orsak")) for k in fel]
    assert dok["avlasning"]["osakra"] == 0 and dok["avlasning"]["lika"] == dok["avlasning"]["belopp"] > 100
    assert all(b.get("avlast") for b in res["belopp"])


def test_testpaketets_kanda_fel_hittas_i_skannade_pdfer(tmp_path, capsys):
    """Hela kedjan via kommandot: båda åren skannade, läsningarna lika."""
    for fil, namn in [("arsredovisning_2026.txt", "ar"), ("fg_arsredovisning_2025.txt", "fjol")]:
        skannad_pdf(text("k2-testpaket", fil), tmp_path / f"{namn}.pdf")
    # fjolårets skannade sidor läses av utan att någon ber om det (issue #94)
    argv = [str(tmp_path / "ar.pdf"), "--fjolar", str(tmp_path / "fjol.pdf"),
            "--avlasning", str(tmp_path / "avl"),
            "--rapport", str(tmp_path / "rapport.xlsx")]
    assert main(argv) == 5
    for x in ("A", "B"):  # läsning A lämnas in vid en körning, läsning B vid nästa
        for fil, namn in [("arsredovisning_2026.txt", "ar"), ("fg_arsredovisning_2025.txt", "fjol")]:
            for nr, rader in sidor(text("k2-testpaket", fil)).items():
                (tmp_path / "avl" / f"{namn}_avlasning" / f"sida{nr:02d}_{x}.txt").write_text(
                    "\n".join(till_lasning(rader)), encoding="utf-8")
        capsys.readouterr()
        if x == "A":
            assert main(argv) == 5 and "läsning B ur" in capsys.readouterr().out
    assert main(argv) == 1
    ut = capsys.readouterr().out
    assert "lästes av två gånger" in ut
    for rad in ("Summa rörelsekostnader", "Nettoomsättning", "Soliditet", "Kundfordringar", "Övriga fordringar",
                "Resultat efter finansiella poster"):
        assert any(rad in r and "AVVIKER" in r for r in ut.splitlines()), rad
    ws = load_workbook(tmp_path / "rapport.xlsx")["Årsredovisning"]
    assert any(c.comment and "två oberoende läsningar" in c.comment.text for r in ws.iter_rows() for c in r)


def test_olika_lasta_belopp_anvands_inte_och_ger_inget_falsklarm(tmp_path):
    """Läsning B läser kundfordringar fel. Beloppet används inte; summan och jämförelsen kan inte kontrolleras."""
    dok = _avlast("HAN-REN", "arsredovisning_2026.txt", tmp_path,
                  lambda nr, t: t.replace("Kundfordringar |", "Kundfordringar | 9", 1) if "Kundfordringar |" in t else t)
    res = kontroller.kor(dok)
    assert [k for k in res["kontroller"] if k["status"] == "avviker"] == []
    kund = [b for b in res["belopp"] if b["text"] == "Kundfordringar" and b["status"] == "ej_kontrollerad"]
    assert kund and "läsning A" in kund[0]["orsak"] and "läsning B" in kund[0]["orsak"]
    assert dok["avlasning"]["osakra"] >= 1
    assert any(k["status"] == "kan_ej_kontrolleras" and "fordringar" in k["text"].lower() for k in res["kontroller"])


def test_olasligt_belopp_blir_osakert(tmp_path):
    dok = _avlast("HAN-REN", "arsredovisning_2026.txt", tmp_path,
                  lambda nr, t: __import__("re").sub(r"(Kundfordringar \|[^|]*\| )[^|\n]+", r"\1[?]", t, count=1))
    res = kontroller.kor(dok)
    assert [k for k in res["kontroller"] if k["status"] == "avviker"] == []
    assert any(b["text"] == "Kundfordringar" and b["status"] == "ej_kontrollerad" for b in res["belopp"])


def test_rad_som_bara_finns_i_en_lasning_ger_inget_falsklarm(tmp_path):
    def utan_rad(nr, t):
        rader = t.splitlines()
        return "\n".join(r for r in rader if not r.startswith("Övriga fordringar |"))
    res = kontroller.kor(_avlast("HAN-REN", "arsredovisning_2026.txt", tmp_path, utan_rad))
    assert [k for k in res["kontroller"] if k["status"] == "avviker"] == []
    assert any(b["text"] == "Övriga fordringar" and b["status"] == "ej_kontrollerad" for b in res["belopp"])


def test_en_annan_fil_rensar_forra_lasningarna(tmp_path):
    mapp = tmp_path / "avl"
    pdf = skannad_pdf(text("HAN-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    upp = avlasning.forbered(las(pdf), mapp)
    _skriv_lasningar(text("HAN-REN", "arsredovisning_2026.txt"), mapp)
    assert avlasning.saknade(upp, mapp) == []
    skannad_pdf(text("FAS-REN", "arsredovisning_2026.txt"), pdf)  # samma namn, annat innehåll
    upp = avlasning.forbered(las(pdf), mapp)
    assert avlasning.saknade(upp, mapp) and not list(mapp.glob("*_A.txt"))


def test_textsidor_i_en_blandad_pdf_lases_ur_textlagret(tmp_path):
    """Bara balansräkningen är skannad i en annars vanlig pdf (sidan läses av, resten är text)."""
    from pypdf import PdfReader, PdfWriter

    from pdfbygge import bygg_pdf

    txt = text("HAN-REN", "arsredovisning_2026.txt")
    br = next(nr for nr, r in sidor(txt).items() if any("Kundfordringar" in x for x in r))
    textpdf = bygg_pdf(txt, tmp_path / "text.pdf")
    bild = skannad_pdf(txt, tmp_path / "bild.pdf", bara={br})
    w = PdfWriter()
    for i, s in enumerate(PdfReader(textpdf).pages, start=1):
        w.add_page(PdfReader(bild).pages[0] if i == br else s)
    blandad = tmp_path / "blandad.pdf"
    with open(blandad, "wb") as f:
        w.write(f)
    inl = las(blandad)
    assert inl.skannade_sidor == [br]
    mapp = avlasning.mapp_for(blandad)
    upp = avlasning.forbered(inl, mapp)
    t = "\n".join(till_lasning(sidor(txt)[br]))
    lamna_in(mapp, {br: (t, t)})
    assert avlasning.saknade(upp, mapp) == []
    dok = avlasning.konvertera_med_avlasning(inl, mapp)
    res = kontroller.kor(dok)
    assert [k for k in res["kontroller"] if k["status"] != "stammer"] == []
    assert {b["sida"] for b in res["belopp"] if b.get("avlast")} == {br}
    rapport.skriv(dok, res, tmp_path / "r.xlsx")


def test_avbrott_i_ta_emot_tappar_ingen_last_lasning(tmp_path):
    """En olåsbar läsning (inte UTF-8) avbryter körningen, men läsningen som redan låsts finns kvar i loggen och nästa
    körning kraschar inte på den skrivskyddade kopian."""
    txt = text("k2-testpaket", "arsredovisning_2026.txt")
    pdf = skannad_pdf(txt, tmp_path / "ar.pdf")
    inl = las(pdf)
    mapp = avlasning.mapp_for(pdf)
    upp = avlasning.forbered(inl, mapp)
    forsta, andra = upp["sidor"][0], upp["sidor"][1]
    (mapp / forsta["A"]).write_text("Rubrik | 1 000", encoding="utf-8")
    (mapp / andra["A"]).write_bytes(b"\xff\xfe\xfa not utf-8")
    with pytest.raises(UnicodeDecodeError):
        avlasning.ta_emot(upp, mapp)
    assert (forsta["sida"], "A") in avlasning.inlamnade(upp, mapp)
    (mapp / andra["A"]).write_text("Annan rubrik | 2 000", encoding="utf-8")
    avlasning.ta_emot(upp, mapp)
    assert {(forsta["sida"], "A"), (andra["sida"], "A")} <= set(avlasning.inlamnade(upp, mapp))


def test_olastad_men_skrivskyddad_kopia_ersatts_vid_ny_korning(tmp_path):
    """Finns en skrivskyddad kopia i inlamnat/ som loggen inte känner till (körningen avbröts) ersätts den."""
    import os
    import stat

    txt = text("k2-testpaket", "arsredovisning_2026.txt")
    pdf = skannad_pdf(txt, tmp_path / "ar.pdf")
    inl = las(pdf)
    mapp = avlasning.mapp_for(pdf)
    upp = avlasning.forbered(inl, mapp)
    s = upp["sidor"][0]
    kopia = mapp / avlasning.INLAMNAT / s["A"]
    kopia.parent.mkdir(exist_ok=True)
    kopia.write_text("gammal", encoding="utf-8")
    os.chmod(kopia, stat.S_IREAD)
    (mapp / s["A"]).write_text("Rubrik | 1 000", encoding="utf-8")
    avlasning.ta_emot(upp, mapp)
    assert (s["sida"], "A") in avlasning.inlamnade(upp, mapp)


def _som_verklig_lasare(nr, t):
    """Läsning B med skrivsätt som verkliga läsare valde olika på de första riktiga skanningarna (issue #94): sidhuvud
    med | före sidnumret, ett arkivnummer ur marginalen och en signeringsstämpel som egna rader, och rubriken på samma
    rad som kolumnrubrikerna. Beloppen är desamma. Bolagsnamn, nummer och stämpel är påhittade."""
    ut = [f"Testbolaget AB | {nr} (9)", "1234567890123", "Transaktion 09222115557123456789 Signerat QA, ZB"]
    for r in t.splitlines():
        if r.lstrip().startswith("|") and ut[-1].strip() and "|" not in ut[-1] and len(ut) > 3:
            ut[-1] = f"{ut[-1]} {r.strip()}"
        else:
            ut.append(r)
    return "\n".join(ut)


def test_skrivsatten_ger_samma_dokument(tmp_path):
    """Två läsningar som skrivit samma sak på olika sätt ger inga osäkra belopp och samma kontroller."""
    (tmp_path / "lika").mkdir()
    (tmp_path / "olika").mkdir()
    lika = _avlast("HAN-REN", "arsredovisning_2026.txt", tmp_path / "lika")
    olika = _avlast("HAN-REN", "arsredovisning_2026.txt", tmp_path / "olika", _som_verklig_lasare)
    assert olika["avlasning"]["osakra"] == 0 and olika["avlasning"]["belopp"] == lika["avlasning"]["belopp"]
    assert _status(kontroller.kor(olika)) == _status(kontroller.kor(lika))


def test_utan_normaliseringen_blir_beloppen_osakra(tmp_path, monkeypatch):
    """Testet ovan prövar något: utan normaliseringen ger skrivsätten osäkra belopp, som på pilotens filer."""
    monkeypatch.setattr(avlasning, "normalisera", lambda t: t.splitlines())
    dok = _avlast("HAN-REN", "arsredovisning_2026.txt", tmp_path, _som_verklig_lasare)
    assert dok["avlasning"]["osakra"] > 0


@pytest.mark.parametrize("rad, ut", [
    ("Bolaget AB | 4 (18)", ["Bolaget AB    4 (18)"]),
    ("Bolaget AB | Sida 4 / 18", ["Bolaget AB    Sida 4 / 18"]),
    ("Antal anställda | 12 | 11", ["Antal anställda | 12 | 11"]),
    ("Antal anställda | 12", ["Antal anställda | 12"]),
    ("1234567890123", []),
    ("Transaktion 09222115557123456789 Signerat QA, ZB", []),
    ("Summa | 1234567890 |", ["Summa | 1234567890 |"]),
    ("Resultaträkning | Not | 2025-07-01 -2026-06-30 | 2024-07-01 -2025-06-30",
     ["Resultaträkning", "| Not | 2025-07-01 -2026-06-30 | 2024-07-01 -2025-06-30"]),
    ("Flerårsöversikt (tkr) | 2025 | 2024 | 2023", ["Flerårsöversikt (tkr)", "| 2025 | 2024 | 2023"]),
    ("Nettoomsättning | 1 | 2025 | 2024", ["Nettoomsättning | 1 | 2025 | 2024"]),
])
def test_normalisera(rad, ut):
    assert avlasning.normalisera(rad) == ut
