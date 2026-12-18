"""Pilotfynd 2026-12-18: "Utgående X" direkt under "Ingående X", utan förändring under året.

I en anläggningsnot utan inköp eller försäljningar är utgående anskaffningsvärden lika med ingående. Raden var
blårandig (bara i summa) medan delsumman för avskrivningarna i samma not var grön, och piloten förstod inte skillnaden.
Raden prövas nu som summa av den ingående raden (S5). Som andra summor av en enda rad blir den grön när raden är
prövad på annat sätt, här av S11 (årets ingående mot jämförelsekolumnens utgående), annars bara i summa.

Återskapat på det fiktiva testbolaget HAN-REN med påhittade belopp; inga verkliga årsredovisningar."""
from test_s8_saknas_i_fjol import HAN, HAN_FJOL, MALL, NOT6, _byt, _kor, _rad

ING, UTG = "Ingående anskaffningsvärden", "Utgående anskaffningsvärden"
HUVUD = " " * 109 + "2026" + " " * 21 + "2025"


def _not(ing_ar, utg_ar, utg_fg="400 000"):
    return ("\nNot 7 Mark\n" + HUVUD + "\n" + _rad(MALL, ING, ing_ar, "400 000") + "\n"
            + _rad(MALL, UTG, utg_ar, utg_fg) + "\n")


def _res(tmp_path, **kw):
    return _kor(tmp_path, _byt(HAN, NOT6, NOT6 + _not(**kw)), HAN_FJOL)


def _cell(res, text, belopp, kolumn=0):
    c = [b for b in res["belopp"] if b["text"] == text and b["kolumn"] == kolumn and b["belopp"] == belopp]
    assert len(c) == 1, c
    return c[0]


def _s5(res, cell):
    return [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["tabell"] == cell["tabell"]
            and k["rad"] == cell["rad"] and k["kolumn"] == cell["kolumn"]]


def test_utgaende_provas_som_summa_av_ingaende(tmp_path):
    res = _res(tmp_path, ing_ar="400 000", utg_ar="400 000")
    s5 = _s5(res, _cell(res, UTG, "400 000"))
    assert [k["status"] for k in s5] == ["stammer"], s5
    assert len(s5[0]["rader"]) == 1


def test_utgaende_blir_gron_nar_ingaende_ar_provad(tmp_path):
    """Årets ingående stämmer mot jämförelsekolumnens utgående (S11), och utgående är samma tal."""
    res = _res(tmp_path, ing_ar="400 000", utg_ar="400 000")
    assert _cell(res, ING, "400 000")["status"] == "stammer"
    assert _cell(res, UTG, "400 000")["status"] == "stammer"


def test_utgaende_blir_inte_gron_nar_ingaende_inte_stammer(tmp_path):
    """Ingående avviker mot jämförelsekolumnens utgående: att utgående upprepar den gör inte utgående grön."""
    res = _res(tmp_path, ing_ar="400 000", utg_ar="400 000", utg_fg="390 000")
    assert _cell(res, ING, "400 000")["status"] == "avviker"
    assert _cell(res, UTG, "400 000")["status"] != "stammer"


def test_utgaende_som_inte_ar_lika_ingaende_ger_ingen_gron_rad(tmp_path):
    res = _res(tmp_path, ing_ar="400 000", utg_ar="410 000")
    assert _cell(res, UTG, "410 000")["status"] != "stammer"
