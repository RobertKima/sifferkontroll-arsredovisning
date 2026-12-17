"""Issue #110: S3 och S7 jämför tabeller i olika enheter. När räkningens enhet inte står vid tabellen utan är ärvd
från årsredovisningen (`enhet_kalla` "dokument") är den ingen uppgift om tabellen (#25). Stämmer beloppen om räkningen
står i en annan enhet blir kontrollen grå med skälet, inte röd; är de fel i varje enhet avviker den som förut.

Allt är påhittat: det fiktiva testbolaget HAN-REN. Årsredovisningen säger att beloppen står i tusentals kronor,
resultat- och balansräkningen har ingen egen enhetsrad, medan eget kapital-tabellen ("Belopp i kr") och dispositionen
("vinstmedel (kr)") anger kronor."""
import re

from conftest import text
from test_disposition_enhet import _byt, _fel_i_dispositionen, _kor, _till_tkr

HAN = text("HAN-REN", "arsredovisning_2026.txt")
RAKNINGAR = ("=== SIDA 3 ===\nResultaträkning\n", "=== SIDA 4 ===\nBalansräkning\n", "=== SIDA 5 ===\nBalansräkning\n")


def _utan_enhet_i_rakningarna(t):
    """Årsredovisningen säger tkr, och räkningarna tappar "Belopp i kr" (kolumnerna står kvar)."""
    t = _byt(t, "redovisas alla belopp i hela kronor (kr).", "redovisas alla belopp i tusentals kronor (tkr).")
    for sida in RAKNINGAR:
        i = t.index(sida) + len(sida)
        assert t.startswith("Belopp i kr", i), sida
        t = t[:i] + " " * len("Belopp i kr") + t[i + len("Belopp i kr"):]
    return t


def _s3_s7(res):
    return [k for k in res["kontroller"] if k["kontroll"] in ("S3", "S7")]


def _rakningarnas_kalla(dok):
    return {(a["typ"], t["enhet"], t["enhet_kalla"]) for a in dok["avsnitt"]
            if a["typ"] in ("resultatrakning", "balansrakning") for t in a["tabeller"]}


def test_arvd_enhet_som_inte_stammer_ger_gratt_med_skal(tmp_path):
    """Räkningarna står i kronor men ärver tkr: eget kapital-tabellen och dispositionen (kr) mot balansräkningen
    stämmer bara om balansräkningen står i kr. Grått med skälet, inget rött."""
    dok, res = _kor(tmp_path, _utan_enhet_i_rakningarna(HAN))
    assert _rakningarnas_kalla(dok) == {("resultatrakning", "tkr", "dokument"), ("balansrakning", "tkr", "dokument")}
    s3s7 = _s3_s7(res)
    assert not [k for k in s3s7 if k["status"] == "avviker"], [k for k in s3s7 if k["status"] == "avviker"]
    gra = [k for k in s3s7 if k["status"] == "kan_ej_kontrolleras" and "enheten i balansräkningen" in k["orsak"]]
    assert {k["kontroll"] for k in gra} == {"S3", "S7"}, gra
    s7 = next(k for k in gra if k["kontroll"] == "S7")
    assert s7["orsak"] == ("enheten i balansräkningen går inte att fastställa: den står inte vid tabellen, och "
                           "årsredovisningens tkr skiljer sig från dispositionens kr; beloppen stämmer om "
                           "balansräkningen står i kr")


def test_rakningar_med_samma_arvda_enhet_stammer_mot_varandra(tmp_path):
    """Årets resultat i balansräkningen mot resultaträkningen: båda ärver tkr, samma enhet, ingen ändring."""
    _, res = _kor(tmp_path, _utan_enhet_i_rakningarna(HAN))
    k = [x for x in res["kontroller"] if x["text"] == "Årets resultat i balansräkningen mot resultaträkningen"]
    assert k and {x["status"] for x in k} == {"stammer"}, k


def test_arvd_enhet_som_stammer_efter_omrakning_ar_gron_som_forut(tmp_path):
    """Räkningarna står verkligen i tkr utan egen enhetsrad, dispositionen och eget kapital-tabellen i kr: omräkningen
    stämmer och kontrollerna är gröna som före #110."""
    t = _till_tkr(_utan_enhet_i_rakningarna(HAN), behall=(r"Resultatdisposition\n", r"Förändringar i eget kapital\n"))
    # _till_tkr byter också eget kapital-tabellens "Belopp i kr"; tabellen står kvar i kronor
    t = _byt(t, "Förändringar i eget kapital\nBelopp i tkr", "Förändringar i eget kapital\nBelopp i kr ")
    dok, res = _kor(tmp_path, t)
    assert _rakningarnas_kalla(dok) == {("resultatrakning", "tkr", "dokument"), ("balansrakning", "tkr", "dokument")}
    s7 = [k for k in res["kontroller"] if k["kontroll"] == "S7" and k["text"].endswith("mot balansräkningen")]
    assert s7 and {k["status"] for k in s7} == {"stammer"}, s7
    assert all(k.get("enhetsbyte") == "kr mot tkr" for k in s7)
    assert not [k for k in _s3_s7(res) if k["status"] != "stammer"], [k for k in _s3_s7(res) if k["status"] != "stammer"]


def test_arvd_enhet_och_fel_i_varje_enhet_avviker(tmp_path):
    """Dispositionens årets resultat 100 000 för högt: fel både i kr och i tkr. Rött som förut."""
    _, res = _kor(tmp_path, _fel_i_dispositionen(_utan_enhet_i_rakningarna(HAN)))
    fel = [k for k in res["kontroller"] if k["kontroll"] == "S7" and k["status"] == "avviker"]
    assert [k["text"] for k in fel] == ["Årets resultat mot balansräkningen"], fel


def test_samma_enhet_planterat_fel_ar_rott(tmp_path):
    """Allt i kronor (ingen ärvd enhet som skiljer): ett fel i dispositionen är rött som förut."""
    _, res = _kor(tmp_path, _fel_i_dispositionen(HAN))
    assert [k["text"] for k in res["kontroller"] if k["kontroll"] == "S7" and k["status"] == "avviker"] == [
        "Årets resultat mot balansräkningen"]


def test_angivna_olika_enheter_raknas_om_som_forut(tmp_path):
    """Båda enheterna står vid tabellerna (dispositionen kr, balansräkningen "Belopp i tkr"): omräkning, inget grått."""
    _, res = _kor(tmp_path, _till_tkr(HAN))
    s7 = [k for k in res["kontroller"] if k["kontroll"] == "S7" and k["text"].endswith("mot balansräkningen")]
    assert s7 and {k["status"] for k in s7} == {"stammer"}
    assert not [k for k in _s3_s7(res) if "går inte att fastställa: den står inte vid tabellen" in (k.get("orsak") or "")]
