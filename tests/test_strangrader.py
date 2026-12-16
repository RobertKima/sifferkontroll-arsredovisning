"""Issue #97: flera kolumner i samma textvisning, där kolumnernas läge bara framgår av teckenbredderna,
mellanslagen och förskjutningarna inne i visningen.

Mönster A: tabellen över förändringar i eget kapital fick sex kolumner i stället för tre, och "Vid årets slut"
summerades mot tomma kolumner. Mönster B: en antalsnot med fyra kolumner och små tal fick talen i fel kolumner, och
summaraden stämde inte. pypdf:s layoutläge skriver en textvisning tecken för tecken och mäter luckorna inne i den i
mellanslag, inte i sidans gemensamma teckenbredd, så beloppen flyttas åt höger ju större luckor som står före dem.

Två sätt att skriva raden prövas (pdfbygge.en_strang_per_rad):
- "mellanslag": hela raden en sträng, kolumnerna åtskilda av mellanslag (med eller utan ordavstånd, Tw). Så beskrev
  issuen filerna.
- "forskjutning": radnamnet i ett eget textobjekt och resten av raden i en TJ där nästa kolumn följer efter en stor
  förskjutning, med teckenstorlek 1 och en speglad textmatris. Så är de två verkliga filerna skrivna, enligt
  genomgången 2026-12-16; TJ är färre än hälften av sidans textvisningar, så uppdelningen av TJ (#86) rör dem inte.

De verkliga filerna finns inte i repot. Allt här är påhittat: det fiktiva testbolaget HAN-REN med eget
kapital-tabellen och antalsnoten ur issuen (andra belopp), satt som pdf och omskriven.
"""
import pytest
from conftest import text
from test_kolumnrubriker import HAN_EK, _byt, _per_kolumn, _rad, _tabeller

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las, pdftext
from sifferkontroll.konvertering import konvertera

pytest.importorskip("reportlab")
from pdfbygge import bygg_pdf, en_strang_per_rad  # noqa: E402

HAN = text("HAN-REN", "arsredovisning_2026.txt")

# --- A: eget kapital med tre kolumner, avstavade rubriker och tomma celler ---

TRE = ["Aktiekapital", "Balanserat resultat", "Årets resultat"]
HOGER_EK = [66, 78, 90]
EK_RADER = [("Belopp vid årets ingång", ["100 000", "", "468 370"]),
            ("Omföring av fjolårets resultat", ["", "468 370", "-468 370"]),
            ("Fusionsdifferens", ["", "4 797 104", ""]),
            ("Årets resultat", ["", "", "520 774"]),
            ("Vid årets slut", ["100 000", "5 265 474", "520 774"])]
EK_VANTAT = {"Belopp vid årets ingång": {"Aktiekapital": 100_000, "Årets resultat": 468_370},
             "Omföring av fjolårets resultat": {"Balanserat resultat": 468_370, "Årets resultat": -468_370},
             "Fusionsdifferens": {"Balanserat resultat": 4_797_104},
             "Årets resultat": {"Årets resultat": 520_774},
             "Vid årets slut": dict(zip(TRE, [100_000, 5_265_474, 520_774]))}

# --- B: antalsnot med fyra kolumner och ensiffriga och tvåsiffriga tal ---

NOT2 = """                                                                                                             2026                     2025
Medelantalet anställda                                                                                          12                      12
"""
HOGER_ANT = [62, 70, 78, 86]
ANT_RADER = [("Sverige", ["11", "6", "15", "11"]),
             ("Norge", ["6", "3", "7", "4"]),
             ("Totalt dotterföretag", ["17", "9", "22", "15"])]
FYRA = ["2026", "Varav män", "2025", "Varav män"]


