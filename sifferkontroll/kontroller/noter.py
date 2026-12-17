# Idén från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/niva_a.py (noternas summor mot RR/BR
# och not_hanvisning). Koden är omskriven mot dokument/1: noten hittas på notnumret som står på raden, inte via mallen.
"""S4: noterna mot resultat- och balansräkningen.

En rad i resultat- eller balansräkningen som hänvisar till en not ("Inventarier ... 3") jämförs med notens summarad,
kolumn för kolumn. Summaraden väljs i den här ordningen:

1. En rad som heter precis som posten ("Nettoomsättning" sist i not 2). Noten namnger då själv vad posten blir,
   och den raden går före en Summa-rad, som kan vara summan av en delgrupp (issue #41).
2. Redovisat värde / Bokfört värde (också "Utgående redovisat värde").
3. Summa eller Totalt.
4. En enda rad som börjar med Utgående.

Står flera rader i samma grupp stämmer posten om någon av dem har beloppet; annars jämförs den sista raden med
postens namn, Redovisat värde-raden eller Summa-raden. Flera Utgående-rader utan Redovisat värde kan inte kontrolleras. En not utan summarad
(Medelantal anställda, en text) är ingen specifikation av beloppet och jämförs inte. En not som raden hänvisar till
men som inte finns kan inte kontrolleras, och det sägs.

**Antal personer** (issue #96). Rader under rubriken "Medelantalet anställda" (och "Medelantal anställda", "Antal
anställda", "varav män", "Kvinnor") är antal personer, inte kronor, och är aldrig summarader eller delar av posten i
S4 och S13, också när blocket har en egen Summa- eller Totalt-rad (`_antalsrader`). En rubrik som också nämner löner
("Medelantalet anställda samt löner ...") öppnar inget block. Har noten bara antal prövas kopplingen till
Personalkostnader inte, och raderna får skälet "antal anställda, jämförs inte med resultaträkningen". Har den också
löner och sociala kostnader prövas bara kronbeloppen mot posten. Antalsraderna summeras fortfarande av S5, och S8
behandlar "varav män" som en del av posten som förut (`_ar_del` är oförändrad).

I resultaträkningen stämmer också samma belopp med omvänt tecken: noter visar ofta kostnader utan minus.

**Delar av posten.** En not vars beloppsrader alla säger att de är en del av posten ("varav ...", "... som avser
...", "förfaller senare än fem år", "skulder som ska betalas senare än fem år efter balansdagen") är ingen
specifikation av posten och jämförs inte här, inte heller när noten har en egen summarad: den är summan av delarna,
inte av posten (då kunde ett lika belopp bli grönt fast noten bara visar en del). Att delen inte är större än posten
prövas av S13 (`delbelopp.py`, issue #92). Andra noter (beviljad checkräkningskredit, ställda säkerheter, verkligt
värde) kan vara större än posten och prövas inte så.

**Koncerninterna belopp.** En rad om koncernföretag ("Räntekostnader, koncernföretag") är en del av en post som
inte själv gäller koncernföretag ("Räntekostnader och liknande resultatposter"). En not med bara sådana rader är en
delnot som ovan (S13). Tar noten också med övriga räntor är den en specifikation och jämförs som vanligt. Heter
posten själv koncernföretag är noten en specifikation av den.

**Samma notnummer på flera rader i balansräkningen** ("Skulder till kreditinstitut  17" under både långfristiga och
kortfristiga skulder) prövas mot radernas summa, inte mot varje rad för sig (issue #24, `_flera_rader`). Kommentaren
namnger raderna som räknades ihop. Heter raderna lika och stämmer noten med en av dem men inte med summan, räcker
namnen inte för att avgöra vilka rader noten avser, och jämförelsen kan inte kontrolleras.

**Samma notnummer på flera rader i resultaträkningen** (issue #27) prövas på samma sätt, utan hänsyn till tecken. Raderna
tillsammans är det noten avser, också när de heter olika. Har raderna olika tecken (intäkt och kostnad) räknas de aldrig
ihop på en gissning: stämmer varje rad för sig är de gröna, annars kan noten inte kontrolleras, med ett resultat.

**Skulder som avser flera poster** prövas för sig, rad för rad mot balansräkningen och mot beloppet i notens text
(`flera_poster.py`), och aldrig som en summarad mot posten.

**Enheten** (issue #33). En not kan stå i kronor utan egen enhetsrubrik fast årsredovisningen säger att beloppen
redovisas i tusentals kronor, och har då fått dokumentets enhet i konverteringen. Varje nottabells enhet bestäms som
i S3 och S7 (`gemensamt.Enhet`): enheten som står vid tabellen, annars den som notens egen text anger (inte en annan
nots), annars kr om hela årsredovisningen står i kr, annars den enda enhet där notens summarader stämmer med
posterna som hänvisar till noten, med båda årens kolumner och utan hänsyn till tecken. Står notnumret på flera rader
jämförs summaraden med radernas summa. Går enheten inte att fastställa kan summaraden inte jämföras med posten, och
det sägs, utom när summaraden är större än posten (till beloppet) också läst i kr (issue #47). Kr är den minsta
enheten, så summaraden är då större än posten i varje enhet den kan stå i, och ingen enhet behöver väljas: den
avviker. Är den större bara läst i tkr eller Mkr kan den inte kontrolleras, som förut.

En not som bara visar delar av posten (prövas av S13) har inga rader att härleda enheten ur. Anger den ingen enhet tar den enheten
från notavsnittets övriga noter, när de noter vars enhet går att fastställa alla står i samma enhet (issue #36, beslut
2026-12-09). Underlag är en not vars enhet står vid tabellen eller i notens text, eller är härledd ur notens rader mot
räkningarna; en not som bara har ärvt dokumentets enhet räknas inte. En not räcker när ingen annan säger emot.
Kommentaren säger att enheten är hämtad från de övriga noterna och vilka. Står de övriga noterna i olika enheter,
eller går ingen att fastställa: är delen större än posten bara i dokumentets enhet kan den inte kontrolleras, är den
större också i kr avviker den (den är för stor i varje enhet), och annars ger prövningen inget resultat. Den kända
kostnaden: en delnot som ensam står i kr utan att säga det, bland noter i tkr, läses i tkr och avviker om den då är
större än posten, eftersom den inte går att skilja från en delnot i tkr som är för stor.
"""
import copy
import re

