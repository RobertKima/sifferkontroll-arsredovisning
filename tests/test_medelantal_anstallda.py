"""Issue #96: noten Anställda och personalkostnader med medelantalet anställda, återskapat på det fiktiva testbolaget
HAN-REN. Inga verkliga årsredovisningar används.

Resultaträkningens rad Personalkostnader hänvisar till not 2. Har noten bara medelantalet anställda är beloppen
antal personer, inte kronor: S4 jämför dem aldrig med Personalkostnader, varken notens summarad ("Summa" eller
"Totalt") eller "varav män". Noten ger då inget rött och raden i resultaträkningen ingen grå hänvisning. Har noten
också löner och sociala kostnader prövas bara kronbeloppen mot Personalkostnader, som förut."""
import pytest
from conftest import text

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BREDD = 113  # högerkanten för årets kolumn i HAN-REN:s noter
ANTAL_SKAL = "antal anställda, jämförs inte med resultaträkningen"


def _rad(namn, i_ar="", i_fjol=""):
    if not i_ar and not i_fjol:
        return namn
    return namn + " " * (BREDD - len(namn) - len(i_ar)) + i_ar + " " * (24 - len(i_fjol)) + i_fjol


def _bolag(rader, rubrik="Not 2 Anställda och personalkostnader"):
    """HAN-REN med not 2 (som Personalkostnader hänvisar till) utbytt mot rubrik och rader [(namn, år, fjol)]."""
    t = HAN.splitlines()
    i = t.index("Not 2 Medelantal anställda")
    j = next(n for n, r in enumerate(t) if r.startswith("Not 3 "))
    t[i:j] = [rubrik, t[i + 1]] + [_rad(*x) for x in rader] + [""]
    return "\n".join(t) + "\n"


def _kor(tmp_path, t, **kw):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    return dok, kontroller.kor(dok, **kw)


def _s4_not2(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4"
            and ("Not 2" in k["text"] or k["text"].startswith("Personalkostnader"))]


def _belopp(dok, res, text):
    """Not 2:s belopp på raden text (HAN-REN har Summa-rader också i andra tabeller)."""
    not2 = {t["id"] for a in dok["avsnitt"] if a["typ"] == "noter" for t in a["tabeller"] if str(t.get("not")) == "2"}
    ut = [c for c in res["belopp"] if c["text"] == text and c["tabell"] in not2]
    assert ut
    return ut


def _personalkostnader(res):
    return [c for c in res["belopp"] if c["text"] == "Personalkostnader" and c["avsnittstyp"] == "resultatrakning"]


@pytest.mark.parametrize("summaord", ["Summa", "Totalt"])
def test_bara_medelantal_med_summarad_jamfors_inte(tmp_path, summaord):
    dok, res = _kor(tmp_path, _bolag([("Medelantalet anställda",), (summaord, "5", "4")]))
    assert _s4_not2(res) == [], _s4_not2(res)
    assert [k for k in res["kontroller"] if k["status"] == "avviker"] == []
    for c in _belopp(dok, res, summaord):
        assert c["status"] == "ej_kontrollerad", c
        assert c["orsaker"][0] == ANTAL_SKAL, c
    for c in _personalkostnader(res):
        assert c["status"] != "avviker", c
        assert not any(res["kontroller"][i]["kontroll"] == "S4" for i in c["kontroller"]), c


@pytest.mark.parametrize("summaord", ["Summa", "Totalt"])
def test_bara_medelantal_ger_ingen_gra_notmarkering(tmp_path, summaord):
    _, res = _kor(tmp_path, _bolag([("Medelantalet anställda",), (summaord, "5", "4")]), notnummer_gront=True)
    assert [r for r in res["notmarkering"]["rader"] if r["text"] == "Personalkostnader"] == []


@pytest.mark.parametrize("rubrik", ["Medelantal anställda", "Antal anställda"])
def test_varianter_av_rubriken_med_varav(tmp_path, rubrik):
    rader = [(rubrik,), ("Summa", "5", "4"), ("varav män", "3", "2"), ("varav kvinnor", "2", "2")]
    _, res = _kor(tmp_path, _bolag(rader))
    assert _s4_not2(res) == [], _s4_not2(res)
    # inte heller som delar av Personalkostnader i S13 (delbelopp)
    assert [k for k in res["kontroller"] if k["kontroll"] == "S13" and "varav" in k["text"]] == []
    assert [k for k in res["kontroller"] if k["status"] == "avviker"] == []


