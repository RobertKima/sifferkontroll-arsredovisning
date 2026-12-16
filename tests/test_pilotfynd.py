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
    assert fel[0]["kontroll"] == "S13" and "är en del av Övriga skulder till kreditinstitut" in fel[0]["text"]
    assert "större än hela posten" in fel[0]["orsak"] and fel[0]["differens"] == 200_000


def test_del_av_posten_lika_stor_som_posten_ger_inget_resultat(kor):
    _, ren = kor(HAN)
    _, res = kor(_byt(HAN, NOT4, NOT4.replace(" " * 49 + "       0", " " * 48 + "1 000 000")), namn="b.txt")
    assert _status(res) == _status(ren)
    # S13 (issue #92) redovisar att delen inte är större, men prickar inte av beloppet
    assert {k["status"] for k in res["kontroller"] if "är en del av" in k["text"]} == {"stammer"}
    assert all(k.get("ej_avprickad") for k in res["kontroller"] if "är en del av" in k["text"])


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


DEF_RAD = ("Soliditet: justerat eget kapital (eget kapital och 79,4 % av obeskattade reserver) i procent av "
           "balansomslutningen.\n")
SOL_RAD = "Soliditet (%)                                                     61,1"


def _sol_utan_definition(kor, varde, text_=None, kolumn=0):
    t = _byt(text_ or HAN, DEF_RAD, "")
    t = _byt(t, SOL_RAD, SOL_RAD[:-len("61,1")] + varde)
    _, res = kor(t)
    return [k for k in res["kontroller"] if k["kontroll"] == "S6" and k["text"].startswith("Soliditet")
            and k["kolumn"] == kolumn]


def test_soliditet_utan_definition_enbart_eget_kapital_stammer_med_anmarkning(kor):
    # 5 886 248 / 11 029 248 = 53,4 % (utan obeskattade reserver)
    sol = _sol_utan_definition(kor, "53,4")
    assert sol and all(k["status"] == "stammer" for k in sol), sol
    assert "utan obeskattade reserver" in sol[0]["anmarkning"]


def test_soliditet_utan_definition_som_inte_stammer_med_ingen_avviker(kor):
    sol = _sol_utan_definition(kor, "31,0")
    assert sol and all(k["status"] == "avviker" for k in sol), sol
    orsak = sol[0]["orsak"]
    assert "61,1" in orsak and "53,4" in orsak  # vad varje definition gav


def test_soliditet_utan_definition_vanliga_stammer_oforandrat(kor):
    sol = _sol_utan_definition(kor, "61,1")
    assert sol and all(k["status"] == "stammer" for k in sol), sol
    assert "79,4 %" in sol[0]["anmarkning"]


def test_skattesats_per_ar():
    from sifferkontroll.kontroller.flerar import _skattesats
    assert [_skattesats(a) for a in (2026, 2021, 2020, 2019, 2018, 2013, 2012, None)] == [
        0.206, 0.206, 0.214, 0.214, 0.22, 0.22, None, None]


def _ar_2020():
    t = HAN
    for gammal, ny in (("2026", "2020"), ("2025", "2019"), ("2024", "2018"), ("2023", "2017")):
        t = t.replace(gammal, ny)
    return t


def test_soliditet_aldre_ar_anvander_arets_skattesats(kor):
    # 2020: (5 886 248 + 78,6 % av 1 070 000) / 11 029 248 = 61,0 % (med 20,6 % hade det blivit 61,1 %)
    sol = _sol_utan_definition(kor, "61,0", _ar_2020())
    assert sol and all(k["status"] == "stammer" for k in sol), sol
    assert "78,6 %" in sol[0]["anmarkning"]
    # Samma ar med 20,6 %-talet: 61,1 stammer inte med 2020 ars sats och inte med enbart eget kapital
    sol = _sol_utan_definition(kor, "61,1", _ar_2020())
    assert sol and all(k["status"] == "avviker" for k in sol), sol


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


# --- Grönt bara när allt som prövades stämde ---

