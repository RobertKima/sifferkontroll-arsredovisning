"""Issue #71: noten Skulder som avser flera poster, beloppet i den inledande texten mot summan av uppdelningen.

Återskapat på det fiktiva testbolaget HAN-REN (se test_delnoter.py): banklånet 1 250 000 kr i år står som
1 000 000 under Långfristiga skulder och 250 000 under Kortfristiga skulder; i fjol 1 250 000 och 250 000.
Inga verkliga årsredovisningar används.

Totalbeloppet läses ut när meningen har ett enda belopp med enhet (och eventuellt fjolårets inom parentes) och
säger att det är det som fördelas ("följande poster", "totalt", "fördelas"). Allt annat med belopp i den
inledande texten kan inte kontrolleras och avviker aldrig."""
from test_delnoter import _byt, _kor, _not7, _not7_s4, _rad


def _mot_text(res):
    return [k for k in _not7_s4(res) if "mot beloppet i texten" in k["text"]]


def _avvikelser(res):
    return [k for k in res["kontroller"] if k["status"] == "avviker"]


# --- stämmer ---

def test_totalt_utan_foljande_stammer(tmp_path):
    inl = "Bolagets skulder till kreditinstitut uppgår till totalt 1 250 000 kr."
    _, res = _kor(tmp_path, _not7(inledning=inl), valda={"S4"})
    s4 = _mot_text(res)
    assert [(k["kolumnnamn"], k["status"]) for k in s4] == [("2026", "stammer")], s4
    assert s4[0]["angivet"] == 1_250_000 and "totalt 1 250 000 kr" in s4[0]["text"]


def test_fordelas_i_tkr_med_fjolaret_stammer_per_ar(tmp_path):
    inl = "Checkräkningskrediten om 1 250 tkr (1 500 tkr) fördelas på posterna i balansräkningen enligt nedan."
    _, res = _kor(tmp_path, _not7(inledning=inl), valda={"S4"})
    assert [(k["kolumnnamn"], k["status"]) for k in _mot_text(res)] == [("2026", "stammer"), ("2025", "stammer")]


def test_rader_mot_balansrakningen_provas_fortfarande(tmp_path):
    # Uppdelningens rader stäms av mot balansräkningens poster också när texten stämmer.
    inl = "Bolagets banklån om totalt 1 450 000 kr redovisas under följande poster i balansräkningen."
    _, res = _kor(tmp_path, _not7(lang="1 200 000", inledning=inl))
    fel = _avvikelser(res)
    assert len(fel) == 1 and fel[0]["text"].startswith("Not 7: Övriga skulder till kreditinstitut"), fel
    assert [k["status"] for k in _mot_text(res)] == ["stammer"]


# --- avviker ---

def test_totalt_skilt_fran_summan_avviker(tmp_path):
    inl = "Bolagets skulder till kreditinstitut uppgår till totalt 1 300 000 kr."
    _, res = _kor(tmp_path, _not7(inledning=inl))
    fel = _avvikelser(res)
    assert len(fel) == 1 and fel[0]["kontroll"] == "S4" and "mot beloppet i texten" in fel[0]["text"], fel
    assert fel[0]["angivet"] == 1_300_000 and fel[0]["beraknat"] == 1_250_000 and fel[0]["differens"] == 50_000


def test_fjolarets_belopp_skilt_avviker_bara_for_fjolaret(tmp_path):
    inl = "Banklånet om 1 250 tkr (1 400 tkr) fördelas enligt följande."
    _, res = _kor(tmp_path, _not7(inledning=inl))
    assert [(k["kolumnnamn"], k["status"]) for k in _mot_text(res)] == [("2026", "stammer"), ("2025", "avviker")]


# --- text utan belopp, och not utan inledande text ---

def test_text_utan_belopp_ger_ingen_jamforelse(tmp_path):
    inl = "Bolagets banklån redovisas under följande poster i balansräkningen."
    _, res = _kor(tmp_path, _not7(inledning=inl))
    assert _mot_text(res) == [] and _avvikelser(res) == []


def test_not_utan_inledande_text_ger_ingen_jamforelse(tmp_path):
    _, res = _kor(tmp_path, _not7(inledning=None, lang="1 200 000"))
    assert _mot_text(res) == []
    # raderna prövas ändå mot balansräkningen
    assert [k["text"].startswith("Not 7: Övriga skulder") for k in _avvikelser(res)] == [True]


# --- belopp som inte kan läsas ut säkert: kan ej kontrolleras, aldrig avvikelse ---

def _kan_ej(tmp_path, inl, skal):
    _, res = _kor(tmp_path, _not7(inledning=inl))
    s4 = _mot_text(res)
    assert [k["status"] for k in s4] == ["kan_ej_kontrolleras"], s4
    assert skal in s4[0]["orsak"] and "inledande text" in s4[0]["orsak"], s4[0]["orsak"]
    assert s4[0]["kolumnnamn"] == "2026" and len(s4[0]["rader"]) == 2
    assert _avvikelser(res) == []
    return s4[0]


def test_belopp_utan_enhet_kan_inte_kontrolleras(tmp_path):
    _kan_ej(tmp_path, "Bolagets banklån om 1 300 000 redovisas under följande poster.", "utan enhet")


def test_flera_belopp_kan_inte_kontrolleras(tmp_path):
    inl = "Av beviljad kredit om 2 000 000 kr har 1 300 000 kr utnyttjats, fördelat enligt följande."
    _kan_ej(tmp_path, inl, "flera belopp")


def test_kreditram_kan_inte_kontrolleras(tmp_path):
    _kan_ej(tmp_path, "Beviljad checkräkningskredit uppgår totalt till 3 000 000 kr.", "beviljat belopp")


def test_del_av_skulden_kan_inte_kontrolleras(tmp_path):
    _kan_ej(tmp_path, "Av banklånet förfaller totalt 300 000 kr inom ett år.", "en del av skulden")


def test_belopp_utan_ord_om_fordelning_kan_inte_kontrolleras(tmp_path):
    _kan_ej(tmp_path, "Bolaget har ett banklån om 1 300 000 kr.", "säger inte att beloppet")


def test_text_efter_tabellen_ar_ingen_inledning(tmp_path):
    # En mening efter uppdelningen (säkerheter) läses inte som notens totalbelopp.
    t = _not7(inledning=None)
    sista = _rad("Övriga skulder till kreditinstitut", "250 000", "250 000")
    t = _byt(t, sista, sista + "\nSom säkerhet har lämnats företagsinteckningar om totalt 2 000 000 kr.")
    _, res = _kor(tmp_path, t)
    assert _mot_text(res) == [] and _avvikelser(res) == []
