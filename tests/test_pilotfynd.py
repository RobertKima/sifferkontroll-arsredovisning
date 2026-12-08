"""Fynd från piloten (december 2026), återskapade på det fiktiva testbolaget HAN-REN: layouter som verkliga
bokslutsprogram skriver, och som tidigare gav grå eller felaktiga rader. Inga verkliga årsredovisningar används."""
import pytest
from conftest import text

from sifferkontroll.inlasning.rensning import utan_dubbeltext, utan_sidnummer
from sifferkontroll.kontroller.gemensamt import tolerans_avrundning

HAN = text("HAN-REN", "arsredovisning_2026.txt")


def _byt(t, gammal, ny):
    assert gammal in t, gammal
    return t.replace(gammal, ny, 1)


def _status(res, kontroll=None):
    return sorted((k["kontroll"], k["text"], k["status"]) for k in res["kontroller"]
                  if k["status"] != "stammer" and (kontroll is None or k["kontroll"] == kontroll))


def _tabeller(dok, typ):
    return [t for a in dok["avsnitt"] if a["typ"] == typ for t in a.get("tabeller", [])]


# --- Delar av posten ("varav", "som avser", "förfaller senare än fem år") ---

NOT4 = "Skulder som förfaller senare än fem år efter balansdagen" + " " * 57 + "0" + " " * 16 + "250 000"


def test_del_av_posten_storre_an_posten_avviker(kor):
    _, res = kor(_byt(HAN, NOT4, NOT4.replace(" " * 49 + "       0", " " * 48 + "1 200 000")))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert len(fel) == 1, fel
    assert fel[0]["kontroll"] == "S4" and "är en del av Övriga skulder till kreditinstitut" in fel[0]["text"]
    assert "större än hela posten" in fel[0]["orsak"] and fel[0]["differens"] == 200_000


def test_del_av_posten_lika_stor_som_posten_ger_inget_resultat(kor):
    _, ren = kor(HAN)
    _, res = kor(_byt(HAN, NOT4, NOT4.replace(" " * 49 + "       0", " " * 48 + "1 000 000")), namn="b.txt")
    assert _status(res) == _status(ren)
    assert not [k for k in res["kontroller"] if "är en del av" in k["text"]]


# --- Soliditet utan angiven definition ---

def test_soliditet_utan_definition_rakas_med_vanliga_definitionen(kor):
    rad = ("Soliditet: justerat eget kapital (eget kapital och 79,4 % av obeskattade reserver) i procent av "
           "balansomslutningen.\n")
    _, res = kor(_byt(HAN, rad, ""))
    sol = [k for k in res["kontroller"] if k["kontroll"] == "S6" and k["text"].startswith("Soliditet")
           and k.get("anmarkning")]
    assert sol and all(k["status"] == "stammer" for k in sol)
    assert "79,4 %" in sol[0]["anmarkning"]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_soliditet_utan_definition_som_inte_stammer_avviker_aldrig(kor):
    rad = ("Soliditet: justerat eget kapital (eget kapital och 79,4 % av obeskattade reserver) i procent av "
           "balansomslutningen.\n")
    t = _byt(_byt(HAN, rad, ""), "Soliditet (%)                                                     61,1",
             "Soliditet (%)                                                     53,4")
    _, res = kor(t)
    sol = [k for k in res["kontroller"] if k["kontroll"] == "S6" and k["text"].startswith("Soliditet")
           and k["kolumn"] == 0]
    assert sol and all(k["status"] == "kan_ej_kontrolleras" for k in sol), sol


# --- Nyckeltal med olika många decimaler ---

def _rad(txt):
    return {"celler": [{"kolumn": 0, "text": txt}]}


def test_tolerans_for_olika_decimaler():
    assert tolerans_avrundning(_rad("7"), 0, _rad("7,4"), 0) == 0.5
    assert tolerans_avrundning(_rad("7,4"), 0, _rad("7,42"), 0) == pytest.approx(0.05)
    assert tolerans_avrundning(_rad("7,4"), 0, _rad("7,5"), 0) is None


# --- Bolagsnamn, rubriker och noter som bokslutsprogrammen bryter över flera rader ---

def test_bolagsnamn_over_tre_rader(kor):
    dok, _ = kor(_byt(HAN, "Årsredovisning för Handelsbolaget Exempel Tolv AB\n",
                      "Årsredovisning\nför\nHandelsbolaget Exempel Tolv AB\n"))
    assert dok["bolag"] == "Handelsbolaget Exempel Tolv AB"


