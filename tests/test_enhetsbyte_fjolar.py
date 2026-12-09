"""S8 när fjolårets årsredovisning står i en annan enhet än årets (issue #50), återskapat på det fiktiva testbolaget
HAN-REN. Inga verkliga årsredovisningar används.

Fjolåret i tusental och året i kronor, eller tvärtom: jämförelsetalen räknas om till den grövre enheten och en enhet
godtas, med en notering om att enheten har bytts, inte en avvikelse. Det gäller räkningarna, noterna,
flerårsöversiktens äldre år och eget kapital (årets ingång mot fjolårets utgång). En tabell som inte anger sin enhet
(eget kapital-tabellen eller en not i kronor i en årsredovisning i tusental) får sin enhet med samma kod som S3, S4
och S6 (`gemensamt.Enhet`), i båda årens årsredovisningar."""
from collections import Counter

from conftest import text
from openpyxl import load_workbook
from test_disposition_enhet import HAN, _byt, _till_tkr

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

FG = text("HAN-REN", "fg_arsredovisning_2025.txt")
EK, DISP = r"Förändringar i eget kapital\n", r"Resultatdisposition\n"
EK_RUBRIK = "Förändringar i eget kapital\nBelopp i kr"


def _ek_utan_rubrik(t):
    return _byt(t, EK_RUBRIK, EK_RUBRIK.replace("Belopp i kr", " " * len("Belopp i kr")))


def _dok(tmp_path, t, namn):
    p = tmp_path / namn
    p.write_text(t, encoding="utf-8")
    return konvertera(las(p))


def _kor(tmp_path, ar, fg):
    dok, fjol = _dok(tmp_path, ar, "ar.txt"), _dok(tmp_path, fg, "fjol.txt")
    return dok, kontroller.kor(dok, fjolar=fjol)


def _s8(res, typ=None):
    return [k for k in res["kontroller"] if k["kontroll"] == "S8" and (typ is None or k["avsnittstyp"] == typ)]


def _ej_stammer(res):
    return [(k["kontroll"], k["status"], k["text"], k.get("angivet"), k.get("beraknat"), k.get("orsak"))
            for k in res["kontroller"] if k["status"] != "stammer"]


def _bas(tmp_path):
    _, res = _kor(tmp_path, HAN, FG)
    return Counter(k["avsnittstyp"] for k in _s8(res))


def _alla_delar_stammer_med_enhetsbyte(tmp_path, res, ar_enhet, fg_enhet):
    assert _ej_stammer(res) == []
    # Samma antal S8-kontroller per del som när båda åren står i kronor: inget föll bort.
    assert Counter(k["avsnittstyp"] for k in _s8(res)) == _bas(tmp_path)
    for typ in ("resultatrakning", "balansrakning", "noter", "eget_kapital"):
        belopp = [k for k in _s8(res, typ) if k.get("angivet") not in (0, None) and k.get("enhetsbyte")]
        assert belopp, f"ingen omräkning i {typ}"
        assert {k["enhetsbyte"] for k in belopp} == {f"{ar_enhet} mot {fg_enhet}"}, typ
    assert any("redovisar i" in a and "fjolårets i" in a for a in res["anmarkningar"]), res["anmarkningar"]


# --- räkningarna, noterna, flerårsöversikten och eget kapital ---

def test_fjolaret_i_tkr_aret_i_kr(tmp_path):
    dok, res = _kor(tmp_path, HAN, _till_tkr(FG))
    _alla_delar_stammer_med_enhetsbyte(tmp_path, res, "kr", "tkr")
    oms = next(k for k in _s8(res, "resultatrakning") if k["text"].startswith("Nettoomsättning"))
    assert (oms["angivet"], oms["beraknat"], oms["differens"]) == (20_930_000, 20_930_000, 0)
    bal = next(k for k in _s8(res, "balansrakning") if k["text"].startswith("Balanserat resultat"))
    assert (bal["angivet"], bal["beraknat"], bal["differens"]) == (5_197_104, 5_197_000, 104)
    assert "5 197 tkr = 5 197 000 kr" in bal["anmarkning"], bal


