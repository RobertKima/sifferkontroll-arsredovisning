"""S1–S7: noll falska larm på rena årsredovisningar i alla format, och varje planterat fel hittas."""
import pytest
from conftest import MIN_AVPRICKNING, RENA, avprickning, text
from varianter import VARIANTER, plantera


def _avvikelser(res):
    return [k for k in res["kontroller"] if k["status"] == "avviker"]


def _kan_ej(res):
    return [k for k in res["kontroller"] if k["status"] == "kan_ej_kontrolleras"]


@pytest.mark.parametrize("bolag,fil", RENA)
def test_rena_ger_inga_larm(bolag, fil, kor):
    _, res = kor(text(bolag, fil))
    assert _avvikelser(res) == []
    assert _kan_ej(res) == []
    assert avprickning(res) >= MIN_AVPRICKNING, f"avprickning {avprickning(res):.1%}"


@pytest.mark.parametrize("variant", sorted(VARIANTER))
@pytest.mark.parametrize("bolag,fil", RENA)
def test_varianter_ger_inga_larm_och_samma_avprickning(bolag, fil, variant, kor):
    t = text(bolag, fil)
    _, bas = kor(t)
    _, res = kor(VARIANTER[variant](t))
    assert _avvikelser(res) == [], [(k["text"], k["angivet"], k.get("beraknat")) for k in _avvikelser(res)]
    assert _kan_ej(res) == [], [(k["text"], k["orsak"]) for k in _kan_ej(res)]
    tillagg = 2 if variant == "tankstreck" else 0
    assert res["sammanfattning"]["belopp_avprickade"] == bas["sammanfattning"]["belopp_avprickade"] + tillagg


def test_testpaketets_planterade_fel(kor):
    _, res = kor(text("k2-testpaket", "arsredovisning_2026.txt"))
    fel = _avvikelser(res)
    assert [(k["kontroll"], k["text"], k["angivet"], k["beraknat"]) for k in fel] == [
        ("S1", "Summa rörelsekostnader", -7760000, -7770000),
        # Hänvisning till not 2, som saknas: ett fel i årsredovisningen (beslut 2026-12-10).
        ("S4", "Personalkostnader mot not 2", -2300000, None), ("S4", "Personalkostnader mot not 2", -2150000, None),
        ("S6", "Flerårsöversikt: Nettoomsättning mot resultaträkningen", 8540, 8450),
        ("S6", "Soliditet (%) räknad ur balansräkningen", 47.6, 58.0)]
    folj = next(k for k in res["kontroller"] if k["text"] == "Rörelseresultat" and k["kolumn"] == 0)
    assert folj["status"] == "stammer" and folj["foljd_av"]


# (etikett, kolumn, ändring, förekomst) -> förväntade avvikelser [(kontroll, rad, kolumn)]
PLANTERADE = [
    (("Kundfordringar", 0, 1000, 1), [("S1", "Summa kortfristiga fordringar", 0)]),
    (("Summa omsättningstillgångar", 1, -5000, 1), [("S1", "Summa omsättningstillgångar", 1)]),
    (("SUMMA TILLGÅNGAR", 0, 100, 1), [("S1", "SUMMA TILLGÅNGAR", 0), ("S2", "Balansräkningen går ihop", 0)]),
    (("Leverantörsskulder", 1, -20000, 1), [("S1", "Summa kortfristiga skulder", 1)]),
    (("Övriga externa kostnader", 0, -3000, 1), [("S1", "Summa rörelsekostnader", 0)]),
    (("Årets resultat", 0, 10, 1), None),  # första förekomsten är i eget kapital-tabellen; avgörs nedan
    (("Utgående anskaffningsvärden", 0, 50000, 1), [("S5", "Utgående anskaffningsvärden", 0)]),
    (("Belopp vid årets utgång", 0, 1000, 1), [("S1", "Belopp vid årets utgång", 0),
                                               ("S3", "Belopp vid årets utgång: Totalt = summan av kolumnerna", 3),
                                               ("S3", "Belopp vid årets utgång", 0)]),
]


@pytest.mark.parametrize("plant,vantat", PLANTERADE[:5] + PLANTERADE[6:])
@pytest.mark.parametrize("bolag", ["k2-testpaket", "FAS-REN", "HOL-REN"])
def test_planterade_fel_hittas(bolag, plant, vantat, kor):
    fil = "fg_arsredovisning_2025.txt" if bolag == "k2-testpaket" else "arsredovisning_2026.txt"
    t = text(bolag, fil)
    try:
        t2, _ = plantera(t, *plant)
    except (ValueError, IndexError):
        pytest.skip(f"{plant[0]} finns inte i {bolag}")
    _, res = kor(t2)
    fel = [(k["kontroll"], k["text"], k["kolumn"]) for k in _avvikelser(res)]
    assert fel == vantat


def test_planterat_fel_i_tkr_hittas(kor):
    t2, _ = plantera(text("KON-REN", "arsredovisning_2026.txt"), "Kundfordringar", 0, 5)
    _, res = kor(t2)
    assert [(k["text"], k["kolumn"]) for k in _avvikelser(res)] == [("Summa kortfristiga fordringar", 0)]


def test_avrundning_i_tkr_ar_inget_fel(kor):
    t2, _ = plantera(text("KON-REN", "arsredovisning_2026.txt"), "Kundfordringar", 0, 1)
    _, res = kor(t2)
    assert _avvikelser(res) == []


def test_arets_resultat_i_resultatrakningen(kor):
    t = text("HOL-REN", "arsredovisning_2026.txt")
    rader = t.splitlines()
    rr = next(i for i, r in enumerate(rader) if r.strip() == "Resultaträkning" and i > 20)
    ar_rad = next(i for i in range(rr, len(rader)) if rader[i].startswith("Årets resultat"))
    forekomst = sum(1 for r in rader[:ar_rad + 1] if r.strip().startswith("Årets resultat"))
    t2, _ = plantera(t, "Årets resultat", 0, 10, forekomst)
    _, res = kor(t2)
    assert [(k["kontroll"], k["text"], k["kolumn"]) for k in _avvikelser(res)] == [
        ("S1", "Årets resultat", 0),
        ("S3", "Årets resultat i balansräkningen mot resultaträkningen", 0),
        ("S3", "Belopp vid årets utgång", 2),  # kolumnen Årets resultat vid utgången mot resultaträkningen (#63)
        ("S3", "Årets resultat", 2),  # eget kapital-tabellen, kolumnen Årets resultat
        ("S3", "Årets resultat", 3)]  # och Totalt


def test_samma_indata_ger_samma_svar(kor):
    t = text("HAN-REN", "arsredovisning_2026.txt")
    assert kor(t)[1] == kor(t)[1]