def _text(ek=EK_RADER, ant=ANT_RADER):
    huvud = (_rad("Belopp i kr", dict(zip(HOGER_EK, ["Aktie-", "Balanserat", "Årets"]))) + "\n"
             + _rad("", dict(zip(HOGER_EK, ["kapital", "resultat", "resultat"]))) + "\n")
    tabell = "".join(_rad(e, {h: b for h, b in zip(HOGER_EK, belopp) if b}) + "\n" for e, belopp in ek)
    antal = (_rad("", dict(zip(HOGER_ANT, ["2026", "Varav", "2025", "Varav"]))) + "\n"
             + _rad("", dict(zip(HOGER_ANT[1::2], ["män", "män"]))) + "\n"
             + "".join(_rad(e, dict(zip(HOGER_ANT, tal))) + "\n" for e, tal in ant))
    return _byt(_byt(HAN, HAN_EK, huvud + tabell), NOT2, antal)


SATT = [pytest.param("mellanslag", 0.0, id="mellanslag"), pytest.param("mellanslag", 2.5, id="ordavstand"),
        pytest.param("forskjutning", 0.0, id="forskjutning")]


def _pdf(tmp_path, t=None, ordavstand=0.0, kolumner="mellanslag"):
    rak = bygg_pdf(_text() if t is None else t, tmp_path / "rak.pdf")
    return en_strang_per_rad(rak, tmp_path / "strang.pdf", ordavstand=ordavstand, kolumner=kolumner)


def _kor(sokvag):
    inlast = las(sokvag)
    dok = konvertera(inlast)
    return inlast, dok, kontroller.kor(dok)


def _utan_lagningen(monkeypatch):
    monkeypatch.setattr(pdftext, "_dela_strangrader", lambda sida, ops=None: (False, False))


def _ek(dok):
    (t,) = _tabeller(dok, "eget_kapital")
    return [k["namn"] for k in t["kolumner"]], {r: {k: v for k, (v, _) in c.items()} for r, c in
                                                 _per_kolumn(t).items()}


def _antal(dok):
    (t,) = [t for t in _tabeller(dok, "noter") if t["not"] == "2"]
    namn = {k["index"]: k["namn"] for k in t["kolumner"]}
    return ([k["namn"] for k in t["kolumner"]],
            {r["text"]: [(namn[c["kolumn"]], c["varde"]) for c in r.get("celler", [])]
             for r in t["rader"] if r["typ"] == "belopp"})


def _ant_vantat(rader=ANT_RADER):
    return {e: [(k, int(v)) for k, v in zip(FYRA, tal)] for e, tal in rader}


def _status(res, avsnittstyp, kontroll=None):
    return sorted((k["kontroll"], k["text"], k.get("kolumnnamn"), k["status"]) for k in res["kontroller"]
                  if k["avsnittstyp"] == avsnittstyp and (kontroll is None or k["kontroll"] == kontroll))


def _avviker(res, avsnittstyp):
    return [s for s in _status(res, avsnittstyp) if s[3] == "avviker"]


def _not2(res):
    """Summeringen (S5) av notens summarad. S4 prövar summaraden mot Personalkostnader, och det är en annan sak."""
    return [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["text"].startswith("Totalt dotterföretag")]


# --- Testfilen ---

def test_testfilen_har_en_strang_per_rad(tmp_path):
    """Annars prövar testerna inget: varje textobjekt har en enda Tj, och raden med radnamnet har också beloppen."""
    from pypdf import PdfReader
    from pypdf.generic import ContentStream

    reader = PdfReader(str(_pdf(tmp_path)))
    for sida in reader.pages:
        ops = [op for _, op in ContentStream(sida.get_contents(), None).operations]
        bt = [i for i, op in enumerate(ops) if op == b"BT"]
        assert all(ops[i + 1:i + 6] == [b"Tf", b"Tw", b"Tm", b"Tj", b"ET"] for i in bt)
    texter = [pdftext._strangens_byte(o[0]).decode("cp1252") for s in reader.pages
              for o, op in ContentStream(s.get_contents(), None).operations if op == b"Tj"]
    rad = next(t for t in texter if t.startswith("Belopp vid årets ingång"))
    assert "100 000" in rad and rad.endswith("468 370") and "      " in rad
    assert any(t.startswith("Totalt dotterföretag") and t.endswith("15") for t in texter)


