"""Sidnummer i olika former (issue #61): vilka former som tas bort och vilka belopp som aldrig rörs.

Pilotanvändaren rapporterade att sidnummer fortfarande kontrolleras. Filen gick inte att läsa, så formen är okänd;
här prövas de vanliga formerna i svenska årsredovisningar, i sidfot, i sidhuvud, på samma rad som bolagsnamnet, mitt
på sidan och på skannade sidor (där avläsningen skriver sidnumret som en vanlig rad).
"""
import pytest
from conftest import text
from skanning import skannad_pdf, sidor as sidor_ur, till_lasning
from test_sidhuvud import _belopp, _sidor, _text

from sifferkontroll import avlasning, kontroller
from sifferkontroll.inlasning import las, rensning
from sifferkontroll.konvertering import konvertera

pytest.importorskip("PIL")

INNEHALL = ["Balansräkning", "Belopp i kr          2026-12-31", "Aktiekapital          100 000",
            "Summa eget kapital          100 000"]
SIDNUMMER = ["2 (9)", "2(9)", "Sida 2 av 9", "Sida 2", "Sid 2", "Sid. 2", "Sidan 2 av 9", "s. 2", "Page 2 of 9",
             "2/9", "2 / 9", "- 2 -", "-2-", "– 2 –", "— 2 —", "· 2 ·", "Sida 2 (9)", "2 av 9"]


def _sida(nr, topp=(), botten=(), mitt=()):
    return (nr, list(topp) + INNEHALL + list(mitt) + ["Skulder          5 000", ""] + list(botten))


@pytest.mark.parametrize("form", SIDNUMMER)
def test_sidnummer_i_sidfoten_i_alla_former(form):
    ut, lag = rensning.utan_sidnummer([_sida(2, botten=["                    " + form])])
    assert ut[0][1][-1].strip() == "" and lag
    assert ut[0][1][:-1] == _sida(2, botten=[""])[1][:-1]


@pytest.mark.parametrize("form", SIDNUMMER)
def test_sidnummer_i_sidhuvudet_i_alla_former(form):
    ut, lag = rensning.utan_sidnummer([_sida(2, topp=["                    " + form, ""])])
    assert ut[0][1][0].strip() == "" and lag
    assert ut[0][1][2:] == _sida(2, topp=["", ""])[1][2:]


@pytest.mark.parametrize("form", ["Sida 2 av 9", "Sida 2", "Sid 2", "s. 2", "Page 2 of 9", "2 (9)", "2 av 9"])
def test_sidnummer_sist_pa_raden_med_bolagsnamn_tas_bort_men_inte_namnet(form):
    """Ett enda blanksteg mellan namnet och sidnumret gör dem till ett fält; bara sidnumret ska bort."""
    ut, lag = rensning.utan_sidnummer([_sida(2, topp=["Exempel AB 556677-8899 " + form])])
    assert ut[0][1][0] == "Exempel AB 556677-8899" and lag


@pytest.mark.parametrize("form", ["Sida 2 av 9", "2 (9)", "- 2 -", "Sid 2"])
def test_sidnummer_mitt_pa_sidan_pa_egen_rad_tas_bort(form):
    """Skannade sidor kan ge sidnumret mitt på sidan (sidfoten läses före sista tabellraderna)."""
    mitt = ["Not 4 Inventarier", "", "      " + form, "Ingående anskaffningsvärden          80 000"]
    ut, lag = rensning.utan_sidnummer([_sida(2, mitt=mitt)])
    assert form not in "\n".join(ut[0][1]) and lag
    assert "Ingående anskaffningsvärden          80 000" in ut[0][1]


def test_ensamt_tal_mitt_pa_sidan_rors_aldrig():
    mitt = ["Antal anställda", "", "      2", "Medelantal"]
    sidor = [_sida(2, mitt=mitt)]
    ut, lag = rensning.utan_sidnummer(sidor)
    assert ut == sidor and lag == []


@pytest.mark.parametrize("rad", ["Skatt på årets resultat                     (2)", "Utdelning          [2]",
                                 "Årets resultat          2.", "Summa                    – 2", "Not 2 (9)  1 000"])
def test_belopp_i_radens_kant_som_liknar_sidnummer_rors_inte(rad):
    sidor = [_sida(2, botten=[rad])]
    ut, lag = rensning.utan_sidnummer(sidor)
    assert ut == sidor and lag == []


def test_ensamt_tal_i_sidfoten_som_inte_foljer_numreringen_ar_ett_belopp():
    """Sida 2 med en ensam "450" på sista raden: ingen sida har ett sidnummer som matchar, så beloppet står kvar."""
    sidor = [_sida(2, botten=["                    450"]), _sida(3, botten=["                    450"])]
    ut, lag = rensning.utan_sidnummer(sidor)
    assert ut == sidor and lag == []


