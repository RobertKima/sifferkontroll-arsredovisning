# Källa för hur en summas rader hittas: granskningsstod-arsredovisning 0.5.34,
# skills/k2-granskning/scripts/summakontroll.py (kontrollera_tabell, _summera, SATT). Ändrat: körs på dokument/1
# i stället för bildavläsningens sidor; rubriken med samma namn ("Kortfristiga fordringar" ... "Summa kortfristiga
# fordringar") avgränsar summan när beloppen inte gör det; svaga summanamn (Årets resultat, Utgående ...) räknas som
# poster när inga rader ovanför ger beloppet; ingen misstanke om fellästa siffror (behövs bara för skannade sidor).
"""S1: varje summarad är lika med summan av raderna den omfattar, kolumn för kolumn.

Vilka rader en summa omfattar tas ur tabellen själv, aldrig ur en mall: de närmast föregående raderna och
delsummorna vars summa stämmer i flest kolumner. Stämmer ingen följd i någon kolumn används rubriken med samma namn
som summan. Finns inte heller den kan summan inte kontrolleras, och det sägs.

Beloppen räknas som de står tryckta (plus), som absolutbelopp, eller som första raden minus resten (kostnader utan
minustecken). I tkr och mkr godtas den avrundningsdifferens som raderna kan ge: en enhet för två
och tre rader, två för fyra och fem (gemensamt.summatolerans).
"""
import re

from ..belopp import normalisera_namn
from .gemensamt import summatolerans

# Sätten prövas i den här ordningen. "namn": beloppen saknar minustecken, och raderna vars namn säger att de är
# kostnader (kostnad, skatt, avskrivning, nedskrivning, förlust) dras av medan övriga läggs till. Förutbetalda och
# upplupna kostnader är balansposter och inga kostnader (issue #74), och sättet "namn" prövas bara där kostnader står
# som rader: i resultaträkningen och noterna (NAMN_AVSNITT).
SATT = ("plus", "absolut", "minus", "namn")
# I balansräkningen är Årets resultat alltid en post under Fritt eget kapital, aldrig en summa av raden ovanför.
# Räknades den som summa (Balanserat resultat lika stort som Årets resultat, eller med motsatt tecken) togs
# Balanserat resultat bort ur stacken och Summa fritt eget kapital prövades mot Årets resultat ensamt (issue #81).
ARETS_RESULTAT = re.compile(r"^(?:årets|periodens) (?:resultat|vinst|förlust)$")
# Skatt på årets resultat är en post i resultaträkningen och en summa (aktuell plus uppskjuten skatt) bara i
# skattenoten, där också avstämningen slutar i Redovisad skattekostnad. I noterna prövas namnen som svaga summor.
# "Likvida medel i kassaflödesanalysen" sist i noten Likvida medel är notens summa (issue #117).
LIKVIDA_SUMMA = re.compile(r"^likvida medel(?: (?:i|enligt) kassaflödesanalysen)?$")
BARA_NOTSUMMA = re.compile(r"^(?:skatt på (?:årets|periodens) resultat|redovisad (?:effektiv )?skatt(?:ekostnad)?)$"
                           r"|" + LIKVIDA_SUMMA.pattern)
KOSTNAD = re.compile(r"(?<!förutbetalda )(?<!upplupna )kostnad|skatt på|skatt\b|avskrivning|nedskrivning|förlust")
NAMN_AVSNITT = ("resultatrakning", "noter")


def notens_tabeller(tabeller, t):
    """De tabeller som hör till samma not som tabellen t, i ordning. En ny kolumnrubrik mitt i noten ger en tabell utan
    notnummer (se _ny_tabell); en upprepad notrubrik efter sidbrytning ger en tabell med samma notnummer. Båda hör till
    noten. Noten tar slut vid en tabell med ett annat notnummer."""
    i = next(n for n, x in enumerate(tabeller) if x is t)
    nr = next((str(x["not"]) for x in reversed(tabeller[:i + 1]) if x.get("not")), None)
    lo = i
    for n in range(i - 1, -1, -1):
        om = tabeller[n].get("not")
        if om and str(om) != nr:
            break
        if om:
            lo = n
    hi = i + 1
    while hi < len(tabeller) and not (tabeller[hi].get("not") and str(tabeller[hi]["not"]) != nr):
        hi += 1
    return tabeller[lo:hi]


