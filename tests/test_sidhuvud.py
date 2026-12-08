"""Sidhuvud och sidfot (issue #11): rader som upprepas på flera sidor läses inte som text eller belopp.

Från piloten: bolagsnamn med organisationsnummer, "Årsredovisning för räkenskapsåret 2026" och datum i sidhuvudet
syntes i rapporten. En rad överst eller nederst som står på minst hälften av sidorna, bortsett från siffror som
ändras, tas bort före konverteringen och redovisas i lagningarna. En rad som bara står en gång rörs inte.
"""
import pytest
from conftest import RENA, text
from varianter import VARIANTER

from sifferkontroll.inlasning import rensning

SIDHUVUDEN = ["sidhuvud", "sidhuvud_tva_rader"]


def _utan_radnr(x):
    """Dokumentet utan det som beror på var raden står på sidan (sidhuvudet flyttar raderna nedåt)."""
    if isinstance(x, dict):
        return {k: _utan_radnr(v) for k, v in x.items() if k not in ("radnr", "skarvad_fran_rad")}
    if isinstance(x, list):
        return [_utan_radnr(v) for v in x]
    return x


def _jamforbart(dok):
    return _utan_radnr({k: v for k, v in dok.items() if k not in ("kalla", "lagningar")})


def _belopp(dok):
    ut = []
    for a in dok["avsnitt"]:
        for t in a["tabeller"]:
            for r in t["rader"]:
                ut += [(a["typ"], r["text"], c["kolumn"], c["varde"]) for c in r.get("celler", [])]
        for s in a.get("stycken", []):
            ut += [(a["typ"], s.get("text"), b.get("varde")) for b in s.get("belopp", [])]
    return ut


@pytest.mark.parametrize("variant", SIDHUVUDEN)
@pytest.mark.parametrize("bolag,fil", RENA)
def test_sidhuvud_ger_samma_dokument_som_utan(bolag, fil, variant, kor):
    t = text(bolag, fil)
    bas, _ = kor(t)
    dok, _ = kor(VARIANTER[variant](t))
    assert dok["bolag"] == bas["bolag"]
    assert dok["orgnr"] == bas["orgnr"]
    assert _belopp(dok) == _belopp(bas)
    assert _jamforbart(dok) == _jamforbart(bas)


@pytest.mark.parametrize("variant", SIDHUVUDEN)
def test_sidhuvudet_syns_inte_i_dokumentet_men_i_lagningarna(variant, kor):
    t = text("HAN-REN", "arsredovisning_2026.txt")
    bas, _ = kor(t)
    dok, _ = kor(VARIANTER[variant](t))
    for bit in ("559999-0012", "Årsredovisning 2026", "org.nr", "räkenskapsåret", "2027-03-14", "sida "):
        # förstasidans egen rad med organisationsnumret står kvar, som utan sidhuvud
        assert repr(dok["avsnitt"]).count(bit) == repr(bas["avsnitt"]).count(bit), bit
    assert any("sidhuvud" in x for x in dok["lagningar"]), dok["lagningar"]


@pytest.mark.parametrize("bolag,fil", RENA)
def test_rena_arsredovisningar_har_inget_sidhuvud(bolag, fil, kor):
    dok, _ = kor(text(bolag, fil))
    assert not any("sidhuvud" in x for x in dok["lagningar"]), dok["lagningar"]


# --- rensning.utan_sidhuvud direkt ---------------------------------------------------------------------------

RUBRIKER = ["Förvaltningsberättelse", "Resultaträkning", "Balansräkning", "Kassaflödesanalys", "Noter",
            "Not 5 Inventarier", "Not 6 Skulder", "Underskrifter"]


def _innehall(nr):
    return [RUBRIKER[nr - 1], "", f"{RUBRIKER[nr - 1]}, post {'ABCDEFGH'[nr - 1]}        1 000 000     900 000",
            f"Summa {RUBRIKER[nr - 1].lower()}                           1 000 000     900 000"]


