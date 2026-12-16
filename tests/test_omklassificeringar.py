"""Issue #91, från piloten: omklassificeringarna i anläggningsnoterna ska ta ut varandra (S12). En omklassificering
ut ur en not (till exempel pågående nyanläggningar) ska motsvaras av en lika stor in i en annan (byggnader och mark).

Återskapat på det fiktiva testbolaget HAN-REN; inga verkliga årsredovisningar används. Fallen lägger till två
påhittade anläggningsnoter, not 7 Byggnader och mark och not 8 Pågående nyanläggningar, sist bland noterna. Noterna
har inga rader för årets avskrivningar (S10 rör dem inte), och ingående och utgående värden går ihop (S5 och S11),
så att det enda som prövas är S12."""
import pytest
from conftest import RENA, text
from openpyxl import load_workbook
from test_avskrivningar import _fmt, _med_not, _not

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
ANSK = ("Ingående anskaffningsvärden", "Utgående anskaffningsvärden")
AVSKR = ("Ingående avskrivningar", "Utgående avskrivningar")
NEDLAGT = ("Ingående nedlagda utgifter", "Utgående nedlagda utgifter")


def _block(namn, ing_fjol, rader):
    """Ett block mellan ingående och utgående värde. rader är (namn, i år, i fjol) som heltal; ingående värde i år är
    fjolårets utgående, så att noten går ihop. Returnerar (rader i notens format, utgående i år, utgående i fjol)."""
    ing_ar = ing_fjol + sum(f for _, _, f in rader)
    utg_ar = ing_ar + sum(a for _, a, _ in rader)
    ut = [(namn[0], _fmt(ing_ar), _fmt(ing_fjol))]
    ut += [(n, _fmt(a), _fmt(f)) for n, a, f in rader]
    ut.append((namn[1], _fmt(utg_ar), _fmt(ing_ar)))
    return ut, utg_ar, ing_ar


def _anlaggningsnot(nr, rubrik, block):
    """En anläggningsnot med blocken (namn, ingående i fjol, rader) och Redovisat värde sist."""
    rader, ar, fjol = [], 0, 0
    for namn, ing, r in block:
        b, ua, uf = _block(namn, ing, r)
        rader += b + [""]
        ar, fjol = ar + ua, fjol + uf
    return _not(nr, rubrik, rader + [("Redovisat värde", _fmt(ar), _fmt(fjol))])


def _not7(omk=(250_000, 0), avskr=None, namn="Omklassificeringar"):
    block = [(ANSK, 1_000_000, [(namn, *omk)])]
    if avskr is not None:
        block.append((AVSKR, -200_000, [("Omklassificeringar", *avskr)]))
    return _anlaggningsnot(7, "Byggnader och mark", block)


def _not8(omk=(-250_000, 0), avskr=None, namn="Omklassificeringar", block=ANSK):
    b = [(block, 0, [("Inköp", 100_000, 250_000), (namn, *omk)])]
    if avskr is not None:
        b.append((AVSKR, -50_000, [("Omklassificeringar", *avskr)]))
    return _anlaggningsnot(8, "Pågående nyanläggningar", b)


def _kor(tmp_path, *noter, andra=None):
    t = HAN
    for n in noter:
        t = _med_not(t, n)
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    if andra:
        andra(dok)
    return dok, kontroller.kor(dok)


