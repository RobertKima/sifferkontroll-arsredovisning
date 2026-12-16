"""Noter och flerårsöversikt i kronor utan egen enhetsrubrik när räkningarna står i tusental (issue #33), och S9 när
räkningarna saknar egen enhetsrubrik. Återskapat på de fiktiva testbolagen HAN-REN och HOL-REN; inga verkliga
årsredovisningar används.

En tabell utan enhet vid sig får dokumentets enhet i konverteringen (`enhet_kalla: "dokument"`). S4 och S6 bestämmer
då tabellens enhet som S3 och S7 (`gemensamt.Enhet`): enheten vid tabellen, annars den som delens text anger, annars
kr om årsredovisningen står i kr, annars den enda enhet där raderna stämmer med räkningarna. Går den inte att
fastställa kan raderna inte kontrolleras, med det skälet."""
import re

import test_delnoter
import test_samma_not_resultatrakning as rr
import test_samma_postnamn as br
from conftest import text
from test_disposition_enhet import HAN, _avviker, _byt, _kor, _till_tkr

DISP = r"Resultatdisposition\n"
NOTER = r"Not 3 .*?@@"  # noterna från not 3 till underskrifterna står kvar i kr
NOT3 = "Inventarier, verktyg och installationer"
NOT4 = "Övriga skulder till kreditinstitut"


def _noter_i_kr(t):
    """Räkna om årsredovisningen till tkr men låt noterna från not 3 stå kvar i kr, utan enhetsrubrik."""
    t = _byt(t, "\n\nUnderskrifter", "\n@@\n\nUnderskrifter")
    return _till_tkr(t, behall=(DISP, NOTER)).replace("\n@@", "")


def _s4(res, borjar=""):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith(borjar)]


def _s13(res, borjar="", status=("avviker", "kan_ej_kontrolleras")):
    """Delar av posten prövas av S13 sedan issue #92 (förr S4). Bara utfallen som S4 gav förut: avviker och kan inte
    kontrolleras; att delen inte är större redovisar S13 nu också, som stämmer utan att pricka av beloppet."""
    return [k for k in res["kontroller"] if k["kontroll"] == "S13" and k["text"].startswith(borjar)
            and k["status"] in status]


def _i_not(t, nr, ersattningar):
    """Byt belopp bara i not nr."""
    i = t.index(f"\nNot {nr} ")
    j = t.index("\nNot ", i + 1) if "\nNot " in t[i + 1:] else t.index("\nUnderskrifter", i)
    del_ = t[i:j]
    for gammal, ny in ersattningar:
        assert gammal in del_, gammal
        del_ = del_.replace(gammal, ny)
    return t[:i] + del_ + t[j:]


def _avprickade(res):
    return res["sammanfattning"]["belopp_avprickade"]


# --- S4: noten mot balansräkningen ---

def test_not_i_kr_utan_enhet_ger_inga_avvikelser(tmp_path):
    dok, res = _kor(tmp_path, _noter_i_kr(HAN))
    assert _avviker(res) == []
    not3 = next(t for a in dok["avsnitt"] for t in a["tabeller"] if t.get("not") == "3")
    assert (not3["enhet"], not3["enhet_kalla"]) == ("tkr", "dokument")
    s4 = _s4(res, "Not 3")
    assert len(s4) == 2 and {k["status"] for k in s4} == {"stammer"}, s4
    k = next(k for k in s4 if k["angivet"] == 739_000)
    assert (k["beraknat"], k["enhetsbyte"]) == (739_000, "kr mot tkr")
    assert "739 tkr = 739 000 kr" in k["anmarkning"] and "anger ingen enhet" in k["anmarkning"], k
    # Samma antal avprickade belopp som när noterna står i tkr.
    _, i_tkr = _kor(tmp_path, _till_tkr(HAN))
    assert _avprickade(res) == _avprickade(i_tkr)


def test_not_i_kr_med_verkligt_fel_larmar(tmp_path):
    t = _i_not(_noter_i_kr(HAN), 3, [("739 000", "749 000")])  # bara årets Redovisat värde
    _, res = _kor(tmp_path, t)
    assert (f"Not 3: Redovisat värde mot {NOT3}", 749_000, 739_000) in [x[1:] for x in _avviker(res) if x[0] == "S4"]


