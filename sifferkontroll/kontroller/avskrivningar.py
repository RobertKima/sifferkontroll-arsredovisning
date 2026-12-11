"""S10: årets avskrivningar i anläggningsnoterna mot raden för avskrivningar i resultaträkningen (issue #48).

Summan av årets avskrivningar i alla noter för immateriella och materiella anläggningstillgångar ska vara lika med
raden för avskrivningar i resultaträkningen, för årets kolumn och för jämförelseårets. S4 parar en not med en post
via notnumret; här är det tvärtom: flera noter som tillsammans ska bli en rad.

**Raden i resultaträkningen** känns igen på namnet: "Avskrivningar", "Avskrivningar enligt plan" eller "Av- och
nedskrivningar", eventuellt följt av "av (materiella och immateriella | materiella | immateriella)
anläggningstillgångar". Flera sådana rader med olika namn (materiella och immateriella var för sig) räknas ihop; heter
två rader lika, eller omfattar den ena nedskrivningar och den andra inte, kan kontrollen inte göras.

**Raderna i noterna** känns igen på namn och notens struktur, aldrig på en mall. En rad räknas när den står i ett
block av ackumulerade av- eller nedskrivningar, alltså före en rad "Utgående (ackumulerade) avskrivningar" (eller
nedskrivningar, eller av- och nedskrivningar), och heter:

- "Årets avskrivningar", "Årets avskrivning", "Årets avskrivningar enligt plan";
- "Avskrivningar" (eller "Avskrivning", "Avskrivningar enligt plan") bara när blocket också börjar med en rad
  "Ingående (ackumulerade) avskrivningar": det är då förändringsraden mellan ingående och utgående;
- "Årets nedskrivningar", och "Nedskrivningar" på samma villkor, bara när resultaträkningens rad omfattar
  nedskrivningar ("Av- och nedskrivningar ..."). Heter raden bara "Avskrivningar ..." räknas de inte;
- "Årets av- och nedskrivningar" när resultaträkningens rad omfattar nedskrivningar; annars går beloppet inte att
  dela, och kontrollen kan inte göras.

En rad som heter "Årets avskrivningar" följt av "på uppskrivet belopp" (eller "på uppskrivningar", "på uppskrivna
tillgångar") räknas som en egen rad för årets avskrivningar, både inne i blocket och när den står direkt under
"Utgående ackumulerade avskrivningar" (issue #75). Samma belopp står i uppskrivningsfondens not ("Avskrivning av
uppskrivna tillgångar"); den raden står inte i något avskrivningsblock och räknas inte en gång till. Heter raden bara
"Avskrivningar på uppskrivet belopp", utan "Årets", gäller regeln om oklara rader nedan.

**Nedskrivningar när raden bara heter "Avskrivningar ..." (issue #78).** Avviker raden mot årets avskrivningar räknas
årets nedskrivningar och återförda nedskrivningar i samma noter med (återförda minskar summan). Stämmer den då, stämmer
S10 och kommentaren säger det; annars avviker den som förut, med beräkningen utan nedskrivningar.

Rader om försäljningar, utrangeringar, avyttringar och återförda avskrivningar räknas aldrig. En annan rad i blocket
som talar om avskrivningar eller nedskrivningar ("Avskrivningar på uppskrivet belopp") gör att det inte går att säga
vilken rad som är årets avskrivning, och då kan kontrollen inte göras. Övriga rader i blocket (omklassificeringar)
räknas inte. En not utan rad för årets avskrivningar (en helt avskriven tillgång) bidrar med noll. En rad som heter
"Årets avskrivningar" utanför ett sådant block kan inte kontrolleras, utom i en not som resultaträkningens
avskrivningsrad själv hänvisar till och som saknar avskrivningsblock: den är en specifikation av raden och prövas av
S4. En återförd nedskrivning som inte gäller en försäljning ("Återförda nedskrivningar") kan inte kontrolleras när
resultaträkningens rad omfattar nedskrivningar, eftersom det inte går att säga om raden har räknat av den.

**Läs av exakt, gissa aldrig.** Går ett notbelopp inte att läsa säkert, saknar noten kolumnen för året, går notens
enhet inte att fastställa (som i S4, `gemensamt.Enhet`), eller går det inte att säga vilken rad som är årets
avskrivning, kan hela kontrollen inte göras, och skälet säger vilken not det gäller. Undantag: är summan av noterna som
går att läsa redan större än resultaträkningens rad till beloppet, också när varje not vars enhet inte går att
fastställa läses i kr (den minsta enheten), kan ingen tolkning få den att stämma, och kontrollen avviker (samma logik
som i issue #47 och #49).

**Finns det ena men inte det andra.** Ingen avskrivningsrad i resultaträkningen och inga anläggningsnoter med årets
avskrivningar: ingen kontroll. Det ena utan det andra: kan inte kontrolleras, med skälet.

**Tecken och enheter.** Noterna visar avskrivningarna ofta som negativa tal och resultaträkningen som kostnad med
minus; beloppen jämförs till beloppet. Varje not räknas om till kr med sin enhet och summan jämförs med raden; en
hel enhet i den grövre enheten godtas per not (en not i kr mot en rad i tkr: 1 tkr; noter och rad i tkr: 1 tkr per
not, som en enhet per rad i S1).

**Uppställningar som inte prövas.**

- Funktionsindelad resultaträkning ("Kostnad för sålda varor", "Bruttoresultat", "Försäljningskostnader",
  "Administrationskostnader") utan avskrivningsrad: ingen kontroll. Avskrivningarna ligger i funktionerna, och det
  finns ingen rad att jämföra med; ett grått belopp vore ingen hjälp, eftersom inget kan göras åt det.
- Koncernredovisning (rubriken "Koncernens resultaträkning", "Moderbolagets resultaträkning" och liknande): ingen
  kontroll. Koncernredovisning ligger utanför version 1, och noterna har då kolumner för både koncernen och
  moderbolaget; att välja kolumn vore en gissning.
- En not vars rubrik säger leasing och som har rader för årets avskrivningar kan inte kontrolleras: det går inte att
  säga om avskrivningarna redan ingår i en annan anläggningsnot (leasade inventarier) eller bara står där.
"""
import re