@pytest.mark.parametrize("kolumner,ordavstand", SATT)
def test_utan_lagningen_hamnar_beloppen_i_fel_kolumner(kolumner, ordavstand, tmp_path, monkeypatch):
    """Testfilen återskapar felet i issuen: utan uppdelningen läses tabellerna med fel kolumner."""
    _utan_lagningen(monkeypatch)
    _, dok, res = _kor(_pdf(tmp_path, ordavstand=ordavstand, kolumner=kolumner))
    assert _ek(dok) != (TRE, EK_VANTAT)
    assert _antal(dok) != (FYRA, _ant_vantat())


# --- A: eget kapital ---

@pytest.mark.parametrize("kolumner,ordavstand", SATT)
def test_eget_kapital_lases_med_tre_kolumner(kolumner, ordavstand, tmp_path):
    inlast, dok, res = _kor(_pdf(tmp_path, ordavstand=ordavstand, kolumner=kolumner))
    assert any("textsträng delades upp per fält" in r for r in inlast.lagningar), inlast.lagningar
    assert _ek(dok) == (TRE, EK_VANTAT)
    assert _avviker(res, "eget_kapital") == []
    s1 = [s for s in _status(res, "eget_kapital", "S1") if s[1] == "Vid årets slut"]
    assert {s[2] for s in s1} == set(TRE) and {s[3] for s in s1} == {"stammer"}, s1
    assert not [v for v in dok["varningar"] if "eget kapital" in v["text"].lower() or "Vid årets slut" in v["text"]]


@pytest.mark.parametrize("kolumner", ["mellanslag", "forskjutning"])
def test_planterat_fel_i_eget_kapital_avviker(kolumner, tmp_path):
    rader = [(e, ["100 000", "5 256 474", "520 774"]) if e == "Vid årets slut" else (e, b) for e, b in EK_RADER]
    _, dok, res = _kor(_pdf(tmp_path, _text(ek=rader), kolumner=kolumner))
    assert _ek(dok)[0] == TRE
    assert ("S1", "Vid årets slut", "Balanserat resultat", "avviker") in _avviker(res, "eget_kapital")
    assert not [s for s in _avviker(res, "eget_kapital") if s[2] != "Balanserat resultat"]


# --- B: antalsnoten ---

@pytest.mark.parametrize("kolumner,ordavstand", SATT)
def test_antalsnoten_lases_med_fyra_kolumner_och_summeras(kolumner, ordavstand, tmp_path):
    _, dok, res = _kor(_pdf(tmp_path, ordavstand=ordavstand, kolumner=kolumner))
    assert _antal(dok) == (FYRA, _ant_vantat())
    summa = _not2(res)
    assert summa and {k["status"] for k in summa} == {"stammer"}, summa
    assert {k["kolumnnamn"] for k in summa} == set(FYRA)


@pytest.mark.parametrize("kolumner", ["mellanslag", "forskjutning"])
def test_planterat_fel_i_antalsnoten_avviker(kolumner, tmp_path):
    rader = [(e, ["17", "9", "21", "15"]) if e.startswith("Totalt") else (e, t) for e, t in ANT_RADER]
    _, dok, res = _kor(_pdf(tmp_path, _text(ant=rader), kolumner=kolumner))
    assert _antal(dok) == (FYRA, _ant_vantat(rader))
    status = {(k["kolumnnamn"], k["status"]) for k in _not2(res)}
    assert status == {("2026", "stammer"), ("Varav män", "stammer"), ("2025", "avviker")}, status


# --- Vanliga pdf:er och enskilda strängar ---

def test_vanlig_pdf_rors_inte(tmp_path):
    """En pdf där varje fält är en egen textbit (som reportlab skriver) ändras inte."""
    reader = pdftext.oppna(bygg_pdf(_text(), tmp_path / "rak.pdf"))
    assert "strangrader" not in pdftext.lagningar(reader)
    assert "osakra_kolumner" not in pdftext.lagningar(reader)


