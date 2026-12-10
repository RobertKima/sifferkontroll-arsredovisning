"""Issue #74: S1 stämde av Summa fordringar med en rad ovanför rubriken Fordringar och drog av Förutbetalda
kostnader och upplupna intäkter (en tillgång), så att en felsumma blev grön; fjolårskolumnen stämdes av med andra
rader. Fiktivt testbolag (HAN-REN) med påhittade belopp, inga verkliga årsredovisningar."""
from conftest import text

from sifferkontroll.kontroller.summor import KOSTNAD, kontrollera_tabell
from sifferkontroll.belopp import normalisera_namn

HAN = text("HAN-REN", "arsredovisning_2026.txt")


def _rad(namn, a, b):
    return f"{namn:<90}{a:>16}{b:>23}"


GAMMAL = "\n".join(HAN.splitlines()[99:107])
NY = "\n".join([
    "Varulager m.m.",
    _rad("Färdiga varor och handelsvaror", "450 000", "420 000"),
    _rad("Summa varulager m.m.", "450 000", "420 000"),
    "Fordringar",
    _rad("Kundfordringar", "2 100 000", "1 950 000"),
    _rad("Övriga fordringar", "80 000", "70 000"),
    _rad("Förutbetalda kostnader och upplupna intäkter", "220 000", "200 000"),
    _rad("Summa fordringar", "2 410 000", "2 220 000"),  # 2026 inplanterat 10 000 för hög
])


def _issuefallet():
    assert GAMMAL.startswith("Varulager m.m.") and GAMMAL.endswith("2 843 000")
    # Kassa och bank så att omsättningstillgångarna går ihop med rätt summa fordringar (2 400 000 / 2 220 000).
    return HAN.replace(GAMMAL, NY).replace("3 643 248              3 945 474", "7 440 248              7 628 474")


def test_felsumma_under_rubrik_avviker(kor):
    _, res = kor(_issuefallet())
    s1 = {k["kolumn"]: k for k in res["kontroller"] if k["kontroll"] == "S1" and k["text"] == "Summa fordringar"}
    assert s1[0]["status"] == "avviker" and s1[0]["differens"] == 10000
    assert s1[1]["status"] == "stammer"
    assert s1[0]["satt"] == s1[1]["satt"] == "plus"
    assert s1[0]["rader"] == s1[1]["rader"] and len(s1[0]["rader"]) == 3


def test_issuefallet_ger_bara_den_avvikelsen(kor):
    _, res = kor(_issuefallet())
    assert [(k["kontroll"], k["text"], k["kolumn"]) for k in res["kontroller"] if k["status"] == "avviker"] == [
        ("S1", "Summa fordringar", 0)]


def test_kostnad_matchar_inte_balansposter():
    for namn in ("Förutbetalda kostnader och upplupna intäkter", "Upplupna kostnader och förutbetalda intäkter"):
        assert not KOSTNAD.search(normalisera_namn(namn)), namn
    for namn in ("Övriga externa kostnader", "Personalkostnader", "Skatt på årets resultat", "Räntekostnader"):
        assert KOSTNAD.search(normalisera_namn(namn)), namn


def _tabell(rader, typ="balansrakning"):
    ut = []
    for nr, (t, text_, a, b, summaord) in enumerate(rader, 1):
        r = {"nr": nr, "sida": 1, "typ": t, "text": text_}
        if t == "belopp":
            r["summaord"] = summaord
            r["celler"] = [{"kolumn": ki, "varde": v, "osaker": False} for ki, v in enumerate((a, b)) if v is not None]
        ut.append(r)
    avsnitt = {"id": "a1", "typ": typ}
    tabell = {"id": "t1", "rader": ut, "kolumner": [{"index": 0, "namn": "2026"}, {"index": 1, "namn": "2025"}]}
    return avsnitt, tabell