def test_not_i_kr_dar_inget_ar_stammer_kan_inte_kontrolleras(tmp_path):
    # 639 000 kr mot 739 tkr: inte större än posten läst i kr. Förut prövades 839 000 här; det är större än posten
    # också läst i kr, alltså i varje enhet, och avviker sedan issue #47 (test_enradig_not_storre).
    t = _i_not(_noter_i_kr(HAN), 3, [("739 000", "639 000"), ("685 000", "585 000")])
    _, res = _kor(tmp_path, t)
    s4 = _s4(res, "Not 3")
    assert len(s4) == 2 and {k["status"] for k in s4} == {"kan_ej_kontrolleras"}, s4
    assert all("enheten i not 3 går inte att fastställa" in k["orsak"] for k in s4), s4
    assert not [x for x in _avviker(res) if x[0] == "S4"]


def test_not_i_tkr_utan_enhet_stammer_som_forut(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(HAN))
    assert _avviker(res) == []
    s4 = _s4(res, "Not 3")
    assert len(s4) == 2 and {k["status"] for k in s4} == {"stammer"} and not any(k.get("enhetsbyte") for k in s4)
    assert not any("anger ingen enhet" in (k.get("anmarkning") or "") for k in s4), s4


# --- S13 (förr S4): delar av posten ("förfaller senare än fem år"), issue #92 ---

def test_del_av_posten_i_kr_utan_enhet_larmar_inte(tmp_path):
    # Not 4: 250 000 kr i fjol är en del av 1 250 tkr. Noten har ingen rad att härleda enheten ur och tar enheten från
    # de övriga noterna (issue #36): not 3 står också i kr och stämmer bara så med balansräkningen. Läst i kr är delen
    # inte större än posten, och prövningen ger inget resultat. Före issue #36 blev den kan inte kontrolleras.
    _, res = _kor(tmp_path, _noter_i_kr(HAN))
    assert _s4(res, "Not 4") == []
    assert _avviker(res) == []


def test_del_av_posten_i_kr_med_enhetsrubrik(tmp_path):
    # Not 4 anger "Belopp i kr": delen räknas om till balansräkningens enhet innan den jämförs.
    huvud = "Not 4 Övriga skulder till kreditinstitut\n" + " " * 109 + "2026"
    t = _byt(_noter_i_kr(HAN), huvud, huvud.replace(" " * 109 + "2026", "Belopp i kr" + " " * 98 + "2026"))
    _, res = _kor(tmp_path, t)
    assert _avviker(res) == []
    assert _s4(res, "Not 4") == []
    t = _i_not(t, 4, [("250 000", "1 300 000")])  # delen större än posten (1 250 tkr) också i kr
    _, res = _kor(tmp_path, t)
    s4 = _s13(res, "Not 4")
    assert [k["status"] for k in s4] == ["avviker"], s4


def _not5_i_kr(t):
    """Not 5 (Ställda säkerheter) får rubriken "Belopp i kr": en not med en angiven enhet som skiljer sig från not 3."""
    huvud = "Not 5 Ställda säkerheter\n" + " " * 109 + "2026"
    return _byt(t, huvud, huvud.replace(" " * 109 + "2026", "Belopp i kr" + " " * 98 + "2026"))


def test_del_av_posten_i_tkr_utan_enhet(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(HAN))
    assert _s4(res, "Not 4") == []
    # Delen 1 300 mot posten 1 250 tkr. Not 4 anger ingen enhet och har ingen rad att härleda den ur, men not 3 står
    # i tkr (härledd ur sin Redovisat värde-rad), och ingen annan not säger emot: delen läses i tkr och avviker
    # (issue #36; i 0.4.3 blev den kan inte kontrolleras).
    _, res = _kor(tmp_path, _i_not(_till_tkr(HAN), 4, [("250", "1 300")]))
    s4 = _s13(res, "Not 4")
    assert [k["status"] for k in s4] == ["avviker"], s4
    assert s4[0]["differens"] == 50, s4
    assert "enheten (tkr) är hämtad från de övriga noterna (not 3)" in s4[0]["anmarkning"], s4
    # Större också läst i kr: avviker som förut.
    _, res = _kor(tmp_path, _i_not(_till_tkr(HAN), 4, [("250", "1 300 000")]))
    s4 = _s13(res, "Not 4")
    assert [k["status"] for k in s4] == ["avviker"], s4


