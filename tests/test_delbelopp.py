"""S13 (issue #92): ett delbelopp i en not ("varav från koncernföretag", "som avser skulder till koncernföretag",
"senare än fem år efter balansdagen") får inte vara större till beloppet än posten i resultat- eller
balansräkningen som noten hör till.

Beslut (svaret på frågan i issuen): kontrollen redovisas som stämmer i kontroller/1, men beloppet blir inte grönt.
Att delen inte är större än posten visar inte att delen är rätt; ett grönt belopp ska ge larm när det ändras
(verktyg/mutation.py), och delnoter har sedan issue #12 aldrig fått bli gröna. Beloppet står kvar som grått med en
egen text som säger vad som prövades: "inte större än posten". Är delen större avviker den (rött).

Återskapat på det fiktiva testbolaget HAN-REN: Övriga ränteintäkter 4 000 (3 000), Räntekostnader -92 000
(-104 000), Övriga skulder till kreditinstitut 1 000 000 (1 250 000) långfristigt med not 4 och 250 000 (250 000)
kortfristigt. Inga verkliga årsredovisningar används."""
import pytest
from conftest import text
from openpyxl import load_workbook

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BREDD = 113  # högerkanten för årets kolumn i HAN-REN:s noter
RANTEKOSTNADER = "Räntekostnader och liknande resultatposter"
RANTEINTAKTER = "Övriga ränteintäkter och liknande resultatposter"
KONCERNRANTA = "Räntekostnader och liknande resultatposter som avser skulder till koncernföretag"
FEM_AR = "Skulder som förfaller senare än fem år efter balansdagen"
NOT4 = FEM_AR + " " * 57 + "0" + " " * 16 + "250 000"


def _rad(namn, i_ar, i_fjol=None):
    r = namn + " " * (BREDD - len(namn) - len(i_ar)) + i_ar
    return r + (" " * (24 - len(i_fjol)) + i_fjol if i_fjol else "")


def _notkolumn(t):
    """Kolumnen där notnumret står i räkningarna."""
    kol = next(r for r in t if r.startswith("Inventarier, verktyg och installationer ") and r.rstrip()[-1] == "0")
    return len(kol) - len(kol[kol.index("3 "):])


def _med_not(rr_rad, rader, rubrik=None):
    """HAN-REN där raden rr_rad i resultaträkningen hänvisar till not 7, med raderna [(namn, i år, i fjol)]."""
    t = HAN.splitlines()
    i = next(n for n, r in enumerate(t) if r.startswith(rr_rad))
    nk = _notkolumn(t)
    t[i] = t[i][:nk] + "7" + t[i][nk + 1:]
    arsrad = t[next(n for n, r in enumerate(t) if r.startswith("Not 4 ")) + 1]
    j = next(n for n, r in enumerate(t) if r.startswith("Bolaget har inga eventualförpliktelser"))
    t[j + 1:j + 1] = ["", f"Not 7 {rubrik or rr_rad}", arsrad] + [_rad(*x) for x in rader]
    return "\n".join(t) + "\n"


def _byt(t, gammal, ny):
    assert gammal in t, gammal
    return t.replace(gammal, ny, 1)


def _kor(tmp_path, t, valda=None):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    return dok, kontroller.kor(dok, valda=valda)


def _s13(res, nr=None):
    """S13-resultaten, för not nr när den anges (HAN-REN:s egen not 4 har en del i fjol: 250 000)."""
    return [k for k in res["kontroller"] if k["kontroll"] == "S13" and (nr is None or k["text"].startswith(f"Not {nr}:"))]


def _notceller(res, radtext, nr=None):
    """Beloppen på raden radtext i noterna (i den sista nottabellen när nr inte anges)."""
    noter = [c for c in res["belopp"] if c["avsnittstyp"] == "noter"]
    tabell = noter[-1]["tabell"] if nr is None else nr
    return [c for c in noter if c["tabell"] == tabell and c["text"] == radtext]


def _rakningsceller(res, radtext, typ):
    return [c for c in res["belopp"] if c["avsnittstyp"] == typ and c["text"] == radtext]


# ---------- räntekostnader till koncernföretag (resultaträkningen) ----------