from ..belopp import normalisera_namn
from ..namn import jamforelsenamn
from . import flera_poster
from ..namn import namnnyckel
from .gemensamt import (Enhet, annan_enhet_an_tabellen, ar_belopp, cell, dokumentets_ar, faktor, jamfor,
                        jamfor_celler, kolumn_for_ar, kolumnnamn, post, radens_belopp_ar_kronor, ref, storre_an)

DELMANGD = re.compile(r"^varav\b|\bsom avser\b|\b(?:förfaller|ska betalas|skall betalas)\b.*\b(?:senare|efter|inom)\b"
                      r"|\bsenare än (?:fem|5) år\b")
# En rad om koncernföretag ("Räntekostnader, koncernföretag", "Koncerninterna räntekostnader") är en del av en post
# som inte själv gäller koncernföretag: lagen kräver bara att koncerndelen anges (issue #12).
KONCERN = re.compile(r"\bkoncern")
REDOVISAT = re.compile(r"^(?:summa )?(?:redovisat|bokfört) värde(?: vid (?:årets|räkenskapsårets|periodens) "
                       r"(?:slut|utgång))?$"
                       # "Utgående restvärde enligt plan" är anläggningsnotens redovisade värde (issue #115)
                       r"|^(?:utgående )?restvärde(?: enligt plan)?$")
# Antal personer, inte kronor (issue #96): "Medelantalet anställda", "Antal anställda", "varav män", "Kvinnor".
# Inte "Antal aktier": bara antal personer.
ANTALORD = re.compile(r"\bmedelantal|\bantal\b.*\b(?:anställda|personer|årsarbet|heltid)")
# "Kvinnor"/"Män" är antal personer bara i ett antalsblock; under en kronrubrik är de kronor.
KONSRAD = re.compile(r"^(?:varav )?(?:män|kvinnor)\b")
ANTAL = re.compile(ANTALORD.pattern + "|" + KONSRAD.pattern)
# En rad med kronor avslutar ett block med antal: löner, sociala avgifter och pensionskostnader.
KRONOR = re.compile(r"lön|ersättning|arvode|social|pension|kostnad|avgift|skatt")
ANTAL_SKAL = "antal anställda, jämförs inte med resultaträkningen"
# Resultaträkningens avskrivningsrad, som ofta hänvisar till anläggningsnoten (issue #115).
AVSKRIVNINGSPOST = re.compile(r"\b(?:av|ned)skrivning")
# Kassaflödesanalysens rader som jämförs med en not de hänvisar till (issue #117). Andra rader i kassaflödesanalysen
# prövas inte mot noter: deras noter (justeringar, betalda räntor) är inga specifikationer av ett saldo.
LIKVIDA = re.compile(r"^likvida medel\b")
# Kolumner med ett saldo per datum i en not med förändringar ("Balans per 2026-01-01", "Redovisat över
# resultaträkningen", "Balans per 2026-12-31"): uppskjuten skatt (issue #121).
BALANSKOLUMN = re.compile(r"^(?:balans|saldo|belopp)\s+(?:per\s+)?((?:19|20)\d\d-\d\d-\d\d)\b")


def _antalsrubrik(text):
    """Säger rubriken att raderna under den är antal personer? Inte när den också nämner kronor ("Medelantalet
    anställda samt löner, andra ersättningar och sociala kostnader"): då står lönerna under den."""
    n = normalisera_namn(text or "")
    return bool(ANTAL.search(n)) and not KRONOR.search(n)


def _ar_delar_av_antal(kedja, antal, enhet):
    """Är de på varandra följande raderna "Kvinnor"/"Män" (kedja) delar av antalsraden? I hela kronor är en rad högst så
    stor som antalet (3 efter 5; lönerna är miljontals), men i tkr och mkr kan lönerna vara mindre än antalet (2 300
    Mkr, 5 000 anställda): där ska raderna tillsammans vara antalet, kolumn för kolumn."""
    ref = {c["kolumn"]: c["varde"] for c in antal.get("celler", []) if c["varde"] is not None}
    kol = {}
    for r in kedja:
        for c in r.get("celler", []):
            if c["varde"] is not None and c["kolumn"] in ref:
                kol.setdefault(c["kolumn"], []).append(abs(c["varde"]))
    if not kol:
        return False
    if enhet == "kr":
        return all(v <= abs(ref[k]) for k, vs in kol.items() for v in vs)
    return all(abs(sum(vs) - abs(ref[k])) <= 1 for k, vs in kol.items())


def _efter_antal(t, i, antal):
    """Är "Kvinnor"/"Män"-raden i (och raderna med samma namn närmast före och efter den) delar av antalsraden?"""
    rader = t["rader"]
    a = i
    while a > 0 and rader[a - 1]["typ"] == "belopp" and KONSRAD.search(normalisera_namn(rader[a - 1]["text"])):
        a -= 1
    b = i + 1
    while b < len(rader) and rader[b]["typ"] == "belopp" and KONSRAD.search(normalisera_namn(rader[b]["text"])):
        b += 1
    return _ar_delar_av_antal(rader[a:b], antal, t.get("enhet"))


