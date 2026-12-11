"""Issue #48, från piloten: summan av årets avskrivningar i anläggningsnoterna ska vara lika med raden för
avskrivningar i resultaträkningen, för årets kolumn och jämförelseårets (S10). Återskapat på de fiktiva testbolagen;
inga verkliga årsredovisningar används.

HAN-REN har en anläggningsnot (not 3 Inventarier, verktyg och installationer, Årets avskrivningar -186 000 och
-172 000) och raden Av- och nedskrivningar av materiella och immateriella anläggningstillgångar -186 000 och -172 000 i
resultaträkningen. Fallen nedan lägger till en not 7 utan hänvisning från balansräkningen och flyttar beloppet
mellan avskrivningsraden och Övriga externa kostnader, så att resultaträkningens summor står kvar."""
import re

import pytest
from conftest import RENA, text
from test_delnoter import _rad
from test_disposition_enhet import HAN, _byt, _kor, _till_tkr
from test_enhet_noter_flerar import _noter_i_kr

AVSKR = "Av- och nedskrivningar av materiella och immateriella anläggningstillgångar"
BARA_AVSKR = "Avskrivningar av materiella och immateriella anläggningstillgångar"
EXTERNA = "Övriga externa kostnader"
HUVUD = re.search(r"\n( +2026 +2025)\n", HAN).group(1)  # notens årsrubriker i HAN-REN
TAL = re.compile(r"-?\d{1,3}(?: \d{3})*")


def _tal(s):
    return int(s.replace(" ", ""))


def _fmt(v):
    return f"{v:,}".replace(",", " ")


def _rr_rad(t, namn):
    """Raden i resultaträkningen som börjar med namn."""
    i = t.index("Resultaträkning\n")
    return re.search(rf"^{re.escape(namn)} .*$", t[i:], flags=re.M).group()


def _satt(rad, varden):
    """Byt radens belopp mot varden, högerställda där de gamla stod."""
    m = list(TAL.finditer(rad))[-len(varden):]
    for x, v in reversed(list(zip(m, varden))):
        ny = _fmt(v)
        if len(ny) <= len(x.group()):
            rad = rad[:x.start()] + " " * (len(x.group()) - len(ny)) + ny + rad[x.end():]
        else:  # längre: ta platsen från mellanrummet till vänster
            rad = rad[:x.start() - (len(ny) - len(x.group()))] + ny + rad[x.end():]
    return rad


def _byt_namn(rad, gammalt, nytt):
    """Byt radens namn och behåll beloppen där de står."""
    belopp = rad[len(gammalt):].lstrip()
    return nytt + " " * max(1, len(rad) - len(belopp) - len(nytt)) + belopp


def _rr(t, ar, fjol, namn=None):
    """Sätt resultaträkningens avskrivningsrad till ar och fjol (i årsredovisningens enhet) och flytta skillnaden
    till Övriga externa kostnader, så att summorna står kvar. namn byter radens namn."""
    rad = _rr_rad(t, AVSKR)
    gamla = [_tal(x.group()) for x in TAL.finditer(rad)][-2:]
    ny = _satt(rad, [ar, fjol])
    if namn:
        ny = _byt_namn(ny, AVSKR, namn)
    t = _byt(t, rad, ny)
    ext = _rr_rad(t, EXTERNA)
    e = [_tal(x.group()) for x in TAL.finditer(ext)][-2:]
    return _byt(t, ext, _satt(ext, [e[0] + gamla[0] - ar, e[1] + gamla[1] - fjol]))


def _not(nr, rubrik, rader):
    """En not i HAN-REN:s layout. rader är (namn, i år, i fjol) eller "" för en tom rad."""
    ut = [f"Not {nr} {rubrik}", HUVUD]
    for r in rader:
        ut.append(_rad(r[0], *r[1:]) if r else "")
    return "\n".join(ut)


def _med_not(t, nottext):
    """Lägg noten sist bland noterna, före underskrifterna."""
    return _byt(t, "\n\nUnderskrifter", f"\n\n{nottext}\n\nUnderskrifter")


