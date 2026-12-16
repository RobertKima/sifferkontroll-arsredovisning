"""Issue #106: en årsredovisning i hela kronor där bara flerårsöversikten står i tusental ("Belopp i Tkr"), och där
balansräkningen går över två sidor med "Belopp i kr" på en egen rad på båda sidorna.

Två fel gav tillsammans falsklarm i S3 och S7:
1. Dokumentets enhet togs från flerårsöversiktens enhetsrad (den första "belopp ... tkr" i texten).
2. "Belopp i kr" på balansräkningens andra sida lades sist i förra sidans tabell. Den andra sidan blev en egen tabell
   utan enhet och ärvde dokumentets enhet (tkr).

Allt är påhittat: det fiktiva testbolaget HAN-REN, med inledningens enhetsmening borttagen och raderna satta som i
issuens exempel. Filen prövas som layouttext, som pdf med textlager (tests/pdfbygge.py) och som skannad pdf med två
läsningar (tests/skanning.py)."""
import pytest

from conftest import text
from sifferkontroll import avlasning, kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera
from test_disposition_enhet import _byt, _till_tkr

HAN = text("HAN-REN", "arsredovisning_2026.txt")
INLEDNING = " Om inte annat särskilt anges, redovisas alla belopp i hela kronor (kr)."
BR2 = "=== SIDA 5 ===\nBalansräkning\n"


def _br_andra_sidan(t):
    """Index för balansräkningens andra sida och sidan efter."""
    i = t.index(BR2)
    return i, t.index("=== SIDA 6 ===", i)


def _kr_utom_flerar():
    """Hela kronor, utan enhetsmening i inledningen. Flerårsöversikten har "Belopp i Tkr", balansräkningen har
    "Belopp i kr" på en egen rad över kolumnhuvudet på båda sidorna."""
    t = _byt(HAN, INLEDNING, "")
    t = _byt(t, "Flerårsöversikt\nBelopp i tkr", "Flerårsöversikt\nBelopp i Tkr")
    for sida in ("=== SIDA 4 ===\nBalansräkning\n", BR2):
        t = _byt(t, sida + "Belopp i kr  ", sida + "Belopp i kr\n             ")
    return t


def _fel_i_br(t):
    """Planterat fel: årets resultat i balansräkningen 1 000 kr för högt (521 774 mot resultaträkningens 520 774)."""
    i, j = _br_andra_sidan(t)
    sida = t[i:j]
    rad = next(r for r in sida.splitlines() if r.startswith("Årets resultat"))
    return t[:i] + sida.replace(rad, rad.replace(" 520 774", " 521 774")) + t[j:]


def _dok(t, format_, tmp_path):
    if format_ == "text":
        p = tmp_path / "ar.txt"
        p.write_text(t, encoding="utf-8")
        return konvertera(las(p))
    if format_ == "pdf":
        pytest.importorskip("reportlab")
        from pdfbygge import bygg_pdf
        return konvertera(las(bygg_pdf(t, tmp_path / "ar.pdf")))
    pytest.importorskip("PIL")
    from skanning import lamna_in, sidor, skannad_pdf, till_lasning
    pdf = skannad_pdf(t, tmp_path / "ar.pdf")
    inl = las(pdf)
    mapp = avlasning.mapp_for(pdf)
    upp = avlasning.forbered(inl, mapp)
    lamna_in(mapp, {nr: ("\n".join(till_lasning(r)),) * 2 for nr, r in sidor(t).items()})
    assert avlasning.saknade(upp, mapp) == []
    return avlasning.konvertera_med_avlasning(inl, mapp)


def _tabeller(dok, typ):
    return [t for a in dok["avsnitt"] if a["typ"] == typ for t in a["tabeller"]]


def _avviker(res):
    return [(k["kontroll"], k["text"], k.get("angivet"), k.get("beraknat")) for k in res["kontroller"]
            if k["status"] == "avviker"]


FORMAT = ["text", "pdf", "skannad"]


