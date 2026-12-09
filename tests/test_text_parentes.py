"""Belopp inom parentes i löptext: jämförelseårets belopp, inte ett minustecken (issue #49 och #53). Återskapat på
de fiktiva testbolagen HAN-REN och KON-REN; inga verkliga årsredovisningar, bolag eller belopp används.

#49: meningen ovanför noten Skulder som avser flera poster har två belopp, årets och jämförelseårets inom parentes
("Företagets skulder till kreditinstitut om 1 250 000 kronor (1 500 000 kronor) redovisas under följande poster i
balansräkningen"). Meningen kan stå marginaljusterad, och då sätter pdf-läsaren två eller fler mellanslag mellan
orden. Raden blev då en tabellrad i noten, med beloppen som kolumner och "(1 500)" som -1 500, och summan prövades
aldrig mot texten.

#53: samma sak i förvaltningsberättelsen ("Nettoomsättningen  ökade  till  14 212  tkr  (13 486)"). En parentes i en
tabellcell betyder fortfarande minus; det är ägarens beslut och prövas inte om här."""
import re

import test_delnoter as d
from conftest import text
from test_disposition_enhet import _kor
from test_enhet_noter_flerar import _noter_i_kr

from sifferkontroll.belopp import tolka_falt
from sifferkontroll.konvertering.rader import tolka_rad

TRE = [  # formuleringarna från piloten, med påhittade belopp
    "Företagets banklån om 1 250 000 kronor (1 500 000 kronor) redovisas under följande poster i balansräkningen.",
    "Företagets skulder till kreditinstitut om 1 250 000 kronor (1 500 000 kronor) redovisas under följande poster i "
    "balansräkningen.",
    "Koncernens skulder till kreditinstitut om 1 250 000 kronor (1 500 000 kronor) redovisas under följande poster i "
    "balansräkningen.",
]


def _justerad(mening, mellan="  "):
    """Meningen som pdf-läsaren skriver en marginaljusterad rad: flera mellanslag mellan orden men inte inuti
    beloppen."""
    ord_ = re.findall(r"\(?\d{1,3}(?: \d{3})+\)?|\S+", mening)
    return mellan.join(ord_)


def _mot_texten(res):
    return [(k["kolumnnamn"], k["status"], k.get("angivet")) for k in res["kontroller"]
            if k["kontroll"] == "S4" and "beloppet i texten" in k["text"]]


def _not7_rader(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith("Not 7: ")
            and "beloppet i texten" not in k["text"]]


# --- #49: två belopp i meningen ---

def test_tre_formuleringar_provas_bada_aren(tmp_path):
    for mening in TRE:
        _, res = _kor(tmp_path, d._not7(inledning=mening))
        assert _mot_texten(res) == [("2026", "stammer", 1_250_000), ("2025", "stammer", 1_500_000)], mening


def test_fel_i_jamforelsearet_larmar(tmp_path):
    _, res = _kor(tmp_path, d._not7(inledning=TRE[1].replace("1 500 000", "1 400 000")))
    assert _mot_texten(res) == [("2026", "stammer", 1_250_000), ("2025", "avviker", 1_400_000)]


def test_tkr_och_mkr_med_och_utan_enhet_i_parentesen(tmp_path):
    for belopp in ("1 250 tkr (1 500)", "1 250 tkr (1 500 tkr)", "1,3 Mkr (1,5 Mkr)", "1,3 Mkr (1,5)"):
        mening = TRE[1].replace("1 250 000 kronor (1 500 000 kronor)", belopp)
        _, res = _kor(tmp_path, d._not7(inledning=mening))
        assert [s for _, s, _ in _mot_texten(res)] == ["stammer", "stammer"], (belopp, _mot_texten(res))


def test_marginaljusterad_mening_ar_text_och_provas(tmp_path):
    for mening in TRE:
        for mellan in ("  ", "   "):
            _, res = _kor(tmp_path, d._not7(inledning=_justerad(mening, mellan)))
            assert _mot_texten(res) == [("2026", "stammer", 1_250_000), ("2025", "stammer", 1_500_000)], mening
            assert not [k for k in _not7_rader(res) if "kronor" in k["text"] or "Företagets" in k["text"]
                        or "Koncernens" in k["text"]]
            assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_marginaljusterad_mening_utan_enhet_i_parentesen_blir_inte_minus(tmp_path):
    mening = _justerad(TRE[1].replace("1 250 000 kronor (1 500 000 kronor)", "1 250 tkr (1 500)"))
    assert "  (1 500)  " in mening
    _, res = _kor(tmp_path, d._not7(inledning=mening))
    assert [s for _, s, _ in _mot_texten(res)] == ["stammer", "stammer"]
    assert not [c for c in res["belopp"] if c["belopp"] in (-1500, 1500)]


def test_mening_bruten_over_tva_justerade_rader(tmp_path):
    rad1 = _justerad("Företagets skulder till kreditinstitut om 1 250 000 kronor (1 500 000 kronor)")
    rad2 = "redovisas under följande poster i balansräkningen."
    _, res = _kor(tmp_path, d._not7(inledning=rad1 + "\n" + rad2))
    assert [s for _, s, _ in _mot_texten(res)] == ["stammer", "stammer"]