from ..belopp import formatera, normalisera_namn
from ..namn import NOTHANVISNING, NOTNUMMER_SIST, namnnyckel
from . import flera_poster
from . import noter as noter_modul
from .gemensamt import Enhet, cell, dokumentets_ar, faktor, kolumn_for_ar, post

RR_RAD = re.compile(r"^(?P<typ>av och nedskrivningar|avskrivningar och nedskrivningar|avskrivningar|avskrivning)"
                    r"(?: enligt plan)?(?: (?:av|på) (?P<vad>materiella och immateriella|immateriella och materiella"
                    r"|materiella|immateriella) anläggningstillgångar)?$")
FUNKTION = re.compile(r"^(?:kostnad(?:er)? för sålda (?:varor|tjänster)|bruttoresultat|försäljningskostnader"
                      r"|administrationskostnader)$")
KONCERN = re.compile(r"\b(?:koncernens|moderbolagets) (?:resultaträkning|balansräkning)\b"
                     r"|\bkoncernresultaträkning\b|\bkoncernbalansräkning\b")
INTE_ANLAGGNING = re.compile(r"överavskrivning|obeskattade reserver|utöver plan")
LEASING = re.compile(r"leasing")

_SLAG = r"(?:av och nedskrivningar|avskrivningar och nedskrivningar|avskrivningar|nedskrivningar)"
INGAENDE = re.compile(rf"^ingående (?:ackumulerade )?{_SLAG}(?: enligt plan)?$")
UTGAENDE = re.compile(rf"^(?:utgående (?:ackumulerade )?|summa (?:ackumulerade )?){_SLAG}(?: enligt plan)?$")
GRANS = re.compile(r"^(?:ingående|utgående|summa|redovisat värde|bokfört värde|utgående redovisat värde)\b")
UPPSKRIVET = r"(?: på (?:uppskrivet belopp|uppskrivna belopp|uppskrivningar|uppskrivna tillgångar))"
ARETS_AV = re.compile(rf"^årets avskrivning(?:ar)?(?: enligt plan)?{UPPSKRIVET}?$")
ARETS_AV_UPPSKRIVET = re.compile(rf"^årets avskrivning(?:ar)?(?: enligt plan)?{UPPSKRIVET}$")
UPPSKRIVNINGSBLOCK = re.compile(r"^(?:ingående|utgående) (?:ackumulerade )?uppskrivning")
BARA_AV = re.compile(r"^avskrivning(?:ar)?(?: enligt plan)?$")
ARETS_NED = re.compile(r"^årets nedskrivning(?:ar)?$")
BARA_NED = re.compile(r"^nedskrivning(?:ar)?$")
ARETS_AVNED = re.compile(r"^årets (?:av och nedskrivningar|avskrivningar och nedskrivningar)$")
FORSALJNING = re.compile(r"försälj|utranger|avyttr|sålda|återför")
FORSALD = re.compile(r"försälj|utranger|avyttr|sålda")
OM_AVSKRIVNING = re.compile(r"avskrivning|nedskrivning")