def test_del_av_posten_nar_ovriga_noter_star_i_olika_enheter(tmp_path):
    # Not 3 i tkr (härledd), not 5 anger kr: de övriga noterna säger emot varandra, och not 4 kan inte kontrolleras.
    t = _not5_i_kr(_i_not(_till_tkr(HAN), 4, [("250", "1 300")]))
    _, res = _kor(tmp_path, t)
    s4 = _s13(res, "Not 4")
    assert [k["status"] for k in s4] == ["kan_ej_kontrolleras"], s4
    assert "läst i tkr vore noten större än posten, läst i kr inte" in s4[0]["orsak"], s4
    assert "de övriga noterna står i olika enheter (kr, tkr)" in s4[0]["orsak"], s4
    # Större också läst i kr: för stor i varje enhet, och den avviker.
    _, res = _kor(tmp_path, _not5_i_kr(_i_not(_till_tkr(HAN), 4, [("250", "1 300 000")])))
    s4 = _s13(res, "Not 4")
    assert [k["status"] for k in s4] == ["avviker"], s4
    assert "också om noten står i kr" in s4[0]["orsak"], s4


def test_del_av_posten_nar_ingen_annan_not_har_fastställd_enhet(tmp_path):
    # Not 3 stämmer med balansräkningen i ingen enhet: den har bara ärvt dokumentets tkr och är inget underlag.
    t = _i_not(_i_not(_till_tkr(HAN), 3, [("739", "839"), ("685", "785")]), 4, [("250", "1 300")])
    _, res = _kor(tmp_path, t)
    s4 = _s13(res, "Not 4")
    assert [k["status"] for k in s4] == ["kan_ej_kontrolleras"], s4
    assert "enheten i not 4 går inte att fastställa" in s4[0]["orsak"], s4
    assert "ingen av de övriga noterna har en enhet som går att fastställa" in s4[0]["orsak"], s4


def test_del_av_posten_ensam_i_kr_bland_noter_i_tkr_avviker(tmp_path):
    # Den kända kostnaden för beslutet i issue #36. Not 4 står ensam i kr utan att säga det (250 000 kr i fjol) medan
    # not 3 står i tkr. Det går inte att skilja från en delnot i tkr som är för stor: not 4 läses i tkr, 250 000 tkr
    # mot posten 1 250 tkr, och det blir en avvikelse fast årsredovisningen är rätt. Kommentaren säger varifrån
    # enheten kom, så att granskaren kan se det.
    _, res = _kor(tmp_path, _i_not(_till_tkr(HAN), 4, [("       250", "250 000")]))
    s4 = _s13(res, "Not 4")
    assert [k["status"] for k in s4] == ["avviker"], s4
    assert "hämtad från de övriga noterna (not 3)" in s4[0]["anmarkning"], s4


def test_del_av_posten_i_arsredovisning_i_kr_berors_inte(tmp_path):
    # Hela årsredovisningen i kr: not 4 är i kr utan att något hämtas från de övriga noterna.
    _, res = _kor(tmp_path, _i_not(HAN, 4, [("250 000", "1 300 000")]))
    s4 = _s13(res, "Not 4")
    assert [k["status"] for k in s4] == ["avviker"], s4
    assert "övriga noterna" not in (s4[0].get("anmarkning") or ""), s4


# --- S4: samma notnummer på flera rader (issue #24, #27) ---

def test_not_pa_tva_balansrader_i_kr_utan_enhet(tmp_path):
    _, res = _kor(tmp_path, _noter_i_kr(br._bolag()))
    assert _avviker(res) == []
    s4 = _s4(res, "Not 4")
    assert len(s4) == 2 and {k["status"] for k in s4} == {"stammer"}, s4
    assert all("summan av 2 rader" in k["text"] for k in s4), s4


def test_not_pa_tva_balansrader_i_kr_med_verkligt_fel(tmp_path):
    _, res = _kor(tmp_path, _noter_i_kr(br._bolag(not_ar="1 350 000")))
    assert [k["status"] for k in _s4(res, "Not 4")] == ["avviker", "stammer"]


def test_not_pa_tva_balansrader_med_olika_namn_i_kr_provas_rad_for_rad(tmp_path):
    # Noten är lika med den ena raden, inte med summan: enheten härleds ur raden, och utfallet är detsamma som när
    # noten står i tkr (raden med samma belopp stämmer, den andra prövas för sig som förut).
    t = br._bolag(not_ar="1 000 000", not_fjol="1 250 000", lang_namn="Banklån hos kreditinstitut")
    _, res = _kor(tmp_path, _noter_i_kr(t))
    _, i_tkr = _kor(tmp_path, _till_tkr(t))
    assert [(k["text"], k["status"]) for k in _s4(res, "Not 4")] == [(k["text"], k["status"])
                                                                     for k in _s4(i_tkr, "Not 4")]
    s4 = _s4(res, "Not 4: Summa skulder till kreditinstitut mot Banklån")
    assert len(s4) == 2 and {k["status"] for k in s4} == {"stammer"}, s4