def _s10(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S10"]


def _ovriga_larm(res):
    return [(k["kontroll"], k["text"], k.get("orsak")) for k in res["kontroller"]
            if k["kontroll"] != "S10" and k["status"] != "stammer"]


# Not 7: en maskin med avskrivningar, en utrangering som återför avskrivningar (räknas aldrig) och förändringsraden
# "Avskrivningar" mellan ingående och utgående ackumulerade avskrivningar.
NOT7 = _not(7, "Maskiner och andra tekniska anläggningar", [
    ("Ingående anskaffningsvärden", "400 000", "400 000"),
    ("Försäljningar/utrangeringar", "-10 000"),
    ("Utgående anskaffningsvärden", "390 000", "400 000"),
    "",
    ("Ingående ackumulerade avskrivningar", "-100 000", "-68 000"),
    ("Försäljningar/utrangeringar", "10 000"),
    ("Avskrivningar", "-36 000", "-32 000"),
    ("Utgående ackumulerade avskrivningar", "-126 000", "-100 000"),
    "",
    ("Redovisat värde", "264 000", "300 000"),
])

# Not 7 med både avskrivningar (-20 000, -20 000) och nedskrivningar (-30 000 i år, inga i fjol).
NOT7_NED = _not(7, "Byggnader och mark", [
    ("Ingående anskaffningsvärden", "500 000", "500 000"),
    ("Utgående anskaffningsvärden", "500 000", "500 000"),
    "",
    ("Ingående avskrivningar", "-100 000", "-80 000"),
    ("Årets avskrivningar", "-20 000", "-20 000"),
    ("Utgående avskrivningar", "-120 000", "-100 000"),
    "",
    ("Ingående nedskrivningar", "0", "0"),
    ("Årets nedskrivningar", "-30 000", "0"),
    ("Utgående nedskrivningar", "-30 000", "0"),
    "",
    ("Redovisat värde", "350 000", "400 000"),
])


# ---------- rena filer ----------

@pytest.mark.parametrize("bolag,fil", RENA)
def test_rena_filer_ger_inga_larm_av_s10(bolag, fil, tmp_path):
    _, res = _kor(tmp_path, text(bolag, fil))
    assert [k for k in _s10(res) if k["status"] != "stammer"] == []
    if bolag == "HOL-REN":
        assert _s10(res) == []  # ingen avskrivningsrad och inga anläggningsnoter: ingen kontroll
    else:
        assert len(_s10(res)) == 2, _s10(res)


def test_testpaketets_ar_har_inget_larm_av_s10(tmp_path):
    # Testpaketets år har ett planterat fel i en annan kontroll; avskrivningarna stämmer.
    _, res = _kor(tmp_path, text("k2-testpaket", "arsredovisning_2026.txt"))
    assert [k["status"] for k in _s10(res)] == ["stammer", "stammer"], _s10(res)


# ---------- en not ----------

def test_en_not_stammer_bada_aren(tmp_path):
    _, res = _kor(tmp_path, HAN)
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["stammer", "stammer"], s10
    k = s10[0]
    assert k["text"].startswith(AVSKR) and k["avsnittstyp"] == "resultatrakning"
    assert (k["angivet"], k["beraknat"], k["differens"]) == (-186_000, -186_000, 0)
    assert (s10[1]["angivet"], s10[1]["beraknat"]) == (-172_000, -172_000)
    # notraden är en del av kontrollen, och kommentaren säger vilka noter och belopp som summerades
    assert len(k["delar"]) == 1
    assert "not 3" in k["anmarkning"] and "186 000" in k["anmarkning"], k["anmarkning"]
    rr = [c for c in res["belopp"] if c["text"] == AVSKR]
    rad = [c for c in res["belopp"] if c["text"] == "Årets avskrivningar"]
    assert {c["status"] for c in rr + rad} == {"stammer"}
    assert all(any(res["kontroller"][i]["kontroll"] == "S10" for i in c["kontroller"]) for c in rr + rad)


# ---------- flera noter ----------

def test_flera_noter_summeras(tmp_path):
    t = _rr(_med_not(HAN, NOT7), -222_000, -204_000)
    _, res = _kor(tmp_path, t)
    assert _ovriga_larm(res) == []
    s10 = _s10(res)
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in s10] == [("stammer", -222_000, -222_000),
                                                                          ("stammer", -204_000, -204_000)], s10
    assert len(s10[0]["delar"]) == 2
    anm = s10[0]["anmarkning"]
    assert "not 3" in anm and "not 7" in anm and "186 000" in anm and "36 000" in anm, anm
    # återförda avskrivningar på utrangerade tillgångar räknas aldrig in
    assert "10 000" not in anm, anm


