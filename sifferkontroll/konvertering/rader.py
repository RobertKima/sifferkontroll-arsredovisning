"""En rad i layoutläge: fält med lägen, och vad fälten är (text, belopp, notnummer, kolumnrubrik).

Ett fält är en följd av ord med högst ett mellanslag emellan. Två eller fler mellanslag skiljer fälten åt, så
att postnamnet, notnumret och beloppen i varje kolumn blir egna fält med sina tecken-lägen. Lägena används för att
se vilka belopp som står i samma kolumn; inget belopp flyttas eller gissas.
"""
import re
from dataclasses import dataclass, field

from ..belopp import (MELLANSLAG, MINUS, ar_taltoken, dela_belopp, normalisera_namn, tolka_falt,
                      utan_tusentalspunkt)

FALT = re.compile(r"\S+(?: \S+)*")
ORD = re.compile(r"\S+")
# "2, 3" och "2 och 3" är flera noter. "47,6" utan mellanslag är ett decimaltal (soliditet), inte noter.
FLERA_NOTER = re.compile(r"^\d{1,3}(?:(?:,\s+|\s+och\s+|\s*&\s*)\d{1,3})+$")
OLASLIGT = "[?]"  # så skriver avläsaren ett belopp den inte kan läsa säkert (avlasning.py)
AR = r"(?:19|20)\d\d"
DATUM = rf"{AR}-\d\d-\d\d"
PERIOD = re.compile(
    rf"^(?:{AR}(?:/(?:\d\d|{AR}))?"  # 2026, 2025/26, 2025/2026
    rf"|[{MINUS}]?\s*{DATUM}\s*[{MINUS}]?\s*(?:{DATUM})?"  # 2026-12-31, 2026-01-01–, 2026-01-01–2026-12-31
    rf"|{AR}-\d\d\s*[{MINUS}]\s*{AR}-\d\d"  # 2025-07 – 2026-06
    r"|not|noter|kr|tkr|sek|ksek|mkr|msek)$",
    re.I,
)
# En enhet som står i ett eget fält: i kolumnhuvudet ("tkr   2026   2025") eller i raden mellan radnamnet och
# beloppen ("Nettoomsättning   tkr   22 386"). Den är ingen kolumn och ingen del av radnamnet (issue #20).
ENHET = r"\(?(?:[tm]?kr|[tkm]?sek|kkr|%|st|kr/(?:kvm|m2|m²))\)?"
ENHET_I_RAD = re.compile(rf"^{ENHET}$", re.I)
ETIKETT_I_HUVUD = re.compile(rf"^(?:belopp(?: i .*)?|not|{ENHET}|)$", re.I)
# Ett valutaord direkt efter ett belopp ("1 250 000  kronor", "14 212  tkr)") står i löptext, inte i en tabell
# (issue #49, #53). Enheten i en tabellrad står i kolumnhuvudet eller före beloppen.
VALUTA_EFTER = re.compile(r"^(?:kronor|kr|tkr|mkr|mnkr|msek|tsek|ksek|kkr|sek|miljoner|tusen)(?![a-zåäö])", re.I)
ARTAL = re.compile(r"\(?(?:19|20)\d\d\)?")
HUVUD_INDRAG = 20  # tecken: en rad som börjar längre in än så har ingen etikett till vänster


def _ar_mening(falt):
    """True när fälten är en mening i löptext som pdf-läsaren har delat med flera mellanslag (marginaljusterad text):
    ett belopp, inte ett årtal, följs direkt av ett valutaord, och antingen står minst fyra ord före det första
    beloppet eller fortsätter meningen med ett ord efter det. Raden blir då text, så att en parentes i den läses
    som jämförelseårets belopp och inte som ett minustecken i en tabellcell."""
    forsta = next((i for i, f in enumerate(falt) if f.typ == "belopp"), None)
    if forsta is None:
        return False
    valuta = [i for i in range(forsta, len(falt) - 1) if falt[i].typ == "belopp" and not ARTAL.fullmatch(falt[i].text)
              and falt[i + 1].typ in ("text", "period") and VALUTA_EFTER.match(falt[i + 1].text)]
    if not valuta:
        return False
    ord_fore = sum(len(f.text.split()) for f in falt[:forsta] if f.typ == "text")
    ord_efter = any(f.typ == "text" and re.match(r"[a-zåäö]", f.text) and not VALUTA_EFTER.match(f.text)
                    for f in falt[valuta[0] + 2:])
    return ord_fore >= 4 or ord_efter


@dataclass
class Falt:
    start: int
    slut: int  # index efter sista tecknet (högerkanten)
    text: str
    typ: str  # "text", "belopp", "not", "period"
    varde: object = None
    osaker: bool = False


@dataclass
class Rad:
    sida: int
    radnr: int  # rad på sidan, från 1
    ra: str
    falt: list = field(default_factory=list)

    @property
    def tom(self):
        return not self.falt

    @property
    def etikett(self):
        """Texten före första belopps- eller notfältet."""
        delar = []
        for f in self.falt:
            if f.typ in ("belopp", "not"):
                break
            delar.append(f.text)
        return " ".join(delar)

    @property
    def etikett_och_enhet(self):
        """(etiketten, enheten) när ett enhetsfält står mellan radnamnet och beloppen ("Soliditet   %   61,1"),
        annars (etiketten, None)."""
        delar = []
        for f in self.falt:
            if f.typ in ("belopp", "not"):
                break
            delar.append(f)
        if len(delar) >= 2 and len(delar) < len(self.falt) and ENHET_I_RAD.match(delar[-1].text):
            return " ".join(f.text for f in delar[:-1]), delar[-1].text
        return self.etikett, None

    @property
    def beloppsfalt(self):
        return [f for f in self.falt if f.typ in ("belopp", "not")]

    @property
    def textfalt_efter_etikett(self):
        ut, forbi = [], False
        for f in self.falt:
            if not forbi:
                forbi = True
                if f.typ == "text":
                    continue
            ut.append(f)
        return ut


