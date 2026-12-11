"""Issue #77: fjolårsfiler som en e-signeringstjänst har gjort om (OpenPDF, modifierad med iText 5.5.8).

Varje sida är ett formulärobjekt som speglar y och skalar 0,75, och texten ritas med teckenstorlek 327,68 under en
liten skala i CTM: "q 0.0346 0 0 0.0346 0 0 cm BT /F1 327.68 Tf 1 0 0 -1 x y Tm (...) Tj ... ET Q". Med flera
textbitar i samma BT räknade pypdf:s layoutläge mellanslagen i textrymd och avstånden i sidans enheter, så
kolumnerna klistrades ihop ("Not2025-12-31 2024-12-31", "(Tkr) 2025 2024 2023 2022", "1 905 1 720" i en cell). S8
jämförde då fel kolumner och flerårsöversiktens äldre år blev gråa. Testfilerna är påhittade bolag i testkorpusen,
satta som pdf och omskrivna med pdfbygge.esignerad.

Oavsett orsak: en tabell vars kolumnrubrik har flera år i ett fält jämförs aldrig som om den hade en kolumn. S8 blir
då "kan inte kontrolleras" med skälet."""
import re

import pytest
from conftest import text
from varianter import plantera

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.inlasning.pdftext import layouttext, oppna
from sifferkontroll.konvertering import konvertera
from sifferkontroll.kontroller.gemensamt import hopklistrad, kolumnens_ar

pytest.importorskip("reportlab")
from pdfbygge import bygg_pdf, esignerad  # noqa: E402

BOLAG = ["KON-REN", "HAN-REN", "FAS-REN", "HOL-REN"]
AR, FG = "arsredovisning_2026.txt", "fg_arsredovisning_2025.txt"


def _tabeller(dok):
    """Det som kolumnerna avgör: varje tabells kolumnrubriker och varje rads text och belopp."""
    return [(a["typ"], [([k["namn"] for k in t["kolumner"]],
                         [(r["text"], [(c["kolumn"], c["varde"], c["osaker"]) for c in r.get("celler", [])])
                          for r in t["rader"]]) for t in a["tabeller"]]) for a in dok["avsnitt"]]


def _fjolar(bolag, tmp_path, per_textbit=False, t=None):
    rak = bygg_pdf(t if t is not None else text(bolag, FG), tmp_path / "fjol_rak.pdf")
    return rak, esignerad(rak, tmp_path / "fjol_esignerad.pdf", per_textbit=per_textbit)


def _ar(bolag, tmp_path, t=None):
    return konvertera(las(bygg_pdf(t if t is not None else text(bolag, AR), tmp_path / "ar.pdf")))


def test_testfilen_har_pilotens_monster(tmp_path):
    """Testfilen ska ha mönstret i issuen, annars prövar testerna inget: speglad yttre CTM med skala 0,75, Tf 327,68
    och en liten skala per textbit, Tm "1 0 0 -1 x y", och producenten från pilotfilerna."""
    import pypdf
    from pypdf.generic import ContentStream

    _, e = _fjolar("HAN-REN", tmp_path)
    r = pypdf.PdfReader(str(e))
    assert "OpenPDF" in r.metadata["/Producer"] and "iText" in r.metadata["/Producer"]
    tj_per_bt = []
    for sida in r.pages:
        form = sida["/Resources"]["/XObject"]["/Xf1"].get_object()
        ops = ContentStream(form, None).operations
        cm = [[float(v) for v in o] for o, op in ops if op == b"cm"]
        assert cm[0] == [0.75, 0, 0, -0.75, 0, pytest.approx(float(sida.mediabox.height))]
        assert all(0.01 < m[0] < 0.1 and m[0] == m[3] for m in cm[1:])
        assert {float(o[1]) for o, op in ops if op == b"Tf"} == {327.68}
        assert all([float(v) for v in o[:4]] == [1, 0, 0, -1] for o, op in ops if op == b"Tm")
        tj_per_bt += _tj_per_bt(ops)
    # Flera textbitar i samma BT: det som klistrade ihop kolumnerna.
    assert max(tj_per_bt) > 1


def _tj_per_bt(ops):
    n, ut = 0, []
    for _, op in ops:
        if op == b"BT":
            n = 0
        elif op == b"Tj":
            n += 1
        elif op == b"ET":
            ut.append(n)
    return ut