def _namn(text):
    """Radnamnet utan nothänvisning ("not 3", "3, 7" sist på raden), som det jämförs."""
    return normalisera_namn(NOTNUMMER_SIST.sub("", NOTHANVISNING.sub("", text or "")))


def _ar_koncern(dokument):
    """True när årsredovisningen har koncernens eller moderbolagets räkningar under egna rubriker."""
    texter = []
    for a in dokument["avsnitt"]:
        texter += [a.get("rubrik")] + [s.get("text") for s in a.get("text") or []]
        texter += [s.get("text") for s in a.get("stycken") or []]
        for t in a["tabeller"]:
            texter += [t.get("rubrik")] + [r["text"] for r in t["rader"]]
    return any(KONCERN.search(normalisera_namn(x or "")) for x in texter)


def _rr_rader(dokument):
    """[(avsnitt, tabell, rad, omfattar nedskrivningar)] för resultaträkningens avskrivningsrader."""
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] != "resultatrakning":
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                m = RR_RAD.match(_namn(r["text"])) if r["typ"] == "belopp" else None
                if m:
                    ut.append((a, t, r, "nedskrivningar" in m.group("typ")))
    return ut


def _funktionsindelad(dokument):
    return any(FUNKTION.match(_namn(r["text"])) for a in dokument["avsnitt"] if a["typ"] == "resultatrakning"
               for t in a["tabeller"] for r in t["rader"])


def _klassa(namn, fullt_block):
    """Radens slag i ett avskrivningsblock: "av", "ned", "avned", "aterford_ned" (återförd nedskrivning som inte gäller
    en försäljning), "oklar" (talar om av- eller nedskrivningar men är ingen känd rad) eller None (räknas aldrig:
    försäljningar, utrangeringar, återförda avskrivningar, och rader som inte talar om avskrivningar)."""
    if FORSALJNING.search(namn):
        if "nedskrivning" in namn and not FORSALD.search(namn):
            return "aterford_ned"
        return None
    if ARETS_AV.match(namn) or (fullt_block and BARA_AV.match(namn)):
        return "av"
    if ARETS_NED.match(namn) or (fullt_block and BARA_NED.match(namn)):
        return "ned"
    if ARETS_AVNED.match(namn):
        return "avned"
    if OM_AVSKRIVNING.search(namn):
        return "oklar"
    return None