def test_atervorda_avskrivningar_raknas_inte(tmp_path):
    # Räknades Försäljningar/utrangeringar (10 000) in vore summan 212 000 eller 232 000, inte 222 000.
    t = _rr(_med_not(HAN, NOT7), -232_000, -204_000)
    _, res = _kor(tmp_path, t)
    assert [k["status"] for k in _s10(res)] == ["avviker", "stammer"]
    assert _s10(res)[0]["beraknat"] == -222_000


# ---------- en not som saknar raden ----------

def test_not_utan_arets_avskrivningar_raknas_med_noll(tmp_path):
    # Not 7: helt avskriven tillgång, ingående = utgående avskrivningar och ingen rad för årets avskrivningar.
    not7 = _not(7, "Datorer", [
        ("Ingående anskaffningsvärden", "50 000", "50 000"),
        ("Utgående anskaffningsvärden", "50 000", "50 000"),
        "",
        ("Ingående avskrivningar", "-50 000", "-50 000"),
        ("Utgående avskrivningar", "-50 000", "-50 000"),
        "",
        ("Redovisat värde", "0", "0"),
    ])
    _, res = _kor(tmp_path, _med_not(HAN, not7))
    assert _ovriga_larm(res) == []
    assert [k["status"] for k in _s10(res)] == ["stammer", "stammer"]


def test_not_med_okand_avskrivningsrad_kan_inte_kontrolleras(tmp_path):
    # En rad som talar om avskrivningar men inte är någon av de kända: vilken rad är årets avskrivning?
    not7 = _not(7, "Byggnader", [
        ("Ingående anskaffningsvärden", "500 000", "500 000"),
        ("Utgående anskaffningsvärden", "500 000", "500 000"),
        "",
        ("Ingående avskrivningar", "-100 000", "-80 000"),
        ("Avskrivningar på uppskrivet belopp", "-20 000", "-20 000"),
        ("Utgående avskrivningar", "-120 000", "-100 000"),
        "",
        ("Redovisat värde", "380 000", "400 000"),
    ])
    _, res = _kor(tmp_path, _rr(_med_not(HAN, not7), -206_000, -192_000))
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["kan_ej_kontrolleras"] * 2, s10
    assert all("not 7" in k["orsak"] and "Avskrivningar på uppskrivet belopp" in k["orsak"] for k in s10), s10
    assert [c["status"] for c in res["belopp"] if c["text"] == AVSKR] == ["ej_kontrollerad"] * 2


# ---------- fel summa ----------

def test_fel_summa_avviker(tmp_path):
    _, res = _kor(tmp_path, _rr(HAN, -196_000, -172_000))
    assert _ovriga_larm(res) == []
    s10 = _s10(res)
    assert [(k["status"], k["angivet"], k["beraknat"], k["differens"]) for k in s10] == [
        ("avviker", -196_000, -186_000, -10_000), ("stammer", -172_000, -172_000, 0)], s10
    ar = [c for c in res["belopp"] if c["text"] == AVSKR and c["belopp"] == "-196 000"]
    assert [c["status"] for c in ar] == ["avviker"]
    # notraden prickas inte av när summan avviker
    rad = [c for c in res["belopp"] if c["text"] == "Årets avskrivningar" and c["belopp"] == "-186 000"]
    assert [c["status"] for c in rad] == ["ej_kontrollerad"], rad


def test_jamforelsearet_kontrolleras_for_sig(tmp_path):
    _, res = _kor(tmp_path, _rr(HAN, -186_000, -182_000))
    s10 = _s10(res)
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in s10] == [("stammer", -186_000, -186_000),
                                                                          ("avviker", -182_000, -172_000)], s10
    assert s10[1]["kolumnnamn"] != s10[0]["kolumnnamn"]


# ---------- nedskrivningar ----------

def test_nedskrivningar_raknas_nar_raden_omfattar_dem(tmp_path):
    t = _rr(_med_not(HAN, NOT7_NED), -236_000, -192_000)
    _, res = _kor(tmp_path, t)
    assert _ovriga_larm(res) == []
    s10 = _s10(res)
    assert [(k["status"], k["beraknat"]) for k in s10] == [("stammer", -236_000), ("stammer", -192_000)], s10
    assert "30 000" in s10[0]["anmarkning"] and "Årets nedskrivningar" in s10[0]["anmarkning"]


def test_nedskrivningar_raknas_inte_nar_raden_bara_galler_avskrivningar(tmp_path):
    t = _rr(_med_not(HAN, NOT7_NED), -206_000, -192_000, namn=BARA_AVSKR)
    _, res = _kor(tmp_path, t)
    assert _ovriga_larm(res) == []
    s10 = _s10(res)
    assert [(k["status"], k["beraknat"]) for k in s10] == [("stammer", -206_000), ("stammer", -192_000)], s10
    assert "Årets nedskrivningar" not in s10[0]["anmarkning"]


