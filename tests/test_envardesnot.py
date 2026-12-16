"""Envärdesnoter: en not med en enda rad och en summarad under (issue #89, #90), och S8-texten "beräknat" (issue #93).

Issue #89: en not som saknas i fjolårets årsredovisning ger ingen grön rad i jämförelsekolumnen, varken på en rad med
namn eller på en summarad. Kontrolltexten säger aldrig att något stämmer mot fjolårets årsredovisning när inget belopp
där har parats.

Issue #90: en summarad utan text (eller "Summa ...") direkt under notens enda rad prövas som summa av den raden (S5),
och har fjolårets not raden men inte summaraden prövas summaradens jämförelsetal mot fjolårets rad (S8). Summan av en
enda rad gör inte beloppen gröna av sig själv (issue #1): de blir bara i summa tills raden är prövad på annat sätt.

Issue #93 punkt 1: en S8-avvikelse säger "i fjolårets årsredovisning", inte "beräknat", om fjolårets belopp.

Återskapat på det fiktiva testbolaget HAN-REN med påhittade belopp; inga verkliga årsredovisningar."""
from test_s8_saknas_i_fjol import HAN, HAN_FJOL, MALL, NOT6, _byt, _kor, _rad

from sifferkontroll import rapport

RAD = "Företagsinteckningar"
RAD_AR = next(r for r in HAN.splitlines() if r.startswith(RAD))
RAD_FJOL = next(r for r in HAN_FJOL.splitlines() if r.startswith(RAD))
HUVUD = " " * 109 + "2026" + " " * 21 + "2025"


def _utan_text(rad, namn=RAD):
    """Samma belopp som raden, utan radnamn: en summarad som programmen skriver utan text."""
    return " " * len(namn) + rad[len(namn):]


def _med_summarad(t=HAN, summarad=None):
    return _byt(t, RAD_AR, RAD_AR + "\n" + (summarad or _utan_text(RAD_AR)))


def _celler(res, text, kolumn):
    return [c for c in res["belopp"] if c["text"] == text and c["kolumn"] == kolumn
            and (text or c["belopp"] in ("3 000 000", "3 000 100", "3 000 003", "500 000", "0"))]


def _summarad_s(res, kod, kolumn):
    """S5- eller S8-kontrollerna på summaraden utan text i not 5."""
    nr = _summarad_nr(res)
    return [k for k in res["kontroller"] if k["kontroll"] == kod and k.get("kolumn") == kolumn and k["rad"] == nr
            and k.get("tabell") == _not5(res)]


def _summarad_nr(res):
    return next(c["rad"] for c in res["belopp"] if c["text"] == "" and c["belopp"].startswith("3 000"))


def _not5(res):
    return next(c["tabell"] for c in res["belopp"] if c["text"] == "" and c["belopp"].startswith("3 000"))


# ---------- issue #90: S5 prövar summaraden mot notens enda rad ----------

def test_summarad_utan_text_provas_mot_raden_i_bada_kolumnerna(tmp_path):
    res = _kor(tmp_path, _med_summarad(), HAN_FJOL)
    for ki in (0, 1):
        s5 = _summarad_s(res, "S5", ki)
        assert [k["status"] for k in s5] == ["stammer"], s5
        assert len(s5[0]["rader"]) == 1


def test_arets_kolumn_blir_bara_i_summa_och_inte_gron(tmp_path):
    """Årets belopp prövas inte mot något annat: summan av en enda rad gör dem inte gröna (issue #1)."""
    res = _kor(tmp_path, _med_summarad(), HAN_FJOL)
    assert [c["status"] for c in _celler(res, RAD, 0)] == ["bara_i_summa"]
    assert [c["status"] for c in _celler(res, "", 0)] == ["bara_i_summa"]


def test_jamforelsekolumnen_blir_gron_pa_bade_rad_och_summarad(tmp_path):
    res = _kor(tmp_path, _med_summarad(), HAN_FJOL)
    assert [c["status"] for c in _celler(res, RAD, 1)] == ["stammer"]
    assert [c["status"] for c in _celler(res, "", 1)] == ["stammer"]


def test_s8_provar_summaraden_mot_fjolarets_rad(tmp_path):
    res = _kor(tmp_path, _med_summarad(), HAN_FJOL)
    s8 = _summarad_s(res, "S8", 1)
    assert [k["status"] for k in s8] == ["stammer"], s8
    assert s8[0]["fjolar"]["text"] == RAD and s8[0]["beraknat"] == 3_000_000
    assert "fjolårets not har ingen summarad" in s8[0]["anmarkning"]
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["status"] != "stammer"]


