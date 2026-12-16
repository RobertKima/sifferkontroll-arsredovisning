"""Konverteringsmotorn: en inläst årsredovisning till formatet dokument/1.

Motorn läser av det som står och i den ordning det står. Den avgör
- vilken del av årsredovisningen varje rad hör till, utifrån dokumentets egna rubriker,
- vilka tabeller delen har och vilka kolumner tabellen har, utifrån var beloppen står på raden,
- vad varje rad är: rubrik, rad med belopp eller löptext, och om den har ett notnummer.

Ingen uppställningsmall används och ingen rad flyttas. En rad vars belopp inte går att tolka säkert får osaker,
och motorn skriver en varning. Formatet beskrivs i docs/dokument-1.md.
"""
import re
from collections import defaultdict
from itertools import combinations

from ..belopp import normalisera_namn
from ..namn import ar_dispositionsrubrik
from .avsnitt import TABELLDELAR, ar_beslutsrad, ar_ort_och_datum, ar_principnot, avsnittstyp, notrubrik
from .rader import ETIKETT_I_HUVUD, HUVUD_INDRAG, Falt, Rad, ar_kolumnhuvud, tolka_rad
from .underskrifter import avbryt

SCHEMA = "dokument/1"
KLUSTERGRANS = 3  # tecken: högerkanter närmare än så är samma kolumn
SAMMANSLAGNING = 12  # tecken: kolumner som aldrig står på samma rad och ligger så nära är samma kolumn

ARTAL = re.compile(r"(19|20)\d\d")
STARKA_SUMMOR = re.compile(r"^(?:summa|s a|totalt|totala|total)\b")
SVAGA_SUMMOR = re.compile(
    r"^(?:rörelseresultat|bruttoresultat|bruttovinst|resultat (?:efter|före)\b"
    r"|(?:årets|periodens) (?:resultat|vinst|förlust)$|driftnetto$|förvaltningsresultat$"
    r"|utgående\b|redovisat värde|redovisade värden|bokfört värde|bokförda värden|belopp vid årets utgång"
    r"|vid årets utgång|.*vid (?:årets|periodens) slut$|årets kassaflöde|periodens kassaflöde|kassaflöde från"
    r"|summa"
    r"|(?:eget kapital|belopp|balans)(?: per| den| vid)? (?:19|20)\d\d \d\d \d\d$)")  # "Eget kapital 2026-12-31" (#40)


def summaord(etikett):
    """"stark" när raden kallar sig summa (Summa, Totalt), "svag" när namnet brukar vara en summa men också kan vara
    en post (Årets resultat, Utgående ..., Redovisat värde), annars None. Sifferkontrollen avgör resten."""
    n = normalisera_namn(etikett)
    if not n:
        return "svag"  # summarad utan text under raderna ("7 616" i en not); är den ingen summa blir den en post
    if STARKA_SUMMOR.match(n):
        return "stark"
    if SVAGA_SUMMOR.match(n):
        return "svag"
    return None


# ---------- enhet och metadata ----------

def enhet(text):
    t = (text or "").lower()
    if re.search(r"(?<![a-zåäö])(?:tkr|ksek|tsek|kkr|tusen(?:tal|tals)? kronor)(?![a-zåäö])", t):
        return "tkr"
    if re.search(r"(?<![a-zåäö])(?:mkr|msek|miljoner kronor)(?![a-zåäö])", t):
        return "mkr"
    if re.search(r"belopp i (?:hela )?(?:kr|kronor|sek)\b|\((?:kr|kronor|sek)\)|^(?:kr|sek|kronor)$", t.strip()):
        return "kr"
    return None


_ENHET_I_TEXTEN = re.compile(r"belopp[^.]{0,100}?(tusen(?:tal|tals)? kronor|\(tkr\)|\btkr\b|\bksek\b"
                             r"|miljoner kronor|\bmkr\b|hela kronor|\(kr\)|kronor \(sek\)|\bkronor\b)", re.I)
RAKNINGAR = {"resultatrakning", "balansrakning"}


def _dokumentets_enhet(delar):
    """Dokumentets enhet, som tabeller utan egen enhet ärver. delar är [(avsnitt, tabeller)].

    En enhetsrad som hör till en del blir inte dokumentets enhet (issue #106): flerårsöversikten kan stå i tkr i en
    årsredovisning i hela kronor. Enheten tas därför i den här ordningen:
    1. Den enhet som räkningarna (resultat- och balansräkningen) själva anger vid sina tabeller (källa `tabell` eller
       `avsnitt`), när de anger en. En enhet som bara kan läsas ur raders enhetsfält ("Resultat per aktie   kr   2,35")
       räknas inte: den får inte gå före en enhetsmening.
    2. Den första enhetsangivelsen i texten utanför flerårsöversiktens tabeller ("Om inte annat anges redovisas alla
       belopp i tusentals kronor", "Belopp i kr"). Löptext i flerårsöversiktens del räknas med.
    3. Annars kronor: dokumentet blir inte tkr på en gissning."""
    rakningar = {e for a, tabeller in delar if a["typ"] in RAKNINGAR for t in tabeller
                 for e, kalla in [_tabellens_enhet(t, a, None)] if kalla in ("tabell", "avsnitt")}
    if len(rakningar) == 1:
        return rakningar.pop()
    rader = []
    for a, tabeller in delar:
        # I flerårsöversikten hör tabellernas rader och enhetsraderna till tabellerna, inte till dokumentet.
        undan = {id(x) for t in tabeller for x in t["huvud"] + t["fore"] + t.get("huvud_upprepat", [])
                 + [x for x in t["rader"] if x.beloppsfalt]} if a["typ"] == "flerarsoversikt" else set()
        rader += [r for _, r in a["rader"] if id(r) not in undan
                  and not (a["typ"] == "flerarsoversikt" and _bara_enhet(r.etikett))]
    text = " ".join(" ".join(r.ra.split()) for r in rader)
    m = _ENHET_I_TEXTEN.search(text)
    return (enhet(m.group(1)) or "kr") if m else "kr"


_INTE_NAMN = re.compile(r"(?:räkenskapsår|perioden?\b|tiden\b)|[\d\s\-–—/.:]*$", re.I)


def _ar_namn(s):
    """Kan texten vara ett bolagsnamn? Inte en period ("räkenskapsåret 2025", "perioden …"), inte bara ett årtal
    eller ett datumspann, och inte ett organisationsnummer."""
    s = s.strip()
    return bool(re.search(r"[a-zåäö]", s, re.I)) and not _INTE_NAMN.match(s) and not re.search(r"\d{6}-\d{4}", s)


def _namn_ur_sidhuvud(sidhuvuden):
    """Första sidhuvudet som kan vara ett bolagsnamn: bokstäver, inget organisationsnummer, och inte "Årsredovisning
    …" eller en period. Det är det upprepade sidhuvudet som inläsningen tog bort."""
    for h in sidhuvuden or ():
        h = re.sub(r"\s+", " ", re.sub(r"\s{3,}.*$", "", h.strip())).strip()  # det som står till höger är sidnummer m.m.
        h = re.sub(r"\s+sida\s+\d+(?:\s*(?:av|/)\s*\d+)?$", "", h, flags=re.I)
        if _ar_namn(h) and not re.match(r"årsredovisning|belopp|not\b|noter\b", h, re.I) and len(h) <= 120:
            return h
    return None


