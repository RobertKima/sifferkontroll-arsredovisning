"""Rensa layouttexten från sådant som inte hör till årsredovisningen: dubbelskriven text, sidnummer och
sidhuvud/sidfot.

**Dubbelskriven text.** Vissa program gör fetstil genom att skriva samma text två gånger på samma plats ("fejkad
fetstil"). Textlagret får då varje fet text två gånger i rad: "Årets resultatÅrets resultat", "166 821166 821".
Den första kopian står där texten står på sidan, så den behålls och dubbletten blir blanksteg; övriga kolumner står
kvar på samma plats. Rensningen görs bara när dokumentet tydligt har fenomenet (minst DUBBEL_MINST rader som börjar
med en dubbelskriven text på minst sex tecken), så att ett vanligt dokument aldrig ändras. En kopia måste vara
minst tre tecken, börja på ett ord, varken börja eller sluta med blanksteg och inte bara vara siffror ("166 821"
duger, "123" inte), så att ett belopp som "1 000 000" aldrig kortas.

**Sidnummer.** "2 (7)", "Sida 2 av 7", "3/7" och "- 3 -" i sidans tre första eller tre sista rader blir
blanksteg, så att de inte läses som belopp. Ett ensamt tal på en egen rad bland de två sista raderna räknas också.

**Sidhuvud och sidfot.** En rad bland sidans tre första (eller tre sista) rader som står på minst hälften av sidorna
och minst två sidor, med samma text bortsett från siffror och blanksteg ("sida 3", datum), är sidhuvud eller sidfot:
bolagsnamn med organisationsnummer, "Årsredovisning 2026", en adress. Den blir blanksteg, så att den varken läses
som text eller belopp och radnumren står kvar. En rad som bara står en gång, som rubriken på första sidan, rörs inte.
Raden måste ha bokstäver och får varken ha kolumnrubriker ("Belopp i kr", "Not", "Noter") eller ett fält som bara
är tal, hur kort det än är ("Årets resultat   120   95" i tkr): en sådan rad hör till årsredovisningen och står kvar.
Undantagen är ett årtal och ett tal på högst tre siffror först eller sist på raden som är olika på varje sida
(sidnumret). Organisationsnummer ("556677-8899"), "Sida 3" och datum är inga talfält, så de försvinner med sidhuvudet.

Inget belopp i årsredovisningen ändras: bara dubbletter, sidnummer, sidhuvuden och sidfötter tas bort.
"""
import re

from ..belopp import MELLANSLAG, MINUS, ar_taltoken, utan_tusentalspunkt

DUBBEL_MINST = 3
_SIDNUMMER = re.compile(r"^(?:sida\s+)?\d{1,3}\s*(?:\(\s*\d{1,3}\s*\)|(?:av|/)\s*\d{1,3})$|^[-–]\s*\d{1,3}\s*[-–]$", re.I)
_FALT = re.compile(r"\S+(?: \S+)*")