def test_ett_belopp_fungerar_som_forut(tmp_path):
    _, res = _kor(tmp_path, d._not7())
    assert _mot_texten(res) == [("2026", "stammer", 1_250_000)]
    _, res = _kor(tmp_path, d._not7(inledning=_justerad(d.INLEDNING)))
    assert _mot_texten(res) == [("2026", "stammer", 1_250_000)]


# --- #49: enheten i meningen när notens enhet inte går att fastställa ---

def _not7_utan_harledning(lang, kort, mening, lang_fg="1 150 000", kort_fg="200 000"):
    """Årsredovisningen i tkr, noten i kr utan egen enhet, och ingen av notens rader lika med sin balansrad i något
    av åren: notens enhet går inte att härleda."""
    t = d._not7(lang=lang, kort=kort, inledning=mening)
    t = d._byt(t, d._rad("Övriga skulder till kreditinstitut", lang, "1 250 000"),
               d._rad("Övriga skulder till kreditinstitut", lang, lang_fg))
    t = d._byt(t, d._rad("Övriga skulder till kreditinstitut", kort, "250 000"),
               d._rad("Övriga skulder till kreditinstitut", kort, kort_fg))
    return _noter_i_kr(t)


def test_summan_skild_fran_texten_i_varje_enhet_avviker(tmp_path):
    # 900 000 + 200 000 = 1 100 000 mot 1 250 000 kronor: fel vilken enhet noten än står i.
    mening = TRE[1].replace("1 500 000", "1 350 000")
    _, res = _kor(tmp_path, _not7_utan_harledning("900 000", "200 000", mening))
    text = {k["kolumnnamn"]: k for k in res["kontroller"] if k["kontroll"] == "S4" and "beloppet i texten" in k["text"]}
    assert text["2026"]["status"] == "avviker", text["2026"]
    assert "i ingen enhet" in text["2026"]["orsak"]
    # 1 150 000 + 200 000 = 1 350 000 stämmer med texten om noten står i kr, men det vet vi inte: grått, med skäl.
    assert text["2025"]["status"] == "kan_ej_kontrolleras", text["2025"]
    assert "enheten i not 7 går inte att fastställa" in text["2025"]["orsak"]
    assert "läst i kr" in text["2025"]["orsak"] and "meningens belopp" in text["2025"]["orsak"]


def test_enheten_i_meningen_bestammer_inte_tabellens(tmp_path):
    # Texten i tkr, noten i kr: summan 1 100 000 kr = 1 100 tkr stämmer bara om noten läses i kr. Meningens tkr
    # gäller meningens belopp och gör inte noten till tkr (då vore summan 1 100 000 tkr).
    mening = TRE[1].replace("1 250 000 kronor (1 500 000 kronor)", "1 100 tkr (1 350 tkr)")
    _, res = _kor(tmp_path, _not7_utan_harledning("900 000", "200 000", mening))
    assert [s for _, s, _ in _mot_texten(res)] == ["kan_ej_kontrolleras", "kan_ej_kontrolleras"]
    assert not [k for k in res["kontroller"] if k["status"] == "avviker" and "beloppet i texten" in k["text"]]


# --- #53: parentes i löptext i förvaltningsberättelsen ---

KON = text("KON-REN", "arsredovisning_2026.txt")
NETTO = ("Nettoomsättningen ökade till 14 212 tkr (13 486 tkr) till följd av två nya ramavtal med offentliga "
         "beställare.")


def _s9(res):
    return [(k["kolumnnamn"], k["status"], k["angivet"]) for k in res["kontroller"] if k["kontroll"] == "S9"]


def test_s9_marginaljusterad_rad_med_jamforelsear_inom_parentes(tmp_path):
    for ny in (_justerad(NETTO), _justerad(NETTO.replace("(13 486 tkr)", "(13 486)"))):
        _, res = _kor(tmp_path, d._byt(KON, NETTO, ny))
        assert _s9(res) == [("i år, tkr", "stammer", 14212), ("fjolåret, tkr", "stammer", 13486)], ny


# --- #53: en parentes i en tabellcell betyder fortfarande minus (ägarens beslut) ---

def test_parentes_i_tabellcell_ar_fortfarande_minus():
    assert tolka_falt("(1 234)")["varde"] == -1234
    rad = tolka_rad(1, 1, "Valutakursdifferenser" + " " * 30 + "(1 234)" + " " * 10 + "2 000")
    assert [(f.typ, f.varde) for f in rad.falt] == [("text", None), ("belopp", -1234), ("belopp", 2000)]


def test_tabellrad_med_belopp_och_enhet_ar_fortfarande_en_tabellrad():
    # En rad med kort etikett och enhet efter beloppet ska inte bli löptext.
    rad = tolka_rad(1, 1, "Lån" + " " * 30 + "1 000" + "  " + "tkr")
    assert [f.typ for f in rad.falt][:2] == ["text", "belopp"]