def test_aret_i_tkr_fjolaret_i_kr(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(HAN), FG)
    _alla_delar_stammer_med_enhetsbyte(tmp_path, res, "tkr", "kr")
    bal = next(k for k in _s8(res, "balansrakning") if k["text"].startswith("Balanserat resultat"))
    assert (bal["angivet"], bal["beraknat"], bal["differens"]) == (5_197, 5_197, 0)
    assert "5 197 tkr = 5 197 000 kr" in bal["anmarkning"], bal


def test_flerarsoversiktens_aldre_ar_med_enhetsbyte(tmp_path):
    # Översikten står i tkr båda åren; räkningarna byter enhet. De äldre åren jämförs som förut.
    _, res = _kor(tmp_path, HAN, _till_tkr(FG))
    fl = _s8(res, "flerarsoversikt")
    assert fl and {k["status"] for k in fl} == {"stammer"}, fl


# --- tabell utan egen enhet: eget kapital-tabellen i kronor i en årsredovisning i tusental ---

def test_fjolarets_ek_i_kr_utan_rubrik_i_en_fjolarsredovisning_i_tkr(tmp_path):
    """Före rättningen: fyra falsklarm, fjolårets utgång lästes i tkr (100 000 tkr mot årets 100 000 kr)."""
    _, res = _kor(tmp_path, HAN, _till_tkr(_ek_utan_rubrik(FG), behall=(DISP, EK)))
    assert _ej_stammer(res) == []
    ek = _s8(res, "eget_kapital")
    assert len(ek) == 4 and {k["status"] for k in ek} == {"stammer"}, ek
    tot = next(k for k in ek if k["angivet"] == 5_765_474)
    assert (tot["beraknat"], tot.get("enhetsbyte")) == (5_765_474, None)
    assert "fjolårets eget kapital-tabell anger ingen enhet" in tot["anmarkning"], tot


def test_arets_ek_i_kr_utan_rubrik_i_en_arsredovisning_i_tkr(tmp_path):
    """Före rättningen: fyra falsklarm, årets ingång lästes i tkr (5 197 104 tkr mot fjolårets 5 197 104 kr)."""
    _, res = _kor(tmp_path, _till_tkr(_ek_utan_rubrik(HAN), behall=(DISP, EK)), FG)
    assert _ej_stammer(res) == []
    ek = _s8(res, "eget_kapital")
    assert len(ek) == 4 and {k["status"] for k in ek} == {"stammer"}, ek
    assert all("årets eget kapital-tabell anger ingen enhet" in k["anmarkning"] for k in ek), ek


def test_verkligt_fel_i_ek_larmar_trots_enhetsbyte(tmp_path):
    fg = _till_tkr(_ek_utan_rubrik(FG), behall=(DISP, EK))
    i = fg.index("Belopp vid årets utgång")
    fg = fg[:i] + fg[i:].replace("100 000", "150 000", 1)
    _, res = _kor(tmp_path, HAN, fg)
    fel = [(k["kontroll"], k["angivet"], k["beraknat"]) for k in _s8(res, "eget_kapital") if k["status"] == "avviker"]
    assert fel == [("S8", 100_000, 150_000)], _ej_stammer(res)


def test_ek_vars_enhet_inte_gar_att_faststalla_kan_inte_kontrolleras(tmp_path):
    """Årets eget kapital-tabell står utan enhet i en årsredovisning i tkr, och inga av dess rader stämmer med
    räkningarna i någon enhet. Fjolåret står i kr: jämförelsen kan inte göras, och det blir inte en avvikelse."""
    ar = _till_tkr(_ek_utan_rubrik(HAN), behall=(DISP, EK))
    i, j = ar.index("Förändringar i eget kapital"), ar.index("Resultatdisposition")
    del_ = ar[i:j]
    for gammal, ny in (("100 000", "200 000"), ("5 197 104", "6 197 104"), ("468 370", "568 370"),
                       ("5 765 474", "6 965 474"), ("520 774", "620 774"), ("5 265 474", "6 265 474"),
                       ("5 886 248", "7 086 248")):
        assert gammal in del_, gammal
        del_ = del_.replace(gammal, ny)
    ar = ar[:i] + del_ + ar[j:]
    _, res = _kor(tmp_path, ar, FG)
    ek = _s8(res, "eget_kapital")
    assert ek and {k["status"] for k in ek} == {"kan_ej_kontrolleras"}, ek
    assert all("enheten i årets eget kapital-tabell går inte att fastställa" in k["orsak"] for k in ek), ek


