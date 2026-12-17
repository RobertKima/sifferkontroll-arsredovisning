"""Gemensamt för kontrollerna S3–S8: hitta rader och kolumner i dokument/1 och jämföra två belopp.

Inget här gissar. En kolumn hittas på året i kolumnrubriken; bara när tabellen saknar årsrubriker används läget
(årets belopp står först, jämförelseåret därefter). Belopp i olika enheter (kr, tkr, mkr) räknas om till den grövre
enheten, och då godtas en enhets avrundning.
"""
import re

from ..belopp import formatera, normalisera_namn
from ..namn import namnnyckel

FAKTOR = {"kr": 1, "tkr": 1000, "mkr": 1_000_000}
# Nyckeltal som inte är kronor: procent, antal och kvoter. De jämförs som de står och räknas aldrig om mellan kr och tkr.
ICKE_BELOPP = re.compile(r"\bantal\b|medelantal|procent|\bandel|soliditet|%|kvot|ränta\b|räntesats")
# Nyckeltalen i flerårsöversikten står ofta utan procenttecken (issue #62: kassalikviditet, avkastning, marginaler).
# Orden gäller bara där: "Avkastningsskatt" och "Avkastning på kapitalförsäkring" i en not är kronor.
ICKE_BELOPP_OVERSIKT = re.compile(r"likviditet|avkastning|marginal|räntabilitet|skuldsättningsgrad|"
                                  r"räntetäckningsgrad")


def faktor(enhet):
    return FAKTOR.get(enhet or "kr", 1)


# ---------- år och kolumner ----------

# En års- eller datumrubrik: ett år, ett datum, ett intervall ("2025-01-01–2025-12-31", "2025/2026", "2025-01-01–" när
# slutdatumet står på raden under) eller ett brutet år ("2025/26"). Hopklistrade rubriker ("2025-12-312024-12-31")
# blir två träffar, eftersom ett datum slutar efter dagen.
_ARSRUBRIK = re.compile(r"((?:19|20)\d\d)\s*/\s*(\d\d)(?!\d)"
                        r"|((?:19|20)\d\d)(?:-\d\d-\d\d)?(?:\s*[–—/-]+\s*(?:((?:19|20)\d\d)(?:-\d\d-\d\d)?)?)?")


def rubrikens_ar(namn):
    """[(första år, sista år)] för varje års- eller datumrubrik i fältet, i ordning."""
    ut = []
    for m in _ARSRUBRIK.finditer(namn or ""):
        if m.group(1):
            ut.append((int(m.group(1)), int(m.group(1)[:2] + m.group(2))))
        else:
            ut.append((int(m.group(3)), int(m.group(4) or m.group(3))))
    return ut


def hopklistrad(namn):
    """True när kolumnrubriken är flera års- eller datumrubriker i ett fält: "2025-12-31 2024-12-31",
    "2024-12-312023-12-31" eller "(Tkr) 2024 2023 2022 2021" (issue #77). Det händer när inläsningen tappar
    avståndet mellan kolumnerna; beloppen under står då också ihop, och kolumnen får aldrig läsas som ett år."""
    ar = rubrikens_ar(namn)
    if any(slut < start for start, slut in ar):
        return True  # "2025-01-01–2024-01-01–": två rubriker, inget intervall
    return len({slut for _, slut in ar}) > 1


def kolumnens_ar(namn):
    """Året som en kolumnrubrik avser (räkenskapsårets slut): "2026", "2026-12-31", "2025-07-01–2026-06-30",
    "2025/26" ger 2026. None när rubriken inte anger ett år, och när fältet har flera hopklistrade rubriker
    ("2025-12-31 2024-12-31", "2025-12-312024-12-31"; se hopklistrad): något år väljs aldrig tyst."""
    ar = rubrikens_ar(namn)
    if not ar or hopklistrad(namn):
        return None
    return ar[-1][1]


def rubrikens_antal_ar(namn):
    """Antalet olika år som rubriken namnger (ett intervall räknas som sitt slutår)."""
    return len({slut for _, slut in rubrikens_ar(namn)})


