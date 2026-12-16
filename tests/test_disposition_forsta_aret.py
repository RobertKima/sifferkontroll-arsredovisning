"""Resultatdispositionen i ett första verksamhetsår (issue #95), återskapad på det fiktiva testbolaget HAN-REN.
Inga verkliga årsredovisningar används; beloppen är påhittade.

Bolaget har bara årets vinst att disponera. Medlen är en enda rad utan egen summarad, och den första summaraden
kommer efter dispositionen:

    årets vinst                     520 774
    disponeras så att
    till aktieägarna utdelas        400 000
    i ny räkning överföres          120 774
                                    520 774

Rubriken "disponeras så att" skiljer medlen från dispositionen. Summaraden ska prövas mot dispositionens rader och
mot medlen, inte mot alla rader ovanför den (det gav dubbla beloppet). Rubriken ska inte heller skarvas ihop med
nästa rad i inläsningen."""
import pytest
from conftest import text

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BREDD = 141  # beloppen i HAN-REN:s disposition slutar i den här kolumnen

VANLIG = """Styrelsen föreslår att till förfogande stående vinstmedel (kr):
Balanserat resultat                                                                                                              5 265 474
Årets resultat                                                                                                                     520 774
Summa                                                                                                                            5 786 248
disponeras så att
till aktieägarna utdelas                                                                                                           450 000
i ny räkning överförs                                                                                                            5 336 248
Summa                                                                                                                            5 786 248
"""


def _rad(etikett, belopp=None):
    if belopp is None:
        return etikett
    return etikett + " " * (BREDD - len(etikett) - len(belopp)) + belopp


def _disposition(rader, rubrik="disponeras så att"):
    """Dispositionen för ett första verksamhetsår: årets vinst, rubriken, dispositionsraderna och en summarad utan
    text."""
    ut = ["Styrelsen föreslår att till förfogande stående vinstmedel (kronor):", "", _rad("årets vinst", "520 774"), "",
          rubrik]
    ut += [_rad(e, b) for e, b in rader]
    return "\n".join(ut) + "\n"


def _byt_disposition(ny):
    assert VANLIG in HAN
    return HAN.replace(VANLIG, ny, 1)


UTDELNING = _disposition([("till aktieägarna utdelas", "400 000"), ("i ny räkning överföres", "120 774"),
                          ("", "520 774")])
BARA_NY_RAKNING = _disposition([("i ny räkning överföres", "520 774"), ("", "520 774")])
ENLIGT_FOLJANDE = _disposition([("till aktieägarna utdelas", "400 000"), ("i ny räkning överföres", "120 774"),
                                ("", "520 774")],
                               rubrik="Styrelsen föreslår att medlen disponeras enligt följande:")
FEL = _disposition([("till aktieägarna utdelas", "400 000"), ("i ny räkning överföres", "119 774"),
                    ("", "520 774")])  # planterat fel: raderna summerar till 519 774


def _kor(tmp_path, t):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    return dok, kontroller.kor(dok)


def _dispositionsrader(dok):
    return [r for a in dok["avsnitt"] if a["typ"] == "resultatdisposition" for t in a["tabeller"] for r in t["rader"]]