def _cell(rad, ki):
    """("tom",) | ("osaker",) | ("varde", tal).

    En rad med ett belopp som inte gick att placera säkert kan ha det beloppet i vilken kolumn som helst. Kolumnen
    är då inte tom utan osäker, så att en summa aldrig räknas utan ett belopp som står på raden (pilotfynd: två
    falska avvikelser i eget kapital-tabellen när raden Årets resultat stod förskjuten)."""
    for c in rad.get("celler", []):
        if c["kolumn"] == ki:
            if c["osaker"] or c["varde"] is None:
                return ("osaker",)
            return ("varde", c["varde"])
    if any(c["osaker"] for c in rad.get("celler", [])):
        return ("osaker",)
    return ("tom",)


def _tal(c):
    return c[1] if c[0] == "varde" else 0


def _termer(satt, summa, poster, etiketter):
    """Raderna som de räknas på sättet satt, med samma tecken som summaraden när sättet bortser från tecken.
    None när sättet inte går att använda för de här raderna."""
    if satt == "plus":
        return list(poster)
    if satt == "absolut":
        return [-abs(x) if summa < 0 else abs(x) for x in poster]
    if satt == "minus":
        return [poster[0]] + [-abs(x) for x in poster[1:]] if len(poster) >= 2 else None
    kostnad = [bool(KOSTNAD.search(normalisera_namn(e))) for e in etiketter]
    if all(kostnad) or not any(kostnad):
        return None  # samma som absolut
    return [-abs(x) if k else abs(x) for x, k in zip(poster, kostnad)]


def _berakna(satt, summa, poster, etiketter):
    t = _termer(satt, summa, poster, etiketter)
    return None if t is None else sum(t)


def _decimaltabell(tabell):
    return any(isinstance(c["varde"], float) and not float(c["varde"]).is_integer()
               for r in tabell["rader"] for c in r.get("celler", []) if c["varde"] is not None)


def _tolerans(tabell):
    return 1 if tabell.get("enhet") in ("tkr", "mkr") else 0


def _bytt_tecken(satt, summa, poster, etiketter):
    """Index (i poster) för raderna vars tecken sättet satt byter."""
    t = _termer(satt, summa, poster, etiketter) or poster
    return [j for j, (x, y) in enumerate(zip(poster, t)) if x != y]


def _stammer_i(rader, r, idx, satt, nk, tol):
    """Antal kolumner där raderna idx med sättet satt ger summaradens belopp."""
    n = 0
    for ki in range(nk):
        s = _cell(r, ki)
        cells = [_cell(rader[i], ki) for i in idx]
        if s[0] != "varde" or any(c[0] == "osaker" for c in cells) or all(c[0] == "tom" for c in cells):
            continue
        b = _berakna(satt, s[1], [_tal(c) for c in cells], [rader[i]["text"] for i in idx])
        if b is not None and abs(s[1] - b) <= summatolerans(tol, len(idx)):
            n += 1
    return n


def _ankare(rubriker, text, stack_len):
    """Antal rader i stacken efter rubriken med samma namn som summan ("Summa kortfristiga fordringar" ->
    "Kortfristiga fordringar"), eller None."""
    n = normalisera_namn(text)
    for prefix in ("summa ", "s a ", "totalt ", "total "):
        if n.startswith(prefix):
            namn = n[len(prefix):]
            break
    else:
        return None
    for rubrik, langd in reversed(rubriker):
        if rubrik == namn and langd < stack_len:
            return stack_len - langd
    return None