def test_nedskrivningar_inraknade_i_bara_avskrivningar_stammer_med_kommentar(tmp_path):
    # Beslut i issue #78: stämmer raden först när årets nedskrivningar i samma noter räknas med, stämmer S10.
    t = _rr(_med_not(HAN, NOT7_NED), -236_000, -192_000, namn=BARA_AVSKR)
    _, res = _kor(tmp_path, t)
    s10 = _s10(res)
    assert [(k["status"], k["beraknat"]) for k in s10] == [("stammer", -236_000), ("stammer", -192_000)], s10
    assert "Årets nedskrivningar" in s10[0]["anmarkning"] and "30 000" in s10[0]["anmarkning"]


def test_nedskrivningar_stammer_inte_ens_med_dem_avviker_utan_nedskrivningar(tmp_path):
    t = _rr(_med_not(HAN, NOT7_NED), -230_000, -192_000, namn=BARA_AVSKR)
    _, res = _kor(tmp_path, t)
    assert [(k["status"], k["beraknat"]) for k in _s10(res)] == [("avviker", -206_000), ("stammer", -192_000)]


# ---------- återförda nedskrivningar (issue #78) ----------

# Not 7 har årets avskrivningar (-50 000, -40 000) och återförda nedskrivningar (20 000 båda åren); not 3 i HAN-REN har
# -186 000 och -172 000. Utan återföringarna blir summan -236 000 och -212 000, med dem -216 000 och -192 000.
NOT7_ATERF = _not(7, "Byggnader", [
    ("Ingående anskaffningsvärden", "900 000", "900 000"),
    ("Utgående anskaffningsvärden", "900 000", "900 000"),
    "",
    ("Ingående avskrivningar", "-100 000", "-60 000"),
    ("Årets avskrivningar", "-50 000", "-40 000"),
    ("Utgående avskrivningar", "-150 000", "-100 000"),
    "",
    ("Ingående nedskrivningar", "-60 000", "-80 000"),
    ("Återförda nedskrivningar", "20 000", "20 000"),
    ("Utgående nedskrivningar", "-40 000", "-60 000"),
    "",
    ("Redovisat värde", "710 000", "740 000"),
])


def test_aterforda_nedskrivningar_raknas_nar_raden_annars_avviker(tmp_path):
    t = _rr(_med_not(HAN, NOT7_ATERF), -216_000, -192_000, namn=BARA_AVSKR)
    _, res = _kor(tmp_path, t)
    assert _ovriga_larm(res) == []
    s10 = _s10(res)
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in s10] == [("stammer", -216_000, -216_000),
                                                                          ("stammer", -192_000, -192_000)], s10
    anm = s10[0]["anmarkning"]
    assert "nedskrivningar" in anm and "Återförda nedskrivningar" in anm and "20 000" in anm, anm


def test_stammer_raden_utan_nedskrivningar_ar_kommentaren_oforandrad(tmp_path):
    t = _rr(_med_not(HAN, NOT7_ATERF), -236_000, -212_000, namn=BARA_AVSKR)
    _, res = _kor(tmp_path, t)
    s10 = _s10(res)
    assert [(k["status"], k["beraknat"]) for k in s10] == [("stammer", -236_000), ("stammer", -212_000)], s10
    assert "Återförda nedskrivningar" not in s10[0]["anmarkning"], s10[0]["anmarkning"]


def test_fel_belopp_avviker_aven_med_nedskrivningar(tmp_path):
    t = _rr(_med_not(HAN, NOT7_ATERF), -210_000, -192_000, namn=BARA_AVSKR)
    _, res = _kor(tmp_path, t)
    s10 = _s10(res)
    # första året avviker som i dag, med beräkningen utan nedskrivningar; andra året stämmer med återföringen
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in s10] == [("avviker", -210_000, -236_000),
                                                                          ("stammer", -192_000, -192_000)], s10


def test_av_och_nedskrivningar_med_aterforda_nedskrivningar_ar_oforandrat(tmp_path):
    # Raden "Av- och nedskrivningar" omfattar redan nedskrivningar; ändringen i issue #78 gäller bara rader som heter
    # "Avskrivningar". Resultatet är detsamma som före ändringen: avviker, eftersom återförda nedskrivningar inte räknas.
    t = _rr(_med_not(HAN, NOT7_ATERF), -216_000, -192_000)
    _, res = _kor(tmp_path, t)
    assert [(k["status"], k["beraknat"]) for k in _s10(res)] == [("avviker", -236_000), ("avviker", -212_000)], _s10(res)