def _bolagsnamn(rader, sidhuvuden=()):
    """Bolagets namn ur försättsbladet: "Årsredovisning för X" på en rad, eller uppdelat på flera rader
    ("Årsredovisning" / "för" / "X"), också med spärrad text ("Å R S R E D O V I S N I N G"). Står inget namn
    där (bara "Årsredovisning för räkenskapsåret 2025") används sidhuvudet; annars None."""
    def bokstaver(s):
        return re.sub(r"\s+", "", s).lower()

    for i, r in enumerate(rader):
        m = re.match(r"årsredovisning\s+för\s+(.+?)\s*$", r, re.I)
        if m and _ar_namn(m.group(1)):
            return m.group(1)
        if bokstaver(r) in ("årsredovisning", "årsredovisningför"):
            for nasta in rader[i + 1:i + 4]:
                if re.fullmatch(r"(?:för\s*)+", nasta, re.I):
                    continue
                if re.match(r"[A-ZÅÄÖ]", nasta) and len(nasta) <= 120 and _ar_namn(nasta) and not re.match(r"(?i)org", nasta):
                    return nasta
                break
    return _namn_ur_sidhuvud(sidhuvuden)


def _rakenskapsar(forsta, alla):
    """{"start", "slut"} ur ett datumspann, eller {"start": None, "slut": None, "ar": 2026} när räkenskapsåret bara
    anges som årtal ("räkenskapsåret 2026"). Årtalet söks först på försättsbladet, därefter i hela texten, och
    godtas bara om det är ett enda: ett jämförelseår i löptexten ska inte styra."""
    # Datum skrivs i en del pdf:er med hårt bindestreck (U+2011) eller minustecken i stället för bindestreck.
    forsta, alla = (re.sub("[\u2010\u2011\u2012\u2212]", "-", x) for x in (forsta, alla))
    rar = re.search(r"räkenskapsåret\s+(\d{4}-\d\d-\d\d)\s*[–—-]+\s*(\d{4}-\d\d-\d\d)", alla, re.I)
    if rar:
        return {"start": rar.group(1), "slut": rar.group(2)}
    for text in (forsta, alla):
        ar = {m.group(1) for m in re.finditer(r"räkenskapsåret\s+((?:19|20)\d\d)(?![\d-])", text, re.I)}
        if len(ar) == 1:
            return {"start": None, "slut": None, "ar": int(ar.pop())}
        if ar:
            return None
    return None


def _metadata(sidor, sidhuvuden=()):
    alla = " ".join(" ".join(r.split()) for _, rader in sidor for r in rader)
    forsta = " ".join(" ".join(r.split()) for _, rader in sidor[:1] for r in rader)
    huvuden = " ".join(" ".join(h.split()) for h in sidhuvuden or ())  # organisationsnumret kan bara stå i sidhuvudet
    orgnr = (re.search(r"\b(\d{6}-\d{4})\b", forsta) or re.search(r"\b(\d{6}-\d{4})\b", huvuden)
             or re.search(r"\b(\d{6}-\d{4})\b", alla))
    bolag = _bolagsnamn([" ".join(r.split()) for _, rader in sidor[:1] for r in rader if r.strip()], sidhuvuden)
    return {
        "bolag": bolag,
        "orgnr": orgnr.group(1) if orgnr else None,
        "rakenskapsar": _rakenskapsar(forsta, alla),
    }


# ---------- etiketter som brutits på två rader ----------

def _ar_rubrikrad(r):
    return bool(r.falt) and not r.beloppsfalt and not ar_kolumnhuvud(r)


def _i_disposition(r, nu):
    """Står raden i resultatdispositionen? nu är svaret för raden före. En avsnittsrubrik, en notrubrik eller ort och
    datum (underskrifterna) byter avsnitt, som i `_dela_i_avsnitt`."""
    if r.tom or not r.falt:
        return nu
    et = r.falt[0].text if r.falt[0].typ in ("text", "period") else ""
    typ = avsnittstyp(et) if (not r.beloppsfalt or _rubrik_med_arskolumner(r)) else None
    if typ:
        return typ == "resultatdisposition"
    if ar_beslutsrad(r.etikett) or (not r.beloppsfalt and (notrubrik(r.etikett) or ar_ort_och_datum(r.etikett))):
        return False
    return nu


def _skarva_etiketter(rader):
    """En etikett utan belopp som fortsätter på nästa rad ("Av- och nedskrivningar av materiella och" /
    "immateriella anläggningstillgångar  -120 000  -110 000") blir en rad. Nästa rad ska börja med liten
    bokstav eller sakna etikett, och båda raderna ska stå direkt efter varandra på samma sida. Rubriken
    "disponeras så att" i resultatdispositionen skarvas inte: den skiljer medlen från dispositionen (issue #95). Det
    gäller bara där; i räkningarna och noterna skarvas en etikett som slutar på "disponeras" som förut. Avsnitten är
    inte delade ännu, så vilket avsnitt raden står i följs här som i `_dela_i_avsnitt`."""
    ut, i = [], 0
    i_disposition = False
    while i < len(rader):
        a = rader[i]
        b = rader[i + 1] if i + 1 < len(rader) else None
        i_disposition = _i_disposition(a, i_disposition)
        if (b is not None and a.sida == b.sida and b.radnr == a.radnr + 1 and _ar_rubrikrad(a)
                and b.beloppsfalt and not ar_kolumnhuvud(b)):
            et_a, et_b = a.etikett, b.etikett
            if (len(et_a) < 100 and et_a[-1:] not in ".:" and not avsnittstyp(et_a) and not notrubrik(et_a)
                    and not (i_disposition and ar_dispositionsrubrik(et_a))
                    and (not et_b or et_b[:1].islower())):
                etikettfalt = [f for f in b.falt if f.typ not in ("belopp", "not")]
                start = min([f.start for f in a.falt])
                nytt = Falt(start, max([f.slut for f in a.falt] + [f.slut for f in etikettfalt]),
                            " ".join(x for x in (et_a, et_b) if x), "text")
                b2 = Rad(b.sida, b.radnr, a.ra + "\n" + b.ra, [nytt] + [f for f in b.falt if f.typ in ("belopp", "not")])
                b2.skarvad_fran = a.radnr
                ut.append(b2)
                i += 2
                continue
        ut.append(a)
        i += 1
    return ut


# ---------- avsnitt ----------

def _nasta_icketomma(rader, i):
    for j in range(i + 1, len(rader)):
        if not rader[j].tom:
            return rader[j]
    return None


def _dela_i_avsnitt(rader):
    avsnitt = [{"typ": "inledning", "rubrik": None, "rader": []}]
    for i, r in enumerate(rader):
        if r.tom:
            continue
        cur = avsnitt[-1]
        et = r.falt[0].text if r.falt[0].typ in ("text", "period") else ""
        typ = avsnittstyp(et) if (not r.beloppsfalt or _rubrik_med_arskolumner(r)) else None
        if typ:
            nasta = _nasta_icketomma(rader, i)
            nasta_typ = None
            if nasta is not None and nasta.falt and nasta.falt[0].typ in ("text", "period") and not nasta.beloppsfalt:
                nasta_typ = avsnittstyp(nasta.falt[0].text)
            if nasta_typ and not (typ == "noter" and nasta_typ == "noter"):
                cur["rader"].append(("text", r))  # rad i innehållsförteckningen
                continue
            if typ == cur["typ"]:
                cur["rader"].append(("upprepad_rubrik", r))  # samma del fortsätter, t.ex. på nästa sida
                continue
            avsnitt.append({"typ": typ, "rubrik": et, "rader": [("avsnittsrubrik", r)]})
            continue
        if (not r.beloppsfalt or _bara_artal(r)) and notrubrik(r.etikett):
            if cur["typ"] != "noter":
                avsnitt.append({"typ": "noter", "rubrik": None, "rader": []})
            avsnitt[-1]["rader"].append(("notrubrik", r))
            continue
        if (((not r.beloppsfalt and ar_ort_och_datum(r.etikett)) or ar_beslutsrad(r.etikett))
                and cur["typ"] != "underskrifter"):
            avsnitt.append({"typ": "underskrifter", "rubrik": None, "rader": [("text", r)]})
            continue
        cur["rader"].append((None, r))
    return [a for a in avsnitt if a["rader"]]


