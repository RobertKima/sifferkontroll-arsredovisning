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

from ..belopp import normalisera_namn
from .avsnitt import TABELLDELAR, ar_ort_och_datum, avsnittstyp, notrubrik
from .rader import Falt, Rad, ar_kolumnhuvud, tolka_rad

SCHEMA = "dokument/1"
KLUSTERGRANS = 3  # tecken: högerkanter närmare än så är samma kolumn
SAMMANSLAGNING = 12  # tecken: kolumner som aldrig står på samma rad och ligger så nära är samma kolumn

STARKA_SUMMOR = re.compile(r"^(?:summa|s a|totalt|totala|total)\b")
SVAGA_SUMMOR = re.compile(
    r"^(?:rörelseresultat|bruttoresultat|bruttovinst|resultat (?:efter|före)\b|årets resultat$|periodens resultat$"
    r"|utgående\b|redovisat värde|redovisade värden|bokfört värde|bokförda värden|belopp vid årets utgång"
    r"|vid årets utgång|.*vid (?:årets|periodens) slut$|årets kassaflöde|periodens kassaflöde|kassaflöde från"
    r"|summa)")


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
    if re.search(r"(?<![a-zåäö])(?:tkr|ksek|tsek|kkr|tusen(?:tals)? kronor)(?![a-zåäö])", t):
        return "tkr"
    if re.search(r"(?<![a-zåäö])(?:mkr|msek|miljoner kronor)(?![a-zåäö])", t):
        return "mkr"
    if re.search(r"belopp i (?:hela )?(?:kr|kronor|sek)\b|\((?:kr|kronor|sek)\)|^(?:kr|sek|kronor)$", t.strip()):
        return "kr"
    return None


def _dokumentets_enhet(text):
    m = re.search(r"belopp[^.]{0,100}?(tusentals kronor|tusen kronor|\(tkr\)|\btkr\b|\bksek\b"
                  r"|miljoner kronor|\bmkr\b|hela kronor|\(kr\)|kronor \(sek\)|\bkronor\b)", text, re.I)
    if not m:
        return "kr"
    return enhet(m.group(1)) or "kr"


def _bolagsnamn(rader):
    """Bolagets namn ur försättsbladet: "Årsredovisning för X" på en rad, eller uppdelat på flera rader
    ("Årsredovisning" / "för" / "X"), också med spärrad text ("Å R S R E D O V I S N I N G")."""
    def bokstaver(s):
        return re.sub(r"\s+", "", s).lower()

    for i, r in enumerate(rader):
        m = re.match(r"årsredovisning\s+för\s+(.+?)\s*$", r, re.I)
        if m and re.search(r"[a-zåäö]", m.group(1), re.I):
            return m.group(1)
        if bokstaver(r) in ("årsredovisning", "årsredovisningför"):
            for nasta in rader[i + 1:i + 4]:
                if re.fullmatch(r"(?:för\s*)+", nasta, re.I):
                    continue
                if (re.match(r"[A-ZÅÄÖ]", nasta) and len(nasta) <= 120 and not re.search(r"\d{6}-\d{4}", nasta)
                        and not re.match(r"(?i)org|räkenskapsår", nasta)):
                    return nasta
                break
    return None


def _metadata(sidor):
    alla = " ".join(" ".join(r.split()) for _, rader in sidor for r in rader)
    forsta = " ".join(" ".join(r.split()) for _, rader in sidor[:1] for r in rader)
    orgnr = re.search(r"\b(\d{6}-\d{4})\b", forsta) or re.search(r"\b(\d{6}-\d{4})\b", alla)
    rar = re.search(r"räkenskapsåret\s+(\d{4}-\d\d-\d\d)\s*[–—-]+\s*(\d{4}-\d\d-\d\d)", alla, re.I)
    bolag = _bolagsnamn([" ".join(r.split()) for _, rader in sidor[:1] for r in rader if r.strip()])
    return {
        "bolag": bolag,
        "orgnr": orgnr.group(1) if orgnr else None,
        "rakenskapsar": {"start": rar.group(1), "slut": rar.group(2)} if rar else None,
        "enhet": _dokumentets_enhet(alla),
    }


# ---------- etiketter som brutits på två rader ----------

def _ar_rubrikrad(r):
    return bool(r.falt) and not r.beloppsfalt and not ar_kolumnhuvud(r)