def _antalsrader(t):
    """id för tabellens rader som är antal personer (issue #96): rader som själva säger det (ANTALORD, utan kronor),
    "Kvinnor"/"Män" i ett antalsblock, utanför kronor eller direkt efter en antalsrad med större tal, och raderna
    under en rubrik som säger det (_antalsrubrik; också notens egen rubrik, "Not 2 Medelantal anställda"), till och
    med blockets första summarad. En antalsrad med värde tar bara med en summarad direkt efter sig: efter den kan
    lönerna börja. En rubrik utan antal och kronor behåller kronsammanhanget (notens rubrik eller en tidigare
    kronrubrik). En annan antalsrubrik eller en rad med kronor (KRONOR) avslutar blocket."""
    rubrik = normalisera_namn(t.get("rubrik") or "")
    ut, i_block, i_kr = set(), _antalsrubrik(rubrik), bool(KRONOR.search(rubrik))
    i_efter, antal = False, None  # direkt efter en antalsrad med värde, och den raden
    for i, r in enumerate(t["rader"]):
        n = normalisera_namn(r["text"])
        stark = r.get("summaord") == "stark"
        if r["typ"] != "belopp":
            if n:
                i_block, i_efter, antal = _antalsrubrik(n), False, None
                i_kr = i_kr or bool(KRONOR.search(n))
            continue
        ord_ = ANTALORD.search(n)
        if ord_ or (KONSRAD.search(n) and (i_block or not i_kr or (i_efter and antal and _efter_antal(t, i, antal)))):
            ut.add(id(r))
            if stark:
                i_block = i_efter = False  # "Summa medelantal anställda" avslutar blocket
            else:
                i_efter = True  # en summarad direkt efter hör till antalen
            if ord_:
                antal = r
        elif KRONOR.search(n):
            i_block, i_efter, i_kr = False, False, True
        elif i_block or (i_efter and stark):
            ut.add(id(r))
            if stark:
                i_block = False
            i_efter = False
        else:
            i_efter = False
    return ut


def antalsrader(dokument):
    """{(tabell, rad)} för noternas rader med antal personer: S4 jämför dem aldrig med räkningarna (issue #96)."""
    ut = set()
    for a in dokument["avsnitt"]:
        if a["typ"] == "noter":
            for t in a["tabeller"]:
                antal = _antalsrader(t)
                ut.update((t["id"], r["nr"]) for r in t["rader"] if id(r) in antal)
    return ut


def notnummer(text):
    return re.findall(r"\d{1,3}", text or "")


def _noter(dokument):
    """{notnummer: [(avsnitt, tabell)]} och mängden notnummer som har en rubrik i dokumentet."""
    tabeller, rubriker = {}, set()
    for a in dokument["avsnitt"]:
        if a["typ"] != "noter":
            continue
        for n in a.get("noter", []):
            rubriker.add(str(n["nr"]))
        for t in a["tabeller"]:
            if t.get("not"):
                tabeller.setdefault(str(t["not"]), []).append((a, t))
                rubriker.add(str(t["not"]))
    return tabeller, rubriker


def _summarader(tabeller, posttext=None, namnlosa=False):
    """(grupp, [(avsnitt, tabell, rad)]) för notens summarader, enligt ordningen i modulens beskrivning. Rader med
    antal personer (_antalsrader) är aldrig summarader. Med namnlosa (S4 för en balanspost med flera noter) är en
    namnlös summarad sist i noten en summarad när inget annat är det (specifikationen av andelar, issue #118). I
    övrigt är en sådan rad oftast summan av en delmängd (räntor till koncernföretag, skulder efter fem år) eller av en
    annan not som raden också hänvisar till (ställda säkerheter): de prövas av S13 som förut."""
    alla = [(a, t, r) for a, t in tabeller for antal in [_antalsrader(t)] for r in t["rader"]
            if r["typ"] == "belopp" and id(r) not in antal]
    postnamn = jamforelsenamn(posttext or "")
    if postnamn:
        samma = [x for x in alla if jamforelsenamn(x[2]["text"]) == postnamn]
        if samma:
            return "postnamn", samma
    if LIKVIDA.match(postnamn):
        # Kassaflödesanalysens "Likvida medel vid årets slut" mot notens "Likvida medel (i kassaflödesanalysen)"
        # (issue #117): notens rad för likvida medel är dess summa, också utan ordet Summa.
        likvida = [x for x in alla if LIKVIDA.match(jamforelsenamn(x[2]["text"]))]
        if likvida:
            return "postnamn", likvida[-1:]
    redovisat = [x for x in alla if REDOVISAT.match(jamforelsenamn(x[2]["text"]))]
    if redovisat:
        return "redovisat", redovisat
    summor = [x for x in alla if x[2].get("summaord") == "stark"]
    if summor:
        return "summa", summor
    utgaende = [x for x in alla if jamforelsenamn(x[2]["text"]).startswith("utgående")]
    if utgaende:
        return "utgaende", utgaende
    # En summarad utan namn sist i noten (specifikationen av andelar i koncernföretag, issue #118).
    namnlos = [x for x in alla if not x[2]["text"].strip() and x[2].get("summaord")] if namnlosa else []
    if namnlos:
        return "namnlos", namnlos[-1:]
    return None, []


def _ar_del(text, posttext):
    """Säger raden i noten att den är en del av posten? DELMANGD, eller en rad om koncernföretag när posten själv
    inte gäller koncernföretag."""
    n = normalisera_namn(text)
    return bool(DELMANGD.search(n) or (KONCERN.search(n) and not KONCERN.search(normalisera_namn(posttext))))


def _ar_kronedel(text, posttext):
    """Som _ar_del, men "varav män/kvinnor" är antal personer och ingen del av posten (issue #96). Delbeloppen (S13)
    använder den; S4 hoppar över antalsraderna i _bara_delar. S8 (jämförelsen med föregående år) behåller _ar_del och
    regeln att en "varav"-rad utan förra året inte kan kontrolleras (issue #7)."""
    return not ANTAL.search(normalisera_namn(text)) and _ar_del(text, posttext)


def _bara_delar(tabeller, kandidater, posttext):
    """True när noten har summarader men alla andra beloppsrader är delar av posten (_ar_del). Rader med antal
    personer ("varav män") räknas inte: de är varken delar av posten eller kronor (issue #96)."""
    summor = {id(x[2]) for x in kandidater}
    ovriga = [r for _, t in tabeller for antal in [_antalsrader(t)] for r in t["rader"] if r["typ"] == "belopp"
              and id(r) not in summor and id(r) not in antal and r.get("summaord") != "stark"
              and jamforelsenamn(r["text"])]
    return bool(ovriga) and all(_ar_del(r["text"], posttext) for r in ovriga)


