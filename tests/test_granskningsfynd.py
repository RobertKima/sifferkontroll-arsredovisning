"""Fynd i granskningen av version 0.4.9. Allt här är påhittat."""
from dataclasses import replace

from sifferkontroll import avlasning
from sifferkontroll.inlasning import las, rensning
from sifferkontroll.kontroller.gemensamt import ar_belopp
from sifferkontroll.konvertering import underskrifter
from sifferkontroll.konvertering.motor import _metadata


def test_tidig_ort_och_datum_med_olasta_sidor_efter_kapar_inte():
    sidor = [(1, ["Fastställelseintyg", "Stockholm den 21 april 2027"]), (2, []), (3, [])]
    assert underskrifter.hitta(sidor, okanda={2, 3}) is None


def test_underskrifter_efter_balansrakning_kapar_olasta_sidor():
    sidor = [(1, ["Balansräkning", "Summa tillgångar   100   90"]),
             (2, ["Stockholm den 21 april 2027", "Anna Exempel"]), (3, [])]
    a = underskrifter.hitta(sidor, okanda={3})
    assert a["avskurna_sidor"] == [3]


def test_avbrottet_finns_kvar_efter_avlasningen(tmp_path):
    fil = tmp_path / "ar.txt"
    fil.write_text("Balansräkning\nSumma tillgångar   100   90\n", encoding="utf-8")
    inl = las(str(fil))
    inl = replace(inl, avbrott={"text": "Avläsningen avbröts"})
    ut = avlasning._med_lasning(inl, tmp_path, {"sidor": [], "fel": []}, "A")
    assert ut.avbrott == {"text": "Avläsningen avbröts"}


def test_rubrik_pa_flera_skannade_sidor_ar_inget_sidhuvud():
    sidor = [(1, ["Balansräkning", "Summa tillgångar   100   90"]), (2, ["Balansräkning", "Summa skulder   100   90"])]
    ut, _, huvuden = rensning.utan_sidhuvud_och_texter(sidor)
    assert ut == sidor and huvuden == []


def test_bolagsnamn_och_orgnr_i_sidhuvudet_tas_fortfarande_bort():
    sidor = [(n, ["Exempel AB", "556677-8899", "Rad", f"Text {n}"]) for n in (1, 2)]
    ut, _, huvuden = rensning.utan_sidhuvud_och_texter(sidor)
    assert all(not r[1][0].strip() and not r[1][1].strip() for r in ut)
    assert "556677-8899" in huvuden


def test_tva_belopp_pa_en_rad_ar_inte_ett_sidnummer():
    for rad in ("Årets resultat   45   (15)", "  45    (15)", "-45        -"):
        assert rensning._utan_sidnummer_pa_raden(rad) == rad.rstrip()
        assert not rensning._bara_sidnummer(rad)
    sidor = [(1, ["Rubrik", "Text", "Årets resultat   45   (15)"]), (2, ["Rubrik", "Text", "Summa   -45        -"])]
    ut, _ = rensning.utan_sidnummer(sidor)
    assert ut == sidor


def test_riktiga_sidnummer_tas_fortfarande_bort():
    for rad in ("2 (7)", "2(7)", "Sida 2 av 7", "- 2 -", "3/7"):
        assert rensning._bara_sidnummer(rad)
    assert rensning._utan_sidnummer_pa_raden("Exempel AB Sida 2 av 7") == "Exempel AB"


def test_avkastning_och_marginal_ar_kronor_utanfor_oversikten():
    assert ar_belopp("Avkastningsskatt", 10, 12)
    assert ar_belopp("Avkastning på kapitalförsäkring", 10, 12)
    assert not ar_belopp("Avkastning på eget kapital", 10, 12, oversikt=True)
    assert not ar_belopp("Kassalikviditet", 120, 110, oversikt=True)
    assert not ar_belopp("Soliditet", 40, 41)


def test_orgnr_ur_sidhuvudet_nar_det_inte_star_pa_sidorna():
    sidor = [(1, ["Årsredovisning", "Exempel AB"]), (2, ["Förvaltningsberättelse, moderbolag 111111-2222"])]
    assert _metadata(sidor, ["Exempel AB", "556677-8899"])["orgnr"] == "556677-8899"
    assert _metadata(sidor, [])["orgnr"] == "111111-2222"


def test_innehallsforteckning_raknas_inte_som_sedd_tabell():
    sidor = [(1, ["Innehåll", "Resultaträkning          4", "Balansräkning          5"]),
             (2, ["Fastställelseintyg", "Stockholm den 21 april 2027"]), (3, []), (4, [])]
    assert underskrifter.hitta(sidor, okanda={3, 4}) is None
    # utan sidnummer, under rubriken Innehåll
    sidor = [(1, ["Innehåll", "Resultaträkning", "Balansräkning"]),
             (2, ["Stockholm den 21 april 2027"]), (3, [])]
    assert underskrifter.hitta(sidor, okanda={3}) is None


def test_rubrik_med_ar_raknas_som_sedd_tabell():
    sidor = [(1, ["Resultaträkning   2026   2025", "Nettoomsättning   100   90"]),
             (2, ["Stockholm den 21 april 2027", "Anna Exempel"]), (3, [])]
    assert underskrifter.hitta(sidor, okanda={3})["avskurna_sidor"] == [3]


def test_innehallsrad_med_sidintervall_raknas_inte_som_sedd_tabell():
    for rad in ("Balansräkning   5-6", "Balansräkning   5–6", "Balansräkning   s. 4", "Balansräkning   sid 4"):
        sidor = [(1, ["Förvaltningsberättelse   3", rad]), (2, ["Stockholm den 21 april 2027"]), (3, [])]
        assert underskrifter.hitta(sidor, okanda={3}) is None, rad


def test_rubrik_med_not_och_enhet_raknas_som_sedd_tabell():
    sidor = [(1, ["Balansräkning   Not   2026   2025   Belopp i kr", "Summa tillgångar   100   90"]),
             (2, ["Stockholm den 21 april 2027", "Anna Exempel"]), (3, [])]
    assert underskrifter.hitta(sidor, okanda={3})["avskurna_sidor"] == [3]
