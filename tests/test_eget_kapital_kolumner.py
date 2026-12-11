"""Förändringar i eget kapital: varje belopp i sin kolumn efter läget, också i pdf:er där hela sidan står i ett
textobjekt (issue #80).

Pilotfyndet: i två bolag hamnade beloppen på delraderna (Utdelning, Balanseras i ny räkning, Årets resultat) inte i
rätt kolumn, och verktyget varnade att de inte kunde tolkas säkert. Pilotfilerna finns inte i repot. Allt här är
påhittat: det fiktiva testbolaget HAN-REN med en reservfond, och tabellen satt som i issuen (fem kolumner,
avstavade rubriker på två rader, en etikett som bryts över två rader, indragna delrader).

Pdf:en byggs i det format som pilotens årsredovisningar har: varje sida ett formulärobjekt med /Matrix
[1.04 0 0 1.04 0 0.79], teckenstorlek 1 och textmatriser som "10.56 0 0 10.56 x y Tm". Dessutom står all text på
sidan i ett enda textobjekt (BT ... ET). Det sista är en slutsats av symptomen, inte bekräftat mot pilotfilen: det
är det enda av de prövade sätten att skriva sidan som ger just pilotens fel (helraderna rätt, delraderna fel).
"""
import pytest
from conftest import text
from test_kolumnrubriker import HAN_EK, _byt, _per_kolumn, _rad, _tabeller

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las, pdftext
from sifferkontroll.konvertering import konvertera
from sifferkontroll.konvertering.avsnitt import avsnittstyp

pytest.importorskip("reportlab")
from pdfbygge import bygg_pdf, ett_textobjekt, skala_textmatris, som_formular, teckenvis  # noqa: E402

HAN = text("HAN-REN", "arsredovisning_2026.txt")
FEM = ["Aktiekapital", "Reservfond", "Balanserat resultat", "Årets resultat", "Totalt"]
HOGER = [62, 75, 90, 103, 117]  # beloppens högerkanter i layouttexten

# HAN-REN:s eget kapital med aktiekapitalet delat på aktiekapital och reservfond (bundet eget kapital oförändrat).
RADER = [("Belopp vid årets ingång", ["80 000", "20 000", "5 197 104", "468 370", "5 765 474"]),
         ("Disposition enligt beslut", []),
         ("av årsstämman:", []),
         ("   Utdelning", ["", "", "-400 000", "", "-400 000"]),
         ("   Balanseras i ny räkning", ["", "", "468 370", "-468 370", "0"]),
         ("Årets resultat", ["", "", "", "520 774", "520 774"]),
         ("Belopp vid årets utgång", ["80 000", "20 000", "5 265 474", "520 774", "5 886 248"])]
VANTAT = {"Belopp vid årets ingång": dict(zip(FEM, [80_000, 20_000, 5_197_104, 468_370, 5_765_474])),
          "Utdelning": {"Balanserat resultat": -400_000, "Totalt": -400_000},
          "Balanseras i ny räkning": {"Balanserat resultat": 468_370, "Årets resultat": -468_370, "Totalt": 0},
          "Årets resultat": {"Årets resultat": 520_774, "Totalt": 520_774},
          "Belopp vid årets utgång": dict(zip(FEM, [80_000, 20_000, 5_265_474, 520_774, 5_886_248]))}

HUVUD = (_rad("Belopp i kr", dict(zip(HOGER, ["Aktie-", "Reserv-", "Balanserat", "Årets", "Totalt"]))) + "\n"
         + _rad("", dict(zip(HOGER, ["kapital", "fond", "resultat", "resultat"]))) + "\n")

BR_FORE = ("Aktiekapital                                                                                          "
           "100 000                 100 000\n")
BR_EFTER = ("Aktiekapital                                                                                           "
            "80 000                  80 000\n"
            "Reservfond                                                                                             "
            "20 000                  20 000\n")


def _arsredovisning(rader=RADER):
    tabell = "".join(_rad(e, {h: b for h, b in zip(HOGER, belopp) if b}) + "\n" for e, belopp in rader)
    return _byt(_byt(HAN, HAN_EK, HUVUD + tabell), BR_FORE, BR_EFTER)


def _pilotpdf(t, tmp_path, flytt="Tm"):
    """Pilotens format: rubriker i 11,52 och brödtext i 10,56 med teckenstorlek 1, sidan i ett formulärobjekt, och
    all text på sidan i ett textobjekt. flytt=None: varje textbit i ett eget textobjekt, som reportlab gör."""
    p = bygg_pdf(t, tmp_path / "rak.pdf", rubrikstorlek=11.52, hogerkant=540)
    p = skala_textmatris(p, tmp_path / "skalad.pdf", k=None)
    if flytt:
        p = ett_textobjekt(p, tmp_path / "textobjekt.pdf", flytt=flytt)
    return som_formular(p, tmp_path / "formular.pdf")


