# Källa: granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/jamforelse.py (ENHET_I_NAMN,
# NOTHANVISNING, NOTNUMMER_SIST, NAMNGIVNA_FRASER, SYNONYMER, jamforelsenamn, namnnyckel, _en_bokstav_vid_diakrit,
# samma_namn) och niva_a.py (flr_namn). Ändrat: bara namnmatchningen tas med, ingen radparning på likhetsgrad; fraserna
# för årets vinst/förlust och balanserad vinst/förlust är tillagda för resultatdispositionen.
"""Radnamn som de jämförs mellan delar av årsredovisningen och mellan åren.

Namnet visas alltid som det står. Bara jämförelsen bortser från enhet, nothänvisning, skiljetecken, mellanslag och
några bekräftade omskrivningar ("Av- och nedskrivningar" = "Avskrivningar och nedskrivningar").
"""
import re

from .belopp import normalisera_namn

ENHET_I_NAMN = re.compile(r"\((?:t?kr|tsek|ksek|kkr|sek|mkr|%)\)", re.I)
NOTHANVISNING = re.compile(r"\s*\bnot(?:er)?\s*\d{1,3}(?:\s*(?:,|och|&)\s*\d{1,3})*\s*$", re.I)
NOTNUMMER_SIST = re.compile(r"\s+\d{1,2}(?:\s*,\s*\d{1,2})*\s*$")
NAMNGIVNA_FRASER = [
    (r"\bav och nedskrivningar\b", "avskrivningar och nedskrivningar"),
    (r"\bför ändring\b", "förändring"),
    (r"\bbalanserad (?:vinst eller förlust|vinst|förlust)\b", "balanserat resultat"),
    (r"^balanserade vinstmedel$", "balanserat resultat"),
    (r"^årets (?:vinst|förlust)$", "årets resultat"),
    (r"\bavskrivningar utöver plan\b", "överavskrivningar"),
    (r"\bmedelantalet anställda\b", "medelantal anställda"),
    (r"\bföretagsinteckning\b", "företagsinteckningar"),
    (r"\bfastighetsinteckning\b", "fastighetsinteckningar"),
    (r"^res\b", "resultat"),
    (r"\bfin\b", "finansiella"),
] + [  # förfallotider i skuldnoter: samma uppgift skrivs olika mellan program och år ("5 år" / "fem år")
    (r"^(?:(?:skulder|lån|belopp) )?(?:som )?(?:förfaller(?: till betalning)?|ska(?:ll)? betalas|betalas|amorteras) "
     + tid + r"(?: efter balansdagen)?$", namn)
    for tid, namn in [(r"senare än (?:fem|5) år", "förfaller senare än fem år"),
                      (r"inom (?:ett|1) år", "förfaller inom ett år"),
                      (r"(?:mellan )?(?:ett|1) (?:och |till )?(?:fem|5) år", "förfaller mellan ett och fem år")]
]
SYNONYMER = [("periodiseringsfonder", "övriga obeskattade reserver")]
DIAKRITER = set("åäöÅÄÖ")


def jamforelsenamn(namn: str) -> str:
    """Radnamnet som det jämförs, aldrig som det visas."""
    t = ENHET_I_NAMN.sub(" ", str(namn or ""))
    t = NOTHANVISNING.sub("", t)
    t = NOTNUMMER_SIST.sub("", t)
    n = normalisera_namn(t)
    n = re.sub(r"\backumulerade?\b ?", "", n).strip()
    n = re.sub(r"^utgående (?=(redovisat|bokfört) värde)", "", n)
    for monster, ersattning in NAMNGIVNA_FRASER:
        n = re.sub(monster, ersattning, n)
    for grupp in SYNONYMER:
        if n in grupp:
            n = grupp[0]
    return re.sub(r"\s+", " ", n).strip()


def namnnyckel(namn: str) -> str:
    """Utan mellanslag, så att avstavningsfel från pdf:en ("Ränteint äkter") inte ger falsk skillnad."""
    return jamforelsenamn(namn).replace(" ", "")


def _en_bokstav_vid_diakrit(a: str, b: str) -> bool:
    """En enda bokstav fattas, är extra eller utbytt, intill eller på ett å, ä eller ö (felkodade pdf:er)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        ok = a[i + 1:] == b[i + 1:]
    else:
        lang, kort = (a, b) if len(a) > len(b) else (b, a)
        ok = lang[i + 1:] == kort[i:]
    narhet = a[max(0, i - 1):i + 2] + b[max(0, i - 1):i + 2]
    return ok and any(ch in DIAKRITER for ch in narhet)


def samma_namn(a: str, b: str) -> bool:
    ka, kb = namnnyckel(a), namnnyckel(b)
    return ka == kb or _en_bokstav_vid_diakrit(ka, kb)


# Rubriken i resultatdispositionen som skiljer medlen från hur de disponeras (issue #95): "disponeras så att",
# "Styrelsen och verkställande direktören föreslår att de till förfogande stående medlen disponeras enligt följande:",
# "Vinstmedlen behandlas så att". Den står på en egen rad utan belopp och slutar med frasen; hur lång raden är spelar
# ingen roll. Löpande text som bara nämner ordet ("... som disponeras av bolaget.") slutar inte med frasen.
DISPOSITIONSRUBRIK = re.compile(r"(?:^|\s)(?:disponeras(?: så att| enligt följande| på följande sätt)?"
                                r"|behandlas(?: så att| enligt följande| på följande sätt))$")


def ar_dispositionsrubrik(text: str) -> bool:
    """Raden är rubriken mellan medlen och dispositionen ("disponeras så att"). Anroparen ser till att raden saknar
    belopp och står i resultatdispositionen."""
    return bool(DISPOSITIONSRUBRIK.search(normalisera_namn(text)))
