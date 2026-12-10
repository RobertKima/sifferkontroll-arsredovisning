"""Avbryt avläsningen efter underskrifterna (issue #60).

Det som står efter styrelsens underskrifter (en efterhängd revisionsberättelse, signeringstjänstens verifikat och
logg) innehåller inga belopp som kontrolleras. Sidorna läses inte in och ger inga rader i rapporten, och rapporten
anger att avläsningen avbröts och efter vilken sida.

Underskriftsavsnittet känns igen på sin rubrik ("Underskrifter") eller på ort-och-datum-raden ("Örebro den 19 mars
2027") utan belopp. Sidorna som bara fortsätter underskrifterna (streck, namn, titlar, "Min revisionsberättelse har
lämnats ...") hör till avsnittet. Första sidan som är något annat, och allt efter den, läses inte.

Skyddet mot att kapa för tidigt: finns det efter underskrifterna en rubrik för en del som kontrolleras (resultat-
räkning, balansräkning, noter ...) eller en notrubrik, är det inte det riktiga underskriftsavsnittet och inget
avbryts. Skannade sidor utan avläsning kan inte ses; de läses av först (avlasning.py) och avbrottet prövas på
läsningen. En skannad sida efter underskrifterna kapas utan att läsas.

Underskrifterna avgörs på text, inte på någon layout: samma regler för pdf, Excel och textfil.
"""
import re
from dataclasses import replace

from ..belopp import normalisera_namn
from .avsnitt import TABELLDELAR, ar_ort_och_datum, avsnittstyp, notrubrik
from .rader import tolka_rad

ROLLER = re.compile(
    r"^(?:styrelse(?:ordförande|ledamot|suppleant)|ordförande|ledamot|suppleant|verkställande direktör|vd|"
    r"(?:auktoriserad|godkänd|extern|vald)?\s*revisor|revisorssuppleant|likvidator|firmatecknare|"
    r"huvudansvarig revisor|lekmannarevisor)(?:\s+och\s+\w+)?$")
FORTSATTNING = re.compile(r"(?:revisionsberättelse|revisorsberättelse)\s+har\s+(?:lämnats|avgivits)", re.I)
STRECK = re.compile(r"^[\s_\-–.·…]{4,}$")
NAMN = re.compile(r"^[A-ZÅÄÖ][\w'’-]*(?:\s+[A-ZÅÄÖ][\w'’-]*){0,3}$")


def _etikett(r):
    return " ".join(r.split())


def _rader(sida, rader):
    return [tolka_rad(sida, i, ra) for i, ra in enumerate(rader, start=1)]


def _ar_kandidat(rader, i):
    """Ort-och-datum-raden, eller rubriken "Underskrifter" när nästa rad är underskriftsinnehåll och inte en annan
    rubrik (rubriken i en innehållsförteckning följs av nästa rubrik)."""
    r = rader[i]
    if r.tom or not r.falt:
        return False
    if r.beloppsfalt and not FORTSATTNING.search(r.etikett):
        return False
    if ar_ort_och_datum(r.etikett) or FORTSATTNING.search(r.etikett):
        return True  # "Min revisionsberättelse har lämnats 2026-10-19" står bara bland underskrifterna
    if avsnittstyp(r.etikett) != "underskrifter":
        return False
    nasta = next((x for x in rader[i + 1:] if not x.tom), None)
    return nasta is not None and _ar_underskriftsrad(nasta.ra) and not (
        avsnittstyp(nasta.etikett) not in (None, "underskrifter"))


def _ar_tabelldel(r):
    """Rubrik för en del som kontrolleras, eller en notrubrik (också med årtal till höger)."""
    if r.tom or not r.falt or r.falt[0].typ not in ("text", "period"):
        return False
    if avsnittstyp(r.falt[0].text) in TABELLDELAR:
        return True
    return bool(notrubrik(r.etikett))