# ---------- tabeller ----------

def _ar_lopande_text(r):
    et = r.etikett
    return len(et) > 90 or (et[-1:] in ".:;" and len(et.split()) >= 4) or (len(et.split()) >= 9)


def _mellanrubrik_i_kassaflodet(avsnitt, cur, r):
    """En lång mellanrubrik mitt i kassaflödesanalysen ("Justering för poster som inte ingår i kassaflödet, mm") är
    ingen löpande text och delar inte tabellen: raderna under den hör till samma delsumma som raderna ovanför."""
    return (avsnitt["typ"] == "kassaflodesanalys" and cur is not None and any(x.beloppsfalt for x in cur["rader"])
            and len(r.etikett) <= 90 and r.etikett[-1:] not in ".;")


def _dispositionsrubrik(avsnitt, cur, r):
    """Rubriken mellan medlen och dispositionen ("Styrelsen föreslår att medlen disponeras enligt följande:") är
    ingen löpande text och delar inte tabellen: S7 behöver medlen och dispositionen i samma tabell (issue #95)."""
    return (avsnitt["typ"] == "resultatdisposition" and cur is not None and any(x.beloppsfalt for x in cur["rader"])
            and ar_dispositionsrubrik(r.etikett))


def _fortsatt_huvud(r, huvud):
    """En senare rad i en kolumnrubrik som bryts ("Aktie-" / "kapital", "Upp-" / "skrivnings-" / "fond"): bara
    text, ingen etikett till vänster, och varje fält står under ett fält på någon av rubrikraderna ovanför (inte
    nödvändigtvis den närmaste: en kolumn kan ha text på första och tredje raden men inte på andra)."""
    if r.tom or r.beloppsfalt or not r.falt or any(f.typ != "text" for f in r.falt):
        return False
    if r.falt[0].start < HUVUD_INDRAG or any(len(f.text) > 30 for f in r.falt):
        return False
    ovan = [f for forra in huvud for f in forra.falt if f.start >= HUVUD_INDRAG or f is not forra.falt[0]]
    return bool(ovan) and all(any(f.start <= o.slut + 2 and o.start <= f.slut + 2 for o in ovan) for f in r.falt)


def _rubrikrad_ovanfor(r, huvud):
    """Raden direkt ovanför kolumnhuvudet är en första rubrikrad som bara en eller ett par kolumner använder
    (bottenjusterade rubriker: "Belopp i tkr        Balan-" över "Aktie-   Reserv-   serat"). Den känns inte igen
    som kolumnhuvud på egen hand, eftersom den har för få rubriker. Den hör till huvudet när den står på raden
    direkt ovanför, bara har text, och varje fält utom en etikett längst till vänster står inom huvudets bredd, från
    första rubrikens vänsterkant till sista rubrikens högerkant (issue #63)."""
    if (r.sida, r.radnr + 1) != (huvud.sida, huvud.radnr) or r.tom or r.beloppsfalt:
        return False
    if any(f.typ != "text" or len(f.text) > 30 for f in r.falt):
        return False
    falt = r.falt[1:] if r.falt[0].start < HUVUD_INDRAG else r.falt
    if not falt or (falt is not r.falt and not ETIKETT_FORE_RUBRIKER.match(r.falt[0].text)):
        return False
    under = [f for f in huvud.falt if f.typ == "text" and f.start >= HUVUD_INDRAG]
    return bool(under) and all(under[0].start - 2 <= f.start and f.slut <= under[-1].slut + 2 for f in falt)


# Ett fält som bara är en enhet ("(Tkr)", "tkr", "Belopp i kr"), och ett fält där enheten och åren står ihop
# ("(Tkr) 2025", "2022 2021"): så skriver e-signerade fjolårsfiler flerårsöversiktens rubrikrad, "Flerårsöversikt
# (Tkr)   2024   2023   2022 2021" (issue #77).
_ENHET_FALT = r"\(?\s*(?:belopp i\s+)?(?:[tmk]?kr|[tkm]?sek|(?:hela |tusen |tusentals )?kronor)\s*\)?"
_ENHETSFALT = re.compile(_ENHET_FALT, re.I)
_ENHET_OCH_AR = re.compile(rf"(?:{_ENHET_FALT}\s+)?((?:19|20)\d\d(?:\s+(?:19|20)\d\d)*)", re.I)


def _enhetsfalt(f):
    return f.typ == "text" and bool(_ENHETSFALT.fullmatch(f.text.strip()))


def _ar_i_rubrikfalt(f):
    """Åren i ett fält på en rubrikrad: ["2024"] för "2024", ["2025"] för "(Tkr) 2025", ["2022", "2021"] för
    "2022 2021". Tom lista när fältet inte är år (med eller utan enhet före)."""
    if f.typ == "belopp" and ARTAL.fullmatch(f.text):
        return [f.text]
    if f.typ != "text":
        return []
    m = _ENHET_OCH_AR.fullmatch(f.text.strip())
    return m.group(1).split() if m else []


def _rubrik_med_arskolumner(r):
    """Avsnittsrubriken står på samma rad som kolumnrubrikerna, där åren lästs som belopp ("Resultaträkning   Not
    2026   2025"). Rubriken ska då börja raden och resten vara årtal och på sin höjd en Not-kolumn. Datumkolumner
    ("2026-12-31") läses som period och behöver ingen prövning här (issue #38)."""
    if not r.falt or r.falt[0].typ != "text":
        return False
    artal = 0
    for f in r.falt[1:]:
        ar_ = _ar_i_rubrikfalt(f)
        if ar_:
            artal += len(ar_)
        elif _enhetsfalt(f):
            continue  # "Flerårsöversikt   (Tkr)   2024   2023" (issue #77)
        elif f.typ not in ("text", "period") or normalisera_namn(f.text) not in ("not", "noter"):
            return False
    return artal > 0


def _bara_artal(r):
    """Raden har bara årtal till höger, i följd ("Not 3 Inventarier   2026   2025"): kolumnrubriker, inga belopp."""
    ar = [f for f in r.falt if f.typ != "text"]
    return (len(ar) >= 2 and all(f.typ == "belopp" and ARTAL.fullmatch(f.text) for f in ar)
            and all(abs(x.varde - y.varde) == 1 for x, y in zip(ar, ar[1:])))


def _notetikett(r):
    """Notrubriken utan kolumnrubriker som står på samma rad (åren)."""
    delar = []
    for f in r.falt:
        if f.typ != "text" and delar:
            break
        delar.append(f.text)
    return " ".join(delar)


def _textrader(avsnitt, stycken):
    """Delens text rad för rad i dokumentets ordning: löptexten och också korta rader utan belopp (rubriker och
    rader som en mening bryts på, "Nettoomsättningen uppgick" / "till 22,4 Mkr"), som stycken inte har."""
    lopande = {id(r) for r in stycken}
    return [{"sida": r.sida, "radnr": r.radnr, "text": " ".join(r.ra.split())} for slag, r in avsnitt["rader"]
            if slag not in ("avsnittsrubrik", "upprepad_rubrik") and r.falt
            and (id(r) in lopande or not r.beloppsfalt)]


_ENHETSORD = r"(?:hela kronor|kronor|kr|sek|tkr|tsek|ksek|kkr|tusen(?:tal|tals)? kronor|mkr|msek|miljoner kronor)"
_BARA_ENHET = re.compile(rf"(?:(?:alla )?belopp (?:redovisas |anges )?i )?\(?{_ENHETSORD}\)?"
                         r"(?: om inget annat anges)?\.?", re.I)


def _bara_enhet(text):
    """Enheten när raden inte säger något annat än den ("Tkr", "Belopp i tkr", "(Mkr)"), annars None. En mening som
    råkar nämna tkr ("Banklånet om 1 250 tkr fördelas enligt följande.") är ingen enhetsrad."""
    t = (text or "").strip()
    return enhet(t) if _BARA_ENHET.fullmatch(t) else None