# ---------- enheter ----------

def test_noter_i_tkr_stammer(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(HAN))
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in _s10(res)] == [("stammer", -186, -186),
                                                                                ("stammer", -172, -172)]


def test_noter_i_kr_i_arsredovisning_i_tkr_stammer(tmp_path):
    _, res = _kor(tmp_path, _noter_i_kr(HAN))
    s10 = _s10(res)
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in s10] == [("stammer", -186, -186),
                                                                          ("stammer", -172, -172)], s10
    assert s10[0]["enhetsbyte"] == "tkr mot kr"
    assert "186 000 kr" in s10[0]["anmarkning"], s10[0]["anmarkning"]


def test_noter_i_kr_i_arsredovisning_i_tkr_med_fel_avviker(tmp_path):
    _, res = _kor(tmp_path, _rr(_noter_i_kr(HAN), -196, -172))
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in _s10(res)] == [("avviker", -196, -186),
                                                                                ("stammer", -172, -172)]


def test_avrundning_en_enhet_per_omraknad_not(tmp_path):
    # Not 3 i kr (186 000) mot 187 tkr: en enhets avrundning i den grövre enheten godtas. 188 tkr gör det inte.
    _, res = _kor(tmp_path, _rr(_noter_i_kr(HAN), -187, -172))
    assert [k["status"] for k in _s10(res)] == ["stammer", "stammer"]
    assert _s10(res)[0].get("avrundning")
    _, res = _kor(tmp_path, _rr(_noter_i_kr(HAN), -188, -172))
    assert [k["status"] for k in _s10(res)] == ["avviker", "stammer"]


# ---------- en not som inte går att läsa ----------

def test_not_med_olasligt_belopp_kan_inte_kontrolleras(tmp_path):
    rad = re.search(r"^Årets avskrivningar .*$", HAN, flags=re.M).group()
    t = _byt(HAN, rad, rad.replace(" -186 000", "-1 86 000", 1))
    _, res = _kor(tmp_path, t)
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["kan_ej_kontrolleras", "stammer"], s10
    assert "not 3" in s10[0]["orsak"] and "läsas säkert" in s10[0]["orsak"], s10[0]["orsak"]


def test_not_vars_enhet_inte_gar_att_faststalla_kan_inte_kontrolleras(tmp_path):
    # Not 7 står utan enhet i en årsredovisning i tkr och har ingen post i balansräkningen att härleda enheten ur:
    # 36 000 kan vara kr eller tkr. Läst i kr vore summan 222 tkr, men enheten väljs aldrig så att summan stämmer.
    t = _rr(_med_not(_noter_i_kr(HAN), NOT7), -222, -204)
    _, res = _kor(tmp_path, t)
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["kan_ej_kontrolleras"] * 2, s10
    assert all("not 7" in k["orsak"] and "enhet" in k["orsak"] for k in s10), s10


def test_noter_som_gar_att_lasa_storre_an_raden_i_varje_enhet_avviker(tmp_path):
    # Not 3 (186 000 kr, enheten härledd ur balansräkningen) och not 7 (36 000, enheten okänd) mot 200 tkr: redan
    # med not 7 läst i kr är summan 222 000 kr, större än 200 tkr i varje enhet not 7 kan stå i.
    t = _rr(_med_not(_noter_i_kr(HAN), NOT7), -200, -204)
    _, res = _kor(tmp_path, t)
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["avviker", "kan_ej_kontrolleras"], s10
    assert "varje enhet" in s10[0]["orsak"] and "not 7" in s10[0]["orsak"], s10[0]


def test_olasbar_not_men_ovriga_storre_an_raden_avviker(tmp_path):
    rad = re.search(r"^Avskrivningar .*$", NOT7, flags=re.M).group()
    not7 = _byt(NOT7, rad, rad.replace(" -36 000", "-3 6 000", 1))
    _, res = _kor(tmp_path, _rr(_med_not(HAN, not7), -150_000, -204_000))
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["avviker", "stammer"], s10
    assert "not 7" in s10[0]["orsak"], s10[0]


# ---------- det ena men inte det andra, och uppställningar som inte prövas ----------