def test_antalsraderna_summeras_fortfarande_av_s5(tmp_path):
    rader = [("Medelantalet anställda",), ("Kvinnor", "3", "2"), ("Män", "2", "2"), ("Totalt", "6", "4")]
    _, res = _kor(tmp_path, _bolag(rader))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert [(k["kontroll"], k.get("angivet"), k.get("beraknat")) for k in fel] == [("S5", 6, 5)], fel
    assert _s4_not2(res) == [], _s4_not2(res)


LONER = [("Medelantalet anställda",), ("Kvinnor", "3", "2"), ("Män", "2", "2"), ("Summa", "5", "4"), ("",),
         ("Löner, andra ersättningar och sociala kostnader",),
         ("Löner och andra ersättningar", "4 800 000", "4 600 000"),
         ("Sociala kostnader", "1 701 000", "1 649 000"),
         ("Summa", "6 501 000", "6 249 000")]


def test_antal_och_loner_kronbeloppen_provas_mot_personalkostnader(tmp_path):
    _, res = _kor(tmp_path, _bolag(LONER))
    s4 = _s4_not2(res)
    assert [k["status"] for k in s4] == ["stammer", "stammer"], s4
    assert all(k.get("angivet") in (6_501_000, 6_249_000) for k in s4), s4
    assert [k for k in res["kontroller"] if k["status"] == "avviker"] == []
    for c in _personalkostnader(res):
        assert c["status"] == "stammer", c


def test_antal_och_loner_fel_i_lonebeloppet_avviker(tmp_path):
    rader = [x if x[0] != "Löner och andra ersättningar" else (x[0], "4 900 000", x[2]) for x in LONER]
    rader[-1] = ("Summa", "6 601 000", "6 249 000")
    _, res = _kor(tmp_path, _bolag(rader))
    fel = [k for k in _s4_not2(res) if k["status"] == "avviker"]
    assert [(k["angivet"], abs(k["beraknat"])) for k in fel] == [(6_601_000, 6_501_000)], fel
    assert all(k.get("angivet") != 5 for k in _s4_not2(res))


# ---------- granskningsfynd på PR #104 ----------

# Lönerader utan ord om kronor ("lön", "sociala"): bara blockets slut skiljer dem från antal personer. Påhittade
# belopp som tillsammans är Personalkostnader i HAN-REN.
LONEN_UNDER_RUBRIKEN = [("Styrelse och verkställande direktör", "2 000 000", "1 950 000"),
                        ("Övriga anställda", "4 501 000", "4 299 000")]


def _fel_i_lonesumman(rader):
    """rader med lönesumman (den sista Summa-raden) 100 000 för hög i årets kolumn."""
    return rader[:-1] + [("Summa", "6 601 000", "6 249 000")]


def test_rubrik_med_bade_antal_och_loner_ar_inget_antalsblock(tmp_path):
    """Notrubriken nämner både medelantalet och lönerna: lönerna under den jämförs med Personalkostnader."""
    rubrik = "Not 2 Medelantalet anställda samt löner, andra ersättningar och sociala kostnader"
    rader = LONEN_UNDER_RUBRIKEN + [("Summa", "6 501 000", "6 249 000")]
    _, res = _kor(tmp_path, _bolag(rader, rubrik=rubrik))
    assert [k["status"] for k in _s4_not2(res)] == ["stammer", "stammer"], _s4_not2(res)
    _, res = _kor(tmp_path, _bolag(_fel_i_lonesumman(rader), rubrik=rubrik))
    fel = [k for k in _s4_not2(res) if k["status"] == "avviker"]
    assert [(k["angivet"], abs(k["beraknat"])) for k in fel] == [(6_601_000, 6_501_000)], fel


def test_rubrikrad_med_bade_antal_och_loner_ar_inget_antalsblock(tmp_path):
    """Samma rubrik som en rubrikrad efter antalsblocket: lönerna under den jämförs med Personalkostnader."""
    rader = [("Medelantalet anställda",), ("Kvinnor", "3", "2"), ("Män", "2", "2"), ("Summa", "5", "4"), ("",),
             ("Medelantalet anställda samt löner, andra ersättningar",)] + LONEN_UNDER_RUBRIKEN + [("Summa", "6 501 000", "6 249 000")]
    _, res = _kor(tmp_path, _bolag(rader))
    assert [k["status"] for k in _s4_not2(res)] == ["stammer", "stammer"], _s4_not2(res)
    _, res = _kor(tmp_path, _bolag(_fel_i_lonesumman(rader)))
    fel = [k for k in _s4_not2(res) if k["status"] == "avviker"]
    assert [(k["angivet"], abs(k["beraknat"])) for k in fel] == [(6_601_000, 6_501_000)], fel