def _ny_tabell(rubrik=None, not_=None, stand=(None, 0)):
    """stand är (enhet, löpnummer) för den senaste fristående enhetsraden i notavsnittet när tabellen började."""
    return {"rubrik": rubrik, "not": not_, "huvud": [], "rader": [], "fore": [], "stand": stand}


def _passar_enhetsraden(tabell, avsnitt, enhetsrad):
    """Fortsättningssidans enhetsrad (eller ingen) säger inte emot tabellen på förra sidan: tabellen har ingen egen
    enhet, eller samma som raden."""
    return enhetsrad is None or _tabellens_enhet(tabell, avsnitt, None)[0] in (None, _bara_enhet(enhetsrad.etikett))


def _gruppera(avsnitt):
    """Delar avsnittets rader i tabeller. Returnerar (tabeller, stycken)."""
    tabeller, stycken, cur, vantande = [], [], None, []
    huvud_senast = False
    enhetsrad = None  # en enhetsrad överst på en fortsättningssida, som väntar på kolumnhuvudet (issue #106)
    stand = (None, 0)
    for slag, r in avsnitt["rader"]:
        if (avsnitt["typ"] == "noter" and slag != "notrubrik" and not r.beloppsfalt
                and _bara_enhet(r.etikett)):
            # En rad som bara anger enheten ("Tkr" under rubriken Noter, issue #79) gäller noterna som följer, också
            # över sidbrott, tills en annan enhet anges. Står den under notrubriken, före notens första belopp, gäller
            # den noten (som raden före tabellen) och sedan noterna som följer.
            if cur is not None and cur["not"] is not None and not any(x.beloppsfalt for x in cur["rader"]):
                cur["fore"].append(r)
            else:
                stand = (_bara_enhet(r.etikett), stand[1] + 1)
        if slag == "notrubrik":
            nr, titel = notrubrik(r.etikett)
            cur = _ny_tabell(_notetikett(r), nr, stand)
            cur["notrad"] = (r.sida, r.radnr)
            tabeller.append(cur)
            vantande, huvud_senast = [], False
            if any(f.typ == "period" for f in r.falt) or _bara_artal(r):  # "Not 2  Byggnader och mark   2025-04-30   2024-04-30"
                cur["huvud"].append(r)
                huvud_senast = True
            continue
        if slag in ("avsnittsrubrik", "upprepad_rubrik"):
            if r.falt and ar_kolumnhuvud(r, ar_avsnittsrubrik=True) and len(r.falt) > 1:
                slag = None  # rubriken står på samma rad som kolumnrubrikerna
            else:
                vantande.append(r) if slag == "avsnittsrubrik" else None
                continue
        if slag == "text":
            stycken.append(r)
            continue
        if (avsnitt["typ"] != "noter" and cur is not None and any(x.beloppsfalt for x in cur["rader"])
                and not r.beloppsfalt and _bara_enhet(r.etikett) and r.sida != cur["rader"][-1].sida):
            # "Belopp i kr" överst på en ny sida, över det upprepade kolumnhuvudet, hör till huvudet som följer och
            # inte sist i förra sidans tabell (issue #106).
            enhetsrad, huvud_senast = r, False
            continue
        if (cur is not None and cur["not"] is not None and not cur["rader"] and len(cur["huvud"]) <= 1
                and len(r.falt) == 1 and r.falt[0].typ == "text" and r.falt[0].text[:1].islower()
                and len(r.falt[0].text) <= 80 and (cur["rubrik"] or "")[-1:] not in ".:"
                and (r.sida, r.radnr - 1) == cur.get("notrad")):
            cur["rubrik"] = f"{cur['rubrik']} {r.falt[0].text}"  # notrubriken fortsätter på nästa rad
            continue
        if (huvud_senast and cur is not None and cur["huvud"] and _fortsatt_huvud(r, cur["huvud"])) or \
                ar_kolumnhuvud(r, ar_avsnittsrubrik=bool(avsnittstyp(r.falt[0].text if r.falt else ""))):
            if cur is not None and huvud_senast:
                cur["huvud"].append(r)
            elif cur is not None and not any(x.beloppsfalt for x in cur["rader"]):
                cur["huvud"].append(r)
            elif (cur is not None and cur["rader"] and r.sida != cur["rader"][-1].sida
                  and _passar_enhetsraden(cur, avsnitt, enhetsrad)):
                cur["huvud_upprepat"] = cur.get("huvud_upprepat", []) + [r]  # samma tabell på nästa sida
                if enhetsrad is not None and _tabellens_enhet(cur, avsnitt, None)[0] is None:
                    cur["fore"].append(enhetsrad)  # enheten som fortsättningssidan anger gäller hela tabellen
            else:
                # Ny tabell, också när fortsättningssidans enhetsrad anger en annan enhet än tabellen på förra sidan.
                cur = _ny_tabell(stand=stand)
                cur["huvud"].append(r)
                if vantande and _rubrikrad_ovanfor(vantande[-1], r):
                    cur["huvud"].insert(0, vantande.pop())
                cur["fore"] = ([enhetsrad] if enhetsrad is not None else []) + vantande
                tabeller.append(cur)
                vantande = []
            enhetsrad = None
            huvud_senast = True
            continue
        huvud_senast = False
        if enhetsrad is not None:
            cur["rader"].append(enhetsrad)  # inget kolumnhuvud följde: raden står kvar i tabellen som förut
            enhetsrad = None
        if r.beloppsfalt:
            if cur is None:
                cur = _ny_tabell(stand=stand)
                cur["fore"] = vantande
                tabeller.append(cur)
                vantande = []
            cur["rader"].append(r)
            continue
        if (_ar_lopande_text(r) and not _mellanrubrik_i_kassaflodet(avsnitt, cur, r)
                and not _dispositionsrubrik(avsnitt, cur, r)):
            stycken.append(r)
            if cur is not None and any(x.beloppsfalt for x in cur["rader"]) and cur["not"] is None:
                cur = None
            continue
        if cur is not None:
            cur["rader"].append(r)
        else:
            vantande.append(r)
    if enhetsrad is not None:
        cur["rader"].append(enhetsrad)
    return [t for t in tabeller if any(x.beloppsfalt for x in t["rader"])], stycken


def _kluster(punkter):
    """punkter = [(högerkant, radindex, fält)]. Kolumner som grupper av fält, ordnade från vänster."""
    if not punkter:
        return []
    punkter = sorted(punkter, key=lambda p: p[0])
    grupper = [[punkter[0]]]
    for p in punkter[1:]:
        if p[0] - grupper[-1][-1][0] >= KLUSTERGRANS:
            grupper.append([p])
        else:
            grupper[-1].append(p)

    def rader_i(g):
        return {p[1] for p in g}

    while True:
        basta = None
        for i in range(len(grupper) - 1):
            a, b = grupper[i], grupper[i + 1]
            avstand = b[0][0] - a[-1][0]
            if avstand <= SAMMANSLAGNING and not (rader_i(a) & rader_i(b)):
                if basta is None or avstand < basta[0]:
                    basta = (avstand, i)
        if basta is None:
            break
        i = basta[1]
        grupper[i:i + 2] = [sorted(grupper[i] + grupper[i + 1], key=lambda p: p[0])]
    return grupper


ARTAL_I_RUBRIK = re.compile(r"(?:19|20)\d\d")
ETIKETT_FORE_RUBRIKER = re.compile(r"(?i)^(belopp|tkr|kr|sek|ksek|mkr)\b")  # "Belopp i kr" före kolumnrubrikerna
MINSTA_KOLUMNAVSTAND = 2  # tecken mellan två kolumners referenslägen innan de räknas som skilda