def test_s8_jamfor_som_forut_nar_fjolaret_ocksa_har_summaraden(tmp_path):
    fjol = _byt(HAN_FJOL, RAD_FJOL, RAD_FJOL + "\n" + _utan_text(RAD_FJOL))
    res = _kor(tmp_path, _med_summarad(), fjol)
    s8 = _summarad_s(res, "S8", 1)
    assert [k["status"] for k in s8] == ["stammer"], s8
    assert s8[0]["fjolar"]["text"] == "" and "summarad" not in (s8[0].get("anmarkning") or "")


def test_summarad_med_summa_namn_ger_s5(tmp_path):
    """"Summa ställda säkerheter" under notens enda rad prövas som en summarad utan text."""
    summa = "Summa ställda säkerheter" + RAD_AR[len("Summa ställda säkerheter"):]
    res = _kor(tmp_path, _med_summarad(summarad=summa), HAN_FJOL)
    s5 = [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["text"] == "Summa ställda säkerheter"]
    assert [k["status"] for k in s5] == ["stammer", "stammer"], s5


def test_summarad_som_avviker_fran_raden_ar_rod(tmp_path):
    for ny in ("3 000 100", "3 000 003"):  # spärren: +100 och +3 på summaraden ger larm
        res = _kor(tmp_path, _med_summarad(summarad=_utan_text(RAD_AR).replace("3 000 000", ny, 1)), HAN_FJOL)
        s5 = _summarad_s(res, "S5", 0)
        assert [k["status"] for k in s5] == ["avviker"], (ny, s5)
        assert [c["status"] for c in _celler(res, "", 0)] == ["avviker"]


def test_summarad_som_avviker_i_bada_kolumnerna_ar_rod(tmp_path):
    """Stämmer summaraden inte i någon kolumn kan den ändå inte vara något annat än notens enda rad (som issue #47)."""
    res = _kor(tmp_path, _med_summarad(summarad=_utan_text(RAD_AR).replace("3 000 000", "3 000 100")), HAN_FJOL)
    for ki in (0, 1):
        s5 = _summarad_s(res, "S5", ki)
        assert [k["status"] for k in s5] == ["avviker"], (ki, s5)
        assert "noten har en enda rad ovanför summan" in s5[0]["anmarkning"]


def test_rad_som_avviker_fran_summaraden_ger_larm(tmp_path):
    for ny in ("3 000 100", "3 000 003"):  # spärren: +100 och +3 på raden ger larm
        rad = RAD_AR.replace("3 000 000", ny, 1)
        t = _byt(HAN, RAD_AR, rad + "\n" + _utan_text(RAD_AR))
        res = _kor(tmp_path, t, HAN_FJOL)
        assert [k["status"] for k in _summarad_s(res, "S5", 0)] == ["avviker"], ny


def test_rad_som_inte_star_direkt_ovanfor_provas_inte(tmp_path):
    """En rad utan text som inte står direkt under notens enda rad (en rubrik emellan) är ingen summa av den."""
    t = _byt(HAN, RAD_AR, RAD_AR + "\nÖvriga säkerheter\n" + _utan_text(RAD_AR).replace("3 000 000", "  500 000", 1))
    res = _kor(tmp_path, t, HAN_FJOL)
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["status"] == "avviker"]


def test_rad_med_annat_namn_under_ar_ingen_summarad(tmp_path):
    """En ensam rad följd av en rad med eget namn: ingen summa, inget larm."""
    annan = "Fastighetsinteckningar" + RAD_AR[len("Fastighetsinteckningar"):].replace("3 000 000", "  500 000", 1)
    res = _kor(tmp_path, _med_summarad(summarad=annan), HAN_FJOL)
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["text"] in (RAD, "Fastighetsinteckningar")]


# ---------- issue #89: en not som saknas i fjolåret blir aldrig grön av S8 ----------

def _ny_not(namn, ar, fg):
    """En not 7 som inte finns i fjolårets årsredovisning: en rad och en summarad utan text."""
    return _byt(HAN, NOT6, NOT6 + "\nNot 7 Räntekostnader till koncernföretag\n" + HUVUD + "\n"
                + _rad(MALL, namn, ar, fg) + "\n" + _rad(MALL, "", ar, fg) + "\n")


def _ny_not_s8(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S8" and k.get("tabell") is not None
            and k["text"].startswith(("Not 7", "summarad utan text", "Räntekostnader som avser", "Beviljad"))]