def _ar_underskriftsrad(ra):
    """Raden kan stå på en sida som bara fortsätter underskrifterna."""
    t = _etikett(ra)
    if avsnittstyp(t) not in (None, "underskrifter"):
        return False  # en annan rubrik är aldrig underskrift
    if not t or STRECK.match(t) or FORTSATTNING.search(t) or ar_ort_och_datum(t):
        return True
    n = normalisera_namn(t)
    if ROLLER.match(n) or avsnittstyp(t) == "underskrifter":
        return True
    return bool(NAMN.match(t)) and not re.search(r"\d", t) and len(t) <= 40


def _fortsatter(rader):
    return all(_ar_underskriftsrad(ra) for ra in rader)


def _revisionsrubrik(ra):
    return avsnittstyp(_etikett(ra)) == "revisionsberattelse"


_KOLUMNRUBRIK = r"(19|20)\d\d|[-−–—]|noter?|(belopp i )?(t|m)?(kr|sek)|(t|m)?kronor"


def _har_sett_tabell(tolkade, tidigare, rader_fore):
    """Resultaträkning eller balansräkning som rubrik före kandidaten (sidorna före den och raderna före den).

    Innehållsförteckningens rader räknas inte: de har sidnumret som belopp, eller står under rubriken Innehåll."""
    def rubrik(r):
        if r.tom or not r.falt or r.falt[0].typ not in ("text", "period"):
            return False
        if avsnittstyp(r.falt[0].text) not in ("resultatrakning", "balansrakning"):
            return False
        # Efter rubriken får bara kolumnrubriker stå: år, period, streck, Not eller enhet. Allt annat (sidnummer,
        # "5-6", "s. 4") är en innehållsförteckning.
        return all(f.typ == "period" or re.fullmatch(_KOLUMNRUBRIK, f.text.strip(), re.IGNORECASE)
                   for f in r.falt[1:])

    def tabell(rader):
        i_forteckning = False
        for r in rader:
            if not r.tom and r.falt and r.falt[0].typ == "text" and avsnittstyp(r.falt[0].text) == "innehall":
                i_forteckning = True
            elif i_forteckning and not r.tom and r.falt and avsnittstyp(r.falt[0].text) is None:
                i_forteckning = False
            if not i_forteckning and rubrik(r):
                return True
        return False

    rader = [r for nr in tidigare[:-1] if nr in tolkade for r in tolkade[nr]] + list(rader_fore)
    return tabell(rader)