def _arsrubriker(huvud):
    """Huvudets fält som namnger år ("2025", "2025-12-31", "2025-01-01 -2025-12-31"), från vänster. Tom lista när
    huvudet inte namnger åren. Den rad som namnger flest år gäller."""
    def ar_arsrubrik(f):
        if f.text.lower() in ("not", "noter") or not ARTAL_I_RUBRIK.search(f.text):
            return False
        # Ett blankt årtal ("2026") får typen belopp, ett datum eller en period får typen period.
        return f.typ == "period" or (f.typ == "belopp" and re.fullmatch(r"(?:19|20)\d\d", f.text))

    basta = []
    for h in huvud:
        falt = [f for f in h.falt if ar_arsrubrik(f)]
        if len(falt) > len(basta):
            basta = falt
    return basta


def _vanligaste_antalet(rader, notade):
    """Antalet belopp som de flesta beloppsraderna har, när de är så pass eniga att det säger hur många kolumner
    tabellen har. Används när huvudet inte namnger åren (resultatdisposition, noter utan årsrubrik). 0 när raderna
    inte är eniga nog."""
    antal_per_rad = [len([f for f in r.beloppsfalt if id(f) not in notade]) for r in rader]
    antal_per_rad = [n for n in antal_per_rad if n]
    if len(antal_per_rad) < 3:
        return 0
    vanligast = max(set(antal_per_rad), key=antal_per_rad.count)
    if antal_per_rad.count(vanligast) * 2 < len(antal_per_rad):
        return 0  # ingen majoritet: tabellen är inte så regelbunden att ordningen säger något
    return vanligast


