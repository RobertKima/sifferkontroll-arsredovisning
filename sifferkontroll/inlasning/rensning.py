"""Rensa layouttexten från sådant som inte hör till årsredovisningen: dubbelskriven text och sidnummer.

**Dubbelskriven text.** Vissa program gör fetstil genom att skriva samma text två gånger på samma plats ("fejkad
fetstil"). Textlagret får då varje fet text två gånger i rad: "Årets resultatÅrets resultat", "166 821166 821".
Den första kopian står där texten står på sidan, så den behålls och dubbletten blir blanksteg; övriga kolumner står
kvar på samma plats. Rensningen görs bara när dokumentet tydligt har fenomenet (minst DUBBEL_MINST rader som börjar
med en dubbelskriven text på minst sex tecken), så att ett vanligt dokument aldrig ändras. En kopia måste vara
minst tre tecken, börja på ett ord, varken börja eller sluta med blanksteg och inte bara vara siffror ("166 821"
duger, "123" inte), så att ett belopp som "1 000 000" aldrig kortas.

**Sidnummer.** "2 (7)", "Sida 2 av 7", "3/7" och "- 3 -" i sidans tre första eller tre sista rader blir
blanksteg, så att de inte läses som belopp. Ett ensamt tal på en egen rad bland de två sista raderna räknas också.

Inget belopp i årsredovisningen ändras: bara dubbletter och sidnummer tas bort.
"""
import re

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