# --- en not i kronor utan enhet i en årsredovisning i tusental ---

def test_arets_noter_i_kr_utan_enhet_mot_fjolaret_i_kr(tmp_path):
    """Noterna står kvar i kr utan enhetsrubrik i årets årsredovisning i tkr. S4 härleder kr ur not 3:s rader mot
    balansräkningen, och delnoten 4 och not 5 tar enheten från de övriga noterna (issue #36); S8 ska använda samma
    enheter. Före rättningen jämfördes noterna i tkr (250 000 tkr mot fjolårets 250 000 kr)."""
    t = _till_tkr(_byt(HAN, "\n\n\nUnderskrifter", "\n@@\n\n\nUnderskrifter"),
                  behall=(DISP, r"Not 1 Redovisningsprinciper.*?@@")).replace("\n@@", "")
    _, res = _kor(tmp_path, t, FG)
    assert _ej_stammer(res) == []
    noter = [k for k in _s8(res, "noter") if k.get("angivet")]
    assert {k["text"].split(":")[0] for k in noter} >= {"Redovisat värde", "Företagsinteckningar",
                                                        "Skulder som förfaller senare än fem år efter balansdagen"}
    assert {k["status"] for k in noter} == {"stammer"} and all(k.get("enhetsbyte") is None for k in noter), noter
    n4 = next(k for k in noter if k["text"].startswith("Skulder som förfaller"))
    assert "årets not 4 anger ingen enhet; den är i kr" in n4["anmarkning"], n4


# --- avrundningen: en hel enhet i den grövre ---

def test_avrundning_en_enhet_i_den_grovre_godtas_och_tva_avviker(tmp_path):
    fg = _till_tkr(FG)
    i = fg.index("Rörelseintäkter")
    en = fg[:i] + fg[i:].replace("20 930", "20 931", 1)
    _, res = _kor(tmp_path, HAN, en)
    oms = next(k for k in _s8(res, "resultatrakning") if k["text"].startswith("Nettoomsättning"))
    assert (oms["status"], oms["beraknat"], oms["differens"]) == ("stammer", 20_931_000, -1000)
    tva = fg[:i] + fg[i:].replace("20 930", "20 932", 1)
    _, res = _kor(tmp_path, HAN, tva)
    oms = next(k for k in _s8(res, "resultatrakning") if k["text"].startswith("Nettoomsättning"))
    assert (oms["status"], oms["beraknat"], oms["differens"]) == ("avviker", 20_932_000, -2000)


# --- rapporten ---

def test_rapporten_visar_enhetsbytet(tmp_path):
    dok, res = _kor(tmp_path, HAN, _till_tkr(FG))
    wb = load_workbook(rapport.skriv(dok, res, tmp_path / "r.xlsx"))
    oversikt = [c.value for row in wb["Översikt"].iter_rows() for c in row if isinstance(c.value, str)]
    assert any(v.startswith("Att notera: årets årsredovisning redovisar i kr, fjolårets i tkr") for v in oversikt)
    kommentarer = [c.comment.text for row in wb["Årsredovisning"].iter_rows() for c in row if c.comment]
    oms = next(k for k in kommentarer if "Nettoomsättning: jämförelsetal mot fjolårets resultaträkning" in k)
    assert "20 930 000 (omräknat till årets enhet)" in oms and "Enheterna skiljer (kr mot tkr)" in oms, oms
    assert "20 930 tkr = 20 930 000 kr" in oms, oms