def test_not_med_redovisat_varde_per_post_i_resultatrakningen_i_kr(tmp_path):
    # Steg 2 i issue #27: en Redovisat värde-rad per post, olika tecken.
    t = rr._bolag([rr.INTAKT, rr.RANTA], [("Redovisat värde", "92 000", "104 000"), ("Redovisat värde", "4 000", "3 000")])
    _, res = _kor(tmp_path, _noter_i_kr(t))
    assert _avviker(res) == []
    s4 = _s4(res, "Not 7")
    assert s4 and {k["status"] for k in s4} == {"stammer"}, s4


def test_not_mot_en_kostnadsrad_i_resultatrakningen_i_kr(tmp_path):
    # Noten visar kostnaden utan minus; enheten bestäms på beloppens storlek.
    t = rr._bolag([rr.KOSTN1], [("Summa", "12 536 000", "11 574 000")])
    _, res = _kor(tmp_path, _noter_i_kr(t))
    assert _avviker(res) == []
    s4 = _s4(res, "Not 7")
    assert len(s4) == 2 and {k["status"] for k in s4} == {"stammer"}, s4


def test_not_pa_tva_kostnadsrader_i_kr(tmp_path):
    _, res = _kor(tmp_path, _noter_i_kr(rr._kostnader()))
    assert _avviker(res) == []
    s4 = _s4(res, "Not 7")
    assert [k["status"] for k in s4] == ["stammer", "stammer"], s4


def test_not_pa_tva_kostnadsrader_i_kr_med_verkligt_fel(tmp_path):
    _, res = _kor(tmp_path, _noter_i_kr(rr._kostnader(summa_ar="14 900 000")))
    assert [k["status"] for k in _s4(res, "Not 7")] == ["avviker", "stammer"]


# --- S4: Skulder som avser flera poster ---

def test_flera_poster_i_kr_utan_enhet(tmp_path):
    _, res = _kor(tmp_path, _noter_i_kr(test_delnoter._not7()))
    assert _avviker(res) == []
    s4 = _s4(res, "Not 7")
    text = [k for k in s4 if "beloppet i texten" in k["text"]]
    assert [k["status"] for k in text] == ["stammer"], s4  # texten anger bara årets belopp
    assert not [k for k in s4 if k["status"] == "avviker"]


def test_flera_poster_i_kr_storre_an_balansraden(tmp_path):
    # Långfristiga delen 1 100 000 kr mot 1 000 tkr i balansräkningen: större i alla enheter som noten kan stå i.
    t = test_delnoter._not7(lang="1 100 000", inledning=None)
    _, res = _kor(tmp_path, _noter_i_kr(t))
    s4 = [k for k in _s4(res, "Not 7") if k["status"] != "stammer"]
    assert len(s4) == 1 and s4[0]["status"] in ("avviker", "kan_ej_kontrolleras"), s4
    assert s4[0]["status"] == "avviker" or "enheten" in s4[0]["orsak"]


# --- S6: flerårsöversikten ---

def _flerar_i_kr(t, fel=None):
    """Flerårsöversikten med beloppen i kr och utan "Belopp i tkr"; varje belopp slutar där det slutade. fel =
    (radens början, nytt belopp i kr för året) planterar ett fel."""
    i = t.index("Flerårsöversikt\n")
    j = t.index("\n\n", i)
    rader = []
    for r in t[i:j].split("\n"):
        if r.startswith("Belopp i tkr"):
            r = " " * len("Belopp i tkr") + r[len("Belopp i tkr"):]
        elif r.startswith(("Nettoomsättning", "Resultat efter")):
            for m in reversed(list(re.finditer(r"\d{1,3}(?: \d{3})*", r))):
                ny = f"{int(m.group().replace(' ', '')) * 1000:,}".replace(",", " ")
                if fel and r.startswith(fel[0]) and m.start() < 70:
                    ny = fel[1]
                r = r[:m.end() - len(ny)] + ny + r[m.end():]
        rader.append(r)
    return t[:i] + "\n".join(rader) + t[j:]