def hitta(sidor, okanda=frozenset()):
    """Avbrottet för sidor = [(sidnummer, [rader])] i ordning, eller None när inget avbryts.

    okanda: sidor som inte kan läsas (skannade utan avläsning). De kan inte vara underskrifter och räknas inte som
    fortsättning, men de kapas när de står efter underskrifterna.

    Returnerar {"efter_sida", "forsta_avskuren", "avskurna_sidor", "ej_lasta_sidor", "avkortad_sida"}, där
    avkortad_sida är sidan som underskrifterna står på när en rubrik efter dem (revisionsberättelsen) står på samma
    sida och raderna från den kapas."""
    tolkade = {nr: _rader(nr, rader) for nr, rader in sidor if nr not in okanda}
    nummer = [nr for nr, _ in sidor]
    for i, nr in enumerate(nummer):
        if nr in okanda:
            continue
        rader = tolkade[nr]
        k = next((j for j in range(len(rader)) if _ar_kandidat(rader, j)), None)
        if k is None:
            continue
        # Skydd: en del som kontrolleras efter kandidaten betyder att det inte var slutet.
        if any(_ar_tabelldel(r) for r in rader[k + 1:]) or any(
                _ar_tabelldel(r) for n2 in nummer[i + 1:] if n2 not in okanda for r in tolkade[n2]):
            continue
        # Skydd: sidor som inte kan läsas efter kandidaten kan hålla resten av årsredovisningen (en ort-och-datum-rad
        # på en tidig textsida, till exempel ett fastställelseintyg). Då kapas bara efter en kontrollerad del
        # (resultaträkning eller balansräkning) som setts före kandidaten.
        if any(n2 in okanda for n2 in nummer[i + 1:]) and not _har_sett_tabell(tolkade, nummer[:i + 1], rader[:k]):
            continue
        # Revisionsberättelsens rubrik efter underskrifterna kapar sidan vid rubriken.
        radtexter = dict(sidor)[nr]
        rubrik = next((j for j in range(k + 1, len(radtexter)) if _revisionsrubrik(radtexter[j])), None)
        slut, avkortad = i, (nr if rubrik is not None else None)
        if rubrik is None:
            for j in range(i + 1, len(nummer)):
                n2 = nummer[j]
                rader2 = dict(sidor)[n2]
                if n2 in okanda:
                    break
                r2 = next((x for x, ra in enumerate(rader2) if _revisionsrubrik(ra)), None)
                if r2 is not None and any(x.strip() for x in rader2[:r2]) and _fortsatter(rader2[:r2]):
                    slut, avkortad, rubrik = j, n2, r2  # sidan fortsätter underskrifterna fram till rubriken
                    break
                if not _fortsatter(rader2):
                    break
                slut = j
        if slut + 1 >= len(nummer) and avkortad is None:
            return None  # inget efter underskrifterna: inget avbryts
        avskurna = nummer[slut + 1:]
        return {"efter_sida": nummer[slut], "forsta_avskuren": avskurna[0] if avskurna else None,
                "avskurna_sidor": avskurna, "ej_lasta_sidor": [n for n in avskurna if n in okanda],
                "avkortad_sida": avkortad, "_rubrikrad": rubrik}
    return None


def beskriv(a):
    """Meningen som rapporten och utskriften visar."""
    sidor = a["avskurna_sidor"]
    if a.get("avkortad_sida"):
        text = (f"Avläsningen avbröts efter underskrifterna på sida {a['efter_sida']}: det som står efter dem på "
                "samma sida")
        text += f" och sida {_spann(sidor)}" if sidor else ""
    else:
        text = (f"Avläsningen avbröts efter underskrifterna på sida {a['efter_sida']}: sida {_spann(sidor)}")
    text += " lästes inte (till exempel revisionsberättelse eller signeringstjänstens logg)."
    if a["ej_lasta_sidor"]:
        text += (f" Sidorna {_spann(a['ej_lasta_sidor'])} är skannade och kunde inte ses; att de bara innehåller det "
                 "som hör till efter underskrifterna är antaget.")
    return text


def _spann(sidor):
    """"7", "7-9" eller "7, 9, 10-11"."""
    ut, i = [], 0
    while i < len(sidor):
        j = i
        while j + 1 < len(sidor) and sidor[j + 1] == sidor[j] + 1:
            j += 1
        ut.append(str(sidor[i]) if i == j else f"{sidor[i]}-{sidor[j]}")
        i = j + 1
    return ", ".join(ut)


def avbryt(inlast):
    """Inläsningen utan sidorna efter underskrifterna, med inlast.avbrott satt. Samma objekt när inget avbryts."""
    if getattr(inlast, "avbrott", None):
        return inlast  # redan avbruten
    a = hitta(inlast.sidor, set(inlast.skannade_sidor))
    if a is None:
        return inlast
    kvar = []
    for nr, rader in inlast.sidor:
        if nr <= a["efter_sida"]:
            kvar.append((nr, rader[:a["_rubrikrad"]] if nr == a.get("avkortad_sida") else rader))
    avskurna = set(a["avskurna_sidor"])
    a = {k: v for k, v in a.items() if not k.startswith("_")}
    a["text"] = beskriv(a)
    return replace(inlast, sidor=kvar, skannade_sidor=[s for s in inlast.skannade_sidor if s not in avskurna],
                   avbrott=a)