def _kor_med_fjol(tmp_path, ar, fjol, valda=None):
    from sifferkontroll import kontroller
    from sifferkontroll.inlasning import las
    from sifferkontroll.konvertering import konvertera
    p, f = tmp_path / "ar.txt", tmp_path / "fjol.txt"
    p.write_text(ar, encoding="utf-8")
    f.write_text(fjol, encoding="utf-8")
    return kontroller.kor(konvertera(las(p)), valda=valda, fjolar=konvertera(las(f)))


HAN_FJOL = text("HAN-REN", "fg_arsredovisning_2025.txt")


def test_belopp_blir_inte_gront_nar_en_annan_kontroll_inte_kunde_goras(tmp_path):
    ren = _kor_med_fjol(tmp_path, HAN, HAN_FJOL)
    # Fjolårets Not 3 heter något annat: årets jämförelsetal i noten stämmer i S5 men kan inte jämföras med fjolåret.
    fjol = _byt(HAN_FJOL, "Not 3 Inventarier, verktyg och installationer", "Not 3 Maskiner och andra tekniska anläggningar")
    res = _kor_med_fjol(tmp_path, HAN, fjol)
    s8 = {c for k in res["kontroller"]
          if k["kontroll"] == "S8" and k["status"] == "kan_ej_kontrolleras" and k.get("tabell") is not None
          for c in [(k["tabell"], k["rad"], k["kolumn"])] + [tuple(x) for x in k.get("omfattar", [])]}
    assert s8
    graa = [c for c in res["belopp"] if (c["tabell"], c["rad"], c["kolumn"]) in s8]
    assert graa and all(c["status"] == "ej_kontrollerad" for c in graa), graa
    assert all(c["status"] == "stammer" for c in ren["belopp"] if (c["tabell"], c["rad"], c["kolumn"]) in s8)
    # Det som ändå stämde står i kontrollerna som beloppet pekar på, inte först i skälet (issue #45).
    assert any(res["kontroller"][i]["kontroll"] == "S5" and res["kontroller"][i]["status"] == "stammer"
               for c in graa for i in c["kontroller"]), graa
    assert all(c["orsaker"] == ["noten finns inte i fjolårets årsredovisning; jämförelsekolumnen (7 belopp) kan "
                                "inte kontrolleras mot fjolåret"] for c in graa), graa


def test_del_av_summa_som_avviker_blir_inte_gron(kor):
    rad = next(r for r in HAN.splitlines() if r.startswith("Inköp "))
    _, res = kor(_byt(HAN, rad, rad.replace("240 000", "250 000")))
    inkop = [c for c in res["belopp"] if c["text"] == "Inköp" and c["kolumn"] == 0]
    assert inkop and inkop[0]["status"] == "ej_kontrollerad", inkop
    assert "som avviker" in inkop[0]["orsak"]


# --- Resultatdisposition med summor utan text ---

def _disposition_utan_summaord(t, andra=None):
    rader = t.splitlines(keepends=True)
    i = next(n for n, r in enumerate(rader) if r.startswith("Resultatdisposition"))
    for n in range(i, i + 12):
        if rader[n].startswith("Summa "):
            rader[n] = " " * 5 + rader[n][5:]
            if andra and n > i + 5:
                rader[n] = rader[n].replace("5 786 248", andra)
    return "".join(rader)


def test_disposition_med_summor_utan_text_kontrolleras(kor):
    _, res = kor(_disposition_utan_summaord(HAN))
    s7 = [k for k in res["kontroller"] if k["kontroll"] == "S7"]
    assert {k["text"] for k in s7 if k["status"] == "stammer"} >= {"Summa till förfogande",
                                                                     "Disponerat belopp = summa till förfogande"}
    disp = [c for c in res["belopp"] if c["avsnittstyp"] == "resultatdisposition"]
    # avprickade: prövade, eller termer i dispositionens summor (bara i summa, issue #43)
    assert disp and all(c["status"] in ("stammer", "bara_i_summa") for c in disp), [c for c in disp if c["status"] not in ("stammer", "bara_i_summa")]


def test_disposition_med_fel_summa_utan_text_avviker(kor):
    _, res = kor(_disposition_utan_summaord(HAN, andra="5 786 284"))
    assert [(k["kontroll"], k["text"], k["differens"]) for k in res["kontroller"] if k["status"] == "avviker"] == [
        ("S7", "Summa disponerat", 36), ("S7", "Disponerat belopp = summa till förfogande", 36)]