def _kor(sokvag):
    inlast = las(sokvag)
    dok = konvertera(inlast)
    return inlast, dok, kontroller.kor(dok)


def _avvikelser(res):
    return sorted((k["kontroll"], k["text"], k.get("kolumnnamn"), k["status"]) for k in res["kontroller"]
                  if k["status"] != "stammer")


def _vagratt(res):
    return {k["text"].split(":")[0]: k["status"] for k in res["kontroller"]
            if k["avsnittstyp"] == "eget_kapital" and "Totalt = summan" in k["text"]}


def _kolumner_och_belopp(dok):
    (t,) = _tabeller(dok, "eget_kapital")
    per = _per_kolumn(t)
    return [k["namn"] for k in t["kolumner"]], {r.strip(): {k: v for k, (v, _) in c.items()} for r, c in per.items()}


@pytest.mark.parametrize("flytt", [None, "Tm", "Td"])
def test_pilotformatet_ger_inga_varningar_och_inga_avvikelser(flytt, tmp_path):
    inlast, dok, res = _kor(_pilotpdf(_arsredovisning(), tmp_path, flytt))
    assert any("formulärobjekt" in r for r in inlast.lagningar), inlast.lagningar
    assert any("skalad textmatris" in r for r in inlast.lagningar), inlast.lagningar
    assert any("textobjekt" in r for r in inlast.lagningar) == bool(flytt), inlast.lagningar
    assert _kolumner_och_belopp(dok) == (FEM, VANTAT)
    assert dok["varningar"] == []
    assert _avvikelser(res) == []
    # Radsummorna prövas på varje rad med belopp, också delraderna.
    assert _vagratt(res) == {r.strip(): "stammer" for r, belopp in RADER if belopp}


@pytest.mark.parametrize("flytt", ["Tm", "Td"])
def test_utan_uppdelningen_hamnar_delraderna_fel(flytt, tmp_path, monkeypatch):
    """Testfilen återskapar pilotens fel: utan uppdelningen av textobjektet står delradernas belopp i fel kolumn
    eller mellan två, och kontrollerna larmar eller ger upp."""
    monkeypatch.setattr(pdftext, "_dela_textobjekt", lambda sida, ops=None: False)
    _, dok, res = _kor(_pilotpdf(_arsredovisning(), tmp_path, flytt))
    assert _kolumner_och_belopp(dok) != (FEM, VANTAT)
    assert dok["varningar"] or _avvikelser(res)


@pytest.mark.parametrize("flytt", [None, "Tm"])
def test_planterad_fel_radsumma_avviker(flytt, tmp_path):
    rader = [(e, ["", "", "-400 000", "", "-410 000"]) if e.strip() == "Utdelning" else (e, b) for e, b in RADER]
    _, dok, res = _kor(_pilotpdf(_arsredovisning(rader), tmp_path, flytt))
    assert dok["varningar"] == []
    assert _vagratt(res)["Utdelning"] == "avviker"
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert {(k["kontroll"], k["text"].split(":")[0]) for k in fel} >= {("S3", "Utdelning")}
    # Den lodräta summan i Totalt stämmer inte heller när Utdelning är fel.
    assert any(k["text"] == "Belopp vid årets utgång" and k["kolumnnamn"] == "Totalt" for k in fel), _avvikelser(res)


def test_planterat_fel_i_en_kolumn_avviker_lodratt(tmp_path):
    """Ett fel i kolumnen Balanserat resultat på en delrad: utgångsraden stämmer inte med kolumnens summa."""
    rader = [(e, ["", "", "468 730", "-468 370", "0"]) if "Balanseras" in e else (e, b) for e, b in RADER]
    _, dok, res = _kor(_pilotpdf(_arsredovisning(rader), tmp_path))
    assert dok["varningar"] == []
    fel = {(k["text"], k["kolumnnamn"]) for k in res["kontroller"] if k["status"] == "avviker"}
    assert ("Belopp vid årets utgång", "Balanserat resultat") in fel
    assert ("Balanseras i ny räkning: Totalt = summan av kolumnerna", "Totalt") in fel


