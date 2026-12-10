"""Eget kapital-tabellen: kolumnrubriker på flera rader förs samman efter lägena, och kolumnen Årets resultat på
ingångs- och utgångsraden stäms av mot resultaträkningen (issue #63).

Påhittade tabeller och det fiktiva testbolaget HAN-REN. Inga verkliga årsredovisningar används, och pilotfilens
layout är inte känd: varianterna här täcker de layouter som går att tänka ut (höger-, vänster- och centrerade
rubriker, två och tre rader, avstavning, kolumner med text på bara en rad, rubriker förskjutna mot beloppen).
"""
import itertools

import pytest
from test_eget_kapital_datum import ETT_AR, ISSUE_HUVUD, _ek
from test_kolumnrubriker import (EN_RAD, HAN, HAN_EK, TVA_RADER, VANTAT, _byt, _per_kolumn, _sex_kolumner, _status,
                                 _tabeller)
from varianter import plantera

from sifferkontroll import rapport


def _falt(rad, start, text_):
    """Lägg text_ med början i läget start; raden fylls ut med mellanslag."""
    assert start >= len(rad) + 2 or (not rad.strip() and start >= len(rad)), (rad, start, text_)
    return rad.ljust(start) + text_


def _huvud(kolumner, hoger, bredd, just, lodratt="topp", etikett="Belopp i tkr"):
    """Rubrikraderna. kolumner: per kolumn en lista med rubrikdelar uppifrån och ned. hoger: kolumnens högerkant.
    just: "h", "v" eller "c" (höger, vänster, centrerat), en bokstav per rad eller en för alla. lodratt: "topp"
    (delarna börjar på första raden) eller "botten" (delarna slutar på sista raden)."""
    n = max(len(k) for k in kolumner)
    rader = []
    for ri in range(n):
        j = just[min(ri, len(just) - 1)]
        rad = etikett if ri == 0 else ""
        for delar, h in zip(kolumner, hoger):
            i = ri if lodratt == "topp" else ri - (n - len(delar))
            if not 0 <= i < len(delar):
                continue
            t = delar[i]
            start = {"h": h - len(t), "v": h - bredd, "c": h - (bredd + len(t)) // 2}[j]
            rad = _falt(rad, start, t)
        rader.append(rad)
    return rader


def _tabell(huvud, hoger, rader):
    ut = ["Förändringar i eget kapital"] + huvud
    for etikett, belopp in rader:
        rad = etikett
        for h, b in zip(hoger, belopp):
            if b:
                rad = _falt(rad, h - len(b), b)
        ut.append(rad)
    return "\n".join(ut) + "\n"


# --- Del 1: fem kolumner, Aktiekapital / Reservfond / Balanserat resultat / Årets resultat / Totalt ---

FEM = ["Aktiekapital", "Reservfond", "Balanserat resultat", "Årets resultat", "Totalt"]
# Påhittat bolag i tkr. Raderna summerar vågrätt och lodrätt.
FEM_RADER = [("Belopp vid årets ingång", ["500", "100", "2 400", "800", "3 800"]),
             ("Utdelning", ["", "", "-300", "", "-300"]),
             ("Balanseras i ny räkning", ["", "", "800", "-800", ""]),
             ("Avsättning till reservfond", ["", "20", "-20", "", ""]),
             ("Årets resultat", ["", "", "", "650", "650"]),
             ("Belopp vid årets utgång", ["500", "120", "2 880", "650", "4 150"])]
FEM_VANTAT = {"Belopp vid årets ingång": dict(zip(FEM, [500, 100, 2_400, 800, 3_800])),
              "Utdelning": {"Balanserat resultat": -300, "Totalt": -300},
              "Balanseras i ny räkning": {"Balanserat resultat": 800, "Årets resultat": -800},
              "Avsättning till reservfond": {"Reservfond": 20, "Balanserat resultat": -20},
              "Årets resultat": {"Årets resultat": 650, "Totalt": 650},
              "Belopp vid årets utgång": dict(zip(FEM, [500, 120, 2_880, 650, 4_150]))}

# Rubrikerna med avstavning i en, flera eller alla rubriker, på två och tre rader. Totalt har text på en rad.
RUBRIKER = {
    "en avstavad": [["Aktie-", "kapital"], ["Reservfond"], ["Balanserat", "resultat"], ["Årets", "resultat"],
                    ["Totalt"]],
    "flera avstavade": [["Aktie-", "kapital"], ["Reserv-", "fond"], ["Balanserat", "resultat"], ["Årets", "resultat"],
                        ["Totalt"]],
    "alla avstavade": [["Aktie-", "kapital"], ["Reserv-", "fond"], ["Balan-", "serat", "resultat"],
                       ["Årets", "resultat"], ["To-", "talt"]],
    "tre rader": [["Aktie-", "kapi-", "tal"], ["Reserv-", "fond"], ["Balan-", "serat", "resultat"],
                  ["Årets", "resultat"], ["Totalt"]],
}
HOGER = [60, 78, 96, 114, 132]  # beloppens högerkanter
JUSTERING = ["h", "v", "c", "cv", "vh", "hv", "cvh"]  # en bokstav per rad: centrerad första rad, vänster andra ...


def _fem(rubriker, just, lodratt, forskjutning, hoger=HOGER, bredd=14):
    huvud = _huvud(rubriker, [h + forskjutning for h in hoger], bredd, just, lodratt)
    return _tabell(huvud, hoger, FEM_RADER)


def _fem_varianter():
    for (namn, rubriker), just, lodratt, forskjutning in itertools.product(
            RUBRIKER.items(), JUSTERING, ("topp", "botten"), (0, 6, -3)):
        if len(just) > max(len(k) for k in rubriker):
            continue  # fler justeringar än rader
        yield pytest.param(rubriker, just, lodratt, forskjutning, id=f"{namn}-{just}-{lodratt}-{forskjutning:+d}")


@pytest.mark.parametrize("rubriker,just,lodratt,forskjutning", list(_fem_varianter()))
def test_fem_kolumner_rubriker_pa_flera_rader(kor, rubriker, just, lodratt, forskjutning):
    dok, res = kor(_fem(rubriker, just, lodratt, forskjutning))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == FEM
    per = _per_kolumn(t)
    assert {r: {k: v for k, (v, _) in c.items()} for r, c in per.items()} == FEM_VANTAT
    assert not any(o for c in per.values() for _, o in c.values())
    vagratt = [k for k in res["kontroller"] if "Totalt = summan" in k["text"]]
    assert len(vagratt) == len(FEM_RADER) and {k["status"] for k in vagratt} == {"stammer"}


def test_fem_kolumner_ger_samma_tabell_som_rubriker_pa_en_rad(kor):
    hoger = [60, 85, 110, 135, 160]
    en, _ = kor(_tabell(_huvud([[n] for n in FEM], hoger, 20, "h"), hoger, FEM_RADER), namn="en.txt")
    tre, _ = kor(_fem(RUBRIKER["tre rader"], "cvh", "botten", 6, hoger=hoger), namn="tre.txt")
    (t_en,), (t_tre,) = _tabeller(en, "eget_kapital"), _tabeller(tre, "eget_kapital")
    assert [k["namn"] for k in t_tre["kolumner"]] == [k["namn"] for k in t_en["kolumner"]] == FEM
    assert _per_kolumn(t_tre) == _per_kolumn(t_en)


def test_grupprubrik_over_flera_kolumner_hor_inte_till_nagon_kolumn(kor):
    """"Bundet eget kapital" över Aktiekapital och Reservfond, "Fritt eget kapital" över de två följande."""
    huvud = _huvud([[n] for n in ("Aktie-", "Reserv-", "Balanserat", "Årets", "Totalt")], HOGER, 14, "h")
    under = _huvud([["kapital"], ["fond"], ["resultat"], ["resultat"], [""]], HOGER, 14, "h", etikett="")
    grupp = _falt(_falt("", 56, "Bundet eget kapital"), 93, "Fritt eget kapital")
    dok, _ = kor(_tabell([grupp, huvud[0], under[0].rstrip()], HOGER, FEM_RADER))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == FEM


def test_rubrik_under_tva_kolumner_ger_inga_namn(kor):
    """Ett fält på andra raden som når in under två rubriker kan inte föras till någon av dem: hellre inga namn
    (kan inte kontrolleras) än fel namn."""
    rad1 = _falt(_falt(_falt(_falt(_falt("Belopp i tkr", 50, "Aktie-"), 68, "Reserv-"), 84, "Balanserat"),
                       103, "Årets"), 126, "Totalt")
    rad2 = _falt(_falt("", 51, "kapital"), 73, "fond resultat")  # når in under Reserv- och Balanserat
    dok, res = kor(_tabell([rad1, rad2], HOGER, FEM_RADER))
    (t,) = _tabeller(dok, "eget_kapital")
    assert not any(k["namn"] for k in t["kolumner"]), t["kolumner"]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


# --- Layouterna från #22 och #40 går fortfarande genom den nya sammanfogningen ---

def test_layouten_fran_22(kor):
    dok, _ = kor(_sex_kolumner(TVA_RADER))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == EN_RAD
    assert {r: {k: v for k, (v, _) in c.items()} for r, c in _per_kolumn(t).items()} == VANTAT


def test_layouten_fran_40(kor):
    dok, res = kor(_ek(ETT_AR))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == ["Aktiekapital", "Fritt eget kapital", "Totalt eget kapital"]
    assert [k for k in res["kontroller"] if k["status"] != "stammer"] == []


def test_layouten_fran_40_med_rubrikerna_vansterstallda(kor):
    huvud = ISSUE_HUVUD.splitlines()
    vanster = (_falt(_falt(_falt("", 34, "Aktie-"), 46, "Fritt eget"), 61, "Totalt eget") + "\n"
               + _falt(_falt(_falt("", 34, "kapital"), 46, "kapital"), 61, "kapital") + "\n")
    assert len(huvud) == 2
    dok, res = kor(_ek(ETT_AR, huvud=vanster))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == ["Aktiekapital", "Fritt eget kapital", "Totalt eget kapital"]
    assert [k for k in res["kontroller"] if k["status"] != "stammer"] == []


# --- Del 2: "Totalt" ska heta Totalt ---
#
# Före #63 slogs rubrikraderna ihop bara när varje ord på andra raden stod under exakt ett ord på första raden.
# Stod "resultat" (under "Årets") så att det också nuddade "Totalt", gav sammanfogningen upp, och reservvägen lade
# varje ord på den beloppskolumn vars högerkant låg närmast. Står rubrikerna till höger om beloppen hamnade då
# "resultat" i kolumnen Totalt: "Totalt resultat", och "Balanserat" utan "resultat". Layouten nedan är den som
# återskapade felet; om det var pilotfilens layout är inte bekräftat.

TOTALT_HUVUD = ("Belopp i kr                                                  Aktie-   Balanserat    Årets     Totalt\n"
                "                                                          kapital    resultat   resultat\n")
TOTALT_HOGER = [60, 71, 82, 93]
HAN_RADER = [("Belopp vid årets ingång", ["100 000", "5 197 104", "468 370", "5 765 474"]),
             ("Utdelning", ["", "-400 000", "", "-400 000"]),
             ("Balanseras i ny räkning", ["", "468 370", "-468 370", ""]),
             ("Årets resultat", ["", "", "520 774", "520 774"]),
             ("Belopp vid årets utgång", ["100 000", "5 265 474", "520 774", "5 886 248"])]


def _han_totalt(huvud=TOTALT_HUVUD):
    tabell = _tabell(huvud.rstrip("\n").splitlines(), TOTALT_HOGER, HAN_RADER)
    return _byt(HAN, HAN_EK, tabell.split("\n", 1)[1])


def test_totalt_blir_inte_totalt_resultat(kor):
    _, ren = kor(HAN)
    dok, res = kor(_han_totalt(), namn="b.txt")
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == ["Aktiekapital", "Balanserat resultat", "Årets resultat", "Totalt"]
    assert _status(res) == _status(ren)


def test_totalt_i_rapporten(kor):
    dok, res = kor(_han_totalt())
    (t,) = _tabeller(dok, "eget_kapital")
    assert t["kolumner"][-1]["namn"] == "Totalt"
    assert not any("Totalt resultat" == (k["kolumnnamn"] or "") for k in res["kontroller"])
    assert {k["kolumnnamn"] for k in res["kontroller"] if "Totalt = summan" in k["text"]} == {"Totalt"}


FYRA = [["Aktie-", "kapital"], ["Balanserat", "resultat"], ["Årets", "resultat"], ["Totalt"]]


def _fyra(bredd, forskjutning, just):
    hoger = [60 + bredd * i for i in range(4)]
    huvud = _huvud(FYRA, [h + forskjutning for h in hoger], 12, just, etikett="Belopp i kr")
    return _tabell(huvud, hoger, HAN_RADER)


def _rutnat():
    """Rutnätet som hittade felet: kolumnbredd, rubrikernas förskjutning mot beloppen och justering per rad. Bara
    layouter där rubrikerna får plats med två mellanslag emellan."""
    for bredd, forskjutning, just in itertools.product((10, 11, 12, 13, 14, 16), range(-12, 13, 2),
                                                       ("h", "v", "c", "hv", "vh", "hc", "ch", "cv", "vc")):
        try:
            _fyra(bredd, forskjutning, just)
        except AssertionError:
            continue
        yield pytest.param(bredd, forskjutning, just, id=f"{bredd}-{forskjutning:+d}-{just}")


@pytest.mark.parametrize("bredd,forskjutning,just", list(_rutnat()))
def test_fyra_kolumner_ger_alltid_ratt_namn(kor, bredd, forskjutning, just):
    dok, _ = kor(_fyra(bredd, forskjutning, just))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == ["Aktiekapital", "Balanserat resultat", "Årets resultat", "Totalt"]


# --- Del 3: kolumnen Årets resultat på ingångs- och utgångsraden mot resultaträkningen ---

def _s3_cell(res, radtext, kolumnnamn):
    return {k.get("jamfort_med"): k["status"] for k in res["kontroller"] if k["kontroll"] == "S3"
            and k["avsnittstyp"] == "eget_kapital" and k["text"] == radtext and k["kolumnnamn"] == kolumnnamn}


def test_arets_resultat_vid_ingang_och_utgang_mot_bada_rakningarna(kor):
    _, res = kor(HAN)
    for rad in ("Belopp vid årets ingång", "Belopp vid årets utgång"):
        assert _s3_cell(res, rad, "Årets resultat") == {"balansräkningen": "stammer",
                                                         "resultaträkningen": "stammer"}, rad
    # Raden Årets resultat prövades redan mot resultaträkningen, i kolumnerna Årets resultat och Totalt.
    assert _s3_cell(res, "Årets resultat", "Årets resultat") == {"resultaträkningen": "stammer"}
    assert _s3_cell(res, "Årets resultat", "Totalt") == {"resultaträkningen": "stammer"}
    # Andra kolumner jämförs inte med resultaträkningen.
    assert "resultaträkningen" not in _s3_cell(res, "Belopp vid årets ingång", "Balanserat resultat")


def test_rapporten_namner_resultatrakningen_pa_ingangsraden(kor):
    dok, res = kor(HAN)
    (t,) = _tabeller(dok, "eget_kapital")
    rad = next(r for r in t["rader"] if r["text"] == "Belopp vid årets ingång")
    ki = next(k["index"] for k in t["kolumner"] if k["namn"] == "Årets resultat")
    b = next(b for b in res["belopp"] if (b["tabell"], b["rad"], b["kolumn"]) == (t["id"], rad["nr"], ki))
    text_ = rapport._kontrolltext(b, [res["kontroller"][i] for i in b["kontroller"]], (t["id"], rad["nr"], ki))
    assert text_.startswith("Stämmer")
    assert "Årets resultat i balansräkningen" in text_ and "Årets resultat i resultaträkningen" in text_, text_


def _rr_forekomst(t):
    rader = t.splitlines()
    rr = next(i for i, r in enumerate(rader) if r.strip() == "Resultaträkning" and i > 20)
    ar_rad = next(i for i in range(rr, len(rader)) if rader[i].startswith("Årets resultat"))
    return sum(1 for r in rader[:ar_rad + 1] if r.strip().startswith("Årets resultat"))


@pytest.mark.parametrize("kolumn,rad", [(0, "Belopp vid årets utgång"), (1, "Belopp vid årets ingång")])
def test_fel_i_resultatrakningen_larmar_pa_raden_i_eget_kapital(kor, kolumn, rad):
    t, _ = plantera(HAN, "Årets resultat", kolumn, 10, _rr_forekomst(HAN))
    _, res = kor(t)
    assert _s3_cell(res, rad, "Årets resultat") == {"balansräkningen": "stammer", "resultaträkningen": "avviker"}


def test_daterade_rader_med_kolumnen_arets_resultat(kor):
    """Daterade rader (#40) i en tabell med kolumnen Årets resultat jämförs med resultaträkningen för det år
    datumet avser."""
    huvud = ("                                  Aktie-   Balanserat      Årets          Totalt\n"
             "                                 kapital     resultat   resultat\n")
    rader = [("Eget kapital 2025-12-31", ["100 000", "5 197 104", "468 370", "5 765 474"])] + HAN_RADER[1:4] + \
            [("Eget kapital 2026-12-31", ["100 000", "5 265 474", "520 774", "5 886 248"])]
    lagen = [40, 53, 64, 80]
    tabell = "".join(_tabell([], lagen, rader).split("\n", 1)[1])
    _, res = kor(_byt(HAN, "Förändringar i eget kapital\n" + HAN_EK, "Förändringar i eget kapital\n" + huvud + tabell))
    for rad in ("Eget kapital 2025-12-31", "Eget kapital 2026-12-31"):
        assert _s3_cell(res, rad, "Årets resultat") == {"balansräkningen": "stammer",
                                                         "resultaträkningen": "stammer"}, rad
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]

