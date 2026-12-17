"""Fyra layouter som lämnade belopp okontrollerade i verkliga årsredovisningar (mätt på testbanken, 0.4.13):

1. Skattenoten: Skatt på årets resultat är summan av aktuell och uppskjuten skatt, och avstämningen slutar i
   Redovisad skattekostnad. Ingen av raderna heter Summa.
2. Kassaflödesanalysen: en lång mellanrubrik ("Justering för poster som inte ingår i kassaflödet, mm") delade
   tabellen, så delsumman under den saknade sina första rader.
3. Resultatdispositionen: summan står med bara enheten som text ("kronor"), och första raden heter Balanserade
   vinstmedel.
4. Eget kapital-tabellens kolumn Fritt eget kapital när balansräkningens summa under rubriken saknar namn.

Påhittade belopp på det fiktiva testbolaget HAN-REN; inga verkliga årsredovisningar används."""
import pytest
from conftest import text

from sifferkontroll.konvertering.motor import summaord
from sifferkontroll.kontroller.summor import kontrollera_tabell

HAN = text("HAN-REN", "arsredovisning_2026.txt")

SKATT = [("Aktuell skatt", -410, -300), ("Förändring uppskjuten skatt", -57, -15),
         ("Skatt på årets resultat", -467, -315), ("Redovisat resultat före skatt", 2200, 1500),
         ("Skatt beräknad enligt gällande skattesats", -453, -309), ("Skatteeffekt av ej avdragsgilla kostnader", -9, -6),
         ("Skatteeffekt av ej skattepliktiga intäkter", 3, 0), ("Övrig justering", -8, 0),
         ("Redovisad skattekostnad", -467, -315)]


def _tabell(typ, rader, andra=None):
    ut = []
    for nr, (namn, a, b) in enumerate(rader, 1):
        a = (andra or {}).get(namn, a)
        ut.append({"nr": nr, "sida": 1, "radnr": nr, "typ": "belopp", "text": namn, "not": None,
                   "summaord": summaord(namn),
                   "celler": [{"kolumn": 0, "text": str(a), "varde": a, "osaker": False},
                              {"kolumn": 1, "text": str(b), "varde": b, "osaker": False}]})
    tabell = {"id": "t1", "rubrik": None, "not": 7, "enhet": "kr", "notkolumn": False,
              "kolumner": [{"index": 0, "namn": "2026"}, {"index": 1, "namn": "2025"}], "rader": ut}
    avsnitt = {"id": "a1", "typ": typ, "rubrik": None, "sidor": [1]}
    return {(k["text"], k["kolumn"]): k for k in kontrollera_tabell(avsnitt, tabell, kontroll="S5")}


def test_skattenotens_summor_stams_av():
    k = _tabell("noter", SKATT)
    for namn, antal in (("Skatt på årets resultat", 2), ("Redovisad skattekostnad", 4)):
        for ki in (0, 1):
            assert k[(namn, ki)]["status"] == "stammer", k[(namn, ki)]
            assert len(k[(namn, ki)]["rader"]) == antal


@pytest.mark.parametrize("rad, summa", [("Aktuell skatt", "Skatt på årets resultat"),
                                        ("Övrig justering", "Redovisad skattekostnad")])
def test_fel_i_skattenoten_avviker(rad, summa):
    k = _tabell("noter", SKATT, {rad: dict((n, a) for n, a, _ in SKATT)[rad] - 100})
    assert k[(summa, 0)]["status"] == "avviker"
    assert k[(summa, 1)]["status"] == "stammer"


def test_skatt_pa_arets_resultat_ar_en_post_utanfor_noterna():
    assert summaord("Skatt på årets resultat") is None
    assert not [x for x in _tabell("resultatrakning", SKATT) if x[0] == "Skatt på årets resultat"]


def _rad(namn, a, b):
    return f"{namn:<95}{a:>10}{b:>24}\n"


KASSAFLODE = ("Kassaflödesanalys\n"
              "Belopp i kr                                                                                           2026                    2025\n"
              "Den löpande verksamheten\n"
              + _rad("Rörelseresultat", "2 000", "1 800")
              + "Justering för poster som inte ingår i kassaflödet, mm\n"
              + _rad("- Avskrivningar", "500", "480")
              + _rad("Erhållen ränta", "40", "30")
              + _rad("Erlagd ränta", "-300", "-310")
              + _rad("", "{SUMMA}", "2 000")
              + _rad("Ökning/minskning kundfordringar", "-140", "100")
              + _rad("Kassaflöde från den löpande verksamheten", "2 100", "2 100")
              + "\n")