def test_ny_not_med_noll_ger_ingen_gron_s8_pa_summaraden(tmp_path):
    """Pilotfallet med påhittade belopp: raden är en del av posten, och summaraden under har inget namn."""
    res = _kor(tmp_path, _ny_not("Räntekostnader som avser skulder till koncernföretag", "-40 000", "0"), HAN_FJOL)
    s8 = _ny_not_s8(res)
    assert [k["status"] for k in s8] == ["kan_ej_kontrolleras"], s8
    assert "noten finns inte i fjolårets årsredovisning" in s8[0]["orsak"]
    jmf = [c for c in res["belopp"] if c["tabell"] == s8[0]["tabell"] and c["kolumn"] == 1]
    assert len(jmf) == 2 and {c["status"] for c in jmf} == {"ej_kontrollerad"}, jmf
    assert jmf[0]["orsaker"][0] == jmf[1]["orsaker"][0]  # samma skäl på raden och på summaraden


def test_ny_not_med_noll_pa_namngiven_rad_blir_inte_heller_gron(tmp_path):
    res = _kor(tmp_path, _ny_not("Beviljad kredit", "500 000", "0"), HAN_FJOL)
    s8 = _ny_not_s8(res)
    assert [k["status"] for k in s8] == ["kan_ej_kontrolleras"], s8
    assert not [k for k in s8 if k["status"] == "stammer"]
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["status"] == "avviker"]


def test_kontrolltexten_sager_inte_att_noll_stammer_mot_fjolaret():
    """En S8-kontroll som stämmer utan att något belopp i fjolåret parats (raden finns inte där, 0) får inte en
    kontrolltext som säger att beloppet stämmer mot fjolårets årsredovisning (issue #89 punkt 3)."""
    k = {"kontroll": "S8", "text": "Omklassificeringar: jämförelsetal mot fjolårets not", "status": "stammer",
         "beraknat": 0, "differens": 0, "anmarkning": "raden finns inte i fjolårets årsredovisning; 0 stämmer med det",
         "tabell": "t1", "rad": 3, "kolumn": 1, "avsnittstyp": "noter", "angivet": 0}
    vad = rapport._vad(k, ("t1", 3, 1))
    assert "mot fjolårets årsredovisning" not in vad and "finns inte i fjolårets årsredovisning" in vad, vad


# ---------- issue #93 punkt 1: "i fjolårets årsredovisning" i stället för "beräknat" ----------

S8_AVVIKER = {"kontroll": "S8", "text": "Kundfordringar: jämförelsetal mot fjolårets balansräkning",
              "status": "avviker", "angivet": 1_100_000, "beraknat": 1_080_000, "differens": 20_000,
              "tabell": "t1", "rad": 3, "kolumn": 1, "avsnittstyp": "balansrakning",
              "fjolar": {"dokument": "fjolar", "text": "Kundfordringar", "sida": 4, "tabell": "t1", "rad": 3}}


def test_s8_beskrivningen_sager_fjolarets_arsredovisning():
    t = rapport._beskriv(S8_AVVIKER)
    assert "Står 1 100 000, i fjolårets årsredovisning 1 080 000, differens 20 000." in t, t
    assert "beräknat" not in t


def test_s8_kontrolltexten_sager_fjolarets_arsredovisning():
    b = {"status": "avviker", "tabell": "t1", "rad": 3, "kolumn": 1}
    t = rapport._kontrolltext(b, [S8_AVVIKER], ("t1", 3, 1))
    assert t.startswith("Avviker (mot fjolårets årsredovisning): står 1 100 000, i fjolårets årsredovisning "
                        "1 080 000, differens 20 000."), t
    assert "beräknat" not in t


def test_andra_kontroller_sager_fortfarande_beraknat():
    k = dict(S8_AVVIKER, kontroll="S1", text="Summa kortfristiga fordringar")
    k.pop("fjolar")
    assert "beräknat 1 080 000" in rapport._beskriv(k)


# ---------- granskningens fynd: rad utan text under en rad, summa längre ner; fjolårets not med fler rader ----------

def test_rad_utan_text_som_inte_ar_notens_sista_ar_en_post_som_forut(tmp_path):
    """En rad utan text med ett annat belopp, och en riktig Summa under: raden är en post vars namn gick förlorat och
    Summa stämmer mot båda raderna. Ingen S5 avviker."""
    rader = "\n".join([RAD_AR, _rad(RAD_AR, "", "500 000", "500 000"), _rad(RAD_AR, "Summa", "3 500 000", "3 500 000")])
    res = _kor(tmp_path, _byt(HAN, RAD_AR, rader), HAN_FJOL)
    s5 = [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["text"] in (RAD, "", "Summa", "summarad utan text")
          and k["avsnittstyp"] == "noter"]
    assert not [k for k in s5 if k["status"] == "avviker"], s5
    assert any(k["text"] == "Summa" and k["status"] == "stammer" for k in s5), s5