def _skarva_etiketter(rader):
    """En etikett utan belopp som fortsätter på nästa rad ("Av- och nedskrivningar av materiella och" /
    "immateriella anläggningstillgångar  -120 000  -110 000") blir en rad. Nästa rad ska börja med liten
    bokstav eller sakna etikett, och båda raderna ska stå direkt efter varandra på samma sida."""
    ut, i = [], 0
    while i < len(rader):
        a = rader[i]
        b = rader[i + 1] if i + 1 < len(rader) else None
        if (b is not None and a.sida == b.sida and b.radnr == a.radnr + 1 and _ar_rubrikrad(a)
                and b.beloppsfalt and not ar_kolumnhuvud(b)):
            et_a, et_b = a.etikett, b.etikett
            if (len(et_a) < 100 and et_a[-1:] not in ".:" and not avsnittstyp(et_a) and not notrubrik(et_a)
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
        typ = avsnittstyp(et) if not r.beloppsfalt else None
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
        if not r.beloppsfalt and ar_ort_och_datum(r.etikett) and cur["typ"] != "underskrifter":
            avsnitt.append({"typ": "underskrifter", "rubrik": None, "rader": [("text", r)]})
            continue
        cur["rader"].append((None, r))
    return [a for a in avsnitt if a["rader"]]


# ---------- tabeller ----------

def _ar_lopande_text(r):
    et = r.etikett
    return len(et) > 90 or (et[-1:] in ".:;" and len(et.split()) >= 4) or (len(et.split()) >= 9)


HUVUD_INDRAG = 20  # tecken: en rad som börjar längre in än så har ingen etikett till vänster


def _fortsatt_huvud(r, forra):
    """Andra raden i en kolumnrubrik som bryts ("Aktie-" / "kapital", "Balanserat" / "resultat"): bara text, ingen
    etikett till vänster, och varje fält står under ett fält i raden ovanför."""
    if r.tom or r.beloppsfalt or not r.falt or any(f.typ != "text" for f in r.falt):
        return False
    if r.falt[0].start < HUVUD_INDRAG or any(len(f.text) > 30 for f in r.falt):
        return False
    ovan = [f for f in forra.falt if f.start >= HUVUD_INDRAG or f is not forra.falt[0]]
    return bool(ovan) and all(any(f.start <= o.slut + 2 and o.start <= f.slut + 2 for o in ovan) for f in r.falt)


def _bara_artal(r):
    """Raden har bara årtal till höger, i följd ("Not 3 Inventarier   2026   2025"): kolumnrubriker, inga belopp."""
    ar = [f for f in r.falt if f.typ != "text"]
    return (len(ar) >= 2 and all(f.typ == "belopp" and re.fullmatch(r"(19|20)\d\d", f.text) for f in ar)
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
    return [{"sida": r.sida, "text": " ".join(r.ra.split())} for slag, r in avsnitt["rader"]
            if slag not in ("avsnittsrubrik", "upprepad_rubrik") and r.falt
            and (id(r) in lopande or not r.beloppsfalt)]


def _ny_tabell(rubrik=None, not_=None):
    return {"rubrik": rubrik, "not": not_, "huvud": [], "rader": [], "fore": []}


def _gruppera(avsnitt):
    """Delar avsnittets rader i tabeller. Returnerar (tabeller, stycken)."""
    tabeller, stycken, cur, vantande = [], [], None, []
    huvud_senast = False
    for slag, r in avsnitt["rader"]:
        if slag == "notrubrik":
            nr, titel = notrubrik(r.etikett)
            cur = _ny_tabell(_notetikett(r), nr)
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
        if (cur is not None and cur["not"] is not None and not cur["rader"] and len(cur["huvud"]) <= 1
                and len(r.falt) == 1 and r.falt[0].typ == "text" and r.falt[0].text[:1].islower()
                and len(r.falt[0].text) <= 80 and (cur["rubrik"] or "")[-1:] not in ".:"
                and (r.sida, r.radnr - 1) == cur.get("notrad")):
            cur["rubrik"] = f"{cur['rubrik']} {r.falt[0].text}"  # notrubriken fortsätter på nästa rad
            continue
        if (huvud_senast and cur is not None and cur["huvud"] and _fortsatt_huvud(r, cur["huvud"][-1])) or \
                ar_kolumnhuvud(r, ar_avsnittsrubrik=bool(avsnittstyp(r.falt[0].text if r.falt else ""))):
            if cur is not None and huvud_senast:
                cur["huvud"].append(r)
            elif cur is not None and not any(x.beloppsfalt for x in cur["rader"]):
                cur["huvud"].append(r)
            elif cur is not None and cur["rader"] and r.sida != cur["rader"][-1].sida:
                cur["huvud_upprepat"] = cur.get("huvud_upprepat", []) + [r]  # samma tabell på nästa sida
            else:
                cur = _ny_tabell()
                cur["huvud"].append(r)
                cur["fore"] = vantande
                tabeller.append(cur)
                vantande = []
            huvud_senast = True
            continue
        huvud_senast = False
        if r.beloppsfalt:
            if cur is None:
                cur = _ny_tabell()
                cur["fore"] = vantande
                tabeller.append(cur)
                vantande = []
            cur["rader"].append(r)
            continue
        if _ar_lopande_text(r):
            stycken.append(r)
            if cur is not None and any(x.beloppsfalt for x in cur["rader"]) and cur["not"] is None:
                cur = None
            continue
        if cur is not None:
            cur["rader"].append(r)
        else:
            vantande.append(r)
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
    # kolumnrubriker: fälten i huvudet som inte är etiketten eller Not
    namn = [[] for _ in beloppsgrupper]
    lagen = [sum(p[0] for p in g) / len(g) for g in beloppsgrupper]
    for h in huvud:
        falt = [f for f in h.falt if not (f.typ == "period" and f.text.lower() in ("not", "noter"))]
        if falt and falt[0].typ == "text" and (falt[0] is h.falt[0]) and (
                avsnittstyp(falt[0].text) or re.match(r"(?i)^(belopp|tkr|kr|sek|ksek|mkr)\b", falt[0].text)
                or len(falt) > len(beloppsgrupper)):
            falt = falt[1:]
        if not falt or not lagen:
            continue
        if len(falt) == len(lagen):
            for i, f in enumerate(falt):
                namn[i].append(f.text)
        else:
            for f in falt:
                i = min(range(len(lagen)), key=lambda k: abs(lagen[k] - f.slut))
                namn[i].append(f.text)
    def _sla_ihop(delar):
        ut = ""
        for d in delar:
            if ut[-1:] == "-" and ut[-2:-1].isalpha() and d[:1].islower():
                ut = ut[:-1] + d  # avstavat ord: "Aktie-" + "kapital" = "Aktiekapital"
            else:
                ut = (ut + d) if ut[-1:] in "–—-" else (f"{ut} {d}" if ut else d)
        return ut or None

    kolumner = [{"index": i, "namn": _sla_ihop(n), "hoger": round(lagen[i], 1)} for i, n in enumerate(namn)]
    placering = {}
    for gi, g in enumerate(grupper):
        for _, ri, f in g:
            placering[id(f)] = ("not" if gi == notgrupp else beloppsgrupper.index(g))
    return kolumner, placering, notgrupp is not None


def _tabellens_enhet(tabell, avsnitt, dok_enhet):
    for h in tabell["huvud"]:
        e = enhet(h.etikett) or enhet(h.falt[0].text if h.falt else "")
        if e:
            return e
    for r in tabell["fore"]:
        if len(r.etikett) <= 60:
            e = enhet(r.etikett)
            if e:
                return e
    if avsnitt.get("rubrik"):
        e = enhet(avsnitt["rubrik"])
        if e:
            return e
    return dok_enhet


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
    ut = {"nr": nr, "sida": r.sida, "radnr": r.radnr, "typ": "belopp", "text": r.etikett, "not": not_,
          "summaord": summaord(r.etikett), "celler": sorted(celler, key=lambda c: c["kolumn"])}
    if getattr(r, "skarvad_fran", None):
        ut["skarvad_fran_rad"] = r.skarvad_fran
    return ut


def konvertera(inlast):
    """Inläst årsredovisning (inlasning.Inlast) till ett dokument/1 som dict."""
    rader = [tolka_rad(sida, i, ra) for sida, lines in inlast.sidor for i, ra in enumerate(lines, start=1)]
    meta = _metadata(inlast.sidor)
    rader = _skarva_etiketter(rader)
    varningar = []
    for s in inlast.skannade_sidor:
        varningar.append({"sida": s, "text": "Sidan är skannad (bild utan text) och kunde inte läsas av."})
    avsnitt_ut, tnr = [], 0
    for ai, a in enumerate(_dela_i_avsnitt(rader), start=1):
        tabeller, stycken = _gruppera(a)
        tab_ut = []
        for t in tabeller:
            tnr += 1
            kolumner, placering, har_not = _kolumner(t, a["typ"])
            rad_ut = [_rad_ut(r, placering, i) for i, r in enumerate(t["rader"], start=1)]
            for ru in rad_ut:
                for c in ru.get("celler", []):
                    if c["osaker"]:
                        varningar.append({"sida": ru["sida"], "text": f"Beloppet {c['text']!r} på raden "
                                          f"{ru['text']!r} kunde inte tolkas säkert."})
            tab_ut.append({"id": f"t{tnr}", "rubrik": t["rubrik"], "not": t["not"],
                           "enhet": _tabellens_enhet(t, a, meta["enhet"]), "notkolumn": har_not,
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
            "avsnitt": avsnitt_ut, "varningar": varningar}