def test_koncernranta_mindre_an_posten_stammer_men_blir_inte_gron(tmp_path):
    _, res = _kor(tmp_path, _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "7 616", "6 500"), ("", "7 616", "6 500")]))
    s13 = _s13(res, "7")
    # raden och den onamngivna summaraden under den, båda åren
    assert len(s13) == 4 and {k["status"] for k in s13} == {"stammer"}, s13
    rad = [k for k in s13 if k["text"].startswith(f"Not 7: {KONCERNRANTA}")]
    assert {k["kolumnnamn"] for k in rad} == {"2026", "2025"}
    assert all(k["mot"]["text"] == RANTEKOSTNADER and k["jamfort_med"] == "resultaträkningen" for k in s13)
    # S5 prövar summaraden mot notens enda rad (issue #90): blå ränder, aldrig grönt
    for c in _notceller(res, KONCERNRANTA) + _notceller(res, ""):
        assert c["status"] == "bara_i_summa", c


def test_koncernranta_utan_summarad_forblir_gra(tmp_path):
    _, res = _kor(tmp_path, _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "7 616", "6 500")]))
    s13 = _s13(res, "7")
    assert len(s13) == 2 and {k["status"] for k in s13} == {"stammer"}, s13
    celler = _notceller(res, KONCERNRANTA)
    assert len(celler) == 2
    for c in celler:
        assert c["status"] == "ej_kontrollerad", c
        assert "inte är större än" in c["orsak"] and "visar inte att beloppet är rätt" in c["orsak"], c


def test_koncernranta_storre_an_posten_avviker(tmp_path):
    _, res = _kor(tmp_path, _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "120 000", "6 500")]))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert len(fel) == 1, fel
    k = fel[0]
    assert k["kontroll"] == "S13" and k["kolumnnamn"] == "2026"
    assert k["angivet"] == 120_000 and k["differens"] == 28_000
    assert "större än hela posten" in k["orsak"] and RANTEKOSTNADER in k["orsak"]
    assert [c["status"] for c in _notceller(res, KONCERNRANTA)] == ["avviker", "ej_kontrollerad"]


def test_posten_i_rakningen_paverkas_inte_av_att_delen_stammer(tmp_path):
    """Att delen inte är större säger ingenting om posten: den har samma status och kontroller som utan S13."""
    t = _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "7 616", "6 500")])
    _, med = _kor(tmp_path, t)
    alla = set(kontroller.KONTROLLER) - {"S13"}
    _, utan = _kor(tmp_path, t, valda=alla)
    post_med = _rakningsceller(med, RANTEKOSTNADER, "resultatrakning")
    post_utan = _rakningsceller(utan, RANTEKOSTNADER, "resultatrakning")
    assert [c["status"] for c in post_med] == [c["status"] for c in post_utan]
    for c in post_med:
        assert not [i for i in c["kontroller"] if med["kontroller"][i]["kontroll"] == "S13"], c


def test_s4_rapporterar_inte_langre_delar(tmp_path):
    """Prövningen av delar har flyttat från S4 till S13: S4 ger ingenting för en not som bara visar delar."""
    _, res = _kor(tmp_path, _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "120 000", "6 500")]))
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith("Not 7")]
    _, bara_s4 = _kor(tmp_path, _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "120 000", "6 500")]), valda={"S4"})
    assert not [k for k in bara_s4["kontroller"] if k["text"].startswith("Not 7")]


def test_noll_provas_inte(tmp_path):
    """0 är aldrig större än posten; ett resultat för det säger ingenting."""
    _, res = _kor(tmp_path, _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "7 616", "0")]))
    assert {k["kolumnnamn"] for k in _s13(res, "7")} == {"2026"}
    noll = [c for c in _notceller(res, KONCERNRANTA) if c["belopp"] == "0"]
    assert len(noll) == 1 and "inte är större än" not in noll[0]["orsak"]


def test_koncernranta_med_minus_i_noten_jamfors_till_beloppet(tmp_path):
    _, res = _kor(tmp_path, _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "-7 616", "-6 500")]))
    assert {k["status"] for k in _s13(res, "7")} == {"stammer"}


# ---------- "varav från koncernföretag" i noten till ränteintäkterna ----------

def test_varav_fran_koncernforetag_mot_ranteintakterna(tmp_path):
    _, res = _kor(tmp_path, _med_not(RANTEINTAKTER, [("varav från koncernföretag", "3 189", "2 900")]))
    s13 = _s13(res, "7")
    assert len(s13) == 2 and {k["status"] for k in s13} == {"stammer"}, s13
    assert all(k["mot"]["text"] == RANTEINTAKTER for k in s13)