def _notens_rader(rader):
    """(i_block, utanfor): i_block är [(avsnitt, tabell, rad, slag)] för raderna i notens avskrivningsblock som har
    ett slag (_klassa), utanfor är [(avsnitt, tabell, rad)] som heter som årets av- eller nedskrivningar men inte står i
    ett block. rader är notens rader i dokumentets ordning över alla dess tabeller.

    Ett block är raderna före en rad "Utgående (ackumulerade) avskrivningar" (eller nedskrivningar, av- och
    nedskrivningar, "Summa ackumulerade ...") och efter närmaste gränsrad ovanför (Ingående ..., Utgående ..., Summa,
    Redovisat värde). Blocket är fullt när gränsraden är "Ingående (ackumulerade) avskrivningar" eller motsvarande."""
    i_block, utanfor, segment, start = [], [], [], None

    def avsluta_utanfor():
        for x in segment:
            n = _namn(x[2]["text"])
            if ARETS_AV_UPPSKRIVET.match(n) and start and UTGAENDE.match(start):
                # "Årets avskrivningar på uppskrivet belopp" står ofta under utgående ackumulerade avskrivningar
                i_block.append((*x, "av"))
            elif ARETS_AV_UPPSKRIVET.match(n) and start and UPPSKRIVNINGSBLOCK.match(start):
                # Rad i ett block för uppskrivningar (Ingående uppskrivningar ... Utgående uppskrivningar): avskrivningen
                # på det uppskrivna beloppet är en kostnad i resultaträkningen och räknas med (issue #75, pilotfil).
                i_block.append((*x, "av"))
            elif ARETS_AV.match(n) or ARETS_NED.match(n) or ARETS_AVNED.match(n):
                utanfor.append(x)

    for a, t, r in rader:
        if r["typ"] != "belopp":
            continue  # rubriker och textrader varken bryter eller fyller ett block
        n = _namn(r["text"])
        if UTGAENDE.match(n):
            fullt = bool(start and INGAENDE.match(start))
            for sa, st, sr in segment:
                slag = _klassa(_namn(sr["text"]), fullt)
                if slag:
                    i_block.append((sa, st, sr, slag))
            segment, start = [], n
        elif GRANS.match(n):
            avsluta_utanfor()
            segment, start = [], n
        else:
            segment.append((a, t, r))
    avsluta_utanfor()
    return i_block, utanfor


def _rubrik(tabeller, nr):
    for a, t in tabeller:
        for n in a.get("noter", []):
            if str(n["nr"]) == str(nr):
                return n["rubrik"]
    return next((t.get("rubrik") for _, t in tabeller if t.get("rubrik")), f"Not {nr}")


def _uppraknat(x):
    return x[0] if len(x) == 1 else ", ".join(x[:-1]) + " och " + x[-1]


def _vilka(nummer):
    return f"not {nummer[0]}" if len(nummer) == 1 else f"noterna {_uppraknat(nummer)}"


def _kort_rubrik(rubrik, nr):
    """Notens rubrik utan "Not 7"."""
    return re.sub(rf"^not\s+{nr}\b\s*[.:–-]?\s*", "", rubrik or "", flags=re.I).strip() or f"not {nr}"


def _kort(n):
    return _kort_rubrik(n.rubrik, n.nr)


class _Not:
    """En anläggningsnot: raderna som räknas, och skälen till att den inte går att läsa (oavsett år)."""

    def __init__(self, nr, rubrik, rader, problem, hanvisad, enheter=None, aterford=()):
        self.nr, self.rubrik, self.rader, self.problem, self.hanvisad = nr, rubrik, rader, problem, hanvisad
        self.aterford = set(aterford)  # id() för rader som återför nedskrivningar: de minskar summan (issue #78)
        self.enheter = enheter or {}


def _enhet_via_namn(dokument, nr, rubrik, tabeller):
    """{tabellens id: gemensamt.Enhet} för en not som ingen rad hänvisar till med nummer (ingen notkolumn), när
    balansräkningen har en enda beloppsrad som heter som notens rubrik ("Not 3 Inventarier, verktyg och
    installationer" och raden Inventarier, verktyg och installationer). Enheten härleds då som i S4, ur notens
    summarader (Redovisat värde) mot den raden, båda åren; aldrig ur avskrivningarna som S10 sedan prövar. {} när
    ingen eller flera rader heter så."""
    nyckel = namnnyckel(_kort_rubrik(rubrik, nr))
    br = [(a, t, r) for a in dokument["avsnitt"] if a["typ"] == "balansrakning" for t in a["tabeller"]
          for r in t["rader"] if r["typ"] == "belopp" and namnnyckel(r["text"]) == nyckel]
    if len(br) != 1:
        return {}
    _, bt, brad = br[0]
    ar = dokumentets_ar(dokument)
    ut = {}
    for na, nt in tabeller:
        jamforelser = []
        for _, st, srad in noter_modul._summarader([(na, nt)], brad["text"])[1]:
            for artal, lage in ((ar, 0), (ar - 1 if ar else None, 1)):
                nk, bk = kolumn_for_ar(st, artal, lage), kolumn_for_ar(bt, artal, lage)
                if nk is not None and bk is not None:
                    jamforelser.append((srad, nk, brad, bt, bk))
        best = Enhet(dokument, flera_poster.notens_del(na, nr), nt, jamforelser, f"not {nr}", f"not {nr}:s text",
                     "balansräkningen", tecken_fritt=True)
        if best.enhet is not None:
            ut[nt["id"]] = best
    return ut


