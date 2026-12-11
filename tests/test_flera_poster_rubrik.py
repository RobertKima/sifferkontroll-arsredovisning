"""Issue #85: noten Skulder som avser flera poster när radnamnet står under två rubriker i balansräkningen.

Återskapat på det fiktiva testbolaget HAN-REN (se test_delnoter.py), i kr. Som i issuen står notnumret 9 på
rubrikraderna Långfristiga skulder och Kortfristiga skulder i balansräkningen, och notens två summarader är
namnlösa. Raden Övriga skulder till kreditinstitut står under båda rubrikerna: 1 000 000 (i fjol 1 250 000) under
Långfristiga skulder och 250 000 (250 000) under Kortfristiga skulder. Inga verkliga årsredovisningar används."""
from test_delnoter import HAN, _byt, _kor, _rad

NOT9 = ["Not 9 Skulder som avser flera poster",
        "Bolagets banklån om 1 250 000 kr (1 500 000 kr) redovisas under följande poster i balansräkningen.",
        "                                                                                                2026"
        "                     2025",
        "Långfristiga skulder",
        "{lang}",
        "{lang_summa}",
        "Kortfristiga skulder",
        "{kort}",
        "{kort_summa}"]


def _dok(lang="1 000 000", kort="250 000"):
    t = _byt(HAN, "Långfristiga skulder\n", "Långfristiga skulder" + " " * 66 + "9\n")
    t = _byt(t, "Kortfristiga skulder\n", "Kortfristiga skulder" + " " * 66 + "9\n")
    rad = "Övriga skulder till kreditinstitut"
    ny = "\n".join(NOT9).format(
        lang=_rad(rad, lang, "1 250 000"), lang_summa=_rad("", lang, "1 250 000"),
        kort=_rad(rad, kort, "250 000"), kort_summa=_rad("", kort, "250 000"))
    return _byt(t, "\n\nUnderskrifter", "\n\n" + ny + "\n\n\nUnderskrifter")


def _s4(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith("Not 9: Övriga")]


def _avv(res):
    return [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_rubrikparning_lika_belopp_ar_inte_grat_med_fel_orsak(tmp_path):
    # Noten är lika med sina rader: som förut ger det inget resultat (S4 gör aldrig noten grön av likhet), men
    # raden saknas inte längre i balansräkningen.
    _, res = _kor(tmp_path, _dok(), valda={"S4"})
    assert _s4(res) == [], _s4(res)
    assert not [k for k in res["kontroller"] if "ingen rad som heter" in (k.get("orsak") or "")]


def test_rubrikparning_storre_belopp_avviker_mot_raden_under_samma_rubrik(tmp_path):
    _, res = _kor(tmp_path, _dok(lang="1 100 000"))
    fel = [k for k in _avv(res) if k["text"].startswith("Not 9: Övriga")]  # inte texten mot summan
    assert len(fel) == 1, fel
    assert fel[0]["kolumnnamn"] == "2026" and fel[0]["differens"] == 100_000
    assert "Långfristiga skulder" in fel[0]["orsak"], fel[0]["orsak"]


def test_rubrik_utan_par_sager_att_raden_finns_flera_gonger(tmp_path):
    t = _dok().replace("Långfristiga skulder\n" + _rad("Övriga skulder till kreditinstitut", "1 000 000",
                                                       "1 250 000"), "Övriga skulder\n"
                       + _rad("Övriga skulder till kreditinstitut", "1 000 000", "1 250 000"))
    assert "Not 9" in t
    _, res = _kor(tmp_path, t, valda={"S4"})
    skal = {k.get("orsak") for k in res["kontroller"] if k["kontroll"] == "S4" and k["status"] == "kan_ej_kontrolleras"
            and k["text"].startswith("Not 9: Övriga")}
    assert skal and all("står 2 gånger i balansräkningen" in x for x in skal), skal