def test_fjolarets_not_med_summa_langre_ner_ger_ingen_gron_summarad(tmp_path):
    """Fjolårets not har två rader och summan 3 500 000 ett par rader ned. Årets summarad utan text (3 000 000) är då
    inte lika med fjolårets summa, och får inte bli grön mot fjolårets första rad."""
    fjol = _byt(HAN_FJOL, RAD_FJOL, "\n".join([RAD_FJOL, _rad(RAD_FJOL, "Fastighetsinteckningar", "500 000", "500 000"),
                                              _rad(RAD_FJOL, "Summa", "3 500 000", "3 500 000")]))
    res = _kor(tmp_path, _med_summarad(), fjol)
    s8 = _summarad_s(res, "S8", 1)
    assert not [k for k in s8 if k["status"] == "stammer"], s8
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and "ingen summarad" in (k.get("anmarkning") or "")]


# ---------- granskningens fynd: texten i flerårsöversikt och vid enhetsbyte ----------

def test_noll_i_aldre_ar_i_flerarsoversikt_sager_mot_samma_ar():
    k = {"kontroll": "S8", "text": "Soliditet: jämförelsetal mot fjolårets flerårsöversikt", "status": "stammer",
         "beraknat": 0, "differens": 0, "tabell": "t1", "rad": 3, "kolumn": 2, "avsnittstyp": "flerarsoversikt",
         "angivet": 0}
    assert rapport._vad(k, ("t1", 3, 2)) == "mot samma år i fjolårets flerårsöversikt"


def test_belopp_omraknat_till_arets_enhet_kallas_beraknat():
    k = dict(S8_AVVIKER, enhetsbyte=True)
    t = rapport._beskriv(k)
    assert "beräknat 1 080 000" in t and "i fjolårets årsredovisning 1 080 000" not in t.split("differens")[0], t


# ---------- granskningens fynd: en not som delas i flera tabeller ----------

def test_rad_utan_text_i_not_som_fortsatter_i_ny_tabell_ar_en_post(tmp_path):
    """Notens första tabell slutar med en rad utan text; en ny kolumnrubrik följer, och Summa står i nästa tabell.
    Raden är en post, så S5 avviker inte på den."""
    rader = "\n".join([RAD_AR, _rad(RAD_AR, "", "500 000", "500 000"), HUVUD,
                       _rad(RAD_AR, "Summa", "3 500 000", "3 500 000")])
    res = _kor(tmp_path, _byt(HAN, RAD_AR, rader), HAN_FJOL)
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["status"] == "avviker"
                and k["avsnittstyp"] == "noter"], [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_fjolarets_not_i_tva_tabeller_ger_ingen_gron_summarad(tmp_path):
    """Fjolårets första rad ligger i första tabellen, Summa i den andra. Årets summarad utan text får inte bli grön
    mot fjolårets första rad."""
    fjol = _byt(HAN_FJOL, RAD_FJOL, "\n".join([RAD_FJOL, HUVUD, _rad(RAD_FJOL, "Fastighetsinteckningar", "500 000", "500 000"),
                                              _rad(RAD_FJOL, "Summa", "3 500 000", "3 500 000")]))
    res = _kor(tmp_path, _med_summarad(), fjol)
    s8 = _summarad_s(res, "S8", 1)
    assert not [k for k in s8 if k["status"] == "stammer"], s8
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and "ingen summarad" in (k.get("anmarkning") or "")]


# ---------- granskningens fynd: en not med upprepad rubrik efter sidbrytning ----------

RUBRIK = "Not 5 Ställda säkerheter"


def test_fjolarets_not_med_upprepad_rubrik_ger_ingen_gron_summarad(tmp_path):
    """Fjolårets not 5 skrivs om efter sidbrytning (samma notnummer i en ny tabell) och har Summa där."""
    fjol = _byt(HAN_FJOL, RAD_FJOL, "\n".join([RAD_FJOL, "", RUBRIK, HUVUD,
                                              _rad(RAD_FJOL, "Summa", "3 000 000", "3 000 000")]))
    res = _kor(tmp_path, _med_summarad(), fjol)
    s8 = _summarad_s(res, "S8", 1)
    assert not [k for k in s8 if k["status"] == "stammer"], s8
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and "ingen summarad" in (k.get("anmarkning") or "")]


def test_rad_utan_text_i_not_med_upprepad_rubrik_ar_en_post(tmp_path):
    """Årets not 5 fortsätter under upprepad rubrik, och Summa står där. Raden utan text är en post."""
    rader = "\n".join([RAD_AR, _rad(RAD_AR, "", "500 000", "500 000"), "", RUBRIK, HUVUD,
                       _rad(RAD_AR, "Summa", "3 500 000", "3 500 000")])
    res = _kor(tmp_path, _byt(HAN, RAD_AR, rader), HAN_FJOL)
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S5" and k["status"] == "avviker"
                and k["avsnittstyp"] == "noter"], [k for k in res["kontroller"] if k["status"] == "avviker"]
