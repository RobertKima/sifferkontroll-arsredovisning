"""Resultatdispositionen i kronor när räkningarna står i tusental (issue #23), återskapat på det fiktiva testbolaget
HAN-REN. Inga verkliga årsredovisningar används.

Årsredovisningen säger att alla belopp redovisas i tusentals kronor, men resultatdispositionen skriver ut kronor:
Balanserat resultat 5 265 474 och Årets resultat 520 774 mot 5 265 och 521 i balansräkningen."""
import re

from conftest import text

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
I_KR = "Styrelsen föreslår att till förfogande stående vinstmedel (kr):"
BELOPP = re.compile(r"(?<![\d,])-?\d{1,3}(?: \d{3})+(?![\d,])")


def _byt(t, gammal, ny):
    assert gammal in t, gammal
    return t.replace(gammal, ny, 1)


def _tkr(m):
    v = int(m.group().replace(" ", ""))
    s = f"{round(v / 1000):,}".replace(",", " ")
    return " " * (len(m.group()) - len(s)) + s


def _till_tkr(t, behall=(r"Resultatdisposition\n",)):
    """Räkna om årsredovisningen till tkr. Flerårsöversikten står redan i tkr; avsnitten som börjar med något i
    behall (till nästa tomma rad) står kvar i kronor."""
    monster = "|".join([r"Flerårsöversikt\n.*?\n\n"] + [rf"{b}.*?\n\n" for b in behall])
    delar = re.split(rf"((?:{monster}))", t, flags=re.S)
    t = "".join(d if re.fullmatch(monster, d, flags=re.S) else BELOPP.sub(_tkr, d) for d in delar)
    return t.replace("hela kronor (kr)", "tusentals kronor (tkr)").replace("Belopp i kr ", "Belopp i tkr")


def _kor(tmp_path, t, valda=None):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    return dok, kontroller.kor(dok, valda=valda)


def _s7_mot_br(res):
    return {k["text"]: k for k in res["kontroller"] if k["kontroll"] == "S7" and "balansräkningen" in k["text"]}


def _avviker(res):
    return [(k["kontroll"], k["text"], k.get("angivet"), k.get("beraknat")) for k in res["kontroller"]
            if k["status"] == "avviker"]


def _fel_i_dispositionen(t):
    """Årets resultat 100 000 för högt i dispositionen, med summorna i dispositionen följda: bara jämförelsen med
    balansräkningen kan hitta felet."""
    for gammal, ny in (("520 774", "620 774"), ("5 786 248", "5 886 248"), ("5 336 248", "5 436 248"),
                       ("5 786 248", "5 886 248")):
        i = t.index("Resultatdisposition")
        j = t.index(gammal, i)
        t = t[:j] + ny + t[j + len(gammal):]
    return t


def test_disposition_i_kr_och_balansrakning_i_tkr_ger_inga_avvikelser(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(HAN))
    assert _avviker(res) == []
    s7 = _s7_mot_br(res)
    assert {k["status"] for k in s7.values()} == {"stammer"} and len(s7) == 2, s7
    bal = s7["Balanserat resultat mot balansräkningen"]
    assert (bal["angivet"], bal["beraknat"], bal["differens"]) == (5_265_474, 5_265_000, 474)
    assert bal["enhetsbyte"] == "kr mot tkr"
    assert "5 265 tkr = 5 265 000 kr" in bal["anmarkning"], bal["anmarkning"]
    assert "dispositionens text anger kr" in bal["anmarkning"], bal["anmarkning"]
    disp = [c for c in res["belopp"] if c["avsnittstyp"] == "resultatdisposition"]
    # avprickade: prövade, eller termer i dispositionens summor (bara i summa, issue #43)
    assert disp and all(c["status"] in ("stammer", "bara_i_summa") for c in disp), [c for c in disp if c["status"] not in ("stammer", "bara_i_summa")]


def test_disposition_utan_angiven_enhet_far_enheten_som_raderna_stammer_i(tmp_path):
    _, res = _kor(tmp_path, _byt(_till_tkr(HAN), I_KR, I_KR.replace(" (kr)", "")))
    assert _avviker(res) == []
    s7 = _s7_mot_br(res)
    assert {k["status"] for k in s7.values()} == {"stammer"} and len(s7) == 2, s7
    anm = s7["Årets resultat mot balansräkningen"]["anmarkning"]
    assert "521 tkr = 521 000 kr" in anm and "anger ingen enhet" in anm, anm