def _dubbel_vid(s, i, mellanslag=False):
    """Längden på kopian om s har samma text två gånger i rad med start i i, annars 0. Med mellanslag får ett
    blanksteg stå mellan kopiorna (spärrad text), men bara för text med bokstäver på minst sex tecken."""
    n = len(s)
    for langd in range(3, (n - i) // 2 + 1):
        u = s[i:i + langd]
        if u[0] == " " or u[-1] == " " or u.isdigit():
            continue
        if s[i + langd:i + 2 * langd] == u:
            return langd, 0
        if (mellanslag and langd >= 6 and re.search(r"[A-Za-zÅÄÖåäö]", u)
                and s[i + langd:i + langd + 1] == " " and s[i + langd + 1:i + 2 * langd + 1] == u):
            return langd, 1
    return 0, 0


def _utan_dubbletter(rad):
    """Raden med varje dubbelskriven text ersatt av en kopia följd av blanksteg (samma längd på raden)."""
    s, i, slut = rad, 0, -1
    while i < len(s):
        if s[i] != " " and (i == 0 or s[i - 1] == " " or i == slut):
            langd, glapp = _dubbel_vid(s, i, mellanslag=True)
            if langd:
                s = s[:i + langd] + " " * (langd + glapp) + s[i + 2 * langd + glapp:]
                i += langd
                slut = i
                continue
        i += 1
    return s


def har_dubbeltext(sidor):
    antal = 0
    for _, rader in sidor:
        for r in rader:
            t = r.lstrip()
            langd, _ = _dubbel_vid(t, 0, mellanslag=True)
            if langd >= 6:
                antal += 1
                if antal >= DUBBEL_MINST:
                    return True
    return False


def utan_dubbeltext(sidor):
    """(sidor, lagningar) utan dubbelskriven text, eller oförändrat om dokumentet inte har fenomenet."""
    if not har_dubbeltext(sidor):
        return sidor, []
    ut = [(nr, [_utan_dubbletter(r) for r in rader]) for nr, rader in sidor]
    return ut, ["dubbelskriven text (fejkad fetstil) lästes en gång"]


def _utan_sidnummer_pa_raden(r):
    for m in _FALT.finditer(r):
        if _SIDNUMMER.match(m.group()):
            r = r[:m.start()] + " " * (m.end() - m.start()) + r[m.end():]
    return r.rstrip()


def utan_sidnummer(sidor):
    """(sidor, lagningar) utan sidnummer i sidhuvud och sidfot."""
    ut, antal = [], 0
    for nr, rader in sidor:
        rader = list(rader)
        icketomma = [i for i, r in enumerate(rader) if r.strip()]
        for i in icketomma[:3] + icketomma[-3:]:
            ny = _utan_sidnummer_pa_raden(rader[i])
            if ny != rader[i].rstrip():
                rader[i] = ny
                antal += 1
        for i in icketomma[-2:]:
            if re.fullmatch(r"\s*\d{1,3}\s*", rader[i]) and i not in icketomma[:3]:
                rader[i] = ""
                antal += 1
        ut.append((nr, rader))
    return ut, ([f"sidnummer togs bort ({antal} st)"] if antal else [])


KANT = 3  # så många rader överst och nederst på sidan som kan vara sidhuvud eller sidfot
_TABELLORD = re.compile(r"^(?:belopp(?: i .*)?|(?:t|m)?kr|k?sek|not|noter)$", re.I)
_AR = re.compile(r"^(?:19|20)\d\d$")


def _kantrader(rader):
    """Index för de icketomma raderna överst och nederst: [("topp", i), ..., ("botten", i), ...]."""
    icketomma = [i for i, r in enumerate(rader) if r.strip()]
    topp = icketomma[:KANT]
    return [("topp", i) for i in topp] + [("botten", i) for i in icketomma[-KANT:] if i not in topp]


def _talfalt(falt):
    """True när fältet bara är tal ("120", "1 250 000", "(95)", "47,6") eller ett ensamt streck ("-", "–")."""
    t = utan_tusentalspunkt(falt.translate(MELLANSLAG)).strip()
    if re.fullmatch(rf"[{MINUS}]", t):
        return True
    toks = t.split()
    return bool(toks) and all(ar_taltoken(x) for x in toks)


def _som_sidhuvud(rad):
    """(kan raden vara sidhuvud eller sidfot, talet i radens kant som kan vara ett sidnummer eller None).

    Raden måste ha bokstäver och får inte ha kolumnrubriker eller något fält som bara är tal, hur kort talet än är
    ("Årets resultat   120   95" i en årsredovisning i tkr står kvar). Undantagen är ett årtal ("2026") och ett tal
    på högst tre siffror först eller sist på raden, som kan vara sidnumret; utan_sidhuvud godtar det bara om det är
    olika på varje sida."""
    if not re.search(r"[^\W\d_]", rad):
        return False, None
    falt = [m.group() for m in _FALT.finditer(rad)]
    kant = None
    for j, f in enumerate(falt):
        if _TABELLORD.match(f.rstrip(":")):
            return False, None
        if not _talfalt(f) or _AR.match(f):
            continue
        if kant is None and j in (0, len(falt) - 1) and re.fullmatch(r"\d{1,3}", f):
            kant = int(f)
            continue
        return False, None
    return True, kant


def _nyckel(rad):
    """Raden med varje tal som # och blanksteg ihopslagna: "sida 3" och "sida 4" blir samma rad."""
    return " ".join(re.sub(r"\d+", "#", rad).split())


def utan_sidhuvud(sidor):
    """(sidor, lagningar) utan rader som upprepas överst eller nederst på flera sidor (sidhuvud och sidfot)."""
    ut, lag, _ = utan_sidhuvud_och_texter(sidor)
    return ut, lag


def utan_sidhuvud_och_texter(sidor):
    """(sidor, lagningar, sidhuvuden): som utan_sidhuvud, och dessutom texten i de borttagna raderna överst på
    sidorna, en gång var och i den ordning de först stod. Bolagsnamnet står ofta där (issue #18)."""
    n = len(sidor)
    if n < 2:
        return sidor, [], []
    forekomst, sidnummer = {}, {}
    for s, (_, rader) in enumerate(sidor):
        for kant, i in _kantrader(rader):
            ok, tal = _som_sidhuvud(rader[i])
            if ok:
                nyckel = (kant, _nyckel(rader[i]))
                forekomst.setdefault(nyckel, set()).add(s)
                sidnummer.setdefault(nyckel, []).append(tal)
    grans = max(2, (n + 1) // 2)
    # ett tal i radens kant är sidnumret bara om det är olika på varje sida; samma tal är ett belopp
    upprepade = {k for k, s in forekomst.items() if len(s) >= grans
                 and (all(t is None for t in sidnummer[k]) or len(set(sidnummer[k])) == len(sidnummer[k]))}
    if not upprepade:
        return sidor, [], []
    ut, antal, texter, huvuden = [], 0, [], []
    for nr, rader in sidor:
        rader = list(rader)
        for kant, i in _kantrader(rader):
            if (kant, _nyckel(rader[i])) in upprepade and _som_sidhuvud(rader[i])[0]:
                t = " ".join(rader[i].split())
                if t not in texter:
                    texter.append(t)
                if kant == "topp" and t not in huvuden:
                    huvuden.append(t)
                rader[i] = ""
                antal += 1
        ut.append((nr, rader))
    return ut, [f"sidhuvud och sidfot togs bort ({antal} rader: " + "; ".join(t[:60] for t in texter[:3])
                + ("; …" if len(texter) > 3 else "") + ")"], huvuden