# --- Byte mellan kr och tkr, och olika många decimaler ---

def _till_tkr(t):
    import re

    def tkr(m):
        v = int(m.group().replace(" ", ""))
        s = f"{round(v / 1000):,}".replace(",", " ")
        return " " * (len(m.group()) - len(s)) + s
    fore, flerar, efter = re.split(r"(Flerårsöversikt\n.*?\n\n)", t, maxsplit=1, flags=re.S)
    t = re.sub(r"(?<![\d,])-?\d{1,3}(?: \d{3})+(?![\d,])", tkr, fore + "@@FLERAR@@" + efter)
    t = t.replace("@@FLERAR@@", flerar)  # flerårsöversikten står redan i tkr
    return t.replace("hela kronor (kr)", "tusentals kronor (tkr)").replace("Belopp i kr ", "Belopp i tkr")


def test_byte_fran_kr_till_tkr_namns_och_raknas_om(tmp_path):
    res = _kor_med_fjol(tmp_path, HAN, _till_tkr(HAN_FJOL), valda={"S8"})
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert any(k.get("enhetsbyte") for k in res["kontroller"] if k["status"] == "stammer")
    assert any("redovisar i kr, fjolårets i tkr" in a for a in res["anmarkningar"]), res["anmarkningar"]


def test_olika_manga_decimaler_namns_men_stammer(tmp_path):
    rad = next(r for r in HAN.splitlines() if r.startswith("Soliditet (%)"))
    ar = _byt(HAN, rad, rad.replace("58,9", "  59"))
    res = _kor_med_fjol(tmp_path, ar, HAN_FJOL, valda={"S8"})
    sol = [k for k in res["kontroller"] if "Soliditet" in k["text"] and k.get("decimaler")]
    assert sol and all(k["status"] == "stammer" and "decimaler" in k["anmarkning"] for k in sol), sol
    assert any("olika många decimaler" in a for a in res["anmarkningar"]), res["anmarkningar"]


# --- Jämförelsen med fjolåret utan onödigt brus (Annas fynd 2026-12-08 kl. 14.27) ---

def _s8_ej(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["status"] != "stammer"]


def _rad_med(t, borjan):
    return next(r for r in t.splitlines() if r.startswith(borjan))


def test_forfallotid_med_annan_formulering_paras(tmp_path):
    gammal = _rad_med(HAN_FJOL, "Skulder som förfaller senare än fem år")
    etikett = "Skulder som förfaller senare än fem år efter balansdagen"
    ny = "Förfaller senare än 5 år".ljust(len(etikett)) + gammal[len(etikett):]
    res = _kor_med_fjol(tmp_path, HAN, _byt(HAN_FJOL, gammal, ny), valda={"S8"})
    assert _s8_ej(res) == []
    rad = [k for k in res["kontroller"] if k["text"].startswith("Skulder som förfaller senare än fem år")]
    assert rad and rad[0]["status"] == "stammer"


def test_not_som_saknas_i_fjol_ger_en_rad(tmp_path):
    fjol = _byt(HAN_FJOL, "Not 3 Inventarier, verktyg och installationer", "Not 3 Maskiner och andra tekniska anläggningar")
    res = _kor_med_fjol(tmp_path, HAN, fjol, valda={"S8"})
    not3 = [k for k in _s8_ej(res) if k.get("tabell") is not None]
    assert len(not3) == 1, [k["text"] for k in not3]
    assert not3[0]["text"].startswith("Not 3 Inventarier") and "7 belopp" in not3[0]["orsak"]
    graa = {(c["tabell"], c["rad"], c["kolumn"]) for c in res["belopp"] if c["status"] == "ej_kontrollerad"}
    assert {(not3[0]["tabell"], not3[0]["rad"], not3[0]["kolumn"])} | {tuple(x) for x in not3[0]["omfattar"]} <= graa