def test_kolumnerna_klistrades_ihop_utan_lagningen(tmp_path, monkeypatch):
    """Spärr mot att testfilen slutar visa felet: utan omräkningen ger den pilotens hopklistrade kolumner."""
    from sifferkontroll.inlasning import pdftext

    monkeypatch.setattr(pdftext, "_normalisera_ctm", lambda sida, ops=None: False)
    # Uppdelningen per fält (issue #80) lagar också en del av felet; den stängs av så att spärren visar det.
    monkeypatch.setattr(pdftext, "_dela_textobjekt", lambda sida, ops=None: False)
    _, e = _fjolar("KON-REN", tmp_path)
    sidor = [layouttext(s) for s in oppna(e).pages]
    assert any(re.search(r"Not\s?2025-12-31 2024-12-31", s) for s in sidor)
    assert any(re.search(r"Belopp i tkr\s+2025 2024 2023 2022", s) for s in sidor)


@pytest.mark.parametrize("per_textbit", [False, True])
@pytest.mark.parametrize("fil", [FG, AR])
@pytest.mark.parametrize("bolag", BOLAG + ["k2-testpaket"])
def test_samma_kolumner_som_skriven_normalt(bolag, fil, per_textbit, tmp_path):
    """Samma innehåll skrivet normalt och som e-signeringstjänsten gör det ger samma tabeller: kolumnrubriker, rader
    och belopp. per_textbit=True är utdraget i issuen ordagrant (en BT per textbit), som lästes rätt redan förut."""
    rak = bygg_pdf(text(bolag, fil), tmp_path / "rak.pdf")
    e = esignerad(rak, tmp_path / "esignerad.pdf", per_textbit=per_textbit)
    inlast = las(e)
    if not per_textbit:
        assert any("skalad CTM" in rad for rad in inlast.lagningar), inlast.lagningar
    assert _tabeller(konvertera(inlast)) == _tabeller(konvertera(las(rak)))


def test_tabellerna_i_testfilen(tmp_path):
    """Testfilen har det som issuen räknar upp: resultaträkning, balansräkning med två årskolumner och notkolumn,
    flerårsöversikt med fyra år och en not med två kolumner."""
    _, e = _fjolar("HAN-REN", tmp_path)
    dok = konvertera(las(e))
    typer = {a["typ"]: a for a in dok["avsnitt"]}
    assert "resultatrakning" in typer
    br = typer["balansrakning"]["tabeller"][0]
    assert [kolumnens_ar(k["namn"]) for k in br["kolumner"]] == [2025, 2024]
    assert any(r.get("not") for r in br["rader"])
    fl = typer["flerarsoversikt"]["tabeller"][0]
    assert [kolumnens_ar(k["namn"]) for k in fl["kolumner"]] == [2025, 2024, 2023, 2022]
    noter = [t for t in typer["noter"]["tabeller"] if len(t["kolumner"]) == 2
             and all(kolumnens_ar(k["namn"]) for k in t["kolumner"])]
    assert noter


@pytest.mark.parametrize("bolag", BOLAG)
def test_inga_avvikelser_nar_siffrorna_stammer(bolag, tmp_path):
    """Årets årsredovisning mot den e-signerade fjolårsfilen: 0 avvikelser och inget som inte kan kontrolleras, och
    flerårsöversiktens äldre år prövas mot fjolårets."""
    _, e = _fjolar(bolag, tmp_path)
    res = kontroller.kor(_ar(bolag, tmp_path), fjolar=konvertera(las(e)))
    fel = [(k["kontroll"], k["text"], k["status"], k.get("orsak")) for k in res["kontroller"]
           if k["status"] != "stammer"]
    assert fel == []
    aldre = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "flerarsoversikt"
             and re.match(r"20(23|22) mot samma år", k["text"].split(": ", 1)[-1])]
    assert aldre and all(k["status"] == "stammer" for k in aldre)
    assert any(k["kontroll"] == "S8" and k["avsnittstyp"] == "noter" for k in res["kontroller"])


