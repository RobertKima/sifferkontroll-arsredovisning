"""Två kontrollkolumner i fliken Årsredovisning (issue #44): en för årets belopp och en för jämförelseåret, så att
man ser vad som prövades för varje belopp och utfallet utan att öppna cellanteckningar. Anteckningarna finns kvar.

Tabeller med fler än två beloppskolumner:
- Flerårsöversikten har ett år per kolumn. Årets år står i kolumnen för årets belopp; jämförelseåret och de äldre
  åren står i kolumnen för jämförelseåret, en rad per år med året först. De äldre åren prövas som jämförelseåret
  (mot fjolårets årsredovisning), så de hör hemma där.
- Eget kapital-tabellen har en kolumn per post (Aktiekapital, Balanserat, ...), och året står i raden, inte i
  kolumnen. Allt står i den första kontrollkolumnen, en rad per post med postens namn först. Att gissa vilket år en
  rad i tabellen gäller vore att gissa.

Bara påhittade bolag och belopp: k2-testpaketet i testkorpusen."""
import re

import pytest
from conftest import KORPUS
from openpyxl import load_workbook

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

KOD = re.compile(r"\bS[1-9]\b")
AR = rapport.FORSTA_BELOPPSKOLUMN + 4  # k2-testpaketets bredaste tabell har fyra beloppskolumner
JMF = AR + 1  # kontrollkolumnerna står direkt efter den sista beloppskolumnen
STATUSORD = {rapport.GRON: ("Stämmer",), rapport.ROD: ("Avviker",), rapport.RANDIG: ("Bara i summa",),
             rapport.GRA: ("Ej kontrollerat", "Ej helt kontrollerat")}


@pytest.fixture(scope="module")
def ws(tmp_path_factory):
    k2 = KORPUS / "k2-testpaket"
    dok = konvertera(las(k2 / "arsredovisning_2026.txt"))
    res = kontroller.kor(dok, fjolar=konvertera(las(k2 / "fg_arsredovisning_2025.txt")))
    p = rapport.skriv(dok, res, tmp_path_factory.mktemp("k44") / "rapport.xlsx")
    return load_workbook(p)["Årsredovisning"]


def _rader(ws, text, sida=None):
    return [r for r in ws.iter_rows(min_row=4) if r[1].value == text and (sida is None or r[0].value == sida)]


def _huvud(ws, rad):
    """Rubrikraden för tabellen som raden står i."""
    for r in range(rad[0].row, 3, -1):
        if ws.cell(row=r, column=1).value == "Sida":
            return [c.value for c in ws[r]]
    raise AssertionError(rad[0].row)


def _farg(c):
    return (c.fill.fgColor.rgb or "")[-6:]


def test_rubrikerna_i_en_tabell_med_tva_ar(ws):
    rad = _rader(ws, "Kundfordringar", sida=4)[0]
    huvud = _huvud(ws, rad)
    assert huvud[AR - 1] == "Kontroll av årets belopp"
    assert huvud[JMF - 1] == "Kontroll av jämförelseåret"


def test_kundfordringar_avviker_bara_i_jamforelsearet(ws):
    rad = _rader(ws, "Kundfordringar", sida=4)[0]
    assert rad[AR - 1].value == ("Bara i summa: ingår i summan Summa kortfristiga fordringar, som stämmer. Beloppet "
                                 "är inte prövat mot något annat.")  # issue #43
    assert rad[JMF - 1].value == ("Avviker (mot fjolårets årsredovisning): står 1 100 000, i fjolårets "
                                  "årsredovisning 1 080 000, differens 20 000. Det här prövades och stämde: ingår i summan Summa kortfristiga "
                                  "fordringar.")


def test_gratt_belopp_har_skalet_i_kolumnen(ws):
    rad = _rader(ws, "Personalkostnader", sida=3)[0]
    # Raden hänvisar till not 2, som saknas: avviker i båda åren (beslut 2026-12-10).
    for kol in (AR, JMF):
        assert rad[kol - 1].value.startswith("Avviker: raden hänvisar till not 2, men den noten finns inte i "
                                             "årsredovisningen."), rad[kol - 1].value
    rad = _rader(ws, "Handelsvaror", sida=3)[0]
    assert rad[AR - 1].value.startswith("Ej kontrollerat: beloppet ingår i 'Summa rörelsekostnader' (sida 3), som "
                                        "avviker")


def test_varje_fargat_belopp_har_text_med_sitt_utfall(ws):
    """I tabeller med en eller två beloppskolumner: kolumn 1 hör till årets kontrollkolumn, kolumn 2 till
    jämförelseårets, och texten börjar med statusen som färgen visar."""
    sett = 0
    for r in ws.iter_rows(min_row=4):
        huvud = None
        for i in (0, 1):
            c = r[rapport.FORSTA_BELOPPSKOLUMN - 1 + i]
            if _farg(c) not in STATUSORD:
                continue
            huvud = huvud or _huvud(ws, r)
            tva_ar = (None, "Kontroll av jämförelseåret")
            if huvud[AR - 1] != "Kontroll av årets belopp" or huvud[JMF - 1] not in tva_ar:
                continue
            text = r[AR - 1 + i].value
            assert text and text.startswith(STATUSORD[_farg(c)]), (r[1].value, i, text)
            assert c.comment  # anteckningen finns kvar
            sett += 1
    assert sett > 100


def test_flerarsoversikten_aret_for_sig_och_aldre_ar_med_jamforelsearet(ws):
    rad = _rader(ws, "Nettoomsättning", sida=2)[0]
    huvud = _huvud(ws, rad)
    assert huvud[AR - 1] == "Kontroll av årets belopp"
    assert huvud[JMF - 1] == "Kontroll av jämförelseåret och tidigare år"
    assert rad[AR - 1].value.startswith("Avviker (mot Nettoomsättning i resultaträkningen): står 8 540, beräknat "
                                        "8 450, differens 90.")
    rader = rad[JMF - 1].value.split("\n")
    assert [t.split(":")[0] for t in rader] == ["2025", "2024", "2023"]
    assert all(t.split(": ", 1)[1].startswith("Stämmer: ") for t in rader), rader
    assert "mot samma år i fjolårets flerårsöversikt" in rader[2]


def test_eget_kapital_en_rad_per_post(ws):
    rad = _rader(ws, "Belopp vid årets utgång", sida=2)[0]
    huvud = _huvud(ws, rad)
    assert huvud[AR - 1] == "Kontroll per kolumn" and huvud[JMF - 1] is None
    rader = rad[AR - 1].value.split("\n")
    assert [t.split(": ")[0] for t in rader] == ["Aktiekapital", "Balanserat", "Årets resultat", "Totalt"]
    assert rader[0] == ("Aktiekapital: Stämmer: summan av raderna, ingår i radens summa i eget kapital-tabellen, mot "
                        "Aktiekapital i balansräkningen.")
    assert rad[JMF - 1].value is None


def test_ingen_kod_eller_tankstreck_i_kontrollkolumnerna(ws):
    sett = 0
    for r in ws.iter_rows(min_row=4):
        for c in (r[AR - 1], r[JMF - 1]):
            if isinstance(c.value, str) and not c.value.startswith("Kontroll"):
                assert not KOD.search(c.value) and "–" not in c.value and "—" not in c.value, c.value
                sett += 1
    assert sett > 100