def _falt(strang, tw=0.0, storlek=10.0):
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica"),
                             NameObject("/FirstChar"): NumberObject(32),
                             NameObject("/Widths"): ArrayObject([NumberObject(250)] + [NumberObject(500)] * 95)})
    lage = {b"Tc": 0.0, b"Tw": tw, b"Tz": 100.0, b"Tf": ("/F1", storlek), b"TL": 0.0}
    falt, _ = pdftext._strangens_falt([strang], lage, {"/F1": font})
    return [(round(x, 2), b"".join(e).decode()) for x, e in falt] if falt else None


def test_tusentalens_mellanslag_delar_inte():
    """Ett vanligt mellanslag (här en kvarts em) är aldrig en kolumngräns: "50 000" och radnamnet står kvar."""
    assert _falt(b"50 000") is None
    assert _falt(b"Belopp vid ingang -30 000") is None


def test_glapp_mellan_kolumnerna_delar():
    assert _falt(b"Sverige    11    6") == [(0.0, "Sverige"), (45.0, "11"), (65.0, "6")]
    assert _falt(b"5 9", tw=10.0) == [(0.0, "5"), (17.5, "9")]  # ett brett mellanslag skiljer också två tal
    assert _falt(b"50 000      -30 000") == [(0.0, "50 000"), (42.5, "-30 000")]
    assert _falt(b"2026  Varav") == [(0.0, "2026"), (25.0, "Varav")]  # två mellanslag är utfyllnad


def _utan_bredder(sokvag, mal):
    """Typsnittet utan /Widths och med ett namn som inte är ett standardtypsnitt: bredderna går inte att läsa."""
    import pypdf
    from pypdf.generic import NameObject

    w = pypdf.PdfWriter(clone_from=str(sokvag))
    for sida in w.pages:
        for ref in sida["/Resources"].get_object()["/Font"].get_object().values():
            font = ref.get_object()
            for nyckel in ("/Widths", "/FirstChar", "/LastChar"):
                font.pop(nyckel, None)  # samma typsnitt på flera sidor
            font[NameObject("/BaseFont")] = NameObject("/ABCDEF+Okand")
    with open(str(mal), "wb") as fh:
        w.write(fh)
    return mal


@pytest.mark.parametrize("kolumner", ["mellanslag", "forskjutning"])
def test_utan_teckenbredder_blir_tabellerna_osakra_aldrig_roda(kolumner, tmp_path):
    """Gissa aldrig: går kolumnerna inte att räkna ut blir beloppen på sidan osäkra med skäl, och ingen kontroll av
    tabellerna avviker. Här med ett planterat fel, som annars hade kunnat ge rött på fel grund."""
    rader = [(e, ["100 000", "5 256 474", "520 774"]) if e == "Vid årets slut" else (e, b) for e, b in EK_RADER]
    p = _utan_bredder(_pdf(tmp_path, _text(ek=rader), kolumner=kolumner), tmp_path / "utan_bredder.pdf")
    inlast, dok, res = _kor(p)
    assert any("kunde inte delas upp" in r for r in inlast.lagningar), inlast.lagningar
    (t,) = _tabeller(dok, "eget_kapital")
    celler = [c for r in t["rader"] for c in r.get("celler", [])]
    assert celler and all(c["osaker"] and c["varde"] is None for c in celler)
    assert {c["orsak"] for c in celler} == {"kolumnerna gick inte att läsa ut säkert"}
    assert any("kolumnerna gick inte att läsa ut säkert" in v["text"] for v in dok["varningar"])
    assert _avviker(res, "eget_kapital") == []
    assert not [k for k in _not2(res) if k["status"] == "avviker"]