def _utan_avskrivningsrad(t, namn="Handelsvaror"):
    """Lägg avskrivningarna i raden namn och ta bort avskrivningsraden ur resultaträkningen."""
    avs = _rr_rad(t, AVSKR)
    a = [_tal(x.group()) for x in TAL.finditer(avs)][-2:]
    rad = _rr_rad(t, "Handelsvaror")
    h = [_tal(x.group()) for x in TAL.finditer(rad)][-2:]
    ny = _satt(rad, [h[0] + a[0], h[1] + a[1]])
    if namn != "Handelsvaror":
        ny = _byt_namn(ny, "Handelsvaror", namn)
    return _byt(_byt(t, rad, ny), avs + "\n", "")


def test_noter_men_ingen_rad_i_resultatrakningen_kan_inte_kontrolleras(tmp_path):
    _, res = _kor(tmp_path, _utan_avskrivningsrad(HAN))
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["kan_ej_kontrolleras"] * 2, s10
    assert all(k["avsnittstyp"] == "noter" and "resultaträkningen" in k["orsak"] for k in s10), s10


def test_funktionsindelad_resultatrakning_ger_ingen_kontroll(tmp_path):
    _, res = _kor(tmp_path, _utan_avskrivningsrad(HAN, "Kostnad för sålda varor"))
    assert _s10(res) == []


def test_rad_i_resultatrakningen_men_inga_noter_kan_inte_kontrolleras(tmp_path):
    i = HAN.index("Not 3 ")
    j = HAN.index("\nNot 4 ")
    _, res = _kor(tmp_path, HAN[:i] + HAN[j + 1:])
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["kan_ej_kontrolleras"] * 2, s10
    assert all(k["avsnittstyp"] == "resultatrakning" and "not" in k["orsak"] for k in s10), s10


def test_leasingnot_kan_inte_kontrolleras(tmp_path):
    not7 = NOT7.replace("Not 7 Maskiner och andra tekniska anläggningar", "Not 7 Finansiell leasing")
    _, res = _kor(tmp_path, _rr(_med_not(HAN, not7), -222_000, -204_000))
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["kan_ej_kontrolleras"] * 2, s10
    assert all("leasing" in k["orsak"] and "not 7" in k["orsak"] for k in s10), s10


def test_koncernredovisning_ger_ingen_kontroll(tmp_path):
    t = HAN.replace("Resultaträkning\nBelopp i kr", "Koncernens resultaträkning\nBelopp i kr", 1)
    _, res = _kor(tmp_path, t)
    assert _s10(res) == []


# ---------- notens enhet utan notkolumn, och två avskrivningsrader ----------

def test_utan_notkolumn_harleds_notens_enhet_ur_balansraden_med_samma_namn(tmp_path):
    # KON-REN står i tkr. Utan notkolumn hänvisar ingen rad till not 3; enheten härleds då ur Redovisat värde mot
    # balansraden som heter som notens rubrik, inte ur avskrivningarna som prövas.
    from varianter import VARIANTER
    _, res = _kor(tmp_path, VARIANTER["utan_notkolumn"](text("KON-REN", "arsredovisning_2026.txt")))
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in _s10(res)] == [("stammer", -118, -118),
                                                                                ("stammer", -110, -110)]


def test_tva_rader_i_resultatrakningen_raknas_ihop(tmp_path):
    t = _rr(_med_not(HAN, NOT7), -186_000, -172_000, namn="Avskrivningar av materiella anläggningstillgångar")
    mat = _rr_rad(t, "Avskrivningar av materiella anläggningstillgångar")
    imm = _byt_namn(_satt(mat, [-36_000, -32_000]), "Avskrivningar av materiella anläggningstillgångar",
                    "Avskrivningar av immateriella anläggningstillgångar")
    t = _byt(t, mat, mat + "\n" + imm)
    ext = _rr_rad(t, EXTERNA)
    e = [_tal(x.group()) for x in TAL.finditer(ext)][-2:]
    t = _byt(t, ext, _satt(ext, [e[0] + 36_000, e[1] + 32_000]))
    _, res = _kor(tmp_path, t)
    assert _ovriga_larm(res) == []
    s10 = _s10(res)
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in s10] == [("stammer", -222_000, -222_000),
                                                                          ("stammer", -204_000, -204_000)], s10
    assert "2 rader" in s10[0]["anmarkning"] and len(s10[0]["delar"]) == 3


