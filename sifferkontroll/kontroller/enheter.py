"""Tabellernas enhet som kontrollerna bestämmer den, för S8 och rapporten (issue #50, #51).

Resultatdispositionen, eget kapital-tabellen, flerårsöversikten och noterna kan stå i kronor utan egen enhetsrubrik i en
årsredovisning i tusental. Då har konverteringen gett tabellen dokumentets enhet (`enhet_kalla` "dokument"), och S3,
S4, S6 och S7 bestämmer den riktiga med `gemensamt.Enhet`. Här samlas deras svar, så att S8 och rapporten använder
samma enhet som kontrollerna i stället för den ärvda.
"""
from . import disposition, eget_kapital, flerar, noter

OBESTAMD = {"eget kapital-tabellen": "eget kapital-tabell", "flerårsöversikten": "flerårsöversikt",
            "dispositionen": "resultatdisposition"}


def tabellernas_enheter(dokument):
    """{tabellens id: gemensamt.Enhet} för de tabeller vars enhet S3, S4, S6 eller S7 bestämmer."""
    ut = {}
    for modul in (eget_kapital, flerar, noter, disposition):
        ut.update(modul.enheter(dokument))
    return ut


def obestamd(namn):
    """"eget kapital-tabell" för "eget kapital-tabellen", så att det går att skriva "fjolårets eget kapital-tabell"."""
    return OBESTAMD.get(namn, namn)


def varifran(best):
    """Varifrån enheten kom, i klartext, eller skälet till att den inte går att fastställa."""
    if best.enhet is None:
        return best.orsak().split(": ", 1)[-1]
    if getattr(best, "fran_ovriga", None):
        return f"hämtad från de övriga noterna ({best.ovriga[1]})"
    if best.harledd:
        return f"den enda enhet där raderna stämmer med {best.mot}"
    if best.kalla:
        return best.kalla
    return f"årsredovisningen anger {best.enhet}"


def for_rapporten(dokument):
    """{tabellens id: {"enhet", "kalla"}} för tabeller vars enhet inte står vid tabellen och som en kontroll
    bestämmer. enhet är None när den inte går att fastställa; kalla säger varifrån den kom eller varför inte."""
    return {tid: {"enhet": best.enhet, "kalla": varifran(best)}
            for tid, best in tabellernas_enheter(dokument).items() if not best.vid_tabellen}
