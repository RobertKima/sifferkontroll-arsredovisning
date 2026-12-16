"""Spärrar i koden för det som skillen förbjuder (issue #72): läsning B tas emot först när läsning A är inlämnad och
låst, en inlämnad läsning kan inte ändras, teckenidentiska läsningar noteras i loggen, och utfiler skrivs aldrig i ett git-repo.

Läsningarna görs ur facit (tests/skanning.py). Testerna prövar vad programmet tar emot, inte hur väl Claude läser.
"""
import json

import pytest
from openpyxl import load_workbook

from conftest import text
from sifferkontroll import avlasning, kontroller, rapport
from sifferkontroll.__main__ import main
from sifferkontroll.inlasning import las
from skanning import lamna_in, sidor, skannad_pdf, till_lasning

pytest.importorskip("PIL")

AR = "arsredovisning_2026.txt"


def _forbered(tmp_path, bolag="HAN-REN"):
    txt = text(bolag, AR)
    pdf = skannad_pdf(txt, tmp_path / "ar.pdf")
    inl = las(pdf)
    mapp = avlasning.mapp_for(pdf)
    upp = avlasning.forbered(inl, mapp)
    lasningar = {nr: "\n".join(till_lasning(r)) for nr, r in sidor(txt).items()}
    return inl, mapp, upp, lasningar


def _skriv(mapp, nr, x, t):
    (mapp / f"sida{nr:02d}_{x}.txt").write_text(t, encoding="utf-8")


def test_lasning_b_skriven_samtidigt_som_a_tas_inte_emot(tmp_path):
    """Kraven i issue #72: två läsningar av samma sida kan inte lämnas in utan att programmet fått den första före
    den andra."""
    inl, mapp, upp, las_ = _forbered(tmp_path)
    _skriv(mapp, 2, "A", las_[2])
    _skriv(mapp, 2, "B", las_[2])
    medd = avlasning.ta_emot(upp, mapp)
    assert any("Sida 2: läsning B togs inte emot" in m for m in medd)
    assert (mapp / "inlamnat" / "sida02_A.txt").is_file()
    assert not (mapp / "inlamnat" / "sida02_B.txt").exists()
    assert not (mapp / "sida02_B.txt").exists() and list((mapp / "avvisade").glob("sida02_B_avvisad*.txt"))
    assert (2, "B", mapp / "sida02_B.txt") in avlasning.saknade(upp, mapp)
    # Nästa körning: läsning A är låst, så en ny läsning B tas emot.
    _skriv(mapp, 2, "B", las_[2])
    assert avlasning.ta_emot(upp, mapp) == []
    assert (mapp / "inlamnat" / "sida02_B.txt").is_file()
    logg = json.loads((mapp / "inlamnat" / "logg.json").read_text(encoding="utf-8"))
    assert logg["lasningar"]["2A"]["ordning"] < logg["lasningar"]["2B"]["ordning"]


def test_lasning_b_utan_lasning_a_tas_inte_emot(tmp_path):
    inl, mapp, upp, las_ = _forbered(tmp_path)
    _skriv(mapp, 3, "B", las_[3])
    assert any("Sida 3: läsning B togs inte emot" in m for m in avlasning.ta_emot(upp, mapp))
    assert (3, "A", mapp / "sida03_A.txt") in avlasning.saknade(upp, mapp)


def test_saknade_lamnar_ut_b_forst_nar_a_ar_inlamnad(tmp_path):
    inl, mapp, upp, las_ = _forbered(tmp_path)
    assert {x for _, x, _ in avlasning.saknade(upp, mapp)} == {"A"}
    lamna_in(mapp, {2: (las_[2], las_[2])}, vag=("A",))
    kvar = avlasning.saknade(upp, mapp)
    assert (2, "B", mapp / "sida02_B.txt") in kvar and all(x == "A" for s, x, _ in kvar if s != 2)


def test_inlamnad_lasning_flyttas_ur_arbetsmappen(tmp_path):
    """Läsning A ligger inte kvar bredvid sidbilderna när läsning B ska göras."""
    inl, mapp, upp, las_ = _forbered(tmp_path)
    lamna_in(mapp, {2: (las_[2], las_[2])}, vag=("A",))
    assert not list(mapp.glob("sida*_A.txt"))


