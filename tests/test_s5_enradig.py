"""Issue #1: en not med en enda post och en summarad "summerar sig själv". Det är ingen avstämning och får inte göra
beloppen gröna. En summa vars enda rad själv är en kontrollerad delsumma (Redovisat värde = Utgående
anskaffningsvärden) är däremot en riktig kontroll och står kvar. Fiktiva testbolag, inga verkliga årsredovisningar."""
from conftest import text

HAN = text("HAN-REN", "arsredovisning_2026.txt")
HOL = text("HOL-REN", "arsredovisning_2026.txt")

NOT5 = "Företagsinteckningar                                                                                   3 000 000                3 000 000"
SUMMA5 = "Summa ställda säkerheter                                                                               3 000 000                3 000 000"


def _med_summa(t):
    assert NOT5 in t
    return t.replace(NOT5, NOT5 + "\n" + SUMMA5, 1)


def _belopp(res, radtext):
    return [b for b in res["belopp"] if b["text"] == radtext]


def test_enradig_not_med_summa_ger_s5_som_stammer(kor):
    """Issue #90: en Summa-rad direkt under notens enda rad prövas mot raden (förut ingen kontroll alls)."""
    _, res = kor(_med_summa(HAN))
    s5 = [k for k in res["kontroller"] if k["kontroll"] == "S5"
          and k["text"] in ("Summa ställda säkerheter", "Företagsinteckningar")]
    assert [(k["text"], k["status"], len(k["rader"])) for k in s5] == [("Summa ställda säkerheter", "stammer", 1)] * 2


def test_enradig_not_med_summa_blir_inte_gron(kor):
    """Summan av en enda rad prövar inget mot något annat: beloppen blir bara i summa, inte gröna (issue #1). Förut
    gråa; med issue #90 blåa, eftersom summan nu prövas."""
    _, res = kor(_med_summa(HAN))
    for radtext in ("Företagsinteckningar", "Summa ställda säkerheter"):
        b = _belopp(res, radtext)
        assert len(b) == 2 and all(x["status"] == "bara_i_summa" for x in b), b


def test_enradig_not_ger_inga_nya_larm(kor):
    _, ren = kor(HAN)
    _, res = kor(_med_summa(HAN), namn="b.txt")
    larm = lambda r: sorted((k["kontroll"], k["text"], k["status"]) for k in r["kontroller"] if k["status"] != "stammer")
    assert larm(res) == larm(ren)


def test_summa_av_en_kontrollerad_delsumma_kontrolleras_fortfarande(kor):
    _, res = kor(HOL)
    s5 = [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["text"] == "Redovisat värde"]
    assert len(s5) == 2 and all(k["status"] == "stammer" for k in s5), s5
    assert all(b["status"] == "stammer" for b in _belopp(res, "Redovisat värde"))


def test_s1_med_en_rad_ar_oforandrad(kor):
    """Bara noterna (S5) ändras: en summa med en rad i balansräkningen (Summa kassa och bank) kontrolleras som förut."""
    _, res = kor(HAN)
    s1 = [k for k in res["kontroller"] if k["kontroll"] == "S1" and k["text"] == "Summa kassa och bank"]
    assert s1 and all(k["status"] == "stammer" and len(k["rader"]) == 1 for k in s1)