def test_textsida_utan_tabellrader_blir_inte_osaker(tmp_path):
    """Bara strängar som ser ut som tabellrader (text, två mellanslag och ett tal) gör sidan osäker."""
    from pypdf.generic import ByteStringObject, DictionaryObject, NameObject

    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/ABCDEF+Okand")})

    class Sida(dict):
        pass
    sida = Sida({"/Resources": DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})})
    ops = [([], b"BT"), ([NameObject("/F1"), 10], b"Tf"), ([1, 0, 0, 1, 40, 700], b"Tm")]
    for t, osaker in ((b"Styrelsen och verkst\xe4llande direkt\xf6ren  avger", False), (b"Not 2", False),
                      (b"Inventarier  1 795 000", True)):
        assert pdftext._dela_strangrader(sida, ops + [([ByteStringObject(t)], b"Tj"), ([], b"ET")]) == (False, osaker)


def _sida_utan_bredder():
    from pypdf.generic import DictionaryObject, NameObject

    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/ABCDEF+Okand")})

    class Sida(dict):
        pass
    return Sida({"/Resources": DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})})


@pytest.mark.parametrize("t", [b"Org.nr  556677-8899", b"Not  12", b"Sida  3"])
def test_en_rad_utan_belopp_gor_inte_sidans_tabeller_osakra(t):
    """Granskningen av #108: en sidfot eller notreferens med två mellanslag och en siffra är ingen tabellrad."""
    from pypdf.generic import ByteStringObject, NameObject

    ops = [([], b"BT"), ([NameObject("/F1"), 10], b"Tf"), ([1, 0, 0, 1, 40, 700], b"Tm"),
           ([ByteStringObject(t)], b"Tj"), ([], b"ET")]
    assert pdftext._dela_strangrader(_sida_utan_bredder(), ops) == (False, False)


def test_osaker_ocksa_nar_raden_inte_ar_forst_i_textobjektet_eller_visas_med_apostrof():
    """Granskningen av #108: kontrollen görs för varje textvisande operator, före kontrollen av läget."""
    from pypdf.generic import ByteStringObject, NameObject

    inledning = [([], b"BT"), ([NameObject("/F1"), 10], b"Tf"), ([1, 0, 0, 1, 40, 700], b"Tm"),
                 ([ByteStringObject(b"Vid \xe5rets slut")], b"Tj")]
    rad = [ByteStringObject(b"  50 000      30 000")]
    for op in (b"Tj", b"'"):
        ops = inledning + [(rad, op), ([], b"ET")]
        assert pdftext._dela_strangrader(_sida_utan_bredder(), ops) == (False, True), op


def test_saknad_standardtabell_i_pypdf_ger_inte_osakra_kolumner(monkeypatch):
    """Granskningen av #108: en pypdf utan tabellen över standardtypsnittens bredder (pypdf 4 och 5, eller en annan
    version av den privata modulen) betyder att vi inte vet bredderna, inte att de saknas: sidan blir inte grå."""
    from pypdf.generic import ByteStringObject, DictionaryObject, NameObject

    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})

    class Sida(dict):
        pass
    sida = Sida({"/Resources": DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})})
    ops = [([], b"BT"), ([NameObject("/F1"), 10], b"Tf"), ([1, 0, 0, 1, 40, 700], b"Tm"),
           ([ByteStringObject(b"Inventarier  1 795 000  900 000")], b"Tj"), ([], b"ET")]
    assert pdftext._standardtabell() is not None  # i den här miljön finns tabellen
    assert pdftext._dela_strangrader(sida, ops)[1] is False  # standardbredder finns: raden delas, ingen osäkerhet
    monkeypatch.setattr(pdftext, "_standardtabell", lambda: None)
    assert pdftext._dela_strangrader(sida, ops) == (False, False)


def test_skannade_sidor_ar_inte_osakra_kolumnsidor(monkeypatch, tmp_path):
    """Granskningen av #108: en skannad sidas dolda textlager används inte, så sidan ska inte markeras."""
    from sifferkontroll.inlasning import sidklass

    p = _pdf(tmp_path)
    riktig = pdftext.lagningar
    monkeypatch.setattr(pdftext, "lagningar", lambda reader: {**riktig(reader), "osakra_kolumner": [1, 2, 3]})
    monkeypatch.setattr(sidklass, "klassa", lambda *a, **k: {"bildsidor": [2]})
    assert las(p).osakra_kolumnsidor == [1, 3]