def _delens_enhet(best, skal):
    """(enhet, skäl) för en delnot (issue #36): best som den är när notens enhet är fastställd eller när notens text
    anger flera enheter; annars, när de övriga noterna ger en enda enhet (best.ovriga), en kopia med den enheten
    och kommentaren i fran_ovriga. skal är skälet till kan inte kontrolleras, med vad de övriga noterna visar."""
    if best.enhet is not None or best.kalla is not None or not hasattr(best, "ovriga"):
        return best, skal
    enhet, underlag = best.ovriga
    if enhet is None:
        return best, f"{skal}; {underlag}"
    ny = copy.copy(best)
    ny.enhet = enhet
    ny.fran_ovriga = (f"{best.namn} anger ingen enhet och har inga rader att härleda den ur; enheten ({enhet}) är "
                      f"hämtad från de övriga noterna ({underlag})")
    return ny, skal


def _ovriga_noters_enhet(nr, noter, ut):
    """(enhet, vilka noter) när de övriga noterna vars enhet går att fastställa alla står i samma enhet, annars
    (None, skäl). Underlag är en not vars enhet står vid tabellen eller i notens text, eller är härledd ur notens rader
    mot räkningarna; en not som bara har ärvt dokumentets enhet (eller kr för att hela årsredovisningen står i kr)
    räknas inte. En not räcker när ingen annan säger emot."""
    per_enhet = {}
    for ovr, tabeller in noter.items():
        if ovr == nr:
            continue
        for _, t in tabeller:
            e = ut[t["id"]]
            if e.enhet is not None and (e.kalla or e.harledd):
                per_enhet.setdefault(e.enhet, set()).add(ovr)
    if not per_enhet:
        return None, "ingen av de övriga noterna har en enhet som går att fastställa"
    if len(per_enhet) > 1:
        return None, f"de övriga noterna står i olika enheter ({', '.join(sorted(per_enhet))})"
    enhet, nummer = next(iter(per_enhet.items()))
    nummer = sorted(nummer, key=int)
    vilka = f"not {nummer[0]}" if len(nummer) == 1 else f"noterna {_uppraknat(nummer)}"
    return enhet, vilka


def _helhet_for_rubrik(t, r):
    """Summaraden för en rubrik utan belopp ("Långfristiga skulder" -> "Summa långfristiga skulder")."""
    namn = jamforelsenamn(r["text"])
    efter = [x for x in t["rader"] if x["nr"] > r["nr"] and x["typ"] == "belopp"]
    return next((x for x in efter if jamforelsenamn(x["text"]) == f"summa {namn}"), None)


def _utan_enhet(p, best, d, nrad, b, bt, brad, vad):
    """Notens summarad d mot posten b (raden brad i tabellen bt) när notens enhet inte går att fastställa (issue #47):
    större än posten också läst i kr, och alltså i varje enhet noten kan stå i, avviker; annars kan den inte
    kontrolleras. Bara belopp i kronor, och inte när notens rad anger en egen enhet. (resultat, True när det avviker
    i varje enhet)."""
    graa = dict(p, status="kan_ej_kontrolleras", orsak=best.orsak())
    if d[0] != "varde" or b[0] != "varde" or nrad.get("enhet") is not None or annan_enhet_an_tabellen(bt, brad) \
            or not (ar_belopp(nrad["text"], d[1], b[1]) and radens_belopp_ar_kronor(brad)):
        return graa, False
    eb = bt.get("enhet") or "kr"
    over = storre_an(d[1], "kr", b[1], eb)
    if over is None:
        return graa, False
    beraknat = (1 if d[1] >= 0 else -1) * abs(b[1]) * faktor(eb)
    varfor = (f"noten ({flera_poster.belopp_med_enhet(d[1], 'kr', eb)}) är större än {vad} "
              f"({flera_poster.belopp_med_enhet(b[1], eb, 'kr')}) också om noten står i kr, och alltså i varje enhet "
              "den kan stå i (kr, tkr, Mkr)")
    ny = f"notens enhet går inte att fastställa; {varfor}"
    return dict(p, status="avviker", beraknat=beraknat, differens=d[1] - beraknat, orsak=f"{best.orsak()}; {varfor}",
                anmarkning=f"{p['anmarkning']}; {ny}" if p.get("anmarkning") else ny), True


def _valj(jamforda, grupp, nr, storre=()):
    """Ett resultat av notens summarader mot posten: en träff stämmer; annars den sista Redovisat värde- eller
    Summa-raden; flera Utgående-rader utan Redovisat värde kan inte kontrolleras. storre är id för de jämförelser som
    avviker i varje enhet noten kan stå i (_utan_enhet): är den rad som annars väljs en sådan går den före en
    jämförelse som inte kunde göras."""
    traff = [p for p in jamforda if p["status"] == "stammer"]
    if traff:
        return traff[-1]
    vald = jamforda[-1] if len(jamforda) == 1 or grupp in ("postnamn", "redovisat", "summa", "namnlos") else None
    if vald is not None and id(vald) in storre:
        return vald
    if any(p["status"] == "kan_ej_kontrolleras" for p in jamforda):
        return next(p for p in jamforda if p["status"] == "kan_ej_kontrolleras")
    if vald is not None:
        return vald
    return dict(jamforda[-1], status="kan_ej_kontrolleras",
                orsak=f"not {nr} har flera Utgående-rader och ingen Redovisat värde; det går inte att säga vilken som "
                      "motsvarar posten")


def balanstabeller(dokument):
    """{notnummer: [(avsnitt, tabell, ingående kolumn, utgående kolumn, kolumnerna mellan)]} för noternas tabeller med
    två saldokolumner per datum (BALANSKOLUMN), issue #121. En tabell utan eget notnummer och utan rubrik hör till
    noten före den i samma notavsnitt: tabellen står ofta på nästa sida, efter notens rubrik och första tabell."""
    ut = {}
    for a in dokument["avsnitt"]:
        if a["typ"] != "noter":
            continue
        senaste = None
        for t in a["tabeller"]:
            if t.get("not"):
                senaste = str(t["not"])
            elif t.get("rubrik"):
                senaste = None
            nr = str(t["not"]) if t.get("not") else senaste
            datum = [(k["index"], m.group(1)) for k in t["kolumner"]
                     for m in [BALANSKOLUMN.match((k.get("namn") or "").strip().lower())] if m]
            if nr is None or len(datum) != 2 or datum[0][1] == datum[1][1]:
                continue
            (ing, d_ing), (utg, d_utg) = sorted(datum, key=lambda x: x[1])
            mellan = [k["index"] for k in t["kolumner"] if k["index"] not in (ing, utg)]
            ut.setdefault(nr, []).append((a, t, ing, utg, mellan, d_ing, d_utg))
    return ut


