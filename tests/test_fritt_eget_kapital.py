"""Issue #81: Summa fritt eget kapital prövas mot alla poster under Fritt eget kapital, inte mot en delmängd.
Påhittade belopp på det fiktiva testbolaget HAN-REN; den ursprungliga eget kapital-raden byts mot varianten."""
import pytest
from conftest import text

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BAS = ('Balanserat resultat                                                                                 5 265 474               5 197 104\nÅrets resultat                                                                                        520 774                 468 370\nSumma fritt eget kapital                                                                            5 786 248               5 665 474\nSumma eget kapital                                                                                  5 886 248               5 765 474\n')


def _rad(namn, a, b):
    return f"{namn:<95}{a:>10}{b:>24}\n"


def _ek(poster, bundet=100_000, fjol_bundet=100_000):
    """Raderna Fritt eget kapital: poster = [(namn, i år, fjolår)], summor räknas ut och skrivs med tusentalsmellanrum."""
    def f(n):
        return f"{n:,}".replace(",", " ").replace("-", "-")
    a = sum(p[1] for p in poster)
    b = sum(p[2] for p in poster)
    ut = "".join(_rad(n, f(x), f(y)) for n, x, y in poster)
    ut += _rad("Summa fritt eget kapital", f(a), f(b))
    ut += _rad("Summa eget kapital", f(a + bundet), f(b + fjol_bundet))
    return ut


def _s1(kor, ny, **kw):
    assert BAS in HAN
    _, res = kor(HAN.replace(BAS, ny, 1))
    return [k for k in res["kontroller"] if k["kontroll"] == "S1" and k["text"] == "Summa fritt eget kapital"], res


def _alla_stammer(kor, ny, antal_rader):
    s1, res = _s1(kor, ny)
    assert s1 and all(k["status"] == "stammer" for k in s1), s1
    assert all(len(k["rader"]) == antal_rader for k in s1), [k["rader"] for k in s1]
    # Raderna i eget kapital ska stämma; totalsumman för skulder och eget kapital rörs av testdatan och prövas inte.
    assert not [k for k in res["kontroller"] if k["status"] == "avviker" and k["kontroll"] == "S1"
                and "eget kapital" in k["text"].lower() and "skulder" not in k["text"].lower()]


def test_grundfallet_summerar_bada_posterna(kor):
    _alla_stammer(kor, BAS, 2)


def test_balanserat_resultat_negativt_med_minus(kor):
    _alla_stammer(kor, _ek([("Balanserat resultat", -1_000_000, -900_000), ("Årets resultat", 520_774, 468_370)]), 2)


def test_balanserat_resultat_negativt_med_parentes(kor):
    ny = _ek([("Balanserat resultat", -1_000_000, -900_000), ("Årets resultat", 520_774, 468_370)])
    ny = ny.replace("-1 000 000", "(1 000 000)").replace("-900 000", "(900 000)").replace("-479 226", "(479 226)") \
        .replace("-431 630", "(431 630)").replace("-379 226", "(379 226)").replace("-331 630", "(331 630)")
    _alla_stammer(kor, ny, 2)


@pytest.mark.parametrize("namn", ["Balanserad vinst eller förlust", "Balanserat resultat inkl. årets resultat",
                                  "Balanserade vinstmedel"])
def test_balanserat_resultat_med_annat_namn(kor, namn):
    _alla_stammer(kor, _ek([(namn, 5_265_474, 5_197_104), ("Årets resultat", 520_774, 468_370)]), 2)


@pytest.mark.parametrize("post", ["Överkursfond", "Fond för verkligt värde"])
def test_fond_forst_ingar_i_summan(kor, post):
    _alla_stammer(kor, _ek([(post, 200_000, 200_000), ("Balanserat resultat", 5_265_474, 5_197_104),
                            ("Årets resultat", 520_774, 468_370)]), 3)


def test_arets_resultat_lika_stort_som_balanserat_resultat(kor):
    # Tidigare räknades Årets resultat som summa av raden ovanför och Summa fritt EK prövades mot den ensam.
    _alla_stammer(kor, _ek([("Balanserat resultat", 520_774, 468_370), ("Årets resultat", 520_774, 468_370)]), 2)


def test_arets_resultat_med_motsatt_tecken_mot_balanserat_resultat(kor):
    _alla_stammer(kor, _ek([("Balanserat resultat", -520_774, -468_370), ("Årets resultat", 520_774, 468_370)]), 2)


def test_arets_resultat_negativt_och_summan_mindre_an_balanserat(kor):
    _alla_stammer(kor, _ek([("Balanserat resultat", 1_000_000, 900_000), ("Årets resultat", -1_500_000, -100_000)]), 2)


def test_rubriken_fritt_eget_kapital_saknas(kor):
    ny = _ek([("Balanserat resultat", 520_774, 468_370), ("Årets resultat", 520_774, 468_370)])
    ar = HAN.replace(BAS, ny, 1).replace("Fritt eget kapital\n", "", 1)
    assert ar != HAN.replace(BAS, ny, 1)
    _, res = kor(ar)
    s1 = [k for k in res["kontroller"] if k["kontroll"] == "S1" and k["text"] == "Summa fritt eget kapital"]
    assert s1 and all(k["status"] in ("stammer", "kan_ej_kontrolleras") for k in s1), s1
    assert all(k.get("orsak") for k in s1 if k["status"] == "kan_ej_kontrolleras")


def test_fel_summa_avviker_mot_bada_posterna(kor):
    ny = BAS.replace("5 786 248", "5 786 000")
    s1, _ = _s1(kor, ny)
    fel = [k for k in s1 if k["status"] == "avviker"]
    assert len(fel) == 1 and fel[0]["differens"] == -248 and len(fel[0]["rader"]) == 2
