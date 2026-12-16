"""Noten Skulder som avser flera poster när skulden visas före och efter ett avdrag (pilotfynd december 2026).

Noten visar bruttoskulden, drar av Förutbetalda låneomkostnader och har en namnlös summarad per block. Det är
summaraden som är beloppet i balansräkningen, och texten anger bruttot. Förut jämfördes bruttoraden med
balansradens nettobelopp (falsk avvikelse), avdragsraden saknade rad i balansräkningen (grå), och texten jämfördes
med nettot (falsk avvikelse).

Återskapat på det fiktiva testbolaget HAN-REN (se test_delnoter.py och test_flera_poster_rubrik.py), i kr. Balansräkningen
har Övriga skulder till kreditinstitut 1 000 000 (1 250 000) under Långfristiga skulder och 250 000 (250 000) under
Kortfristiga skulder. Inga verkliga årsredovisningar används."""
from test_delnoter import HAN, _byt, _kor, _rad

RAD = "Övriga skulder till kreditinstitut"
AVDRAG = "Förutbetalda låneomkostnader"


def _dok(text="Bolagets skulder till kreditinstitut om 1 262 000 kr (1 514 000 kr) redovisas under följande poster "
              "i balansräkningen.",
         lang=("1 010 000", "1 262 000"), lang_avdrag=("-10 000", "-12 000"), lang_summa=("1 000 000", "1 250 000"),
         kort=("252 000", "252 000"), kort_avdrag=("-2 000", "-2 000"), kort_summa=("250 000", "250 000")):
    t = _byt(HAN, "Långfristiga skulder\n", "Långfristiga skulder" + " " * 66 + "9\n")
    t = _byt(t, "Kortfristiga skulder\n", "Kortfristiga skulder" + " " * 66 + "9\n")
    rader = ["Not 9 Skulder som avser flera poster", text,
             " " * 96 + "2026" + " " * 21 + "2025",
             "Långfristiga skulder", _rad(RAD, *lang), _rad(AVDRAG, *lang_avdrag), _rad("", *lang_summa),
             "Kortfristiga skulder", _rad(RAD, *kort), _rad(AVDRAG, *kort_avdrag), _rad("", *kort_summa)]
    return _byt(t, "\n\nUnderskrifter", "\n\n" + "\n".join(rader) + "\n\n\nUnderskrifter")


def _not9(res, status=None):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith("Not 9")
            and (status is None or k["status"] == status)]


def _mot_texten(res):
    return [k for k in _not9(res) if "beloppet i texten" in k["text"]]


def test_brutto_och_avdrag_ger_inga_falsklarm(tmp_path):
    _, res = _kor(tmp_path, _dok(), valda={"S4"})
    assert _not9(res, "avviker") == [], _not9(res, "avviker")
    assert _not9(res, "kan_ej_kontrolleras") == [], _not9(res, "kan_ej_kontrolleras")


def test_texten_provas_mot_bruttot(tmp_path):
    _, res = _kor(tmp_path, _dok(), valda={"S4"})
    text = _mot_texten(res)
    assert sorted((k["kolumnnamn"], k["status"], k["beraknat"]) for k in text) == [
        ("2025", "stammer", 1_514_000), ("2026", "stammer", 1_262_000)], text


def test_texten_far_ange_nettot(tmp_path):
    t = _dok(text="Bolagets skulder till kreditinstitut om 1 250 000 kr (1 500 000 kr) redovisas under följande "
                  "poster i balansräkningen.")
    _, res = _kor(tmp_path, t, valda={"S4"})
    assert {k["status"] for k in _mot_texten(res)} == {"stammer"}, _mot_texten(res)


def test_texten_som_varken_ar_brutto_eller_netto_avviker_mot_bruttot(tmp_path):
    t = _dok(text="Bolagets skulder till kreditinstitut om 1 300 000 kr (1 514 000 kr) redovisas under följande "
                  "poster i balansräkningen.")
    _, res = _kor(tmp_path, t, valda={"S4"})
    fel = [k for k in _mot_texten(res) if k["status"] == "avviker"]
    assert [(k["kolumnnamn"], k["beraknat"], k["differens"]) for k in fel] == [("2026", 1_262_000, 38_000)], fel


def test_summaraden_storre_an_balansraden_avviker(tmp_path):
    t = _dok(lang=("1 110 000", "1 262 000"), lang_summa=("1 100 000", "1 250 000"),
             text="Bolagets skulder till kreditinstitut om 1 362 000 kr (1 514 000 kr) redovisas under följande "
                  "poster i balansräkningen.")
    _, res = _kor(tmp_path, t, valda={"S4"})
    fel = _not9(res, "avviker")
    assert len(fel) == 1, fel
    assert fel[0]["kolumnnamn"] == "2026" and fel[0]["angivet"] == 1_100_000 and fel[0]["differens"] == 100_000
    assert "efter avdrag" in fel[0]["text"], fel[0]["text"]


def test_summarad_som_inte_stammer_med_raderna_provar_raderna_som_forut(tmp_path):
    # Summaraden är inte bruttot minus avdraget: blocket läses inte som brutto och avdrag, och bruttoraden prövas
    # som förut mot balansraden.
    t = _dok(lang_avdrag=("-5 000", "-12 000"))
    _, res = _kor(tmp_path, t, valda={"S4"})
    fel = [k for k in _not9(res, "avviker") if k["text"].startswith(f"Not 9: {RAD}")]
    assert [(k["kolumnnamn"], k["angivet"]) for k in fel] == [("2026", 1_010_000)], fel



def test_terminalen_sager_fjolarets_arsredovisning_for_s8():
    # Issue #93: en avvikelse mot fjolåret är ingen uträkning, och terminalen säger det som Excel-rapporten.
    from sifferkontroll.__main__ import sammanfattning
    k = {"kontroll": "S8", "status": "avviker", "text": "Nettoomsättning", "kolumnnamn": "2025", "angivet": 100,
         "beraknat": 90, "differens": 10, "fjolar": {"text": "Nettoomsättning", "sida": 3}, "sida": 3}
    s = {"belopp_totalt": 1, "belopp_provade": 0, "belopp_bara_i_summa": 0, "belopp_avprickade": 0,
         "belopp_avviker": 1, "belopp_ej_kontrollerade": 0}
    ut = sammanfattning({"kalla": "ar.pdf"}, {"sammanfattning": s, "kontroller": [k]})
    assert "i fjolårets årsredovisning 90" in ut and "beräknat" not in ut, ut