def _s7(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S7"]


def _avviker(res):
    return [(k["kontroll"], k["text"], k.get("angivet"), k.get("beraknat")) for k in res["kontroller"]
            if k["status"] == "avviker"]


def _belopp_i_dispositionen(res):
    return [c for c in res["belopp"] if c["avsnittstyp"] == "resultatdisposition"]


@pytest.mark.parametrize("t", [UTDELNING, BARA_NY_RAKNING, ENLIGT_FOLJANDE, VANLIG],
                         ids=["utdelning", "bara_ny_rakning", "enligt_foljande", "vanlig"])
def test_rubriken_skarvas_inte_ihop_med_nasta_rad(tmp_path, t):
    dok, _ = _kor(tmp_path, _byt_disposition(t))
    rader = _dispositionsrader(dok)
    texter = [r["text"] for r in rader]
    assert not any("disponeras" in x and r["typ"] == "belopp" for x, r in zip(texter, rader)), texter
    rubrik = [r for r in rader if "disponeras" in r["text"]]
    assert len(rubrik) == 1 and rubrik[0]["typ"] == "rubrik", rader
    assert "i ny räkning överföres" in texter or "i ny räkning överförs" in texter, texter


@pytest.mark.parametrize("t", [UTDELNING, BARA_NY_RAKNING, ENLIGT_FOLJANDE],
                         ids=["utdelning", "bara_ny_rakning", "enligt_foljande"])
def test_forsta_aret_ger_inga_avvikelser(tmp_path, t):
    _, res = _kor(tmp_path, _byt_disposition(t))
    assert _avviker(res) == []
    s7 = _s7(res)
    assert s7 and {k["status"] for k in s7} == {"stammer"}, s7
    # summaraden prövas mot dispositionens rader och mot medlen, aldrig mot dubbla beloppet
    assert not any(k.get("beraknat") == 2 * 520_774 for k in s7), s7
    summor = [k for k in s7 if k.get("beraknat") == 520_774 and k.get("angivet") == 520_774]
    assert {k["text"] for k in summor} >= {"Summa disponerat", "Disponerat belopp = summa till förfogande"}, s7
    mot_br = [k for k in s7 if k["text"] == "årets vinst mot balansräkningen"]
    assert len(mot_br) == 1 and mot_br[0]["status"] == "stammer", s7
    disp = _belopp_i_dispositionen(res)
    assert disp and all(c["status"] in ("stammer", "bara_i_summa") for c in disp), disp


def test_planterat_fel_i_dispositionen_blir_rott(tmp_path):
    _, res = _kor(tmp_path, _byt_disposition(FEL))
    fel = [x for x in _avviker(res) if x[0] == "S7"]
    assert ("S7", "Summa disponerat", 520_774, 519_774) in fel, _avviker(res)
    assert not any(x[3] == 2 * 520_774 - 1_000 for x in fel), fel


def test_vanlig_disposition_med_egen_summarad_som_forut(tmp_path):
    _, res = _kor(tmp_path, HAN)
    assert _avviker(res) == []
    s7 = {k["text"]: k for k in _s7(res)}
    assert s7["Summa till förfogande"]["beraknat"] == 5_786_248
    assert s7["Summa disponerat"]["beraknat"] == 5_786_248
    assert s7["Disponerat belopp = summa till förfogande"]["status"] == "stammer"
    assert {k["status"] for k in s7.values()} == {"stammer"}, s7


def test_flera_rader_medel_utan_summa_jamfors_med_dispositionens_summa(tmp_path):
    """Balanserat resultat och årets resultat utan egen summarad: dispositionens summarad prövas mot dess rader och
    mot medlens summa, inte mot alla rader ovanför den."""
    t = "\n".join(["Styrelsen föreslår att till förfogande stående vinstmedel (kr):",
                   _rad("Balanserat resultat", "5 265 474"), _rad("Årets resultat", "520 774"), "disponeras så att",
                   _rad("till aktieägarna utdelas", "450 000"), _rad("i ny räkning överförs", "5 336 248"),
                   _rad("", "5 786 248")]) + "\n"
    _, res = _kor(tmp_path, _byt_disposition(t))
    assert _avviker(res) == []
    s7 = {k["text"]: k for k in _s7(res)}
    assert {k["status"] for k in s7.values()} == {"stammer"}, s7
    assert s7["Summa disponerat"]["beraknat"] == 5_786_248
    assert s7["Disponerat belopp = summa till förfogande"]["beraknat"] == 5_786_248


# Den vanliga långa formuleringen (14 ord). Rubriken känns igen på slutfrasen, oavsett hur lång raden är.
LANG_RUBRIK = "Styrelsen och verkställande direktören föreslår att de till förfogande stående medlen disponeras enligt följande:"


@pytest.mark.parametrize("fel", [False, True], ids=["rätt", "planterat_fel"])
def test_lang_rubrik_skiljer_medlen_fran_dispositionen(tmp_path, fel):
    ny = "119 774" if fel else "120 774"
    t = _disposition([("till aktieägarna utdelas", "400 000"), ("i ny räkning överföres", ny), ("", "520 774")],
                     rubrik=LANG_RUBRIK)
    dok, res = _kor(tmp_path, _byt_disposition(t))
    rader = _dispositionsrader(dok)
    assert [r["typ"] for r in rader if "disponeras" in r["text"]] == ["rubrik"], rader
    s7 = _s7(res)
    assert not any(k.get("beraknat") in (2 * 520_774, 2 * 520_774 - 1_000) for k in s7), s7
    if fel:
        assert ("S7", "Summa disponerat", 520_774, 519_774) in _avviker(res), _avviker(res)
    else:
        assert _avviker(res) == []
        assert {k["status"] for k in s7} == {"stammer"}, s7


@pytest.mark.parametrize("forsta", ["Inköp som enligt investeringsplanen disponeras",
                                    "Inköp som i redovisningen behandlas så att"])
def test_etikett_i_not_som_slutar_pa_disponeras_skarvas_som_forut(tmp_path, forsta):
    """Undantaget från skarvningen gäller bara resultatdispositionen: en etikett i en not vars första rad slutar på
    "disponeras" eller "behandlas så att" blir en rad som förut."""
    gammal = [x for x in HAN.splitlines() if x.startswith("Inköp ") and x.rstrip().endswith("210 000")]
    assert len(gammal) == 1, gammal
    ny = forsta + "\n" + "för nya inventarier" + gammal[0][len("för nya inventarier"):]
    dok, res = _kor(tmp_path, HAN.replace(gammal[0], ny, 1))
    texter = [r["text"] for a in dok["avsnitt"] if a["typ"] == "noter" for t in a["tabeller"] for r in t["rader"]]
    assert f"{forsta} för nya inventarier" in texter, texter
    assert forsta not in texter, texter
    assert _avviker(res) == []
