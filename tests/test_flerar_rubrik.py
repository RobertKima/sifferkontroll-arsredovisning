"""Flerårsöversiktens rubrik i de former den brukar ha (issue #52).

Lisa rapporterade att flerårsöversikten saknades helt i rapporten. Hennes fil finns inte i repot; hypotesen var att
rubriken står på samma rad som årskolumnerna, som i issue #38. Testerna prövar rubriken på samma rad och på egen
rad, med och utan enhet, och med brutet räkenskapsår ("2025/26"). Alla bolag och belopp är påhittade (testkorpusen).
"""
import pytest
from conftest import text

AR = "arsredovisning_2026.txt"


def _rad(etikett, falt):
    rad = etikett
    for slut, t in sorted(falt.items()):
        rad = rad.ljust(max(slut - len(t), len(rad) + 2)) + t
    return rad


def _med_rubrik(bolag, rubrik, egen_rad=False):
    """Bolagets flerårsöversikt med rubriken `rubrik`. På samma rad som årskolumnerna ("Flerårsöversikt (tkr)
    2026   2025 ..."), eller på egen rad före huvudet med enheten ("Belopp i tkr   2026   2025 ...")."""
    t = text(bolag, AR)
    rader = t.splitlines()
    i = rader.index("Flerårsöversikt")
    huvud = rader[i + 1]
    assert huvud.startswith("Belopp i "), huvud
    from sifferkontroll.konvertering.rader import tolka_rad

    falt = tolka_rad(1, 1, huvud).falt
    ar = {f.slut: f.text for f in falt[1:]}
    nya = [rubrik, huvud] if egen_rad else [_rad(rubrik, ar)]
    return "\n".join(rader[:i] + nya + rader[i + 2:]) + "\n"


def _s6(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S6"]


def _avsnitt(dok):
    return [a for a in dok["avsnitt"] if a["typ"] == "flerarsoversikt"]


SAMMA_RAD = [
    ("HAN-REN", "Flerårsöversikt (tkr)"),
    ("HAN-REN", "Flerårsöversikt tkr"),
    ("HAN-REN", "Flerårsöversikt, tkr"),
    ("HAN-REN", "Flerårsöversikt (belopp i tkr)"),
    ("HAN-REN", "Flerårsöversikt, belopp i tkr"),
    ("HAN-REN", "Flerårsöversikt (tusentals kronor)"),
    ("HAN-REN", "FLERÅRSÖVERSIKT (TKR)"),
    ("HAN-REN", "Flerårsöversikt (KSEK)"),
    ("HAN-REN", "Flerårsjämförelse (tkr)"),
    ("HAN-REN", "Femårsöversikt (tkr)"),
    ("HAN-REN", "Nyckeltal (tkr)"),
    ("HAN-REN", "Ekonomisk översikt (tkr)"),
    ("HAN-REN", "Flerårs översikt (tkr)"),  # ordet delat i pdf:ens textlager
    ("HOL-REN", "Flerårsöversikt"),  # årsredovisningen och översikten i kr: ingen enhet behövs
    ("HOL-REN", "Flerårsjämförelse"),
    ("HOL-REN", "Ekonomisk översikt"),
    ("HOL-REN", "Flerårsöversikt (kr)"),
    ("FAS-REN", "Flerårsöversikt"),  # brutet räkenskapsår: 2025/26 läses som period, inte som belopp
    ("FAS-REN", "Flerårsöversikt (kr)"),
    ("FAS-REN", "Flerårsjämförelse"),
    ("KON-REN", "Flerårsöversikt (tkr)"),
    ("KON-REN", "Flerårsöversikt"),  # årsredovisningen i tkr
]

EGEN_RAD = [
    ("HAN-REN", "Flerårsjämförelse"),
    ("HAN-REN", "Ekonomisk översikt"),
    ("HAN-REN", "Flerårsöversikt (tkr)"),
    ("HAN-REN", "Flerårs översikt"),
    ("FAS-REN", "Flerårsjämförelse"),
]


@pytest.mark.parametrize("bolag,rubrik", SAMMA_RAD)
def test_rubrik_pa_samma_rad_som_aren(bolag, rubrik, kor):
    _, bas = kor(text(bolag, AR), namn="bas.txt")
    dok, res = kor(_med_rubrik(bolag, rubrik))
    assert len(_avsnitt(dok)) == 1, [a["typ"] for a in dok["avsnitt"]]
    (a,) = _avsnitt(dok)
    assert len(a["tabeller"]) == 1 and len(a["tabeller"][0]["kolumner"]) == 4
    assert len(_s6(res)) == len(_s6(bas)) and all(k["status"] == "stammer" for k in _s6(res)), _s6(res)
    assert res["sammanfattning"]["belopp_avprickade"] == bas["sammanfattning"]["belopp_avprickade"]
    assert [k for k in res["kontroller"] if k["status"] != "stammer"] == []


@pytest.mark.parametrize("bolag,rubrik", EGEN_RAD)
def test_rubrik_pa_egen_rad(bolag, rubrik, kor):
    _, bas = kor(text(bolag, AR), namn="bas.txt")
    dok, res = kor(_med_rubrik(bolag, rubrik, egen_rad=True))
    assert len(_avsnitt(dok)) == 1, [a["typ"] for a in dok["avsnitt"]]
    assert len(_s6(res)) == len(_s6(bas)) and all(k["status"] == "stammer" for k in _s6(res))
    assert res["sammanfattning"]["belopp_avprickade"] == bas["sammanfattning"]["belopp_avprickade"]


def test_ekonomisk_oversikt_med_text_fore_tabellen(kor):
    """Översiktens rubrik följd av en mening före tabellen: tabellen hör ändå till flerårsöversikten."""
    t = _med_rubrik("HAN-REN", "Ekonomisk översikt", egen_rad=True)
    t = t.replace("Ekonomisk översikt\n", "Ekonomisk översikt\nUtvecklingen de senaste fyra åren framgår av "
                  "följande sammanställning.\n", 1)
    dok, res = kor(t)
    (a,) = _avsnitt(dok)
    assert len(a["tabeller"]) == 1
    assert len(_s6(res)) == 6 and all(k["status"] == "stammer" for k in _s6(res))