def _sidor(n, topp=(), botten=(), mitt=None):
    """n sidor med olika innehåll; topp och botten är funktioner av sidnumret som ger en rad (eller None)."""
    ut = []
    for nr in range(1, n + 1):
        rader = [f(nr) for f in topp] + (list(mitt) if mitt else _innehall(nr)) + [f(nr) for f in botten]
        ut.append((nr, [r for r in rader if r is not None]))
    return ut


def _text(sidor):
    return ["\n".join(r for r in rader if r.strip()) for _, rader in sidor]


def test_upprepad_rad_overst_tas_bort_och_redovisas():
    sidor = _sidor(6, topp=[lambda n: "Exempel AB, org.nr 556677-8899                    Årsredovisning 2026"])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert all("556677-8899" not in t for t in _text(ut))
    assert all(RUBRIKER[nr - 1] in t for (nr, _), t in zip(ut, _text(ut)))
    assert len(lag) == 1 and "6 rader" in lag[0] and "Exempel AB" in lag[0]


def test_rader_tas_bort_med_blanksteg_sa_att_radnumren_star_kvar():
    sidor = _sidor(4, topp=[lambda n: "Exempel AB    556677-8899"])
    ut, _ = rensning.utan_sidhuvud(sidor)
    assert [len(r) for _, r in ut] == [len(r) for _, r in sidor]


def test_siffror_som_andras_hindrar_inte():
    sidor = _sidor(5, topp=[lambda n: f"Årsredovisning för räkenskapsåret 2026, sida {n}       2027-03-1{n}"])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert all("räkenskapsåret" not in t for t in _text(ut)), _text(ut)
    assert lag


def test_upprepad_sidfot_tas_bort():
    sidor = _sidor(5, botten=[lambda n: "Exempel AB  ·  Storgatan 1, 111 22 Exempelstad  ·  556677-8899"])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert all("Storgatan" not in t for t in _text(ut))
    assert lag


def test_rad_som_bara_star_en_gang_rors_inte():
    sidor = _sidor(6, topp=[lambda n: "Årsredovisning för Exempel AB" if n == 1 else None,
                            lambda n: "556677-8899" if n == 1 else None])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert ut == sidor and lag == []


def test_rad_pa_farre_an_halften_av_sidorna_rors_inte():
    sidor = _sidor(8, topp=[lambda n: "Noter" if n in (5, 6, 7) else None])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert ut == sidor and lag == []


def test_upprepade_kolumnrubriker_och_belopp_rors_inte():
    sidor = _sidor(6, topp=[lambda n: "Belopp i kr                     Not      2026-12-31      2025-12-31",
                            lambda n: "Ingående balans                          1 250 000       1 100 000",
                            lambda n: "                                             2026            2025"])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert ut == sidor and lag == []


def test_rad_mitt_pa_sidan_rors_inte():
    """Bara sidans tre första och tre sista rader kan vara sidhuvud eller sidfot."""
    slut = ("Text", "Mer", "Slut")
    sidor = [(nr, rader + ["Exempel AB, org.nr 556677-8899"] + [f"{o} om {RUBRIKER[nr - 1].lower()}" for o in slut])
             for nr, rader in _sidor(5)]
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert ut == sidor and lag == []


def test_organisationsnummer_och_artal_i_sidhuvudet_blir_aldrig_belopp(kor):
    """Årtalet i en egen kolumn ("2026") ser ut som ett belopp på fyra siffror; i sidhuvudet läses det inte."""
    from varianter import _sidor as sidor_ur, _text as text_ur

    ren = text("KON-REN", "arsredovisning_2026.txt")
    sidor = sidor_ur(ren)
    for s in sidor:
        s[1][:0] = ["Exempel AB          556677-8899          2026          2027-03-14", ""]
    dok, res = kor(text_ur(sidor))
    bas, basres = kor(ren)
    assert not {v for *_, v in _belopp(dok)} & {556677, 8899, 5566778899, 2026, 2027}
    assert _belopp(dok) == _belopp(bas)
    assert res["sammanfattning"] == basres["sammanfattning"]