def test_summarad_som_bara_finns_ena_aret_namns_inte(tmp_path):
    rad = _rad_med(HAN, "Företagsinteckningar")
    summa = " " * len("Företagsinteckningar") + rad[len("Företagsinteckningar"):]
    res = _kor_med_fjol(tmp_path, _byt(HAN, rad, rad + "\n" + summa), HAN_FJOL)
    assert _s8_ej(res) == []
    sum_rad = [c for c in res["belopp"] if c["text"] == "" and c["belopp"] == "3 000 000"]
    # Ingen S8-avvikelse eller rad som inte kunde kontrolleras för summaraden. Sedan issue #90 prövas den mot notens
    # enda rad (S5) och dess jämförelsetal mot fjolårets rad (S8): grön i jämförelsekolumnen, bara i summa i årets
    # kolumn, där inget prövar raden (issue #1).
    assert sorted((c["kolumn"], c["status"]) for c in sum_rad) == [(0, "bara_i_summa"), (1, "stammer")], sum_rad
    # och tvärtom: summaraden finns bara i fjolårets not
    rad_f = _rad_med(HAN_FJOL, "Företagsinteckningar")
    summa_f = " " * len("Företagsinteckningar") + rad_f[len("Företagsinteckningar"):]
    res = _kor_med_fjol(tmp_path, HAN, _byt(HAN_FJOL, rad_f, rad_f + "\n" + summa_f), valda={"S8"})
    assert _s8_ej(res) == []


def test_redovisningsprinciper_med_annan_rubrik_och_avskrivningstider(tmp_path):
    ar = _byt(HAN, "Not 1 Redovisningsprinciper", "Not 1 Redovisnings- och värderingsprinciper")
    fjol = _byt(HAN_FJOL, "Inventarier, verktyg och installationer skrivs av över 5 år.\n",
                "Tillämpade avskrivningstider:                                                               Antal år\n"
                "Inventarier, verktyg och installationer                                                            5\n")
    res = _kor_med_fjol(tmp_path, ar, fjol, valda={"S8"})
    assert _s8_ej(res) == [], [k["text"] for k in _s8_ej(res)]


# --- S9: belopp i förvaltningsberättelsens text ---

NETTO = "Nettoomsättningen uppgick till 22,4 Mkr (20,9 Mkr)."


def _s9(kor, t):
    _, res = kor(t)
    return [k for k in res["kontroller"] if k["kontroll"] == "S9"]


def test_s9_text_som_stammer(kor):
    s9 = _s9(kor, HAN)
    assert [(k["kolumnnamn"], k["status"]) for k in s9] == [("i år, Mkr", "stammer"), ("fjolåret, Mkr", "stammer")]
    assert "texten avrundar till 22,4 Mkr" in s9[0]["anmarkning"]


@pytest.mark.parametrize("ny,fel", [("22,9 Mkr (20,9 Mkr)", "i år, Mkr"), ("22,4 Mkr (21,9 Mkr)", "fjolåret, Mkr")])
def test_s9_planterat_fel_i_texten(kor, ny, fel):
    s9 = _s9(kor, _byt(HAN, "22,4 Mkr (20,9 Mkr)", ny))
    assert [k["kolumnnamn"] for k in s9 if k["status"] == "avviker"] == [fel]


@pytest.mark.parametrize("mening", [
    "Nettoomsättningen ökade med 1,5 Mkr jämfört med föregående år.",   # en förändring, inte nivån
    "Dotterbolagets nettoomsättning uppgick till 5,0 Mkr.",              # inte bolagets egna räkningar
    "Koncernens nettoomsättning uppgick till 31,2 Mkr.",
    "Bundet eget kapital uppgick till 0,1 Mkr.",                         # inte summa eget kapital
    "Arbetet beräknas kosta cirka 1,8 Mkr.",                             # ingen post
])
def test_s9_jamfor_inte_osakra_meningar(kor, mening):
    assert _s9(kor, _byt(HAN, NETTO, mening)) == []


def test_s9_forlust_jamfors_med_tecknet(kor):
    s9 = _s9(kor, _byt(HAN, NETTO, "Årets resultat uppgick till 521 tkr."))
    assert [k["status"] for k in s9] == ["stammer"]
    s9 = _s9(kor, _byt(HAN, NETTO, "Årets resultat blev en förlust om 521 tkr."))
    assert [k["status"] for k in s9] == ["avviker"]