def _balanstabellens_summa(t):
    """Balanstabellens summarad: den sista Summa-raden, annars tabellens enda beloppsrad."""
    belopp = [r for r in t["rader"] if r["typ"] == "belopp"]
    summor = [r for r in belopp if r.get("summaord") == "stark"]
    return summor[-1] if summor else (belopp[0] if len(belopp) == 1 else None)


def _dagen_fore(datum):
    import datetime
    return (datetime.date.fromisoformat(datum) - datetime.timedelta(days=1)).isoformat()


def _mot_balanstabell(lage, a, t, r, ki, nr, tabeller):
    """S4 för balansposten r mot notens balanstabell (issue #121): årets kolumn mot den utgående balansen,
    jämförelsekolumnen mot den ingående (som är fjolårets utgående). Står ett datum i balansräkningens kolumn ska det
    vara balanskolumnens datum, eller dagen före för den ingående balansen."""
    ut = []
    bdatum = re.search(r"(?:19|20)\d\d-\d\d-\d\d", kolumnnamn(t, ki) or "")
    for na, nt, ing, utg, _, d_ing, d_utg in tabeller:
        nk, d = (utg, d_utg) if lage == 0 else (ing, d_ing)
        if bdatum and bdatum.group(0) not in (d, _dagen_fore(d)):
            continue
        srad = _balanstabellens_summa(nt)
        if srad is None:
            continue
        p = jamfor_celler("S4", na, nt, srad, nk, a, t, r, ki, vad="balansräkningen",
                          text=f"Not {nr}: {srad['text'] or 'Summa'} ({kolumnnamn(nt, nk)}) mot {r['text']}")
        if p:
            ut.append(p)
    traff = [p for p in ut if p["status"] == "stammer"]
    return traff[:1] or ut[-1:]


def vagrata_balanser(dokument):
    """S5 för noternas balanstabeller (issue #121): på varje rad är den ingående balansen plus förändringarna lika
    med den utgående."""
    ut = []
    for nr, tabeller in balanstabeller(dokument).items():
        for a, t, ing, utg, mellan, _, _ in tabeller:
            for r in t["rader"]:
                if r["typ"] != "belopp":
                    continue
                c_utg, delar = cell(r, utg), [cell(r, k) for k in [ing] + mellan]
                if c_utg[0] == "tom" or all(c[0] == "tom" for c in delar):
                    continue
                p = post("S5", a, t, r, utg, text=f"Not {nr}: {r['text'] or 'Summa'}, {kolumnnamn(t, ing)} och "
                                                     f"förändringarna mot {kolumnnamn(t, utg)}",
                         delar=[[t["id"], r["nr"], k] for k in [ing] + mellan])
                if c_utg[0] == "osaker" or any(c[0] == "osaker" for c in delar):
                    ut.append(dict(p, status="kan_ej_kontrolleras", orsak="ett av beloppen kunde inte läsas säkert"))
                    continue
                summa = sum(c[1] for c in delar if c[0] == "varde")
                ut.append(dict(p, **jamfor(c_utg[1], t.get("enhet"), summa, t.get("enhet"))))
    return ut


def _kontrollera_ar(artal, lage, a, t, r, nr, noter, rubriker, enheter, olasta=False, balans=None, namnlosa=False):
    """S4 för posten r mot not nr i ett års kolumn. [] när posten saknar belopp det året."""
    ki = kolumn_for_ar(t, artal, lage)
    if ki is None or cell(r, ki)[0] == "tom":
        return []
    tecken_fritt = a["typ"] == "resultatrakning"
    if balans and nr in balans and a["typ"] == "balansrakning":
        return _mot_balanstabell(lage, a, t, r, ki, nr, balans[nr])
    if nr not in rubriker and olasta:
        # Noten kan stå på en sida som programmet inte kunde läsa: då går det inte att säga att den saknas.
        return [dict(post("S4", a, t, r, ki, text=f"{r['text']} mot not {nr}"), status="kan_ej_kontrolleras",
                     beraknat=None, differens=None,
                     orsak=f"raden hänvisar till not {nr}, som inte hittades; noten kan stå på en sida som inte kunde läsas")]
    if nr not in rubriker:
        # En hänvisning till en not som inte finns är ett fel i årsredovisningen, inte något kontrollen saknar
        # (beslut 2026-12-10, efter körning mot testbank med facit): avviker, med skälet.
        return [dict(post("S4", a, t, r, ki, text=f"{r['text']} mot not {nr}"), status="avviker",
                     beraknat=None, differens=None, orsak=f"raden hänvisar till not {nr}, men den noten finns inte i årsredovisningen")]
    grupp, kandidater = _summarader(noter.get(nr, []), r["text"], namnlosa=namnlosa)
    if not kandidater or _bara_delar(noter.get(nr, []), kandidater, r["text"]):
        return []  # noten är ingen specifikation av beloppet: delarna prövas av S13 (delbelopp.py)
    if tecken_fritt and grupp in ("redovisat", "utgaende") and AVSKRIVNINGSPOST.search(normalisera_namn(r["text"])):
        # Avskrivningsraden i resultaträkningen (Avskrivningar ... 7) som hänvisar till anläggningsnoten: notens
        # utgående värde är ett saldo och ingen specifikation av posten. Årets avskrivningar prövas av S10 (issue #115).
        return []
    jamforda, storre = [], set()
    vad = {"resultatrakning": "resultaträkningen", "kassaflodesanalys": "kassaflödesanalysen"}.get(a["typ"],
                                                                                                "balansräkningen")
    for na, nt, nrad in kandidater:
        nk = kolumn_for_ar(nt, artal, lage)
        if nk is None:
            continue
        text = f"Not {nr}: {nrad['text'] or 'Summa'} mot {r['text']}"
        best = enheter[nt["id"]]
        if best.enhet is None:
            if cell(nrad, nk)[0] != "tom":
                p, avviker = _utan_enhet(post("S4", na, nt, nrad, nk, text=text, mot=ref(a, t, r, ki),
                                              jamfort_med=vad), best, cell(nrad, nk), nrad, cell(r, ki), t, r,
                                         r["text"])
                jamforda.append(p)
                if avviker:
                    storre.add(id(p))
            continue
        p = jamfor_celler("S4", na, best.tabell(nt), nrad, nk, a, t, r, ki, text=text, tecken_fritt=tecken_fritt,
                          vad=vad)
        if p and not best.vid_tabellen:
            c = cell(r, ki)
            p = best.anmarkning(p, c[1] if c[0] == "varde" else None, t.get("enhet") or "kr")
        if p:
            jamforda.append(p)
    return [_valj(jamforda, grupp, nr, storre)] if jamforda else []