def test_rad_ovanfor_rubriken_raknas_inte_med():
    # Raden ovanför rubriken råkar ge summan (300 + 100 + 200 = 600) i årets kolumn; summan av raderna under
    # rubriken (300) gör det inte. Summan avviker, och bara raderna under rubriken räknas.
    a, t = _tabell([("belopp", "Annan post", 300, 50, None),
                    ("rubrik", "Fordringar", None, None, None),
                    ("belopp", "Kundfordringar", 100, 100, None),
                    ("belopp", "Övriga fordringar", 200, 200, None),
                    ("belopp", "Summa fordringar", 600, 350, "stark")])
    ut = {k["kolumn"]: k for k in kontrollera_tabell(a, t)}
    assert ut[0]["status"] == "avviker" and ut[0]["rader"] == [3, 4]
    assert ut[1]["status"] == "avviker" and ut[1]["rader"] == [3, 4]


def test_samma_foljd_i_alla_kolumner():
    # A är 0 i årets kolumn, så A+B+C stämmer i båda kolumnerna och B+C bara i årets. A+B+C används i båda.
    a, t = _tabell([("belopp", "A", 0, 10, None),
                    ("belopp", "B", 100, 100, None),
                    ("belopp", "C", 200, 200, None),
                    ("belopp", "Summa", 300, 310, "stark")])
    ut = {k["kolumn"]: k for k in kontrollera_tabell(a, t)}
    assert ut[0]["rader"] == ut[1]["rader"] == [1, 2, 3]
    assert ut[0]["status"] == ut[1]["status"] == "stammer"


def test_olika_rader_per_kolumn_ger_avvikelse():
    # Årets kolumn stämmer bara med B+C, fjolårets bara med A+B+C. Båda följderna stämmer i en kolumn var; den
    # längre väljs för båda, och årets kolumn avviker i stället för att stämmas av med andra rader.
    a, t = _tabell([("belopp", "A", 40, 10, None),
                    ("belopp", "B", 100, 100, None),
                    ("belopp", "C", 200, 200, None),
                    ("belopp", "Summa", 300, 310, "stark")])
    ut = {k["kolumn"]: k for k in kontrollera_tabell(a, t)}
    assert ut[0]["rader"] == ut[1]["rader"] == [1, 2, 3]
    assert ut[0]["status"] == "avviker" and ut[0]["differens"] == -40
    assert ut[1]["status"] == "stammer"


def test_namn_provas_inte_i_balansrakningen():
    # Stämmer bara med sättet namn: 500 - 200 + 100 = 400 och 400 - 150 + 100 = 350.
    rader = [("belopp", "Intäkter", 500, 400, None),
             ("belopp", "Övriga externa kostnader", 200, 150, None),
             ("belopp", "Ränteintäkter", 100, 100, None),
             ("belopp", "Summa", 400, 350, "stark")]
    ut = kontrollera_tabell(*_tabell(rader, "resultatrakning"))
    assert len(ut) == 2 and all(k["status"] == "stammer" and k["satt"] == "namn" for k in ut)
    ut = kontrollera_tabell(*_tabell(rader, "balansrakning"))
    assert len(ut) == 2 and all(k["status"] != "stammer" and k.get("satt") != "namn" for k in ut)


def test_teckenbyte_ger_anmarkning():
    a, t = _tabell([("belopp", "Nettoomsättning", 500, 400, None),
                    ("belopp", "Övriga externa kostnader", 200, 150, None),
                    ("belopp", "Rörelseresultat", 300, 250, "stark")], "resultatrakning")
    ut = kontrollera_tabell(a, t)
    assert all(k["status"] == "stammer" and k["satt"] == "minus" for k in ut)
    assert all(k["anmarkning"] == "stämmer när tecknet byts på 'Övriga externa kostnader'" for k in ut)


def test_inget_teckenbyte_ingen_anmarkning():
    a, t = _tabell([("belopp", "Nettoomsättning", 500, 400, None),
                    ("belopp", "Övriga externa kostnader", -200, -150, None),
                    ("belopp", "Rörelseresultat", 300, 250, "stark")], "resultatrakning")
    ut = kontrollera_tabell(a, t)
    assert all(k["status"] == "stammer" and k["satt"] == "plus" and "anmarkning" not in k for k in ut)