def test_belopp_med_tre_siffror_i_radens_kant_rors_inte():
    """I tkr är "120" och "95" vanliga belopp: en rad med dem står kvar fast den står sist på flera sidor."""
    sidor = _sidor(4, botten=[lambda n: "Årets resultat                       120            95" if n in (2, 3)
                              else None])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert ut == sidor and lag == []


@pytest.mark.parametrize("rad", ["Summa eget kapital                   450", "Utdelning                (95)        -",
                                 "Soliditet (%)                       47,6"])
def test_samma_korta_tal_pa_varje_sida_ar_belopp(rad):
    sidor = _sidor(4, botten=[lambda n: rad])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert ut == sidor and lag == []


def test_sidnummer_i_radens_kant_tas_bort_med_sidfoten():
    sidor = _sidor(5, botten=[lambda n: f"Exempel AB, org.nr 556677-8899                              {n + 1}"])
    ut, lag = rensning.utan_sidhuvud(sidor)
    assert all("556677-8899" not in t for t in _text(ut))
    assert lag


KORT_TKR = """=== SIDA 1 ===
Årsredovisning för Kortbolaget Exempel Femton AB

559999-0015
Räkenskapsåret 2026-01-01 – 2026-12-31

Fiktivt testbolag. Årsredovisningen är konstruerad för test av granskningsstöd och avser inget verkligt företag.
Styrelsen avger följande årsredovisning. Om inte annat särskilt anges, redovisas alla belopp i tusentals kronor (tkr).
=== SIDA 2 ===
Förvaltningsberättelse

Allmänt om verksamheten
Bolaget bedriver konsultverksamhet i Exempelstad.

Flerårsöversikt
Belopp i tkr                                                     2026                    2025
Nettoomsättning                                                 1 450                   1 320
Årets resultat                                                    120                      95
=== SIDA 3 ===
Resultaträkning
Belopp i tkr                                              Not        2026        2025
Nettoomsättning                                                     1 450       1 320
Övriga externa kostnader                                             -830        -760
Personalkostnader                                                    -470        -440
Rörelseresultat                                                       150         120
Skatt på årets resultat                                               -30         -25
Årets resultat                                                        120          95
=== SIDA 4 ===
Balansräkning
Belopp i tkr                                              Not  2026-12-31  2025-12-31
TILLGÅNGAR
Kassa och bank                                                        900         780
SUMMA TILLGÅNGAR                                                      900         780

EGET KAPITAL OCH SKULDER
Aktiekapital                                                           50          50
Balanserat resultat                                                   430         335
Årets resultat                                                        120          95
Summa eget kapital                                                    600         480
Leverantörsskulder                                                    300         300
SUMMA EGET KAPITAL OCH SKULDER                                        900         780
"""


def test_kort_arsredovisning_i_tkr_behaller_arets_resultat_sist_pa_sidan(kor, monkeypatch):
    """Fyra sidor (gränsen blir två sidor) där "Årets resultat   120   95" är sista raden på sida 2 och 3."""
    dok, res = kor(KORT_TKR)
    assert not any("sidhuvud" in x for x in dok["lagningar"]), dok["lagningar"]
    rader = [(a["typ"], r["text"]) for a in dok["avsnitt"] for t in a["tabeller"] for r in t["rader"]]
    assert sum(1 for _, t in rader if t == "Årets resultat") == 3, rader
    monkeypatch.setattr(rensning, "utan_sidhuvud", lambda sidor: (sidor, []))  # som före #11
    bas, basres = kor(KORT_TKR, namn="bas.txt")
    assert _belopp(dok) == _belopp(bas)
    assert res["sammanfattning"] == basres["sammanfattning"]
    assert res["sammanfattning"]["belopp_avprickade"] > 0
