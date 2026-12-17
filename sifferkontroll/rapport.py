# Idéer (utkastmärkning, färg per status, översikt först, länkar till cellen) från granskningsstod-arsredovisning
# 0.5.34, skills/k2-granskning/scripts/rapportflikar.py och bygg_rapport.py. Koden är ny och mycket enklare: en flik
# som speglar årsredovisningen rad för rad, i stället för en flik per mallsektion.
"""Excel-rapporten: årsredovisningen rad för rad, varje belopp färgat efter status.

Flikar:
1. Översikt: utkastmärkning, bolag, antal belopp (avprickade, avvikelser, ej kontrollerade), alla avvikelser och allt
   som inte kunde kontrolleras, med länk till beloppet.
2. Årsredovisning: delarna och tabellerna i dokumentets ordning med årets och fjolårets belopp som de står. Grönt =
   beloppet är prövat och allt som prövades stämmer, blå ränder = bara i summa (beloppet ingår i en summa som
   stämmer men är inte prövat mot något annat, issue #43), rött = avviker (beräknat värde i kommentaren), grått =
   inte kontrollerat eller inte helt kontrollerat (skälet i kommentaren). Efter beloppen två kontrollkolumner (issue #44): vad som prövades för
   årets belopp och utfallet, och detsamma för jämförelseåret, så att man inte behöver öppna kommentarerna.
3. Kontroller: varje kontroll som kördes, för den som vill se hur ett belopp prickades av.

Varje färgat belopp har en kommentar som börjar med kontrollens namn i klartext och säger vad beloppet jämfördes med.
Koderna (S1, S2 ...) är utvecklarens arbetsnamn: de finns i kontroller/1 men visas inte i rapporten.

Rapporten räknar inget själv. Den visar bara dokument/1 och kontroller/1.
"""
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import __version__, kommentarer
from .belopp import formatera
from .kontroller.gemensamt import dokumentets_ar, kolumnernas_ar

UTKAST = ("UTKAST. Underlag för den ansvariga medarbetarens granskning. Rapporten intygar inte att årsredovisningen "
          "är korrekt och bildar ingen revisionsuppfattning.")
GRON, ROD, GRA = "C6EFCE", "FFC7CE", "E7E6E6"
# Bara i summa (issue #43): tunna blå diagonala ränder på vitt och en streckad blå ram. Ränderna och ramen skiljer
# markeringen från de enfärgade fälten också i svartvit utskrift (LibreOffice ritar ränderna som en blek yta, därför
# ramen), och blått skiljer sig från grönt och rött för den som inte ser skillnad på rött och grönt. Markeringen är
# svagare än en hel färg, så den läses inte som avprickad. Kontrollkolumnen och kommentaren säger vad den betyder i ord.
RANDIG, RANDIG_MONSTER = "DEEBF7", "lightUp"  # ljusare blå (issue #69): svarta siffror ska läsas på skärm och i utskrift
RUBRIKFARG, DELFARG = "DDE5EE", "F2F2F2"
FARG = {"stammer": GRON, "avviker": ROD, "ej_kontrollerad": GRA, "bara_i_summa": RANDIG}
STATUSTEXT = {"notkopplad": "Prövad mot not", "stammer": "Stämmer", "avviker": "Avviker", "kan_ej_kontrolleras": "Kunde inte kontrolleras",
              "ej_kontrollerad": "Ej kontrollerad", "bara_i_summa": "Bara i summa"}
BARA_I_SUMMA = "Bara i summa"
INTE_PROVAT = "Beloppet är inte prövat mot något annat."


def _fyll(status):
    """Cellfärgen för en beloppsstatus: en hel färg, eller blå ränder för bara i summa."""
    if status == "notkopplad":
        return PatternFill(fill_type=None)  # ofärgat: notkopplingen prövade beloppet och markeras på notnumret
    if status == "bara_i_summa":
        return PatternFill(RANDIG_MONSTER, fgColor=RANDIG, bgColor="FFFFFF")
    return PatternFill("solid", fgColor=FARG[status])


def _markera(cell, status):
    """Färg, och för bara i summa också den streckade ramen."""
    cell.fill = _fyll(status)
    if status == "bara_i_summa":
        sida = Side(style="dashed", color=RANDIG)
        cell.border = Border(left=sida, right=sida, top=sida, bottom=sida)