def _envardes(rader, ri, stack, fortsatter=False):
    """True när raden ri är en summarad utan text eller "Summa ..." som står direkt under tabellens enda rad
    (issue #90): en envärdesnot med en rad och en summarad utan text under. En rad med eget namn under
    den enda raden, eller en rad med en rubrik emellan, är ingen sådan summa."""
    r = rader[ri]
    if not (len(stack) == 1 and stack[-1] == ri - 1):
        return False
    if r.get("summaord") == "stark":
        return True
    if LIKVIDA_SUMMA.match(normalisera_namn(r["text"])):
        return True  # "Likvida medel i kassaflödesanalysen" under notens enda rad (issue #117)
    # En rad utan text är bara en summa när inget belopp följer efter den; annars är den en post vars namn
    # gick förlorat, och en Summa längre ner summerar den (som förut), också i en senare tabell i noten (fortsatter).
    return (not r["text"].strip() and bool(r.get("summaord")) and not fortsatter
            and not any(x["typ"] == "belopp" for x in rader[ri + 1:]))


def _utgaende_av_ingaende(rader, ri, stack):
    """True när raden ri är "Utgående X" och den enda raden den summerar är "Ingående X" för samma X: ett värde som
    inte har ändrats under året (ingående och utgående anskaffningsvärden utan inköp eller försäljningar)."""
    from .ingaende import _slag  # här och inte överst: ingaende läser in moduler som läser in den här
    ing, utg = _slag(rader[stack[-1]]["text"]), _slag(rader[ri]["text"])
    return bool(ing and utg and ing[0] == "ing" and utg[0] == "utg" and ing[1] == utg[1])


