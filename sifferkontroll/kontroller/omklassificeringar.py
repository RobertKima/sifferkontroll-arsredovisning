"""S12: omklassificeringarna i noterna ska ta ut varandra (issue #91, från piloten).

En omklassificering ut ur en anläggningsnot (pågående nyanläggningar) ska motsvaras av en lika stor in i en annan
(byggnader och mark). Per årskolumn summeras alla rader i noterna som heter "Omklassificeringar" (eller
"Omklassificering", "Omföringar", "Omfördelningar", "Under året genomförda omfördelningar"); summan ska vara 0.

**Var raden står.** Raderna räknas i grupper efter blocket de står i, och varje grupp stäms av för sig: bland
anskaffningsvärdena (också "nedlagda utgifter" i noten för pågående arbeten), bland ackumulerade avskrivningar,
bland ackumulerade nedskrivningar och bland uppskrivningar. Blocket är raderna mellan "Ingående ..." och
"Utgående ..." (eller "Summa ..."), som i S10, och dess slag läses ur de raderna. Har någon not ett gemensamt block för
"av- och nedskrivningar" räknas avskrivningar och nedskrivningar som en grupp. En rad som inte står i ett block som går
att känna igen kan inte kontrolleras, och den kan vara motposten till vilken grupp som helst: en grupp som inte går
ihop i den kolumnen avviker då inte utan kan inte kontrolleras.

**Utfall per grupp och kolumn.** Bara rader med ett belopp som inte är 0 prövas; är alla 0 finns inget att stämma av.

1. Summan är 0: varje rad stämmer, och texten räknar upp raderna den tar ut. Varje rad har en egen kontroll och är
   prövad; de övriga raderna är inte `delar`, så att kommentaren nämner varje rad en gång.
2. En enda rad: den kan inte kontrolleras, motposten saknas i noterna (den kan stå utanför noterna).
3. Summan är inte 0, men går ihop utan exakt en av raderna (och minst två rader blir kvar): den raden saknar motpost
   bland omklassificeringarna och kan inte kontrolleras; motposten kan vara bokförd som inköp i en annan not eller
   gälla en omsättningstillgång utan not. De övriga raderna stämmer. Går summan ihop utan flera olika rader går det
   inte att säga vilken som saknar motpost, och ingen rad kan kontrolleras.
4. Annars avviker varje rad, med beräknat värde (det som tar ut de övriga raderna) och differens (summan). Texten säger
   att en omklassificering till eller från omsättningstillgångar som inte står i en not kan förklara skillnaden.

**Enheter.** Alla noter i en grupp ska ha samma enhet (`gemensamt.Enhet`, som i S4 och S10); kr och tkr blandas inte,
och går en nots enhet inte att fastställa kan gruppen inte kontrolleras. I tkr och mkr godtas avrundning som i S1: en
enhet för två eller tre rader, två för fyra eller fem.

**Läs av exakt, gissa aldrig.** Ett belopp som inte kunde läsas säkert, eller en not utan kolumn för året, gör att
gruppen inte kan kontrolleras det året. Koncernredovisning prövas inte (noterna har koncernens och moderbolagets
kolumner, som i S10).
"""
import re

from ..belopp import formatera
from . import avskrivningar
from . import noter as noter_modul
from .gemensamt import _decimaler, cell, dokumentets_ar, faktor, kolumn_for_ar, post, summatolerans

NAMN = re.compile(r"^(?:årets |under året (?:genomförda )?)?"
                  r"(?:omklassificering(?:ar)?|omföring(?:ar)?|omfördelning(?:ar)?)(?: under året)?$")
GRANS = re.compile(r"^(?:ingående|utgående|summa|redovisat värde|bokfört värde"
                   r"|vid (?:årets|periodens) (?:början|slut|utgång))\b")
INGAENDE = re.compile(r"^(?:ingående|vid (?:årets|periodens) början)\b")
UTGAENDE = re.compile(r"^(?:utgående|summa|vid (?:årets|periodens) (?:slut|utgång))\b")
GRUPPNAMN = {"ansk": "anskaffningsvärdena", "av": "avskrivningarna", "ned": "nedskrivningarna",
             "avned": "av- och nedskrivningarna", "upp": "uppskrivningarna"}