def test_s9_lasar_inte_noterna(kor):
    # HOL-REN beskriver dotterföretagen i en not med samma ord ("Eget kapital ... och årets resultat ... kr").
    _, res = kor(text("HOL-REN", "arsredovisning_2026.txt"))
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S9"]


def test_s9_mening_over_radbrytning(kor):
    s9 = _s9(kor, _byt(HAN, NETTO, "Nettoomsättningen uppgick\ntill 22,4 Mkr (20,9 Mkr)."))
    assert [k["status"] for k in s9] == ["stammer", "stammer"]


# --- Avsnittsrubrik på samma rad som årskolumnerna (issue #38) ---

def _avsnitt(dok, typ):
    return [a for a in dok["avsnitt"] if a["typ"] == typ]


def test_rubrik_pa_kolumnraden_ger_ett_eget_resultatrakningsavsnitt(kor):
    """"Resultaträkning   Not   2026   2025": åren läses som belopp, men rubriken ska ändå börja ett avsnitt."""
    from varianter import rubrik_pa_kolumnraden

    dok, res = kor(rubrik_pa_kolumnraden(HAN))
    assert [a["id"] for a in _avsnitt(dok, "resultatrakning")], [a["typ"] for a in dok["avsnitt"]]
    assert _tabeller(dok, "resultatrakning"), "resultaträkningens tabell hamnade i ett annat avsnitt"
    assert [k for k in res["kontroller"] if k["kontroll"] == "S3"], "S3 behöver en resultaträkning"
    assert _status(res) == []


def test_rubrik_pa_kolumnraden_prickar_av_lika_mycket_som_rubrik_pa_egen_rad(kor):
    from varianter import rubrik_pa_kolumnraden

    _, bas = kor(HAN)
    _, res = kor(rubrik_pa_kolumnraden(HAN), namn="b.txt")
    assert res["sammanfattning"]["belopp_avprickade"] == bas["sammanfattning"]["belopp_avprickade"]


def test_rubrik_med_sidnummer_i_innehallsforteckningen_blir_inget_avsnitt(kor):
    """Innehållsförteckningens "Resultaträkning   4" har ett belopp på raden men inga årskolumner."""
    dok, _ = kor(_byt(HAN, "\nResultaträkning\nBalansräkning\n", "\nResultaträkning" + " " * 40 + "4\nBalansräkning"
                      + " " * 41 + "5\n"))
    assert len(_avsnitt(dok, "resultatrakning")) == 1
    assert _avsnitt(dok, "resultatrakning")[0]["sidor"] != [1]


def test_kassaflodesrubrik_med_arskolumner_blir_eget_avsnitt(kor):
    """Samma rad i en kassaflödesanalys. Rubriken får inte dras in i delen ovanför."""
    kf = ("Kassaflödesanalys" + " " * 90 + "2026" + " " * 21 + "2025\n"
          "Den löpande verksamheten\n"
          "Rörelseresultat" + " " * 84 + "957 000" + " " * 17 + "742 000\n")
    dok, _ = kor(_byt(HAN, "Not 2 Medelantal anställda", kf + "\nNot 2 Medelantal anställda"))
    assert len(_avsnitt(dok, "kassaflodesanalys")) == 1
    assert _tabeller(dok, "kassaflodesanalys")


# --- Enhetsmeningen i singular: "tusental kronor" (issue #39) ---

KON = text("KON-REN", "arsredovisning_2026.txt")
MENING = "redovisas alla belopp i tusentals kronor"


def _utan_enhetsrubriker(t):
    """Tabellernas "Belopp i tkr" ersätts med blanktecken: då är dokumentets mening enda källan till enheten."""
    assert "Belopp i tkr" in t
    return t.replace("Belopp i tkr", " " * len("Belopp i tkr"))


def test_enhetsmeningen_i_singular_ger_samma_dokumentenhet(kor):
    dok, _ = kor(_byt(KON, MENING, MENING.replace("tusentals", "tusental")))
    assert dok["enhet"] == "tkr"


