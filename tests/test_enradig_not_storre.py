"""Issue #47, från piloten: en enradig not med en summa som är fel ska bli röd, och en notuppgift som är större än
posten i balans- eller resultaträkningen ska aldrig bli grå när den är större i varje enhet noten kan stå i.
Återskapat på det fiktiva testbolaget HAN-REN; inga verkliga årsredovisningar används.

Del 1 (S5). En summa som är lika med sin enda rad bevisar ingenting och ger ingen kontroll (issue #1, oförändrat). En
summa som inte är lika med sin enda rad är däremot ett fel i årsredovisningen: summan kan inte vara något annat än
raden.

Del 2 (S4). Går notens enhet inte att fastställa (ingen enhet vid tabellen eller i notens text, och raderna stämmer
med posten i ingen enhet) kan noten inte jämföras med posten. Är notens belopp ändå större än posten också läst i
kronor, den minsta enheten, är det större i varje enhet noten kan stå i (kr, tkr, Mkr), och ingen enhet behöver
väljas: det avviker. Är det större bara läst i tkr eller Mkr gäller reglerna för enheten, och det kan inte
kontrolleras."""
import test_delnoter
import test_samma_not_resultatrakning as rr
import test_samma_postnamn as br
from test_disposition_enhet import HAN, _byt, _kor, _till_tkr
from test_enhet_noter_flerar import _i_not, _noter_i_kr, _s4

NOT3 = "Inventarier, verktyg och installationer"
NOT5 = ("Företagsinteckningar                                                                                   3 000 000"
        "                3 000 000")


def _summa5(i_ar, i_fjol):
    """Not 5 (Ställda säkerheter) med en enda rad och en Summa-rad under den."""
    return _byt(HAN, NOT5, NOT5 + "\n" + test_delnoter._rad("Summa ställda säkerheter", i_ar, i_fjol))


def _s5(res, radtext):
    return [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["text"] == radtext]


def _status(res, borjar):
    return [k["status"] for k in _s4(res, borjar)]


# ---------- del 1: S5, en not med en enda rad ----------

def test_enradig_not_med_fel_summa_bada_aren_avviker(tmp_path):
    _, res = _kor(tmp_path, _summa5("3 100 000", "3 200 000"))
    s5 = _s5(res, "Summa ställda säkerheter")
    assert [k["status"] for k in s5] == ["avviker", "avviker"], s5
    assert [(k["angivet"], k["beraknat"], k["differens"]) for k in s5] == [(3_100_000, 3_000_000, 100_000),
                                                                          (3_200_000, 3_000_000, 200_000)]
    assert all(len(k["rader"]) == 1 for k in s5)
    assert {c["status"] for c in res["belopp"] if c["text"] == "Summa ställda säkerheter"} == {"avviker"}


def test_enradig_not_med_fel_summa_ett_ar_avviker_som_forut(tmp_path):
    # Fjolårets summa är fel och avviker. Årets summa stämmer med raden; sedan issue #90 ger den en kontroll (en
    # Summa-rad direkt under notens enda rad), men den gör inte beloppen gröna (issue #1, se test_s5_enradig).
    _, res = _kor(tmp_path, _summa5("3 000 000", "3 200 000"))
    s5 = _s5(res, "Summa ställda säkerheter")
    assert [(k["kolumnnamn"], k["status"]) for k in s5] == [("2026", "stammer"), ("2025", "avviker")], s5


def test_enradig_not_med_ratt_summa_blir_inte_gron(tmp_path):
    # Sedan issue #90 prövas summan mot raden och stämmer, men en summa med en enda term gör inte beloppen gröna
    # (issue #1): båda blir bara i summa.
    _, res = _kor(tmp_path, _summa5("3 000 000", "3 000 000"))
    assert [k["status"] for k in _s5(res, "Summa ställda säkerheter")] == ["stammer", "stammer"]
    assert {c["status"] for c in res["belopp"] if c["text"] in ("Summa ställda säkerheter", "Företagsinteckningar")} \
        == {"bara_i_summa"}