OMSATTNING = ("en omklassificering till eller från omsättningstillgångar (till exempel varulager eller fastigheter till "
              "försäljning) som inte står i en not kan förklara skillnaden")
VILKEN_GRUPP = ("raden står inte mellan ingående och utgående anskaffningsvärden, avskrivningar eller nedskrivningar; "
                "det går inte att säga vilka omklassificeringar den hör ihop med")


def _slag(namn):
    """Blockets slag ur en ingående eller utgående rad, eller None."""
    if re.search(r"av och nedskrivning|avskrivningar och nedskrivningar", namn):
        return "avned"
    if "uppskrivning" in namn:
        return "upp"
    if "avskrivning" in namn:
        return "av"
    if "nedskrivning" in namn:
        return "ned"
    if re.search(r"anskaffning|nedlagda utgifter", namn):
        return "ansk"
    return None


def _blockets_slag(namn, typ, i):
    """Slaget för blocket som rad i står i (namn och typ är notens radnamn och radtyper i ordning, rubrikrader med),
    eller None när det inte går att säga: närmaste gränsrad ovanför ska vara en ingående rad ("Vid årets början") och
    närmaste under en utgående rad ("Vid årets slut", Summa), och de som anger ett slag ska ange samma. Anger
    gränsraderna inget slag ("Vid årets början", "Utgående balans") läses det ur rubrikraden över blocket
    ("Ackumulerade avskrivningar")."""
    belopp = [j for j, t in enumerate(typ) if t == "belopp"]
    fore = next((j for j in reversed(belopp) if j < i and GRANS.match(namn[j])), None)
    efter = next((j for j in belopp if j > i and GRANS.match(namn[j])), None)
    ingaende = fore is not None and INGAENDE.match(namn[fore])
    utgaende = efter is not None and UTGAENDE.match(namn[efter])
    slag = {_slag(namn[fore]) if ingaende else None, _slag(namn[efter]) if utgaende else None} - {None}
    if not slag and (ingaende or utgaende):
        for j in range((fore if ingaende else i) - 1, -1, -1):
            if typ[j] == "belopp" and GRANS.match(namn[j]):
                break  # föregående blocks slut
            if typ[j] == "rubrik" and _slag(namn[j]):
                slag = {_slag(namn[j])}
                break
    return slag.pop() if len(slag) == 1 else None


class _Rad:
    def __init__(self, nr, a, t, r, slag, underrubrik, sida):
        self.nr, self.a, self.t, self.r, self.slag, self.underrubrik, self.sida = nr, a, t, r, slag, underrubrik, sida
        self.namn = f"not {nr}" if nr else f"noten på sida {sida}"


def _underrubrik(t, r):
    """Närmaste rubrikrad ovanför raden i samma tabell ("Byggnader", "Hyresgästanpassning"), eller None."""
    fore = [x for x in t["rader"] if x["nr"] < r["nr"] and x["typ"] == "rubrik" and (x["text"] or "").strip()]
    return fore[-1]["text"].strip() if fore else None


def _rader(dokument):
    """[_Rad] för omklassificeringsraderna i noterna, i notordning."""
    noter, _ = noter_modul._noter(dokument)
    grupper = sorted(noter.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0)
    grupper += [(None, [(a, t)]) for a in dokument["avsnitt"] if a["typ"] == "noter" for t in a["tabeller"]
                if not t.get("not")]
    ut = []
    for nr, tabeller in grupper:
        rader = [(a, t, r) for a, t in tabeller for r in t["rader"] if r["typ"] in ("belopp", "rubrik")]
        namn = [avskrivningar._namn(r["text"]) for _, _, r in rader]
        typ = [r["typ"] for _, _, r in rader]
        egna = [_Rad(nr, a, t, r, _blockets_slag(namn, typ, i), _underrubrik(t, r), r["sida"])
                for i, (a, t, r) in enumerate(rader) if typ[i] == "belopp" and NAMN.match(namn[i])]
        if len(egna) > 1:  # flera rader i samma not: skilj dem åt med delens rubrik
            for x in egna:
                if x.underrubrik:
                    x.namn += f" ({x.underrubrik})"
        ut += egna
    if any(x.slag == "avned" for x in ut):
        for x in ut:
            if x.slag in ("av", "ned"):
                x.slag = "avned"
    return ut