def test_inlamnad_lasning_kan_inte_bytas_ut(tmp_path):
    inl, mapp, upp, las_ = _forbered(tmp_path)
    lamna_in(mapp, {nr: (t, t) for nr, t in las_.items()})
    andrad = las_[2].replace("|", "| 9", 1) if "|" in las_[2] else las_[2] + "\nx"
    _skriv(mapp, 2, "A", andrad)
    medd = avlasning.ta_emot(upp, mapp)
    assert any("Sida 2: läsning A är redan inlämnad och kan inte ändras" in m for m in medd)
    assert (mapp / "inlamnat" / "sida02_A.txt").read_text(encoding="utf-8") == las_[2]
    dok = avlasning.konvertera_med_avlasning(inl, mapp)
    assert dok["avlasning"]["osakra"] == 0


def test_andrad_lasning_efter_inlamning_stoppar_avlasningen(tmp_path, capsys):
    txt = text("HAN-REN", AR)
    pdf = skannad_pdf(txt, tmp_path / "ar.pdf")
    argv = [str(pdf), "--avlasning", str(tmp_path / "avl")]
    assert main(argv) == 5
    mapp = tmp_path / "avl" / "ar_avlasning"
    lamna_in(mapp, {nr: ("\n".join(till_lasning(r)),) * 2 for nr, r in sidor(txt).items()})
    f = mapp / "inlamnat" / "sida02_A.txt"
    f.chmod(0o644)
    f.write_text(f.read_text(encoding="utf-8") + "\nNy rad | 1 000 | 900", encoding="utf-8")
    capsys.readouterr()
    assert main(argv) == 7
    ut = capsys.readouterr().out
    assert "Spärr: Läsning A av sida 2" in ut and "har ändrats eller tagits bort" in ut and "måste göras om" in ut
    with pytest.raises(avlasning.AvlasningStoppad):
        avlasning.konvertera_med_avlasning(las(pdf), mapp)


def test_borttagen_inlamnad_lasning_stoppar_avlasningen(tmp_path):
    inl, mapp, upp, las_ = _forbered(tmp_path)
    lamna_in(mapp, {nr: (t, t) for nr, t in las_.items()})
    avlasning._ta_bort(mapp / "inlamnat" / "sida03_B.txt")
    with pytest.raises(avlasning.AvlasningStoppad):
        avlasning.saknade(upp, mapp)


def test_kommandot_tar_emot_a_och_sedan_b(tmp_path, capsys):
    """Hela vägen via kommandot: A och B skrivna i samma våg ger inte en färdig kontroll."""
    txt = text("HAN-REN", AR)
    pdf = skannad_pdf(txt, tmp_path / "ar.pdf")
    argv = [str(pdf), "--avlasning", str(tmp_path / "avl")]
    assert main(argv) == 5
    mapp = tmp_path / "avl" / "ar_avlasning"
    for nr, r in sidor(txt).items():
        for x in "AB":
            _skriv(mapp, nr, x, "\n".join(till_lasning(r)))
    capsys.readouterr()
    assert main(argv) == 5  # B avvisades; B lämnas ut nu
    ut = capsys.readouterr().out
    assert "AVLÄSNING: ar.pdf: Sida 2: läsning B togs inte emot" in ut and "sida 2: läsning B ur" in ut
    for nr, r in sidor(txt).items():
        _skriv(mapp, nr, "B", "\n".join(till_lasning(r)))
    capsys.readouterr()
    assert main(argv) == 0
    ut = capsys.readouterr().out
    assert "lästes av två gånger" in ut and "lika i varje tecken" not in ut  # läsningarna är lika (issue #112)