def test_omklassificering_i_jamforelseaaret_avviker(tmp_path):
    """Piloten vill ha rött när jämförelseåret har en omklassificering som inte fanns i fjolårets årsredovisning:
    20 000 flyttade från Kundfordringar till Övriga fordringar i årets jämförelsekolumn. Summorna står still, så bara
    S8 kan se det, och det ska den göra även när fjolåret är e-signerat."""
    t, kund = plantera(text("HAN-REN", AR), "Kundfordringar", 1, -20000)
    t, ovr = plantera(t, "Övriga fordringar", 1, 20000)
    _, e = _fjolar("HAN-REN", tmp_path)
    res = kontroller.kor(_ar("HAN-REN", tmp_path, t), fjolar=konvertera(las(e)))
    avviker = sorted((k["kontroll"], k["text"].split(":")[0], k["angivet"], k["beraknat"]) for k in res["kontroller"]
                     if k["status"] == "avviker")
    assert avviker == [("S8", "Kundfordringar", kund, 2610000), ("S8", "Övriga fordringar", ovr, 62000)]
    assert not [k for k in res["kontroller"] if k["status"] == "kan_ej_kontrolleras"]


# ---------- skyddet oavsett orsak ----------

@pytest.mark.parametrize("namn", ["2024-12-312023-12-31", "2025-12-31 2024-12-31", "(Tkr) 2024 2023 2022 2021",
                                  "Not2025-12-312024-12-31", "2025-01-01–2024-01-01– 2025-12-312024-12-31",
                                  "2024/25 2023/24"])
def test_hopklistrade_rubriker_ger_inget_ar(namn):
    assert hopklistrad(namn)
    assert kolumnens_ar(namn) is None


@pytest.mark.parametrize("namn,ar", [("2025-12-31", 2025), ("2025-01-01– 2025-12-31", 2025), ("2025-01-01–", 2025),
                                     ("2024/25", 2025), ("2024/2025", 2025), ("2024-07-01–2025-06-30", 2025),
                                     ("Belopp i tkr 2025", 2025)])
def test_en_rubrik_ar_inte_hopklistrad(namn, ar):
    assert not hopklistrad(namn)
    assert kolumnens_ar(namn) == ar


def _limma(t, rubrik):
    """Texten med kolumnerna i avsnittet som börjar med rubrik hopklistrade, som pilotfilen lästes: datumen i
    rubriken utan mellanrum ("2024-12-312023-12-31"), och åren och beloppen med ett mellanslag ("2024 2023")."""
    ut, i = [], False
    for rad in t.split("\n"):
        if rad.startswith("=== SIDA"):
            i = False
        elif rad.strip() == rubrik:
            i = True
        if i:
            rad = re.sub(r"((?:19|20)\d\d-\d\d-\d\d)\s+(?=(?:19|20)\d\d)", r"\1", rad)
            rad = re.sub(r"(?<=\d)\s{3,}(?=-?\d)", " ", rad)
        ut.append(rad)
    return "\n".join(ut)


def _kor_text(tmp_path, ar, fg):
    (tmp_path / "ar.txt").write_text(ar, encoding="utf-8")
    (tmp_path / "fjol.txt").write_text(fg, encoding="utf-8")
    return kontroller.kor(konvertera(las(tmp_path / "ar.txt")), fjolar=konvertera(las(tmp_path / "fjol.txt")))


def test_hopklistrad_balansrakning_i_fjol_kan_inte_kontrolleras(tmp_path):
    """Förut: "Övriga fordringar står 38, beräknat 42" och differenser som 287 mot 3 287 312. Nu: kan inte
    kontrolleras, med fjolårets rubrik i skälet, och ingen S8-avvikelse."""
    fg = _limma(text("KON-REN", FG), "Balansräkning")
    res = _kor_text(tmp_path, text("KON-REN", AR), fg)
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "balansrakning"]
    assert s8 and all(k["status"] == "kan_ej_kontrolleras" for k in s8)
    assert all("kolumnrubriken i fjolårets balansräkning är flera år i ett fält ('2025-12-312024-12-31')"
               in k["orsak"] for k in s8)
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["status"] == "avviker"]