def test_varav_fran_koncernforetag_storre_an_ranteintakterna_avviker(tmp_path):
    _, res = _kor(tmp_path, _med_not(RANTEINTAKTER, [("varav från koncernföretag", "3 189", "4 000")]))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert [(k["kontroll"], k["kolumnnamn"], k["differens"]) for k in fel] == [("S13", "2025", 1_000)], fel


# ---------- senare än fem år (balansräkningen) ----------

def test_senare_an_fem_ar_mot_posten_i_balansrakningen(tmp_path):
    _, res = _kor(tmp_path, _byt(HAN, NOT4, _rad(FEM_AR, "400 000", "250 000")))
    s13 = _s13(res)
    assert len(s13) == 2 and {k["status"] for k in s13} == {"stammer"}, s13
    assert all(k["mot"]["text"] == "Övriga skulder till kreditinstitut" and k["jamfort_med"] == "balansräkningen"
               for k in s13)
    assert {c["status"] for c in _notceller(res, FEM_AR, nr=s13[0]["tabell"])} == {"ej_kontrollerad"}


def test_senare_an_fem_ar_storre_an_posten_avviker(tmp_path):
    _, res = _kor(tmp_path, _byt(HAN, NOT4, _rad(FEM_AR, "1 200 000", "250 000")))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert [(k["kontroll"], k["differens"]) for k in fel] == [("S13", 200_000)], fel


def test_notens_summarad_provas_ocksa(tmp_path):
    """Summan av delarna är också en del av posten (piloten ville se summaraden prövad)."""
    ny = _rad(FEM_AR, "400 000", "250 000") + "\n" + _rad("Summa", "400 000", "250 000")
    _, res = _kor(tmp_path, _byt(HAN, NOT4, ny))
    summa = [k for k in _s13(res) if k["text"].startswith("Not 4: Summa")]
    assert len(summa) == 2 and {k["status"] for k in summa} == {"stammer"}, summa
    ny = _rad(FEM_AR, "400 000", "250 000") + "\n" + _rad("Summa", "1 400 000", "250 000")
    _, res = _kor(tmp_path, _byt(HAN, NOT4, ny))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker" and k["kontroll"] == "S13"]
    assert [k["text"] for k in fel] == ["Not 4: Summa är en del av Övriga skulder till kreditinstitut"], fel


def test_rubrik_med_notnummer_provas_mot_gruppens_summa(tmp_path):
    """"Långfristiga skulder  4" utan belopp: helheten är Summa långfristiga skulder."""
    t = HAN.splitlines()
    i = next(n for n, r in enumerate(t) if r.startswith("Övriga skulder till kreditinstitut") and " 4 " in r)
    nk = t[i].index(" 4 ") + 1
    t[i] = t[i][:nk] + " " + t[i][nk + 1:]
    t[i - 1] = t[i - 1].ljust(nk) + "4"
    ny = "\n".join(t).replace(NOT4, _rad(FEM_AR, "400 000", "250 000"))
    _, res = _kor(tmp_path, ny)
    s13 = _s13(res)
    assert len(s13) == 2 and {k["mot"]["text"] for k in s13} == {"Summa långfristiga skulder"}, s13
    assert {k["status"] for k in s13} == {"stammer"}


def test_samma_delnot_pa_tva_rader_provas_mot_radernas_summa(tmp_path):
    """Hänvisar två rader till delnoten är helheten radernas summa: delen kan vara större än den ena raden."""
    t = HAN.splitlines()
    nk = next(r for r in t if r.startswith("Övriga skulder till kreditinstitut") and " 4 " in r).index(" 4 ") + 1
    i = max(n for n, r in enumerate(t) if r.startswith("Övriga skulder till kreditinstitut"))
    t[i] = t[i][:nk] + "4" + t[i][nk + 1:]  # den kortfristiga raden, 250 000 (250 000)
    ny = "\n".join(t).replace(NOT4, _rad(FEM_AR, "1 100 000", "250 000"))
    _, res = _kor(tmp_path, ny)
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"], res["kontroller"]
    s13 = _s13(res)
    arets = [k for k in s13 if k["kolumnnamn"] == "2026"]
    assert len(arets) == 1 and arets[0]["status"] == "stammer", s13
    assert "summan av" in arets[0]["text"]
    ny = "\n".join(t).replace(NOT4, _rad(FEM_AR, "1 300 000", "250 000"))
    _, res = _kor(tmp_path, ny)
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert [(k["kontroll"], k["differens"]) for k in fel] == [("S13", 50_000)], fel