def _anlaggningsnoter(dokument, noter, spec, inkl_ned, med_ned=False):
    """[_Not] för noterna med rader för årets av- eller nedskrivningar. inkl_ned: resultaträkningens rad omfattar
    nedskrivningar (None när det inte finns någon rad: då räknas båda slagen som tecken på en anläggningsnot).
    med_ned: räkna årets nedskrivningar och återförda nedskrivningar med också när raden bara gäller avskrivningar
    (andra försöket när första avviker, issue #78)."""
    ut = []
    hanvisade = {nr for a in dokument["avsnitt"] if a["typ"] in ("resultatrakning", "balansrakning")
                 for t in a["tabeller"] for r in t["rader"] for nr in noter_modul.notnummer(r.get("not"))}
    for nr, tabeller in sorted(noter.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0):
        rubrik = _rubrik(tabeller, nr)
        if INTE_ANLAGGNING.search(normalisera_namn(rubrik)):
            continue
        i_block, utanfor = _notens_rader([(a, t, r) for a, t in tabeller for r in t["rader"]])
        if nr in spec:
            # Resultaträkningens avskrivningsrad hänvisar själv hit. Utan avskrivningsblock är noten en specifikation
            # av raden och prövas av S4; med ett block är den en anläggningsnot som andra.
            if not i_block:
                continue
            utanfor = []
        rader, problem, aterford = [], [], []
        for a, t, r, slag in i_block:
            if slag == "av" or (slag in ("ned", "avned") and (inkl_ned is not False or med_ned)):
                rader.append((a, t, r))
            elif slag == "aterford_ned" and med_ned:
                rader.append((a, t, r))
                aterford.append(id(r))
            elif slag == "avned":
                problem.append(f"raden {r['text']} i not {nr} omfattar också nedskrivningar, och resultaträkningens "
                               "rad gäller bara avskrivningar; beloppet går inte att dela")
            elif slag == "aterford_ned" and inkl_ned:
                problem.append(f"raden {r['text']} i not {nr} återför nedskrivningar; det går inte att säga om "
                               "resultaträkningens rad har räknat av dem")
            elif slag == "oklar":
                problem.append(f"raden {r['text']} i not {nr} talar om av- eller nedskrivningar men är ingen av de "
                               "kända raderna för årets avskrivningar; det går inte att säga vilken rad som är årets "
                               "avskrivning")
        for a, t, r in utanfor:
            problem.append(f"raden {r['text']} i not {nr} står inte mellan ingående och utgående ackumulerade "
                           "avskrivningar; det går inte att säga säkert att noten gäller en anläggningstillgång")
        if not rader and not problem:
            continue
        if LEASING.search(normalisera_namn(rubrik)):
            problem.insert(0, f"not {nr} ({_kort_rubrik(rubrik, nr)}) gäller leasing; det går inte att säga om dess avskrivningar redan "
                              "ingår i en annan anläggningsnot")
        via_namn = {} if nr in hanvisade else _enhet_via_namn(dokument, nr, rubrik, tabeller)
        ut.append(_Not(nr, rubrik, rader, problem, nr in hanvisade or bool(via_namn), via_namn, aterford))
    return ut


