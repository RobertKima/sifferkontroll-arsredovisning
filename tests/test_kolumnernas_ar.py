"""Årtal per kolumn när en rubrik över två rader har lästs in i fel kolumn, och regressionsspärrens bedömning."""
import importlib.util
from pathlib import Path

from sifferkontroll.kontroller.gemensamt import kolumn_for_ar, kolumnernas_ar


def _tabell(namn, belopp_per_rad=2):
    celler = [{"kolumn": i, "varde": 1, "osaker": False} for i in range(belopp_per_rad)]
    return {"kolumner": [{"index": i, "namn": n} for i, n in enumerate(namn)],
            "rader": [{"typ": "belopp", "text": "Nettoomsättning", "celler": celler}]}


def test_rubrik_over_tva_rader_ger_ratt_ar_i_bada_kolumnerna():
    """Pilotens format: "2025-01-01 / -2025-12-31" och "2024-01-01 / -2024-12-31" läses som de här två fälten."""
    t = _tabell(["2025-01-01 Tkr", "2024-01-01 -2025-12-31 -2024-12-31"])
    assert kolumnernas_ar(t) == {0: 2025, 1: 2024}
    assert kolumn_for_ar(t, 2025, 0) == 0
    assert kolumn_for_ar(t, 2024, 1) == 1


def test_brutet_rakenskapsar_med_startdatum_i_en_kolumn_byter_inte_kolumnernas_ar():
    """Rubrik över två rader i en rapport med räkenskapsår 2024-07-01–2025-06-30: startdatumet i första kolumnen är
    inte årets slutår, så den hopklistrade kolumnen får inte det andra slutåret (då hamnar kolumnerna i fel ordning)."""
    for glued in ("2023-07-01 -2025-06-30 -2024-06-30", "2024-07-01 -2025-06-30 2023-07-01 -2024-06-30"):
        t = _tabell(["2024-07-01 Tkr", glued])
        assert kolumnernas_ar(t) == {0: None, 1: None}, glued
        # Inget år knyts till en kolumn: jämförelseåret 2024 får aldrig årets kolumn (startåret 2024 i kolumn 0)
        assert kolumn_for_ar(t, 2024, 1) != 0, glued


def test_vanliga_rubriker_ar_oforandrade():
    assert kolumnernas_ar(_tabell(["2025-12-31", "2024-12-31"])) == {0: 2025, 1: 2024}
    assert kolumnernas_ar(_tabell([None, None])) == {0: None, 1: None}


def test_tva_oklara_kolumner_gissas_inte():
    t = _tabell(["2025-12-31 2024-12-31", "2025-12-31 2024-12-31"])
    assert kolumnernas_ar(t) == {0: None, 1: None}


def test_hopklistrade_kolumner_knyts_aldrig_till_ett_ar():
    """Ett belopp per rad under en rubrik med två år: kolumnerna gick inte att skilja åt (issue #77)."""
    t = _tabell(["2024-12-312023-12-31"], belopp_per_rad=1)
    assert kolumn_for_ar(t, 2024, 0) is None


def _regress():
    spec = importlib.util.spec_from_file_location("regress", Path(__file__).parent.parent / "verktyg" / "regress.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_regressionssparrens_bedomning():
    r = _regress()
    f = {"belopp_totalt": 100, "belopp_avprickade": 80, "belopp_avviker": 1, "avvikelser": 1}
    assert r.bedom(f, dict(f))[0] == "lika"
    assert r.bedom(f, dict(f, belopp_avprickade=90))[0] == "bättre"
    assert r.bedom(f, dict(f, belopp_avprickade=79))[0] == "sämre"
    assert r.bedom(f, dict(f, avvikelser=0, belopp_avviker=0))[0] == "sämre"  # en avvikelse som försvinner granskas
    assert r.bedom(f, dict(f, belopp_totalt=0, belopp_avprickade=0))[0] == "sämre"
    assert r.bedom(f, "ingen sammanfattning")[0] == "sämre"
    assert r.bedom(None, dict(f))[0] == "ny"