def test_enhetsmeningen_i_singular_ger_samma_kontroller_som_plural(kor):
    """Utan enhetsrubrik i tabellerna är meningen enda källan. Singular och plural ska ge samma resultat."""
    plural = _utan_enhetsrubriker(KON)
    _, bas = kor(plural)
    _, res = kor(_byt(plural, MENING, MENING.replace("tusentals", "tusental")), namn="b.txt")
    assert _status(res) == _status(bas) == []
    assert res["sammanfattning"]["belopp_avprickade"] == bas["sammanfattning"]["belopp_avprickade"]


def test_enhetsmeningen_i_kronor_ger_fortfarande_kronor(kor):
    """Utan enhetsrubrik i räkningarna är meningen enda källan (anger räkningarna en enhet gäller den, issue #106)."""
    dok, _ = kor(_byt(_utan_enhetsrubriker(KON), MENING, "redovisas alla belopp i kronor"))
    assert dok["enhet"] == "kr"


# --- Not som avslutas med en rad som heter som posten (issue #41) ---

I2, I3 = HAN.index("Not 2 Medelantal anställda"), HAN.index("Not 3 Inventarier")
NOT2_HUVUD = HAN[I2:I3].splitlines()[1]


def _notrad(etikett, i_ar, i_fjol):
    """Rad i not 2 med beloppen högerställda i samma kolumner som notens huvud."""
    from sifferkontroll.konvertering.rader import tolka_rad

    rad = etikett
    for f, belopp in zip(tolka_rad(1, 1, NOT2_HUVUD).falt, (i_ar, i_fjol)):
        rad = rad.ljust(f.slut - len(belopp)) + belopp
    return rad


def _not2(*rader, sista="-6 501 000", sista_fjol="-6 249 000"):
    """Not 2 som en specifikation av Personalkostnader: två delsummor och sist en rad med postens namn."""
    ny = "\n".join(["Not 2 Personalkostnader", NOT2_HUVUD] + list(rader)
                   + [_notrad("Personalkostnader", sista, sista_fjol)]) + "\n\n"
    return HAN[:I2] + ny + HAN[I3:]


DELAR = (_notrad("Löner och ersättningar", "-5 100 000", "-4 900 000"),
         _notrad("Sociala avgifter", "-1 200 000", "-1 150 000"),
         _notrad("Summa", "-6 300 000", "-6 050 000"),
         _notrad("Pensionskostnader", "-201 000", "-199 000"),
         _notrad("Summa", "-201 000", "-199 000"))


def _s4_mot_posten(res):
    return [(k["text"], k["status"]) for k in res["kontroller"]
            if k["kontroll"] == "S4" and "mot Personalkostnader" in k["text"]]


def test_raden_med_postens_namn_gar_fore_notens_summarader(kor):
    """Noten har två Summa-rader; ingen av dem är posten. Sista raden heter som posten och är den som gäller."""
    _, res = kor(_not2(*DELAR))
    assert _s4_mot_posten(res) == [("Not 2: Personalkostnader mot Personalkostnader", "stammer")] * 2
    assert _status(res) == []


def test_raden_med_postens_namn_som_inte_stammer_avviker(kor):
    """Rättningen får inte tysta noten: stämmer raden inte med posten är det en avvikelse."""
    _, res = kor(_not2(*DELAR, sista="-6 500 000"))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert [(k["kontroll"], k["text"]) for k in fel] == [("S4", "Not 2: Personalkostnader mot Personalkostnader")]
    assert fel[0]["differens"] == 1000


def test_not_utan_rad_med_postens_namn_provas_mot_summaraden(kor):
    """Utan en rad som heter som posten gäller summaraden som förut."""
    _, res = kor(_not2(_notrad("Löner och ersättningar", "-5 300 000", "-5 050 000"),
                       _notrad("Pensionskostnader", "-1 201 000", "-1 199 000"),
                       sista="-6 501 000").replace(_notrad("Personalkostnader", "-6 501 000", "-6 249 000"),
                                                   _notrad("Summa", "-6 501 000", "-6 249 000")))
    assert _s4_mot_posten(res) == [("Not 2: Summa mot Personalkostnader", "stammer")] * 2
    assert _status(res) == []
