"""Resultaträkningar i fastighetsbolag: Driftnetto är en delsumma och sista raden heter Årets vinst eller Årets
förlust. Förut kändes ingen av dem igen som summa, så hyresintäkter, bokslutsdispositioner och skatt blev
okontrollerade (mätt på verkliga filer). Påhittade belopp."""
import pytest

from sifferkontroll.konvertering.motor import summaord
from sifferkontroll.kontroller.summor import kontrollera_tabell


@pytest.mark.parametrize("namn", ["Driftnetto", "Förvaltningsresultat", "Årets vinst", "Årets förlust",
                                  "Periodens förlust", "Årets resultat"])
def test_svaga_summanamn(namn):
    assert summaord(namn) == "svag"


@pytest.mark.parametrize("namn", ["Årets vinst enligt balansräkningen", "Driftnetto per kvadratmeter"])
def test_inte_summanamn(namn):
    assert summaord(namn) is None


RADER = [("Hyresintäkter", 8000, 7600), ("Fastighetskostnader", -3000, -2900), ("Driftnetto", 5000, 4700),
         ("Avskrivningar", -1000, -1000), ("Rörelseresultat", 4000, 3700),
         ("Räntekostnader och liknande resultatposter", -1500, -1400),
         ("Resultat efter finansiella poster", 2500, 2300), ("Bokslutsdispositioner", -500, -300),
         ("Skatt på årets resultat", -412, -412), ("Årets vinst", 1588, 1588)]


def _resultatrakning(andra=None):
    rader = []
    for nr, (text, a, b) in enumerate(RADER, 1):
        a = (andra or {}).get(text, a)
        rader.append({"nr": nr, "sida": 1, "radnr": nr, "typ": "belopp", "text": text, "not": None,
                      "summaord": summaord(text),
                      "celler": [{"kolumn": 0, "text": str(a), "varde": a, "osaker": False},
                                 {"kolumn": 1, "text": str(b), "varde": b, "osaker": False}]})
    tabell = {"id": "t1", "rubrik": None, "not": None, "enhet": "kr", "notkolumn": False,
              "kolumner": [{"index": 0, "namn": "2026"}, {"index": 1, "namn": "2025"}], "rader": rader}
    avsnitt = {"id": "a1", "typ": "resultatrakning", "rubrik": "Resultaträkning", "sidor": [1]}
    return {(k["text"], k["kolumn"]): k for k in kontrollera_tabell(avsnitt, tabell)}


def test_driftnetto_och_arets_vinst_stams_av():
    k = _resultatrakning()
    assert k[("Driftnetto", 0)]["status"] == k[("Driftnetto", 1)]["status"] == "stammer"
    assert k[("Årets vinst", 0)]["status"] == k[("Årets vinst", 1)]["status"] == "stammer"
    assert len(k[("Årets vinst", 0)]["rader"]) == 3


def test_fel_i_hyresintakter_och_skatt_avviker():
    assert _resultatrakning({"Hyresintäkter": 8100})[("Driftnetto", 0)]["status"] == "avviker"
    assert _resultatrakning({"Skatt på årets resultat": -512})[("Årets vinst", 0)]["status"] == "avviker"