@pytest.mark.parametrize("format_", FORMAT)
def test_kronor_med_flerarsoversikt_i_tkr_ger_inga_roda_belopp(format_, tmp_path):
    """(a) i issuen: allt i kr utom flerårsöversikten."""
    dok = _dok(_kr_utom_flerar(), format_, tmp_path)
    assert dok["enhet"] == "kr"
    assert _avviker(kontroller.kor(dok)) == []


@pytest.mark.parametrize("format_", FORMAT)
def test_balansrakningens_andra_sida_behaller_sin_enhetsrad(format_, tmp_path):
    """"Belopp i kr" på fortsättningssidan hör till kolumnhuvudet som följer, inte till förra sidans tabell:
    balansräkningen är en tabell över båda sidorna med enheten från tabellen."""
    dok = _dok(_kr_utom_flerar(), format_, tmp_path)
    br = _tabeller(dok, "balansrakning")
    assert [(t["enhet"], t["enhet_kalla"]) for t in br] == [("kr", "tabell")] * len(br)
    assert {r["sida"] for t in br for r in t["rader"]} == {4, 5}
    assert not [r for t in br for r in t["rader"] if r["typ"] == "rubrik" and "belopp i" in r["text"].lower()]


@pytest.mark.parametrize("format_", FORMAT)
def test_planterat_fel_i_balansrakningens_arets_resultat_ar_rott_i_s3(format_, tmp_path):
    """(b) i issuen: samma fil med årets resultat i balansräkningen 1 000 kr fel. S3 larmar i kronor."""
    res = kontroller.kor(_dok(_fel_i_br(_kr_utom_flerar()), format_, tmp_path))
    s3 = [x for x in _avviker(res) if x[0] == "S3" and x[1].startswith("Årets resultat i balansräkningen")]
    assert s3 == [("S3", "Årets resultat i balansräkningen mot resultaträkningen", 521_774, 520_774)], _avviker(res)


def test_tkr_dar_bara_inledningen_anger_enheten_som_forut(tmp_path):
    """(c) i issuen: årsredovisning i tkr, där räkningarna inte anger någon enhet och bara inledningen gör det."""
    t = _till_tkr(HAN)
    i = t.index("Förändringar i eget kapital\n")
    t = t[:i] + t[i:].replace("Belopp i tkr", " " * len("Belopp i tkr"))
    dok = _dok(t, "text", tmp_path)
    assert dok["enhet"] == "tkr"
    assert {x["enhet_kalla"] for x in _tabeller(dok, "resultatrakning") + _tabeller(dok, "balansrakning")} == {
        "dokument"}
    assert _avviker(kontroller.kor(dok)) == []


def test_rakningarnas_enhet_galler_fore_flerarsoversiktens(tmp_path):
    """Står flerårsöversikten (tkr) före allt annat som anger en enhet, är dokumentet ändå i den enhet som
    räkningarna anger."""
    t = _kr_utom_flerar()
    i = t.index("Förändringar i eget kapital\n")
    t = t[:i] + t[i:i + 200].replace("Belopp i kr", "           ") + t[i + 200:]  # eget kapital utan enhet
    dok = _dok(t, "text", tmp_path)
    assert dok["enhet"] == "kr"


def test_fortsattningssida_med_annan_enhet_blir_egen_tabell(tmp_path):
    """En enhetsrad på fortsättningssidan som anger en annan enhet än tabellen på förra sidan gör sidan till en egen
    tabell med den enheten, i stället för att tyst bli en del av förra sidans tabell."""
    t = _kr_utom_flerar()
    i, j = _br_andra_sidan(t)
    t = t[:i] + t[i:j].replace("Belopp i kr\n", "Belopp i tkr\n", 1) + t[j:]
    dok = _dok(t, "text", tmp_path)
    br = _tabeller(dok, "balansrakning")
    assert [(x["enhet"], x["enhet_kalla"], sorted({r["sida"] for r in x["rader"]})) for x in br] == [
        ("kr", "tabell", [4]), ("tkr", "tabell", [5])]