def test_belopp_mellan_tva_kolumner_gissas_inte(kor):
    """Ett belopp som står mitt emellan två kolumner placeras inte: det blir osäkert, och raden och kolumnen kan
    inte kontrolleras. Inget av beloppen på raden prövas mot fel kolumn."""
    t = _arsredovisning()
    rad = next(r for r in t.splitlines() if r.strip().startswith("Utdelning"))
    mitt = (HOGER[1] + HOGER[2]) // 2  # mellan Reservfond och Balanserat resultat
    ny = _rad("   Utdelning", {mitt: "-400 000", HOGER[4]: "-400 000"})
    dok, res = kor(_byt(t, rad + "\n", ny + "\n"))
    (tab,) = _tabeller(dok, "eget_kapital")
    per = _per_kolumn(tab)["Utdelning"]
    assert [o for _, o in per.values()].count(True) == 1, per
    assert any("Utdelning" in v["text"] and "kunde inte tolkas säkert" in v["text"] for v in dok["varningar"])
    utdelning = [k for k in res["kontroller"] if k["avsnittstyp"] == "eget_kapital" and "Utdelning" in k["text"]]
    assert utdelning and {k["status"] for k in utdelning} == {"kan_ej_kontrolleras"}
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_uppdelningen_andrar_inte_en_sida_med_ett_textobjekt_per_textbit(tmp_path):
    """reportlab sätter varje textbit i ett eget textobjekt: inget att dela, och ingen lagning i loggen."""
    p = bygg_pdf(_arsredovisning(), tmp_path / "rak.pdf")
    reader = pdftext.oppna(p)
    assert not reader.lagningar.get("textobjekt")


# --- Sidor som skrivs tecken för tecken (wkhtmltopdf) delas inte ---
#
# Prövat mot en verklig fjolårsfil från wkhtmltopdf (filen ligger inte i repot): med uppdelningen per placering
# blev varje tecken en egen textbit, den fejkade fetstilen slogs ihop tecken för tecken ("RREESSUULLTTAATT...")
# och resultat- och balansräkningen försvann ur avläsningen. Testfilen nedan är påhittad (HAN-REN) och skriven
# som den filen: sidan skalad med "0.24 0 0 -0.24 28.32 813.68 cm", "1 0 0 -1 0 0 Tm", en Tj per tecken med Td
# till nästa, och avsnittsrubrikerna skrivna två gånger med liten förskjutning.


def _wkpdf(tmp_path):
    return teckenvis(bygg_pdf(HAN, tmp_path / "rak.pdf"), tmp_path / "wk.pdf", fetstil=lambda t: bool(avsnittstyp(t)))


def _utfall(sokvag):
    inlast, dok, res = _kor(sokvag)
    kontroller_ = sorted((k["kontroll"], k["text"], k.get("kolumn"), k["status"]) for k in res["kontroller"])
    return inlast, [a["typ"] for a in dok["avsnitt"]], kontroller_, res["sammanfattning"]["belopp_avprickade"]


def test_teckenvis_sida_ger_samma_avlasning_med_och_utan_uppdelningen(tmp_path, monkeypatch):
    p = _wkpdf(tmp_path)
    inlast, avsnitt, kontroller_, avprickade = _utfall(p)
    assert not any("textobjekt" in r for r in inlast.lagningar), inlast.lagningar
    assert any("dubbelskriven text" in r for r in inlast.lagningar), inlast.lagningar
    assert {"resultatrakning", "balansrakning", "eget_kapital", "noter"} <= set(avsnitt), avsnitt
    monkeypatch.setattr(pdftext, "_dela_textobjekt", lambda sida, ops=None: False)
    _, avsnitt_utan, kontroller_utan, avprickade_utan = _utfall(p)
    assert (avsnitt, kontroller_, avprickade) == (avsnitt_utan, kontroller_utan, avprickade_utan)


def test_utan_sparren_forsvinner_rakningarna(tmp_path, monkeypatch):
    """Testfilen återskapar felet från den verkliga filen när spärren för teckenvis text tas bort."""
    monkeypatch.setattr(pdftext, "TECKENVIS_ANDEL", 2)
    inlast, avsnitt, _, _ = _utfall(_wkpdf(tmp_path))
    assert any("textobjekt" in r for r in inlast.lagningar)
    assert "resultatrakning" not in avsnitt and "balansrakning" not in avsnitt, avsnitt


def test_visad_langd():
    from pypdf.generic import ArrayObject, ByteStringObject, NumberObject, TextStringObject

    assert pdftext._visad_langd([ByteStringObject(b"\x00\x0f")], b"Tj") == 2  # ett tecken i ett CID-typsnitt
    assert pdftext._visad_langd([TextStringObject("R")], b"Tj") == 1
    assert pdftext._visad_langd([TextStringObject("5 197 104")], b"Tj") == 9
    assert pdftext._visad_langd([ArrayObject([TextStringObject("Ak"), NumberObject(-20),
                                              TextStringObject("tie")])], b"TJ") == 5