def belopp_per_rad(tabell):
    """Typiskt antal belopp på en rad i tabellen (median bland raderna med belopp, den högre vid lika): så många
    beloppskolumner gick att skilja åt. Kolumnerna kan vara fler, när belopp som klistrats ihop ("640 520") hamnat i
    olika kluster, och en enstaka rad kan få två belopp ändå ("-328 -230", "38 42")."""
    import statistics

    antal = [n for r in tabell.get("rader", []) if r["typ"] == "belopp"
             for n in [sum(1 for c in r.get("celler", []) if c["varde"] is not None or c["osaker"])] if n]
    return statistics.median_high(antal) if antal else 0


def hopklistrad_rubrik(tabell):
    """Kolumnrubriken i tabellen som är flera år i ett fält (hopklistrad), när kolumnerna verkligen inte gick att
    skilja åt: raderna har typiskt färre belopp än rubriken har år, alltså står två belopp i samma cell. Annars None.
    En rubrikrad som bara klistrats ihop i texten ("2026-01-01–2026-12-31Not 2025-01-01–2025-12-31") över två
    tydliga beloppskolumner räknas inte."""
    for k in tabell["kolumner"]:
        if hopklistrad(k["namn"]) and rubrikens_antal_ar(k["namn"]) > belopp_per_rad(tabell):
            return k["namn"]
    return None


def dokumentets_ar(dokument):
    """Räkenskapsårets slutår, ur första sidan eller det största årtalet i kolumnrubrikerna i resultat- och
    balansräkningens alla tabeller."""
    rar = dokument.get("rakenskapsar")
    if rar:
        return int(rar["slut"][:4]) if rar.get("slut") else rar.get("ar")
    ar = [kolumnens_ar(k["namn"]) for a in dokument["avsnitt"] if a["typ"] in ("resultatrakning", "balansrakning")
          for t in a["tabeller"] for k in t["kolumner"]]
    return max((x for x in ar if x), default=None)


_BRUTET_START = re.compile(r"\s*(?:19|20)\d\d-(?!01-01)\d\d-01(?!\d)")


def kolumnernas_ar(tabell):
    """{kolumnindex: år} för tabellens kolumner. En rubrik över två rader kan läsas så att den andra kolumnen får
    båda slutdatumen ("2025-01-01" och "2024-01-01 -2025-12-31 -2024-12-31", pilotfiler 2026-12-11) fast beloppen
    står i två tydliga kolumner. Då är kolumnens år det av rubrikens år som ingen annan kolumn har. Går det inte att
    avgöra så blir året None, som i kolumnens_ar."""
    kol = tabell["kolumner"]
    ar = {k["index"]: kolumnens_ar(k["namn"]) for k in kol}
    oklara = [k for k in kol if ar[k["index"]] is None and hopklistrad(k["namn"])]
    if len(oklara) == 1 and len(kol) > 1 and all(ar[k["index"]] for k in kol if k is not oklara[0]):
        perioder = rubrikens_ar(oklara[0]["namn"])
        andras = {ar[k["index"]] for k in kol if k is not oklara[0]}
        # En ensam startdatum ("2024-07-01" över "-2025-06-30") ger kolumnen startåret. Står ett sådant år som start i en
        # rubrik som sträcker sig över årsskiftet kan kolumnerna vara ombytta, och då avgörs året inte alls.
        startar = any(start in andras for start, slut in perioder if slut != start)
        # Likaså när en annan kolumn står på ett startdatum som inte är 1 januari: räkenskapsåret är brutet, och då är
        # startåret inte årets slutår.
        startar = startar or any(_BRUTET_START.match(k["namn"] or "") for k in kol if k is not oklara[0])
        kvar = {slut for _, slut in perioder} - set(ar.values())
        if startar:
            # Kolumnernas år kommer ur startdatum och kan vara ombytta: ingen kolumn knyts till något år, så att
            # jämförelseårets uppslag inte heller får årets kolumn.
            return {k["index"]: None for k in kol}
        if len(kvar) == 1:
            ar[oklara[0]["index"]] = kvar.pop()
    return ar