def test_teckenidentiska_lasningar_noteras_i_loggen_men_inte_i_utskrift_eller_rapport(tmp_path):
    """Issue #112: på rena skanningar blir två oberoende läsningar ofta lika i varje tecken (16 av 68 sidor i fas 4,
    alla av olika agenter), så en varning till användaren blev ett falsklarm. Lika läsningar på sidor med många
    belopp registreras i inlamnat/logg.json och i dokumentet, men blir ingen varning, och beloppen används som förut."""
    inl, mapp, upp, las_ = _forbered(tmp_path)
    lamna_in(mapp, {nr: (t, t) for nr, t in las_.items()})
    dok = avlasning.konvertera_med_avlasning(inl, mapp)
    manga = [nr for nr, t in las_.items() if avlasning.antal_belopp(t) >= avlasning.MANGA_BELOPP]
    fa = [nr for nr in las_ if nr not in manga]
    assert manga and fa
    logg = json.loads((mapp / "inlamnat" / "logg.json").read_text(encoding="utf-8"))
    assert logg["identiska"] == manga
    assert dok["avlasning"]["identiska"] == manga
    assert dok["avlasning"]["osakra"] == 0
    assert not any("lika i varje tecken" in v["text"] for v in dok["varningar"])
    res = kontroller.kor(dok)
    rapport.skriv(dok, res, tmp_path / "r.xlsx")
    wb = load_workbook(tmp_path / "r.xlsx")
    assert not any(c.value and "lika i varje tecken" in str(c.value)
                   for ws in wb.worksheets for r in ws.iter_rows() for c in r)


def test_lasningar_som_skiljer_sig_i_ett_tecken_noteras_inte(tmp_path):
    inl, mapp, upp, las_ = _forbered(tmp_path)
    lamna_in(mapp, {nr: (t, t.replace(" | ", "|", 1)) for nr, t in las_.items()})
    dok = avlasning.konvertera_med_avlasning(inl, mapp)
    olika = [nr for nr, t in las_.items() if t.replace(" | ", "|", 1) != t]
    assert olika and not set(olika) & set(dok["avlasning"]["identiska"])


def test_radslut_och_blanksteg_sist_raknas_inte_som_skillnad(tmp_path):
    a = "Rubrik\nKundfordringar | 1 000 | 900\n"
    assert avlasning._normal(a) == avlasning._normal(a.replace("\n", "\r\n") + "  \n\n")
    assert avlasning.antal_belopp("x | 1 000 | [?]\n| 2026 | 2025\nText 12") == 3


def test_ny_fil_rensar_skrivskyddade_lasningar(tmp_path):
    inl, mapp, upp, las_ = _forbered(tmp_path)
    lamna_in(mapp, {nr: (t, t) for nr, t in las_.items()})
    pdf = tmp_path / "ar.pdf"
    skannad_pdf(text("FAS-REN", AR), pdf)
    upp = avlasning.forbered(las(pdf), mapp)
    assert not (mapp / "inlamnat").exists()
    assert {x for _, x, _ in avlasning.saknade(upp, mapp)} == {"A"}


# --- git-repo ---------------------------------------------------------------------------------------------------

def test_rapport_i_git_repo_stoppas(tmp_path, capsys):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    fil = tmp_path / "ar.txt"
    fil.write_text(text("HAN-REN", AR), encoding="utf-8")
    assert main([str(fil), "--rapport", str(repo / "sub" / "r.xlsx")]) == 7
    assert "git-repot" in capsys.readouterr().out
    assert not (repo / "sub" / "r.xlsx").exists()
    for flagga in ("--dokument", "--ut"):
        assert main([str(fil), flagga, str(repo / "x.json")]) == 7
    assert not (repo / "x.json").exists()


def test_avlasning_i_git_repo_stoppas(tmp_path, capsys):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    pdf = skannad_pdf(text("HAN-REN", AR), repo / "ar.pdf")
    assert main([str(pdf)]) == 7
    assert "git-repot" in capsys.readouterr().out and not (repo / "ar_avlasning").exists()
    assert main([str(pdf), "--avlasning", str(tmp_path / "avl")]) == 5  # utanför repot går det


def test_rapport_utanfor_git_repo_skrivs(tmp_path):
    fil = tmp_path / "ar.txt"
    fil.write_text(text("HAN-REN", AR), encoding="utf-8")
    assert main([str(fil), "--rapport", str(tmp_path / "r.xlsx")]) == 0
    assert (tmp_path / "r.xlsx").is_file()