def test_hopklistrad_flerarsoversikt_i_fjol_ger_skalet(tmp_path):
    """Förut blev de äldre åren gråa utan att skälet sades, eller lästes i ordning som om rubriken saknade år."""
    fg = _limma(text("KON-REN", FG), "Flerårsöversikt")
    res = _kor_text(tmp_path, text("KON-REN", AR), fg)
    fl = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "flerarsoversikt"]
    assert len(fl) == 1 and fl[0]["status"] == "kan_ej_kontrolleras"
    assert "fjolårets flerårsöversikt är flera år i ett fält" in fl[0]["orsak"]
    assert fl[0].get("omfattar")
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["status"] == "avviker"]


def test_hopklistrad_tabell_i_ar_jamfors_inte(tmp_path):
    """Samma skydd när årets tabell är den hopklistrade: ingen cell knyts till jämförelseåret."""
    ar = _limma(text("KON-REN", AR), "Balansräkning")
    res = _kor_text(tmp_path, ar, text("KON-REN", FG))
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "balansrakning"]
    assert s8 and all(k["status"] == "kan_ej_kontrolleras" and "årets balansräkning är flera år i ett fält"
                      in k["orsak"] for k in s8)
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["status"] == "avviker"]


def test_utan_lagningen_avviker_inget_mot_fjolaret(tmp_path, monkeypatch):
    """Skyddet oavsett orsak, på pilotens trasiga läsning: utan omräkningen i inläsningen blir rubrikraden
    "Belopp i tkr Not2025-12-31 2024-12-31" ingen kolumnrubrik, och tabellen fick en kolumn utan namn som lästes
    efter läge (13 falska S8-avvikelser, t.ex. 287 mot 3 287 312). Nu jämförs ingen sådan tabell, och skälet sägs."""
    from sifferkontroll.inlasning import pdftext

    monkeypatch.setattr(pdftext, "_normalisera_ctm", lambda sida, ops=None: False)
    # Uppdelningen per fält (issue #80) lagar också en del av felet; den stängs av så att spärren visar det.
    monkeypatch.setattr(pdftext, "_dela_textobjekt", lambda sida, ops=None: False)
    _, e = _fjolar("KON-REN", tmp_path)
    res = kontroller.kor(_ar("KON-REN", tmp_path), fjolar=konvertera(las(e)))
    assert not [(k["kontroll"], k["text"]) for k in res["kontroller"]
                if k["kontroll"] in ("S8", "S11") and k["status"] == "avviker"]
    br = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "balansrakning"]
    assert br and all(k["status"] == "kan_ej_kontrolleras" and "fjolårets balansräkning är flera år i ett fält "
                      "('Belopp i tkr Not2025-12-31 2024-12-31')" in k["orsak"] for k in br)
    fl = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "flerarsoversikt"]
    assert fl and all("fjolårets flerårsöversikt är flera år i ett fält" in k["orsak"] for k in fl)
    # Noten med ingående och utgående värden ("Ingående anskaffningsvärde beräknas fel" i piloten): S8 och S11 säger
    # varför i stället för att jämföra med den hopklistrade kolumnen eller tyst hoppa över den.
    noten = [k for k in res["kontroller"] if k["kontroll"] in ("S8", "S11") and k["avsnittstyp"] == "noter"
             and "Not 3 Inventarier" in (k.get("jamfort_med") or "")]
    assert {k["kontroll"] for k in noten} == {"S8", "S11"}
    assert all(k["status"] == "kan_ej_kontrolleras" and "flera år i ett fält ('2025 2024')" in k["orsak"]
               for k in noten), [(k["kontroll"], k["text"], k.get("orsak")) for k in noten]


# ---------- flerårsöversikten med rubrik, enhet och år på en rad ----------

def _flerar_pa_en_rad(t, mellan=3, tat=False):
    """Fjolårets flerårsöversikt som i pilotfilen: rubriken, enheten och åren på en rad, "Flerårsöversikt (Tkr)
    2024   2023   2022 2021", i stället för rubriken på egen rad och "Belopp i tkr" på kolumnraden. mellan är antalet
    blanksteg mellan rubriken och "(Tkr)" (1: ett fält, 3: två fält); tat sätter de två sista åren i ett fält."""
    rader = t.split("\n")
    i = next(i for i, r in enumerate(rader) if r.strip() == "Flerårsöversikt")
    m = re.match(r"Belopp i t?kr\s+", rader[i + 1])
    ar = rader[i + 1][m.end():]
    if tat:
        ar = re.sub(r"(\d{4})\s+(\d{4})$", lambda x: " " * (len(x.group(0)) - 9) + f"{x.group(1)} {x.group(2)}", ar)
    ny = ("Flerårsöversikt" + " " * mellan + "(Tkr)").ljust(m.end() - 1) + " " + ar
    return "\n".join(rader[:i] + [ny] + rader[i + 2:])