def _tkr_utan_enhetsrader():
    """Tkr, där ingen tabell anger sin enhet ("Belopp i tkr" borttaget överallt) och bara inledningens mening gör det."""
    t = _till_tkr(HAN)
    assert "tusentals kronor (tkr)" in t
    return t.replace("Belopp i tkr", " " * len("Belopp i tkr"))


def test_enhetsmening_efter_flerarsoversiktens_tabell_ger_tkr(tmp_path):
    """Enhetsmeningen står som löptext i flerårsöversikten, efter tabellen, och räkningarna anger ingen enhet. Det är
    flerårsöversiktens tabellrader som inte räknas, inte löptexten i delen (granskningens fynd i #109)."""
    t = _tkr_utan_enhetsrader()
    mening = "Om inte annat särskilt anges, redovisas alla belopp i tusentals kronor (tkr)."
    t = _byt(t, INLEDNING.replace("hela kronor (kr)", "tusentals kronor (tkr)"), "")
    t = _byt(t, "Soliditet: justerat", f"{mening}\nSoliditet: justerat")
    dok = _dok(t, "text", tmp_path)
    assert dok["enhet"] == "tkr"
    assert _avviker(kontroller.kor(dok)) == []


def test_enhetsfalt_i_en_rad_i_resultatrakningen_slaar_inte_ut_inledningens_tkr(tmp_path):
    """En rad med eget enhetsfält ("Resultat per aktie   kr   2,35") är ingen enhetsangivelse för räkningen: inledningens
    tkr gäller (granskningens fynd i #109)."""
    t = _tkr_utan_enhetsrader()
    t = _byt(t, "Rörelseresultat", "Resultat per aktie                         kr           2,35\nRörelseresultat")
    dok = _dok(t, "text", tmp_path)
    assert dok["enhet"] == "tkr"


def _rubrik_med_enhet(rubrik_med_aren):
    """Kronor utan enhetsmening, där räkningarna inte anger någon enhet och flerårsöversiktens rubrik anger tkr
    ("Flerårsöversikt, belopp i tkr"). Eget kapital-tabellen har kvar "Belopp i kr"."""
    t = _byt(HAN, INLEDNING, "")
    for sida in ("=== SIDA 3 ===\nResultaträkning\n", "=== SIDA 4 ===\nBalansräkning\n", BR2):
        t = _byt(t, sida + "Belopp i kr", sida + " " * len("Belopp i kr"))
    rad = next(r for r in t.splitlines() if r.startswith("Belopp i tkr"))
    if rubrik_med_aren:  # rubriken står på kolumnraden med åren
        return _byt(t, "Flerårsöversikt\n" + rad, "Flerårsöversikt, belopp i tkr" + rad[len("Flerårsöversikt, belopp i tkr"):])
    return _byt(t, "Flerårsöversikt\n" + rad, "Flerårsöversikt, belopp i tkr\n" + " " * len("Belopp i tkr")
                + rad[len("Belopp i tkr"):])


@pytest.mark.parametrize("rubrik_med_aren", [False, True])
@pytest.mark.parametrize("format_", ["text", "pdf"])
def test_flerarsoversiktens_rubrik_med_enhet_blir_inte_dokumentets_enhet(format_, rubrik_med_aren, tmp_path):
    """Enheten i flerårsöversiktens rubrik gäller flerårsöversikten (källa `avsnitt` eller `tabell`), inte dokumentet,
    också när räkningarna inte anger någon egen enhet (granskningen av #109)."""
    dok = _dok(_rubrik_med_enhet(rubrik_med_aren), format_, tmp_path)
    assert dok["enhet"] == "kr"
    flerar = _tabeller(dok, "flerarsoversikt")
    assert flerar and all(x["enhet"] == "tkr" and x["enhet_kalla"] != "dokument" for x in flerar)
    assert _avviker(kontroller.kor(dok)) == []