def kontrollera_tabell(avsnitt, tabell, kontroll="S1", enradig=False, fortsatter=False):
    """Summakontrollen för en tabell. Med enradig (S5, en nots första tabell, issue #47) prövas en Summa-rad som har
    en enda rad ovanför sig mot den raden också när de inte stämmer i någon kolumn: summan kan då inte vara något
    annat än raden, och den avviker. Detsamma gäller en summarad utan text direkt under notens enda rad (issue #90).
    Fortsätter noten i en senare tabell med belopp (fortsatter) räknas en rad utan text inte som en sådan summa: den kan
    vara en post, och Summan står då i den senare tabellen.
    Utan enradig kan en sådan summa inte kontrolleras (raderna den summerar kan stå utanför tabellen).

    Rubriken med samma namn som summan ("Fordringar" ... "Summa fordringar") avgränsar raderna: rader ovanför den
    räknas inte med. En summarad stäms av med samma rader och samma sätt i alla kolumner, den följd som stämmer i
    flest kolumner; de kolumner där den inte stämmer avviker (issue #74). Stämmer flera följder i lika många
    kolumner väljs raderna under närmaste rubrik om de är en av följderna, annars den längsta. En summa som stämmer bara när tecknet byts
    på någon rad får en anmärkning som säger vilka rader."""
    if _decimaltabell(tabell):
        return []
    rader = tabell["rader"]
    nk = len(tabell["kolumner"])
    tol = _tolerans(tabell)
    namn = {k["index"]: k["namn"] for k in tabell["kolumner"]}
    satten = SATT if avsnitt["typ"] in NAMN_AVSNITT else tuple(x for x in SATT if x != "namn")
    stack, rubriker, ut = [], [], []
    summor = set()  # radindex för rader som själva kontrollerats som summor
    felaktiga = {}  # (radindex, kolumn) -> beräknat värde för summor som avviker
    for ri, r in enumerate(rader):
        if r["typ"] == "rubrik":
            rubriker.append((normalisera_namn(r["text"]), len(stack)))
            continue
        notsumma = avsnitt["typ"] == "noter" and bool(BARA_NOTSUMMA.match(normalisera_namn(r["text"])))
        if not r.get("summaord") and not notsumma:
            stack.append(ri)
            continue
        if avsnitt["typ"] == "balansrakning" and ARETS_RESULTAT.match(normalisera_namn(r["text"])):
            stack.append(ri)
            continue
        ankare = _ankare(rubriker, r["text"], len(stack)) if r.get("summaord") == "stark" else None
        alternativ = []
        for m in range(1, (ankare or len(stack)) + 1):
            idx = stack[-m:]
            for satt in satten:
                if satt in ("minus", "namn") and m < 2:
                    continue
                n = _stammer_i(rader, r, idx, satt, nk, tol)
                if n:
                    alternativ.append((n, m, satt))
        valda = []
        if alternativ:
            hogst = max(a[0] for a in alternativ)
            basta = [(m, satt) for n, m, satt in alternativ if n == hogst]
            bas = min(SATT.index(satt) for _, satt in basta)
            basta = [a for a in basta if SATT.index(a[1]) == bas]
            if ankare is not None and (ankare, SATT[bas]) in basta:
                m, satt = ankare, SATT[bas]
            else:
                m, satt = max(basta)
                # Stämmer flera följder i lika många kolumner, och en av dem är just raderna under närmaste rubrik,
                # är det den summan avser (pilotfynd 2026-12-16: delsumman för de finansiella posterna var 1 kr
                # fel i jämförelseåret, prövades med Rörelseresultat ovanför rubriken och gav differensen 4 999,
                # och Resultat efter finansiella poster fick följdfelet -5 000).
                under_rubrik = len(stack) - rubriker[-1][1] if rubriker else 0
                if len(basta) > 1 and (under_rubrik, SATT[bas]) in basta:
                    m, satt = under_rubrik, SATT[bas]
            valda = [(m, satt)]
            grund = "rader"
        elif ankare is not None:
            m, satt = ankare, "plus"
            valda = [(m, satt)]
            grund = "rubrik"
        elif enradig and len(stack) == 1 and (r.get("summaord") == "stark" or _envardes(rader, ri, stack, fortsatter)):
            m, satt = 1, "plus"
            valda = [(m, satt)]
            grund = "enda rad"
        elif r["summaord"] == "svag" or notsumma:
            stack.append(ri)  # namnet kan vara en post (t.ex. Årets resultat i balansräkningen)
            continue
        else:
            m = None
        for c in r.get("celler", []):
            ki = c["kolumn"]
            k = {"kontroll": kontroll, "avsnitt": avsnitt["id"], "avsnittstyp": avsnitt["typ"], "tabell": tabell["id"],
                 "rad": r["nr"], "sida": r["sida"], "text": r["text"], "kolumn": ki, "kolumnnamn": namn.get(ki),
                 "angivet": c["varde"]}
            s = _cell(r, ki)
            if s[0] == "osaker":
                ut.append(dict(k, status="kan_ej_kontrolleras", orsak="summans belopp kunde inte läsas säkert"))
                continue
            if m is None:
                ut.append(dict(k, status="kan_ej_kontrolleras",
                               orsak="inga rader ovanför ger summan, och ingen rubrik avgränsar den"))
                continue
            if grund == "enda rad" and _cell(rader[stack[-1]], ki)[0] == "tom":
                ut.append(dict(k, status="kan_ej_kontrolleras", rader=[rader[stack[-1]]["nr"]],
                               orsak="raden ovanför summan har inget belopp i kolumnen"))
                continue
            resultat = None
            for am, asatt in valda:
                idx = stack[-am:]
                cells = [_cell(rader[i], ki) for i in idx]
                if any(x[0] == "osaker" for x in cells):
                    continue
                beraknat = _berakna(asatt, s[1], [_tal(x) for x in cells], [rader[i]["text"] for i in idx])
                if beraknat is None:
                    continue
                diff = s[1] - beraknat
                info = {"rader": [rader[i]["nr"] for i in idx], "satt": asatt, "grund": grund,
                        "beraknat": beraknat, "differens": diff}
                if abs(diff) <= summatolerans(tol, am):
                    resultat = dict(k, status="stammer", avrundning=bool(diff), **info)
                    bytt = _bytt_tecken(asatt, s[1], [_tal(x) for x in cells], [rader[i]["text"] for i in idx])
                    if bytt:
                        resultat["anmarkning"] = ("stämmer när tecknet byts på " +
                                                  ", ".join(repr(rader[idx[j]]["text"]) for j in bytt))
                    break
                # Följdfel: en delsumma i summan avviker själv. Stämmer summan med delsummans beräknade värde är
                # felet redan rapporterat på delsumman och upprepas inte här.
                rattade = [(i, felaktiga[(i, ki)]) for i in idx if (i, ki) in felaktiga]
                if rattade and asatt == "plus":
                    nytt = beraknat + sum(b - _tal(_cell(rader[i], ki)) for i, b in rattade)
                    if abs(s[1] - nytt) <= summatolerans(tol, am):
                        resultat = dict(k, status="stammer", avrundning=bool(s[1] - nytt), **info,
                                        foljd_av=[rader[i]["nr"] for i, _ in rattade],
                                        anmarkning="stämmer när " + ", ".join(repr(rader[i]["text"]) for i, _ in rattade)
                                        + " räknas om")
                        resultat["beraknat"], resultat["differens"] = nytt, s[1] - nytt
                        break
                if resultat is None and (am, asatt) == (m, satt):
                    resultat = dict(k, status="avviker", **info)
                    if grund == "enda rad":
                        resultat["anmarkning"] = ("noten har en enda rad ovanför summan, och summan ska vara lika "
                                                  "med den")
            if resultat is None:
                ut.append(dict(k, status="kan_ej_kontrolleras", orsak="en rad i summan kunde inte läsas säkert",
                               rader=[rader[i]["nr"] for i in stack[-m:]]))
            elif (kontroll == "S5" and resultat["status"] == "stammer" and len(resultat["rader"]) == 1
                  and stack[-1] not in summor and not (enradig and _envardes(rader, ri, stack, fortsatter))
                  and not _utgaende_av_ingaende(rader, ri, stack)):
                # En not med en enda post: summan upprepar bara raden och stämmer av ingenting (issue #1). Ingen
                # post, så att beloppen inte blir gröna av den; en kontroll mot räkningen (S4) får avgöra. Undantag
                # (issue #90): en summarad utan text eller "Summa ..." direkt under notens enda rad. Den prövas, men
                # en summa med en enda term gör inte beloppen gröna av sig själv (kontroller._enda_term): de blir
                # bara i summa, och gröna först när raden är prövad på annat sätt (S8 i jämförelsekolumnen).
                # Undantag (pilotfynd 2026-12-18): "Utgående X" direkt efter "Ingående X" utan förändring under året.
                # Raden prövas som summa av den enda raden; den blir grön när den ingående raden är prövad på annat
                # sätt (S11 mot jämförelsekolumnen eller fjolåret), annars bara i summa, som andra summor av en rad.
                continue
            else:
                ut.append(resultat)
                if resultat["status"] == "avviker" and resultat["satt"] == "plus":
                    felaktiga[(ri, ki)] = resultat["beraknat"]
        if m is not None:
            del stack[-m:]
            summor.add(ri)
        stack.append(ri)
    return [_med_namn(k, rader) for k in ut]


def _med_namn(k, rader):
    """En summarad utan text får en text med raderna den summerar, så att rapporten inte säger "Summa – ." (issue
    #119): "Delsumma utan namn (Övriga ränteintäkter … Räntekostnader)"."""
    if k["text"].strip():
        return k
    nr = {r["nr"]: r for r in rader}
    namn = [nr[i]["text"].strip() for i in k.get("rader", []) if i in nr and nr[i]["text"].strip()]
    if not namn:
        return dict(k, text="Delsumma utan namn")
    vilka = namn[0] if len(namn) == 1 else f"{namn[0]} … {namn[-1]}"
    return dict(k, text=f"Delsumma utan namn ({vilka})")


def kontrollera(dokument):
    ut = []
    for a in dokument["avsnitt"]:
        if not a.get("kontrolleras") or a["typ"] in ("flerarsoversikt", "noter", "resultatdisposition"):
            continue  # flerårsöversikten summeras inte (S6); noternas summor är S5, dispositionens S7
        for t in a["tabeller"]:
            ut.extend(kontrollera_tabell(a, t))
    return ut