def _tabeller_utan_not(dokument):
    """Skäl för tabeller under Noter utan notnummer som har rader för årets avskrivningar."""
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] != "noter":
            continue
        for t in a["tabeller"]:
            if t.get("not"):
                continue
            i_block, utanfor = _notens_rader([(a, t, r) for r in t["rader"]])
            if any(s in ("av", "avned", "oklar") for *_, s in i_block) or utanfor:
                sida = next((r["sida"] for r in t["rader"]), None)
                ut.append(f"en tabell under Noter utan notrubrik (sida {sida}) har rader för årets avskrivningar; "
                          "det går inte att säga vilken not den hör till")
    return ut


def _med_enhet(v, enhet):
    return f"{formatera(v)} {enhet}" if enhet else f"{formatera(v)} (enheten går inte att fastställa)"


def _ett_ar(artal, lage, rr, inkl_ned, anl, enheter, extra, med_ned=False):
    """Kontrollen för ett år, eller None när varken resultaträkningen eller noterna har belopp det året."""
    a0, t0, r0, _ = rr[0]
    ki0 = kolumn_for_ar(t0, artal, lage)
    rr_celler = [(a, t, r, kolumn_for_ar(t, artal, lage)) for a, t, r, _ in rr]
    rr_celler = [(a, t, r, ki, cell(r, ki) if ki is not None else ("tom",)) for a, t, r, ki in rr_celler]
    e_rr = t0.get("enhet") or "kr"
    f_rr = faktor(e_rr)
    vad = "årets av- och nedskrivningar" if inkl_ned else "årets avskrivningar"
    if med_ned:
        vad = "årets av- och nedskrivningar efter återförda nedskrivningar"
    nummer = [n.nr for n in anl]
    namn_rr = _uppraknat([r["text"] for _, _, r, _ in rr])
    text = f"{namn_rr} mot summan av {vad} i {_vilka(nummer)}"

    # noterna
    skal, lasta, delar, okand_enhet = list(extra), [], [], []
    for n in anl:
        skal.extend(n.problem)
        for a, t, r in n.rader:
            nk = kolumn_for_ar(t, artal, lage)
            if nk is None:
                skal.append(f"not {n.nr} har ingen kolumn för {artal}")
                continue
            c = cell(r, nk)
            if c[0] == "tom":
                continue
            if c[0] == "osaker":
                skal.append(f"beloppet på raden {r['text']} i not {n.nr} kunde inte läsas säkert")
                continue
            best = n.enheter.get(t["id"]) or enheter.get(t["id"])
            enhet = best.enhet if best is not None else (t.get("enhet") or "kr")
            if enhet is None:
                okand_enhet.append(n.nr)
                skal.append(best.orsak(None if n.hanvisad else "ingen rad i resultat- eller balansräkningen hänvisar "
                                                               "till noten, så enheten går inte att härleda ur beloppen"))
            lasta.append((n, r, -abs(c[1]) if id(r) in n.aterford else abs(c[1]), enhet))
            delar.append([t["id"], r["nr"], nk])
    if all(c[0] == "tom" for *_, c in rr_celler) and not any(v for _, _, v, _ in lasta) and not skal:
        return None
    if ki0 is None or rr_celler[0][4][0] == "tom":
        if not any(v for _, _, v, _ in lasta):
            return None
        n, r, _, _ = lasta[0]
        t = next(t for _, t, x in n.rader if x is r)
        a = next(a for a, _, x in n.rader if x is r)
        return dict(post("S10", a, t, r, delar[0][2], text=f"{r['text']} i not {n.nr} mot {namn_rr}"),
                    status="kan_ej_kontrolleras",
                    orsak=f"{namn_rr} i resultaträkningen har inget belopp för {artal}, men {_vilka(nummer)} har "
                          f"{vad} det året")
    if any(c[0] == "osaker" for *_, c in rr_celler):
        p = post("S10", a0, t0, r0, ki0, text=text)
        return dict(p, status="kan_ej_kontrolleras", orsak="beloppet i resultaträkningen kunde inte läsas säkert")
    angivet = sum(c[1] for *_, c in rr_celler if c[0] == "varde")
    tecken = -1 if angivet < 0 else 1
    rr_kr = abs(angivet) * f_rr
    delar += [[t["id"], r["nr"], ki] for _, t, r, ki, c in rr_celler[1:] if c[0] == "varde"]

    kanda = [(n, r, v, e) for n, r, v, e in lasta if e is not None]
    summa_kr = sum(v * faktor(e) for _, _, v, e in kanda)
    golv_kr = summa_kr + sum(v for _, _, v, e in lasta if e is None)
    tol_kr = 0
    for nr in dict.fromkeys(n.nr for n, _, _, _ in lasta):
        f = max([faktor(e) for n, _, _, e in lasta if n.nr == nr] + [f_rr])
        tol_kr += f if f > 1 else 0

    def visat(v_kr):
        x = v_kr / f_rr
        return tecken * (int(x) if float(x).is_integer() else int(round(x)))

    delmening = "; ".join(f"not {n.nr} {_kort(n)}: {r['text']} "
                          f"{_med_enhet(v, e)}" for n, r, v, e in lasta)
    if okand_enhet:
        summan = f"summan går inte att räkna utan enheten i {_vilka(list(dict.fromkeys(okand_enhet)))}"
    else:
        summan = f"summa {formatera(summa_kr)} kr" if lasta else "inga belopp"
    anm = f"summerat: {delmening or 'inga belopp'}; {summan}" + (f" = {formatera(summa_kr / f_rr)} {e_rr}"
                                                                   if f_rr > 1 and lasta and not okand_enhet else "")
    if med_ned:
        anm = ("stämmer först när årets nedskrivningar och återförda nedskrivningar i samma noter räknas med "
               f"(återförda nedskrivningar minskar summan); {anm}")
    if len(rr) > 1:
        anm = f"resultaträkningen har {len(rr)} rader för avskrivningar, som räknades ihop: {namn_rr}; {anm}"
    p = post("S10", a0, t0, r0, ki0, text=text, delar=delar, jamfort_med="anläggningsnoterna", angivet=angivet,
             anmarkning=anm)
    enheter_noter = sorted({e for _, _, _, e in lasta if e and e != e_rr})
    if enheter_noter:
        p["enhetsbyte"] = f"{e_rr} mot {' och '.join(enheter_noter)}"

    if skal:
        if golv_kr - tol_kr > rr_kr:
            beraknat = visat(golv_kr)
            orsak = (f"{'; '.join(dict.fromkeys(skal))}; men redan {_vilka(list(dict.fromkeys(n.nr for n, *_ in lasta)))}"
                     f", som går att läsa, har tillsammans minst {formatera(golv_kr)} kr"
                     + (" (med varje not vars enhet inte går att fastställa läst i kr)" if okand_enhet else "")
                     + f", mer än {namn_rr} ({formatera(abs(angivet))} {e_rr}), och alltså i varje enhet noterna kan "
                       "stå i; ingen tolkning kan få summan att stämma")
            return dict(p, status="avviker", beraknat=beraknat, differens=angivet - beraknat, orsak=orsak)
        return dict(p, status="kan_ej_kontrolleras", orsak="; ".join(dict.fromkeys(skal)))
    beraknat = visat(summa_kr)
    ok = abs(summa_kr - rr_kr) <= tol_kr + 1e-9
    p = dict(p, status="stammer" if ok else "avviker", beraknat=beraknat, differens=angivet - beraknat)
    if ok and summa_kr != rr_kr:
        p["avrundning"] = True
    if not ok:
        p["orsak"] = (f"{vad} i {_vilka(nummer)} är tillsammans {formatera(summa_kr)} kr, {namn_rr} i "
                      f"resultaträkningen {formatera(abs(angivet))} {e_rr}")
    return p


