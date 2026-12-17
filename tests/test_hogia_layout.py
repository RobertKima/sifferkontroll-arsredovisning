"""Resultaträkning i en layout som liknar bokslutsprogrammet Hogias, skannad (issue #72).

Påhittat bolag och påhittade belopp. Kostnadsslagsindelad, belopp i två kolumner, notkolumn, kolumnrubriker på två
rader (periodens början och slut) och summarader utan namn och utan linjer: summan står ensam på raden under posterna.

Läsningarna är skrivna för hand så som instruktionen säger att en avläsare ska skriva dem (en summarad utan namn blir
"| | belopp | belopp"), inte ur facit med tests/skanning.py:s till_lasning, som inte kan ställa upp en rad utan namn.
"""
import pytest

from sifferkontroll import avlasning, kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.inlasning.las import las_text
from sifferkontroll.konvertering import konvertera
from skanning import lamna_in, skannad_pdf

pytest.importorskip("PIL")


def _rad(etikett, not_, a, b):
    return f"{etikett:<60}{not_:>4}{a:>16}{b:>16}".rstrip()


SIDA = "\n".join([
    "=== SIDA 1 ===",
    "Påhittat Verkstads AB",
    "",
    "Resultaträkning",
    _rad("", "Not", "2026-01-01", "2025-01-01"),
    _rad("", "", "-2026-12-31", "-2025-12-31"),
    "",
    "Rörelsens intäkter",
    _rad("Nettoomsättning", "", "4 812 300", "4 506 900"),
    _rad("Övriga rörelseintäkter", "", "37 400", "21 800"),
    _rad("", "", "4 849 700", "4 528 700"),
    "",
    "Rörelsens kostnader",
    _rad("Råvaror och förnödenheter", "", "-1 902 600", "-1 774 300"),
    _rad("Övriga externa kostnader", "2", "-611 450", "-583 120"),
    _rad("Personalkostnader", "3", "-1 688 900", "-1 601 450"),
    _rad("Avskrivningar av materiella anläggningstillgångar", "4", "-212 000", "-198 000"),
    _rad("", "", "-4 414 950", "-4 156 870"),
    _rad("Rörelseresultat", "", "434 750", "371 830"),
    "",
    "Resultat från finansiella poster",
    _rad("Övriga ränteintäkter och liknande resultatposter", "", "5 210", "1 940"),
    _rad("Räntekostnader och liknande resultatposter", "", "-48 300", "-52 760"),
    _rad("", "", "-43 090", "-50 820"),
    _rad("Resultat efter finansiella poster", "", "391 660", "321 010"),
    "",
    "Bokslutsdispositioner",
    _rad("Förändring av periodiseringsfond", "", "-80 000", "-65 000"),
    _rad("Resultat före skatt", "", "311 660", "256 010"),
    "",
    "Skatter",
    _rad("Skatt på årets resultat", "", "-64 202", "-52 738"),
    _rad("Årets resultat", "", "247 458", "203 272"),
]) + "\n"

LASNING = """Påhittat Verkstads AB
Resultaträkning
| Not | 2026-01-01 | 2025-01-01
| | -2026-12-31 | -2025-12-31
Rörelsens intäkter
Nettoomsättning | | 4 812 300 | 4 506 900
Övriga rörelseintäkter | | 37 400 | 21 800
| | 4 849 700 | 4 528 700
Rörelsens kostnader
Råvaror och förnödenheter | | -1 902 600 | -1 774 300
Övriga externa kostnader | 2 | -611 450 | -583 120
Personalkostnader | 3 | -1 688 900 | -1 601 450
Avskrivningar av materiella anläggningstillgångar | 4 | -212 000 | -198 000
| | -4 414 950 | -4 156 870
Rörelseresultat | | 434 750 | 371 830
Resultat från finansiella poster
Övriga ränteintäkter och liknande resultatposter | | 5 210 | 1 940
Räntekostnader och liknande resultatposter | | -48 300 | -52 760
| | -43 090 | -50 820
Resultat efter finansiella poster | | 391 660 | 321 010
Bokslutsdispositioner
Förändring av periodiseringsfond | | -80 000 | -65 000
Resultat före skatt | | 311 660 | 256 010
Skatter
Skatt på årets resultat | | -64 202 | -52 738
Årets resultat | | 247 458 | 203 272"""

UTAN_NOTFALT = "\n".join(r.replace(" | | ", " | ") if not r.startswith("|") else r for r in LASNING.splitlines())

# Summaraderna utan namn heter "Delsumma utan namn (första raden … sista raden)" (issue #119); _s1 kortar texten.
SUMMOR = {"Delsumma utan namn", "Rörelseresultat", "Resultat efter finansiella poster", "Resultat före skatt", "Årets resultat"}


def _s1(res):
    return sorted((k["text"].split(" (")[0], k["kolumn"], k["status"]) for k in res["kontroller"]
                  if k["kontroll"] == "S1")


