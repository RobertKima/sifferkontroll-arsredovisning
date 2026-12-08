# Källa: granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/ar_util.py (MINUS, TUSENTAL,
# normalisera_namn, _ar_grupp_ok, _till_tal, dela_belopp). Ändrat: ett fält i taget och egna namn; tolkningen av
# tusentalsgrupper är densamma.
"""Tolka belopp som de skrivs i svenska årsredovisningar.

Belopp skrivs med mellanslag som tusentalsavgränsare ("1 234 567"; någon gång punkt, "1.234.567"), minus som -, − eller –, ibland inom parentes
för negativa belopp, och ett ensamt tankstreck betyder noll. Ett fält som kan delas i belopp på mer än ett sätt
blir osäkert, så att ingen kontroll räknar med ett gissat tal.
"""
import re
import unicodedata

MINUS = "-−–—"
# Hårda och smala mellanslag som program sätter som tusentalsavgränsare (U+00A0, U+2000–U+200A, U+202F, U+205F,
# U+3000). De blir vanliga mellanslag, ett tecken mot ett, så att kolumnlägena står kvar.
MELLANSLAG = str.maketrans({c: " " for c in "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009"
                                             "\u200a\u202f\u205f\u3000"})
# Punkt som tusentalsavgränsare: bara exakt tre siffror mellan punkterna, och inget decimalkomma efter. "1.5",
# "31.12.2026" och "1.234,5" lämnas som de är (och läses då inte som belopp).
_TUSENTALSPUNKT = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?![\d.]|,\d)")
_TOKEN = re.compile(rf"^[{MINUS}]?\(?\d+(?:,\d+)?\)?%?$")
_NOLL = re.compile(rf"^[{MINUS}]$")
TUSENTAL = re.compile(r"(?<![a-zåäö])(?:tkr|ksek|tsek|kkr|tusen(?:tals)? kronor)(?![a-zåäö])", re.I)
MILJONER = re.compile(r"(?<![a-zåäö])(?:mkr|msek|miljoner kronor)(?![a-zåäö])", re.I)


def utan_tusentalspunkt(text: str) -> str:
    """Punkter som tusentalsavgränsare blir mellanslag, ett tecken mot ett, så att kolumnlägena står kvar."""
    return _TUSENTALSPUNKT.sub(lambda m: m.group().replace(".", " "), text)


def normalisera_namn(text: str) -> str:
    """Gemener, bindestreck och skiljetecken som mellanslag, ett mellanslag mellan orden."""
    text = unicodedata.normalize("NFC", text or "").lower()
    text = re.sub(r"[–—\-]", " ", text)
    text = re.sub(r"[^a-zåäöéü0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def ar_taltoken(t: str) -> bool:
    return bool(_TOKEN.match(t))


def _grupp_ok(tokens) -> bool:
    """Ett belopp: första token 1–3 siffror (med ev. minus eller parentes), resten exakt 3 siffror."""
    if not tokens:
        return False
    forsta = tokens[0].lstrip(MINUS).strip("()")
    if len(forsta) > 1 and forsta.startswith("0"):
        return False  # ett belopp börjar aldrig med 0 ("000" är en tusentalsgrupp, inte ett eget belopp)
    if not forsta.isdigit() or not 1 <= len(forsta) <= 3:
        return len(tokens) == 1 and forsta.isdigit()  # hopskrivet belopp utan tusentalsgrupper
    resten = [t.rstrip(")") if i == len(tokens) - 2 else t for i, t in enumerate(tokens[1:])]
    return all(t.isdigit() and len(t) == 3 for t in resten)


def _till_tal(tokens) -> int:
    text = "".join(tokens)
    negativ = text[0] in MINUS or (text.startswith("(") and text.endswith(")"))
    varde = int(re.sub(r"\D", "", text))
    return -varde if negativ else varde


def dela_belopp(tokens, antal):
    """Alla sätt att dela heltalstoken i exakt `antal` belopp. En lista med tolkningar (listor med heltal)."""
    resultat = []

    def rek(start, kvar, hittills):
        if kvar == 0:
            if start == len(tokens):
                resultat.append(hittills)
            return
        for slut in range(start + 1, len(tokens) + 1):
            del_ = tokens[start:slut]
            if _grupp_ok(del_):
                rek(slut, kvar - 1, hittills + [_till_tal(del_)])

    rek(0, antal, [])
    return resultat


def tolka_falt(text: str):
    """Ett beloppsfält ur en tabellcell.

    Returnerar {"text", "varde", "osaker"}: varde är ett heltal, ett decimaltal (procent, nyckeltal) eller None;
    osaker är True när fältet inte entydigt är ett belopp. Ett ensamt tankstreck är noll.
    """
    t = utan_tusentalspunkt((text or "").translate(MELLANSLAG)).strip()
    if not t:
        return {"text": "", "varde": None, "osaker": False}
    if _NOLL.match(t):
        return {"text": t, "varde": 0, "osaker": False}
    tokens = t.split()
    if not all(ar_taltoken(x) for x in tokens):
        return {"text": t, "varde": None, "osaker": True}
    if any("," in x or "%" in x for x in tokens):
        if len(tokens) != 1:
            return {"text": t, "varde": None, "osaker": True}
        x = tokens[0]
        neg = x[0] in MINUS or (x.startswith("(") and x.endswith(")"))
        v = float(re.sub(rf"[{MINUS}()%]", "", x).replace(",", "."))
        return {"text": t, "varde": -v if neg else v, "osaker": False}
    tolkningar = dela_belopp(tokens, 1)
    if len(tolkningar) == 1:
        return {"text": t, "varde": tolkningar[0][0], "osaker": False}
    return {"text": t, "varde": None, "osaker": True}


def enhet_i_text(text: str):
    """"tkr", "mkr" eller None när texten anger en enhet för beloppen."""
    if TUSENTAL.search(text or ""):
        return "tkr"
    if MILJONER.search(text or ""):
        return "mkr"
    return None


def formatera(v, decimaler=None) -> str:
    """Ett belopp som det skrivs i en årsredovisning: 1 234 567 och -1 234. Med decimaler (procent, nyckeltal)
    skrivs talet med så många decimaler: 58,0."""
    if v is None:
        return ""
    if decimaler:
        return f"{v:.{decimaler}f}".replace(".", ",")
    if isinstance(v, float) and not v.is_integer():
        return f"{v:.1f}".replace(".", ",")
    v = int(v)
    s = f"{abs(v):,}".replace(",", " ")
    return f"-{s}" if v < 0 else s
