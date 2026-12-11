"""S11: årets ingående värden i noterna mot utgående värden (issue #70).

I en not med ingående och utgående värden (anskaffningsvärden, ackumulerade avskrivningar, nedskrivningar,
uppskrivningar, andelar, fordringar) är årets ingående värde fjolårets utgående. Två avstämningar per par:

1. **Inom årets fil.** Raden "Ingående X" i årets kolumn ska vara lika med raden "Utgående X" i jämförelsekolumnen i
   samma not. Kräver ingen fjolårsfil.
2. **Mot fjolårets fil**, när den anges (`--fjolar`). Raden "Ingående X" i årets kolumn ska vara lika med raden
   "Utgående X" i fjolårets kolumn i samma not i fjolårets årsredovisning.

S8 jämför redan jämförelsekolumnen rad för rad med samma rad i fjolårets not (ingående mot ingående, utgående mot
utgående). Ingen annan kontroll jämför årets ingående rad med en utgående rad; S5 prövar bara att utgående är
summan av raderna ovanför.

**Paren** tas ur notens egen struktur, aldrig ur en mall. En rad heter "Ingående X" och paras med den närmast
följande raden "Utgående X" i samma not, där X är samma namn som raderna jämförs med i övrigt (`namn.namnnyckel`:
"ackumulerade" räknas inte, "Av- och nedskrivningar" = "Avskrivningar och nedskrivningar") och singular och plural
räknas som samma ("anskaffningsvärde", "anskaffningsvärden"). En ny rad "Ingående X" före nästa "Utgående X" börjar
ett nytt par; den första blir då utan par. En rad "Ingående X" utan "Utgående X" efter sig ger ingen kontroll:
det finns inget att stämma av. Raderna kan stå i olika tabeller i samma not (en sidbrytning).

**Kolumnerna** hittas på året som i övriga kontroller (`gemensamt.kolumn_for_ar`). En not utan kolumn för
jämförelseåret, eller där året står i flera kolumner (koncernens och moderbolagets), ger ingen kontroll.

**Belopp.** Beloppen jämförs med tecken och som de står (`gemensamt.jamfor`): i kr exakt, i tkr och Mkr en enhet.
Ett belopp som inte kunde läsas säkert ger kan_ej_kontrolleras. Har den ingående raden ett belopp skilt från 0 men
den utgående raden inget i den kolumn som jämförs, kan raden inte kontrolleras, med skälet. Är båda tomma, eller den
ena tom och den andra 0, görs ingen kontroll.

**Mot fjolårets fil.** Noterna paras på rubrik som i S8 (`jamforelse._noter`, numret kan ändras mellan åren). Ett
par i årets not möter parets motsvarighet i fjolårets not: den n:te raden "Utgående X" där, när båda noterna har
lika många par med samma X. Har fjolårets not ingen sådan rad, eller ett annat antal, kan raden inte kontrolleras,
med skälet. En not som inte finns i fjolårets årsredovisning ger ingen kontroll här; S8 redovisar den. Fjolårets
tabellenhet bestäms som i S8 (`jamforelse._enheterna`), och en annan enhet än årets räknas om till den grövre enheten
med en enhets avrundning. Gäller fjolårets fil ett annat bolag eller inte närmast föregående år görs ingen
jämförelse här; S8 säger varför.

**Avprickning.** Den ingående raden är det prövade beloppet: en avvikelse visas där. Inom årets fil är den
utgående raden i jämförelsekolumnen motparten (`mot`) och blir också prövad när kontrollen stämmer, som motparten i
S4 och S6. Mot fjolårets fil står fjolårets cell i `fjolar` och räknas inte, som i S8.
"""
import re

from ..namn import jamforelsenamn, namnnyckel
from . import jamforelse
from .enheter import tabellernas_enheter
from .gemensamt import cell, dokumentets_ar, jamfor_celler, kolumn_for_ar, kolumnens_ar, post

INGAENDE = re.compile(r"^ingående\s+(?P<vad>.+)$")
UTGAENDE = re.compile(r"^utgående\s+(?P<vad>.+)$")


# Ingående och utgående moms är inkommande och utgående skatt, inget öppnings- och slutsaldo.
INGEN_SALDORAD = re.compile(r"moms|mervärdes?skatt")