def test_arets_avskrivningar_utanfor_ett_block_kan_inte_kontrolleras(tmp_path):
    not7 = _not(7, "Övrigt", [("Årets avskrivningar", "-36 000", "-32 000")])
    _, res = _kor(tmp_path, _rr(_med_not(HAN, not7), -222_000, -204_000))
    s10 = _s10(res)
    assert [k["status"] for k in s10] == ["kan_ej_kontrolleras"] * 2, s10
    assert "not 7" in s10[0]["orsak"] and "ingående och utgående" in s10[0]["orsak"], s10[0]["orsak"]


def test_rad_som_hanvisar_till_anlaggningsnoterna_kontrolleras(tmp_path):
    # Resultaträkningens rad hänvisar själv till not 3 och 7: de är ändå anläggningsnoter, inga specifikationer.
    t = _rr(_med_not(HAN, NOT7), -222_000, -204_000)
    rad = _rr_rad(t, AVSKR)
    kol = _rr_rad(t, "Personalkostnader").index(" 2 ") + 1  # notkolumnen i resultaträkningen
    ny = rad[:kol - 3] + "3, 7" + rad[kol + 1:]
    t = _byt(t, rad, ny)
    dok, res = _kor(tmp_path, t)
    assert next(r for a in dok["avsnitt"] for x in a["tabeller"] for r in x["rader"]
                if r["text"] == AVSKR)["not"] == "3, 7"
    assert [(k["status"], k["beraknat"]) for k in _s10(res)] == [("stammer", -222_000), ("stammer", -204_000)]


def test_notnummer_i_radnamnet_hindrar_inte_kontrollen(tmp_path):
    # Står notnumret som en del av radtexten (programmet har ingen notkolumn) känns raden ändå igen.
    t = _rr(_med_not(HAN, NOT7), -222_000, -204_000)
    rad = _rr_rad(t, AVSKR)
    t = _byt(t, rad, AVSKR + " 3, 7" + rad[len(AVSKR) + 5:])
    _, res = _kor(tmp_path, t)
    assert [(k["status"], k["beraknat"]) for k in _s10(res)] == [("stammer", -222_000), ("stammer", -204_000)]


# ---------- registreringen och rapporten ----------

def test_s10_ar_registrerad_med_namn():
    from sifferkontroll import kontroller, rapport
    assert "S10" in kontroller.KONTROLLER
    assert rapport.KONTROLLNAMN["S10"][0].isupper()


# ---------- avskrivning på uppskrivet belopp (issue #75) ----------

# Påhittade belopp: Byggnader och mark har två rader (80 000 + 40 000), inventarierna i not 3 186 000.
NOT7_UPPSKR = _not(7, "Byggnader och mark", [
    ("Ingående anskaffningsvärden", "500 000", "500 000"),
    ("Utgående anskaffningsvärden", "500 000", "500 000"),
    "",
    # Årets ingående avskrivningar är fjolårets utgående (S11); en utrangering återför avskrivningar, som S10
    # aldrig räknar.
    ("Ingående avskrivningar", "-99 900", "-9 900"),
    ("Återförda avskrivningar på utrangeringar", "89 900", "0"),
    ("Årets avskrivningar", "-80 000", "-90 000"),
    ("Utgående ackumulerade avskrivningar", "-90 000", "-99 900"),
    ("Årets avskrivningar på uppskrivet belopp", "-40 000", "-40 000"),
    "",
    ("Redovisat värde", "410 000", "400 100"),
])
NOT8_FOND = _not(8, "Uppskrivningsfond", [
    ("Ingående uppskrivningsfond", "400 000", "440 000"),
    ("Avskrivning av uppskrivna tillgångar", "-40 000", "-40 000"),
    ("Utgående uppskrivningsfond", "360 000", "400 000"),
])


def test_arets_avskrivningar_pa_uppskrivet_belopp_raknas_en_gang(tmp_path):
    t = _rr(_med_not(_med_not(HAN, NOT7_UPPSKR), NOT8_FOND), -306_000, -302_000)
    _, res = _kor(tmp_path, t)
    assert _ovriga_larm(res) == []
    s10 = _s10(res)
    assert [(k["status"], k["angivet"], k["beraknat"]) for k in s10] == [("stammer", -306_000, -306_000),
                                                                          ("stammer", -302_000, -302_000)], s10
    anm = s10[0]["anmarkning"]
    assert "Årets avskrivningar på uppskrivet belopp" in anm and "40 000" in anm and "80 000" in anm, anm
    assert "uppskrivna tillgångar" not in anm, anm  # fondens rad räknas inte en gång till
    assert len(s10[0]["delar"]) == 3