def _ar_beloppstext(text):
    t = utan_tusentalspunkt(text.translate(MELLANSLAG)).strip()
    if re.fullmatch(rf"[{MINUS}]", t):
        return True
    toks = t.split()
    return bool(toks) and all(ar_taltoken(x) for x in toks)


def _dela_hopskrivna(start, text):
    """Ett fält med flera belopp som bara skiljs av ett mellanslag ("50 000 1 000 618") delas när det bara går
    på ett sätt. Annars None."""
    ord_ = [(m.start(), m.end(), m.group()) for m in ORD.finditer(text)]
    tokens = [o[2] for o in ord_]
    if any("," in t or "%" in t for t in tokens):
        return None
    losningar = []
    for antal in range(2, 7):
        for t in _delningar(tokens, antal):
            losningar.append(t)
    if len(losningar) != 1:
        return None
    ut, i = [], 0
    for grupp in losningar[0]:
        a, b = ord_[i][0], ord_[i + grupp - 1][1]
        ut.append((start + a, start + b, text[a:b]))
        i += grupp
    return ut


def _delningar(tokens, antal):
    """Alla delningar av tokens i `antal` belopp, som listor med antal token per belopp."""
    ut = []

    def rek(start, kvar, hittills):
        if kvar == 0:
            if start == len(tokens):
                ut.append(hittills)
            return
        for slut in range(start + 1, len(tokens) + 1):
            if len(dela_belopp(tokens[start:slut], 1)) == 1:
                rek(slut, kvar - 1, hittills + [slut - start])

    rek(0, antal, [])
    return ut


def tolka_rad(sida, radnr, ra):
    ra = utan_tusentalspunkt(ra.translate(MELLANSLAG)).replace("\t", "    ")
    rad = Rad(sida, radnr, ra)
    for m in FALT.finditer(ra):
        start, text = m.start(), m.group()
        if text == OLASLIGT:  # avläsaren kunde inte läsa beloppet på en skannad sida
            rad.falt.append(Falt(start, m.end(), text, "belopp", None, True))
            continue
        if PERIOD.match(text) and not re.fullmatch(r"\d{4}", text):
            rad.falt.append(Falt(start, m.end(), text, "period"))
            continue
        if FLERA_NOTER.match(text):
            rad.falt.append(Falt(start, m.end(), text, "not", ", ".join(re.findall(r"\d{1,3}", text))))
            continue
        if _ar_beloppstext(text):
            t = tolka_falt(text)
            if t["osaker"]:
                delar = _dela_hopskrivna(start, text)
                if delar:
                    for a, b, d in delar:
                        td = tolka_falt(d)
                        rad.falt.append(Falt(a, b, d, "belopp", td["varde"], td["osaker"]))
                    continue
            rad.falt.append(Falt(start, m.end(), text, "belopp", t["varde"], t["osaker"]))
            continue
        rad.falt.append(Falt(start, m.end(), text, "text"))
    if _ar_mening(rad.falt):
        rad.falt = [Falt(rad.falt[0].start, rad.falt[-1].slut, " ".join(f.text for f in rad.falt), "text")]
    return rad


def ar_kolumnhuvud(rad, ar_avsnittsrubrik=False):
    """True när raden är kolumnrubriker: år eller datum ("2026", "2026-12-31", "2025/26"), "Not", eller två eller
    fler textrubriker med stora mellanrum (t.ex. Aktiekapital, Balanserat resultat, Totalt) utan belopp. En rad
    som börjar längre in än HUVUD_INDRAG har ingen etikett: alla fält är rubriker."""
    if rad.tom:
        return False
    etikett_falt = rad.falt[0] if rad.falt[0].typ == "text" else None
    if etikett_falt is not None and etikett_falt.start >= HUVUD_INDRAG and len(rad.falt) >= 2:
        # Högerställda rubriker utan etikett till vänster ("      Aktie-   Fritt eget   Totalt eget"): det
        # första fältet är en kolumnrubrik, inte radens namn (issue #40).
        etikett_falt = None
    rest = rad.falt[1:] if etikett_falt else rad.falt
    if not rest:
        return False
    etikett = etikett_falt.text if etikett_falt else ""
    etikett_ok = ar_avsnittsrubrik or bool(ETIKETT_I_HUVUD.match(etikett.strip().rstrip(":")))
    ar_ = [f for f in rest if f.typ == "belopp" and re.fullmatch(AR, f.text)]
    perioder = [f for f in rest if f.typ == "period"]
    texter = [f for f in rest if f.typ == "text"]
    belopp = [f for f in rest if f.typ in ("belopp", "not") and f not in ar_]
    if belopp:
        return False
    if (ar_ or perioder) and not texter:
        return etikett_ok or not etikett_falt or bool(perioder)
    antal = len(texter) + len(perioder) + len(ar_)
    if all(len(f.text) <= 40 for f in texter) and ((etikett_ok and antal >= 2) or antal >= 3):
        return True
    return False


def normaliserad_etikett(rad):
    return normalisera_namn(rad.etikett)