def kolumn_for_ar(tabell, ar, lage):
    """Kolumnindex för året. Har tabellen årsrubriker gäller de; annars läget (0 = årets, 1 = jämförelseåret).
    None när året inte finns i tabellen, och när en kolumnrubrik är flera hopklistrade år (hopklistrad_rubrik)."""
    kol = tabell["kolumner"]
    if hopklistrad_rubrik(tabell):
        return None  # kolumnerna gick inte att skilja åt (issue #77): ingen kolumn kan knytas till ett år
    arsrubriker = kolumnernas_ar(tabell)
    if any(arsrubriker.values()):
        traff = [i for i, a in arsrubriker.items() if a == ar]
        return traff[0] if len(traff) == 1 else None
    if ar is None or lage is None or lage >= len(kol):
        return None
    return kol[lage]["index"]


def kolumnnamn(tabell, ki):
    return next((k["namn"] for k in tabell["kolumner"] if k["index"] == ki), None)


# ---------- rader och celler ----------

def avsnitt_av_typ(dokument, typ):
    return [a for a in dokument["avsnitt"] if a["typ"] == typ]


def rader_i(dokument, typ):
    """[(avsnitt, tabell, rad)] för alla beloppsrader i delar av typen, i dokumentets ordning."""
    return [(a, t, r) for a in avsnitt_av_typ(dokument, typ) for t in a["tabeller"] for r in t["rader"]
            if r["typ"] == "belopp"]


def hitta(dokument, typ, monster, sista=False):
    """Första (eller sista) beloppsraden i delar av typen vars normaliserade namn matchar monster."""
    traff = [x for x in rader_i(dokument, typ) if re.match(monster, normalisera_namn(x[2]["text"]))]
    if not traff:
        return None
    return traff[-1] if sista else traff[0]


def hitta_namn(dokument, typ, namn, fore=None):
    """Den enda beloppsraden i delar av typen med samma namnnyckel som namn (före raden fore om den anges),
    annars None. Två rader med samma namn ger None: då vet vi inte vilken som avses."""
    nyckel = namnnyckel(namn)
    rader = rader_i(dokument, typ)
    if fore is not None:
        rader = rader[:next((i for i, x in enumerate(rader) if x[2] is fore), len(rader))]
    traff = [x for x in rader if namnnyckel(x[2]["text"]) == nyckel]
    return traff[0] if len(traff) == 1 else None


def cell(rad, ki):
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


def _decimaler(rad, ki):
    for c in rad.get("celler", []):
        if c["kolumn"] == ki:
            m = re.search(r",(\d+)", c.get("text") or "")
            return len(m.group(1)) if m else 0
    return 0