def _ordna_mot_arsrubriker(rader, notade, antal, notlage=None):
    """Placerar beloppen på årskolumnerna efter ordningen på raden i stället för efter högerkanten.

    Används när högerkanterna inte går att lita på: en del bokslutsprogram lägger summaraderna i en egen
    indragsnivå, så att samma kolumn får vitt skilda högerkanter (pilotfynd: spannet var 96–154 tecken, med
    summorna omkring 45 tecken längre till höger än delraderna). Klustringen gör då flera kolumner av en, och
    summan prövas mot fel rader eller mot inga alls.

    Rader som har lika många belopp som det finns årsrubriker placeras i ordning, och deras högerkanter blir
    kolumnernas referenslägen. Övriga rader placeras på närmaste referens, och beloppet blir osäkert när det
    ligger för långt från den för att gå att skilja från grannkolumnen. Inget belopp flyttas och inget gissas:
    det som inte går att placera säkert blir osäkert och alltså inte kontrollerat.

    Returnerar (placering, referenser) eller None när ordningen inte går att lita på.
    """
    pa_rad = [[f for f in r.beloppsfalt if id(f) not in notade] for r in rader]
    hela = [falt for falt in pa_rad if len(falt) == antal]
    if len(hela) < 2:
        return None  # för få fullständiga rader för att veta var kolumnerna ligger
    referenser = []
    for i in range(antal):
        kanter = sorted(falt[i].slut for falt in hela)
        referenser.append(kanter[len(kanter) // 2])
    gap = [b - a for a, b in zip(referenser, referenser[1:])]
    if any(g < MINSTA_KOLUMNAVSTAND for g in gap):
        return None  # referenslägena skiljer sig inte åt: ordningen säger inget
    # En ensam kolumn har ingen granne att förväxlas med, så inget belopp blir osäkert av sitt läge.
    granss = max(MINSTA_KOLUMNAVSTAND, min(gap) / 2) if gap else float("inf")

    def ar_notnummer(f, ensam):
        """Ett notnummer är ett litet heltal som står till vänster om den första årskolumnen, eller — när det är
        radens enda fält — under huvudets Not-rubrik. Det senare behövs för nothänvisningen på en rubrikrad
        ("Långfristiga skulder   11"), som en del program sätter längre åt höger än notnumren i tabellen."""
        if not _ar_notfalt(f):
            return False
        if f.slut < referenser[0] - MINSTA_KOLUMNAVSTAND:
            return True
        return bool(ensam and notlage and notlage[0] - 3 <= f.slut <= notlage[1] + 4)

    placering, osakra = {}, []
    for falt in pa_rad:
        if falt and len(falt) != antal and ar_notnummer(falt[0], len(falt) == 1):
            placering[id(falt[0])] = "not"  # notnumret är ingen kolumn (annars blir raden en för lång)
            falt = falt[1:]
        if len(falt) == antal:
            for i, f in enumerate(falt):
                placering[id(f)] = i
            continue
        radens_osakra = []
        for f in falt:
            i = min(range(antal), key=lambda k: abs(referenser[k] - f.slut))
            placering[id(f)] = i
            avstand = sorted(abs(r - f.slut) for r in referenser)
            if avstand[0] > granss or (len(avstand) > 1 and avstand[0] == avstand[1]):
                radens_osakra.append(f)  # går inte att skilja från grannkolumnen
        if radens_osakra:
            forskjutna = _forskjuten_rad(falt, referenser)
            if forskjutna is not None:
                for f, i in zip(falt, forskjutna):
                    placering[id(f)] = i
                    f.forskjuten = True
                continue
        osakra.extend(radens_osakra)
    return placering, referenser, osakra


FORSKJUTNING_TOLERANS = 1  # tecken


def _forskjuten_rad(falt, referenser):
    """Kolumnerna för en rad som står förskjuten i sidled, eller None.

    En del pdf:er lägger en rad (pilotfynd: Årets resultat i eget kapital-tabellen) ett fast antal tecken vid sidan
    av tabellens övriga rader, så att varje belopp hamnar mellan två kolumner. Har raden minst två belopp och
    avstånden mellan dem är desamma som mellan en enda följd av kolumner, är det förskjutningen och inte kolumnerna
    som skiljer, och beloppen hör till de kolumnerna. Ett ensamt belopp säger inget om förskjutningen, och passar
    flera följder av kolumner lika bra går det inte att avgöra: då står beloppen kvar som osäkra."""
    n = len(falt)
    if n < 2 or n > len(referenser):
        return None
    traffar = []
    for kolumner in combinations(range(len(referenser)), n):
        skift = [referenser[k] - f.slut for k, f in zip(kolumner, falt)]
        if max(skift) - min(skift) <= FORSKJUTNING_TOLERANS:
            traffar.append(kolumner)
    return traffar[0] if len(traffar) == 1 else None


def _ar_notfalt(f):
    if f.typ == "not":
        return True
    return f.typ == "belopp" and isinstance(f.varde, int) and 1 <= f.varde <= 999 and re.fullmatch(r"\d{1,3}", f.text)


def _kolumner(tabell, avsnittstyp_):
    rader = tabell["rader"]
    punkter = [(f.slut, ri, f) for ri, r in enumerate(rader) for f in r.beloppsfalt]
    grupper = _kluster(punkter)
    huvud = tabell["huvud"]
    notlage = None
    for h in huvud:
        for f in h.falt:
            if f.typ == "period" and f.text.lower() in ("not", "noter"):
                notlage = (f.start, f.slut)
    notgrupp = None
    if len(grupper) >= 2 and all(_ar_notfalt(p[2]) for p in grupper[0]):
        g = grupper[0]
        mitt = sum(p[0] for p in g) / len(g)
        if notlage and notlage[0] - 3 <= mitt <= notlage[1] + 4:
            notgrupp = 0
        elif notlage is None and avsnittstyp_ in ("resultatrakning", "balansrakning", "kassaflodesanalys"):
            hoger = set().union(*({p[1] for p in gg} for gg in grupper[1:]))
            if all(p[1] in hoger for p in g) and all(p[2].varde <= 99 for p in g if p[2].typ == "belopp"):
                notgrupp = 0
    beloppsgrupper = [g for i, g in enumerate(grupper) if i != notgrupp]
    lagen = [sum(p[0] for p in g) / len(g) for g in beloppsgrupper]
    notade = {id(p[2]) for p in grupper[notgrupp]} if notgrupp is not None else set()
    rubriker = _textrubriker(huvud)
    if rubriker is not None:
        return _kolumner_med_textrubriker(rader, grupper, notgrupp, beloppsgrupper, lagen, notade, notlage, rubriker)
    # Klustringen gav fler kolumner än tabellen har: högerkanterna går inte att lita på, och ordningen på raden
    # får avgöra i stället (issue #17).
    antal = len(_arsrubriker(huvud))
    if antal < 2 and not any(_kolumnnamn(huvud, lagen)):
        # Huvudet namnger ingen kolumn alls (resultatdispositionen, noter utan årsrubrik). Då får radernas eget
        # mönster säga hur många kolumner tabellen har.
        antal = _vanligaste_antalet(rader, notade)
    if antal and len(beloppsgrupper) > antal:
        ordnad = _ordna_mot_arsrubriker(rader, notade, antal, notlage)
        # Ordningen tas bara när den räcker hela vägen. Lämnar den belopp som inte går att skilja från
        # grannkolumnen är tabellen inte den enkla årstabell vi trodde (noter med förfallotider har både år och
        # intervall i huvudet), och då står klustringen kvar.
        if ordnad and not ordnad[2]:
            placering, referenser, _ = ordnad
            kolumner = [{"index": i, "namn": n, "hoger": float(referenser[i])}
                        for i, n in enumerate(_kolumnnamn(huvud, referenser))]
            for f_id in list(notade):
                placering[f_id] = "not"
            return kolumner, placering, notgrupp is not None
    return _klustrade_kolumner(grupper, notgrupp, beloppsgrupper, lagen, _kolumnnamn(huvud, lagen))


def _klustrade_kolumner(grupper, notgrupp, beloppsgrupper, lagen, namn):
    kolumner = [{"index": i, "namn": n, "hoger": round(lagen[i], 1)} for i, n in enumerate(namn)]
    placering = {}
    for gi, g in enumerate(grupper):
        for _, ri, f in g:
            placering[id(f)] = ("not" if gi == notgrupp else beloppsgrupper.index(g))
    return kolumner, placering, notgrupp is not None


def _kolumner_med_textrubriker(rader, grupper, notgrupp, beloppsgrupper, lagen, notade, notlage, rubriker):
    """Kolumnerna när huvudet namnger dem med text (eget kapital-tabellens Aktiekapital, Reservfond ...), issue #22.

    Rubrikernas lägen går inte att lita på: de står ofta långt till höger om beloppen, och klustringen kan ge fler
    kolumner än rubrikerna när delraderna står i ett annat läge än de fullständiga raderna. Därför räknas
    rubrikerna, inte deras lägen. Har de fullständiga raderna lika många belopp som det finns rubriker, får
    rubrikerna kolumnerna i ordning och raderna själva ger lägena. Går det inte att avgöra vilken rubrik som hör
    till vilket belopp får kolumnerna inga namn, så att inget belopp prövas mot fel kolumn.
    """
    hela = max((len([f for f in r.beloppsfalt if id(f) not in notade]) for r in rader), default=0)
    if len(beloppsgrupper) == hela and len(rubriker) == hela:
        return _mellan_kolumner(rader, notade, hela, notlage, beloppsgrupper,
                                _klustrade_kolumner(grupper, notgrupp, beloppsgrupper, lagen, rubriker))
    if len(rubriker) != hela and len(beloppsgrupper) == len(rubriker):
        # Raderna har fler eller färre belopp än huvudet har rubriker, men klustringen ger lika många kolumner som
        # rubrikerna: då står varje rubrik över sin kolumn.
        return _mellan_kolumner(rader, notade, hela, notlage, beloppsgrupper,
                                _klustrade_kolumner(grupper, notgrupp, beloppsgrupper, lagen, rubriker))
    # Lika många rubriker som belopp på de fullständiga raderna: rubrikerna tar kolumnerna i ordning. Annars går det
    # inte att avgöra vilken rubrik som hör till vilket belopp, och kolumnerna får inga namn.
    namn = rubriker if len(rubriker) == hela else [None] * hela
    ordnad = _ordna_mot_arsrubriker(rader, notade, hela, notlage) if hela else None
    if ordnad is None:
        return _klustrade_kolumner(grupper, notgrupp, beloppsgrupper, lagen, [None] * len(lagen))
    placering, referenser, osakra = ordnad
    for f in osakra:
        f.osaker = True  # står mellan två kolumner: kan inte kontrolleras
    for f_id in notade:
        placering[f_id] = "not"
    kolumner = [{"index": i, "namn": n, "hoger": float(referenser[i])} for i, n in enumerate(namn)]
    return kolumner, placering, notgrupp is not None


def _mellan_kolumner(rader, notade, hela, notlage, beloppsgrupper, klustrat):
    """Klustringens kolumner, men ett belopp som står mellan två kolumner blir osäkert i stället för att föras till
    den ena (issue #80). Klustringen slår ihop ett ensamt läge med närmaste grannkolumn när de aldrig står på samma
    rad, också när läget står nästan mitt emellan: då gissar den. Lägena som de fullständiga raderna ger
    (_ordna_mot_arsrubriker) avgör i stället: ligger ett belopp för långt från dem för att gå att skilja från
    grannkolumnen kan det inte kontrolleras. Beloppen står kvar i klustringens kolumner; inget flyttas.

    Lägena gäller efter klustringens index: kolumnerna är lika många (len(beloppsgrupper) == hela) och båda
    ordnar dem från vänster."""
    if len(beloppsgrupper) != hela or hela < 2:
        return klustrat
    ordnad = _ordna_mot_arsrubriker(rader, notade, hela, notlage)
    if ordnad is None:
        return klustrat
    placering, _, osakra = ordnad
    for f in osakra:
        f.osaker = True
    for r in rader:
        for f in r.beloppsfalt:
            if getattr(f, "forskjuten", False):
                # Förskjutningen avgjordes mot de fullständiga raderna, men klustringens kolumner gäller. Är de
                # inte samma kolumner går raden inte att placera säkert.
                f.forskjuten = False
                if placering.get(id(f)) != klustrat[1].get(id(f)):
                    f.osaker = True
    return klustrat


OKLAR = []  # huvudet har textrubriker, men de går inte att föra samman till kolumner säkert


def _textrubriker(huvud):
    """Kolumnrubrikerna från vänster när huvudet namnger kolumnerna med text, ihopslagna över raderna
    ("Aktie-" / "kapital" = "Aktiekapital", "To" / "talt", "Upp-" / "skrivnings-" / "fond").

    Sammanfogningen bygger bara på fältens lägen, inte på antalet kolumner eller på enskilda ord (issue #63):

    1. Alla rubrikfält, på alla rader, läggs på en tallinje. Fält som överlappar eller nuddar varandra bildar ett
       block; mellan två block står bara mellanslag på alla rader. Två grannblock med text på olika rader slås
       ihop när de står närmast varandra (`_sla_ihop_block`): "Reserv-" vänsterställt och "fond" högerställt.
    2. Har ingen rad mer än ett fält i blocket är blocket en kolumn, och fälten slås ihop uppifrån och ned. Det
       klarar höger-, vänster- och centrerade rubriker, avstavning, och kolumner där bara en rad har text.
    3. Har någon rad flera fält i blocket (rubrikerna står tätt, och ett ord på en rad når in under grannens ord)
       är den första raden med flest fält ankare: varje annat fält går till den ankarrubrik det överlappar mest,
       och vid lika överlapp till den vars kant eller mitt det står närmast. Ett fält ovanför ankarraden som
       sträcker sig över flera ankarrubriker är en grupprubrik ("Bundet eget kapital") och hör inte till någon
       kolumn.

    Returnerar None när huvudet inte har textrubriker (det namnger åren, har belopp, eller färre än två
    kolumner), och OKLAR när rubrikerna inte går att föra samman säkert: två fält på samma rad som hör till samma
    ankare, ett fält som står lika nära två ankare, eller ett fält under ankarraden som spänner över flera. Då får
    kolumnerna inga namn hellre än fel namn."""
    if len(_arsrubriker(huvud)) >= 2:
        return None
    rader = []
    for h in huvud:
        falt = [f for f in h.falt if f.typ == "text"]
        if falt and falt[0] is h.falt[0] and (avsnittstyp(falt[0].text)
                                              or ETIKETT_FORE_RUBRIKER.match(falt[0].text)):
            falt = falt[1:]  # etiketten ("Belopp i kr")
        if not falt:
            continue
        if any(f.typ != "text" and not (f.typ == "period" and ETIKETT_I_HUVUD.match(f.text)) for f in h.falt):
            return None  # år, datum eller belopp i huvudet: inte en tabell med textrubriker
        rader.append(falt)
    if not rader:
        return None
    alla = sorted(((f.start, ri, f) for ri, falt in enumerate(rader) for f in falt), key=lambda x: (x[0], x[1]))
    block = []
    for _, ri, f in alla:
        if block and f.start <= block[-1][0] + 1:
            block[-1][0] = max(block[-1][0], f.slut)
            block[-1][1].append((ri, f))
        else:
            block.append([f.slut, [(ri, f)]])
    block = _sla_ihop_block([falt for _, falt in block])
    kolumner = []
    for falt in block:
        per_rad = defaultdict(list)
        for ri, f in falt:
            per_rad[ri].append(f)
        flest = max(len(v) for v in per_rad.values())
        if flest == 1:
            kolumner.append([per_rad[ri][0].text for ri in sorted(per_rad)])
            continue
        delade = _dela_block(per_rad, flest)
        if delade is None:
            return OKLAR
        kolumner.extend(delade)
    if len(kolumner) < 2:
        return None
    return [_sla_ihop(k) for k in kolumner]


def _sla_ihop_block(block):
    """Två grannblock som har text på olika rader och en rad var på sin höjd är samma kolumn när raderna inte når
    varandra ("Reserv-" vänsterställt, "fond" högerställt på raden under). Paren tas efter avståndet, minst först,
    och ett block slås bara ihop med den granne som står närmast av dem det kan slås ihop med."""
    def rader(b):
        return [ri for ri, _ in b]

    def enkel(b):
        return len(rader(b)) == len(set(rader(b)))

    while True:
        par = []
        for i in range(len(block) - 1):
            a, b = block[i], block[i + 1]
            if enkel(a) and enkel(b) and not set(rader(a)) & set(rader(b)):
                gap = min(f.start for _, f in b) - max(f.slut for _, f in a)
                par.append((gap, i))
        if not par:
            return block
        gap_for = defaultdict(list)
        for gap, i in par:
            gap_for[i].append(gap)
            gap_for[i + 1].append(gap)
        val = next(((gap, i) for gap, i in sorted(par)
                    if gap == min(gap_for[i]) == min(gap_for[i + 1])
                    and sorted(gap_for[i]).count(gap) == 1 and sorted(gap_for[i + 1]).count(gap) == 1), None)
        if val is None:
            return block
        i = val[1]
        block[i:i + 2] = [block[i] + block[i + 1]]


def _overlapp(a, b):
    return max(0, min(a.slut, b.slut) - max(a.start, b.start))


def _dela_block(per_rad, flest):
    """Ett block där någon rad har flera fält: [[delar uppifrån och ned]] per ankarrubrik, eller None."""
    ankarrad = min(ri for ri, v in per_rad.items() if len(v) == flest)
    ankare = sorted(per_rad[ankarrad], key=lambda f: f.start)
    delar = [[] for _ in ankare]
    for ri in sorted(per_rad):
        tagna = set()
        for f in sorted(per_rad[ri], key=lambda f: f.start):
            if ri == ankarrad:
                j = ankare.index(f)
            else:
                ov = [_overlapp(f, a) for a in ankare]
                if sum(1 for x in ov if x > 0) >= 2 and min(x for x in ov if x > 0) >= 2:
                    if ri < ankarrad:
                        continue  # grupprubrik över flera kolumner
                    return None
                naerhet = [min(abs(f.start - a.start), abs(f.slut - a.slut),
                               abs((f.start + f.slut) - (a.start + a.slut)) / 2) for a in ankare]
                rang = sorted(range(len(ankare)), key=lambda k: (-ov[k], naerhet[k]))
                if len(rang) > 1 and (ov[rang[0]], naerhet[rang[0]]) == (ov[rang[1]], naerhet[rang[1]]):
                    return None  # lika nära två rubriker
                j = rang[0]
            if j in tagna:
                return None  # två fält på samma rad under samma rubrik
            tagna.add(j)
            delar[j].append(f.text)
    return delar


def _kolumnnamn(huvud, lagen):
    """Kolumnrubrikerna ur huvudet, en per läge i lagen. Fälten i huvudet som inte är etiketten eller Not läggs på
    sin kolumn: i ordning när de är lika många, annars på närmaste läge. Rubriker som står på flera rader slås ihop
    ("Aktie-" + "kapital", "2026-01-01–" + "2026-12-31")."""
    namn = [[] for _ in lagen]
    for h in huvud:
        falt = [f for f in h.falt if not (f.typ == "period" and f.text.lower() in ("not", "noter"))]
        rubrikrad = bool(falt and falt[0].typ == "text" and falt[0] is h.falt[0] and avsnittstyp(falt[0].text))
        if falt and falt[0].typ == "text" and (falt[0] is h.falt[0]) and (
                avsnittstyp(falt[0].text) or ETIKETT_FORE_RUBRIKER.match(falt[0].text)
                or len(falt) > len(lagen)):
            falt = falt[1:]
        if rubrikrad and _rubrik_med_arskolumner(h):
            # Avsnittsrubriken på kolumnraden med enheten ("Flerårsöversikt   (Tkr)   2024   2023   2022 2021",
            # issue #77): enheten är ingen kolumn, och ett fält med flera år är flera kolumner. Räcker åren till
            # alla kolumner får de dem i ordning.
            ar_ = [a for f in falt for a in _ar_i_rubrikfalt(f)]
            if len(ar_) == len(lagen):
                for i, a in enumerate(ar_):
                    namn[i].append(a)
                continue
            falt = [f for f in falt if not _enhetsfalt(f)]
        if not falt or not lagen:
            continue
        if len(falt) == len(lagen):
            for i, f in enumerate(falt):
                namn[i].append(f.text)
        else:
            for f in falt:
                i = min(range(len(lagen)), key=lambda k: abs(lagen[k] - f.slut))
                namn[i].append(f.text)
    return [_sla_ihop(n) for n in namn]


def _sla_ihop(delar):
    """Delarna av en kolumnrubrik som står på flera rader, i ordning."""
    ut = ""
    for d in delar:
        if ut[-1:] == "-" and ut[-2:-1].isalpha() and d[:1].islower():
            ut = ut[:-1] + d  # avstavat ord: "Aktie-" + "kapital" = "Aktiekapital"
        else:
            ut = (ut + d) if ut[-1:] in "–—-" else (f"{ut} {d}" if ut else d)
    return ut or None


def radens_enhet(text):
    """Enhetsfältet i en rad: tkr, mkr och kr som i tabellens enhet, annars som det står med små bokstäver."""
    return enhet(text.strip("()")) or enhet(text) or text.strip("()").lower()


def _tabellens_enhet(tabell, avsnitt, dok_enhet):
    """(enhet, varifrån): `tabell` när enheten står i tabellens huvud eller raden före tabellen, `avsnitt` när den står
    i delens rubrik, `rader` när alla rader med ett enhetsfält anger samma, annars dokumentets enhet och `dokument`
    (issue #25: en ärvd enhet är ingen uppgift om tabellen)."""
    for h in tabell["huvud"]:
        e = enhet(h.etikett) or enhet(h.falt[0].text if h.falt else "")
        if e:
            return e, "tabell"
        # Enheten som eget fält eller före åren på kolumnraden ("(Tkr)", "(Tkr) 2025"; issue #77).
        for f in h.falt[1:]:
            m = _ENHET_OCH_AR.fullmatch(f.text.strip()) if f.typ == "text" else None
            if _enhetsfalt(f) or (m and _ENHETSFALT.match(f.text.strip())):
                e = enhet(f.text)
                if e:
                    return e, "tabell"
    for r in tabell["fore"]:
        if len(r.etikett) <= 60:
            e = enhet(r.etikett)
            if e:
                return e, "tabell"
    if avsnitt.get("rubrik"):
        e = enhet(avsnitt["rubrik"])
        if e:
            return e, "avsnitt"
    # Står enheten bara i raderna ("Nettoomsättning   tkr   22 386") gäller den, när alla rader anger samma.
    i_rader = {radens_enhet(e) for e in (r.etikett_och_enhet[1] for r in tabell["rader"] if r.beloppsfalt) if e}
    i_rader &= {"kr", "tkr", "mkr"}
    if len(i_rader) == 1:
        return i_rader.pop(), "rader"
    return dok_enhet, "dokument"


def _rad_ut(r, placering, nr):
    if not r.beloppsfalt:
        return {"nr": nr, "sida": r.sida, "radnr": r.radnr, "typ": "rubrik", "text": r.etikett}
    celler, not_, osakra = [], None, []
    for f in r.beloppsfalt:
        p = placering.get(id(f))
        if p == "not":
            not_ = f.varde if f.typ == "not" else str(f.varde)
            continue
        celler.append({"kolumn": p, "text": f.text, "varde": f.varde, "osaker": f.osaker})
        if f.osaker:
            osakra.append(f.text)
    # två belopp i samma kolumn kan inte placeras säkert
    per_kolumn = defaultdict(list)
    for c in celler:
        per_kolumn[c["kolumn"]].append(c)
    for lista in per_kolumn.values():
        if len(lista) > 1:
            for c in lista:
                c["osaker"] = True
    etikett, enhet_ = r.etikett_och_enhet
    ut = {"nr": nr, "sida": r.sida, "radnr": r.radnr, "typ": "belopp", "text": etikett, "not": not_,
          "summaord": summaord(etikett), "celler": sorted(celler, key=lambda c: c["kolumn"])}
    if enhet_:
        ut["enhet"] = radens_enhet(enhet_)
    if getattr(r, "skarvad_fran", None):
        ut["skarvad_fran_rad"] = r.skarvad_fran
    return ut


OSAKRA_KOLUMNER = "kolumnerna gick inte att läsa ut säkert"  # issue #97


def konvertera(inlast):
    """Inläst årsredovisning (inlasning.Inlast) till ett dokument/1 som dict. Sidorna efter underskrifterna läses
    inte (underskrifter.py)."""
    inlast = avbryt(inlast)
    rader = [tolka_rad(sida, i, ra) for sida, lines in inlast.sidor for i, ra in enumerate(lines, start=1)]
    meta = _metadata(inlast.sidor, inlast.sidhuvuden)
    rader = _skarva_etiketter(rader)
    varningar = []
    for s in inlast.skannade_sidor:
        varningar.append({"sida": s, "text": "Sidan är skannad (bild utan text) och kunde inte läsas av."})
    delar = [(a, *_gruppera(a)) for a in _dela_i_avsnitt(rader)]
    meta["enhet"] = _dokumentets_enhet([(a, tabeller) for a, tabeller, _ in delar])
    osakra_sidor, osakra_varnade = set(inlast.osakra_kolumnsidor), set()
    avsnitt_ut, tnr = [], 0
    for ai, (a, tabeller, stycken) in enumerate(delar, start=1):
        tab_ut = []
        lopande, sedd = None, 0  # notavsnittets senaste enhet (issue #79)
        for t in tabeller:
            tnr += 1
            if a["typ"] == "noter" and t["not"] is not None and ar_principnot(t["rubrik"]):
                continue  # siffrorna i principnoten (år, procent) är inga belopp och tas inte med (issue #69)
            kolumner, placering, har_not = _kolumner(t, a["typ"])
            rad_ut = [_rad_ut(r, placering, i) for i, r in enumerate(t["rader"], start=1)]
            for ru in rad_ut:
                for c in ru.get("celler", []):
                    if c["osaker"]:
                        varningar.append({"sida": ru["sida"], "text": f"Beloppet {c['text']!r} på raden "
                                          f"{ru['text']!r} kunde inte tolkas säkert."})
            for ru in rad_ut:
                if ru["sida"] in osakra_sidor and ru.get("celler"):
                    for c in ru["celler"]:
                        c.update(varde=None, osaker=True, orsak=OSAKRA_KOLUMNER)
                    if ru["sida"] not in osakra_varnade:
                        osakra_varnade.add(ru["sida"])
                        varningar.append({"sida": ru["sida"], "text": f"Tabellerna på sidan: {OSAKRA_KOLUMNER}. "
                                          "Tabellraderna står som en textsträng i pdf:en och typsnittets "
                                          "teckenbredder saknas, så beloppen kontrolleras inte."})
            for r, ru in zip(t["rader"], rad_ut):
                if any(getattr(f, "forskjuten", False) for f in r.beloppsfalt):
                    varningar.append({"sida": ru["sida"], "text": f"Raden {ru['text']!r} står förskjuten i sidled "
                                      "i filen. Beloppen är placerade i kolumnerna efter avstånden mellan dem; "
                                      "jämför raden med sidbilden."})
            enhet_, enhet_kalla = _tabellens_enhet(t, a, meta["enhet"])
            if a["typ"] == "noter":
                if t["stand"][1] != sedd:  # en enhetsrad har kommit sedan förra tabellen och gäller före dess enhet
                    lopande, sedd = t["stand"][0], t["stand"][1]
                if enhet_kalla != "dokument":
                    lopande = enhet_
                elif lopande:
                    enhet_, enhet_kalla = lopande, "tidigare"
            tab_ut.append({"id": f"t{tnr}", "rubrik": t["rubrik"], "not": t["not"],
                           "enhet": enhet_, "enhet_kalla": enhet_kalla, "notkolumn": har_not,
                           "kolumner": kolumner, "rader": rad_ut})
        sidor = sorted({r.sida for _, r in a["rader"]})
        del_ut = {"id": f"a{ai}", "typ": a["typ"], "rubrik": a["rubrik"], "sidor": sidor,
                  "kontrolleras": a["typ"] in TABELLDELAR, "tabeller": tab_ut,
                  "stycken": [{"sida": r.sida, "text": r.etikett} for r in stycken],
                  "text": _textrader(a, stycken)}
        if a["typ"] == "noter":
            # Alla notrubriker, också noter som bara har text (en not som raden hänvisar till kan finnas utan tabell).
            fran_tabell = {str(t["not"]): t["rubrik"] for t in tabeller if t["not"] is not None}
            del_ut["noter"] = [{"nr": notrubrik(r.etikett)[0], "sida": r.sida,
                                "rubrik": fran_tabell.get(str(notrubrik(r.etikett)[0])) or _notetikett(r)}
                               for slag, r in a["rader"] if slag == "notrubrik"]
        avsnitt_ut.append(del_ut)
    return {"schema": SCHEMA, "kalla": inlast.kalla, "format": inlast.format, **meta,
            "lagningar": inlast.lagningar, "skannade_sidor": inlast.skannade_sidor,
            "avbrott": inlast.avbrott, "avsnitt": avsnitt_ut, "varningar": varningar}