def _s6(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S6" and "Soliditet" not in k["text"]]


def test_flerar_i_kr_utan_enhet_ger_inga_avvikelser(tmp_path):
    dok, res = _kor(tmp_path, _till_tkr(_flerar_i_kr(HAN)))
    fl = next(a for a in dok["avsnitt"] if a["typ"] == "flerarsoversikt")["tabeller"][0]
    assert (fl["enhet"], fl["enhet_kalla"]) == ("tkr", "dokument")
    assert _avviker(res) == []
    s6 = _s6(res)
    assert len(s6) == 4 and {k["status"] for k in s6} == {"stammer"}, s6
    k = next(k for k in s6 if k["angivet"] == 22_386_000)
    assert (k["beraknat"], k["enhetsbyte"]) == (22_386_000, "kr mot tkr")
    assert "22 386 tkr = 22 386 000 kr" in k["anmarkning"] and "anger ingen enhet" in k["anmarkning"], k
    _, i_tkr = _kor(tmp_path, _till_tkr(HAN))
    assert _avprickade(res) == _avprickade(i_tkr)


def test_flerar_i_kr_med_verkligt_fel_larmar(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(_flerar_i_kr(HAN, fel=("Nettoomsättning", "22 486 000"))))
    assert _avviker(res) == [("S6", "Flerårsöversikt: Nettoomsättning mot resultaträkningen", 22_486_000, 22_386_000)]


def test_flerar_dar_inget_stammer_kan_inte_kontrolleras(tmp_path):
    t = _flerar_i_kr(HAN)
    for gammal, ny in (("22 386 000", "23 386 000"), ("20 930 000", "21 930 000"), ("869 000", "969 000"),
                       ("748 000", "848 000")):
        t = _byt(t, gammal, ny)
    _, res = _kor(tmp_path, _till_tkr(t))
    s6 = _s6(res)
    assert len(s6) == 4 and {k["status"] for k in s6} == {"kan_ej_kontrolleras"}, s6
    assert all("enheten i flerårsöversikten går inte att fastställa" in k["orsak"] for k in s6), s6
    assert not [x for x in _avviker(res) if x[0] == "S6"]


def test_flerar_i_tkr_med_rubrik_som_forut(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(HAN))
    s6 = _s6(res)
    assert len(s6) == 4 and {k["status"] for k in s6} == {"stammer"}, s6
    assert not any("anger ingen enhet" in (k.get("anmarkning") or "") for k in s6)


def test_hol_ren_i_tkr_med_flerar_i_kr(tmp_path):
    # HOL-REN:s flerårsöversikt står i kr. Utan "Belopp i kr" och med resten omräknat till tkr ska S6 inte larma.
    t = _byt(text("HOL-REN", "arsredovisning_2026.txt"), "Flerårsöversikt\nBelopp i kr",
             "Flerårsöversikt\n" + " " * len("Belopp i kr"))
    _, res = _kor(tmp_path, _till_tkr(t))
    assert not [x for x in _avviker(res) if x[0] == "S6"], _avviker(res)
    assert len(_s6(res)) == 4 and {k["status"] for k in _s6(res)} == {"stammer"}
    # Med "Belopp i tkr" vid översikten gäller den enheten, och raderna i kr avviker.
    _, res = _kor(tmp_path, _till_tkr(text("HOL-REN", "arsredovisning_2026.txt")))
    assert {k["status"] for k in _s6(res)} == {"avviker"}


# --- S9: räkningarna utan egen enhetsrubrik ---

def test_s9_rakningarna_utan_enhetsrubrik_i_dokument_i_tkr(tmp_path):
    # Räkningarna ärver dokumentets tkr, och det är rätt: det är dem dokumentets enhet avser. Inget att ändra.
    t = _till_tkr(HAN)
    for del_ in ("Resultaträkning", "Balansräkning"):
        t = t.replace(f"{del_}\nBelopp i tkr", f"{del_}\n" + " " * len("Belopp i tkr"))
    for nytt in ("22,4 Mkr (20,9 Mkr)", "22 386 tkr (20 930 tkr)", "22 386 000 kr (20 930 000 kr)"):
        dok, res = _kor(tmp_path, _byt(t, "22,4 Mkr (20,9 Mkr)", nytt))
        rr_ = next(a for a in dok["avsnitt"] if a["typ"] == "resultatrakning")["tabeller"][0]
        assert (rr_["enhet"], rr_["enhet_kalla"]) == ("tkr", "dokument")
        s9 = [k for k in res["kontroller"] if k["kontroll"] == "S9"]
        assert len(s9) == 2 and {k["status"] for k in s9} == {"stammer"}, (nytt, s9)
        assert _avviker(res) == []