def summatolerans(tol, antal):
    """Största godtagna avrundningsdifferens i en summa av antal rader i tkr eller mkr (tol = 1; 0 i kronor).
    Varje rad och summan själv är avrundade var för sig och ligger högst en halv enhet från sitt värde, så skillnaden
    är mindre än (antal + 1) / 2 enheter: en enhet för två och tre rader, två för fyra och fem, och så vidare."""
    return tol * max(1, antal // 2)


def tolerans_avrundning(r1, k1, r2, k2):
    """Tolerans för ett nyckeltal som står med olika många decimaler (7 mot 7,4): en halv enhet i den grövre
    avrundningen. None när båda har lika många decimaler."""
    d1, d2 = _decimaler(r1, k1), _decimaler(r2, k2)
    return None if d1 == d2 else 0.5 * 10 ** -min(d1, d2)


def ar_belopp(namn, *varden, oversikt=False):
    """False när raden inte anger kronor: procent, antal, kvoter. De jämförs som de står, utan omräkning.
    oversikt: raden står i flerårsöversikten, där nyckeltalsorden (likviditet, avkastning, marginal ...) också gäller."""
    if any(isinstance(v, float) and not float(v).is_integer() for v in varden if v is not None):
        return False
    n = normalisera_namn(namn or "") + (" %" if "%" in (namn or "") else "")
    return not (ICKE_BELOPP.search(n) or (oversikt and ICKE_BELOPP_OVERSIKT.search(n)))


# ---------- jämförelse ----------

def jamfor(angivet, enhet_a, mot, enhet_m, tecken_fritt=False, belopp=True, tolerans=None):
    """Jämför angivet (i enhet_a) med mot (i enhet_m).

    Returnerar {"status", "beraknat", "differens", ...}: beraknat är mot uttryckt i angivets enhet. I samma enhet
    godtas ingen skillnad i kr och en enhet i tkr/mkr; i olika enheter räknas till den grövre och en enhet godtas.
    Med tecken_fritt stämmer också samma belopp med omvänt tecken (kostnader som visas utan minus)."""
    if not belopp:
        diff = round(angivet - mot, 6)
        tol = 0.05 if tolerans is None else tolerans
        ut = {"status": "stammer" if abs(diff) <= tol + 1e-9 else "avviker", "beraknat": mot, "differens": diff}
        if tolerans is not None:
            ut["decimaler"] = True
            if ut["status"] == "stammer":
                ut["anmarkning"] = "talen står med olika många decimaler; skillnaden är bara avrundning"
        return ut
    fa, fm = faktor(enhet_a), faktor(enhet_m)
    grov = max(fa, fm)
    tol = (0 if grov == 1 else 1) if tolerans is None else tolerans

    def prova(m):
        a_g, m_g = angivet * fa / grov, m * fm / grov
        return abs(a_g - m_g) <= tol + 1e-9, a_g - m_g

    ok, _ = prova(mot)
    omvant = False
    if not ok and tecken_fritt and angivet * mot < 0:
        ok, _ = prova(-mot)
        omvant = ok
    m_i_a = (-mot if omvant else mot) * fm / fa
    beraknat = int(round(m_i_a)) if float(m_i_a).is_integer() or fm >= fa else round(m_i_a)
    diff = angivet - beraknat
    ut = {"status": "stammer" if ok else "avviker", "beraknat": beraknat, "differens": diff}
    if ok and diff:
        ut["avrundning"] = True
    if omvant:
        ut["anmarkning"] = "samma belopp med omvänt tecken (kostnad utan minustecken)"
    if fa != fm:
        ut["enhetsbyte"] = f"{enhet_a or 'kr'} mot {enhet_m or 'kr'}"
    return ut


def post(kontroll, avsnitt, tabell, rad, ki, text=None, **mer):
    """Ett kontrollresultat för cellen (tabell, rad, kolumn ki), i samma form som S1 och S2."""
    c = cell(rad, ki)
    return {"kontroll": kontroll, "avsnitt": avsnitt["id"], "avsnittstyp": avsnitt["typ"], "tabell": tabell["id"],
            "rad": rad["nr"], "sida": rad["sida"], "text": text or rad["text"], "kolumn": ki,
            "kolumnnamn": kolumnnamn(tabell, ki), "angivet": c[1] if c[0] == "varde" else None, **mer}


def ref(avsnitt, tabell, rad, ki=None):
    """Hänvisning till en annan cell i samma dokument, för rapporten och avprickningen."""
    r = {"avsnitt": avsnitt["id"], "tabell": tabell["id"], "rad": rad["nr"], "sida": rad["sida"], "text": rad["text"]}
    if ki is not None:
        r["kolumn"] = ki
    return r


KRONOR = ("kr", "tkr", "mkr")


def annan_enhet_an_tabellen(t, r):
    """Orsaken när raden anger en annan kronenhet än tabellen ("Nettoomsättning   Mkr" i en tabell i tkr), annars
    None. Beloppet räknas inte om på en gissning om vilken enhet som gäller."""
    e = r.get("enhet")
    if e in KRONOR and e != (t.get("enhet") or "kr"):
        return f"raden anger enheten {e}, tabellen {t.get('enhet') or 'kr'}"
    return None


def radens_belopp_ar_kronor(r):
    """False när raden anger en enhet som inte är kronor (%, st, kr/kvm)."""
    return r.get("enhet") is None or r.get("enhet") in KRONOR


def jamfor_celler(kontroll, a1, t1, r1, k1, a2, t2, r2, k2, text=None, tecken_fritt=False, vad=""):
    """Kontrollera cellen (t1, r1, k1) mot cellen (t2, r2, k2). Tom cell på någon sida ger inget resultat."""
    c1, c2 = cell(r1, k1), cell(r2, k2)
    if c1[0] == "tom" or c2[0] == "tom":
        return None
    p = post(kontroll, a1, t1, r1, k1, text=text, mot=ref(a2, t2, r2, k2))
    if vad:
        p["jamfort_med"] = vad
    if c1[0] == "osaker" or c2[0] == "osaker":
        return dict(p, status="kan_ej_kontrolleras", orsak="ett av beloppen kunde inte läsas säkert")
    orsak = annan_enhet_an_tabellen(t1, r1) or annan_enhet_an_tabellen(t2, r2)
    if orsak:
        return dict(p, status="kan_ej_kontrolleras", orsak=orsak)
    belopp = (ar_belopp(r1["text"], c1[1], c2[1]) and radens_belopp_ar_kronor(r1)
              and radens_belopp_ar_kronor(r2))
    tol = None if belopp else tolerans_avrundning(r1, k1, r2, k2)
    return dict(p, **jamfor(c1[1], t1.get("enhet"), c2[1], t2.get("enhet"), tecken_fritt=tecken_fritt,
                             belopp=belopp, tolerans=tol))


# ---------- tabellens enhet: angiven eller härledd (S3, S4, S6, S7) ----------
#
# En årsredovisning som säger att beloppen redovisas i tusentals kronor säger det om räkningarna och noterna.
# Resultatdispositionen, tabellen över förändringar i eget kapital, flerårsöversikten och enstaka noter kan ändå stå i
# kronor utan egen enhetsrubrik, och då har konverteringen gett tabellen dokumentets enhet (enhet_kalla "dokument").
# En sådan tabells enhet tas i den här ordningen (issue #23, #25, #26, #33):
#
# 1. Enheten som står vid tabellen (enhet_kalla "tabell", "avsnitt" eller "rader"), eller för en not den som
#    närmast föregående enhetsangivelse i notavsnittet anger (enhet_kalla "tidigare", issue #79).
# 2. Enheten som delens text anger ("vinstmedel (kr):", "belopp i tkr"). Anger texten flera enheter går den inte att
#    fastställa.
# 3. Står hela årsredovisningen i kronor är tabellen i kronor.
# 4. Annars den enda enhet (kr, tkr, mkr) där de rader som skiljer enheterna åt stämmer med räkningarna. En rad som
#    stämmer i alla enheter (0) skiljer inte; en rad som inte stämmer i någon är fel i alla och skiljer inte heller.
#    Stämmer ingen rad, eller flera enheter, går enheten inte att fastställa.

_ENHET = r"(hela kronor|kronor|kr|sek|tkr|ksek|tusen(?:tals)? kronor|mkr|msek|miljoner kronor)"
ENHET_I_TEXT = [re.compile(rf"\({_ENHET}\)", re.I), re.compile(rf"\bbelopp i {_ENHET}(?![a-zåäö])", re.I),
                re.compile(rf"(?<![a-zåäö]){_ENHET}\s*:\s*$", re.I)]
ENHETSORD = {"tkr": "tkr", "ksek": "tkr", "tusen kronor": "tkr", "tusentals kronor": "tkr",
             "mkr": "mkr", "msek": "mkr", "miljoner kronor": "mkr"}
_KALLA = {"tabell": "tabellens rubrik", "avsnitt": "delens rubrik", "rader": "radernas enhetsfält",
          "tidigare": "närmast föregående enhetsangivelse i notavsnittet"}


def enhetens_kalla(dokument, t):
    """Varifrån tabellens enhet kommer: tabell, avsnitt, rader eller dokument. Ett dokument/1 utan enhet_kalla
    (byggt för hand) räknas som förut: en enhet som skiljer sig från dokumentets står vid tabellen."""
    if t.get("enhet_kalla"):
        return t["enhet_kalla"]
    return "tabell" if (t.get("enhet") or "kr") != (dokument.get("enhet") or "kr") else "dokument"


def enheter_i_text(text):
    return {ENHETSORD.get(m.group(1).lower(), "kr") for r in ENHET_I_TEXT for m in r.finditer(text or "")}


def angiven_enhet(dokument, a, t, texten):
    """Punkt 1–3: (enhet, varifrån) när tabellen anger sin enhet, (None, skäl) när den inte går att fastställa ur det
    som står, och (None, None) när enheten ska härledas ur beloppen. texten är vad delens text kallas i
    kommentaren ("dispositionens text")."""
    kalla = enhetens_kalla(dokument, t)
    if kalla != "dokument":
        return t.get("enhet") or "kr", _KALLA.get(kalla, "tabellens rubrik")
    hittade = set()
    for text in [a.get("rubrik"), t.get("rubrik")] + [x["text"] for x in a.get("stycken", [])]:
        hittade |= enheter_i_text(text)
    if len(hittade) == 1:
        return hittade.pop(), texten
    if hittade:
        return None, f"{texten} anger flera enheter ({', '.join(sorted(hittade))})"
    if (dokument.get("enhet") or "kr") == "kr":
        return "kr", None
    return None, None


def harled_enhet(par):
    """Punkt 4: den enda enhet där raderna som skiljer enheterna åt stämmer, eller None.
    par är [(belopp i tabellen, belopp att jämföra med, dess enhet)]."""
    alla = set(FAKTOR)
    skiljer = []
    for v, vm, em in par:
        m = {e for e in alla if jamfor(v, e, vm, em)["status"] == "stammer"}
        if m and m != alla:
            skiljer.append(m)
    if not skiljer:
        return None
    kvar = set.intersection(*skiljer)
    return kvar.pop() if len(kvar) == 1 else None


class Enhet:
    """Tabellens enhet för en kontroll som jämför den med räkningarna: enhet (None när den inte går att fastställa),
    kalla (varifrån, eller skälet), harledd (punkt 4), vid_tabellen (enheten står vid tabellen, punkt 1)."""

    def __init__(self, dokument, a, t, jamforelser, namn, texten, mot, tecken_fritt=False):
        """jamforelser är [(rad, kolumn, rad att jämföra med, dess tabell, dess kolumn)]; namn är tabellens namn i
        kommentaren ("dispositionen"), texten vad delens text kallas ("dispositionens text"), mot vad raderna
        jämförs med ("balansräkningen"). Med tecken_fritt härleds enheten ur beloppens storlek (noter visar
        kostnader utan minus)."""
        self.namn, self.mot, self.dok = namn, mot, dokument.get("enhet") or "kr"
        self.vid_tabellen = enhetens_kalla(dokument, t) != "dokument"
        self.enhet, self.kalla = angiven_enhet(dokument, a, t, texten)
        self.harledd = False
        if self.enhet is None and self.kalla is None:
            par = []
            for r, ki, rm, tm, km in jamforelser:
                c, cm = cell(r, ki), cell(rm, km)
                if c[0] == cm[0] == "varde" and radens_belopp_ar_kronor(r) and radens_belopp_ar_kronor(rm):
                    v, vm = (abs(c[1]), abs(cm[1])) if tecken_fritt else (c[1], cm[1])
                    par.append((v, vm, tm.get("enhet") or "kr"))
            self.enhet = harled_enhet(par)
            self.harledd = self.enhet is not None

    def tabell(self, t):
        """Tabellen med den fastställda enheten, eller som den är när enheten inte gick att fastställa."""
        return dict(t, enhet=self.enhet) if self.enhet else t

    def orsak(self, skal=None):
        """Skälet till kan inte kontrolleras när enheten inte går att fastställa. skal ersätter förklaringen efter
        "anger ingen enhet" när det inte finns rader att härleda enheten ur."""
        skal = skal or f"raderna stämmer inte med {self.mot} i en enda enhet (kr, tkr eller mkr)"
        orsak = self.kalla or (f"{self.namn} anger ingen enhet, och årsredovisningen anger {self.dok} för sina "
                               f"belopp; {skal}")
        return f"enheten i {self.namn} går inte att fastställa: {orsak}"

    def anmarkning(self, p, vm, em):
        """Lägg till i kontrollen p vad som räknades om och varifrån enheten kom. vm är beloppet som jämfördes med,
        i enheten em. En anmärkning som p redan har (omvänt tecken) står kvar först."""
        if self.enhet is None:
            return p
        ny = None
        if p.get("enhetsbyte") and vm is not None:
            if self.harledd:
                var = (f"{self.namn} anger ingen enhet; den är i {self.enhet}, den enda enhet där raderna stämmer med "
                       f"{self.mot}")
            else:
                var = f"{self.kalla} anger {self.enhet}" if self.kalla else f"årsredovisningen anger {self.enhet}"
            ny = f"{omraknat(vm, em, self.enhet)}; {var}"
        elif self.harledd and self.enhet != self.dok:
            ny = f"{self.namn} anger ingen enhet; den är i {self.enhet}, där raderna stämmer"
        if ny:
            p["anmarkning"] = f"{p['anmarkning']}; {ny}" if p.get("anmarkning") else ny
        return p


def storre_an(del_, enhet_d, helhet, enhet_h):
    """Hur mycket delen (i enhet_d) är större än helheten (i enhet_h) till beloppet, i delens enhet, eller None när
    den inte är det. I olika enheter godtas en enhets avrundning i den grövre (S4: en del av posten)."""
    fd, fh = faktor(enhet_d), faktor(enhet_h)
    tol = 0 if fd == fh else max(fd, fh)
    over = abs(del_) * fd - abs(helhet) * fh
    return round(over / fd) if over > tol else None


def arvd_enhet(dokument, p, sida, motsida):
    """S3 och S7 (issue #110): en jämförelse mellan två tabeller i olika enheter, där räkningens enhet inte står vid
    tabellen utan är ärvd från årsredovisningen (enhet_kalla "dokument"), blir grå i stället för röd när beloppen
    stämmer om räkningen står i en annan enhet: den ärvda enheten är ingen uppgift om tabellen (#25), och det går
    inte att säga om det är beloppet eller enheten som är fel. Är beloppen fel i varje enhet avviker kontrollen som
    förut. sida och motsida är (tabell, belopp, tabellens namn, enheten är fastställd) för p:s cell och för cellen den
    jämförs med; en tabell vars enhet en kontroll har fastställt (gemensamt.Enhet) är aldrig ärvd."""
    if p.get("status") != "avviker":
        return p
    (t1, v1, namn1, fast1), (t2, v2, namn2, fast2) = sida, motsida
    e1, e2 = t1.get("enhet") or "kr", t2.get("enhet") or "kr"
    if e1 == e2 or v1 is None or v2 is None:
        return p
    for t, namn, egen, andra, andra_namn, fast in ((t1, namn1, e1, e2, namn2, fast1), (t2, namn2, e2, e1, namn1, fast2)):
        if fast or enhetens_kalla(dokument, t) != "dokument":
            continue
        varde, mot = (v1, v2) if t is t1 else (v2, v1)
        stammer = [e for e in FAKTOR if e != egen and jamfor(varde, e, mot, andra)["status"] == "stammer"]
        if stammer:
            return dict(p, status="kan_ej_kontrolleras",
                        orsak=f"enheten i {namn} går inte att fastställa: den står inte vid tabellen, och "
                              f"årsredovisningens {egen} skiljer sig från {andra_namn}s {andra}; beloppen stämmer om "
                              f"{namn} står i {stammer[0]}")
    return p


def omraknat(vm, em, enhet):
    """"5 265 tkr = 5 265 000 kr": beloppet vm i enheten em uttryckt i enhet."""
    v = vm * faktor(em) / faktor(enhet)
    return f"{formatera(vm)} {em} = {formatera(int(v) if float(v).is_integer() else round(v, 3))} {enhet}"