def test_specifikation_med_varav_rad_provas_inte(tmp_path):
    """En not som specificerar posten och har en varav-rad är ingen delnot: varav-raden kan höra till raden ovanför
    (taxeringsvärdet "varav mark" kan vara större än posten), och S4 jämför summan som förut."""
    ny = (_rad("Skulder till kreditinstitut", "1 000 000", "1 250 000") + "\n"
          + _rad("varav förfaller senare än fem år efter balansdagen", "400 000", "250 000") + "\n"
          + _rad("Summa", "1 000 000", "1 250 000"))
    _, res = _kor(tmp_path, _byt(HAN, NOT4, ny))
    assert _s13(res) == []


def test_stallda_sakerheter_som_raden_ocksa_hanvisar_till_provas_inte(tmp_path):
    """Verkligt mönster (issue #92, regressionskörningen): "Byggnader och mark  4, 5" där not 5 är Ställda
    säkerheter med "Fastighetsinteckning" och "(varav fastighetsinteckning till förmån för koncernföretag)".
    Inteckningen är mycket större än posten, och varav-raden är en del av inteckningen, inte av posten."""
    t = _med_not(RANTEKOSTNADER, [("Fastighetsinteckning", "910 000", "910 000"),
                                  ("(varav fastighetsinteckning till förmån för koncernföretag)", "(910 000)",
                                   "(910 000)"), ("", "910 000", "910 000")], rubrik="Ställda säkerheter")
    _, res = _kor(tmp_path, t)
    assert _s13(res, "7") == []
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_not_med_andra_rader_an_delar_provas_inte(tmp_path):
    """Samma mönster utan rubriken: noten har en rad som inte är en del av posten, och är ingen delnot."""
    t = _med_not(RANTEKOSTNADER, [("Fastighetsinteckning", "910 000", "910 000"),
                                  ("varav till förmån för koncernföretag", "910 000", "910 000")],
                 rubrik="Övrigt")
    _, res = _kor(tmp_path, t)
    assert _s13(res, "7") == []


def test_delnot_om_sakerheter_provas_aldrig(tmp_path):
    t = _med_not(RANTEKOSTNADER, [("varav till förmån för koncernföretag", "910 000", "910 000")],
                 rubrik="Ställda säkerheter")
    _, res = _kor(tmp_path, t)
    assert _s13(res, "7") == []


def test_forfallotrappa_provar_inte_summan_mot_posten(tmp_path):
    """Leasingåtaganden delade efter förfallotid: varje del är mindre än årskostnaden, men Summa gäller flera år och
    kan vara större än posten. Summaraden prövas inte, delarna prövas som förut."""
    t = _med_not(RANTEKOSTNADER, [("Förfaller inom ett år", "40 000", "40 000"),
                                  ("Förfaller senare än ett år men inom fem år", "50 000", "50 000"),
                                  ("Förfaller senare än fem år", "30 000", "30 000"),
                                  ("Summa", "120 000", "120 000")], rubrik="Avtal")
    _, res = _kor(tmp_path, t)
    assert not [k for k in _s13(res, "7") if k["status"] == "avviker"]
    assert not [k for k in _s13(res, "7") if k["text"].startswith("Not 7: Summa")]


def test_leasingnot_provas_inte(tmp_path):
    t = _med_not(RANTEKOSTNADER, [("Förfaller inom ett år", "400 000", "400 000")], rubrik="Leasingavtal")
    _, res = _kor(tmp_path, t)
    assert _s13(res, "7") == []


def test_koncernbidrag_ar_ingen_del(tmp_path):
    """Verkligt mönster: "Bokslutsdispositioner  10" med noten "Erhållet koncernbidrag" och Summa. Posten är ett
    nettobelopp (koncernbidrag och periodiseringsfonder), och koncernbidraget kan vara större än det."""
    t = _med_not(RANTEKOSTNADER, [("Erhållet koncernbidrag", "120 000", "6 500"), ("Summa", "120 000", "6 500")],
                 rubrik="Bokslutsdispositioner")
    _, res = _kor(tmp_path, t)
    assert _s13(res, "7") == []


