"""Gemensamt för kontrollerna S3–S8: hitta rader och kolumner i dokument/1 och jämföra två belopp.

Inget här gissar. En kolumn hittas på året i kolumnrubriken; bara när tabellen saknar årsrubriker används läget
(årets belopp står först, jämförelseåret därefter). Belopp i olika enheter (kr, tkr, mkr) räknas om till den grövre
enheten, och då godtas en enhets avrundning.
"""
import re

from ..belopp import normalisera_namn
from ..namn import namnnyckel

FAKTOR = {"kr": 1, "tkr": 1000, "mkr": 1_000_000}
ICKE_BELOPP = re.compile(r"\bantal\b|medelantal|procent|\bandel|soliditet|%|kvot|ränta\b|räntesats")


def faktor(enhet):
    return FAKTOR.get(enhet or "kr", 1)


# ---------- år och kolumner ----------

def kolumnens_ar(namn):
    """Året som en kolumnrubrik avser (räkenskapsårets slut): "2026", "2026-12-31", "2025-07-01–2026-06-30",
    "2025/26" ger 2026. None när rubriken inte anger ett år, och när fältet har flera år utan att vara ett
    brutet år ("2025-12-31 2024-12-31" är två hopklistrade rubriker): något år väljs aldrig tyst."""
    if not namn:
        return None
    m = re.search(r"((?:19|20)\d\d)\s*/\s*(\d\d)(?!\d)", namn)
    if m:
        return int(m.group(1)[:2] + m.group(2))
    ar = re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", namn)
    if len(set(ar)) > 1 and not re.search(r"(?<!\d)(?:19|20)\d\d(?:-\d\d-\d\d)?\s*[–—/-]+\s*(?:19|20)\d\d", namn):
        return None
    return int(ar[-1]) if ar else None


def dokumentets_ar(dokument):
    """Räkenskapsårets slutår, ur första sidan eller det största årtalet i kolumnrubrikerna i resultat- och
    balansräkningens alla tabeller."""
    rar = dokument.get("rakenskapsar")
    if rar:
        return int(rar["slut"][:4]) if rar.get("slut") else rar.get("ar")
    ar = [kolumnens_ar(k["namn"]) for a in dokument["avsnitt"] if a["typ"] in ("resultatrakning", "balansrakning")
          for t in a["tabeller"] for k in t["kolumner"]]
    return max((x for x in ar if x), default=None)


def kolumn_for_ar(tabell, ar, lage):
    """Kolumnindex för året. Har tabellen årsrubriker gäller de; annars läget (0 = årets, 1 = jämförelseåret).
    None när året inte finns i tabellen."""
    kol = tabell["kolumner"]
    arsrubriker = {k["index"]: kolumnens_ar(k["namn"]) for k in kol}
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
    """("tom",) | ("osaker",) | ("varde", tal)."""
    for c in rad.get("celler", []):
        if c["kolumn"] == ki:
            if c["osaker"] or c["varde"] is None:
                return ("osaker",)
            return ("varde", c["varde"])
    return ("tom",)


def _decimaler(rad, ki):
    for c in rad.get("celler", []):
        if c["kolumn"] == ki:
            m = re.search(r",(\d+)", c.get("text") or "")
            return len(m.group(1)) if m else 0
    return 0


def tolerans_avrundning(r1, k1, r2, k2):
    """Tolerans för ett nyckeltal som står med olika många decimaler (7 mot 7,4): en halv enhet i den grövre
    avrundningen. None när båda har lika många decimaler."""
    d1, d2 = _decimaler(r1, k1), _decimaler(r2, k2)
    return None if d1 == d2 else 0.5 * 10 ** -min(d1, d2)


def ar_belopp(namn, *varden):
    """False när raden inte anger kronor: procent, antal, kvoter. De jämförs som de står, utan omräkning."""
    if any(isinstance(v, float) and not float(v).is_integer() for v in varden if v is not None):
        return False
    return not ICKE_BELOPP.search(normalisera_namn(namn or "") + (" %" if "%" in (namn or "") else ""))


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