def _namngiven_summarad(noter, nummer, per_not, posttext, kolumn, postens_kolumn):
    """Resultatet för posten som hänvisar till flera noter när ingen summarad har beloppet (issue #83): har en och bara
    en av noterna en summarad med postens namn (samma jämförelsenamn, eller "summa" följt av det) är det den raden som
    posten jämförs mot, och en skillnad blir avviker. Annars None."""
    namn = jamforelsenamn(posttext or "")
    if not namn:
        return None
    traffar = []
    for nr in nummer:
        rader = [r for _, t in noter.get(nr, []) for r in t["rader"] if r["typ"] == "belopp"
                 and jamforelsenamn(r["text"]) in (namn, f"summa {namn}")]
        if rader:
            traffar.append((nr, rader))
    if len(traffar) != 1:
        return None
    nr, rader = traffar[0]
    for p in per_not.get(nr, []):
        if postens_kolumn(p) == kolumn and p["status"] == "avviker" \
                and any(p["text"].startswith(f"Not {nr}: {rad['text']} mot ") for rad in rader):
            return p
    return None


def _kontrollera_post(dokument, ar, fg, a, t, r, nr, noter, rubriker, enheter, flera=(), balans=None,
                      namnlosa=False):
    if nr in flera:
        return []  # Skulder som avser flera poster: prövas av flera_poster
    return [p for artal, lage in ((ar, 0), (fg, 1))
            for p in _kontrollera_ar(artal, lage, a, t, r, nr, noter, rubriker, enheter,
                                     bool(dokument.get("skannade_sidor")), balans, namnlosa)]


def _med_i_s4(a, r):
    """Raderna som S4 jämför med noter: resultat- och balansräkningens, och kassaflödesanalysens rader för likvida
    medel (issue #117)."""
    return a["typ"] in ("resultatrakning", "balansrakning") or (
        a["typ"] == "kassaflodesanalys" and bool(LIKVIDA.match(jamforelsenamn(r["text"]))))


def _var(t, r):
    """Raden med rubriken ovanför och sidan, så att granskaren ser vilken av två lika rader som avses."""
    rubrik = next((x["text"] for x in reversed(t["rader"]) if x["nr"] < r["nr"] and x["typ"] == "rubrik"
                   and x["text"].strip()), None)
    return f"{r['text']} ({rubrik}, sida {r['sida']})" if rubrik else f"{r['text']} (sida {r['sida']})"


def _uppraknat(namn):
    return namn[0] if len(namn) == 1 else ", ".join(namn[:-1]) + " och " + namn[-1]


