"""S3–S8: noll falska larm på rena årsredovisningar (med fjolårets årsredovisning för S8) i alla varianter, och varje
planterat fel hittas."""
import pytest
from conftest import BOLAG, MIN_AVPRICKNING_MED_FJOLAR, avprickning, text
from varianter import VARIANTER, plantera

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera
from sifferkontroll.kontroller.gemensamt import jamfor, kolumnens_ar

AR, FJOL = "arsredovisning_2026.txt", "fg_arsredovisning_2025.txt"
RENA_BOLAG = [b for b in BOLAG if b != "k2-testpaket"]


@pytest.fixture
def kor2(tmp_path):
    """Kör kedjan på årets text och (om den anges) fjolårets. Returnerar resultatet."""
    def _kor(ar, fjol=None, valda=None):
        p = tmp_path / "ar.txt"
        p.write_text(ar, encoding="utf-8")
        dok = konvertera(las(p))
        fdok = None
        if fjol is not None:
            f = tmp_path / "fjol.txt"
            f.write_text(fjol, encoding="utf-8")
            fdok = konvertera(las(f))
        return kontroller.kor(dok, valda=valda, fjolar=fdok)

    return _kor


def _fel(res):
    return [(k["kontroll"], k["text"], k["kolumn"]) for k in res["kontroller"] if k["status"] == "avviker"]


def _kan_ej(res):
    return [(k["kontroll"], k["text"], k.get("orsak")) for k in res["kontroller"]
            if k["status"] == "kan_ej_kontrolleras"]


# ---------- rena filer ----------

@pytest.mark.parametrize("bolag", RENA_BOLAG)
def test_rena_med_fjolar_ger_inga_larm(bolag, kor2):
    res = kor2(text(bolag, AR), text(bolag, FJOL))
    assert _fel(res) == []
    assert _kan_ej(res) == []
    koder = {k["kontroll"] for k in res["kontroller"]}
    alla = {"S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S11"}  # S11: alla rena bolag har IB/UB-noter (issue #70)
    # S9 bara när förvaltningsberättelsen anger belopp i text (KON-REN, HAN-REN); S10 bara när resultaträkningen har
    # en rad för avskrivningar (alla utom HOL-REN, issue #48); S13 bara när en not visar delar av posten (HAN-REN,
    # FAS-REN, issue #92)
    assert koder - {"S9", "S10", "S13"} == alla
    assert ("S10" in koder) == (bolag != "HOL-REN")
    assert avprickning(res) >= MIN_AVPRICKNING_MED_FJOLAR, f"avprickning {avprickning(res):.1%}"


@pytest.mark.parametrize("variant", sorted(VARIANTER))
@pytest.mark.parametrize("bolag", RENA_BOLAG)
def test_varianter_med_fjolar_ger_inga_larm(bolag, variant, kor2):
    res = kor2(VARIANTER[variant](text(bolag, AR)), text(bolag, FJOL))
    assert _fel(res) == [], _fel(res)
    assert _kan_ej(res) == [], _kan_ej(res)
    assert avprickning(res) >= MIN_AVPRICKNING_MED_FJOLAR, f"avprickning {avprickning(res):.1%}"


@pytest.mark.parametrize("variant", sorted(VARIANTER))
def test_varianter_av_fjolaret_ger_inga_larm(variant, kor2):
    res = kor2(text("HAN-REN", AR), VARIANTER[variant](text("HAN-REN", FJOL)))
    assert _fel(res) == [] and _kan_ej(res) == []


def test_s5_tacker_alla_notsummor(kor2):
    """Varje summarad i noterna har en S5-kontroll (summor i noter görs inte av S1)."""
    res = kor2(text("HOL-REN", AR))
    s5 = {(k["tabell"], k["rad"]) for k in res["kontroller"] if k["kontroll"] == "S5"}
    p = konvertera(las(_spara(text("HOL-REN", AR))))
    summarader = {(t["id"], r["nr"]) for a in p["avsnitt"] if a["typ"] == "noter" for t in a["tabeller"]
                  for r in t["rader"] if r.get("summaord") == "stark"
                  or r["text"] in ("Utgående anskaffningsvärden", "Redovisat värde", "Utgående fordringar")}
    assert len(summarader) == 4 and summarader <= s5
    assert not any(k["kontroll"] == "S1" and k["avsnittstyp"] == "noter" for k in res["kontroller"])


def _spara(t, namn="hol.txt"):
    import tempfile
    from pathlib import Path
    p = Path(tempfile.mkdtemp()) / namn
    p.write_text(t, encoding="utf-8")
    return p


# ---------- testpaketet: kända fel enligt det gamla facit ----------

