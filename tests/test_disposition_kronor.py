"""Resultatdispositionen står i kronor i en årsredovisning i tusental (issue #51, Lisa: "Det står Kronor i pdf:en.
Claude skriver in Tkr??"). Återskapat på det fiktiva testbolaget HAN-REN; inga verkliga årsredovisningar används.

Kronor anges på de sätt som förekommer: "(kr):" i meningen ovanför, ordet Kronor eller kr ensamt ovanför
beloppskolumnen, "Belopp i kr", "(kronor)" i delens rubrik, "i kronor" i löptexten, och ingen enhet alls. I varje fall
ska dispositionens enhet bli kr, raderna jämföras rätt med balansräkningen i tkr, och rapporten aldrig skriva tkr för
dispositionen. Före rättningen visade fliken Årsredovisning "Belopp i tkr" som kolumnrubrik när enheten inte stod vid
tabellen (dokumentets tkr), och "Resultatdisposition (kronor)" kändes inte igen som resultatdispositionen."""
import re

import pytest
from openpyxl import load_workbook
from test_disposition_enhet import HAN, I_KR, _avviker, _byt, _kor, _s7_mot_br, _till_tkr

from sifferkontroll import rapport

BAS = _till_tkr(HAN)
UTAN = "Styrelsen föreslår att till förfogande stående vinstmedel:"
FALL = {
    "kr i meningen": BAS,
    "ingen enhet": _byt(BAS, I_KR, UTAN),
    "Kronor ensam ovanför kolumnen": _byt(BAS, I_KR, UTAN + "\n" + " " * 122 + "Kronor"),
    "kr ensam ovanför kolumnen": _byt(BAS, I_KR, UTAN + "\n" + " " * 128 + "kr"),
    "Belopp i kr": _byt(BAS, I_KR, UTAN + "\nBelopp i kr"),
    "(kronor) i rubriken": _byt(_byt(BAS, "Resultatdisposition\n", "Resultatdisposition (kronor)\n"), I_KR, UTAN),
    "(kr) i rubriken": _byt(_byt(BAS, "Resultatdisposition\n", "Resultatdisposition (kr)\n"), I_KR, UTAN),
    "i kronor i löptexten": _byt(BAS, I_KR, "Till årsstämmans förfogande står följande vinstmedel i kronor:"),
}


def _disposition(dok):
    (t,) = [t for a in dok["avsnitt"] if a["typ"] == "resultatdisposition" for t in a["tabeller"]]
    return t


def _rapportens_disposition(dok, res, sokvag):
    """(kolumnrubrikerna, kommentarerna) för dispositionen i fliken Årsredovisning."""
    ws = load_workbook(rapport.skriv(dok, res, sokvag))["Årsredovisning"]
    rader = list(ws.iter_rows())
    start = next(i for i, r in enumerate(rader) if str(r[1].value or "").startswith("Resultatdisposition"))
    huvud = [c.value for c in rader[start + 1] if c.value is not None]
    kommentarer = []
    for r in rader[start + 2:]:
        if r[1].value is None and r[3].value is None:
            break
        kommentarer += [c.comment.text for c in r if c.comment]
    return huvud, kommentarer


@pytest.mark.parametrize("fall", sorted(FALL))
def test_disposition_i_kronor_jamfors_ratt(fall, tmp_path):
    dok, res = _kor(tmp_path, FALL[fall])
    assert dok["enhet"] == "tkr"
    _disposition(dok)  # delen känns igen som resultatdispositionen
    assert _avviker(res) == []
    s7 = _s7_mot_br(res)
    assert len(s7) == 2 and {k["status"] for k in s7.values()} == {"stammer"}, s7
    bal = s7["Balanserat resultat mot balansräkningen"]
    assert (bal["angivet"], bal["beraknat"], bal["enhetsbyte"]) == (5_265_474, 5_265_000, "kr mot tkr")
    t = _disposition(dok)
    assert res["enheter"].get(t["id"], {"enhet": t["enhet"]})["enhet"] == "kr"


@pytest.mark.parametrize("fall", sorted(FALL))
def test_rapporten_skriver_inte_tkr_for_dispositionen(fall, tmp_path):
    dok, res = _kor(tmp_path, FALL[fall])
    huvud, kommentarer = _rapportens_disposition(dok, res, tmp_path / "r.xlsx")
    assert "Belopp i kr" in huvud, huvud
    assert not any(re.search(r"(?i)\btkr\b", str(h)) for h in huvud), huvud
    # Kommentarerna nämner tkr bara om balansräkningen: "5 265 tkr = 5 265 000 kr" och "(kr mot tkr)".
    for k in kommentarer:
        for m in re.finditer(r"(?i)\btkr\b", k):
            fore = k[max(0, m.start() - 12):m.start()]
            assert re.search(r"\d \s*$|kr mot $", fore), (fall, k)


def test_enhetens_kalla_i_kontroller_1(tmp_path):
    dok, res = _kor(tmp_path, FALL["ingen enhet"])
    e = res["enheter"][_disposition(dok)["id"]]
    assert e["enhet"] == "kr" and "raderna stämmer med balansräkningen" in e["kalla"], e
    dok, res = _kor(tmp_path, FALL["kr i meningen"])
    assert res["enheter"][_disposition(dok)["id"]] == {"enhet": "kr", "kalla": "dispositionens text"}