def _flera_rader(ar, fg, nr, rader, noter, rubriker, notens, olasta=False):
    """S4 när notnumret står på flera rader i balansräkningen (issue #24) eller i resultaträkningen (issue #27),
    år för år.

    1. Notens summarad mot radernas summa. Stämmer den är noten en specifikation av alla raderna.
    2. Annars, stämmer varje rad för sig (noten har en Redovisat värde-rad per post) gäller det.
    3. Annars, heter raderna lika ("Skulder till kreditinstitut" under både lång- och kortfristiga skulder) avser
       noten deras summa och jämförelsen med summan avviker. Stämmer noten då med en av raderna räcker namnen inte
       för att avgöra vilka rader noten avser: kan inte kontrolleras.
    4. Heter raderna olika prövas de var för sig, som när noten bara har en rad.

    I resultaträkningen jämförs utan hänsyn till tecken, så summan är bara entydig när raderna har samma tecken.
    Har raderna olika tecken (en intäkt och en kostnad) gissar vi aldrig hur de ska räknas ihop: stämmer varje rad
    för sig gäller det (steg 2), annars kan noten inte kontrolleras, och ingen rad får ett eget larm."""
    grupp, kandidater = _summarader(noter[nr])
    tecken_fritt = rader[0][0]["typ"] == "resultatrakning"
    vad = "resultaträkningen" if tecken_fritt else "balansräkningen"
    # I resultaträkningen avser noten alltid raderna tillsammans: det finns inga "kort"- och "lång"-rader med samma namn
    # som kan förväxlas, och ett larm per rad vore just det som issue #27 ska undvika.
    samma = tecken_fritt or len({namnnyckel(r["text"]) for _, _, r in rader}) == 1
    ut = []
    for artal, lage in ((ar, 0), (fg, 1)):
        var_for_sig = [_kontrollera_ar(artal, lage, a, t, r, nr, noter, rubriker, notens, olasta) for a, t, r in rader]
        med = [(a, t, r, kolumn_for_ar(t, artal, lage)) for a, t, r in rader]
        med = [(a, t, r, ki) for a, t, r, ki in med if ki is not None and cell(r, ki)[0] != "tom"]
        if len(med) < 2:
            ut.extend(p for x in var_for_sig for p in x)
            continue
        namn = [_var(t, r) for _, t, r, _ in med]
        olika_tecken = tecken_fritt and len({c[1] > 0 for c in (cell(r, ki) for _, _, r, ki in med)
                                              if c[0] == "varde" and c[1] != 0}) > 1
        delar = [[t["id"], r["nr"], ki] for _, t, r, ki in med]
        celler = [cell(r, ki) for _, _, r, ki in med]
        enheter = {t.get("enhet") or "kr" for _, t, _, _ in med}
        jamforda, storre = [], set()
        for na, nt, nrad in kandidater:
            nk = kolumn_for_ar(nt, artal, lage)
            c = cell(nrad, nk) if nk is not None else ("tom",)
            if c[0] == "tom":
                continue
            p = post("S4", na, nt, nrad, nk, text=f"Not {nr}: {nrad['text']} mot summan av {len(med)} rader i "
                                                  f"{vad}", delar=delar, jamfort_med=vad,
                     anmarkning=f"notnumret står på {len(med)} rader i {vad}, som räknades ihop: "
                                f"{_uppraknat(namn)}")
            if c[0] == "osaker" or any(x[0] == "osaker" for x in celler):
                jamforda.append(dict(p, status="kan_ej_kontrolleras", orsak="ett av beloppen kunde inte läsas säkert"))
            elif len(enheter) > 1:
                jamforda.append(dict(p, status="kan_ej_kontrolleras",
                                     orsak=f"raderna i {vad} står i olika enheter"))
            elif olika_tecken:
                jamforda.append(dict(p, status="kan_ej_kontrolleras",
                                     orsak=f"raderna i {vad} har olika tecken (intäkt och kostnad); det går inte att "
                                           "säga hur de ska räknas ihop mot noten"))
            elif notens[nt["id"]].enhet is None:
                summa = sum(x[1] for x in celler)
                q, avviker = _utan_enhet(p, notens[nt["id"]], c, nrad, ("varde", summa),
                                         {"enhet": next(iter(enheter))}, {"text": ""}, f"summan av raderna i {vad}")
                jamforda.append(q)
                if avviker:
                    storre.add(id(q))
            else:
                best = notens[nt["id"]]
                summa = sum(x[1] for x in celler)
                j = jamfor(c[1], best.enhet, summa, next(iter(enheter)), tecken_fritt=tecken_fritt)
                if j.get("anmarkning"):
                    j["anmarkning"] = f"{p['anmarkning']}; {j['anmarkning']}"
                p = dict(p, **j)
                jamforda.append(p if best.vid_tabellen else best.anmarkning(p, summa, next(iter(enheter))))
        summan = _valj(jamforda, grupp, nr, storre) if jamforda else None
        var_for_sig_ok = all(x and all(p["status"] == "stammer" for p in x) for x in var_for_sig)
        if summan is not None and summan["status"] == "stammer":
            ut.append(summan)
        elif var_for_sig_ok or not samma or summan is None:
            if olika_tecken and not var_for_sig_ok and summan is not None:
                ut.append(summan)  # ett resultat, inte ett larm per rad
            else:
                ut.extend(p for x in var_for_sig for p in x)
        elif summan["status"] == "avviker" and any(p["status"] == "stammer" for x in var_for_sig for p in x):
            ut.append(dict(summan, status="kan_ej_kontrolleras", beraknat=None, differens=None,
                           orsak=f"not {nr} står på {len(med)} rader med samma namn och stämmer med en av dem men "
                                 "inte med deras summa; namnen räcker inte för att avgöra vilka rader noten avser"))
        else:
            ut.append(summan)
    return ut


def _summan(summa, enhet):
    """En rad och tabell som bara har summan av flera rader i räkningarna, för gemensamt.Enhet."""
    return {"celler": [{"kolumn": 0, "varde": summa, "osaker": False, "text": ""}]}, {"enhet": enhet}


def _notens_enheter(dokument, ar, fg, noter, flera, samlade):
    """{tabellens id: gemensamt.Enhet} för varje nottabell. Underlaget för härledningen är notens summarader mot
    posterna som hänvisar till noten, båda åren, utan hänsyn till tecken; för ett notnummer på flera rader också mot
    radernas summa (noten kan specificera summan eller varje rad för sig)."""
    jamforelser, mot = {}, {}
    for a in dokument["avsnitt"]:
        if a["typ"] not in ("resultatrakning", "balansrakning", "kassaflodesanalys"):
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                if r["typ"] != "belopp" or not r.get("not") or not _med_i_s4(a, r):
                    continue
                nummer = notnummer(r["not"])
                namnlosa = a["typ"] == "balansrakning" and len(nummer) > 1  # som i kontrollera (issue #118)
                for nr in nummer:
                    if nr in flera:
                        continue
                    # samma rader som kontrollen själv jämför: raden med postens namn går före summaraderna
                    for na, nt, nrad in _summarader(noter.get(nr, []), r["text"], namnlosa)[1]:
                        mot.setdefault(nr, set()).add(a["typ"])
                        for artal, lage in ((ar, 0), (fg, 1)):
                            nk, ki = kolumn_for_ar(nt, artal, lage), kolumn_for_ar(t, artal, lage)
                            if nk is not None and ki is not None:
                                jamforelser.setdefault(nt["id"], []).append((nrad, nk, r, t, ki))
    for (typ, nr), rader in samlade.items():
        mot.setdefault(nr, set()).add(typ)
        for artal, lage in ((ar, 0), (fg, 1)):
            med = [(t, cell(r, kolumn_for_ar(t, artal, lage))) for _, t, r in rader
                   if kolumn_for_ar(t, artal, lage) is not None]
            if len(med) != len(rader) or any(c[0] != "varde" for _, c in med):
                continue
            if len({t.get("enhet") or "kr" for t, _ in med}) != 1:
                continue
            srad, stab = _summan(sum(c[1] for _, c in med), med[0][0].get("enhet") or "kr")
            for na, nt, nrad in _summarader(noter[nr])[1]:
                nk = kolumn_for_ar(nt, artal, lage)
                if nk is not None:
                    jamforelser.setdefault(nt["id"], []).append((nrad, nk, srad, stab, 0))
    namn = {"resultatrakning": "resultaträkningen", "balansrakning": "balansräkningen",
            "kassaflodesanalys": "kassaflödesanalysen"}
    ut = {}
    for nr, tabeller in noter.items():
        typer = mot.get(nr, set())
        vad = namn[next(iter(typer))] if len(typer) == 1 else "räkningarna"
        for na, nt in tabeller:
            ut[nt["id"]] = Enhet(dokument, flera_poster.notens_del(na, nr), nt, jamforelser.get(nt["id"], []),
                                 f"not {nr}", f"not {nr}:s text", vad, tecken_fritt=True)
    # En delnot har inga rader att härleda enheten ur och får ta den från de övriga noterna (issue #36, S13 i delbelopp.py).
    for nr, tabeller in noter.items():
        for _, nt in tabeller:
            if ut[nt["id"]].enhet is None and ut[nt["id"]].kalla is None:
                ut[nt["id"]].ovriga = _ovriga_noters_enhet(nr, noter, ut)
    return ut