def test_avstavad_kolumnrubrik_i_eget_kapital(kor):
    _, ren = kor(HAN)
    huvud = ("Belopp i kr                                              Aktiekapital            Balanserat          "
             "Årets resultat                   Totalt\n"
             "                                                                                     resultat\n")
    ny = ("Belopp i kr                                              Aktie-                  Balanserat          "
          "Årets resultat                   Totalt\n"
          "                                                         kapital                     resultat\n")
    dok, res = kor(_byt(HAN, huvud, ny), namn="b.txt")
    namn = [k["namn"] for t in _tabeller(dok, "eget_kapital") for k in t["kolumner"]]
    assert namn[0] == "Aktiekapital", namn
    assert _status(res) == _status(ren)


def test_notrubrik_med_artal_pa_samma_rad(kor):
    _, ren = kor(HAN)
    gammal = ("Not 3 Inventarier, verktyg och installationer\n"
              "                                                                                                    "
              "         2026                     2025\n")
    ny = ("Not 3 Inventarier, verktyg och installationer                                                       "
          "         2026                     2025\n")
    dok, res = kor(_byt(HAN, gammal, ny), namn="b.txt")
    rubriker = [t["rubrik"] for t in _tabeller(dok, "noter")]
    assert "Not 3 Inventarier, verktyg och installationer" in rubriker, rubriker
    assert _status(res) == _status(ren)


def test_notrubrik_som_fortsatter_pa_nasta_rad(kor):
    _, ren = kor(HAN)
    dok, res = kor(_byt(HAN, "Not 4 Övriga skulder till kreditinstitut\n",
                        "Not 4 Övriga skulder till\nkreditinstitut\n"), namn="b.txt")
    rubriker = [t["rubrik"] for t in _tabeller(dok, "noter")]
    assert "Not 4 Övriga skulder till kreditinstitut" in rubriker, rubriker
    assert _status(res) == _status(ren)


def test_summarad_utan_text_i_not_kontrolleras(kor):
    rad = next(r for r in HAN.splitlines() if r.startswith("Utgående anskaffningsvärden"))
    dok, res = kor(_byt(HAN, rad, " " * len("Utgående anskaffningsvärden") + rad[len("Utgående anskaffningsvärden"):]))
    s5 = [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["status"] == "stammer"
          and k.get("angivet") == 1_795_000]
    assert s5, [k for k in res["kontroller"] if k["kontroll"] == "S5"]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


# --- Inläsning: fejkad fetstil och sidnummer ---

def test_dubbelskriven_text_lases_en_gang():
    sidor = [(1, ["Balansräkning Balansräkning", "Eget kapitalEget kapital", "Summa eget kapitalSumma eget kapital",
                  "Aktiekapital          100 000"])]
    ut, lag = utan_dubbeltext(sidor)
    rader = [r.strip() for r in ut[0][1]]
    assert rader[:3] == ["Balansräkning", "Eget kapital", "Summa eget kapital"]
    assert rader[3] == "Aktiekapital          100 000"
    assert lag


def test_enstaka_upprepning_ar_ingen_fejkad_fetstil():
    sidor = [(1, ["Nettoomsättning Nettoomsättning", "Aktiekapital          100 000"])]
    assert utan_dubbeltext(sidor) == (sidor, [])


def test_belopp_som_ser_dubbla_ut_rors_inte():
    sidor = [(1, ["Balansräkning Balansräkning", "Eget kapitalEget kapital", "Summa eget kapitalSumma eget kapital",
                  "Summa tillgångar          100 100"])]
    ut, _ = utan_dubbeltext(sidor)
    assert "100 100" in ut[0][1][3]


@pytest.mark.parametrize("fot", ["2 (7)", "Sida 2 av 7", "2/7", "- 2 -", "2"])
def test_sidnummer_i_sidfoten_tas_bort(fot):
    rader = ["Balansräkning", "Belopp i kr          2026-12-31", "Eget kapital", "Aktiekapital          100 000",
             "Summa eget kapital          100 000", "", "                    " + fot]
    ut, lag = utan_sidnummer([(2, rader)])
    assert ut[0][1][-1].strip() == "" and lag
    assert ut[0][1][:5] == rader[:5]