def test_uppskrivet_belopp_inne_i_blocket_raknas(tmp_path):
    not7 = _not(7, "Byggnader och mark", [
        ("Ingående anskaffningsvärden", "500 000", "500 000"),
        ("Utgående anskaffningsvärden", "500 000", "500 000"),
        "",
        ("Ingående avskrivningar", "-10 000", "-9 900"),
        ("Årets avskrivningar", "-80 000", "-90 000"),
        ("Årets avskrivningar på uppskrivningar", "-40 000", "-40 000"),
        ("Utgående ackumulerade avskrivningar", "-130 000", "-139 900"),
        "",
        ("Redovisat värde", "370 000", "360 000"),
    ])
    _, res = _kor(tmp_path, _rr(_med_not(HAN, not7), -306_000, -302_000))
    assert [k["status"] for k in _s10(res)] == ["stammer", "stammer"], _s10(res)


def test_uppskrivet_belopp_utelamnat_avviker_inte_laengre_tyst(tmp_path):
    # Resultaträkningen utan uppskrivningens 40 000: summan 346 000 mot 306 000 avviker.
    t = _rr(_med_not(HAN, NOT7_UPPSKR), -346_000, -342_000)
    _, res = _kor(tmp_path, t)
    assert [k["status"] for k in _s10(res)] == ["avviker", "avviker"]


def test_uppskrivet_belopp_i_ett_block_for_uppskrivningar_ger_ingen_varning(tmp_path):
    """Raden mellan Ingående och Utgående uppskrivningar läggs inte i utanför (S10 förblir kontrollerbar)."""
    not7 = _not(7, "Byggnader och mark", [
        ("Ingående anskaffningsvärden", "500 000", "500 000"),
        ("Utgående anskaffningsvärden", "500 000", "500 000"),
        "",
        ("Ingående uppskrivningar", "400 000", "440 000"),
        ("Årets avskrivningar på uppskrivet belopp", "-40 000", "-40 000"),
        ("Utgående uppskrivningar", "360 000", "400 000"),
        "",
        ("Ingående avskrivningar", "-10 000", "-9 900"),
        ("Årets avskrivningar", "-80 000", "-90 000"),
        ("Utgående ackumulerade avskrivningar", "-90 000", "-99 900"),
        "",
        ("Redovisat värde", "770 000", "840 100"),
    ])
    _, res = _kor(tmp_path, _rr(_med_not(HAN, not7), -266_000, -262_000))
    assert all("utanför" not in (k.get("orsak") or "") and "inte i ett block" not in (k.get("orsak") or "")
               for k in _s10(res)), _s10(res)


NOT7_UPPSKRIVNINGSBLOCK = _not(7, "Byggnader och mark", [
    ("Ingående anskaffningsvärden", "500 000", "500 000"),
    ("Utgående ackumulerade anskaffningsvärden", "500 000", "500 000"),
    "",
    ("Ingående avskrivningar", "-99 900", "-9 900"),
    ("Årets avskrivningar", "-80 000", "-90 000"),
    ("Utgående ackumulerade avskrivningar", "-179 900", "-99 900"),
    "",
    ("Ingående uppskrivningar", "400 000", "440 000"),
    ("Årets avskrivningar på uppskrivet belopp", "-40 000", "-40 000"),
    ("Utgående ackumulerade uppskrivningar", "360 000", "400 000"),
    "",
    ("Utgående redovisat värde", "680 100", "800 100"),
])


def test_avskrivning_i_uppskrivningsblock_raknas_med(tmp_path):
    """Pilotfil 2026-12-11: avskrivningen på uppskrivet belopp står mellan Ingående och Utgående uppskrivningar, och
    resultaträkningens rad är summan av den och årets avskrivningar i noterna. Raden hoppades över en tid, och då
    avvek S10 med just det beloppet."""
    _, res = _kor(tmp_path, _rr(_med_not(HAN, NOT7_UPPSKRIVNINGSBLOCK), -306_000, -302_000))
    assert [k["status"] for k in _s10(res)] == ["stammer", "stammer"], _s10(res)


def test_avskrivning_i_uppskrivningsblock_som_saknas_i_resultatrakningen_avviker(tmp_path):
    _, res = _kor(tmp_path, _rr(_med_not(HAN, NOT7_UPPSKRIVNINGSBLOCK), -266_000, -262_000))
    assert [k["status"] for k in _s10(res)] == ["avviker", "avviker"], _s10(res)