def test_summarad_som_namnger_medelantalet_avslutar_blocket(tmp_path):
    """"Summa medelantal anställda" är blockets sista rad: lönerna efter den är kronor."""
    rader = [("Medelantalet anställda",), ("Kvinnor", "3", "2"), ("Män", "2", "2"),
             ("Summa medelantal anställda", "5", "4")] + LONEN_UNDER_RUBRIKEN \
        + [("Summa", "6 501 000", "6 249 000")]
    _, res = _kor(tmp_path, _bolag(rader))
    assert [k["status"] for k in _s4_not2(res)] == ["stammer", "stammer"], _s4_not2(res)
    _, res = _kor(tmp_path, _bolag(_fel_i_lonesumman(rader)))
    fel = [k for k in _s4_not2(res) if k["status"] == "avviker"]
    assert [(k["angivet"], abs(k["beraknat"])) for k in fel] == [(6_601_000, 6_501_000)], fel


def test_s8_varav_kvinnor_ar_en_del_som_forut(tmp_path):
    """S8 behandlar "varav kvinnor" som en del av posten, som före issue #96: en ny rad blir inte röd, och 0 som
    saknas i fjol blir inte grön (issue #7)."""
    from test_s8_saknas_i_fjol import HAN_FJOL, _kor as _kor_s8, _ny_rad, _s8
    for fg in ("50 000", "0"):
        res = _kor_s8(tmp_path, _ny_rad(namn="varav kvinnor", fg=fg), HAN_FJOL)
        assert [k["status"] for k in _s8(res, "varav kvinnor")] == ["kan_ej_kontrolleras"], fg


def test_rubrik_med_antal_och_kronor_startar_inget_antalsblock(tmp_path):
    """"Medelantalet anställda samt löner ..." är en not med kronor under rubriken: summan prövas mot RR."""
    rader = [("Styrelse och verkställande direktör", "4 800 000", "4 600 000"),
             ("Övriga anställda", "1 701 000", "1 649 000"), ("Summa", "6 501 000", "6 249 000")]
    rubrik = "Not 2 Medelantalet anställda samt löner, andra ersättningar och sociala kostnader"
    dok, res = _kor(tmp_path, _bolag(rader, rubrik=rubrik))
    assert [k["status"] for k in _s4_not2(res)] == ["stammer", "stammer"], _s4_not2(res)
    for c in _belopp(dok, res, "Summa"):
        assert c.get("orsaker", [])[:1] != [ANTAL_SKAL], c


def test_summarad_med_antal_avslutar_blocket(tmp_path):
    """En stark "Summa medelantal anställda" avslutar antalsblocket: lönerna efter den är kronor."""
    rader = [("Män", "3", "2"), ("Kvinnor", "2", "2"), ("Summa medelantal anställda", "5", "4"),
             ("Styrelse och verkställande direktör", "4 800 000", "4 600 000"),
             ("Övriga anställda", "1 701 000", "1 649 000"), ("Summa", "6 501 000", "6 249 000")]
    _, res = _kor(tmp_path, _bolag(rader))
    assert [k["status"] for k in _s4_not2(res)] == ["stammer", "stammer"], _s4_not2(res)


def test_varav_man_ar_fortfarande_en_del_for_s8():
    """_ar_del delas med S8 (jämförelsen med föregående år, issue #7): "varav män" är där fortfarande en del."""
    from sifferkontroll.kontroller.noter import _ar_del, _ar_kronedel
    assert _ar_del("varav män", "Personalkostnader")
    assert not _ar_kronedel("varav män", "Personalkostnader")


def test_antalsrad_utan_rubrik_foljd_av_loner_ar_inte_antal(tmp_path):
    """En antalsrad med belopp tar bara med sig en summarad direkt efter sig: raderna med kronor efter den prövas."""
    rader = [("Medelantalet anställda", "5", "4"), ("Styrelse och verkställande direktör", "4 800 000", "4 600 000"),
             ("Övriga anställda", "1 701 000", "1 649 000"), ("Summa", "6 501 000", "6 249 000")]
    _, res = _kor(tmp_path, _bolag(rader))
    assert [k["status"] for k in _s4_not2(res)] == ["stammer", "stammer"], _s4_not2(res)




def test_antalsrad_utan_rubrik_med_fel_summa_avviker(tmp_path):
    rader = [("Medelantalet anställda", "5", "4"), ("Styrelse och verkställande direktör", "4 800 000", "4 600 000"),
             ("Övriga anställda", "1 701 000", "1 649 000"), ("Summa", "6 601 000", "6 249 000")]
    _, res = _kor(tmp_path, _bolag(rader))
    assert [k["status"] for k in _s4_not2(res)] == ["avviker", "stammer"], _s4_not2(res)