def _slag(text):
    """("ing" | "utg", nyckel för X) för en rad "Ingående X" eller "Utgående X", annars None."""
    n = jamforelsenamn(text)
    if INGEN_SALDORAD.search(n):
        return None
    for slag, monster in (("ing", INGAENDE), ("utg", UTGAENDE)):
        m = monster.match(n)
        if m:
            nyckel = namnnyckel(m.group("vad"))
            # singular och plural: anskaffningsvärde/anskaffningsvärden, avskrivning/avskrivningar
            nyckel = re.sub(r"(?:ar|er|n)$", "", nyckel) if len(nyckel) > 4 else nyckel
            return slag, nyckel
    return None


def par_i_noten(tabeller):
    """[(nyckel, (avsnitt, tabell, ingående rad), (avsnitt, tabell, utgående rad))] i notens ordning. tabeller är
    notens (avsnitt, tabell) i dokumentets ordning."""
    oppna, ut = {}, []
    for a, t in tabeller:
        for r in t["rader"]:
            if r["typ"] != "belopp":
                continue
            s = _slag(r["text"])
            if s is None:
                continue
            slag, nyckel = s
            if slag == "ing":
                oppna[nyckel] = (a, t, r)  # en ny ingående rad före utgående börjar ett nytt par
            elif nyckel in oppna:
                ut.append((nyckel, oppna.pop(nyckel), (a, t, r)))
    return ut


def utgaende_i_noten(tabeller):
    """{nyckel: [(avsnitt, tabell, utgående rad)]} i notens ordning, för raderna "Utgående X" som har ett par."""
    ut = {}
    for nyckel, _, u in par_i_noten(tabeller):
        ut.setdefault(nyckel, []).append(u)
    return ut


def _noter_i(dokument):
    """[[(avsnitt, tabell)]] per not: nottabellerna grupperade på notnummer, en tabell utan notnummer för sig."""
    grupper, ordning = {}, []
    for a in dokument["avsnitt"]:
        if a["typ"] != "noter":
            continue
        for t in a["tabeller"]:
            nyckel = ("not", str(t["not"])) if t.get("not") else ("tabell", t["id"])
            if nyckel not in grupper:
                grupper[nyckel] = []
                ordning.append(nyckel)
            grupper[nyckel].append((a, t))
    return [grupper[n] for n in ordning]


def _arskolumn(t, ar, lage):
    """kolumn_for_ar, men bara när kolumnerna är år: har tabellen textrubriker utan årtal (Byggnader | Inventarier)
    är kolumnerna kategorier, inte år, och läget säger ingenting om vilket år en kolumn avser."""
    kol = t["kolumner"]
    ki = kolumn_for_ar(t, ar, lage)
    if ki is not None and not any(kolumnens_ar(k["namn"]) for k in kol) and any((k["namn"] or "").strip() for k in kol):
        return None
    return ki


def _text(ing, utg, var):
    return f"{ing['text']}: mot {utg['text'].lower()} {var}"


def _inom_aret(dokument, ar, fg):
    ut = []
    for tabeller in _noter_i(dokument):
        for _, (a, t, ri), (ua, ut_t, ru) in par_i_noten(tabeller):
            ki, ku = _arskolumn(t, ar, 0), _arskolumn(ut_t, fg, 1)
            if ki is None or ku is None:
                continue
            ci, cu = cell(ri, ki), cell(ru, ku)
            text = _text(ri, ru, "i jämförelsekolumnen")
            if ci[0] == "tom" or cu[0] == "tom":
                ovrig = cu if ci[0] == "tom" else ci
                if ci[0] == "tom" or (ovrig[0] == "varde" and ovrig[1] == 0):
                    continue
                p = post("S11", a, t, ri, ki, text=text, jamfort_med="jämförelsekolumnen i samma not")
                ut.append(dict(p, status="kan_ej_kontrolleras",
                               orsak=f"raden {ru['text']} har inget belopp i jämförelsekolumnen; årets ingående "
                                     "värde kan inte stämmas av mot den"))
                continue
            ut.append(jamfor_celler("S11", a, t, ri, ki, ua, ut_t, ru, ku, text=text,
                                    vad="jämförelsekolumnen i samma not"))
    return ut