def _avlast(tmp_path, a, b):
    pdf = skannad_pdf(SIDA, tmp_path / "hogia.pdf")
    inl = las(pdf)
    assert inl.skannade_sidor == [1]
    mapp = avlasning.mapp_for(pdf)
    avlasning.forbered(inl, mapp)
    lamna_in(mapp, {1: (a, b)})
    return avlasning.konvertera_med_avlasning(inl, mapp)



def _avvikelser_utom_noter(res):
    """Avvikelserna utom hänvisningarna till noter: sidan är ett utdrag utan noter, och en hänvisning till en not som
    saknas avviker (beslut 2026-12-10). Testerna gäller summorna."""
    return [k for k in res["kontroller"] if k["status"] == "avviker"
            and not (k["kontroll"] == "S4" and "den noten finns inte" in (k.get("orsak") or ""))]

def test_texten_ger_alla_summor_utan_namn(tmp_path):
    """Motorn hittar summaraderna utan namn och utan linjer i layouttexten: varje summa stämmer, båda åren."""
    p = tmp_path / "hogia.txt"
    p.write_text(SIDA, encoding="utf-8")
    res = kontroller.kor(konvertera(las_text(p)))
    s1 = _s1(res)
    assert {t for t, _, _ in s1} == SUMMOR and len(s1) == 14 and all(st == "stammer" for _, _, st in s1)
    assert _avvikelser_utom_noter(res) == [] and res["sammanfattning"]["belopp_totalt"] == 34


@pytest.mark.parametrize("b", [LASNING, UTAN_NOTFALT], ids=["samma format", "utan tomma notfält"])
def test_skannad_sida_ger_samma_kontroller_som_texten(tmp_path, b):
    dok = _avlast(tmp_path, LASNING, b)
    assert dok["avlasning"]["belopp"] == dok["avlasning"]["lika"] == 34
    s1 = _s1(kontroller.kor(dok))
    assert len(s1) == 14 and all(st == "stammer" for _, _, st in s1)


def test_summarad_utan_namn_skriven_som_rubrikrad_ger_samma_belopp(tmp_path):
    """En avläsare som glömmer det tomma notfältet på en summarad utan namn ("| 4 849 700 | 4 528 700") skriver den
    som en kolumnrubrik. Beloppen ställs ändå upp i samma kolumner och läses lika."""
    b = LASNING.replace("| | 4 849 700 | 4 528 700", "| 4 849 700 | 4 528 700")
    dok = _avlast(tmp_path, LASNING, b)
    assert dok["avlasning"]["osakra"] == 0
    assert all(st == "stammer" for _, _, st in _s1(kontroller.kor(dok)))


def test_fellast_belopp_ger_ingen_avvikelse_utan_en_osaker_summa(tmp_path):
    dok = _avlast(tmp_path, LASNING, LASNING.replace("-1 688 900", "-1 668 900"))
    res = kontroller.kor(dok)
    assert dok["avlasning"]["osakra"] == 1
    assert _avvikelser_utom_noter(res) == []
    assert ("Delsumma utan namn", 0, "kan_ej_kontrolleras") in _s1(res)
    person = [b for b in res["belopp"] if b["text"] == "Personalkostnader" and b["kolumn"] == 0]
    assert person and "läsning A: -1 688 900" in person[0]["orsak"] and "läsning B: -1 668 900" in person[0]["orsak"]


def test_identiska_lasningar_av_hogiasidan_noteras_utan_varning(tmp_path):
    """Issue #112: lika läsningar registreras i dokumentet men blir ingen varning, och beloppen används."""
    dok = _avlast(tmp_path, LASNING, LASNING)
    assert dok["avlasning"]["identiska"] == [1]
    assert dok["avlasning"]["osakra"] == 0
    assert not any("lika i varje tecken" in v["text"] for v in dok["varningar"])


def test_osakert_belopp_som_avviker_sager_aldrig_samma_lasning(tmp_path):
    """Personalkostnader hänvisar till en not som saknas och avviker därför, men läsningarna av beloppet skilde sig.
    Rapporten säger då att beloppet inte kunde läsas säkert, aldrig att två läsningar gav samma belopp."""
    from sifferkontroll import rapport
    dok = _avlast(tmp_path, LASNING, LASNING.replace("-1 688 900", "-1 668 900"))
    res = kontroller.kor(dok)
    person = next(b for b in res["belopp"] if b["text"] == "Personalkostnader" and b["kolumn"] == 0)
    assert person["status"] == "avviker" and person["osaker"]
    ut = tmp_path / "r.xlsx"
    rapport.skriv(dok, res, ut)
    from openpyxl import load_workbook
    ws = load_workbook(ut)["Årsredovisning"]
    rad = next(r for r in ws.iter_rows(min_row=4) if r[1].value == "Personalkostnader")
    cell = next(c for c in rad if c.comment and "not 3" in c.comment.text)
    assert "gav samma belopp" not in cell.comment.text and "kunde inte läsas säkert" in cell.comment.text
    # Kontrollkolumnen för året; fjolårets kolumn lästes lika i båda läsningarna och säger det.
    arets = [c.value for c in rad if isinstance(c.value, str) and "läsning A: -1 688 900" in c.value]
    assert len(arets) == 1 and "gav samma belopp" not in arets[0], arets