def test_ensamt_tal_i_sidfoten_som_foljer_numreringen_tas_bort():
    sidor = [_sida(n, botten=[f"                    {n}"]) for n in (2, 3, 4)]
    ut, lag = rensning.utan_sidnummer(sidor)
    assert all(r[-1] == "" for _, r in ut) and lag == ["sidnummer togs bort (3 st)"]


def test_ensamt_tal_i_sidfoten_med_forsattsblad_foljer_numreringen_med_forskjutning():
    """Försättsbladet är onumrerat: pdf-sida 2 har sidnummer 1, sida 3 har 2 och så vidare."""
    sidor = [_sida(n, botten=[f"                    {n - 1}"]) for n in (2, 3, 4)]
    ut, lag = rensning.utan_sidnummer(sidor)
    assert all(r[-1] == "" for _, r in ut) and lag


def test_ensamt_tal_ensam_pa_en_rad_i_sidhuvudet_tas_bort_nar_det_foljer_numreringen():
    sidor = [_sida(n, topp=[f"                    {n}", ""]) for n in (2, 3, 4)]
    ut, lag = rensning.utan_sidnummer(sidor)
    assert all(r[0] == "" for _, r in ut) and lag


def test_ensamt_tal_i_sidhuvudet_som_inte_foljer_numreringen_rors_inte():
    sidor = [_sida(n, topp=["                    450", ""]) for n in (2, 3, 4)]
    ut, lag = rensning.utan_sidnummer(sidor)
    assert ut == sidor and lag == []


@pytest.mark.parametrize("form", ["{n}", "Sida {n}", "Sid {n}", "{n} (9)", "Sida {n} av 9", "- {n} -", "s. {n}"])
def test_sidnummer_pa_samma_rad_som_bolagsnamn_och_organisationsnummer(form):
    sidor = _sidor(5, topp=[lambda n: "Exempel AB          556677-8899          " + form.format(n=n)])
    ut, lag = rensning.utan_sidnummer(sidor)
    ut, lag2 = rensning.utan_sidhuvud(ut)
    assert all("556677-8899" not in t and "Exempel" not in t for t in _text(ut)), _text(ut)
    assert lag or lag2


def test_bolagsnamn_med_ett_blanksteg_och_siffran_sist_tas_bort_med_sidhuvudet():
    sidor = _sidor(5, topp=[lambda n: f"Exempel AB 556677-8899 {n + 1}"])
    ut, lag = rensning.utan_sidhuvud(rensning.utan_sidnummer(sidor)[0])
    assert all("556677-8899" not in t for t in _text(ut)) and lag


# --- skannade sidor: avläsningen skriver sidhuvud och sidnummer som vanliga rader -------------------------------

def _lasning_med_sidnummer(rader, nr, form):
    return ["Exempel Bolaget AB | 559999-0012"] + rader + ["", form.format(n=nr)]


@pytest.mark.parametrize("form", ["Sida {n} av 9", "{n} (9)", "{n}", "- {n} -"])
def test_sidnummer_pa_skannade_sidor_kontrolleras_inte(form, tmp_path):
    txt = text("HAN-REN", "arsredovisning_2026.txt")
    pdf = skannad_pdf(txt, tmp_path / "skannad.pdf")
    inl = las(pdf)
    mapp = avlasning.mapp_for(pdf)
    upp = avlasning.forbered(inl, mapp)
    for nr, rader in sidor_ur(txt).items():
        t = "\n".join(_lasning_med_sidnummer(till_lasning(rader), nr, form))
        for x in "AB":
            (mapp / f"sida{nr:02d}_{x}.txt").write_text(t, encoding="utf-8")
    assert avlasning.saknade(upp, mapp) == []
    dok = avlasning.konvertera_med_avlasning(inl, mapp)
    bas = avlasning.konvertera_med_avlasning(inl, _utan_sidnummer_mapp(txt, inl, upp, mapp))
    assert _belopp(dok) == _belopp(bas)
    assert any("Skannade sidor: sidnummer" in x for x in dok["lagningar"]), dok["lagningar"]
    assert any("Skannade sidor: sidhuvud" in x for x in dok["lagningar"]), dok["lagningar"]
    assert kontroller.kor(dok)["sammanfattning"] == kontroller.kor(bas)["sammanfattning"]


def _utan_sidnummer_mapp(txt, inl, upp, mapp):
    ren = mapp.parent / "ren_avlasning"
    ren.mkdir(exist_ok=True)
    for f in mapp.glob("*.txt"):
        (ren / f.name).write_text("\n".join(till_lasning(sidor_ur(txt)[int(f.name[4:6])])), encoding="utf-8")
    (ren / "uppdrag.json").write_text((mapp / "uppdrag.json").read_text(encoding="utf-8"), encoding="utf-8")
    return ren