def test_testpaketets_kanda_fel(kor2):
    res = kor2(text("k2-testpaket", AR), text("k2-testpaket", FJOL))
    fel = [(k["kontroll"], k["text"], k["angivet"], k["beraknat"]) for k in res["kontroller"]
           if k["status"] == "avviker"]
    assert fel == [
        ("S1", "Summa rörelsekostnader", -7760000, -7770000),
        ("S4", "Personalkostnader mot not 2", -2300000, None), ("S4", "Personalkostnader mot not 2", -2150000, None),
        ("S6", "Flerårsöversikt: Nettoomsättning mot resultaträkningen", 8540, 8450),
        ("S6", "Soliditet (%) räknad ur balansräkningen", 47.6, 58.0),
        ("S8", "Kundfordringar: jämförelsetal mot fjolårets balansräkning", 1100000, 1080000),
        ("S8", "Övriga fordringar: jämförelsetal mot fjolårets balansräkning", 35000, 55000),
        ("S8", "Resultat efter finansiella poster: 2023 mot samma år i fjolårets flerårsöversikt", 450, 410),
    ]
    kan_ej = _kan_ej(res)
    assert [(k, t) for k, t, _ in kan_ej] == [("S8", "Not 2 Medelantal anställda i fjolårets årsredovisning")]
    assert "inte i årets" in kan_ej[0][2]
    # Flerårsraden 2023 jämförs med samma år i fjolårets översikt.
    k = next(k for k in res["kontroller"] if k["kontroll"] == "S8" and k["angivet"] == 450)
    assert k["kolumnnamn"] == "2023" and k["fjolar"]["dokument"] == "fjolar"


def test_utan_fjolar_kors_inte_s8(kor2):
    res = kor2(text("HAN-REN", AR))
    assert not any(k["kontroll"] == "S8" for k in res["kontroller"])


def test_fjolar_for_annat_bolag(kor2):
    res = kor2(text("HAN-REN", AR), text("KON-REN", FJOL))
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8"]
    assert len(s8) == 1 and s8[0]["status"] == "kan_ej_kontrolleras" and "organisationsnummer" in s8[0]["orsak"]


def test_fjolar_ar_inte_narmast_foregaende(kor2):
    res = kor2(text("HAN-REN", AR), text("HAN-REN", AR))
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8"]
    assert len(s8) == 1 and "närmast föregående" in s8[0]["orsak"]


# ---------- planterade fel ----------

# (bolag, fil, (etikett, kolumn, ändring, förekomst), förväntade avvikelser {(kontroll, rad, kolumn)})
PLANTERADE = [
    # S3: eget kapital vid årets ingång stämmer inte med balansräkningens jämförelsekolumn
    ("HAN-REN", AR, ("Belopp vid årets ingång", 1, 1000, 1),
     {("S1", "Belopp vid årets utgång", 1), ("S3", "Belopp vid årets ingång: Totalt = summan av kolumnerna", 3),
      ("S3", "Belopp vid årets ingång", 1)}),
    # S3: årets resultat i balansräkningen (fjärde raden med namnet: eget kapital, disposition, RR, BR)
    ("FAS-REN", AR, ("Årets resultat", 0, 100, 4),
     {("S1", "Summa fritt eget kapital", 0), ("S3", "Årets resultat i balansräkningen mot resultaträkningen", 0),
      ("S3", "Belopp vid årets utgång", 2), ("S7", "Årets resultat mot balansräkningen", 0)}),
    # S3 vågrätt: Totalt på raden Utdelning
    ("KON-REN", AR, ("Utdelning", 1, 5, 1),
     {("S1", "Belopp vid årets utgång", 3), ("S3", "Utdelning: Totalt = summan av kolumnerna", 3)}),
    # S4 och S5: Redovisat värde i noten stämmer varken med noten själv eller med balansräkningen
    ("HAN-REN", AR, ("Redovisat värde", 0, 10000, 1),
     {("S5", "Redovisat värde", 0), ("S4", "Not 3: Redovisat värde mot Inventarier, verktyg och installationer", 0)}),
    # S4: notens summa i resultaträkningens not
    ("HOL-REN", AR, ("Summa  ", 1, 2000, 3),
     {("S5", "Summa", 1), ("S4", "Not 3: Summa mot Övriga ränteintäkter och liknande resultatposter", 1)}),
    # S5: en post i noten
    ("FAS-REN", AR, ("Inköp", 0, 1000, 1), {("S5", "Utgående anskaffningsvärden", 0)}),
    # S6: flerårsöversikten, årets och jämförelseårets kolumn
    ("HAN-REN", AR, ("Resultat efter finansiella poster", 0, 9, 1),
     {("S6", "Flerårsöversikt: Resultat efter finansiella poster mot resultaträkningen", 0)}),
    ("HOL-REN", AR, ("Nettoomsättning", 1, 1000, 1),
     {("S6", "Flerårsöversikt: Nettoomsättning mot resultaträkningen", 1)}),
    ("FAS-REN", AR, ("Soliditet", 0, 1.5, 1), {("S6", "Soliditet (%) räknad ur balansräkningen", 0)}),
    # S7: dispositionens balanserade resultat och det disponerade beloppet
    ("HAN-REN", AR, ("Balanserat resultat", 0, 1000, 1),
     {("S7", "Summa till förfogande", 0), ("S7", "Balanserat resultat mot balansräkningen", 0)}),
    ("k2-testpaket", FJOL, ("Balanseras i ny räkning", 0, 1000, 2),
     {("S7", "Disponerat belopp = summa till förfogande", 0)}),
    ("HOL-REN", AR, ("i ny räkning överförs", 0, -500, 1), {("S7", "Summa disponerat", 0)}),
    ("KON-REN", AR, ("Summa  ", 0, 10, 2), {("S7", "Summa disponerat", 0),
                                          ("S7", "Disponerat belopp = summa till förfogande", 0)}),
]


