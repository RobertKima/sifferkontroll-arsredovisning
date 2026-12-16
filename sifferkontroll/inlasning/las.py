"""Läs in en årsredovisning till sidor med rader i layoutläge.

Varje rad behåller sina mellanrum, så att konverteringsmotorn kan se vilka belopp som står i samma kolumn.
Pdf:er läses med pdftext (lagar formulärsidor, felkodade å/ä/ö, vriden text, uppslag och tar bort
signeringsstämplar). Skannade sidor kan inte läsas här: de rapporteras, och inget belopp hittas på.

Inläsningen ändrar aldrig ett belopp. Den kopplar inte upp sig mot något system; den läser bara filen.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import pdftext, rensning

SIDMARKERING = re.compile(r"^=== SIDA (\d+) ===\s*$")
XLSX_MARGINAL = 4  # tecken mellan kolumnerna i ett Excel-utkast


class LasFel(ValueError):
    """Filen går inte att läsa (lösenord, trasig pdf, okänt format). kod är en kort maskinläsbar orsak."""

    def __init__(self, kod, text):
        super().__init__(text)
        self.kod = kod
        self.text = text


@dataclass
class Inlast:
    kalla: str
    format: str  # "pdf", "text" eller "excel"
    sidor: list  # [(sidnummer, [rad, ...])]
    lagningar: list = field(default_factory=list)  # vad som lagades i textlagret, en rad per sak
    skannade_sidor: list = field(default_factory=list)
    sidhuvuden: list = field(default_factory=list)  # texten i sidhuvudet som rensningen tog bort (bolagsnamnet)
    avbrott: dict = None  # satt när avläsningen avbröts efter underskrifterna (konvertering/underskrifter.py)
    # Sidor där tabellraderna står som en textsträng och kolumnerna inte gick att läsa ut säkert (issue #97)
    osakra_kolumnsidor: list = field(default_factory=list)


def _rader(text):
    return [r.rstrip() for r in (text or "").splitlines()]


def _utan_stamplar(sidor):
    """Samma borttagning av signeringsstämplar som för pdf:er, så att en textfil läses likadant."""
    stampel = pdftext.stamplar(["\n".join(r) for _, r in sidor])
    if not stampel:
        return sidor, []
    ut = [(nr, _rader(pdftext.utan_stamplar("\n".join(r), stampel))) for nr, r in sidor]
    return ut, ["signeringsstämpeln togs bort (" + "; ".join(s[:60] for s in sorted(stampel)) + ")"]


def _rensa(sidor, lag):
    """Dubbelskriven text, sidnummer och upprepade sidhuvuden och sidfötter bort (rensning.py)."""
    sidor, l1 = rensning.utan_dubbeltext(sidor)
    sidor, l2 = rensning.utan_sidnummer(sidor)
    sidor, l3, huvuden = rensning.utan_sidhuvud_och_texter(sidor)
    return sidor, lag + l1 + l2 + l3, huvuden


def las_text(path: Path) -> Inlast:
    sidor, nr, aktuell = [], 1, []
    for rad in path.read_text(encoding="utf-8").splitlines():
        m = SIDMARKERING.match(rad)
        if m:
            if aktuell or sidor:
                sidor.append((nr, aktuell))
            nr, aktuell = int(m.group(1)), []
            continue
        aktuell.append(rad.rstrip())
    sidor.append((nr, aktuell))
    sidor = [(n, r) for n, r in sidor if any(x.strip() for x in r)]
    sidor, lag = _utan_stamplar(sidor)
    sidor, lag, huvuden = _rensa(sidor, lag)
    return Inlast(str(path), "text", sidor, lag, sidhuvuden=huvuden)


def las_pdf(path: Path) -> Inlast:
    try:
        reader = pdftext.oppna(path)
    except pdftext.PdfFel as e:
        raise LasFel(e.kod, e.text) from e
    sidor = [(nr, _rader(pdftext.layouttext(s))) for nr, s in enumerate(reader.pages, start=1)]
    besk = pdftext.beskrivning(reader)
    skannade = []
    try:
        from . import sidklass
        k = sidklass.klassa(str(path), {nr: "\n".join(r) for nr, r in sidor}, getattr(reader, "tolkade", None))
        skannade = list(k.get("bildsidor", []))
    except Exception:  # klassningen är en varning, inte ett krav för att läsa textsidorna
        skannade = []
    sidor, lag, huvuden = _rensa(sidor, [besk] if besk else [])
    return Inlast(str(path), "pdf", sidor, lag, skannade, huvuden,
                  osakra_kolumnsidor=[nr for nr in pdftext.lagningar(reader).get("osakra_kolumner", [])
                                      if nr not in skannade])  # en skannad sidas textlager används inte


def _cellvarde(c):
    if c is None:
        return ""
    if isinstance(c, float):
        if c.is_integer():
            c = int(c)
        else:
            return f"{c}".replace(".", ",")
    if isinstance(c, int):
        return f"{c:,}".replace(",", " ")
    return " ".join(str(c).split())


def las_excel(path: Path) -> Inlast:
    """Ett blad per sida. Varje kolumn får en fast bredd: text vänsterställd, tal högerställda, så att beloppen i
    samma kolumn hamnar under varandra precis som i en pdf."""
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=True, read_only=True)
    sidor = []
    try:
        for nr, ws in enumerate(wb.worksheets, start=1):
            rader = [list(r) for r in ws.iter_rows(values_only=True)]
            if not rader:
                continue
            bredd = max(len(r) for r in rader)
            celler = [[_cellvarde(r[i]) if i < len(r) else "" for i in range(bredd)] for r in rader]
            tal = [[isinstance(r[i], (int, float)) if i < len(r) else False for i in range(bredd)] for r in rader]
            vidd = [max((len(c[i]) for c in celler), default=0) + XLSX_MARGINAL for i in range(bredd)]
            ut = []
            for c, t in zip(celler, tal):
                ut.append("".join(c[i].rjust(vidd[i]) if t[i] else c[i].ljust(vidd[i]) for i in range(bredd)).rstrip())
            sidor.append((nr, ut))
    finally:
        wb.close()
    return Inlast(str(path), "excel", sidor)


def las(path) -> Inlast:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return las_pdf(path)
    if suffix == ".txt":
        return las_text(path)
    if suffix == ".xlsx":
        return las_excel(path)
    raise LasFel("format", f"{path.name}: bara .pdf, .xlsx och .txt (layouttext) kan läsas.")
