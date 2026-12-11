"""Issue #83: en post som hänvisar till två noter där ingen summarad har beloppet. Har en och bara en av noterna en
summarad med postens namn ("Summa" och postens namn räknas också) jämförs posten mot den raden, och en skillnad blir
avviker. Annars förblir resultatet kan ej kontrolleras. Återskapat på det fiktiva testbolaget HAN-REN: raden
Handelsvaror (-12 536 000, -11 574 000) hänvisar till not 5 och 6. Inga verkliga årsredovisningar används."""
from test_delnoter import HAN, _byt, _kor, _rad

POST_NOT = "Handelsvaror" + " " * 76 + "5, 6" + " " * 5 + "-12 536 000              -11 574 000"
HUVUD = " " * 109 + "2026" + " " * 21 + "2025"

def _dok(not5, not6):
    """HAN-REN där Handelsvaror hänvisar till not 5 och 6, och not 5 och 6 byts mot not5 och not6."""
    rad = next(r for r in HAN.splitlines() if r.startswith("Handelsvaror") and "-12 536 000" in r)
    t = _byt(HAN, rad, POST_NOT)
    i = t.index("Not 5 Ställda säkerheter")
    return t[:i] + not5 + "\n\n" + not6 + t[t.index("\n\nUnderskrifter"):]


def _not5(summa_ar, summa_fjol):
    return "\n".join(["Not 5 Handelsvaror", HUVUD,
                      _rad("Inköp av material", "9 000 000", "8 500 000"),
                      _rad("Legoarbeten", "3 636 000", "3 074 000"),
                      _rad("Summa handelsvaror", summa_ar, summa_fjol)])


NOT6_UTAN = "\n".join(["Not 6 Operationella leasingavtal", HUVUD,
                       _rad("Framtida leasingavgifter", "100 000", "100 000")])


def _s4(res, kolumn):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4" and "Handelsvaror" in k["text"]
            and k.get("kolumnnamn") == kolumn]


def _post(res, kolumn):
    s = _s4(res, kolumn)
    assert len(s) == 1, s
    return s[0]


def test_avvikelse_i_arets_kolumn_ar_avviker(tmp_path):
    _, res = _kor(tmp_path, _dok(_not5("12 636 000", "11 574 000"), NOT6_UTAN), valda={"S4"})
    k = _post(res, "2026")
    assert k["status"] == "avviker" and k["angivet"] == 12_636_000 and k["differens"] != 0, k


def test_jamforelsearet_stammer(tmp_path):
    _, res = _kor(tmp_path, _dok(_not5("12 636 000", "11 574 000"), NOT6_UTAN), valda={"S4"})
    assert _post(res, "2025")["status"] == "stammer"


def test_bada_aren_stammer_nar_noten_stammer(tmp_path):
    _, res = _kor(tmp_path, _dok(_not5("12 536 000", "11 574 000"), NOT6_UTAN), valda={"S4"})
    assert [_post(res, "2026")["status"], _post(res, "2025")["status"]] == ["stammer", "stammer"]


def test_tva_noter_med_summarad_med_postens_namn_forblir_grona(tmp_path):
    not6 = "\n".join(["Not 6 Operationella leasingavtal", HUVUD,
                      _rad("Framtida leasingavgifter", "100 000", "100 000"),
                      _rad("Summa handelsvaror", "150 000", "150 000")])
    _, res = _kor(tmp_path, _dok(_not5("12 636 000", "11 574 000"), not6), valda={"S4"})
    k = _post(res, "2026")
    assert k["status"] == "kan_ej_kontrolleras" and "ingen av dem har en summarad med beloppet" in k["orsak"], k
