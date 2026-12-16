"""Raden "Årsredovisningen beslutades 2026-  -" i ett utkast är ingen beloppsrad (pilotfynd 2026-12-16).

I ett utkast är beslutsdatumet inte ifyllt, och strecket lästes som beloppet 0 på en rad i sista noten. Raden hör
till underskrifterna. Återskapat på det fiktiva testbolaget HAN-REN; inga verkliga årsredovisningar används."""
from test_delnoter import HAN, _byt, _kor


def _beslutsrader(dok):
    return [(a["typ"], r["text"]) for a in dok["avsnitt"] for t in a["tabeller"] for r in t["rader"]
            if "beslutades" in r["text"]]


def test_ofyllt_beslutsdatum_blir_ingen_beloppsrad(tmp_path):
    t = _byt(HAN, "\n\nUnderskrifter", "\n\nÅrsredovisningen beslutades 2027-       -\n\nUnderskrifter")
    dok, res = _kor(tmp_path, t)
    utan, res0 = _kor(tmp_path, HAN)
    assert _beslutsrader(dok) == []
    assert res["sammanfattning"] == res0["sammanfattning"]


def test_ifyllt_beslutsdatum_andrar_inget(tmp_path):
    t = _byt(HAN, "\n\nUnderskrifter", "\n\nÅrsredovisningen beslutades 2027-03-19\n\nUnderskrifter")
    dok, res = _kor(tmp_path, t)
    _, res0 = _kor(tmp_path, HAN)
    assert _beslutsrader(dok) == [] and res["sammanfattning"] == res0["sammanfattning"]