DELNAMN = {"flerarsoversikt": "Flerårsöversikt", "eget_kapital": "Förändringar i eget kapital",
           "resultatdisposition": "Resultatdisposition", "resultatrakning": "Resultaträkning",
           "balansrakning": "Balansräkning", "kassaflodesanalys": "Kassaflödesanalys", "noter": "Noter"}
KONTROLLNAMN = {"S1": "Summa", "S2": "Balansräkningen går ihop", "S3": "Årets resultat och eget kapital",
                "S4": "Noten mot resultat- eller balansräkningen", "S5": "Notens summa",
                "S6": "Flerårsöversikten mot räkningarna", "S7": "Resultatdispositionen",
                "S8": "Jämförelse med fjolårets årsredovisning", "S9": "Belopp i förvaltningsberättelsens text",
                "S10": "Årets avskrivningar i noterna mot resultaträkningen",
                "S11": "Ingående värden i noten mot utgående",
                "S12": "Omklassificeringarna i noterna tar ut varandra",
                "S13": "Delbelopp i noten mot posten",
                "S14": "Kassaflödesanalysen mot räkningarna",
                "S15": "Skattenotens resultat före skatt mot resultaträkningen"}
KOD = re.compile(r"\bS\d{1,2}\b")
FORSTA_BELOPPSKOLUMN = 4  # A sida, B text, C not, D ... belopp


def _tal(v, decimal=False):
    return formatera(v, 1 if decimal else None)