def _med_kassaflode(kor, summa):
    start = HAN.index("\nNoter\nBelopp") if "\nNoter\nBelopp" in HAN else HAN.rindex("\nNoter\n")
    dok, res = kor(HAN[:start + 1] + KASSAFLODE.replace("{SUMMA}", summa) + HAN[start + 1:])
    (a,) = [a for a in dok["avsnitt"] if a["typ"] == "kassaflodesanalys"]
    return a, [k for k in res["kontroller"] if k["avsnitt"] == a["id"]]


def test_mellanrubrik_delar_inte_kassaflodesanalysen(kor):
    a, k = _med_kassaflode(kor, "2 240")
    assert len(a["tabeller"]) == 1
    delsumma = [x for x in k if x["text"].startswith("Delsumma utan namn")]  # issue #119
    assert len(delsumma) == 2 and all(x["status"] == "stammer" and len(x["rader"]) == 4 for x in delsumma), delsumma


def test_fel_delsumma_i_kassaflodesanalysen_avviker(kor):
    _, k = _med_kassaflode(kor, "2 340")
    assert [x["status"] for x in k if x["text"].startswith("Delsumma utan namn") and x["kolumn"] == 0] == ["avviker"]


DISP = HAN[HAN.index("Balanserat resultat   ", HAN.index("\nResultatdisposition\nStyrelsen")):HAN.index("Styrelsen anser")]


def _disposition(kor, summa="5 786 248"):
    ny = (f"{'Balanserade vinstmedel':<120}{'5 265 474':>18}\n{'Årets resultat':<120}{'520 774':>18}\n"
          f"{'kronor':<120}{summa:>18}\ndisponeras så att\n{'till aktieägarna utdelas':<120}{'450 000':>18}\n"
          f"{'i ny räkning överförs':<120}{'5 336 248':>18}\n{'kronor':<120}{'5 786 248':>18}\n")
    assert DISP in HAN
    _, res = kor(HAN.replace(DISP, ny, 1))
    return {k["text"]: k["status"] for k in res["kontroller"] if k["kontroll"] == "S7"}


def test_disposition_med_kronor_som_summarad(kor):
    s7 = _disposition(kor)
    assert s7 == {"Balanserade vinstmedel mot balansräkningen": "stammer", "Årets resultat mot balansräkningen": "stammer",
                  "Summa till förfogande": "stammer", "Summa disponerat": "stammer",
                  "Disponerat belopp = summa till förfogande": "stammer"}, s7


def test_fel_summa_i_disposition_med_kronor_avviker(kor):
    s7 = _disposition(kor, "5 796 248")
    assert s7["Summa till förfogande"] == "avviker"


EK = HAN[HAN.index("Belopp i kr", HAN.index("\nFörändringar i eget kapital\n")):HAN.index("\nResultatdisposition\nStyrelsen") + 1]
BR_SUMMA = "Summa fritt eget kapital"


def _ekrad(namn, *v):
    return f"{namn:<50}" + "".join(f"{x:>24}" for x in v) + "\n"


def _fritt_ek(kor, utgang="5 786 248"):
    ny = (_ekrad("Belopp i kr", "Aktiekapital", "Fritt eget kapital", "Summa eget kapital")
          + _ekrad("Belopp vid årets ingång", "100 000", "5 665 474", "5 765 474")
          + _ekrad("Utdelning", "", "-400 000", "-400 000")
          + _ekrad("Årets resultat", "", "520 774", "520 774")
          + _ekrad("Belopp vid årets utgång", "100 000", utgang, "5 886 248") + "\n")
    assert EK in HAN and HAN.count(BR_SUMMA) == 1
    _, res = kor(HAN.replace(EK, ny, 1).replace(BR_SUMMA, " " * len(BR_SUMMA), 1))
    return [k for k in res["kontroller"] if k["kontroll"] == "S3" and k["text"] == "Belopp vid årets utgång"
            and k.get("kolumnnamn") == "Fritt eget kapital"]


def test_kolumnen_fritt_eget_kapital_mot_summa_utan_namn(kor):
    k = _fritt_ek(kor)
    assert [x["status"] for x in k] == ["stammer"], k


def test_fel_i_kolumnen_fritt_eget_kapital_avviker(kor):
    k = _fritt_ek(kor, "5 786 348")
    assert [x["status"] for x in k] == ["avviker"], k