def test_enradig_not_utan_belopp_pa_raden_kan_inte_kontrolleras(tmp_path):
    # Raden har inget belopp i fjol men summan har: ett läsfel eller ett streck som saknas, inte säkert ett fel.
    rad = test_delnoter._rad("Företagsinteckningar", "3 000 000")
    t = _byt(HAN, NOT5, rad + "\n" + test_delnoter._rad("Summa ställda säkerheter", "3 100 000", "3 000 000"))
    _, res = _kor(tmp_path, t)
    s5 = _s5(res, "Summa ställda säkerheter")
    assert [(k["kolumnnamn"], k["status"]) for k in s5] == [("2026", "avviker"), ("2025", "kan_ej_kontrolleras")], s5


def test_summa_i_notens_andra_tabell_med_en_rad_larmar_inte(tmp_path):
    # Noten har två tabeller (en ny kolumnrubrik mitt i noten). Summan i den andra kan vara summan av hela noten, med
    # raderna ovanför kolumnrubriken: den prövas inte som en enradig summa.
    huvud = " " * 109 + "2026" + " " * 21 + "2025"
    t = _byt(HAN, NOT5, NOT5 + "\n" + huvud + "\n" + test_delnoter._rad("Spärrade bankmedel", "100 000", "100 000")
             + "\n" + test_delnoter._rad("Summa ställda säkerheter", "3 100 000", "3 100 000"))
    _, res = _kor(tmp_path, t)
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["status"] == "avviker"]


# ---------- del 2: S4, notens belopp större än posten ----------
#
# HAN-REN i tkr har Inventarier 739 (685) tkr med not 3, vars Redovisat värde ska vara lika med posten.

def test_not_utan_enhet_storre_i_kr_avviker(tmp_path):
    # Noten i kr utan enhetsrubrik: 839 000 kr mot 739 tkr. Raderna stämmer med posten i ingen enhet, så notens enhet
    # går inte att fastställa, men 839 000 är större än 739 000 kr också om noten står i kr. Förut: kan inte
    # kontrolleras.
    t = _i_not(_noter_i_kr(HAN), 3, [("739 000", "839 000"), ("685 000", "785 000")])
    _, res = _kor(tmp_path, t)
    s4 = _s4(res, "Not 3")
    assert [k["status"] for k in s4] == ["avviker", "avviker"], s4
    assert [k["differens"] for k in s4] == [100_000, 100_000], s4
    assert all("större än" in k["orsak"] and "i varje enhet" in k["orsak"] for k in s4), s4
    assert all("enheten i not 3 går inte att fastställa" in k["orsak"] for k in s4), s4


def test_not_utan_enhet_storre_bara_i_tkr_kan_inte_kontrolleras(tmp_path):
    # 839 mot 739 tkr: större läst i tkr, inte läst i kr (839 kr). Enheten går inte att fastställa och väljs inte.
    t = _i_not(_till_tkr(HAN), 3, [("739", "839"), ("685", "785")])
    _, res = _kor(tmp_path, t)
    s4 = _s4(res, "Not 3")
    assert [k["status"] for k in s4] == ["kan_ej_kontrolleras"] * 2, s4
    assert all("enheten i not 3 går inte att fastställa" in k["orsak"] for k in s4), s4


def test_not_utan_enhet_mindre_och_fel_kan_inte_kontrolleras(tmp_path):
    # 639 000 kr mot 739 tkr: inte större läst i kr. Fel i varje enhet, men issue #47 gäller större belopp; se
    # rapporten till ägaren.
    t = _i_not(_noter_i_kr(HAN), 3, [("739 000", "639 000"), ("685 000", "585 000")])
    _, res = _kor(tmp_path, t)
    assert _status(res, "Not 3") == ["kan_ej_kontrolleras"] * 2