@pytest.mark.parametrize("mellan,tat", [(1, False), (3, False), (3, True)])
def test_flerarsoversikt_med_rubrik_enhet_och_ar_pa_en_rad(mellan, tat, tmp_path):
    """Förut blev raden en del av förvaltningsberättelsen med kolumnerna ['(Tkr) 2025', '2024', None, '2023 2022'],
    och S8 sade "ingen flerårsöversikt hittades i fjolårets årsredovisning". Nu: en flerårsöversikt i tkr med åren
    2025 till 2022, och de äldre åren prövas mot årets."""
    t = _flerar_pa_en_rad(text("KON-REN", FG), mellan, tat)
    _, e = _fjolar("KON-REN", tmp_path, t=t)
    fjol = konvertera(las(e))
    fl = [t_ for a in fjol["avsnitt"] if a["typ"] == "flerarsoversikt" for t_ in a["tabeller"]]
    assert len(fl) == 1
    assert [k["namn"] for k in fl[0]["kolumner"]] == ["2025", "2024", "2023", "2022"]
    assert (fl[0]["enhet"], fl[0]["enhet_kalla"]) == ("tkr", "tabell")
    assert fl[0]["rader"][0]["text"] == "Nettoomsättning"
    assert [c["varde"] for c in fl[0]["rader"][0]["celler"]] == [13486, 12390, 11050, 9870]
    res = kontroller.kor(_ar("KON-REN", tmp_path), fjolar=fjol)
    assert [(k["kontroll"], k["text"]) for k in res["kontroller"] if k["status"] != "stammer"] == []
    aldre = {k["text"].split(": ")[1][:4] for k in res["kontroller"]
             if k["kontroll"] == "S8" and k["avsnittstyp"] == "flerarsoversikt"}
    assert {"2024", "2023"} <= aldre


def test_aldre_ar_som_skiljer_3_tkr_avviker(tmp_path):
    """Ett äldre år i årets flerårsöversikt som skiljer 3 tkr från fjolårets (2023: 11 053 mot 11 050) avviker, också
    när fjolårets översikt har rubrik, enhet och år på en rad i en e-signerad fil."""
    t, nytt = plantera(text("KON-REN", AR), "Nettoomsättning  ", 3, 3)
    assert nytt == 11053
    _, e = _fjolar("KON-REN", tmp_path, t=_flerar_pa_en_rad(text("KON-REN", FG), 3, True))
    res = kontroller.kor(_ar("KON-REN", tmp_path, t), fjolar=konvertera(las(e)))
    avviker = [(k["kontroll"], k["text"], k["angivet"], k["beraknat"]) for k in res["kontroller"]
               if k["status"] == "avviker"]
    assert avviker == [("S8", "Nettoomsättning: 2023 mot samma år i fjolårets flerårsöversikt", 11053, 11050)]


# ---------- tillbakagångar mot 0.4.10 (uppföljning av issue #77) ----------

def _rr_rubrik_ihop(t, ar=2026):
    """Resultaträkningens rubrikrad som i fyra testbanksfiler (ReportLab): perioderna och ordet Not ihopklistrade på
    en rad, "Belopp i kr   2026-01-01–2026-12-31Not 2025-01-01–2025-12-31", medan beloppen står i två tydliga
    kolumner."""
    rader = t.split("\n")
    i = next(i for i, r in enumerate(rader) if r.startswith("Belopp i kr") and f"{ar}-01-01" in r)
    ny = "Belopp i kr".ljust(60) + f"{ar}-01-01–{ar}-12-31Not {ar - 1}-01-01–{ar - 1}-12-31"
    return "\n".join(rader[:i] + [ny] + rader[i + 2:])