def _s12(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S12"]


def _belopp(res, not_text, kolumn):
    """Beloppet på omklassificeringsraden i en not (Omklassificeringar i not 7 och 8 heter lika)."""
    return [c for c in res["belopp"] if c["text"] == not_text and c["kolumn"] == kolumn and c["avsnittstyp"] == "noter"]


def _ovriga_larm(res):
    return [(k["kontroll"], k["text"], k.get("orsak")) for k in res["kontroller"]
            if k["kontroll"] != "S12" and k["status"] != "stammer"]


# ---------- rena filer ----------

@pytest.mark.parametrize("bolag,fil", RENA)
def test_rena_filer_har_ingen_omklassificering(bolag, fil, tmp_path):
    p = tmp_path / "ar.txt"
    p.write_text(text(bolag, fil), encoding="utf-8")
    assert _s12(kontroller.kor(konvertera(las(p)))) == []


def test_noterna_gar_ihop_utan_s12(tmp_path):
    # Grundfallet: noterna själva ger inga larm i andra kontroller.
    _, res = _kor(tmp_path, _not7(), _not8())
    assert _ovriga_larm(res) == []


# ---------- tar ut varandra ----------

def test_tva_rader_som_tar_ut_varandra_stammer(tmp_path):
    _, res = _kor(tmp_path, _not7(), _not8())
    s12 = _s12(res)
    # Bara årets kolumn: i fjol är båda raderna 0, och då finns inget att stämma av.
    assert {k["kolumn"] for k in s12} == {0}
    assert [(k["status"], k["angivet"], k["beraknat"], k["differens"]) for k in s12] == [
        ("stammer", 250_000, 250_000, 0), ("stammer", -250_000, -250_000, 0)], s12
    k7, k8 = s12
    assert k7["text"] == "Omklassificeringar i not 7 mot omklassificeringarna i not 8 bland anskaffningsvärdena", k7
    assert k8["text"] == "Omklassificeringar i not 8 mot omklassificeringarna i not 7 bland anskaffningsvärdena", k8
    assert "250 000" in k7["anmarkning"] and "-250 000" in k7["anmarkning"] and "summa 0 kr" in k7["anmarkning"]
    # båda raderna är prövade och gröna, och pekar på kontrollen
    rader = _belopp(res, "Omklassificeringar", 0)
    assert len(rader) == 2 and {c["status"] for c in rader} == {"stammer"}, rader
    assert all(any(res["kontroller"][i]["kontroll"] == "S12" for i in c["kontroller"]) for c in rader)


def test_tre_rader_som_tar_ut_varandra(tmp_path):
    # 200 000 och 50 000 in i not 7 (två delar av samma not), -250 000 ut ur not 8.
    not7 = _anlaggningsnot(7, "Byggnader och mark", [
        (ANSK, 1_000_000, [("Omklassificeringar", 200_000, 0)]),
        (("Ingående anskaffningsvärden markanläggningar", "Utgående anskaffningsvärden markanläggningar"), 30_000,
         [("Omklassificering", 50_000, 0)]),
    ])
    _, res = _kor(tmp_path, not7, _not8())
    assert [(k["status"], k["angivet"]) for k in _s12(res)] == [
        ("stammer", 200_000), ("stammer", 50_000), ("stammer", -250_000)], _s12(res)
    assert "noterna 7 och 8" not in _s12(res)[0]["text"]
    assert _s12(res)[0]["text"].endswith("mot omklassificeringarna i not 7 och not 8 bland anskaffningsvärdena")


def test_omforingar_och_omfordelningar_raknas(tmp_path):
    # Pågående arbeten: "Under året genomförda omfördelningar" mellan ingående och utgående nedlagda utgifter.
    not8 = _not8(namn="Under året genomförda omfördelningar", block=NEDLAGT)
    _, res = _kor(tmp_path, _not7(namn="Omföringar"), not8)
    assert [k["status"] for k in _s12(res)] == ["stammer", "stammer"], _s12(res)


def test_avskrivningar_stams_av_for_sig(tmp_path):
    # En byggnad på 250 000 med 40 000 i ackumulerade avskrivningar flyttas från not 8 till not 7.
    _, res = _kor(tmp_path, _not7(avskr=(-40_000, 0)), _not8(avskr=(40_000, 0)))
    s12 = _s12(res)
    assert [k["status"] for k in s12] == ["stammer"] * 4, s12
    assert sum("bland avskrivningarna" in k["text"] for k in s12) == 2
    assert sum("bland anskaffningsvärdena" in k["text"] for k in s12) == 2


def test_anskaffning_och_avskrivning_tar_inte_ut_varandra(tmp_path):
    # 40 000 in bland anskaffningsvärdena och -40 000 bland avskrivningarna i samma not är två olika saker: summan
    # över blocken vore 0, men var för sig har raderna ingen motpost.
    not7 = _anlaggningsnot(7, "Byggnader och mark", [
        (ANSK, 1_000_000, [("Omklassificeringar", 40_000, 0)]),
        (AVSKR, -200_000, [("Omklassificeringar", -40_000, 0)]),
    ])
    _, res = _kor(tmp_path, not7)
    assert [k["status"] for k in _s12(res)] == ["kan_ej_kontrolleras"] * 2, _s12(res)


def _i_tkr(*nummer):
    """Låt noterna stå i tkr, med enheten angiven vid tabellen."""
    def andra(dok):
        for a in dok["avsnitt"]:
            for t in a["tabeller"]:
                if t.get("not") in nummer:
                    t["enhet"], t["enhet_kalla"] = "tkr", "tabell"
    return andra


def test_avrundning_i_tkr_godtas(tmp_path):
    _, res = _kor(tmp_path, _not7(omk=(251, 0)), _not8(omk=(-250, 0)), andra=_i_tkr("7", "8"))
    s12 = _s12(res)
    assert [k["status"] for k in s12] == ["stammer", "stammer"], s12
    assert s12[0].get("avrundning") is True


# ---------- tar inte ut varandra ----------

def test_summan_ar_inte_noll_avviker(tmp_path):
    _, res = _kor(tmp_path, _not7(), _not8(omk=(-240_000, 0)))
    s12 = _s12(res)
    assert [(k["status"], k["angivet"], k["beraknat"], k["differens"]) for k in s12] == [
        ("avviker", 250_000, 240_000, 10_000), ("avviker", -240_000, -250_000, 10_000)], s12
    orsak = s12[0]["orsak"]
    assert "10 000 kr" in orsak and "ska vara 0" in orsak, orsak
    assert "omsättningstillgångar" in orsak, orsak
    assert {c["status"] for c in _belopp(res, "Omklassificeringar", 0)} == {"avviker"}


def test_en_ensam_rad_kan_inte_kontrolleras(tmp_path):
    # Bara en omklassificeringsrad i hela årsredovisningen: motposten kan stå utanför noterna.
    _, res = _kor(tmp_path, _not7())
    s12 = _s12(res)
    assert [k["status"] for k in s12] == ["kan_ej_kontrolleras"], s12
    assert "motpost saknas i noterna" in s12[0]["orsak"], s12[0]
    assert _belopp(res, "Omklassificeringar", 0)[0]["status"] == "ej_kontrollerad"


def test_en_rad_utan_motpost_bland_flera(tmp_path):
    # 250 000 och -250 000 tar ut varandra; 30 000 i en tredje not har ingen motpost bland omklassificeringarna
    # (motposten kan vara bokförd som inköp). Den raden blir grå, de andra gröna.
    not9 = _anlaggningsnot(9, "Inventarier", [(ANSK, 500_000, [("Omklassificeringar", 30_000, 0)])])
    _, res = _kor(tmp_path, _not7(), _not8(), not9)
    s12 = {k["text"].split(" mot ")[0]: k for k in _s12(res)}
    assert s12["Omklassificeringar i not 7"]["status"] == "stammer"
    assert s12["Omklassificeringar i not 8"]["status"] == "stammer"
    assert s12["Omklassificeringar i not 9"]["status"] == "kan_ej_kontrolleras", s12
    assert "motpost saknas" in s12["Omklassificeringar i not 9"]["orsak"]


def test_tvetydig_rad_utan_motpost_avgors_inte(tmp_path):
    # 250 000, -250 000 och 250 000: vilken av de två lika raderna som saknar motpost går inte att säga.
    not9 = _anlaggningsnot(9, "Inventarier", [(ANSK, 500_000, [("Omklassificeringar", 250_000, 0)])])
    _, res = _kor(tmp_path, _not7(), _not8(), not9)
    assert {k["status"] for k in _s12(res)} == {"kan_ej_kontrolleras"}, _s12(res)


# ---------- kan inte kontrolleras ----------

def test_olika_enheter_blandas_inte(tmp_path):
    _, res = _kor(tmp_path, _not7(), _not8(omk=(-250, 0)), andra=_i_tkr("8"))
    s12 = _s12(res)
    assert {k["status"] for k in s12} == {"kan_ej_kontrolleras"}, s12
    assert "olika enheter" in s12[0]["orsak"], s12[0]


def test_osakert_belopp(tmp_path):
    def osaker(dok):
        for a in dok["avsnitt"]:
            for t in a["tabeller"]:
                if t.get("not") == "8":
                    for r in t["rader"]:
                        if r["text"] == "Omklassificeringar":
                            r["celler"][0]["osaker"] = True
    _, res = _kor(tmp_path, _not7(), _not8(), andra=osaker)
    s12 = [k for k in _s12(res) if k["kolumn"] == 0]
    assert {k["status"] for k in s12} == {"kan_ej_kontrolleras"}, s12
    assert "kunde inte läsas säkert" in s12[0]["orsak"]


def test_rad_utanfor_block_gor_skillnaden_oavgjord(tmp_path):
    # Not 9 har en omklassificering som inte står mellan ingående och utgående värden: den kan vara motposten.
    not9 = _not(9, "Fastigheter till försäljning", [("Omklassificeringar", "10 000", "0"),
                                                       ("Summa", "10 000", "0")])
    _, res = _kor(tmp_path, _not7(), _not8(omk=(-240_000, 0)), not9)
    s12 = {k["text"].split(" mot ")[0]: k for k in _s12(res)}
    assert {k["status"] for k in s12.values()} == {"kan_ej_kontrolleras"}, s12
    assert "anskaffningsvärden" in s12["Omklassificeringar i not 9"]["orsak"]


# ---------- rapporten ----------

def test_kontrollen_har_ett_namn_i_klartext():
    assert "S12" in kontroller.KONTROLLER
    assert rapport.KONTROLLNAMN["S12"][0].isupper()


def test_rapporten_sager_vad_raden_tar_ut(tmp_path):
    dok, res = _kor(tmp_path, _not7(), _not8(omk=(-240_000, 0)))
    wb = load_workbook(rapport.skriv(dok, res, tmp_path / "rapport.xlsx"))
    ws = wb["Årsredovisning"]
    rader = [r for r in ws.iter_rows(min_row=4) if r[1].value == "Omklassificeringar"]
    assert len(rader) == 2
    c = rader[0][rapport.FORSTA_BELOPPSKOLUMN - 1]
    kommentar = c.comment.text
    assert kommentar.startswith(rapport.KONTROLLNAMN["S12"]), kommentar
    assert "not 8" in kommentar and "S12" not in kommentar, kommentar
    assert "10 000" in kommentar and "omsättningstillgångar" in kommentar, kommentar