def _underlag(dokument):
    """(år, jämförelseår, noter, rubriker, flerpostnoter, notnummer på flera rader) för kontrollen och enheterna."""
    ar = dokumentets_ar(dokument)
    fg = ar - 1 if ar else None
    noter, rubriker = _noter(dokument)
    flera = {str(n["nr"]) for a in dokument["avsnitt"] if a["typ"] == "noter" for n in a.get("noter", [])
             if flera_poster.ar_flerpostnot(n["rubrik"])}
    flera |= {nr for nr, tabeller in noter.items() if any(flera_poster.ar_flerpostnot(t.get("rubrik"))
                                                          for _, t in tabeller)}
    # Notnummer som står ensamt på flera beloppsrader i balansräkningen (issue #24) eller i resultaträkningen
    # (issue #27) prövas mot radernas summa. Räknas var för sig per avsnittstyp.
    per_not = {}
    for a in dokument["avsnitt"]:
        if a["typ"] not in ("balansrakning", "resultatrakning"):
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                nummer = notnummer(r.get("not"))
                if r["typ"] == "belopp" and len(nummer) == 1 and any(c["varde"] is not None for c in r["celler"]):
                    per_not.setdefault((a["typ"], nummer[0]), []).append((a, t, r))
    samlade = {(typ, nr): rader for (typ, nr), rader in per_not.items()
               if len(rader) > 1 and nr not in flera and nr in rubriker and _summarader(noter.get(nr, []))[1]
               and not any(_bara_delar(noter[nr], _summarader(noter[nr])[1], r["text"]) for _, _, r in rader)}
    return ar, fg, noter, rubriker, flera, samlade


def enheter(dokument):
    """{tabellens id: gemensamt.Enhet} för nottabellerna (också för S8 och rapporten). En delnot utan egen enhet och
    utan rader att härleda den ur får de övriga noternas enhet som i S4 (issue #36); noten Skulder som avser flera
    poster får sin enhet som i S4 (flera_poster)."""
    ar, fg, noter, _, flera, samlade = _underlag(dokument)
    ut = {tid: _delens_enhet(best, "")[0] for tid, best in _notens_enheter(dokument, ar, fg, noter, flera,
                                                                             samlade).items()}
    ut.update(flera_poster.enheter(dokument, ar, fg, noter))
    return ut


def kontrollera(dokument):
    ar, fg, noter, rubriker, flera, samlade = _underlag(dokument)
    i_grupp = {id(r) for rader in samlade.values() for _, _, r in rader}
    enheter = _notens_enheter(dokument, ar, fg, noter, flera, samlade)
    balans = balanstabeller(dokument)
    ut = []
    for (typ, nr), rader in samlade.items():
        ut.extend(_flera_rader(ar, fg, nr, rader, noter, rubriker, enheter, bool(dokument.get("skannade_sidor"))))
    for a in dokument["avsnitt"]:
        if a["typ"] not in ("resultatrakning", "balansrakning", "kassaflodesanalys"):
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                if not r.get("not") or not _med_i_s4(a, r):
                    continue
                nummer = notnummer(r["not"])
                if not any(c["varde"] is not None for c in r.get("celler", [])):
                    continue  # rubrik med nothänvisning men utan belopp: notens delar prövas av S13
                if r["typ"] != "belopp" or id(r) in i_grupp:
                    continue
                if len(nummer) != 1:
                    resultat, per_not = [], {}
                    for nr in nummer:
                        per_not[nr] = _kontrollera_post(dokument, ar, fg, a, t, r, nr, noter, rubriker, enheter,
                                                        flera, balans)
                        if not per_not[nr] and a["typ"] == "balansrakning":
                            # Specifikationen av andelarna har ofta en summarad utan namn (issue #118). Den räknas
                            # bara när den har postens belopp: ett fel i den syns i notens summering (S5).
                            per_not[nr] = [p for p in _kontrollera_post(dokument, ar, fg, a, t, r, nr, noter, rubriker,
                                                                        enheter, flera, balans, namnlosa=True)
                                           if p["status"] == "stammer"]
                        resultat.extend(per_not[nr])
                    # Raden hänvisar till flera noter: det räcker att en av dem har beloppet. Har flera av dem
                    # beloppet är alla prövade (anläggningsnoten och specifikationen av andelarna, issue #118).
                    def postens_kolumn(p):
                        return p["mot"]["kolumn"] if "mot" in p else p["kolumn"]

                    stammer = [p for p in resultat if p["status"] == "stammer"]
                    for k in sorted({postens_kolumn(p) for p in resultat}):
                        s = [p for p in stammer if postens_kolumn(p) == k]
                        if s:
                            ut.extend(s)
                        else:
                            ovriga = [p for p in resultat if postens_kolumn(p) == k]
                            namnrad = _namngiven_summarad(noter, nummer, per_not, r["text"], k, postens_kolumn)
                            if namnrad is not None:
                                ut.append(namnrad)
                                continue
                            ut.append(dict(ovriga[0], status="kan_ej_kontrolleras",
                                           orsak=f"raden hänvisar till noterna {', '.join(nummer)} och ingen av dem "
                                                 "har en summarad med beloppet"))
                    continue
                ut.extend(_kontrollera_post(dokument, ar, fg, a, t, r, nummer[0], noter, rubriker, enheter, flera,
                                            balans))
    return ut + flera_poster.kontrollera(dokument, ar, fg, noter)