def _kommentar(cell, text):
    c = Comment(text, "Sifferkontroll")
    rader = sum(len(stycke) // 50 + 1 for stycke in text.split("\n"))
    c.width, c.height = 360, max(140, 18 * rader)
    cell.comment = c


def _namn(kod):
    return KONTROLLNAMN.get(kod, kod)


def _utan_koder(text):
    """Byt kontrollkoder i en text från kontrollerna mot namnen, ifall en kod skulle finnas i ett skäl."""
    return KOD.sub(lambda m: _namn(m.group())[0].lower() + _namn(m.group())[1:], text or "")


def _fjolarets(k, decimal):
    """S8: raden, sidan och beloppet i fjolårets årsredovisning som jämförelsetalet jämfördes med."""
    f = k["fjolar"]
    plats = f"fjolårets årsredovisning, {f.get('text')}, sida {f.get('sida')}"
    if k["status"] not in ("stammer", "avviker") or k.get("beraknat") is None:
        return f"I {plats}."
    belopp = k["beraknat"]
    if (k.get("anmarkning") or "").startswith("samma belopp med omvänt tecken"):
        belopp = -belopp  # beraknat har årets tecken; fjolåret skrev beloppet med omvänt tecken
    belopp = _tal(belopp, decimal) + (" (omräknat till årets enhet)" if k.get("enhetsbyte") else "")
    return f"Samma som i {plats}: {belopp}." if k["status"] == "stammer" else f"I {plats}: {belopp}."


def _jamfort_med(k):
    """Vad det angivna beloppet jämfördes med i en avvikelse: "i fjolårets årsredovisning" när beloppet är fjolårets
    och inte uträknat (S8, issue #93), annars "beräknat"."""
    if k["kontroll"] == "S8" and k.get("fjolar") and not k.get("enhetsbyte"):
        return "i fjolårets årsredovisning"
    return "beräknat"  # också när fjolårets belopp är omräknat till årets enhet


def beskriv(k):
    """Avvikelsens förklaring som den står i rapporten (för uppdraget om AI-kommentarer)."""
    return _beskriv(k)


def _ai(k):
    """AI-kommentaren på en avvikelse, med märkningen, eller None."""
    return f"{kommentarer.MARKNING}: {k['ai_kommentar']}" if k.get("ai_kommentar") else None


def _med_ai(k):
    return _beskriv(k) + (f"\n{_ai(k)}" if _ai(k) else "")


def _beskriv(k):
    """En kontroll i några meningar, för kommentarer och listor: kontrollens namn först, sedan vad som jämfördes."""
    decimal = isinstance(k.get("angivet"), float)
    delar = [f"{_namn(k['kontroll'])} – {k['text']}."]
    if k["status"] == "avviker" and k.get("beraknat") is None and k.get("orsak"):
        delar.append(f"Avviker: {k['orsak']}.")  # inget belopp att jämföra med, till exempel en not som saknas
    elif k["status"] == "avviker":
        delar.append(f"Står {_tal(k.get('angivet'), decimal)}, {_jamfort_med(k)} {_tal(k.get('beraknat'), decimal)}, "
                     f"differens {_tal(k.get('differens'), decimal)}.")
    elif k["status"] == "kan_ej_kontrolleras":
        delar.append(f"Kunde inte kontrolleras: {k.get('orsak')}.")
    if k.get("mot"):
        delar.append(f"Jämfört med {k['mot'].get('text')} (sida {k['mot'].get('sida')}).")
    if k.get("ej_avprickad"):
        delar.append(k["ej_avprickad"][0].upper() + k["ej_avprickad"][1:] + ".")
    if k.get("fjolar"):
        delar.append(_fjolarets(k, decimal))
    if k.get("formel"):
        delar.append(f"Räknat som {k['formel']}.")
    if k.get("enhetsbyte"):
        delar.append(f"Enheterna skiljer ({k['enhetsbyte']}); en enhets avrundning godtas.")
    if k.get("anmarkning"):
        delar.append(k["anmarkning"][0].upper() + k["anmarkning"][1:] + ".")
    return _utan_koder(" ".join(delar))


def _beskriv_for(k, nyckel):
    """Kontrollen sedd från beloppet nyckel = (tabell, rad, kolumn): beloppet som prövades, eller en del av den."""
    if (k.get("tabell"), k.get("rad"), k.get("kolumn")) == nyckel:
        return _beskriv(k)
    return _utan_koder(f"{_namn(k['kontroll'])} – ingår i {k['text']!r} (sida {k.get('sida')}), som stämmer.")


BESTAMD = {"flerarsoversikt": "flerårsöversikten", "eget_kapital": "eget kapital-tabellen",
           "resultatdisposition": "resultatdispositionen", "resultatrakning": "resultaträkningen",
           "balansrakning": "balansräkningen", "kassaflodesanalys": "kassaflödesanalysen", "noter": "noten"}


def _vad(k, nyckel):
    """Vad kontrollen k prövade, sett från beloppet nyckel = (tabell, rad, kolumn), i några ord utan kontrollkoder:
    "ingår i summan Summa rörelsekostnader", "mot not 3", "mot fjolårets årsredovisning"."""
    kod, text = k["kontroll"], k.get("text") or ""
    egen = (k.get("tabell"), k.get("rad"), k.get("kolumn")) == nyckel
    mot = k.get("mot") if k.get("mot") and k["mot"].get("dokument") != "fjolar" else None
    ar_mot = bool(mot) and (mot.get("tabell"), mot.get("rad"), mot.get("kolumn", k.get("kolumn"))) == nyckel
    i_rader = nyckel[0] == k.get("tabell") and nyckel[1] in (k.get("rader") or [])
    notnr = re.match(r"Not (\S+?):", text)
    if kod == "S8":
        if k["status"] == "stammer" and not k.get("fjolar") and k.get("avsnittstyp") != "flerarsoversikt":
            # inget belopp i fjolåret parades: raden finns inte där, och 0 stämmer med det (issue #89)
            return "raden finns inte i fjolårets årsredovisning, och 0 i jämförelsekolumnen stämmer med det"
        if k.get("avsnittstyp") == "flerarsoversikt":
            return "mot samma år i fjolårets flerårsöversikt"  # issue #62
        return "mot fjolårets årsredovisning"
    if kod == "S2":
        return "balansräkningen går ihop"
    if kod == "S13" and egen and " är en del av " in text:
        # bara att delen inte är större än posten (issue #92), aldrig "mot posten", som läses som lika
        return f"inte större än {text.split(' är en del av ', 1)[1]} i {k.get('jamfort_med') or 'räkningarna'}"
    lika = text[0].lower() + text[1:].replace(" = ", " är lika med ") if " = " in text else None
    if i_rader:
        if k.get("jamfort_med") == "notens text":
            return "ingår i notens summa, som jämfördes med beloppet i notens text"
        return f"ingår i {lika.replace(' är lika med ', ', som är lika med ')}" if lika else f"ingår i summan {text}"
    if egen:
        if text.endswith("= summan av kolumnerna"):
            return "summan av kolumnerna"
        if lika:
            return lika
        if kod in ("S1", "S5") or k.get("rader"):
            return "summan av raderna"
        if text.startswith("Soliditet"):
            return "soliditeten räknad ur balansräkningen"
        if mot and mot.get("text"):
            return f"mot {mot['text']} i {k.get('jamfort_med') or BESTAMD.get(mot.get('avsnittstyp'), 'räkningarna')}"
        return text[0].lower() + text[1:] if text else _namn(kod).lower()
    if kod == "S4":
        return f"mot not {notnr.group(1)}" if notnr else "mot noten"
    if text.endswith("= summan av kolumnerna"):
        return "ingår i radens summa i eget kapital-tabellen"
    if text.startswith("Soliditet"):
        return "ingår i soliditeten i flerårsöversikten"
    if lika:
        return lika
    if ar_mot:
        return f"mot {BESTAMD.get(k.get('avsnittstyp'), 'en annan del av årsredovisningen')}"
    return f"ingår i {text}"


def _vad_som_stamde(berorda, nyckel):
    """Det som prövades och stämde för beloppet, som en uppräkning: "ingår i summan X, mot not 3"."""
    return ", ".join(dict.fromkeys(_vad(k, nyckel) for k in berorda if k["status"] == "stammer"))


def _meningar(skal):
    """Skälen som meningar: det första efter kolon (liten bokstav), resten med stor bokstav, var och en med punkt."""
    ut = [s.rstrip(".") for s in skal if s]
    return ". ".join([ut[0]] + [s[0].upper() + s[1:] for s in ut[1:]]) + "." if ut else ""


def _det_som_stamde(berorda, nyckel):
    stamde = _vad_som_stamde(berorda, nyckel)
    return f"Det här prövades och stämde: {_utan_koder(stamde).rstrip('.')}." if stamde else ""


def _ej_kontrollerat(b, berorda, nyckel, mellan="\n\n"):
    """Kommentaren till ett grått belopp (issue #45): skälet först, sedan det som prövades och stämde som en egen
    mening. Förr stod det som stämde först, och läsaren tog det för verktygets slutsats."""
    skal = _meningar([_utan_koder(s) for s in (b.get("orsaker") or [b.get("orsak")])])
    stamde = _det_som_stamde(berorda, nyckel)
    if not stamde:
        return f"Ej kontrollerat: {skal}"
    return f"Ej helt kontrollerat: {skal}{mellan}{stamde}"


def _egna_avvikelser(berorda, nyckel):
    """De avvikande kontrollerna av beloppet själv; annars (tom Totalt, raden markeras) alla avvikande."""
    return [k for k in berorda if k["status"] == "avviker"
            and (k.get("tabell"), k.get("rad"), k.get("kolumn")) == nyckel] or \
        [k for k in berorda if k["status"] == "avviker"]


def _som_term(k, nyckel):
    """Hur beloppet ingår i en summa som stämmer, utan att vara prövat av den (issue #43): "ingår i summan
    Summa rörelsekostnader, som stämmer"."""
    if (k.get("tabell"), k.get("rad"), k.get("kolumn")) == nyckel:
        return "är summan av en enda rad och upprepar den, och raden är inte heller prövad"
    if k["kontroll"] == "S4":
        notnr = re.match(r"Not (\S+?):", k.get("text") or "")
        return (f"ingår i summan av raderna som jämfördes med not {notnr.group(1)}, som stämmer" if notnr
                else "ingår i summan av raderna som jämfördes med noten, som stämmer")
    if k.get("jamfort_med") == "notens text":
        return "ingår i notens summa, som stämmer med beloppet i notens text"
    v = _utan_koder(_vad(k, nyckel)).rstrip(".")
    return v if ", som " in v else f"{v}, som stämmer"


def _bara_i_summa(berorda, nyckel, mellan=" "):
    """Texten för ett belopp som bara ingår i summor som stämmer (issue #43), i kontrollkolumnen och kommentaren."""
    hur = ", ".join(dict.fromkeys(_som_term(k, nyckel) for k in berorda if k["status"] == "stammer"))
    return f"{BARA_I_SUMMA}: {hur}.{mellan}{INTE_PROVAT}"


def _kontrolltext(b, berorda, nyckel):
    """Texten i kontrollkolumnen för ett belopp (issue #44): utfallet först, sedan vad som prövades, i klartext."""
    if b["status"] == "notkopplad":
        text = "Prövad mot noten och stämmer. Markeras på notnumret, inte på beloppet."
    elif b["status"] == "bara_i_summa":
        text = _bara_i_summa(berorda, nyckel)
    elif b["status"] == "stammer":
        text = f"Stämmer: {_utan_koder(_vad_som_stamde(berorda, nyckel)).rstrip('.')}."
    elif b["status"] == "avviker":
        delar = []
        for k in _egna_avvikelser(berorda, nyckel):
            decimal = isinstance(k.get("angivet"), float)
            if k.get("beraknat") is None and k.get("orsak"):
                delar.append(f"Avviker: {k['orsak']}.")  # skälet säger själv vad som prövades
                continue
            delar.append(f"Avviker ({_utan_koder(_vad(k, nyckel))}): står {_tal(k.get('angivet'), decimal)}, "
                         f"{_jamfort_med(k)} {_tal(k.get('beraknat'), decimal)}, "
                         f"differens {_tal(k.get('differens'), decimal)}.")
        text = " ".join(delar + [_det_som_stamde(berorda, nyckel)]).strip()
    else:
        text = _ej_kontrollerat(b, berorda, nyckel, mellan=" ")
    if b.get("osaker") and b["status"] != "ej_kontrollerad":
        text += f" Beloppet kunde inte läsas säkert: {_utan_koder(b['orsak'])}."
    elif b.get("avlast") and b["status"] != "ej_kontrollerad":
        text += " Avläst från en skannad sida: två läsningar gav samma belopp."
    return text


RAKNINGAR = ("resultatrakning", "balansrakning")
NOTSTATUS = {"stammer": "stämmer", "avviker": "avviker", "kan_ej_kontrolleras": "kunde inte kontrolleras"}


def _dela_notlank(b, berorda, notm):
    """Med notmarkeringen på (issue #64): kontrollerna som färgar beloppet, och en mening om notkopplingen som i
    stället markeras på notnumret. Utan notmarkering, eller för belopp utanför räkningarna: allt som förut."""
    if not notm or b["avsnittstyp"] not in RAKNINGAR:
        return berorda, ""
    lank = [k for k in berorda if k["kontroll"] == "S4" and k["status"] == "stammer"]
    if not lank:
        return berorda, ""
    nr = dict.fromkeys(m.group(1) for k in lank if (m := re.match(r"Not (\S+?):", k.get("text") or "")))
    namn = f"not {', '.join(nr)}" if nr else "noten"
    return [k for k in berorda if k not in lank], f"Notkopplingen mot {namn} stämmer och markeras på notnumret."


def _notcell(x, post, kolnamn):
    """Notnumrets cell (issue #64): grön när notkopplingen stämmer för alla år som prövades, annars ofärgad. Kommentaren
    säger per år vad som gäller, så att man ser vilket år som avviker när cellen inte är grön."""
    if post["status"] == "stammer":
        x.fill = PatternFill("solid", fgColor=GRON)
    rader = [f"Notkopplingen, not {post['not']}: " + ("stämmer." if post["status"] == "stammer" else
                                                      "stämmer inte för alla år, se nedan.")]
    for k in post["kolumner"]:
        namn = kolnamn.get(k["kolumn"], f"kolumn {k['kolumn'] + 1}")
        rader.append(f"{namn}: {NOTSTATUS[k['status']]}.")
    _kommentar(x, "\n".join(rader))


def _kontrollkolumner(t, ar):
    """Vilken kontrollkolumn (0 = årets belopp, 1 = jämförelseåret) varje beloppskolumn i tabellen hör till, vilka
    kontrollkolumner som får en rad per beloppskolumn med kolumnens namn först, och rubrikerna (issue #44).

    - Har tabellen årsrubriker gäller de: årets år till den första, alla tidigare år till den andra. I
      flerårsöversikten står alltså jämförelseåret och de äldre åren i samma kolumn, en rad per år med året först;
      de äldre åren prövas som jämförelseåret, mot fjolårets årsredovisning.
    - Utan årsrubriker och med högst två kolumner: den första är årets, den andra jämförelseåret (samma regel som
      kontrollerna).
    - Utan årsrubriker och med fler kolumner (eget kapital-tabellen, en kolumn per post): året står i raden, inte i
      kolumnen. Allt i den första kontrollkolumnen, en rad per kolumn med kolumnens namn först. Vilket år en rad gäller
      gissas inte."""
    kol = t["kolumner"]
    arsrubrik = kolumnernas_ar(t)
    if any(arsrubrik.values()):
        arets = ar if ar in arsrubrik.values() else max(a for a in arsrubrik.values() if a)
        till = {i: (0 if a == arets else 1) for i, a in arsrubrik.items() if a and a <= arets}
        till.update({i: 0 for i, a in arsrubrik.items() if not a or a > arets})
    elif len(kol) <= 2:
        till = {k["index"]: n for n, k in enumerate(kol)}
    else:
        return {k["index"]: 0 for k in kol}, {0}, ["Kontroll per kolumn", None]
    prefix = {n for n in (0, 1) if sum(1 for v in till.values() if v == n) > 1}
    rubriker = ["Kontroll av årets belopp",
                "Kontroll av jämförelseåret och tidigare år" if sum(1 for v in till.values() if v == 1) > 1
                else "Kontroll av jämförelseåret" if 1 in till.values() else None]
    return till, prefix, rubriker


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


def _belopp_i(t, res):
    """"Belopp i kr": tabellens enhet som kontrollerna bestämde den när den inte står vid tabellen (issue #51), annars
    den som konverteringen gav tabellen."""
    bestamd = res.get("enheter", {}).get(t["id"])
    if bestamd is None:
        return f"Belopp i {t.get('enhet') or 'kr'}"
    return f"Belopp i {bestamd['enhet']}" if bestamd["enhet"] else "Belopp (enheten går inte att fastställa)"


def _arsredovisning(wb, dok, res):
    """Fliken som speglar årsredovisningen. Returnerar {(tabell, rad, kolumn): cellreferens}."""
    ws = wb.create_sheet("Årsredovisning")
    maxkol = max([len(t["kolumner"]) for a in dok["avsnitt"] if a.get("kontrolleras") for t in a["tabeller"]] or [2])
    sista = FORSTA_BELOPPSKOLUMN + maxkol + 1  # två kontrollkolumner efter den sista beloppskolumnen
    ar = dokumentets_ar(dok)
    _utkastrad(ws, sista)
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 60
    ws.column_dimensions["C"].width = 6
    for i in range(maxkol):
        ws.column_dimensions[get_column_letter(FORSTA_BELOPPSKOLUMN + i)].width = 16
    for kol in (sista - 1, sista):
        ws.column_dimensions[get_column_letter(kol)].width = 55
    ws.cell(row=2, column=1, value="Grönt: beloppet är prövat och stämmer, som summa eller mot en annan del av "
                                   "årsredovisningen eller fjolåret. Blå ränder: Bara i summa, beloppet ingår i en "
                                   "summa som stämmer men är inte prövat mot något annat. Rött: avviker. Grått: inte "
                                   "kontrollerat eller inte helt kontrollerat. Kontrollkolumnerna till höger säger vad "
                                   "som prövades för årets belopp och för jämförelseåret; kommentaren i cellen har "
                                   "detaljerna." + (" PROTOTYP (issue #64): notnumret är grönt när noten stämmer med posten för alla år som "
                                  "prövades; beloppet färgas då bara av övriga kontroller, och ett belopp som bara "
                                  "notkopplingen prövade är ofärgat." if res.get("notmarkering") else "")
                    ).font = Font(italic=True)
    status = {(b["tabell"], b["rad"], b["kolumn"]): b for b in res["belopp"]}
    kontroller = res["kontroller"]
    notm = res.get("notmarkering")  # prototyp, issue #64: finns bara när kontrollerna kördes med notnummer_gront
    notrader = {(x["tabell"], x["rad"]): x for x in notm["rader"]} if notm else {}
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
            huvud = ["Sida", t.get("rubrik") or _belopp_i(t, res), "Not"] + kolnamn
            till, prefix, rubriker = _kontrollkolumner(t, ar)
            huvud += [None] * (sista - 2 - len(huvud)) + rubriker
            _rubrikrad(ws, rad, huvud, farg=DELFARG)
            rad += 1
            for r in t["rader"]:
                ws.cell(row=rad, column=1, value=r["sida"])
                c = ws.cell(row=rad, column=2, value=r["text"])
                if r["typ"] == "rubrik" or r.get("summaord") == "stark":
                    c.font = Font(bold=True)
                notcell = ws.cell(row=rad, column=3, value=r.get("not"))
                if (t["id"], r["nr"]) in notrader:
                    _notcell(notcell, {**notrader[(t["id"], r["nr"])], "not": r["not"]},
                             {k["index"]: k["namn"] or f"Kolumn {k['index'] + 1}" for k in t["kolumner"]})
                texter = ([], [])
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
                    _markera(x, b["status"])
                    plats[(t["id"], r["nr"], cl["kolumn"])] = f"'Årsredovisning'!{x.coordinate}"
                    berorda = [kontroller[i] for i in b["kontroller"]]
                    nyckel = (t["id"], r["nr"], cl["kolumn"])
                    berorda, notsvans = _dela_notlank(b, berorda, notm)
                    text = _kontrolltext(b, berorda, nyckel)
                    if notsvans:
                        text += " " + notsvans
                    namn = kolnamn[next(n for n, k in enumerate(t["kolumner"]) if k["index"] == cl["kolumn"])]
                    mal = till.get(cl["kolumn"], 0)
                    texter[mal].append(f"{namn}: {text}" if mal in prefix else text)
                    if b["status"] == "notkopplad":
                        _kommentar(x, _kontrolltext(b, berorda, nyckel))
                    elif b["status"] == "bara_i_summa":
                        _kommentar(x, _bara_i_summa(berorda, nyckel, mellan="\n\n"))
                    elif b["status"] == "stammer":
                        _kommentar(x, "\n\n".join(_beskriv_for(k, nyckel) for k in berorda
                                                    if k["status"] == "stammer"))
                    elif b["status"] == "avviker":
                        _kommentar(x, "\n\n".join(_med_ai(k) for k in _egna_avvikelser(berorda, nyckel)))
                    elif b["status"] == "ej_kontrollerad":
                        _kommentar(x, _ej_kontrollerat(b, berorda, nyckel))
                    if notsvans and x.comment:
                        _kommentar(x, x.comment.text + "\n\n" + notsvans)
                    if b.get("osaker") and b["status"] != "ej_kontrollerad":
                        tillagg = f"Beloppet kunde inte läsas säkert: {_utan_koder(b['orsak'])}."
                        _kommentar(x, (x.comment.text + "\n\n" if x.comment else "") + tillagg)
                    elif b.get("avlast") and b["status"] != "ej_kontrollerad":
                        tillagg = "Avläst från en skannad sida: två oberoende läsningar gav samma belopp."
                        _kommentar(x, (x.comment.text + "\n\n" if x.comment else "") + tillagg)
                for n, rader in enumerate(texter):
                    if rader:
                        ws.cell(row=rad, column=sista - 1 + n, value="\n".join(rader))
                for kol in range(1, sista + 1):  # beloppen överst i raden, i höjd med kontrolltexten
                    ws.cell(row=rad, column=kol).alignment = Alignment(wrap_text=kol >= sista - 1, vertical="top")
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
    med_ai = any(k.get("ai_kommentar") for k in poster)
    _rubrikrad(ws, rad, ["Kontroll", "Sida", "Vad", "Kolumn", "Står", "Beräknat", "Differens", "Förklaring"]
               + ([kommentarer.MARKNING] if med_ai else []))
    rad += 1
    for k in poster:
        decimal = isinstance(k.get("angivet"), float)
        varden = [_namn(k["kontroll"]), k.get("sida"), k["text"], k.get("kolumnnamn"),
                  _tal(k.get("angivet"), decimal), _tal(k.get("beraknat"), decimal),
                  _tal(k.get("differens"), decimal), _beskriv(k)] + ([k.get("ai_kommentar")] if med_ai else [])
        for i, v in enumerate(varden, start=1):
            c = ws.cell(row=rad, column=i, value=v)
            c.alignment = Alignment(wrap_text=i in (1, 3, 8, 9), vertical="top")
        ref = plats.get((k.get("tabell"), k.get("rad"), k.get("kolumn")))
        if ref:
            c = ws.cell(row=rad, column=3)
            c.hyperlink = f"#{ref}"
            c.font = Font(color="0563C1", underline="single")
        rad += 1
    return rad + 1


def rakenskapsar_text(rar):
    """Räkenskapsåret som text: datumspannet, eller bara årtalet när försättsbladet anger det så."""
    if not rar:
        return None
    return f"{rar['start']} – {rar['slut']}" if rar.get("start") else str(rar.get("ar"))


def _oversikt(ws, dok, res, plats):
    _utkastrad(ws, 8)
    s = res["sammanfattning"]
    antal_ai = sum(1 for k in res["kontroller"] if k.get("ai_kommentar"))
    info = [
        ("Bolag", dok.get("bolag") or "okänt"),
        ("Organisationsnummer", dok.get("orgnr")),
        ("Räkenskapsår", rakenskapsar_text(dok.get("rakenskapsar"))),
        ("Fil", Path(dok["kalla"]).name),
        ("Fjolårets årsredovisning", Path(res["fjolar"]).name if res.get("fjolar")
         else res["fjolar_ej_last"] + "; jämförelsetalen är inte kontrollerade mot fjolåret" if res.get("fjolar_ej_last")
         else "angavs inte; jämförelsetalen är inte kontrollerade mot fjolåret"),
        ("Verktyg", f"sifferkontroll {__version__}; alla belopp är räknade av kod, ingen AI"),
    ] + ([("AI-kommentarer", f"{antal_ai} avvikelser har en kommentar om trolig orsak, skriven av AI. Kommentarerna är "
                             "inte prövade och ändrar inget resultat; den ansvariga medarbetaren avgör")]
         if antal_ai else []) + ([("Läge", "PROTOTYP (issue #64, inte beslutat): notnumret grönt i stället för beloppet när noten stämmer")]
         if res.get("notmarkering") else [])
    rad = 3
    for namn, varde in info:
        ws.cell(row=rad, column=1, value=namn).font = Font(bold=True)
        ws.cell(row=rad, column=3, value=varde)
        rad += 1
    rad += 1
    ws.cell(row=rad, column=1, value="Belopp").font = Font(bold=True, size=12)
    rad += 1
    for namn, varde, status, forklaring in [
            ("Belopp i årsredovisningen", s["belopp_totalt"], None, None),
            ("Belopp som är prövade och stämmer", s["belopp_provade"], "stammer",
             "prövade som summa eller mot en annan del av årsredovisningen eller fjolåret"),
            ("Belopp bara i summa", s["belopp_bara_i_summa"], "bara_i_summa",
             "ingår i en summa som stämmer, men är inte prövade mot något annat"),
            ("Avprickade belopp tillsammans", s["belopp_avprickade"], None, "prövade och bara i summa"),
            *([("Belopp prövade mot en not (markeras på notnumret)", s["belopp_notkopplade"], "notkopplad",
                f"ofärgade; notnumret är grönt på {s['notnummer_garna']} av {s['notnummer_totalt']} rader med not")]
              if res.get("notmarkering") else []),
            ("Belopp som avviker", s["belopp_avviker"], "avviker", None),
            ("Belopp som inte kunde kontrolleras (helt)", s["belopp_ej_kontrollerade"], "ej_kontrollerad", None)]:
        ws.cell(row=rad, column=1, value=namn)
        c = ws.cell(row=rad, column=3, value=varde)
        if status:
            _markera(c, status)
        if forklaring:
            ws.cell(row=rad, column=4, value=forklaring).font = Font(italic=True)
        rad += 1
    for lag in dok.get("lagningar", []):
        ws.cell(row=rad, column=1, value=f"Inläsningen lagade: {lag}")
        rad += 1
    if dok.get("avbrott"):
        ws.cell(row=rad, column=1, value=dok["avbrott"]["text"]).font = Font(bold=True)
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
    for kol, bredd in zip("ABCDEFGHI", (24, 7, 50, 22, 13, 13, 13, 70, 60 if antal_ai else 9)):
        ws.column_dimensions[kol].width = bredd


def _kontrollflik(wb, res):
    ws = wb.create_sheet("Kontroller")
    _utkastrad(ws, 9)
    med_ai = any(k.get("ai_kommentar") for k in res["kontroller"])
    _rubrikrad(ws, 3, ["Kontroll", "Status", "Sida", "Vad", "Kolumn", "Står", "Beräknat", "Differens", "Förklaring"]
               + ([kommentarer.MARKNING] if med_ai else []))
    for i, k in enumerate(res["kontroller"], start=4):
        decimal = isinstance(k.get("angivet"), float)
        varden = [_namn(k["kontroll"]), STATUSTEXT[k["status"]], k.get("sida"), k["text"], k.get("kolumnnamn"),
                  _tal(k.get("angivet"), decimal), _tal(k.get("beraknat"), decimal), _tal(k.get("differens"), decimal),
                  _beskriv(k)] + ([k.get("ai_kommentar")] if med_ai else [])
        for j, v in enumerate(varden, start=1):
            ws.cell(row=i, column=j, value=v)
        ws.cell(row=i, column=2).fill = PatternFill("solid", fgColor={"stammer": GRON, "avviker": ROD}.get(
            k["status"], GRA))
    for kol, bredd in zip("ABCDEFGHIJ", (30, 22, 6, 60, 22, 13, 13, 13, 80, 60 if med_ai else 9)):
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
