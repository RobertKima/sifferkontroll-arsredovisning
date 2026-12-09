"""En not vars notnummer står på två balansrader med samma namn (issue #24), återskapat på det fiktiva testbolaget
HAN-REN. Inga verkliga årsredovisningar används.

HAN-REN har Övriga skulder till kreditinstitut två gånger i balansräkningen: 1 000 000 (1 250 000) under
Långfristiga skulder och 250 000 (250 000) under Kortfristiga skulder. Här heter båda raderna Skulder till
kreditinstitut, båda hänvisar till not 4, och noten summerar båda: 1 250 000 (1 500 000)."""
from conftest import text

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BREDD = 113  # högerkanten för årets kolumn i HAN-REN:s noter

LANG = ("Övriga skulder till kreditinstitut                                                     4            1 000 000"
        "               1 250 000")
KORT = ("Övriga skulder till kreditinstitut                                                                    250 000"
        "                 250 000")
NOT4 = ("Not 4 Övriga skulder till kreditinstitut\n"
        "                                                                                                             2026"
        "                     2025\n"
        "Skulder som förfaller senare än fem år efter balansdagen                                                         0"
        "                250 000\n")


def _byt(t, gammal, ny):
    assert gammal in t, gammal
    return t.replace(gammal, ny, 1)


def _rad(namn, i_ar, i_fjol):
    r = namn + " " * (BREDD - len(namn) - len(i_ar)) + i_ar
    return r + " " * (25 - len(i_fjol)) + i_fjol


def _bolag(not_ar="1 250 000", not_fjol="1 500 000", kort_fjol="250 000", lang_namn="Skulder till kreditinstitut",
           kort_not="4"):
    """HAN-REN med samma postnamn under lång- och kortfristiga skulder, båda med hänvisning till not 4."""
    t = _byt(HAN, LANG, LANG.replace("Övriga skulder till kreditinstitut", lang_namn.ljust(34)))
    kort = KORT.replace("Övriga skulder till kreditinstitut", "Skulder till kreditinstitut".ljust(34))
    kort = kort[:87] + kort_not + kort[88:]
    assert kort[87] == LANG[87] == "4"
    if kort_fjol != "250 000":
        kort = kort[:len(kort) - 7] + kort_fjol.rjust(7)
    t = _byt(t, KORT, kort)
    return _byt(t, NOT4, "Not 4 Skulder till kreditinstitut\n" + NOT4.splitlines(keepends=True)[1]
                + _rad("Banklån", not_ar, not_fjol) + "\n"
                + _rad("Summa skulder till kreditinstitut", not_ar, not_fjol) + "\n")


def _kor(tmp_path, t, valda=None):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    return dok, kontroller.kor(dok, valda=valda)


def _s4_not4(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4" and "kreditinstitut" in k["text"]]


def _avviker(res):
    return [(k["kontroll"], k["text"], k.get("angivet"), k.get("beraknat")) for k in res["kontroller"]
            if k["status"] == "avviker"]


def test_not_som_summerar_bada_raderna_ger_inga_avvikelser(tmp_path):
    _, res = _kor(tmp_path, _bolag())
    assert _avviker(res) == []
    s4 = _s4_not4(res)
    assert [k["status"] for k in s4] == ["stammer", "stammer"], s4  # en per år, inte en per rad
    for k in s4:
        assert "Långfristiga skulder" in k["anmarkning"] and "Kortfristiga skulder" in k["anmarkning"], k
        assert k["beraknat"] == k["angivet"]
    # notens summarad blir grön; balansraderna ingår i summan som stämmer mot noten men är inte prövade var för sig
    # (issue #43)
    celler = [c for c in res["belopp"] if c["text"] == "Summa skulder till kreditinstitut"]
    assert celler and all(c["status"] == "stammer" for c in celler), celler
    celler = [c for c in res["belopp"] if c["text"] == "Skulder till kreditinstitut"]
    assert celler and all(c["status"] == "bara_i_summa" for c in celler), celler


def test_rapporten_namnger_raderna_som_raknades_ihop(tmp_path):
    from sifferkontroll.rapport import _beskriv

    _, res = _kor(tmp_path, _bolag(), valda={"S4"})
    s = _beskriv(_s4_not4(res)[0])
    assert "Skulder till kreditinstitut (Långfristiga skulder, sida 5)" in s, s
    assert "Skulder till kreditinstitut (Kortfristiga skulder, sida 5)" in s, s


def test_kortfristig_rad_med_streck_i_fjol_raknas_som_noll(tmp_path):
    # Fjolårets 250 000 flyttas från den kortfristiga raden till Övriga skulder, så att summorna står kvar.
    ovriga = next(r for r in HAN.splitlines() if r.startswith("Övriga skulder  "))
    t = _byt(_bolag(not_fjol="1 250 000", kort_fjol="-"), ovriga, ovriga.replace("678 000", "928 000"))
    _, res = _kor(tmp_path, t)
    assert _avviker(res) == []
    assert [k["status"] for k in _s4_not4(res)] == ["stammer", "stammer"]


def test_not_storre_an_summan_avviker_en_gang(tmp_path):
    _, res = _kor(tmp_path, _bolag(not_ar="1 350 000"))
    fel = [k for k in _s4_not4(res) if k["status"] == "avviker"]
    assert len(fel) == 1, fel  # ett larm mot summan, inte ett per balansrad
    assert (fel[0]["angivet"], fel[0]["beraknat"], fel[0]["differens"]) == (1_350_000, 1_250_000, 100_000)
    # balansraderna pekas ut som delar av en avvikande kontroll, inte som fel i sig
    rader = [c for c in res["belopp"] if c["text"] == "Skulder till kreditinstitut" and c["kolumn"] == 0]
    assert rader and all(c["status"] == "ej_kontrollerad" and "som avviker" in c["orsak"] for c in rader), rader


def test_not_lika_med_en_rad_men_inte_summan_kan_inte_kontrolleras(tmp_path):
    _, res = _kor(tmp_path, _bolag(not_ar="1 000 000"))
    s4 = [k for k in _s4_not4(res) if k["kolumnnamn"] and "2026" in k["kolumnnamn"]]
    assert [k["status"] for k in s4] == ["kan_ej_kontrolleras"], s4
    assert "namnen räcker inte" in s4[0]["orsak"], s4[0]["orsak"]
    assert not [k for k in _s4_not4(res) if k["status"] == "avviker"]


def test_olika_namn_provas_rad_for_rad_som_forut(tmp_path):
    # Raderna heter olika: noten kan specificera den ena. Då prövas raderna var för sig, som tidigare.
    _, res = _kor(tmp_path, _bolag(not_ar="1 000 000", not_fjol="1 250 000",
                                   lang_namn="Banklån hos kreditinstitut"), valda={"S4"})
    s4 = [k for k in res["kontroller"] if k["kontroll"] == "S4"]
    assert ("stammer", "Not 4: Summa skulder till kreditinstitut mot Banklån hos kreditinstitut") in [
        (k["status"], k["text"]) for k in s4]


def test_olika_namn_och_not_lika_med_summan_stammer(tmp_path):
    _, res = _kor(tmp_path, _bolag(lang_namn="Banklån hos kreditinstitut"))
    assert _avviker(res) == []
    assert [k["status"] for k in _s4_not4(res)] == ["stammer", "stammer"]