def _ids(p):
    return f"{p[0]}-{p[2][0]}-{p[2][1]}"


@pytest.mark.parametrize("bolag,fil,plant,vantat", PLANTERADE, ids=[_ids(p) for p in PLANTERADE])
def test_planterade_fel_s3_till_s7(bolag, fil, plant, vantat, kor2):
    t2, _ = plantera(text(bolag, fil), *plant)
    res = kor2(t2)
    assert set(_fel(res)) == vantat
    assert _kan_ej(res) == []


def test_planterat_fel_i_arets_jamforelsekolumn(kor2):
    t2, _ = plantera(text("HAN-REN", AR), "Leverantörsskulder", 1, -20000)
    res = kor2(t2, text("HAN-REN", FJOL))
    assert set(_fel(res)) == {("S1", "Summa kortfristiga skulder", 1),
                              ("S8", "Leverantörsskulder: jämförelsetal mot fjolårets balansräkning", 1)}


@pytest.mark.parametrize("plant,vantat", [
    (("Inköp", 0, 5000, 1), ("S8", "Inköp: jämförelsetal mot fjolårets not (Not 3 Inventarier, verktyg och "
                                   "installationer)", 1)),
    (("Nettoomsättning  ", 2, 10, 1), ("S8", "Nettoomsättning: 2023 mot samma år i fjolårets flerårsöversikt", 3)),
    (("Skatt på årets resultat", 0, -1000, 1),
     ("S8", "Skatt på årets resultat: jämförelsetal mot fjolårets resultaträkning", 1)),
    (("Belopp vid årets utgång", 1, 1000, 1), ("S8", "Belopp vid årets ingång: mot fjolårets belopp vid årets utgång", 1)),
])
def test_planterat_fel_i_fjolaret(plant, vantat, kor2):
    """Ett fel i fjolårets årsredovisning syns som en avvikelse mot årets jämförelsetal."""
    t2, _ = plantera(text("HAN-REN", FJOL), *plant)
    res = kor2(text("HAN-REN", AR), t2, valda={"S8"})
    assert vantat in _fel(res)


def test_planterat_fel_i_tkr_mot_fjolar(kor2):
    t2, _ = plantera(text("KON-REN", AR), "Kundfordringar", 1, 5)
    res = kor2(t2, text("KON-REN", FJOL), valda={"S8"})
    assert _fel(res) == [("S8", "Kundfordringar: jämförelsetal mot fjolårets balansräkning", 1)]


def test_avrundning_i_tkr_mot_fjolar_ar_inget_fel(kor2):
    t2, _ = plantera(text("KON-REN", AR), "Kundfordringar", 1, 1)
    res = kor2(t2, text("KON-REN", FJOL), valda={"S8"})
    assert _fel(res) == []


# ---------- hjälpfunktioner ----------

@pytest.mark.parametrize("namn,ar", [("2026", 2026), ("2026-12-31", 2026), ("2025-07-01–2026-06-30", 2026),
                                     ("2025/26", 2026), ("2025/2026", 2026), ("Aktiekapital", None), (None, None)])
def test_kolumnens_ar(namn, ar):
    assert kolumnens_ar(namn) == ar


def test_jamfor_enheter():
    # Flerårsöversikt i tkr mot resultaträkning i kr: 8 540 mot 8 450 000 avviker, 8 450 mot 8 450 400 stämmer.
    assert jamfor(8540, "tkr", 8450000, "kr")["status"] == "avviker"
    assert jamfor(8540, "tkr", 8450000, "kr")["beraknat"] == 8450
    r = jamfor(8450, "tkr", 8450400, "kr")
    assert r["status"] == "stammer" and r["enhetsbyte"] == "tkr mot kr"
    assert jamfor(8452, "tkr", 8450400, "kr")["status"] == "avviker"
    # Samma enhet: kr exakt, tkr en enhet.
    assert jamfor(100, "kr", 101, "kr")["status"] == "avviker"
    assert jamfor(100, "tkr", 101, "tkr")["status"] == "stammer"
    # Kostnad utan minustecken.
    assert jamfor(35000, "kr", -35000, "kr")["status"] == "avviker"
    r = jamfor(35000, "kr", -35000, "kr", tecken_fritt=True)
    assert r["status"] == "stammer" and r["anmarkning"]
