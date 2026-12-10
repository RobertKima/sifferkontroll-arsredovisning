"""Fynd från körningar på riktiga årsredovisningar 2026-12-10. Filerna finns inte i repot; allt här är påhittat.

1. En rad som står förskjuten i sidled (Årets resultat i eget kapital-tabellen) gav två falska avvikelser: beloppen
   hamnade mellan kolumnerna, och summan räknades utan dem.
2. Underskrifter utan rubrik och utan ort-och-datum-rad: avläsningen avbröts inte (issue #60).
3. Räkenskapsåret skrivet med hårt bindestreck (U+2011) lästes bara ur revisionsberättelsen, som nu kapas.
"""
from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.kontroller import gemensamt, summor
from sifferkontroll.konvertering import konvertera, underskrifter
from sifferkontroll.konvertering.motor import _forskjuten_rad, _rakenskapsar
from sifferkontroll.konvertering.rader import Falt


def _falt(*kanter):
    return [Falt(k - 7, k, "1", "belopp", 1) for k in kanter]


def test_forskjuten_rad_placeras_efter_avstanden():
    assert _forskjuten_rad(_falt(165, 189), [129, 150, 174]) == (1, 2)
    assert _forskjuten_rad(_falt(114, 135, 159), [129, 150, 174]) == (0, 1, 2)


def test_ett_ensamt_belopp_placeras_inte():
    assert _forskjuten_rad(_falt(165), [129, 150, 174]) is None


def test_lika_avstand_mellan_kolumnerna_gar_inte_att_avgora():
    assert _forskjuten_rad(_falt(110, 130), [100, 120, 140]) is None


def test_avstand_som_inte_ar_kolumnernas_placeras_inte():
    assert _forskjuten_rad(_falt(160, 189), [129, 150, 174]) is None


def test_rad_med_osakert_belopp_ar_inte_tom_i_andra_kolumner():
    rad = {"celler": [{"kolumn": 2, "varde": -5, "osaker": True, "text": "-5"}]}
    assert summor._cell(rad, 1) == ("osaker",)
    assert gemensamt.cell(rad, 1) == ("osaker",)
    saker = {"celler": [{"kolumn": 2, "varde": -5, "osaker": False, "text": "-5"}]}
    assert summor._cell(saker, 1) == ("tom",)
    assert gemensamt.cell(saker, 1) == ("tom",)


EK = """Årsredovisning för Testbolaget Exempel AB
559999-0001
Räkenskapsåret 2026

Förändringar i eget kapital
                                                                              Summa
                              Aktie-            Fritt eget                     eget
                             kapital               kapital                  kapital
Eget kapital 2025-01-01       50 000               412 300                  462 300
Årets resultat                                                    -61 450                 -61 450
Eget kapital 2025-12-31       50 000               350 850                  400 850
Årets resultat                                                    -20 110                 -20 110
Eget kapital 2026-12-31       50 000               330 740                  380 740
"""


def test_forskjuten_rad_i_eget_kapital_ger_ingen_avvikelse(tmp_path):
    p = tmp_path / "ar.txt"
    p.write_text(EK, encoding="utf-8")
    dok = konvertera(las(p))
    tabell = next(t for a in dok["avsnitt"] if a["typ"] == "eget_kapital" for t in a["tabeller"])
    resultat = [r for r in tabell["rader"] if r["text"] == "Årets resultat"]
    assert [[(c["kolumn"], c["varde"], c["osaker"]) for c in r["celler"]] for r in resultat] == [
        [(1, -61450, False), (2, -61450, False)], [(1, -20110, False), (2, -20110, False)]]
    assert sum("står förskjuten" in v["text"] for v in dok["varningar"]) == 2
    res = kontroller.kor(dok)
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]
    stammer = [(k["text"], k["kolumnnamn"]) for k in res["kontroller"]
               if k["kontroll"] == "S1" and k["status"] == "stammer"]
    assert ("Eget kapital 2025-12-31", "Fritt eget kapital") in stammer
    assert ("Eget kapital 2026-12-31", "Summa eget kapital") in stammer