def _tabellens_decimaler(x, ki):
    """Antal decimaler som kolumnen står med i radens tabell, som det är tryckt ("5,0" är en decimal, inte noll)."""
    return max((_decimaler(r, ki) for r in x.t["rader"] if r["typ"] == "belopp"), default=0)


def _uppraknat(namn):
    namn = list(dict.fromkeys(namn))
    return namn[0] if len(namn) == 1 else ", ".join(namn[:-1]) + " och " + namn[-1]


def _ett_ar(artal, lage, rader, enheter):
    """Kontrollerna för ett år."""
    lasta, ut = {}, []  # slag -> [(rad, kolumn, värde | None för osäkert)]
    saknar = {}  # slag -> skäl
    for x in rader:
        ki = kolumn_for_ar(x.t, artal, lage)
        if ki is None:
            saknar.setdefault(x.slag, []).append(f"{x.namn} har ingen kolumn för {artal}")
            continue
        c = cell(x.r, ki)
        if c[0] == "tom" or (c[0] == "varde" and c[1] == 0):
            continue
        lasta.setdefault(x.slag, []).append((x, ki, c[1] if c[0] == "varde" else None))
    okanda = lasta.pop(None, [])
    for x, ki, v in okanda:
        orsak = VILKEN_GRUPP if v is not None else f"beloppet på raden {_radnamn(x)} i {x.namn} kunde inte läsas säkert"
        ut.append(dict(post("S12", x.a, x.t, x.r, ki, text=f"{_radnamn(x)} i {x.namn} mot övriga omklassificeringar"),
                       status="kan_ej_kontrolleras", orsak=orsak))
    for slag in GRUPPNAMN:
        grupp = lasta.get(slag, [])
        if grupp:
            ut += _grupp(slag, grupp, saknar.get(slag, []), okanda, enheter)
    return ut


def _radnamn(x):
    """Radens namn utan tankstreck eller minustecken först ("-Omklassificeringar")."""
    return x.r["text"].lstrip("-–—•· ").strip() or x.r["text"]


def _text(x, ovriga, gruppnamn):
    if not ovriga:
        return f"{_radnamn(x)} i {x.namn} mot övriga omklassificeringar bland {gruppnamn}"
    return f"{_radnamn(x)} i {x.namn} mot omklassificeringarna i {_uppraknat([o.namn for o, _, _ in ovriga])} bland " \
           f"{gruppnamn}"