def test_ihopklistrad_rubrikrad_over_tva_beloppskolumner_jamfors(tmp_path):
    """Spärren slår bara till när kolumnerna verkligen inte gick att skilja åt (färre beloppskolumner än rubriken har
    år). Här har tabellen två kolumner för två år: läget avgör som i 0.4.10, och S8 prövar resultaträkningen. Med för
    bred spärr tappade filerna 14–16 avprickade belopp var."""
    t = _rr_rubrik_ihop(text("HAN-REN", AR))
    assert "Belopp i kr" + " " * 49 + "2026-01-01–2026-12-31Not 2025-01-01–2025-12-31" in t
    res = _kor_text(tmp_path, t, text("HAN-REN", FG))
    bas = _kor_text(tmp_path, text("HAN-REN", AR), text("HAN-REN", FG))
    assert [(k["kontroll"], k["text"], k.get("orsak")) for k in res["kontroller"] if k["status"] != "stammer"] == []
    rr = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "resultatrakning"]
    assert rr and len(rr) == len([k for k in bas["kontroller"] if k["kontroll"] == "S8"
                                  and k["avsnittstyp"] == "resultatrakning"])
    assert res["sammanfattning"]["belopp_avprickade"] == bas["sammanfattning"]["belopp_avprickade"]


def _wk(bolag, fil, tmp_path, namn):
    from pdfbygge import wkhtmltopdf_lik

    rak = bygg_pdf(text(bolag, fil), tmp_path / f"{namn}_rak.pdf", storlek=11, rubrikstorlek=12)
    return wkhtmltopdf_lik(rak, tmp_path / f"{namn}.pdf")


def test_wkhtmltopdf_filen_har_formatets_monster(tmp_path):
    """Testfilen ska ha formatet, annars prövar testet inget: CTM 0,24 med speglad y, teckenstorlek 42–50, tecken
    för tecken med Td i samma BT, och dubbelskrivna rubriker (fejkad fetstil)."""
    import pypdf
    from pypdf.generic import ContentStream

    r = pypdf.PdfReader(str(_wk("HAN-REN", FG, tmp_path, "fjol")))
    assert r.metadata["/Creator"].startswith("wkhtmltopdf") and r.metadata["/Producer"].startswith("Qt")
    ops = ContentStream(r.pages[3].get_contents(), None).operations
    assert [float(v) for v in ops[1][0]] == [0.24, 0, 0, -0.24, 28.32, 813.68]
    grader = {round(float(o[1]), 1) for o, op in ops if op == b"Tf"}
    assert grader and all(42 <= g <= 50 for g in grader), grader
    assert sum(op == b"Td" for _, op in ops) > 10 * sum(op == b"BT" for _, op in ops) / 2
    tj = [str(o[0]) for o, op in ops if op == b"Tj"]
    assert "".join(tj).count("Balansräkning") >= 2  # rubriken skriven två gånger


@pytest.mark.parametrize("bolag", ["KON-REN", "HAN-REN"])
def test_wkhtmltopdf_samma_utfall_med_och_utan_omrakningen(bolag, tmp_path, monkeypatch):
    """CTM-omräkningen är neutral för wkhtmltopdf: samma layouttext och samma kontrollutfall med och utan den. Förut
    slog den till och en verklig fjolårsfil gick från 149 till 133 avprickade belopp; i testfilen från 122 till 22."""
    from sifferkontroll.inlasning import pdftext

    ar, fjol = _wk(bolag, AR, tmp_path, "ar"), _wk(bolag, FG, tmp_path, "fjol")

    def kor():
        lay = [[pdftext.layouttext(s) for s in pdftext.oppna(p).pages] for p in (ar, fjol)]
        inlast = las(fjol)
        res = kontroller.kor(konvertera(las(ar)), fjolar=konvertera(inlast))
        utfall = [(k["kontroll"], k["text"], k["kolumn"], k["status"], k.get("angivet"), k.get("beraknat"))
                  for k in res["kontroller"]]
        return lay, utfall, res["sammanfattning"], inlast.lagningar

    med = kor()
    assert not any("skalad CTM" in rad for rad in med[3]), med[3]
    monkeypatch.setattr(pdftext, "_normalisera_ctm", lambda sida, ops=None: False)
    utan = kor()
    assert med[0] == utan[0]
    assert med[1] == utan[1]
    assert med[2] == utan[2]
    assert med[2]["belopp_avprickade"] > 100
