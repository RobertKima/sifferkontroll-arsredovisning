"""Fjolårets gemensamma not om andelar i koncernföretag, delad i två noter i år (pilotfynd 2026-12-18, #126, #127).

Fjolåret (Hogia): en not med först en specifikation per dotterföretag (organisationsnummer och säte som radetiketter,
antal andelar, kapitalandel, eget kapital, resultat och redovisat värde, inga år i kolumnrubrikerna) och sedan en
egen datumrubrik mitt i noten med rörelseraderna. I år (Capego): "Andelar i koncernföretag" med rörelseraderna och
"Specifikation andelar i koncernföretag" med bokfört värde per dotterföretag och organisationsnummer och säte i en
egen tabell.

- #126: rörelsetabellen efter den nya datumrubriken är en tabell utan notnummer. S8 och S11 ska se den som en del av
  noten; annars blir varje rad i årets not "finns inte i fjolårets not".
- #127: specifikationens första kolumn (antal andelar, kapitalandel) är inte fjolårets belopp. Den ska inte ge rader
  som "saknas i årets jämförelsekolumn".

Återskapat på det fiktiva testbolaget HOL-REN med påhittade belopp; inga verkliga årsredovisningar."""
import re

import pytest
from conftest import KORPUS

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HOL = KORPUS / "HOL-REN"

FJOL_NOT = """Not 4 Andelar i koncernföretag

Företag
Organisationsnummer                                                   Antal     Eget kapital              Redovisat
Säte                                                            Kap.andel %         Resultat                  värde

Exempel Fjorton Fastighet AB
559999-0015                                                           1 000       11 965 000              8 500 000
Göteborg                                                               100%        1 208 000

Exempel Fjorton Service AB
559999-0016                                                             500        5 610 000              5 000 000
Göteborg                                                               100%          512 000
                                                                                                         13 500 000
                                                                                                         2025-12-31              2024-12-31
Ingående anskaffningsvärden                                                                              12 500 000              12 500 000
Lämnade aktieägartillskott                                                                                1 000 000                       0
Utgående anskaffningsvärden                                                                              13 500 000              12 500 000

Redovisat värde                                                                                          13 500 000              12 500 000
"""

AR_NOT4 = """Not 4 Andelar i koncernföretag
                                                                                                         2026-12-31              2025-12-31
Ingående anskaffningsvärden                                                                              13 500 000              12 500 000
Försäljningar                                                                                                     0                       0
Lämnade aktieägartillskott                                                                                  500 000               1 000 000
Utgående ackumulerade anskaffningsvärden                                                                 14 000 000              13 500 000

Utgående redovisat värde                                                                                 14 000 000              13 500 000
"""

AR_SPEC = """
Not 8 Specifikation andelar i koncernföretag
                                                                                             Bokfört värde           Bokfört värde
                                        Kapitalandel     Rösträttsandel     Antal andelar       2026-12-31              2025-12-31
Exempel Fjorton Fastighet AB                    100%               100%             1 000        8 500 000               8 500 000
Exempel Fjorton Service AB                      100%               100%               500        5 500 000               5 000 000
                                                                                                14 000 000              13 500 000

                                         Org.nr          Säte
Exempel Fjorton Fastighet AB             559999-0015     Göteborg
Exempel Fjorton Service AB               559999-0016     Göteborg
"""


def _ersatt_not4(text, ny):
    ut, n = re.subn(r"Not 4 Andelar i koncernföretag\n.*?(?=\nNot 5 )", lambda _: ny, text, count=1, flags=re.S)
    assert n == 1
    return ut


def _filer():
    fjol = _ersatt_not4((HOL / "fg_arsredovisning_2025.txt").read_text(encoding="utf-8"), FJOL_NOT)
    ar = _ersatt_not4((HOL / "arsredovisning_2026.txt").read_text(encoding="utf-8"), AR_NOT4)
    assert ar.count("\nUnderskrifter\nGöteborg") == 1
    ar = ar.replace("\nUnderskrifter\nGöteborg", AR_SPEC + "\nUnderskrifter\nGöteborg")
    rad = next(r for r in ar.splitlines() if r.startswith("Andelar i koncernföretag") and "  4  " in r)
    return ar.replace(rad, rad.replace("  4  ", "4, 8")), fjol


@pytest.fixture(scope="module")
def res(tmp_path_factory):
    d = tmp_path_factory.mktemp("koncernnot")
    ar, fjol = _filer()
    (d / "ar.txt").write_text(ar, encoding="utf-8")
    (d / "fjol.txt").write_text(fjol, encoding="utf-8")
    return kontroller.kor(konvertera(las(d / "ar.txt")), fjolar=konvertera(las(d / "fjol.txt")))


def _k(res, kontroll, borjan):
    return [k for k in res["kontroller"] if k["kontroll"] == kontroll and k["text"].startswith(borjan)]


@pytest.mark.parametrize("rad", ["Ingående anskaffningsvärden", "Försäljningar", "Lämnade aktieägartillskott",
                                 "Utgående ackumulerade anskaffningsvärden", "Utgående redovisat värde"])
def test_rorelseraderna_paras_med_fjolarets_tabell_efter_datumrubriken(res, rad):
    s8 = _k(res, "S8", rad + ":")
    assert [k["status"] for k in s8] == ["stammer"], s8


def test_ingaende_varde_stams_mot_fjolarets_utgaende(res):
    s11 = _k(res, "S11", "Ingående anskaffningsvärden")
    assert [k["status"] for k in s11 if k.get("fjolar")] == ["stammer"], s11


def test_specifikationens_antal_och_kapitalandel_blir_inga_fjolarsbelopp(res):
    i_fjol = [k for k in res["kontroller"] if k["kontroll"] == "S8" and "i fjolårets not" in k["text"]]
    assert i_fjol == [], [k["text"] for k in i_fjol]


def test_specifikationsnoten_ar_fortfarande_en_rad_som_ny_not(res):
    """#128 är inte beslutad: specifikationsnoten paras inte med fjolårets not och ger en enda grå rad."""
    s8 = _k(res, "S8", "Not 8 Specifikation andelar i koncernföretag")
    assert [k["status"] for k in s8] == ["kan_ej_kontrolleras"]
    assert "noten finns inte i fjolårets årsredovisning" in s8[0]["orsak"]


def test_inga_avvikelser(res):
    assert [k for k in res["kontroller"] if k["status"] == "avviker"] == []


def _tabell(namn):
    return {"kolumner": [{"index": i, "namn": n} for i, n in enumerate(namn)], "rader": []}


def test_fortsattning_efter_sidbrytning_utan_rubriker_lases_efter_lage():
    """En not som fortsätter efter en sidbrytning har en tabell utan kolumnrubriker. Den är ingen specifikation och
    läses efter läge, som före 0.4.22 (en specifikation med oläsliga rubriker före årstabellen gör det inte); annars tappar raderna sin S8-kontroll utan grå rad."""
    from sifferkontroll.kontroller.jamforelse import _notens_kolumn
    med_ar = _tabell(["2026-12-31", "2025-12-31"])
    fortsattning = _tabell([None, None])
    specifikation = _tabell(["Antal", "Redovisat värde"])
    oläst_specifikation = _tabell([None, None, None])
    kol = _notens_kolumn([(None, oläst_specifikation), (None, med_ar), (None, fortsattning), (None, specifikation)],
                         2025, 1)
    assert kol(oläst_specifikation) is None
    assert kol(med_ar) == 1
    assert kol(fortsattning) == 1
    assert kol(specifikation) is None