SIDOR = [
    (1, ["Not 7 Ställda säkerheter", "                              2027-04-30   2026-04-30",
         "Fastighetsinteckning           2 500 000    2 750 000"]),
    (2, ["Årsredovisningen beslutades        2027-09-29", "Lillstad",
         "Anna Exempel                          Bo Exempel", "Ordförande",
         "2027-10-19                            2027-10-19",
         "Min revisionsberättelse har lämnats        2027-10-19", "Cecilia Exempel", "Auktoriserad revisor"]),
    (3, ["REVISIONSBERÄTTELSE", "Till bolagsstämman i Testbolaget Exempel AB, org.nr 559999-0001",
         "Jag har utfört en revision av årsredovisningen för räkenskapsåret 2026-05-01 -- 2027-04-30."]),
    (4, ["Efterhängd testpost      999 111"]),
]


def test_underskrifter_utan_rubrik_och_ort_kanns_igen_pa_revisorns_rad():
    a = underskrifter.hitta(SIDOR)
    assert a is not None and a["efter_sida"] == 2 and a["avskurna_sidor"] == [3, 4]


def test_revisorns_rad_fore_noterna_avbryter_inte():
    sidor = [SIDOR[1], SIDOR[0]]
    assert underskrifter.hitta([(1, sidor[0][1]), (2, sidor[1][1])]) is None


def test_rakenskapsar_med_hart_bindestreck():
    text = "Räkenskapsåret 2026‑05‑01 ‑ 2027‑04‑30"
    assert _rakenskapsar(text, text) == {"start": "2026-05-01", "slut": "2027-04-30"}


# --- Organisationsnumret ensamt på en rad i sidhuvudet, och notens enhet ur raden med postens namn ---

def test_organisationsnummer_ensamt_pa_en_rad_ar_sidhuvud():
    from sifferkontroll.inlasning.rensning import utan_sidhuvud_och_texter

    sidor = [(n, ["Testbolaget Exempel AB", "559999-0001", f"Rad på sida {n}          {100 + n}   {90 + n}"])
             for n in range(1, 5)]
    ut, lag, huvuden = utan_sidhuvud_och_texter(sidor)
    assert all(rader[:2] == ["", ""] and rader[2].startswith("Rad på sida") for _, rader in ut)
    assert huvuden == ["Testbolaget Exempel AB", "559999-0001"]


def test_olika_nummer_i_samma_form_ar_inte_sidhuvud():
    from sifferkontroll.inlasning.rensning import utan_sidhuvud_och_texter

    sidor = [(n, [f"55999{n}-000{n}", "Text på sidan"]) for n in range(1, 5)]
    ut, _, _ = utan_sidhuvud_och_texter(sidor)
    assert [rader[0] for _, rader in ut] == [f"55999{n}-000{n}" for n in range(1, 5)]


SKATT = """Årsredovisning för Testbolaget Exempel AB
559999-0001
Räkenskapsåret 2026
Belopp i tkr om inget annat anges.

Resultaträkning                                Not        2026        2025
Nettoomsättning                                          9 000       8 000
Övriga externa kostnader                                -6 800      -6 900
Resultat efter finansiella poster                        2 200       1 100
Skatt på årets resultat                         3         -470        -250
Årets resultat                                           1 730         850

Noter

Not 3 Skatt på årets resultat
                                                           2026        2025
Aktuell skatt                                              -440        -230
Förändring uppskjuten skatt                                 -30         -20
Skatt på årets resultat                                    -470        -250
Redovisat resultat före skatt                             2 200       1 100
Skatt beräknad enligt gällande skattesats                  -453        -227
Ej avdragsgilla kostnader                                   -17         -23
Redovisad skattekostnad                                    -470        -250
"""


def test_notens_enhet_harleds_ur_raden_med_postens_namn(tmp_path):
    """Noten har en rad som heter som posten och en rad "Redovisat resultat före skatt". Enheten ska härledas ur
    raden som kontrollen jämför, inte ur den andra."""
    p = tmp_path / "ar.txt"
    p.write_text(SKATT, encoding="utf-8")
    res = kontroller.kor(konvertera(las(p)))
    s4 = [k for k in res["kontroller"] if k["kontroll"] == "S4"]
    assert s4 and all(k["status"] == "stammer" for k in s4), [(k["status"], k.get("orsak")) for k in s4]
