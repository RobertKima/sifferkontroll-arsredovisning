"""Issue #79, från piloten: notenhet som står på första notsidan ärvs av noterna på nästa sida, så att S10 kan
pröva en not vars belopp inte går att para mot balansräkningen. Återskapat på det fiktiva testbolaget HAN-REN med
påhittade siffror; inga verkliga årsredovisningar används.

Noter i tkr med "Tkr" bara på första notsidan. Not 5 och not 6 står på nästa sida utan egen enhetsrad. Not 6 är en
anläggningsnot med små belopp (370, -370, 0) och redovisat värde 0, så den kan inte paras mot balansräkningen."""
import re

from test_avskrivningar import _kor, _rr, _s10, _ovriga_larm
from test_disposition_enhet import HAN, _byt, _till_tkr

HUVUD6 = " " * 109 + "2026" + " " * 21 + "2025"


def _rad6(namn, ar, fjol):
    return f"{namn:<95}{ar:>18}{fjol:>25}"


def _not6(enhetsrad=None):
    ut = ["Not 6 Pågående nyanläggningar"] + ([enhetsrad] if enhetsrad else []) + [HUVUD6]
    return "\n".join(ut + [
        _rad6("Ingående anskaffningsvärden", "370", "370"),
        _rad6("Utgående anskaffningsvärden", "370", "370"),
        "",
        _rad6("Ingående avskrivningar", "0", "0"),
        _rad6("Årets avskrivningar", "-370", "0"),
        _rad6("Utgående avskrivningar", "-370", "0"),
        "",
        _rad6("Redovisat värde", "0", "370"),
    ])


def _tva_sidor(enhet_forst="Tkr", enhetsrad_not6=None):
    """HAN-REN i tkr med noterna över två sidor: enhetsraden bara på första notsidan, not 5 och not 6 på nästa."""
    t = _till_tkr(HAN)
    t = _byt(t, "=== SIDA 6 ===\nNoter\n", "=== SIDA 6 ===\nNoter\n" + (enhet_forst + "\n" if enhet_forst else ""))
    i = t.index("Not 5 Ställda")
    j = t.index("\nUnderskrifter", i)
    not5 = t[i:t.index("\nNot 6", i)].rstrip("\n")
    t = t[:i] + "=== SIDA 7 ===\n" + not5 + "\n\n" + _not6(enhetsrad_not6) + "\n" + t[j:].replace(
        "=== SIDA 7 ===", "=== SIDA 8 ===")
    # Resultaträkningens avskrivningsrad: noterna 3 och 6 tillsammans, -186 - 370 tkr i år
    return _rr(t, -556, -172)


def _noten(dok, nr):
    return next(t for a in dok["avsnitt"] if a["typ"] == "noter" for t in a["tabeller"] if t.get("not") == nr)


def test_noter_over_tva_sidor_med_enhet_bara_pa_forsta_sidan_provar_s10(tmp_path):
    dok, res = _kor(tmp_path, _tva_sidor())
    for nr in ("3", "5", "6"):
        assert _noten(dok, nr)["enhet"] == "tkr", nr
    assert _noten(dok, "6")["enhet_kalla"] == "tidigare"
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["stammer", "stammer"], s10
    assert not [k for k in res["kontroller"] if "går inte att fastställa" in (k.get("orsak") or "")]
    assert _ovriga_larm(res) == []


def test_s10_avviker_nar_noterna_inte_stammer_med_resultatraknigen(tmp_path):
    t = _rr(_tva_sidor(), -186, -172)  # resultaträkningen utan not 6:s 370
    _, res = _kor(tmp_path, t)
    s10 = _s10(res)
    assert s10 and s10[0]["status"] == "avviker", s10


def test_not_utan_enhet_och_utan_enhetsrad_gar_inte_att_fastsalla_som_forut(tmp_path):
    dok, res = _kor(tmp_path, _tva_sidor(enhet_forst=None))
    assert _noten(dok, "6")["enhet_kalla"] == "dokument"
    s10 = _s10(res)
    assert s10 and all(k["status"] == "kan_ej_kontrolleras" for k in s10), s10
    assert all("enheten i not 6 går inte att fastställa" in k["orsak"] for k in s10), s10


def test_not_som_uttryckligen_anger_kr_ar_i_kr_medan_resten_ar_tkr(tmp_path):
    t = _tva_sidor(enhetsrad_not6="Belopp i kr")
    # Not 6 står i kr: beloppen skrivs om till kronor (370 tkr = 370 000 kr)
    i = t.index("Not 6 ")
    j = t.index("\n=== SIDA 8 ===", i)
    del6 = t[i:j]
    del6 = re.sub(r"(?<![\d ])(-?)370(?!\d)", lambda m: f"{m.group(1)}370 000", del6)
    t = t[:i] + del6 + t[j:]
    dok, res = _kor(tmp_path, t)
    n6 = _noten(dok, "6")
    assert (n6["enhet"], n6["enhet_kalla"]) == ("kr", "tabell")
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["stammer", "stammer"], s10


def test_enhetsrad_mellan_noterna_byter_enhet_for_de_som_foljer(tmp_path):
    """En ny enhetsrad gäller noterna efter den: not 5 efter "Mkr" ärver mkr, not 6 efter "Tkr" ärver tkr."""
    t = _tva_sidor()
    t = _byt(t, "Not 6 Pågående", "Tkr\nNot 6 Pågående")
    t = _byt(t, "=== SIDA 7 ===\nNot 5", "=== SIDA 7 ===\nMkr\nNot 5")
    dok, _ = _kor(tmp_path, t)
    assert (_noten(dok, "5")["enhet"], _noten(dok, "5")["enhet_kalla"]) == ("mkr", "tidigare")
    assert (_noten(dok, "6")["enhet"], _noten(dok, "6")["enhet_kalla"]) == ("tkr", "tidigare")
    assert (_noten(dok, "3")["enhet"], _noten(dok, "3")["enhet_kalla"]) == ("tkr", "tidigare")


def test_bara_en_rad_som_enbart_anger_enheten_ar_en_enhetsrad():
    from sifferkontroll.konvertering.motor import _bara_enhet
    for rad, enhet in (("Tkr", "tkr"), ("Belopp i tkr", "tkr"), ("(Mkr)", "mkr"), ("Belopp i kr", "kr"),
                       ("Alla belopp i tkr om inget annat anges.", "tkr")):
        assert _bara_enhet(rad) == enhet, rad
    assert _bara_enhet("Banklånet om 1 250 tkr (1 400 tkr) fördelas enligt följande.") is None
    assert _bara_enhet("Inventarier skrivs av över 5 år.") is None