def _grupp(slag, grupp, saknar, okanda, enheter):
    """Kontrollerna för en grupp rader i en kolumn: [(rad, kolumn, värde | None)]."""
    gruppnamn = GRUPPNAMN[slag]

    def kan_ej(rader, orsak):
        return [dict(post("S12", x.a, x.t, x.r, ki, text=_text(x, [o for o in grupp if o[0] is not x], gruppnamn)),
                     status="kan_ej_kontrolleras", orsak=orsak) for x, ki, _ in rader]

    skal = list(saknar)
    skal += [f"beloppet på raden {_radnamn(x)} i {x.namn} kunde inte läsas säkert" for x, _, v in grupp if v is None]
    enhet = {}
    for x, _, _ in grupp:
        best = enheter.get(x.t["id"])
        e = best.enhet if best is not None else (x.t.get("enhet") or "kr")
        if e is None:
            skal.append(best.orsak())
        enhet[id(x)] = e
    kanda = {e for e in enhet.values() if e}
    if len(kanda) > 1:
        skal.append(f"noterna står i olika enheter ({' och '.join(sorted(kanda, key=faktor))}); kr och tkr blandas inte")
    if skal:
        return kan_ej(grupp, "; ".join(dict.fromkeys(skal)))
    e = kanda.pop()
    # Avrundning i tkr och mkr: en enhet i den sista tryckta siffran (en decimal i 12,3 och 5,0 mkr), som i S1 (som
    # hoppar över tabeller med decimaler). Flyttalsfel ("0,1 + 0,2 - 0,3") ryms alltid i 1e-9.
    tol1 = 10 ** -max(_tabellens_decimaler(x, ki) for x, ki, _ in grupp) if faktor(e) > 1 else 0

    def ryms(summa, antal):
        return abs(summa) <= summatolerans(tol1, antal) + 1e-9
    if len(grupp) == 1:
        return kan_ej(grupp, f"motpost saknas i noterna: ingen annan omklassificering bland {gruppnamn} tar ut raden; "
                             "motposten kan stå utanför noterna, till exempel bland omsättningstillgångarna")
    summa = sum(v for _, _, v in grupp)
    if ryms(summa, len(grupp)):
        return _utfall(grupp, gruppnamn, e, "stammer")
    utan = [g for g in grupp if ryms(summa - g[2], len(grupp) - 1)]
    if len(utan) == 1 and len(grupp) > 2:
        x = utan[0]
        ovriga = [g for g in grupp if g is not x]
        return kan_ej([x], f"motpost saknas bland omklassificeringarna: omklassificeringarna i "
                           f"{_uppraknat([o.namn for o, _, _ in ovriga])} tar ut varandra utan den här raden; motposten "
                           "kan vara bokförd på en annan rad (till exempel inköp) eller gälla en omsättningstillgång "
                           "utan not") + _utfall(ovriga, gruppnamn, e, "stammer")
    if utan:
        return kan_ej(grupp, f"omklassificeringarna bland {gruppnamn} är tillsammans {formatera(summa)} {e}, och "
                             "summan går ihop utan vilken som helst av flera rader; det går inte att säga vilken rad "
                             "som saknar motpost")
    if okanda:
        return kan_ej(grupp, f"omklassificeringarna bland {gruppnamn} är tillsammans {formatera(summa)} {e}, men "
                             f"{_uppraknat([x.namn for x, _, _ in okanda])} har en omklassificering som inte står bland "
                             "anskaffningsvärden, avskrivningar eller nedskrivningar och kan vara motposten")
    return _utfall(grupp, gruppnamn, e, "avviker")


def _utfall(grupp, gruppnamn, e, status):
    summa = sum(v for _, _, v in grupp)
    lista = "; ".join(f"{x.namn} {_radnamn(x)} {formatera(v)} {e}" for x, _, v in grupp)
    vilka = _uppraknat([x.namn for x, _, _ in grupp])
    anm = f"summerat bland {gruppnamn}: {lista}; summa {formatera(summa)} {e}"
    ut = []
    for x, ki, v in grupp:
        ovriga = [g for g in grupp if g[0] is not x]
        beraknat = -sum(o[2] for o in ovriga)
        # Ingen rad är delar av en annans kontroll: varje rad har en egen, så att kommentaren nämner den en gång.
        p = post("S12", x.a, x.t, x.r, ki, text=_text(x, ovriga, gruppnamn),
                 jamfort_med="omklassificeringarna i noterna", beraknat=beraknat, differens=v - beraknat,
                 status=status)
        if status == "stammer":
            p["anmarkning"] = anm
            if abs(summa) > 1e-9:
                p["avrundning"] = True
        else:
            p["anmarkning"] = f"{anm}, ska vara 0; {OMSATTNING}"
            p["orsak"] = (f"omklassificeringarna bland {gruppnamn} i {vilka} är tillsammans {formatera(summa)} {e}, "
                          f"ska vara 0; {OMSATTNING}")
        ut.append(p)
    return ut


def kontrollera(dokument):
    if avskrivningar._ar_koncern(dokument):
        return []  # koncernredovisning ligger utanför version 1; noterna har koncernens och moderbolagets kolumner
    rader = _rader(dokument)
    if not rader:
        return []
    ar = dokumentets_ar(dokument)
    fg = ar - 1 if ar else None
    _, _, noter, _, flera, samlade = noter_modul._underlag(dokument)
    enheter = noter_modul._notens_enheter(dokument, ar, fg, noter, flera, samlade)
    ut = []
    for artal, lage in ((ar, 0), (fg, 1)):
        ut += _ett_ar(artal, lage, rader, enheter)
    return ut
