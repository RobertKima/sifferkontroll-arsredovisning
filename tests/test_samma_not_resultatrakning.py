"""Issue #27: samma notnummer på flera rader i resultaträkningen, återskapat på det fiktiva testbolaget HAN-REN.
Inga verkliga årsredovisningar används.

Samma tecken (två kostnadsrader): noten prövas mot radernas summa, som i balansräkningen (issue #24), och
kommentaren namnger raderna. Olika tecken (en intäkt och en kostnad): noten kan inte kontrolleras, och ingen rad får
ett eget larm. En not som verkligen inte stämmer ska avvika, en gång."""
from conftest import text

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BREDD = 113  # högerkanten för årets kolumn i HAN-REN:s noter
KOSTN1 = "Handelsvaror"
KOSTN2 = "Övriga externa kostnader"
INTAKT = "Övriga ränteintäkter och liknande resultatposter"
RANTA = "Räntekostnader och liknande resultatposter"


def _rad(namn, i_ar, i_fjol):
    return namn + " " * (BREDD - len(namn) - len(i_ar)) + i_ar + " " * (24 - len(i_fjol)) + i_fjol


def _bolag(rr_rader, not_rader, rubrik="Not 7 Specifikation"):
    """HAN-REN där raderna rr_rader (namn i resultaträkningen) hänvisar till not 7, som har not_rader [(namn, år, fjol)]."""
    t = HAN.splitlines()
    notkol = next(r for r in t if r.startswith("Personalkostnader ")).index(" 2 ") + 1  # notkolumnen i resultaträkningen
    for namn in rr_rader:
        i = next(n for n, r in enumerate(t) if r.startswith(namn + " "))
        t[i] = t[i][:notkol] + "7" + t[i][notkol + 1:]
    nr4 = next(n for n, r in enumerate(t) if r.startswith("Not 4 "))
    j = next(n for n, r in enumerate(t) if r.startswith("Bolaget har inga eventualförpliktelser"))
    t[j + 1:j + 1] = ["", rubrik, t[nr4 + 1]] + [_rad(*x) for x in not_rader]
    return "\n".join(t) + "\n"


def _kor(tmp_path, t):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    return kontroller.kor(konvertera(las(p)))


def _s4_not7(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith("Not 7")]


def _avviker(res):
    return [(k["text"], k.get("angivet"), k.get("beraknat")) for k in res["kontroller"] if k["status"] == "avviker"]


def _kostnader(summa_ar="14 800 000", summa_fjol="13 731 000"):
    return _bolag([KOSTN1, KOSTN2], [("Summa", summa_ar, summa_fjol)])


def test_samma_tecken_provas_mot_summan(tmp_path):
    res = _kor(tmp_path, _kostnader())
    assert _avviker(res) == []
    s4 = _s4_not7(res)
    assert [k["status"] for k in s4] == ["stammer", "stammer"], s4  # en per år, inte en per rad
    for k in s4:
        assert KOSTN1 in k["anmarkning"] and KOSTN2 in k["anmarkning"], k["anmarkning"]


def test_samma_tecken_not_som_inte_stammer_avviker_en_gang(tmp_path):
    res = _kor(tmp_path, _kostnader(summa_ar="15 000 000"))
    fel = [k for k in _s4_not7(res) if k["status"] == "avviker"]
    assert len(fel) == 1, fel  # ett larm mot summan, inte ett per rad
    assert (fel[0]["angivet"], abs(fel[0]["beraknat"])) == (15_000_000, 14_800_000)  # kostnaderna är negativa i RR


def test_samma_tecken_not_lika_med_en_rad_men_inte_summan_avviker_inte_per_rad(tmp_path):
    res = _kor(tmp_path, _kostnader(summa_ar="12 536 000"))
    s4 = [k for k in _s4_not7(res) if "2026" in (k["kolumnnamn"] or "")]
    assert len(s4) == 1, s4
    assert s4[0]["status"] != "stammer"


def test_rapporten_namnger_raderna_i_resultatrakningen(tmp_path):
    from sifferkontroll.rapport import _beskriv

    s = _beskriv(_s4_not7(_kor(tmp_path, _kostnader()))[0])
    assert KOSTN1 in s and KOSTN2 in s, s


def test_intakt_och_kostnad_kan_inte_kontrolleras(tmp_path):
    # Räntenettot -88 000 är en gissning om hur tecknen ska räknas ihop. Noten summerar kostnaden (92 000).
    res = _kor(tmp_path, _bolag([INTAKT, RANTA], [("Summa", "92 000", "104 000")]))
    s4 = _s4_not7(res)
    assert s4 and {k["status"] for k in s4} == {"kan_ej_kontrolleras"}, s4
    assert len([k for k in s4 if "2026" in (k["kolumnnamn"] or "")]) == 1, s4  # inte ett per rad
    assert "olika tecken" in s4[0]["orsak"], s4[0]["orsak"]
    assert _avviker(res) == []


def test_intakt_och_kostnad_aldrig_gissat_stammer(tmp_path):
    # Noten visar nettot 88 000: ändå ingen gissning om tecknen.
    res = _kor(tmp_path, _bolag([INTAKT, RANTA], [("Summa", "88 000", "101 000")]))
    assert {k["status"] for k in _s4_not7(res)} == {"kan_ej_kontrolleras"}


def test_not_med_egen_summarad_per_post_ar_grön_rad_for_rad(tmp_path):
    # Steg 2: noten har en Redovisat värde-rad per post och stämmer rad för rad, också med olika tecken.
    res = _kor(tmp_path, _bolag([INTAKT, RANTA], [("Redovisat värde", "92 000", "104 000"),
                                                 ("Redovisat värde", "4 000", "3 000")]))
    assert _avviker(res) == []
