"""Noter som bara visar en del av posten (#2) och noten Skulder som avser flera poster (#5), återskapade på det
fiktiva testbolaget HAN-REN. Inga verkliga årsredovisningar används.

HAN-REN har Övriga skulder till kreditinstitut två gånger i balansräkningen: 1 000 000 (250 000 i fjol 1 250 000)
under Långfristiga skulder, med hänvisning till not 4, och 250 000 (250 000) under Kortfristiga skulder."""
import re

from conftest import text

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BREDD = 113  # högerkanten för årets kolumn i HAN-REN:s noter


def _byt(t, gammal, ny):
    assert gammal in t, gammal
    return t.replace(gammal, ny, 1)


def _rad(namn, i_ar, i_fjol=None):
    r = namn + " " * (BREDD - len(namn) - len(i_ar)) + i_ar
    return r + (" " * (24 - len(i_fjol)) + i_fjol if i_fjol else "")


def _kor(tmp_path, t, valda=None):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    return dok, kontroller.kor(dok, valda=valda)


def _s4(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4"]


def _celler(res, text):
    return [c for c in res["belopp"] if c["text"] == text]


# --- #2: en not vars beloppsrader alla är delar av posten, med egen Summa-rad ---

NOT4 = "Skulder som förfaller senare än fem år efter balansdagen" + " " * 57 + "0" + " " * 16 + "250 000"


def _not4(i_ar):
    """Not 4 med delen i år och en egen Summa-rad med samma belopp."""
    return _byt(HAN, NOT4, _rad("Skulder som förfaller senare än fem år efter balansdagen", i_ar, "250 000") + "\n"
                + _rad("Summa", i_ar, "250 000"))


def test_delnot_med_summarad_lika_med_posten_ger_inget_resultat(tmp_path):
    _, res = _kor(tmp_path, _not4("1 000 000"), valda={"S4"})
    s4 = [k for k in _s4(res) if "kreditinstitut" in k["text"]]
    assert s4 == [], s4  # inte grönt genom att Summa = posten, inte heller något annat
    # Med bara S4 är varken noten eller posten avprickad: delen kan inte stämmas av mot posten.
    graa = {c["status"] for c in _celler(res, "Summa") + _celler(res, "Skulder som förfaller senare än fem år efter "
                                                                         "balansdagen")}
    assert graa == {"ej_kontrollerad"}


def test_delnot_med_summarad_storre_an_posten_avviker(tmp_path):
    _, res = _kor(tmp_path, _not4("1 200 000"))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    # raden och notens Summa-rad, som båda är delar av posten (S13 sedan issue #92, förr S4 och bara raden)
    assert len(fel) == 2, fel
    assert {k["kontroll"] for k in fel} == {"S13"}
    assert all("är en del av Övriga skulder till kreditinstitut" in k["text"] for k in fel)
    assert all("större än hela posten" in k["orsak"] and k["differens"] == 200_000 for k in fel)


def test_delnot_med_summarad_mindre_an_posten_ger_inget_resultat(tmp_path):
    _, res = _kor(tmp_path, _not4("400 000"))
    assert not [k for k in _s4(res) if "kreditinstitut" in k["text"]]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_specifikation_med_varav_rad_jamfors_fortfarande_som_lika(tmp_path):
    # Noten specificerar posten och har en varav-rad: summaraden jämförs med posten som förut.
    ny = (_rad("Skulder till kreditinstitut", "1 000 000", "1 250 000") + "\n"
          + _rad("varav förfaller senare än fem år efter balansdagen", "0", "250 000") + "\n"
          + _rad("Summa", "1 000 000", "1 250 000"))
    _, res = _kor(tmp_path, _byt(HAN, NOT4, ny), valda={"S4"})
    s4 = [k for k in _s4(res) if k["text"].startswith("Not 4: Summa")]
    assert [k["status"] for k in s4] == ["stammer", "stammer"], s4
    ny = ny.replace("1 000 000", "1 100 000")
    _, res = _kor(tmp_path, _byt(HAN, NOT4, ny), valda={"S4"})
    assert [k["status"] for k in _s4(res) if k["text"].startswith("Not 4: Summa")] == ["avviker", "stammer"]


# --- #5: noten Skulder som avser flera poster ---

INLEDNING = "Bolagets banklån om totalt 1 250 000 kr redovisas under följande poster i balansräkningen."


def _not7(lang="1 000 000", kort="250 000", inledning=INLEDNING, summa=None, kolumner=True, rubriker=True):
    rader = ["Not 7 Skulder som avser flera poster"]
    if inledning:
        rader.append(inledning)
    if kolumner:
        rader.append(" " * (BREDD - 4) + "2026" + " " * 21 + "2025")
    if rubriker:
        rader.append("Långfristiga skulder")
    rader.append(_rad("Övriga skulder till kreditinstitut", lang, "1 250 000"))
    if rubriker:
        rader.append("Kortfristiga skulder")
    rader.append(_rad("Övriga skulder till kreditinstitut", kort, "250 000"))
    if summa:
        rader.append(_rad("Summa", summa, "1 500 000"))
    return _byt(HAN, "\n\nUnderskrifter", "\n\n" + "\n".join(rader) + "\n\n\nUnderskrifter")


def _not7_s4(res):
    return [k for k in _s4(res) if k["text"].startswith("Not 7")]


def test_flera_poster_lika_med_balansraderna_ar_inte_gront_av_det(tmp_path):
    _, res = _kor(tmp_path, _not7(inledning=None), valda={"S4"})
    assert _not7_s4(res) == []
    rader = [c for c in _celler(res, "Övriga skulder till kreditinstitut") if c["avsnittstyp"] == "noter"]
    assert len(rader) == 4 and {c["status"] for c in rader} == {"ej_kontrollerad"}


def test_flera_poster_mindre_an_balansraden_ger_inget_resultat(tmp_path):
    _, res = _kor(tmp_path, _not7(lang="600 000", kort="100 000", inledning=None))
    assert _not7_s4(res) == []
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_flera_poster_storre_an_balansraden_avviker(tmp_path):
    _, res = _kor(tmp_path, _not7(lang="1 200 000", inledning=None))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert len(fel) == 1, fel
    k = fel[0]
    assert k["kontroll"] == "S4" and k["text"].startswith("Not 7: Övriga skulder till kreditinstitut")
    assert k["differens"] == 200_000 and k["kolumnnamn"] == "2026"
    assert "större än" in k["orsak"] and "Långfristiga skulder" in k["orsak"]
    # paras med den långfristiga raden i balansräkningen, inte den kortfristiga med samma namn
    dok, _ = _kor(tmp_path, HAN)
    br = [t for a in dok["avsnitt"] if a["typ"] == "balansrakning" for t in a["tabeller"]]
    lang = next(r for t in br for r in t["rader"] if r.get("not") == "4")
    assert k["mot"]["rad"] == lang["nr"]


def test_flera_poster_kortfristig_del_storre_an_balansraden_avviker(tmp_path):
    _, res = _kor(tmp_path, _not7(kort="300 000", inledning=None))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert len(fel) == 1 and "Kortfristiga skulder" in fel[0]["orsak"] and fel[0]["differens"] == 50_000


def test_flera_poster_utan_rubriker_kan_inte_paras_sakert(tmp_path):
    # Samma namn två gånger i balansräkningen och ingen rubrik i noten: vilken rad avses?
    _, res = _kor(tmp_path, _not7(inledning=None, rubriker=False))
    s4 = _not7_s4(res)
    assert s4 and {k["status"] for k in s4} == {"kan_ej_kontrolleras"}
    assert all("vilken rad i balansräkningen" in k["orsak"] for k in s4)


def test_flera_poster_rad_med_gruppens_namn_jamfors_med_gruppens_summa(tmp_path):
    t = _not7(inledning=None, rubriker=False)
    t = _byt(t, _rad("Övriga skulder till kreditinstitut", "1 000 000", "1 250 000"),
             _rad("Långfristiga skulder", "1 100 000", "1 250 000"))
    _, res = _kor(tmp_path, t)
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert len(fel) == 1 and "Summa långfristiga skulder" in fel[0]["orsak"] and fel[0]["differens"] == 100_000


def test_flera_poster_summan_mot_texten_stammer(tmp_path):
    _, res = _kor(tmp_path, _not7(), valda={"S4"})
    s4 = _not7_s4(res)
    assert [k["status"] for k in s4] == ["stammer"], s4
    assert "mot beloppet i texten" in s4[0]["text"] and s4[0]["angivet"] == 1_250_000
    rader = [c for c in _celler(res, "Övriga skulder till kreditinstitut") if c["avsnittstyp"] == "noter"
             and c["kolumn"] == 0]
    # notens rader ingår i summan som stämmer mot textens belopp, men är inte prövade var för sig (issue #43)
    assert {c["status"] for c in rader} == {"bara_i_summa"}


def test_flera_poster_summan_skild_fran_texten_avviker(tmp_path):
    t = _not7(inledning=INLEDNING.replace("1 250 000", "1 350 000"))
    _, res = _kor(tmp_path, t)
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert len(fel) == 1, fel
    assert fel[0]["kontroll"] == "S4" and fel[0]["text"].startswith("Not 7")
    assert fel[0]["angivet"] == 1_350_000 and fel[0]["beraknat"] == 1_250_000 and fel[0]["differens"] == 100_000


def test_flera_poster_texten_far_avrunda(tmp_path):
    _, res = _kor(tmp_path, _not7(inledning=INLEDNING.replace("1 250 000 kr", "1,3 Mkr")))
    s4 = _not7_s4(res)
    assert [k["status"] for k in s4] == ["stammer"] and "avrundar" in s4[0]["anmarkning"]
    _, res = _kor(tmp_path, _not7(inledning=INLEDNING.replace("1 250 000 kr", "1,4 Mkr")))
    assert [k["status"] for k in _not7_s4(res)] == ["avviker"]


def test_flera_poster_fjolarets_belopp_inom_parentes(tmp_path):
    inl = INLEDNING.replace("1 250 000 kr", "1 250 000 kr (1 400 000 kr)")
    _, res = _kor(tmp_path, _not7(inledning=inl))
    assert [(k["kolumnnamn"], k["status"]) for k in _not7_s4(res)] == [("2026", "stammer"), ("2025", "avviker")]


def test_flera_poster_osaker_text_jamfors_inte(tmp_path):
    # Belopp i texten som inte kan läsas ut säkert kan inte kontrolleras och avviker aldrig (issue #71; före #71
    # gav de inget resultat alls).
    inl = "Bolagets banklån om 1 250 000 kr och leasingskulder om 90 000 kr redovisas under följande poster."
    _, res = _kor(tmp_path, _not7(inledning=inl))
    s4 = _not7_s4(res)
    assert [k["status"] for k in s4] == ["kan_ej_kontrolleras"] and "flera belopp" in s4[0]["orsak"]
    _, res = _kor(tmp_path, _not7(inledning="Banken har beviljat en kredit om 2 000 000 kr."))
    s4 = _not7_s4(res)
    assert [k["status"] for k in s4] == ["kan_ej_kontrolleras"] and "beviljat belopp" in s4[0]["orsak"]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_flera_poster_med_summarad_och_hanvisning_jamfors_inte_som_lika(tmp_path):
    # Raden i balansräkningen hänvisar till not 7, som har en Summa-rad (1 250 000) skild från raden (1 000 000).
    t = _not7(inledning=None, summa="1 250 000")
    t = re.sub(r"(Övriga skulder till kreditinstitut +)4( )", r"\g<1>7\g<2>", t, count=1)
    assert t.count(" 7            1 000 000") == 1
    _, res = _kor(tmp_path, t, valda={"S4"})
    assert not [k for k in _s4(res) if k["status"] != "kan_ej_kontrolleras" and "mot not 7" in k["text"]]
    assert not [k for k in _s4(res) if k["text"].startswith("Not 7: Summa")]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]
