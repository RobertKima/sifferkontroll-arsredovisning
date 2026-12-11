"""Mutationsspärren (verktyg/mutation.py): mäter om avprickade belopp ger larm när de ändras. Påhittade belopp."""
import importlib.util
from pathlib import Path

from sifferkontroll import kontroller

_spec = importlib.util.spec_from_file_location("mutation", Path(__file__).parent.parent / "verktyg" / "mutation.py")
mutation = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mutation)


def _dokument():
    def rad(nr, text, a, b, summa=None):
        return {"nr": nr, "sida": 1, "radnr": nr, "typ": "belopp", "text": text, "not": None, "summaord": summa,
                "celler": [{"kolumn": 0, "text": str(a), "varde": a, "osaker": False},
                           {"kolumn": 1, "text": str(b), "varde": b, "osaker": False}]}
    tabell = {"id": "t1", "rubrik": None, "not": None, "enhet": "kr", "notkolumn": False,
              "kolumner": [{"index": 0, "namn": "2026-12-31"}, {"index": 1, "namn": "2025-12-31"}],
              "rader": [rad(1, "Kundfordringar", 400, 300), rad(2, "Övriga fordringar", 100, 50),
                        rad(3, "Summa fordringar", 500, 350, "stark")]}
    return {"schema": "dokument/1", "kalla": "pahittad.pdf", "enhet": "kr", "avsnitt": [
        {"id": "a1", "typ": "balansrakning", "rubrik": "Balansräkning", "sidor": [1], "kontrolleras": True,
         "tabeller": [tabell], "stycken": [], "text": []}]}


def test_andrade_belopp_i_en_summa_upptacks_och_dokumentet_aterstalls():
    dok = _dokument()
    ut = mutation.mat(dok, None, kontroller.kor)
    assert ut["avprickade"] == 6
    assert ut["ej_upptackta"] == {"100": 0, "3": 0} and ut["missar"] == []
    assert dok == _dokument()


def test_bedom():
    facit = {"avprickade": 6, "ej_upptackta": {"100": 1, "3": 2}}
    assert mutation.bedom(None, facit)[0] == "ny"
    assert mutation.bedom(facit, facit) == ("lika", "")
    assert mutation.bedom(facit, {"avprickade": 6, "ej_upptackta": {"100": 1, "3": 3}})[0] == "sämre"
    assert mutation.bedom(facit, {"avprickade": 6, "ej_upptackta": {"100": 0, "3": 2}})[0] == "bättre"
    assert mutation.bedom(facit, {"avprickade": 6, "ej_upptackta": {"100": 0, "3": 3}})[0] == "sämre"