def test_rubrik_med_not_som_har_andra_rader_provas_inte(tmp_path):
    """Verkligt mönster: rubrikerna "Kortfristiga fordringar  4" och "Kortfristiga skulder  4" hänvisar till en not
    om finansiella instrument. Noten har andra rader än delar, och dess koncernrad ska inte prövas mot gruppen."""
    t = HAN.splitlines()
    i = next(n for n, r in enumerate(t) if r.startswith("Övriga skulder till kreditinstitut") and " 4 " in r)
    nk = t[i].index(" 4 ") + 1
    t[i] = t[i][:nk] + " " + t[i][nk + 1:]
    t[i - 1] = t[i - 1].ljust(nk) + "4"
    ny = "\n".join(t).replace(NOT4, _rad("Hyresfordringar", "772", "700") + "\n"
                              + _rad("Fordringar hos koncernföretag", "1 121 913", "107 060"))
    _, res = _kor(tmp_path, ny)
    assert _s13(res, "4") == []
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


# ---------- kontrollerna och rapporten ----------

def test_s13_finns_bland_kontrollerna_och_har_ett_namn():
    assert "S13" in kontroller.KONTROLLER
    assert rapport.KONTROLLNAMN["S13"][0].isupper()


def test_bara_s13_kan_valjas(tmp_path):
    _, res = _kor(tmp_path, _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "7 616", "6 500")]), valda={"S13"})
    assert {k["kontroll"] for k in res["kontroller"]} == {"S13"}


@pytest.fixture
def arbetsbok(tmp_path):
    t = _med_not(RANTEKOSTNADER, [(KONCERNRANTA, "7 616", "6 500")])
    dok, res = _kor(tmp_path, t)
    return load_workbook(rapport.skriv(dok, res, tmp_path / "rapport.xlsx"))


def test_rapporten_sager_vad_som_provades_och_att_det_inte_ar_en_avprickning(arbetsbok):
    ws = arbetsbok["Årsredovisning"]
    rad = next(r for r in ws.iter_rows(min_row=4) if r[1].value == KONCERNRANTA)
    belopp = rad[rapport.FORSTA_BELOPPSKOLUMN - 1]
    assert (belopp.fill.fgColor.rgb or "")[-6:] == rapport.GRA
    kommentar = belopp.comment.text
    assert "inte större än" in kommentar and RANTEKOSTNADER in kommentar, kommentar
    assert "visar inte att beloppet är rätt" in kommentar
    assert "S13" not in kommentar
    kontrolltext = [c.value for c in rad if isinstance(c.value, str) and "inte större än" in c.value]
    assert kontrolltext and not kontrolltext[0].startswith("Stämmer"), kontrolltext


# Pilotfynd 2026-12-16: delnoten visar delen före ett avdrag, avdraget och en summarad. Posten i balansräkningen är
# redovisad efter avdraget, så summaraden prövas och delen före avdraget prövas inte.
AVDRAG = "Förutbetalda låneomkostnader"


def _not4_med_avdrag(fore, avdrag, summa):
    return "\n".join([_rad(FEM_AR, *fore), _rad(AVDRAG, *avdrag), _rad("", *summa)])


def _s13_not4(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S13" and k["text"].startswith("Not 4")]


def test_delnot_med_avdrag_provar_summaraden(tmp_path):
    t = _byt(HAN, NOT4, _not4_med_avdrag(("500 000", "600 000"), ("-5 000", "-6 000"), ("495 000", "594 000")))
    _, res = _kor(tmp_path, t)
    s13 = _s13_not4(res)
    assert [(k["angivet"], k["status"]) for k in s13] == [(495_000, "stammer"), (594_000, "stammer")], s13
    assert not [k for k in res["kontroller"] if k["status"] == "avviker" and "Not 4" in k["text"]]


def test_delen_fore_avdraget_far_vara_storre_an_posten(tmp_path):
    # 1 003 000 före avdrag är större än posten 1 000 000, men 998 000 efter avdrag är det inte.
    t = _byt(HAN, NOT4, _not4_med_avdrag(("1 003 000", "600 000"), ("-5 000", "-6 000"), ("998 000", "594 000")))
    _, res = _kor(tmp_path, t)
    assert {k["status"] for k in _s13_not4(res)} == {"stammer"}, _s13_not4(res)


def test_summaraden_efter_avdrag_storre_an_posten_avviker(tmp_path):
    t = _byt(HAN, NOT4, _not4_med_avdrag(("1 300 000", "600 000"), ("-5 000", "-6 000"), ("1 295 000", "594 000")))
    _, res = _kor(tmp_path, t)
    fel = [k for k in _s13_not4(res) if k["status"] == "avviker"]
    assert [(k["angivet"], k["differens"]) for k in fel] == [(1_295_000, 295_000)], fel