def test_kvinnor_och_man_under_kronrubrik_ar_kronor(tmp_path):
    """"Kvinnor" och "Män" under en rubrik om löner är kronor: Summa prövas mot Personalkostnader."""
    rader = [("Kvinnor", "3 000 000", "2 900 000"), ("Män", "3 501 000", "3 349 000"),
             ("Summa", "6 501 000", "6 249 000")]
    dok, res = _kor(tmp_path, _bolag(rader, rubrik="Not 2 Löner och andra ersättningar"))
    assert [k["status"] for k in _s4_not2(res)] == ["stammer", "stammer"], _s4_not2(res)
    for c in _belopp(dok, res, "Kvinnor"):
        assert c.get("orsaker", [])[:1] != [ANTAL_SKAL], c


def test_kvinnor_och_man_under_neutral_underrubrik_ar_kronor(tmp_path):
    """En underrubrik utan kronor ("Övriga anställda") tar inte bort kronsammanhanget från notens rubrik."""
    for summa, status in (("6 501 000", "stammer"), ("6 601 000", "avviker")):
        rader = [("Övriga anställda",), ("Kvinnor", "3 000 000", "2 900 000"), ("Män", "3 501 000", "3 349 000"),
                 ("Summa", summa, "6 249 000")]
        _, res = _kor(tmp_path, _bolag(rader, rubrik="Not 2 Löner och andra ersättningar"))
        assert [k["status"] for k in _s4_not2(res)] == [status, "stammer"], _s4_not2(res)


def test_kvinnor_och_man_med_kronor_efter_antalsrad_ar_kronor(tmp_path):
    """En antalsrad i en lönenot gör inte de följande "Kvinnor"/"Män"-raderna med kronor till antal."""
    for summa, status in (("6 501 000", "stammer"), ("6 601 000", "avviker")):
        rader = [("Medelantal anställda", "5", "4"), ("Kvinnor", "3 000 000", "2 900 000"),
                 ("Män", "3 501 000", "3 349 000"), ("Summa", summa, "6 249 000")]
        _, res = _kor(tmp_path, _bolag(rader, rubrik="Not 2 Löner och andra ersättningar"))
        assert [k["status"] for k in _s4_not2(res)] == [status, "stammer"], _s4_not2(res)


def test_kvinnor_och_man_efter_antalsrad_under_kronrubrik_ar_antal(tmp_path):
    """Med ett mindre tal än antalsraden är "Kvinnor"/"Män" delar av antalet, också under en rubrik med kronor."""
    rader = [("Medelantal anställda", "5", "4"), ("Kvinnor", "3", "2"), ("Män", "2", "2"), ("Totalt", "5", "4")]
    _, res = _kor(tmp_path, _bolag(rader))
    assert _s4_not2(res) == [], _s4_not2(res)


def _tabell(enhet, rubrik, rader):
    """Minimal not-tabell [(text, summaord, år, fjol)] för _antalsrader."""
    return {"rubrik": rubrik, "enhet": enhet, "rader": [
        {"nr": n, "typ": "belopp", "text": text, "summaord": summaord,
         "celler": [{"kolumn": k, "text": str(v), "varde": v, "osaker": False} for k, v in enumerate(vardn)]}
        for n, (text, summaord, *vardn) in enumerate(rader, 1)]}


def test_kvinnor_och_man_i_mkr_efter_antalsrad_ar_kronor_om_de_inte_summerar_till_antalet():
    """I Mkr kan lönerna vara mindre än antalet anställda (2 300 Mkr, 5 000 personer): bara en summa som är antalet gör
    "Kvinnor"/"Män" till antal."""
    from sifferkontroll.kontroller.noter import _antalsrader
    lon = _tabell("mkr", "Not 2 Löner och andra ersättningar",
                  [("Medelantal anställda", None, 5000, 4800), ("Kvinnor", None, 1100, 1050), ("Män", None, 1200, 1150),
                   ("Summa", "stark", 2300, 2200)])
    assert {r["text"] for r in lon["rader"] if id(r) in _antalsrader(lon)} == {"Medelantal anställda"}
    antal = _tabell("mkr", "Not 2 Löner och andra ersättningar",
                    [("Medelantal anställda", None, 5000, 4800), ("Kvinnor", None, 2000, 1900), ("Män", None, 3000, 2900),
                     ("Totalt", "stark", 5000, 4800)])
    assert len(_antalsrader(antal)) == 4