def kontrollera(dokument):
    if _ar_koncern(dokument):
        return []  # koncernredovisning ligger utanför version 1; noterna har koncernens och moderbolagets kolumner
    ar = dokumentets_ar(dokument)
    fg = ar - 1 if ar else None
    _, _, noter, _, flera, samlade = noter_modul._underlag(dokument)
    enheter = noter_modul._notens_enheter(dokument, ar, fg, noter, flera, samlade)
    rr = _rr_rader(dokument)
    spec = {nr for _, _, r, _ in rr for nr in noter_modul.notnummer(r.get("not"))}
    inkl_ned = rr[0][3] if rr else None
    anl = _anlaggningsnoter(dokument, noter, spec, inkl_ned)
    extra = _tabeller_utan_not(dokument)
    anl_ned = None
    if inkl_ned is False:
        alt = _anlaggningsnoter(dokument, noter, spec, inkl_ned, med_ned=True)
        if any(len(n.rader) > len(m.rader) for n, m in zip(alt, anl)):
            anl_ned = alt
    ut = []

    if not rr:
        if not anl or _funktionsindelad(dokument):
            return []  # ingenting att jämföra, eller avskrivningarna ligger i funktionerna
        finns_rr = any(a["typ"] == "resultatrakning" for a in dokument["avsnitt"])
        varfor = ("resultaträkningen har ingen rad för avskrivningar att jämföra med" if finns_rr else
                  "årsredovisningen har ingen resultaträkning som går att läsa, och alltså ingen rad för avskrivningar "
                  "att jämföra med")
        n = next((n for n in anl if n.rader), None)
        if n is None:
            return []
        a, t, r = n.rader[0]
        for artal, lage in ((ar, 0), (fg, 1)):
            ki = kolumn_for_ar(t, artal, lage)
            if ki is None or cell(r, ki)[0] == "tom":
                continue
            ut.append(dict(post("S10", a, t, r, ki, text=f"{r['text']} i not {n.nr} mot resultaträkningen"),
                           status="kan_ej_kontrolleras",
                           orsak=f"{_vilka([x.nr for x in anl])} har rader för årets avskrivningar, men {varfor}"))
        return ut

    a0, t0, r0, _ = rr[0]
    if len(rr) > 1:
        namn = [_namn(r["text"]) for _, _, r, _ in rr]
        fel = None
        if len(set(namn)) < len(namn):
            fel = (f"resultaträkningen har flera rader som heter {r0['text']}; det går inte att säga vilken som ska "
                   "jämföras med noterna")
        elif len({x[3] for x in rr}) > 1:
            fel = ("resultaträkningen har flera rader för avskrivningar, och bara en av dem omfattar nedskrivningar; "
                   "det går inte att säga vilka nedskrivningar i noterna som hör till vilken rad")
        elif len({(t.get("enhet") or "kr") for _, t, _, _ in rr}) > 1:
            fel = "resultaträkningens rader för avskrivningar står i olika enheter"
        if fel:
            for artal, lage in ((ar, 0), (fg, 1)):
                ki = kolumn_for_ar(t0, artal, lage)
                if ki is not None and cell(r0, ki)[0] != "tom":
                    ut.append(dict(post("S10", a0, t0, r0, ki), status="kan_ej_kontrolleras", orsak=fel))
            return ut

    if not anl:
        for artal, lage in ((ar, 0), (fg, 1)):
            ki = kolumn_for_ar(t0, artal, lage)
            c = cell(r0, ki) if ki is not None else ("tom",)
            if c[0] == "tom" or (c[0] == "varde" and c[1] == 0):
                continue
            ut.append(dict(post("S10", a0, t0, r0, ki, text=f"{r0['text']} mot årets avskrivningar i noterna"),
                           status="kan_ej_kontrolleras",
                           orsak="resultaträkningen har en rad för avskrivningar, men ingen not visar årets "
                                 "avskrivningar för en immateriell eller materiell anläggningstillgång"))
        return ut

    for artal, lage in ((ar, 0), (fg, 1)):
        p = _ett_ar(artal, lage, rr, inkl_ned, anl, enheter, extra)
        if p is not None and p["status"] == "avviker" and anl_ned is not None:
            # Issue #78: stämmer raden först med årets nedskrivningar och återförda nedskrivningar i samma noter
            # räknas de med; annars avviker den som förut, med beräkningen utan nedskrivningar.
            p2 = _ett_ar(artal, lage, rr, inkl_ned, anl_ned, enheter, extra, med_ned=True)
            if p2 is not None and p2["status"] == "stammer":
                p = p2
        if p is not None:
            ut.append(p)
    return ut