def test_verkligt_fel_i_dispositionen_larmar_med_angiven_enhet(tmp_path):
    _, res = _kor(tmp_path, _fel_i_dispositionen(_till_tkr(HAN)))
    assert _avviker(res) == [("S7", "Årets resultat mot balansräkningen", 620_774, 521_000)]


def test_verkligt_fel_i_dispositionen_larmar_utan_angiven_enhet(tmp_path):
    t = _byt(_fel_i_dispositionen(_till_tkr(HAN)), I_KR, I_KR.replace(" (kr)", ""))
    _, res = _kor(tmp_path, t)
    assert _avviker(res) == [("S7", "Årets resultat mot balansräkningen", 620_774, 521_000)]


def test_enheten_gar_inte_att_faststalla_kan_inte_kontrolleras(tmp_path):
    t = _byt(_till_tkr(HAN), I_KR, I_KR.replace(" (kr)", ""))
    i = t.index("Resultatdisposition")
    t = t[:i] + t[i:].replace("5 265 474", "7 265 474", 1).replace("520 774", "720 774", 1)
    _, res = _kor(tmp_path, t)
    s7 = _s7_mot_br(res)
    assert {k["status"] for k in s7.values()} == {"kan_ej_kontrolleras"} and len(s7) == 2, s7
    assert all("enheten" in k["orsak"] for k in s7.values()), [k["orsak"] for k in s7.values()]
    # Dispositionens egna summor prövas ändå: Summa till förfogande stämmer inte med raderna ovanför.
    assert ("S7", "Summa till förfogande") in [(k["kontroll"], k["text"]) for k in res["kontroller"]
                                                if k["status"] == "avviker"]


def test_disposition_i_tkr_som_resten_stammer_som_forut(tmp_path):
    t = _till_tkr(HAN, behall=())
    _, res = _kor(tmp_path, _byt(t, I_KR, I_KR.replace("(kr)", "(tkr)")))
    assert _avviker(res) == []
    assert {k["status"] for k in _s7_mot_br(res).values()} == {"stammer"}
    _, res = _kor(tmp_path, _byt(t, I_KR, I_KR.replace(" (kr)", "")))
    assert _avviker(res) == []
    assert {k["status"] for k in _s7_mot_br(res).values()} == {"stammer"}


def test_disposition_med_angiven_enhet_som_inte_stammer_avviker(tmp_path):
    # Dispositionen säger tkr men står i kr: enheten är angiven och gäller, och raderna avviker.
    _, res = _kor(tmp_path, _byt(_till_tkr(HAN), I_KR, I_KR.replace("(kr)", "(tkr)")))
    assert {k["status"] for k in _s7_mot_br(res).values()} == {"avviker"}


# --- S4 och S9: noter och löptext i en annan enhet än räkningarna ---

def test_s4_not_i_kr_mot_balansrakningen_i_tkr(tmp_path):
    # Not 3 står kvar i kr, med "Belopp i kr" i kolumnhuvudet.
    t = _till_tkr(_byt(HAN, "\n\nNot 4 ", "\n@@\n\nNot 4 "),
                  behall=(r"Resultatdisposition\n", r"Not 3 Inventarier.*?@@")).replace("\n@@", "")
    huvud = "Not 3 Inventarier, verktyg och installationer\n" + " " * 109 + "2026"
    t = _byt(t, huvud, huvud.replace(" " * 109 + "2026", "Belopp i kr" + " " * 98 + "2026"))
    _, res = _kor(tmp_path, t)
    assert _avviker(res) == []
    s4 = [k for k in res["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith("Not 3")]
    assert s4 and all(k["status"] == "stammer" and k["enhetsbyte"] == "kr mot tkr" for k in s4), s4


def test_s9_text_i_mkr_mot_resultatrakningen_i_tkr(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(HAN), valda={"S9"})
    s9 = [k for k in res["kontroller"] if k["kontroll"] == "S9"]
    assert s9 and all(k["status"] == "stammer" for k in s9), s9