def test_not_med_egen_enhet_storre_avviker_som_forut(tmp_path):
    huvud = "Not 3 Inventarier, verktyg och installationer\n" + " " * 109 + "2026"
    t = _byt(_noter_i_kr(HAN), huvud, huvud.replace(" " * 109 + "2026", "Belopp i kr" + " " * 98 + "2026"))
    t = _i_not(t, 3, [("739 000", "839 000")])
    _, res = _kor(tmp_path, t)
    assert _status(res, "Not 3") == ["avviker", "stammer"]


def test_not_i_arsredovisning_i_kr_storre_avviker_som_forut(tmp_path):
    _, res = _kor(tmp_path, _i_not(HAN, 3, [("739 000", "839 000"), ("685 000", "785 000")]))
    assert _status(res, "Not 3") == ["avviker", "avviker"]


def test_not_mot_resultatrakningen_utan_enhet_storre_i_kr_avviker(tmp_path):
    # Not 7 specificerar Handelsvaror (12 536 tkr, 11 574 tkr) i kr utan enhetsrubrik och är större båda åren.
    t = rr._bolag([rr.KOSTN1], [("Summa", "13 536 000", "12 574 000")])
    _, res = _kor(tmp_path, _noter_i_kr(t))
    assert _status(res, "Not 7") == ["avviker", "avviker"]


def test_not_mot_resultatrakningen_storre_bara_i_tkr_kan_inte_kontrolleras(tmp_path):
    t = rr._bolag([rr.KOSTN1], [("Summa", "13 536", "12 574")])
    _, res = _kor(tmp_path, _till_tkr(t))
    assert _status(res, "Not 7") == ["kan_ej_kontrolleras"] * 2


def test_not_pa_tva_balansrader_utan_enhet_storre_i_kr_avviker(tmp_path):
    # Not 4 mot summan av två rader (1 250 tkr, 1 500 tkr), i kr utan enhetsrubrik och större båda åren.
    _, res = _kor(tmp_path, _noter_i_kr(br._bolag(not_ar="1 350 000", not_fjol="1 600 000")))
    s4 = _s4(res, "Not 4")
    assert [k["status"] for k in s4] == ["avviker", "avviker"], s4
    assert all("summan av 2 rader" in k["text"] for k in s4), s4


def test_not_pa_tva_kostnadsrader_utan_enhet_storre_i_kr_avviker(tmp_path):
    # Not 7 mot Handelsvaror och Övriga externa kostnader (14 800 tkr, 13 731 tkr), större båda åren läst i kr.
    _, res = _kor(tmp_path, _noter_i_kr(rr._kostnader(summa_ar="15 800 000", summa_fjol="14 731 000")))
    assert _status(res, "Not 7") == ["avviker", "avviker"]


def test_flera_poster_utan_enhet_storre_i_kr_avviker(tmp_path):
    # Långfristiga delen 1 100 000 kr mot 1 000 tkr: större i varje enhet. Skärpt från testet i
    # test_enhet_noter_flerar, som också godtog kan inte kontrolleras.
    _, res = _kor(tmp_path, _noter_i_kr(test_delnoter._not7(lang="1 100 000", inledning=None)))
    s4 = [k for k in _s4(res, "Not 7") if k["status"] != "stammer"]
    assert [k["status"] for k in s4] == ["avviker"], s4


def test_flera_poster_utan_enhet_storre_bara_i_tkr_kan_inte_kontrolleras(tmp_path):
    # Ingen rad är lika med sin balansrad, så enheten går inte att fastställa; 1 100 mot 1 000 tkr är större bara i tkr.
    t = test_delnoter._not7(lang="1 100 000", kort="300 000", inledning=None)
    t = _till_tkr(_i_not(t, 7, [("1 250 000", "1 350 000"), ("250 000", "300 000")]))
    _, res = _kor(tmp_path, t)
    s4 = [k for k in _s4(res, "Not 7") if k["status"] != "stammer"]
    assert "kan_ej_kontrolleras" in [k["status"] for k in s4] and "avviker" not in [k["status"] for k in s4], s4