def _mot_fjolaret(dokument, fjolar, ar, fg):
    if jamforelse._samma_bolag(dokument, fjolar, ar):
        return []  # S8 säger varför fjolårets årsredovisning inte kan användas
    na, nf = jamforelse._noter(dokument), jamforelse._noter(fjolar)
    enh = (tabellernas_enheter(dokument), tabellernas_enheter(fjolar))
    ut = []
    for nyckel, (_, rubrik, tabeller) in na.items():
        if nyckel not in nf or nyckel == jamforelse.PRINCIPER:
            continue  # en ny not redovisas av S8
        par = par_i_noten(tabeller)
        if not par:
            continue
        _, _, fg_tabeller = nf[nyckel]
        fg_utg = utgaende_i_noten(fg_tabeller)
        antal = {}
        for x, _, _ in par:
            antal[x] = antal.get(x, 0) + 1
        sedda = {}
        for x, (a, t, ri), _ in par:
            n = sedda.get(x, 0)
            sedda[x] = n + 1
            hop = jamforelse._hopklistrad(a, t)
            ki = None if hop else _arskolumn(t, ar, 0)
            if ki is None:
                kh = next((c["kolumn"] for c in ri.get("celler", []) if c["varde"] is not None or c["osaker"]), None)
                if hop and kh is not None:  # issue #77: kolumnerna gick inte att skilja åt
                    p = post("S11", a, t, ri, kh, text=f"{ri['text']}: mot utgående värde i fjolårets not",
                             jamfort_med=f"fjolårets not ({rubrik})")
                    ut.append(dict(p, status="kan_ej_kontrolleras",
                                   orsak=jamforelse.HOPKLISTRAD.format(vems="årets", vad=f"not ({rubrik})", namn=hop)))
                continue
            if cell(ri, ki)[0] == "tom":
                continue
            kandidater = fg_utg.get(x, [])
            if len(kandidater) != antal[x]:
                p = post("S11", a, t, ri, ki, text=f"{ri['text']}: mot utgående värde i fjolårets not",
                         jamfort_med=f"fjolårets not ({rubrik})")
                orsak = (f"noten {rubrik} i fjolårets årsredovisning har ingen rad som motsvarar {ri['text']} med "
                         "ingående och utgående värde" if not kandidater else
                         f"noten {rubrik} har {antal[x]} par av ingående och utgående rader av det slaget i år och "
                         f"{len(kandidater)} i fjol; det går inte att säga vilken utgående rad i fjol som avses")
                ut.append(dict(p, status="kan_ej_kontrolleras", orsak=orsak))
                continue
            fa, ft, fr = kandidater[n]
            hop = jamforelse._hopklistrad(fa, ft)
            kf = None if hop else _arskolumn(ft, fg, 0)
            if kf is None:
                if hop:  # issue #77: fjolårets kolumner gick inte att skilja åt, jämför inte med en av dem
                    p = post("S11", a, t, ri, ki, text=f"{ri['text']}: mot {fr['text'].lower()} i fjolårets not",
                             jamfort_med=f"fjolårets not ({rubrik})", fjolar=jamforelse._fjolref(fa, ft, fr, None))
                    ut.append(dict(p, status="kan_ej_kontrolleras", orsak=jamforelse.HOPKLISTRAD.format(
                        vems="fjolårets", vad=f"not ({rubrik})", namn=hop)))
                continue
            if cell(fr, kf)[0] == "tom":
                if cell(ri, ki) == ("varde", 0):
                    continue
                p = post("S11", a, t, ri, ki, text=f"{ri['text']}: mot {fr['text'].lower()} i fjolårets not",
                         jamfort_med=f"fjolårets not ({rubrik})", fjolar=jamforelse._fjolref(fa, ft, fr, kf))
                ut.append(dict(p, status="kan_ej_kontrolleras",
                               orsak=f"raden {fr['text']} i fjolårets not har inget belopp för {fg}"))
                continue
            p = jamforelse._jamfor_rad((a, t, ri, ""), ki, (fa, ft, fr, ""), kf, False, f"not ({rubrik})", enh,
                                       beskrivning=f"mot {fr['text'].lower()} i fjolårets not")
            p["kontroll"] = "S11"
            ut.append(p)
    return ut


def kontrollera(dokument, fjolar=None):
    ar = dokumentets_ar(dokument)
    if ar is None:
        return []
    fg = ar - 1
    ut = _inom_aret(dokument, ar, fg)
    if fjolar is not None:
        ut += _mot_fjolaret(dokument, fjolar, ar, fg)
    return ut


kontrollera.behover_fjolar = True
