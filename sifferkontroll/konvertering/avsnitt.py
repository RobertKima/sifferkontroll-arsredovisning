"""Årsredovisningens delar som dokumentet självt rubricerar dem.

Rubrikerna avgör bara vilken del en rad tillhör. Ingen mall avgör vilka rader som ska finnas eller var de hör hemma.
"""
import re

from ..belopp import normalisera_namn

# Källa för rubrikerna och ort-och-datum-raden: granskningsstod-arsredovisning 0.5.34,
# skills/k2-granskning/scripts/las_arsredovisning.py (AVSNITT, NOT_RUBRIK, lopande_text, NOTER_SLUT).
AVSNITT = [
    ("forvaltningsberattelse", ("förvaltningsberättelse",)),
    ("flerarsoversikt", ("flerårsöversikt", "flerårsjämförelse", "femårsöversikt", "nyckeltal", "ekonomisk översikt")),
    ("eget_kapital", ("förändringar i eget kapital", "rapport över förändringar i eget kapital",
                      "förändring av eget kapital", "förändringar av eget kapital", "eget kapital förändringar")),
    ("resultatdisposition", ("resultatdisposition", "förslag till vinstdisposition", "förslag till resultatdisposition",
                             "vinstdisposition", "disposition av vinst", "disposition av resultat")),
    ("resultatrakning", ("resultaträkning",)),
    ("balansrakning", ("balansräkning",)),
    ("kassaflodesanalys", ("kassaflödesanalys",)),
    ("noter", ("noter", "tilläggsupplysningar", "noter till de finansiella rapporterna")),
    ("underskrifter", ("underskrifter", "styrelsens underskrifter")),
    ("revisionsberattelse", ("revisionsberättelse",)),
    ("innehall", ("innehåll", "innehållsförteckning")),
]
# Delar där sifferkontrollerna körs.
TABELLDELAR = {"flerarsoversikt", "eget_kapital", "resultatdisposition", "resultatrakning", "balansrakning",
               "kassaflodesanalys", "noter"}

# En enhet efter rubriken ("Resultatdisposition (kronor)", "Flerårsöversikt tkr", "Flerårsöversikt, belopp i tkr") hör
# inte till delens namn (issue #51, #52).
_ENHET_I_RUBRIK = r"(?:t|m)?kr|(?:hela |tusen |tusentals |miljoner )?kronor|[tkm]?sek"
_TILLAGG = re.compile(r"^(.*?)(?:\s*\((?:forts|fortsättning)\.?\)|\s+forts\.?|\s+per\s+\d{4}-\d\d-\d\d"
                      r"|\s+\d{4}-\d\d-\d\d\s*[–-]\s*\d{4}-\d\d-\d\d"
                      rf"|\s+\((?:belopp i )?(?:{_ENHET_I_RUBRIK})\)|,?\s+(?:belopp i )?(?:{_ENHET_I_RUBRIK}))?\s*$", re.I)
NOT_RUBRIK = re.compile(r"^not\s+(\d{1,3})(?![\d-])\s*[.:–-]?\s*(.*)$", re.I)
NOTER_SLUT = re.compile(r"^[A-ZÅÄÖ][\w-]*(?:\s+[A-ZÅÄÖ][\w-]*){0,2},?\s+den\s+"
                        r"(?:\d{1,2}\s+[a-zåäö]+\s+20\d\d|20\d\d-\d\d-\d\d)$")


def avsnittstyp(etikett: str):
    """Delens typ när etiketten är en rubrik för en del av årsredovisningen, annars None."""
    text = (etikett or "").strip()
    if not text or len(text) > 70:
        return None
    m = _TILLAGG.match(text)
    kort = normalisera_namn(m.group(1) if m else text)
    for typ, namn in AVSNITT:
        if kort in namn:
            return typ
    # Ett ord som pdf:ens textlager har delat ("Flerårs översikt", issue #52): samma bokstäver utan mellanslag.
    ihop = kort.replace(" ", "")
    for typ, namn in AVSNITT:
        if ihop in {n.replace(" ", "") for n in namn}:
            return typ
    return None


def notrubrik(etikett: str):
    """(notnummer, titel) när etiketten är en notrubrik ("Not 3 Inventarier"), annars None. En rad där "not 2."
    är början på löptext ("... beskrivs i / not 2. Bolaget har ...") räknas inte."""
    m = NOT_RUBRIK.match((etikett or "").strip())
    if not m:
        return None
    if m.group(0)[:3] == "not":
        return None
    titel = m.group(2).strip()
    if titel[:1].islower():
        return None
    if len(titel.split()) >= 4 and titel[-1:] in ".,;:":
        return None
    return m.group(1), titel


def ar_principnot(rubrik: str) -> bool:
    """Noten om redovisnings- och värderingsprinciper, känd på rubriken ("Redovisningsprinciper", "Redovisnings- och
    värderingsprinciper", "Tillämpade redovisningsprinciper"), inte på numret (issue #69)."""
    return "principer" in normalisera_namn(rubrik or "").replace(" ", "")


# Raden om när årsredovisningen beslutades, som står närmast före underskrifterna. I ett utkast är datumet inte
# ifyllt ("Årsredovisningen beslutades 2026-       -"), och strecket lästes som beloppet 0 på en rad i sista noten
# (pilotfynd 2026-12-16).
BESLUTSRAD = re.compile(r"^årsredovisningen(?: och koncernredovisningen)? (?:har )?"
                        r"(?:beslutades|beslutats|godkändes|godkänts|undertecknades|undertecknats|avgavs|avgivits)\b",
                        re.IGNORECASE)


def ar_beslutsrad(etikett: str) -> bool:
    return bool(BESLUTSRAD.match((etikett or "").strip()))


def ar_ort_och_datum(etikett: str) -> bool:
    return bool(NOTER_SLUT.match((etikett or "").strip()))
