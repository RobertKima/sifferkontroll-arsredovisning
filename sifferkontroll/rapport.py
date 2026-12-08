# Idéer (utkastmärkning, färg per status, översikt först, länkar till cellen) från granskningsstod-arsredovisning
# 0.5.34, skills/k2-granskning/scripts/rapportflikar.py och bygg_rapport.py. Koden är ny och mycket enklare: en flik
# som speglar årsredovisningen rad för rad, i stället för en flik per mallsektion.
"""Excel-rapporten: årsredovisningen rad för rad, varje belopp färgat efter status.

Flikar:
1. Översikt: utkastmärkning, bolag, antal belopp (avprickade, avvikelser, ej kontrollerade), alla avvikelser och allt
   som inte kunde kontrolleras, med länk till beloppet.
2. Årsredovisning: delarna och tabellerna i dokumentets ordning med årets och fjolårets belopp som de står. Grönt =
   allt som prövades stämmer, rött = avviker (beräknat värde i kommentaren), grått = inte kontrollerat eller inte
   helt kontrollerat (skälet i kommentaren).
3. Kontroller: varje kontroll som kördes, för den som vill se hur ett belopp prickades av.

Rapporten räknar inget själv. Den visar bara dokument/1 och kontroller/1.
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import __version__
from .belopp import formatera

UTKAST = ("UTKAST. Underlag för den ansvariga medarbetarens granskning. Rapporten intygar inte att årsredovisningen "
          "är korrekt och bildar ingen revisionsuppfattning.")
GRON, ROD, GRA = "C6EFCE", "FFC7CE", "E7E6E6"
RUBRIKFARG, DELFARG = "DDE5EE", "F2F2F2"
FARG = {"stammer": GRON, "avviker": ROD, "ej_kontrollerad": GRA}
STATUSTEXT = {"stammer": "Stämmer", "avviker": "Avviker", "kan_ej_kontrolleras": "Kunde inte kontrolleras",
              "ej_kontrollerad": "Ej kontrollerad"}
DELNAMN = {"flerarsoversikt": "Flerårsöversikt", "eget_kapital": "Förändringar i eget kapital",
           "resultatdisposition": "Resultatdisposition", "resultatrakning": "Resultaträkning",
           "balansrakning": "Balansräkning", "kassaflodesanalys": "Kassaflödesanalys", "noter": "Noter"}
KONTROLLNAMN = {"S1": "summa", "S2": "balansräkningen går ihop", "S3": "årets resultat och eget kapital",
                "S4": "not mot räkning", "S5": "notsumma", "S6": "flerårsöversikt", "S7": "resultatdisposition",
                "S8": "jämförelsetal mot fjolåret", "S9": "belopp i texten"}
FORSTA_BELOPPSKOLUMN = 4  # A sida, B text, C not, D ... belopp


def _tal(v, decimal=False):
    return formatera(v, 1 if decimal else None)


def _kommentar(cell, text):
    c = Comment(text, "Sifferkontroll")
    c.width, c.height = 320, 140
    cell.comment = c


def _beskriv(k):
    """En kontroll i en mening, för kommentarer och listor."""
    decimal = isinstance(k.get("angivet"), float)
    delar = [f"{k['kontroll']} ({KONTROLLNAMN.get(k['kontroll'], '')}): {k['text']}."]
    if k["status"] == "avviker":
        delar.append(f"Står {_tal(k.get('angivet'), decimal)}, beräknat {_tal(k.get('beraknat'), decimal)}, "
                     f"differens {_tal(k.get('differens'), decimal)}.")
    elif k["status"] == "kan_ej_kontrolleras":
        delar.append(f"Kunde inte kontrolleras: {k.get('orsak')}.")
    if k.get("mot"):
        delar.append(f"Jämfört med {k['mot'].get('text')} (sida {k['mot'].get('sida')}).")
    if k.get("fjolar"):
        delar.append(f"Jämfört med fjolårets {k['fjolar'].get('text')} (sida {k['fjolar'].get('sida')}).")
    if k.get("formel"):
        delar.append(f"Räknat som {k['formel']}.")
    if k.get("enhetsbyte"):
        delar.append(f"Enheterna skiljer ({k['enhetsbyte']}); en enhets avrundning godtas.")
    if k.get("anmarkning"):
        delar.append(k["anmarkning"][0].upper() + k["anmarkning"][1:] + ".")
    return " ".join(delar)


def _rubrikrad(ws, rad, varden, farg=RUBRIKFARG, fet=True):
    for i, v in enumerate(varden, start=1):
        c = ws.cell(row=rad, column=i, value=v)
        c.font = Font(bold=fet)
        c.fill = PatternFill("solid", fgColor=farg)


def _utkastrad(ws, bredd):
    ws.cell(row=1, column=1, value=UTKAST).font = Font(bold=True, color="C00000")
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=bredd)
    ws.row_dimensions[1].height = 30
    ws.cell(row=1, column=1).alignment = Alignment(wrap_text=True, vertical="top")


def _arsredovisning(wb, dok, res):
    """Fliken som speglar årsredovisningen. Returnerar {(tabell, rad, kolumn): cellreferens}."""
    ws = wb.create_sheet("Årsredovisning")
    maxkol = max([len(t["kolumner"]) for a in dok["avsnitt"] if a.get("kontrolleras") for t in a["tabeller"]] or [2])
    sista = FORSTA_BELOPPSKOLUMN + maxkol
    _utkastrad(ws, sista)
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 60
    ws.column_dimensions["C"].width = 6
    for i in range(maxkol):
        ws.column_dimensions[get_column_letter(FORSTA_BELOPPSKOLUMN + i)].width = 16
    ws.column_dimensions[get_column_letter(sista)].width = 18
    ws.cell(row=2, column=1, value="Grönt = allt som prövades stämmer, rött = avviker (beräknat värde i kommentaren), "
                                   "grått = inte kontrollerat eller inte helt kontrollerat (skälet i kommentaren)."
            ).font = Font(italic=True)
    status = {(b["tabell"], b["rad"], b["kolumn"]): b for b in res["belopp"]}
    kontroller = res["kontroller"]
    plats = {}
    rad = 4
    for a in dok["avsnitt"]:
        if not a.get("kontrolleras") or not a["tabeller"]:
            continue
        _rubrikrad(ws, rad, [None, a.get("rubrik") or DELNAMN.get(a["typ"], a["typ"])] + [None] * (sista - 2))
        rad += 1
        for t in a["tabeller"]:
            kolnamn = [k["namn"] or ("Belopp" if len(t["kolumner"]) == 1 else f"Kolumn {k['index'] + 1}")
                       for k in t["kolumner"]]
            enhet = t.get("enhet") or "kr"
            huvud = ["Sida", t.get("rubrik") or f"Belopp i {enhet}", "Not"] + kolnamn
            huvud += [None] * (sista - 1 - len(huvud)) + ["Kontroller"]
            _rubrikrad(ws, rad, huvud, farg=DELFARG)
            rad += 1
            for r in t["rader"]:
                ws.cell(row=rad, column=1, value=r["sida"])
                c = ws.cell(row=rad, column=2, value=r["text"])
                if r["typ"] == "rubrik" or r.get("summaord") == "stark":
                    c.font = Font(bold=True)
                ws.cell(row=rad, column=3, value=r.get("not"))
                koder = set()
                for cl in r.get("celler", []):
                    x = ws.cell(row=rad, column=FORSTA_BELOPPSKOLUMN + cl["kolumn"])
                    v = cl["varde"]
                    x.value = v if v is not None else cl["text"]
                    if isinstance(v, float):
                        x.number_format = "0.0"
                    elif isinstance(v, (int, float)):
                        x.number_format = "#,##0"
                    b = status.get((t["id"], r["nr"], cl["kolumn"]))
                    if b is None:
                        continue
                    x.fill = PatternFill("solid", fgColor=FARG[b["status"]])
                    plats[(t["id"], r["nr"], cl["kolumn"])] = f"'Årsredovisning'!{x.coordinate}"
                    berorda = [kontroller[i] for i in b["kontroller"]]
                    koder.update(k["kontroll"] for k in berorda)
                    if b["status"] == "avviker":
                        egna = [k for k in berorda if k["status"] == "avviker" and k["tabell"] == t["id"]
                                and k["rad"] == r["nr"] and k["kolumn"] == cl["kolumn"]] or \
                               [k for k in berorda if k["status"] == "avviker"]
                        _kommentar(x, "\n\n".join(_beskriv(k) for k in egna))
                    elif b["status"] == "ej_kontrollerad":
                        _kommentar(x, f"Ej kontrollerat: {b.get('orsak')}.")
                    if b.get("avlast") and b["status"] != "ej_kontrollerad":
                        tillagg = "Avläst från en skannad sida: två oberoende läsningar gav samma belopp."
                        _kommentar(x, (x.comment.text + "\n\n" if x.comment else "") + tillagg)
                if koder:
                    ws.cell(row=rad, column=sista, value=", ".join(sorted(koder)))
                rad += 1
            rad += 1
    ws.freeze_panes = "A4"
    return plats


def _lista(ws, rad, rubrik, poster, plats):
    ws.cell(row=rad, column=1, value=rubrik).font = Font(bold=True, size=12)
    rad += 1
    if not poster:
        ws.cell(row=rad, column=1, value="Inga.")
        return rad + 2
    _rubrikrad(ws, rad, ["Kontroll", "Sida", "Vad", "Kolumn", "Står", "Beräknat", "Differens", "Förklaring"])
    rad += 1
    for k in poster:
        decimal = isinstance(k.get("angivet"), float)
        varden = [k["kontroll"], k.get("sida"), k["text"], k.get("kolumnnamn"),
                  _tal(k.get("angivet"), decimal), _tal(k.get("beraknat"), decimal),
                  _tal(k.get("differens"), decimal), _beskriv(k)]
        for i, v in enumerate(varden, start=1):
            c = ws.cell(row=rad, column=i, value=v)
            c.alignment = Alignment(wrap_text=i in (3, 8), vertical="top")
        ref = plats.get((k.get("tabell"), k.get("rad"), k.get("kolumn")))
        if ref:
            c = ws.cell(row=rad, column=3)
            c.hyperlink = f"#{ref}"
            c.font = Font(color="0563C1", underline="single")
        rad += 1
    return rad + 1


def _oversikt(ws, dok, res, plats):
    _utkastrad(ws, 8)
    s = res["sammanfattning"]
    info = [
        ("Bolag", dok.get("bolag") or "okänt"),
        ("Organisationsnummer", dok.get("orgnr")),
        ("Räkenskapsår", f"{dok['rakenskapsar']['start']} – {dok['rakenskapsar']['slut']}"
         if dok.get("rakenskapsar") else None),
        ("Fil", Path(dok["kalla"]).name),
        ("Fjolårets årsredovisning", Path(res["fjolar"]).name if res.get("fjolar")
         else "angavs inte; jämförelsetalen är inte kontrollerade mot fjolåret"),
        ("Verktyg", f"sifferkontroll {__version__}; alla belopp är räknade av kod, ingen AI"),
    ]
    rad = 3
    for namn, varde in info:
        ws.cell(row=rad, column=1, value=namn).font = Font(bold=True)
        ws.cell(row=rad, column=3, value=varde)
        rad += 1
    rad += 1
    ws.cell(row=rad, column=1, value="Belopp").font = Font(bold=True, size=12)
    rad += 1
    for namn, varde, farg in [("Belopp i årsredovisningen", s["belopp_totalt"], None),
                              ("Belopp som stämmer", s["belopp_avprickade"], GRON),
                              ("Belopp som avviker", s["belopp_avviker"], ROD),
                              ("Belopp som inte kunde kontrolleras (helt)", s["belopp_ej_kontrollerade"], GRA)]:
        ws.cell(row=rad, column=1, value=namn)
        c = ws.cell(row=rad, column=3, value=varde)
        if farg:
            c.fill = PatternFill("solid", fgColor=farg)
        rad += 1
    for lag in dok.get("lagningar", []):
        ws.cell(row=rad, column=1, value=f"Inläsningen lagade: {lag}")
        rad += 1
    for anm in res.get("anmarkningar", []):
        ws.cell(row=rad, column=1, value=f"Att notera: {anm}")
        rad += 1
    for v in dok.get("varningar", []):
        ws.cell(row=rad, column=1, value=f"Varning sida {v['sida']}: {v['text']}")
        rad += 1
    rad += 1
    avvikelser = [k for k in res["kontroller"] if k["status"] == "avviker"]
    kan_ej = [k for k in res["kontroller"] if k["status"] == "kan_ej_kontrolleras"]
    ws.cell(row=rad, column=1, value="Listorna nedan räknar kontroller, inte belopp. Ett belopp kan ingå i flera "
                                     "kontroller (summan, noten, flerårsöversikten, fjolåret), så antalen skiljer sig "
                                     "från antalen ovan.").font = Font(italic=True)
    rad += 2
    rad = _lista(ws, rad, f"Kontroller som avviker ({len(avvikelser)})", avvikelser, plats)
    _lista(ws, rad, f"Kontroller som inte kunde göras ({len(kan_ej)})", kan_ej, plats)
    for kol, bredd in zip("ABCDEFGH", (10, 7, 50, 22, 13, 13, 13, 70)):
        ws.column_dimensions[kol].width = bredd


def _kontrollflik(wb, res):
    ws = wb.create_sheet("Kontroller")
    _utkastrad(ws, 9)
    _rubrikrad(ws, 3, ["Kontroll", "Status", "Sida", "Vad", "Kolumn", "Står", "Beräknat", "Differens", "Förklaring"])
    for i, k in enumerate(res["kontroller"], start=4):
        decimal = isinstance(k.get("angivet"), float)
        varden = [k["kontroll"], STATUSTEXT[k["status"]], k.get("sida"), k["text"], k.get("kolumnnamn"),
                  _tal(k.get("angivet"), decimal), _tal(k.get("beraknat"), decimal), _tal(k.get("differens"), decimal),
                  _beskriv(k)]
        for j, v in enumerate(varden, start=1):
            ws.cell(row=i, column=j, value=v)
        ws.cell(row=i, column=2).fill = PatternFill("solid", fgColor={"stammer": GRON, "avviker": ROD}.get(
            k["status"], GRA))
    for kol, bredd in zip("ABCDEFGHI", (9, 22, 6, 60, 22, 13, 13, 13, 80)):
        ws.column_dimensions[kol].width = bredd
    ws.freeze_panes = "A4"


def skriv(dok, res, sokvag):
    """Skriv rapporten till sokvag (.xlsx). Returnerar sökvägen."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Översikt"
    plats = _arsredovisning(wb, dok, res)
    _oversikt(ws, dok, res, plats)
    _kontrollflik(wb, res)
    wb.properties.title = "UTKAST: sifferkontroll av årsredovisning"
    wb.properties.creator = "sifferkontroll"
    sokvag = Path(sokvag)
    sokvag.parent.mkdir(parents=True, exist_ok=True)
    wb.save(sokvag)
    return sokvag
