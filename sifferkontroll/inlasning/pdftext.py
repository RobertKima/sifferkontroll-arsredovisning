# Källa: granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/pdftext.py. Oförändrad.
"""Öppna en pdf för textutdrag och laga två kända fel i textlagret (pilotfynd 2026-11-27, 0.6.35).

1. **Sidor som är ett enda formulärobjekt** (t.ex. pdf:er från llPDFLib): sidans innehåll är bara
   "q /IF0 Do Q", och texten ligger i formulärobjektet. pypdf:s layoutläge går inte in i formulärobjekt och gav
   0 rader, så årsredovisningen saknade bolag, resultat- och balansräkning. Formulärobjektet läggs här direkt
   på sidan (med sin /Matrix), så att layoutläget ser texten.
2. **Felkodade å, ä och ö** (t.ex. pdf:er som Penneo har signerat och Ghostscript byggt om): bokstäver utanför
   grundkodningen ligger i egna små TrueType-typsnitt med koderna 32, 33, 34 …, utan /Encoding och med en /ToUnicode
   som bara säger kod = tecken.
   pypdf läser dem då som mellanslag, "!", "\"", "#", "$", så att "Resultaträkning" blev "Resultatr\"kning" och
   rubrikerna inte hittades. Varje sådan bokstav är i typsnittet en sammansatt glyf: grundbokstav + accent.
   Grundbokstaven känns igen genom att dess glyfdata är byte för byte samma som bokstaven i ett vanligt kodat
   typsnitt med samma namn i samma pdf, och accenten genom formen (två punkter bredvid varandra = trema, en ring
   = ring). Typsnittet får sedan en /Encoding med /Differences, så att pypdf läser rätt bokstav. Bokstäver som
   inte går att känna igen säkert lämnas som de är (gissas aldrig).

Inga nya bibliotek: TrueType-tabellerna läses med struct.

Användning i kedjan: oppna(path) i stället för PdfReader(path). lagningar(reader) säger vad som lagades.
"""
import functools
import importlib
import logging
import re
import struct
from pathlib import Path

# Sammansatta glyfer: (grundbokstav, accent) -> glyfnamn i PDF:ens standardlista.
ACCENTER = {("a", "trema"): "adieresis", ("a", "ring"): "aring", ("o", "trema"): "odieresis",
            ("A", "trema"): "Adieresis", ("A", "ring"): "Aring", ("O", "trema"): "Odieresis",
            ("u", "trema"): "udieresis", ("U", "trema"): "Udieresis", ("e", "trema"): "edieresis"}
GRUNDBOKSTAVER = "aoAOuUe"


# --- TrueType ----------------------------------------------------------------------

def _tabeller(d):
    n = struct.unpack(">H", d[4:6])[0]
    ut = {}
    for i in range(n):
        tag, _, off, ln = struct.unpack(">4sIII", d[12 + 16 * i:28 + 16 * i])
        ut[tag.decode("latin-1")] = (off, ln)
    return ut


def _kod_till_glyf(d, t):
    """Kod -> glyf-id ur cmap (1,0) format 0, eller (3,0) format 4 (symboltypsnitt, koder 0xF0xx)."""
    if "cmap" not in t:
        return None
    o = t["cmap"][0]
    nt = struct.unpack(">H", d[o + 2:o + 4])[0]
    sub = {}
    for i in range(nt):
        pid, eid, so = struct.unpack(">HHI", d[o + 4 + 8 * i:o + 12 + 8 * i])
        sub[(pid, eid)] = o + so
    if (1, 0) in sub and struct.unpack(">H", d[sub[(1, 0)]:sub[(1, 0)] + 2])[0] == 0:
        s = sub[(1, 0)]
        return {k: g for k, g in enumerate(d[s + 6:s + 262])}
    for nyckel in ((3, 0), (3, 1)):
        if nyckel in sub and struct.unpack(">H", d[sub[nyckel]:sub[nyckel] + 2])[0] == 4:
            return _format4(d, sub[nyckel], 0xF000 if nyckel == (3, 0) else 0)
    return None


def _format4(d, s, bas):
    segx2 = struct.unpack(">H", d[s + 6:s + 8])[0]
    n = segx2 // 2
    slut = struct.unpack(f">{n}H", d[s + 14:s + 14 + segx2])
    start = struct.unpack(f">{n}H", d[s + 16 + segx2:s + 16 + 2 * segx2])
    delta = struct.unpack(f">{n}h", d[s + 16 + 2 * segx2:s + 16 + 3 * segx2])
    ro_pos = s + 16 + 3 * segx2
    ro = struct.unpack(f">{n}H", d[ro_pos:ro_pos + segx2])
    ut = {}
    for i in range(n):
        for c in range(start[i], slut[i] + 1):
            if c == 0xFFFF or not (bas <= c < bas + 256):
                continue
            if ro[i] == 0:
                g = (c + delta[i]) & 0xFFFF
            else:
                p = ro_pos + 2 * i + ro[i] + 2 * (c - start[i])
                g = struct.unpack(">H", d[p:p + 2])[0]
                g = (g + delta[i]) & 0xFFFF if g else 0
            ut[c - bas] = g
    return ut


def _glyf(d, t, g):
    """(antal konturer, (x0, y0, x1, y1), komponenter, rådata) för glyf g, eller None."""
    if "glyf" not in t or "loca" not in t or "head" not in t:
        return None
    lang = struct.unpack(">h", d[t["head"][0] + 50:t["head"][0] + 52])[0]
    lo = t["loca"][0]
    try:
        if lang == 0:
            a, b = (2 * x for x in struct.unpack(">HH", d[lo + 2 * g:lo + 2 * g + 4]))
        else:
            a, b = struct.unpack(">II", d[lo + 4 * g:lo + 4 * g + 8])
    except struct.error:
        return None
    if b <= a:
        return None
    go = t["glyf"][0] + a
    nc, x0, y0, x1, y1 = struct.unpack(">hhhhh", d[go:go + 10])
    komp = []
    if nc < 0:
        p = go + 10
        while True:
            fl, gi = struct.unpack(">HH", d[p:p + 4])
            p += 4 + (4 if fl & 1 else 2)
            p += 2 if fl & 8 else 4 if fl & 0x40 else 8 if fl & 0x80 else 0
            komp.append(gi)
            if not fl & 0x20:
                break
    return nc, (x0, y0, x1, y1), komp, d[go:t["glyf"][0] + b]


def _accent(gl):
    """'trema' (två delar bredvid varandra), 'ring' (två delar i varandra) eller None."""
    if gl is None or gl[0] != 2:
        return None
    x0, y0, x1, y1 = gl[1]
    b, h = x1 - x0, y1 - y0
    if h <= 0:
        return None
    if b / h >= 2.0:
        return "trema"
    if 0.6 <= b / h <= 1.6:
        return "ring"
    return None


# --- PDF ------------------------------------------------------------------------

def _basnamn(font):
    namn = str(font.get("/BaseFont", ""))
    return namn.split("+", 1)[1] if "+" in namn[:8] else namn.lstrip("/")


def _fontdata(font):
    fd = font.get("/FontDescriptor")
    fd = fd.get_object() if fd is not None else None
    ff = fd.get("/FontFile2") if fd is not None else None
    return ff.get_object().get_data() if ff is not None else None


def _tounicode(font):
    """{kod: tecken} ur typsnittets /ToUnicode (bara enbytekoder, bfchar och bfrange), eller None utan /ToUnicode."""
    import re
    tu = font.get("/ToUnicode")
    if tu is None:
        return None
    try:
        text = tu.get_object().get_data().decode("latin-1")
    except Exception:
        return {}
    ut = {}

    def tecken(h):
        try:
            return bytes.fromhex(h).decode("utf-16-be")
        except ValueError:
            return None
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for kod, mal in re.findall(r"<([0-9A-Fa-f]{2})>\s*<([0-9A-Fa-f]+)>", block):
            ut[int(kod, 16)] = tecken(mal)
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for a, b, mal in re.findall(r"<([0-9A-Fa-f]{2})>\s*<([0-9A-Fa-f]{2})>\s*<([0-9A-Fa-f]+)>", block):
            bas = tecken(mal)
            if bas and len(bas) == 1:
                for i, kod in enumerate(range(int(a, 16), int(b, 16) + 1)):
                    ut[kod] = chr(ord(bas) + i)
    return ut


def _grundglyfer(fonts):
    """{basnamn: {glyfdata: bokstav}} för vanligt kodade TrueType-typsnitt (med grundbokstäverna)."""
    ut = {}
    for font in fonts:
        if font.get("/Subtype") != "/TrueType":
            continue
        fc, lc = int(font.get("/FirstChar", 0)), int(font.get("/LastChar", -1))
        if lc - fc < 20:  # ett litet extra-typsnitt, inte ett grundtypsnitt
            continue
        d = _fontdata(font)
        if not d:
            continue
        try:
            t = _tabeller(d)
            kg = _kod_till_glyf(d, t) or {}
            tu = _tounicode(font)
            for bokstav in GRUNDBOKSTAVER:
                if tu is not None and tu.get(ord(bokstav)) != bokstav:
                    continue  # koden betyder något annat i det här typsnittet
                g = kg.get(ord(bokstav))
                gl = _glyf(d, t, g) if g else None
                if gl and gl[0] > 0:
                    ut.setdefault(_basnamn(font), {})[gl[3]] = bokstav
        except (struct.error, IndexError, KeyError):
            continue
    return ut


def _laga_typsnitt(font, grund):
    """Sätter /Encoding /Differences på ett felkodat extra-typsnitt. Returnerar antal lagade koder."""
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject

    if font.get("/Subtype") != "/TrueType" or "/Encoding" in font:
        return 0
    fc, lc = int(font.get("/FirstChar", 0)), int(font.get("/LastChar", -1))
    if not (0 <= lc - fc <= 20) or fc != 32:
        return 0
    tu = _tounicode(font)
    if tu is not None and any(tu.get(k) != chr(k) for k in range(fc, lc + 1)):
        return 0  # en riktig /ToUnicode (inte bara kod = tecken, som Ghostscript skriver) gäller
    d = _fontdata(font)
    kanda = grund.get(_basnamn(font))
    if not d or not kanda:
        return 0
    try:
        t = _tabeller(d)
        kg = _kod_till_glyf(d, t) or {}
        diff = []
        for kod in range(fc, lc + 1):
            gl = _glyf(d, t, kg.get(kod, 0)) if kg.get(kod) else None
            if not gl or gl[0] >= 0 or len(gl[2]) != 2:
                continue
            delar = [_glyf(d, t, k) for k in gl[2]]
            bas = [kanda.get(x[3]) for x in delar if x]
            acc = [_accent(x) for x in delar]
            bokstav = next((b for b in bas if b), None)
            accent = next((a for a, b in zip(acc, bas) if a and not b), None)
            namn = ACCENTER.get((bokstav, accent))
            if namn:
                diff += [NumberObject(kod), NameObject("/" + namn)]
    except (struct.error, IndexError, KeyError):
        return 0
    if not diff:
        return 0
    enc = DictionaryObject()
    enc[NameObject("/Type")] = NameObject("/Encoding")
    enc[NameObject("/BaseEncoding")] = NameObject("/WinAnsiEncoding")
    enc[NameObject("/Differences")] = ArrayObject(diff)
    font[NameObject("/Encoding")] = enc
    if "/ToUnicode" in font:
        del font["/ToUnicode"]  # den säger bara kod = tecken; /Differences ger rätt bokstav
    return len(diff) // 2


RESURSSLAG = ("/Font", "/XObject", "/ExtGState", "/ColorSpace", "/Pattern", "/Shading", "/Properties")
# Operator -> (resursslag, operandens plats). -1 = sista operanden.
NAMNOPERANDER = {b"Tf": ("/Font", 0), b"Do": ("/XObject", 0), b"gs": ("/ExtGState", 0), b"sh": ("/Shading", 0),
                 b"cs": ("/ColorSpace", 0), b"CS": ("/ColorSpace", 0), b"scn": ("/Pattern", -1),
                 b"SCN": ("/Pattern", -1), b"BDC": ("/Properties", 1), b"DP": ("/Properties", 1)}
MAX_DJUP = 8


def nyckel(obj):
    """Nyckeln för en ström i filen (objektnummer och generation), eller None när strömmen inte är ett eget objekt
    (till exempel en lista med strömmar, eller en ström som en lagning har skrivit om)."""
    from pypdf.generic import IndirectObject

    ref = obj if isinstance(obj, IndirectObject) else getattr(obj, "indirect_reference", None)
    return (ref.idnum, ref.generation) if ref is not None else None


def tolka(strom, tolkade=None):
    """Strömmens operationer. Med tolkade (en dict) tolkas varje ström i filen bara en gång (issue #73): oppna() och
    sidklassningen delar tolkningarna. Bara strömmar som de står i filen sparas, aldrig en omskriven sida."""
    from pypdf.generic import ContentStream

    k = nyckel(strom) if tolkade is not None else None
    if k is not None and k in tolkade:
        return tolkade[k]
    ops = ContentStream(strom.get_object(), None).operations
    if k is not None:
        tolkade[k] = ops
    return ops


def _ar_formular(x):
    return x.get("/Subtype") == "/Form"


def _expandera(ops, res, prefix, ut_res, djup, tolkade=None):
    """Operationerna med formulärobjekt inlagda (rekursivt) och resursnamn med prefix, så att namn från olika
    formulär inte krockar. Resurserna samlas i ut_res."""
    from pypdf.generic import DictionaryObject, FloatObject, NameObject

    def nytt_namn(slag, namn):
        d = res.get(slag)
        d = d.get_object() if d is not None else None
        if d is None or not isinstance(namn, NameObject) or namn not in d:
            return namn
        ny = NameObject(f"{namn}_{prefix}")
        ut_res.setdefault(NameObject(slag), DictionaryObject())[ny] = d.raw_get(namn)
        return ny

    ut, nr = [], 0
    for operander, op in ops:
        if op == b"Do" and operander:
            xo = res.get("/XObject")
            xo = xo.get_object() if xo is not None else {}
            x = xo[operander[0]].get_object() if operander[0] in xo else None
            if x is not None and _ar_formular(x) and djup < MAX_DJUP:
                nr += 1
                fres = x.get("/Resources")
                fres = fres.get_object() if fres is not None else res  # utan egna resurser ärvs förälderns
                inre = tolka(xo.raw_get(operander[0]), tolkade)
                ut.append(([], b"q"))
                ut.append(([FloatObject(float(v)) for v in x.get("/Matrix", [1, 0, 0, 1, 0, 0])], b"cm"))
                ut.extend(_expandera(inre, fres, f"{prefix}_{nr}", ut_res, djup + 1, tolkade))
                ut.append(([], b"Q"))
                continue
        if op in NAMNOPERANDER and operander:
            slag, plats = NAMNOPERANDER[op]
            operander = list(operander)
            if -len(operander) <= plats < len(operander):
                operander[plats] = nytt_namn(slag, operander[plats])
        ut.append((operander, op))
    return ut


def _platta_formular(sida, tolkade=None):
    """Lägger sidans formulärobjekt direkt på sidan, även formulär i formulär (0.6.43, pilotfynd:
    OpenPDF + iText, sidan -> /Xf3 -> /IF0 och en stämpel /Xf4 bredvid). True om sidan ändrades.
    0.6.50 (pilotfynd, signerad i GetAccept/pdf-lib): även sidor med egna typsnitt, när
    formulären har text. GetAccept lägger hela originalsidan som formuläret /IF0 och skriver sin signeringsstämpel
    med eget typsnitt på sidan; förut lästes bara stämpeln och resultat- och balansräkningen hittades inte."""
    from pypdf.generic import ContentStream, DictionaryObject, NameObject

    res = sida.get("/Resources")
    res = res.get_object() if res is not None else None
    if res is None:
        return False
    xobj = res.get("/XObject")
    xobj = xobj.get_object() if xobj is not None else {}
    if not any(_ar_formular(v.get_object()) for v in xobj.values()):
        return False
    ops = _operationer(sida, tolkade)
    if ops is None:
        return False
    ut_res = DictionaryObject()
    nya = _expandera(ops, res, "p", ut_res, 0, tolkade)
    if sum(op == b"Tf" for _, op in nya) <= sum(op == b"Tf" for _, op in ops):
        return False  # ingen text i formulären: lämna sidan orörd
    ny =ContentStream(None, None)
    ny.operations = nya
    sida[NameObject("/Resources")] = ut_res
    sida[NameObject("/Contents")] = ny
    return True


MINSTA_RIMLIGA_GRAD = 3.0  # punkter: mindre teckenstorlek än så är inte brödtext utan en skalad textmatris
STORSTA_RIMLIGA_GRAD = 48.0
MINSTA_MATRISSKALA = 1.5  # under så är matrisen ingen storleksskala


def _textmatrisens_skala(operander):
    """Skalan i en textmatris [a b c d e f] när den bara skalar likformigt, annars None. En matris som lutar,
    speglar eller skalar x och y olika lämnas orörd: då går textrymden inte att räkna om till enhetsrymd."""
    if len(operander) != 6:
        return None
    a, b, c, d = (float(v) for v in operander[:4])
    if abs(b) > 1e-6 or abs(c) > 1e-6 or a <= 0 or abs(a - d) > 1e-6:
        return None
    return a


def _operationer(sida, tolkade=None):
    """Sidans innehåll som pypdf-operationer, eller None (inget innehåll, eller trasig ström). Har sidan redan skrivits
    om av en lagning (ett ContentStream-objekt med färdiga operationer) tolkas den inte en gång till, och med tolkade
    tolkas en ström i filen bara en gång (issue #73)."""
    from pypdf.generic import ContentStream, IndirectObject

    c = sida.get("/Contents")
    if isinstance(c, ContentStream) and getattr(c, "_operations", None):
        return c.operations
    if isinstance(c, IndirectObject) and tolkade is not None:
        try:
            return tolka(c, tolkade)
        except Exception:
            return None
    innehall = sida.get_contents()
    if innehall is None:
        return None
    try:
        return ContentStream(innehall, None).operations
    except Exception:
        return None


def _upprat(sida, ops, tolkade=None, djup=0):
    """True när all text på sidan säkert står upprätt: sidan har ingen /Rotate, ingen textmatris, CTM eller
    teckenstorlek vrider eller speglar och inga formulärobjekt ritas (de kan ha en egen matris). Då kan pypdf:s
    layoutläge inte tappa text för att den är vriden, och _ratta_vriden_text behöver inte läsa sidan i vanligt läge
    för att jämföra (issue #73). False när något är osäkert: sidan prövas då som förut.

    Ett formulärobjekt prövas på samma sätt (egen /Matrix och eget innehåll) när dess ström redan är tolkad i
    tolkade; annars räknas det som osäkert. Så slipper en skannad sida, där sidbilden ligger i ett formulär, den
    extra tolkningen i vanligt läge."""
    try:
        if djup == 0 and int(sida.get("/Rotate", 0) or 0) % 360:
            return False
        res = sida.get("/Resources")
        res = res.get_object() if res is not None else {}
        xobj = res.get("/XObject")
        xobj = xobj.get_object() if xobj is not None else {}
        for operander, op in ops:
            if op in (b"Tm", b"cm"):
                if len(operander) != 6:
                    return False
                a, b, c, d = (float(x) for x in operander[:4])
                if b != 0 or c != 0 or a <= 0 or d <= 0:
                    return False
            elif op == b"Tf":
                if len(operander) != 2 or float(operander[1]) <= 0:
                    return False
            elif op == b"Do":
                obj = xobj.get(operander[0]) if operander else None
                if obj is None:
                    return False
                x = obj.get_object()
                if x.get("/Subtype") == "/Image":
                    continue
                if x.get("/Subtype") != "/Form" or djup >= MAX_DJUP or tolkade is None:
                    return False
                k = nyckel(xobj.raw_get(operander[0]))
                if k is None or k not in tolkade:
                    return False
                m = [float(v) for v in x.get("/Matrix", [1, 0, 0, 1, 0, 0])]
                if len(m) != 6 or m[1] != 0 or m[2] != 0 or m[0] <= 0 or m[3] <= 0:
                    return False
                if not _upprat(x, tolkade[k], tolkade, djup + 1):
                    return False
            elif op == b"INLINE IMAGE":
                continue
        return True
    except Exception:
        return False


def _normalisera_textmatris(sida, ops=None):
    """Flyttar textmatrisens skala in i teckenstorleken, så att textrymden blir enhetsrymd (0.6.52, pilotfynd:
    pdf:er som skriver "/TT1 1 Tf" och skalar med "10.56 0 0 10.56 x y Tm").

    pypdf:s layoutläge räknar bredden på ett mellanslag (space_tx) i textrymd, ur teckenstorleken, men mäter
    avståndet mellan två textbitar (excess_tx) i enhetsrymd. Är textmatrisen skalad blir kvoten dem emellan lika
    många gånger för stor, och layoutläget skjuter in tiotusentals mellanslag. De långa raderna drar i sin tur ned
    sidans gemensamma teckenbredd (fixed_char_width räknas ur radernas längd), så alla kolumnlägen blåses upp:
    en balansräkning fick 24 kolumner i stället för 3.

    Sidan skrivs om bara när varje textmatris har samma likformiga skala och teckenstorlekarna är orimligt små
    utan den. Geometrin är oförändrad: teckensteg, mellanrum och TJ-justeringar räknas alla mot teckenstorleken
    gånger matrisens skala, och den produkten står still. True om sidan ändrades. ops: sidans operationer om de
    redan är tolkade (_operationer)."""
    from pypdf.generic import ContentStream, FloatObject, NameObject, NumberObject

    ops = _operationer(sida) if ops is None else ops
    if ops is None:
        return False

    skalor, grader = [], []
    for operander, op in ops:
        if op == b"Tm":
            s = _textmatrisens_skala(operander)
            if s is None:
                return False  # någon matris går inte att räkna om: rör inte sidan
            skalor.append(s)
        elif op == b"Tf" and len(operander) == 2:
            try:
                grader.append(float(operander[1]))
            except (TypeError, ValueError):
                return False
    if not skalor or not grader:
        return False
    if min(skalor) < MINSTA_MATRISSKALA:
        return False
    if max(grader) >= MINSTA_RIMLIGA_GRAD:
        return False  # teckenstorlekarna är redan rimliga, alltså är matrisen inte ett storleksmått
    # Sidan får blanda skalor (rubriker sätts ofta i en egen), men varje storlek den ger ska bli rimlig.
    if not all(MINSTA_RIMLIGA_GRAD <= g * s <= STORSTA_RIMLIGA_GRAD
               for g in grader if g > 0 for s in (min(skalor), max(skalor))):
        return False

    def tal(v):
        v = float(v)
        return NumberObject(int(v)) if v.is_integer() else FloatObject(round(v, 6))

    # Skalan följer den senaste textmatrisen. Allt som mäts i textrymd räknas om med den, och matrisen får
    # skalan 1. Flyttningen (e, f) står kvar: den ligger redan i enhetsrymd. TJ-talen rörs inte, de räknas mot
    # teckenstorleken och följer med av sig själva.
    I_TEXTRYMD = {b"Td": (0, 1), b"TD": (0, 1), b"TL": (0,), b"Tc": (0,), b"Tw": (0,), b"Ts": (0,)}
    k = skalor[0]
    typsnitt = None  # (namn, storleken som den står, före omräkning)
    nya = []
    for operander, op in ops:
        if op == b"Tm":
            k = _textmatrisens_skala(operander)
            nya.append(([tal(1), tal(0), tal(0), tal(1), tal(operander[4]), tal(operander[5])], op))
            if typsnitt is not None:  # samma typsnitt, ny skala: storleken sätts om efter matrisen
                nya.append(([typsnitt[0], tal(typsnitt[1] * k)], b"Tf"))
        elif op == b"Tf" and len(operander) == 2:
            typsnitt = (operander[0], float(operander[1]))
            nya.append(([typsnitt[0], tal(typsnitt[1] * k)], op))
        elif op in I_TEXTRYMD:
            ny = list(operander)
            for i in I_TEXTRYMD[op]:
                if i < len(ny):
                    ny[i] = tal(float(ny[i]) * k)
            nya.append((ny, op))
        elif op == b'"' and len(operander) == 3:  # aw ac string "
            nya.append(([tal(float(operander[0]) * k), tal(float(operander[1]) * k), operander[2]], op))
        else:
            nya.append((operander, op))
    ny = ContentStream(None, None)
    ny.operations = nya
    sida[NameObject("/Contents")] = ny
    return True


CTM_TOLERANS = 1e-3  # relativ skillnad mellan CTM:ens x- och y-skala som ändå räknas som likformig
# Textlägesoperationer som Q återställer (textläge och grafikläge) och som därför sätts igen efter en omskriven
# BT ... ET: Tf, Tc, Tw, Tz, TL, Ts, Tr och färger, linjer och /gs. Positionering och textutskrift tas inte med.
_ATERSTALLS_AV_Q = {b"Tf", b"Tc", b"Tw", b"Tz", b"TL", b"Ts", b"Tr", b"gs", b"w", b"J", b"j", b"M", b"d", b"ri",
                    b"i", b"CS", b"cs", b"SC", b"SCN", b"sc", b"scn", b"G", b"g", b"RG", b"rg", b"K", b"k"}
_TEXTLAGE = {b"Tf", b"Tc", b"Tw", b"Tz", b"TL", b"Ts", b"Tr"}
_RELATIV_POSITION = {b"Td", b"TD", b"T*", b"'", b'"'}
_INTE_I_BT = {b"q", b"Q", b"cm", b"Do", b"BT", b"BI", b"INLINE IMAGE"}


def _ctm_skala(m):
    """Skalan i en CTM [a b c d e f] som skalar likformigt (y får vara speglad), annars None."""
    a, b, c, d = m[:4]
    if abs(b) > 1e-9 or abs(c) > 1e-9 or a == 0 or d == 0:
        return None
    if abs(abs(a) - abs(d)) > CTM_TOLERANS * max(abs(a), abs(d)):
        return None
    return abs(a)


def _normalisera_ctm(sida, ops=None):
    """Flyttar en skalad CTM:s skala in i teckenstorleken, block för block (issue #77, e-signerade fjolårsfiler från
    OpenPDF + iText 5.5.8).

    Sidan speglar y och skalar 0,75 ("0.75 0 0 -0.75 0 841.92 cm"), och varje rad text ritas som
    "q 0.044759 0 0 0.044758 0 0 cm BT /F1 327.68 Tf 1 0 0 -1 x y Tm (...) Tj ... ET Q": teckenstorleken 327,68 gånger
    CTM:ens skala 0,0336 blir 11 punkter. pypdf:s layoutläge räknar bredden på ett mellanslag i textrymd (327,68 x
    0,28 = 91 enheter) men avståndet mellan två textbitar i samma BT i sidans enheter (några tiotal punkter). Kvoten
    blir 30 gånger för liten, så kolumnerna klistrades ihop: "Not2025-12-31 2024-12-31", "(Tkr) 2024 2023 2022 2021"
    och två belopp i en cell. _normalisera_textmatris tar samma fel när skalan sitter i textmatrisen; här sitter den i
    CTM:en, som också gäller linjer och bilder och därför inte kan skrivas om för hela sidan.

    Varje BT ... ET vars CTM skalar likformigt med skalan c långt från 1, och vars teckenstorlek blir rimlig först med
    c, skrivs om till "q 1/c 0 0 1/c 0 0 cm BT ... ET Q" med teckenstorlek, flyttningar (Tm:s e och f, Td, TD) och
    avstånd (TL, Tc, Tw, Ts) gånger c. Textmatrisens lutning och spegling står kvar. Geometrin är oförändrad; CTM:en
    inne i blocket skalar 1 och textrymden blir sidans enheter. Efter Q sätts textläget som blocket satte igen,
    eftersom Q återställer det. Linjer och bilder utanför textblocken rörs inte.

    Bara block som placerar varje textbit med Tm räknas om, som e-signeringstjänstens. Ett block som flyttar med Td,
    TD, T*, ' eller " lämnas orört: wkhtmltopdf skalar också CTM:en (0,24, teckenstorlek 42–50) men skriver tecken för
    tecken med Td, och den texten läser pypdf redan rätt (uppföljning av issue #77).

    Sidan skrivs om bara när varje block som behöver det går att räkna om säkert: inget q, Q, cm eller Do inne i BT
    och ett typsnitt är satt. True om sidan ändrades. ops: sidans operationer om de redan är tolkade."""
    from pypdf.generic import ContentStream, FloatObject, NameObject, NumberObject

    ops = _operationer(sida) if ops is None else ops
    if ops is None or not any(op == b"BT" for _, op in ops):
        return False

    def tal(v):
        v = float(v)
        return NumberObject(int(v)) if v.is_integer() else FloatObject(round(v, 6))

    # Första genomgången: CTM och textläge vid varje BT, och om blocket ska räknas om.
    ctm, stack = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0], []
    lage = {}  # textläget som det står (op -> operander), sparas och återställs med q/Q
    block = {}  # index för BT -> (index för ET, c, textläget före BT)
    i, n = 0, len(ops)
    try:
        while i < n:
            operander, op = ops[i]
            if op == b"q":
                stack.append((ctm, dict(lage)))
            elif op == b"Q":
                if stack:
                    ctm, lage = stack.pop()
            elif op == b"cm" and len(operander) == 6:
                ctm = _mult6([float(v) for v in operander], ctm)
            elif op in _TEXTLAGE:
                lage[op] = operander
            elif op == b"BT":
                j = i + 1
                while j < n and ops[j][1] != b"ET":
                    if ops[j][1] in _INTE_I_BT:
                        return False  # blocket går inte att räkna om säkert: rör inte sidan
                    j += 1
                if j >= n:
                    return False
                fore = dict(lage)
                grader = [float(o[1]) for o, x in ops[i + 1:j] if x == b"Tf" and len(o) == 2]
                if not grader and b"Tf" in fore and len(fore[b"Tf"]) == 2:
                    grader = [float(fore[b"Tf"][1])]
                grader = [g for g in grader if g > 0]
                c = _ctm_skala(ctm)
                # Bara e-signeringsmönstret: varje textbit placeras med Tm. wkhtmltopdf (Qt 4.8) skalar också CTM:en
                # (0,24) med teckenstorlek 42–50, men skriver tecken för tecken med Td i samma BT; där läser pypdf
                # redan rätt, och omräkningen tappade 16 avprickade belopp i en verklig fil.
                bara_tm = not any(x in _RELATIV_POSITION for _, x in ops[i + 1:j])
                if (c is not None and bara_tm and (c < 1 / MINSTA_MATRISSKALA or c > MINSTA_MATRISSKALA) and grader
                        and not all(MINSTA_RIMLIGA_GRAD <= g <= STORSTA_RIMLIGA_GRAD for g in grader)):
                    # Teckenstorleken är orimlig utan CTM:ens skala; med den ska varje storlek bli rimlig.
                    if not all(MINSTA_RIMLIGA_GRAD <= g * c <= STORSTA_RIMLIGA_GRAD for g in grader):
                        return False
                    block[i] = (j, c, fore)
                for o, x in ops[i + 1:j]:
                    if x in _TEXTLAGE:
                        lage[x] = o
                i = j
            i += 1
        if not block:
            return False
    except (TypeError, ValueError, IndexError):
        return False

    I_TEXTRYMD = {b"Td": (0, 1), b"TD": (0, 1), b"TL": (0,), b"Tc": (0,), b"Tw": (0,), b"Ts": (0,)}

    def skalad(operander, op, c):
        if op == b"Tf" and len(operander) == 2:
            return [operander[0], tal(float(operander[1]) * c)]
        if op == b"Tm" and len(operander) == 6:
            return [tal(operander[0]), tal(operander[1]), tal(operander[2]), tal(operander[3]),
                    tal(float(operander[4]) * c), tal(float(operander[5]) * c)]
        if op in I_TEXTRYMD:
            ny = list(operander)
            for k in I_TEXTRYMD[op]:
                if k < len(ny):
                    ny[k] = tal(float(ny[k]) * c)
            return ny
        if op == b'"' and len(operander) == 3:
            return [tal(float(operander[0]) * c), tal(float(operander[1]) * c), operander[2]]
        return operander

    nya, i = [], 0
    while i < n:
        if i not in block:
            nya.append(ops[i])
            i += 1
            continue
        j, c, fore = block[i]
        nya.append(([], b"q"))
        nya.append(([tal(1 / c), tal(0), tal(0), tal(1 / c), tal(0), tal(0)], b"cm"))
        for op in (b"Tf", b"Tc", b"Tw", b"TL", b"Ts"):  # textläget före blocket, i textrymden inne i blocket
            if op in fore:
                nya.append((skalad(fore[op], op, c), op))
        nya.append(ops[i])  # BT
        # Varje textbit med egen position får ett eget BT med absolut Tm, som i en vanlig pdf: pypdf räknar
        # mellanslagen inne i ett BT ur mellanslagets bredd men mellan BT ur sidans teckenrutnät, och då hamnade
        # två rubriker på samma rad ("Balanserat" och "Årets resultat") i ett fält.
        tlm, visat = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0], False
        ledning = float(skalad(fore[b"TL"], b"TL", c)[0]) if b"TL" in fore and fore[b"TL"] else 0.0
        satta = []
        for operander, op in ops[i + 1:j]:
            ny = skalad(operander, op, c)
            if op in (b"Tm", b"Td", b"TD", b"T*"):
                if op == b"Tm":
                    tlm = [float(v) for v in ny]
                elif op == b"T*":
                    tlm = _mult6([1, 0, 0, 1, 0, -ledning], tlm)
                else:
                    tlm = _mult6([1, 0, 0, 1, float(ny[0]), float(ny[1])], tlm)
                    if op == b"TD":
                        ledning = -float(ny[1])
                        nya.append(([tal(ledning)], b"TL"))
                        satta.append(([tal(-float(operander[1]))], b"TL"))
                if visat:
                    nya.extend([([], b"ET"), ([], b"BT")])
                    visat = False
                nya.append(([tal(v) for v in tlm], b"Tm"))
                continue
            if op == b"TL" and ny:
                ledning = float(ny[0])
            if op in (b"'", b'"'):
                tlm = _mult6([1, 0, 0, 1, 0, -ledning], tlm)  # nästa rad, sedan text
            if op in (b"Tj", b"TJ", b"'", b'"'):
                visat = True
            nya.append((ny, op))
            if op in _ATERSTALLS_AV_Q:
                satta.append((operander, op))
        nya.append(ops[j])  # ET
        nya.append(([], b"Q"))
        nya.extend(satta)  # Q återställde textläget och färgerna som blocket satte: sätt dem igen som de stod
        i = j + 1
    ny = ContentStream(None, None)
    ny.operations = nya
    sida[NameObject("/Contents")] = ny
    return True


UTANFOR_MARGINAL = 10  # punkter utanför sidans kant innan text räknas som osynlig


def _mult6(a, b):
    """Matrisprodukt för PDF:ens matriser skrivna som [a b c d e f] (a gånger b)."""
    return [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]]


def _ta_bort_text_utanfor_sidan(sida, ops=None):
    """Tar bort text som står utanför sidan och alltså inte syns (0.6.51, formattestet 2026-12-02).
    Programmet som gjorde årsredovisningen lämnade sista raden i not 4 kvar ovanför nästa sida
    (y = 951 på en sida som är 842 punkter hög). Sedan formulären plattas (0.6.50) lästes raden två gånger och noten
    summerades dubbelt (falsk Avvikelse). Textens startpunkt räknas fram ur textmatrisen och CTM; ligger den mer än
    UTANFOR_MARGINAL punkter ovanför, under eller till höger om sidan töms texten. True om sidan ändrades. ops:
    sidans operationer om de redan är tolkade (_operationer)."""
    from pypdf.generic import ArrayObject, ContentStream, NameObject, TextStringObject

    ops = _operationer(sida) if ops is None else ops
    if ops is None:
        return False
    if not any(op in (b"Tj", b"TJ", b"'", b'"') for _, op in ops):
        return False
    box = sida.mediabox
    y0 = min(float(box.bottom), float(box.top))
    x1, y1 = max(float(box.left), float(box.right)), max(float(box.bottom), float(box.top))
    ctm, stack = [1, 0, 0, 1, 0, 0], []
    tm = tlm = [1, 0, 0, 1, 0, 0]
    leading, andrad = 0.0, False

    def tal(v):
        return [float(x) for x in v]

    def ny_rad(tx, ty):
        nonlocal tm, tlm
        tlm = _mult6([1, 0, 0, 1, tx, ty], tlm)
        tm = tlm

    def utanfor():
        m = _mult6(tm, ctm)
        x, y = m[4], m[5]
        return y > y1 + UTANFOR_MARGINAL or y < y0 - UTANFOR_MARGINAL or x > x1 + UTANFOR_MARGINAL

    ut = []
    for operander, op in ops:
        try:
            if op == b"q":
                stack.append(ctm)
            elif op == b"Q":
                ctm = stack.pop() if stack else ctm
            elif op == b"cm" and len(operander) == 6:
                ctm = _mult6(tal(operander), ctm)
            elif op == b"BT":
                tm = tlm = [1, 0, 0, 1, 0, 0]
            elif op == b"Tm" and len(operander) == 6:
                tm = tlm = tal(operander)
            elif op == b"Td" and len(operander) == 2:
                ny_rad(*tal(operander))
            elif op == b"TD" and len(operander) == 2:
                leading = -float(operander[1])
                ny_rad(*tal(operander))
            elif op == b"TL" and operander:
                leading = float(operander[0])
            elif op == b"T*":
                ny_rad(0, -leading)
            elif op in (b"'", b'"'):
                ny_rad(0, -leading)
                if utanfor():
                    ut.append(([], b"T*") if op == b"'" else (list(operander[:2]) + [TextStringObject("")], op))
                    andrad = True
                    continue
            elif op in (b"Tj", b"TJ") and utanfor():
                ut.append(([TextStringObject("")] if op == b"Tj" else [ArrayObject()], op))
                andrad = True
                continue
        except (TypeError, ValueError):
            pass
        ut.append((operander, op))
    if not andrad:
        return False
    ny = ContentStream(None, None)
    ny.operations = ut
    sida[NameObject("/Contents")] = ny
    return True


TEXTVISNING = (b"Tj", b"TJ", b"'", b'"')
TECKENVIS_ANDEL = 0.9  # wkhtmltopdf: alla; llPDFLib (pilotens format) har runt hälften, mest mellanslag, och ska delas
TECKENVIS_BYTE = 2


def _visad_langd(operander, op):
    """Antalet byte som en textvisning (Tj, TJ, ' eller ") visar. Ett tecken är en byte i ett vanligt typsnitt och
    två i ett CID-typsnitt ("<000F>"), så högst TECKENVIS_BYTE byte räknas som ett tecken."""
    def langd(v):
        if isinstance(v, str):
            v = getattr(v, "original_bytes", None) or v.encode("utf-16-be")[1::2]
        return len(v) if isinstance(v, bytes) else 0

    if op == b"TJ":
        return sum(langd(v) for v in (operander[0] if operander else []) if isinstance(v, (bytes, str)))
    return langd(operander[-1]) if operander else 0


def _dela_textobjekt(sida, ops=None):
    """Delar ett textobjekt (BT ... ET) där textbitarna placeras var för sig, så att varje placering börjar ett eget
    textobjekt (issue #80, pilotfynd i eget kapital-tabellen).

    En del bokslutsprogram skriver en hel rad, eller hela sidan, i ett textobjekt och flyttar till varje fält med
    Tm eller Td. pypdf:s layoutläge slår då ihop textbitarna i objektet till en enda och mäter avståndet mellan
    dem i mellanslag (space_tx), inte i sidans gemensamma teckenbredd. Ett mellanslag är ungefär hälften så brett
    som ett tecken, så varje fält hamnar längre åt höger ju kortare etiketten är och ju fler tomma kolumner som
    står före det. Raderna med belopp i alla kolumner stämmer med varandra, men delraderna (Utdelning, Balanseras i
    ny räkning, Årets resultat) får sina belopp i fel kolumn eller mellan två kolumner.

    Står en ny placering (Tm, Td eller TD) i ett textobjekt där text redan har visats, avslutas objektet och ett
    nytt börjar med en Tm som sätter samma läge. Teckenstorlek, typsnitt och avstånd hör till grafiktillståndet och
    gäller vidare i det nya objektet; bara textmatrisen börjar om, och den sätts uttryckligen. Geometrin är alltså
    oförändrad. True om sidan ändrades. ops: sidans operationer om de redan är tolkade (_operationer).

    En sida som skrivs tecken för tecken (en Tj per tecken och Td till nästa, som wkhtmltopdf gör) delas inte: där
    är varje placering ett tecken och inte ett fält, och uppdelningen skulle göra varje tecken till en egen textbit.
    Då slås den fejkade fetstilen (texten skriven två gånger med liten förskjutning) ihop tecken för tecken
    ("RREESSUULLTTAATT") i stället för text efter text, och rensningen av dubbelskriven text känner inte igen den.
    En sida räknas som teckenvis när minst nio av tio textvisningar har högst ett tecken (TECKENVIS_ANDEL)."""
    from pypdf.generic import ContentStream, FloatObject, NameObject, NumberObject

    ops = _operationer(sida) if ops is None else ops
    if ops is None:
        return False
    langder = [_visad_langd(operander, op) for operander, op in ops if op in TEXTVISNING]
    if not langder or sum(1 for n in langder if n <= TECKENVIS_BYTE) >= TECKENVIS_ANDEL * len(langder):
        return False

    def tal(v):
        v = float(v)
        return NumberObject(int(v)) if v.is_integer() else FloatObject(round(v, 6))

    ut, andrad = [], False
    i_bt, visat, leading = False, False, 0.0
    tlm = [1, 0, 0, 1, 0, 0]
    for operander, op in ops:
        try:
            if op == b"BT":
                i_bt, visat, tlm = True, False, [1, 0, 0, 1, 0, 0]
            elif op == b"ET":
                i_bt = False
            elif i_bt and op == b"Tm" and len(operander) == 6:
                tlm = [float(v) for v in operander]
                if visat:
                    ut.extend([([], b"ET"), ([], b"BT")])
                    visat, andrad = False, True
            elif i_bt and op in (b"Td", b"TD") and len(operander) == 2:
                tlm = _mult6([1, 0, 0, 1, float(operander[0]), float(operander[1])], tlm)
                if op == b"TD":
                    leading = -float(operander[1])
                if visat:
                    ut.extend([([], b"ET"), ([], b"BT")])
                    if op == b"TD":  # TD sätter också radavståndet
                        ut.append(([tal(leading)], b"TL"))
                    ut.append(([tal(v) for v in tlm], b"Tm"))
                    visat, andrad = False, True
                    continue
            elif op == b"TL" and operander:
                leading = float(operander[0])
            elif i_bt and op in (b"T*", b"'", b'"'):
                tlm = _mult6([1, 0, 0, 1, 0, -leading], tlm)  # ny rad: följs för att Td räknas från den
                visat = visat or op != b"T*"
            elif op in TEXTVISNING:
                visat = True
        except (TypeError, ValueError):
            pass
        ut.append((operander, op))
    if not andrad:
        return False
    ny = ContentStream(None, None)
    ny.operations = ut
    sida[NameObject("/Contents")] = ny
    return True


STOR_FORSKJUTNING = 1000  # tusendelar av teckenstorleken (en em): större lucka i en TJ är ett nytt fält (issue #86)
TJ_ANDEL = 0.5  # minst så stor del av sidans textvisningar ska vara TJ


def _teckenbredder(font):
    """(bredd(kod) -> tusendelar eller None, byte per kod, mellanslagskod) för typsnittet, eller None när bredderna
    inte går att läsa säkert. Type0 med /Identity-H: två byte per kod, kod = CID, bredd ur /W och /DW. Enkla typsnitt
    (Type1, TrueType): en byte per kod, bredd ur /FirstChar och /Widths, annars /MissingWidth. Ett standardtypsnitt
    utan /Widths får standardbredderna (_standardbredder). Type3 och andra kodningar ger None."""
    font = font.get_object()
    slag = font.get("/Subtype")
    if slag == "/Type0":
        if font.get("/Encoding") != "/Identity-H":
            return None
        under = font.get("/DescendantFonts")
        under = under.get_object() if under is not None else None
        if not under:
            return None
        cid = under[0].get_object()
        dw = float(cid.get("/DW", 1000))
        w = cid.get("/W")
        w = list(w.get_object()) if w is not None else []
        tabell, i = {}, 0
        while i < len(w):
            a = int(w[i])
            nasta = w[i + 1].get_object() if i + 1 < len(w) else None
            if isinstance(nasta, list):
                for k, b in enumerate(nasta):
                    tabell[a + k] = float(b)
                i += 2
            else:
                for k in range(a, int(nasta) + 1):
                    tabell[k] = float(w[i + 2])
                i += 3
        return (lambda kod: tabell.get(kod, dw)), 2, None
    if slag in ("/Type1", "/TrueType", "/MMType1") and font.get("/Widths") is not None:
        bredder = [float(b) for b in font.get("/Widths").get_object()]
        forsta = int(font.get("/FirstChar", 0))
        fd = font.get("/FontDescriptor")
        saknas = fd.get_object().get("/MissingWidth") if fd is not None else None
        saknas = float(saknas) if saknas is not None else None

        def bredd(kod):
            return bredder[kod - forsta] if 0 <= kod - forsta < len(bredder) else saknas
        return bredd, 1, 32
    if slag == "/Type1" and font.get("/Encoding") in (None, "/WinAnsiEncoding", "/StandardEncoding"):
        return _standardbredder(str(font.get("/BaseFont", "")).lstrip("/"))
    return None


@functools.lru_cache(maxsize=1)
def _standardtabell():
    """pypdf:s tabell över standardtypsnittens bredder, eller None när den här pypdf-versionen saknar den. Modulen är
    privat och har bytt namn (core_fontmetrics i 6.1-6.4, core_font_metrics senare), och pypdf 4 och 5 har ingen."""
    for modul in ("pypdf._codecs.core_font_metrics", "pypdf._codecs.core_fontmetrics"):
        try:
            return importlib.import_module(modul).CORE_FONT_METRICS
        except (ImportError, AttributeError):
            continue
    return None


def _standardbredder(namn):
    """Bredderna för ett av de 14 standardtypsnitten (Helvetica, Times-Roman ...), som en pdf får lämna utan
    /Widths. Ur pypdf:s tabeller, med WinAnsi som kodning (issue #97). None för andra typsnitt och när pypdf saknar
    tabellerna (_standardtabell)."""
    try:
        matt = _standardtabell()[namn].character_widths
    except (TypeError, KeyError, AttributeError):
        return None
    standard = matt.get("default")

    def bredd(kod):
        try:
            return matt.get(bytes([kod]).decode("cp1252"), standard)
        except UnicodeDecodeError:
            return standard
    return bredd, 1, 32


def _bredder_okanda(font):
    """True när bredderna saknas för att den här pypdf-versionen saknar standardtabellen, inte för att typsnittet
    är ett som inte går att läsa: ett Type1-typsnitt utan /Widths och med en kodning som _teckenbredder godtar.
    Sidan ska då inte räknas som osäker, för det vet vi inte (ett tabellfel som aldrig syns är bättre än grå belopp
    på sidor som lästes rätt förut)."""
    if font is None or _standardtabell() is not None:
        return False
    font = font.get_object()
    return (font.get("/Subtype") == "/Type1" and font.get("/Widths") is None
            and font.get("/Encoding") in (None, "/WinAnsiEncoding", "/StandardEncoding"))


def _strangens_byte(v):
    if isinstance(v, str):
        return getattr(v, "original_bytes", None) or v.encode("latin-1")
    return bytes(v)


def _dela_tj(sida, ops=None):
    """Delar en TJ med stora luckor till ett textobjekt per fält, med fältets x räknat ur teckenbredderna och
    förskjutningarna (issue #86, e-signerade filer av samma typ som i #77).

    E-signeringstjänsten skriver varje textrad som "BT 0 Tr /F1 11 Tf 1 0 0 -1 x y Tm [...] TJ ET" med en enda TJ för
    hela raden, en sträng per tecken (Type0, Identity-H) och små förskjutningar emellan. Cellerna i en tabellrad
    skiljs åt av stora negativa förskjutningar i TJ-matrisen (till exempel -34920 och -7490 tusendelar av
    teckenstorleken), och en tom cell har ett ensamt blanktecken. pypdf:s layoutläge mäter avståndet mellan
    strängarna i samma textobjekt i mellanslag (space_tx), inte i sidans gemensamma teckenbredd. Ett mellanslag är
    ungefär hälften så brett som ett tecken, så cellerna efter en tom cell hamnade längre åt höger: i eget
    kapital-tabellen fick "Balanseras i ny räkning" sina belopp en kolumn för långt till höger.

    Ett textobjekt delas när alla villkor gäller:
    - sidan har minst en textvisning och minst hälften av dem är TJ (TJ_ANDEL);
    - textobjektet (BT ... ET) har exakt en textvisning, och den är en TJ;
    - TJ:n har minst en förskjutning på -STOR_FORSKJUTNING (en em) eller mer åt höger, och ingen på
      +STOR_FORSKJUTNING eller mer åt vänster;
    - typsnittet ger bredden för varje kod i TJ:n (_teckenbredder).
    TJ:n delas vid varje sådan stor förskjutning. Första delen står kvar i textobjektet; varje följande del får ett
    eget "ET BT" med en Tm som är textmatrisen flyttad det stycke som TJ:n hade flyttat fram till delen (bredder,
    Tc, Tw, Tz och förskjutningar). En del som bara är förskjutningar ritar inget och tas bort. Geometrin är oförändrad. Går en TJ som borde delas inte att räkna (okänt
    typsnitt eller bredd) rörs inte sidan alls. True om sidan ändrades. ops: sidans operationer om de redan är
    tolkade.

    Sidor från wkhtmltopdf, llPDFLib och ReportLab skriver texten med Tj och har inga TJ, och rörs inte."""
    from pypdf.generic import ArrayObject, ContentStream, FloatObject, NameObject, NumberObject

    ops = _operationer(sida) if ops is None else ops
    if ops is None:
        return False
    visningar = [op for _, op in ops if op in TEXTVISNING]
    if not visningar or visningar.count(b"TJ") < TJ_ANDEL * len(visningar):
        return False
    if not any(op == b"TJ" and operander and any(
            isinstance(v, (int, float)) and not isinstance(v, bool) and -float(v) >= STOR_FORSKJUTNING
            for v in operander[0]) for operander, op in ops):
        return False

    res = sida.get("/Resources")
    res = res.get_object() if res is not None else {}
    fonter = res.get("/Font")
    fonter = fonter.get_object() if fonter is not None else {}

    def tal(v):
        v = float(v)
        return NumberObject(int(v)) if v.is_integer() else FloatObject(round(v, 6))

    # Första genomgången: textobjekten som ska delas, med textläget vid TJ:n.
    lage = {b"Tc": 0.0, b"Tw": 0.0, b"Tz": 100.0, b"Tf": None, b"TL": 0.0}  # TL är textläge och gäller över BT/ET
    stack, dela = [], {}  # index för TJ -> (textmatris, [(x, delens element)])
    n = len(ops)
    i = 0
    try:
        while i < n:
            operander, op = ops[i]
            if op == b"q":
                stack.append(dict(lage))
            elif op == b"Q":
                lage = stack.pop() if stack else lage
            elif op in (b"Tc", b"Tw", b"Tz", b"TL") and operander:
                lage[op] = float(operander[0])
            elif op == b"Tf" and len(operander) == 2:
                lage[b"Tf"] = (operander[0], float(operander[1]))
            elif op == b"BT":
                j = i + 1
                while j < n and ops[j][1] != b"ET":
                    j += 1
                visa = [k for k in range(i + 1, j) if ops[k][1] in TEXTVISNING]
                tlm, inre = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0], dict(lage)
                kandidat = len(visa) == 1 and ops[visa[0]][1] == b"TJ"
                for k in range(i + 1, j):
                    o, x = ops[k]
                    if x in (b"Tc", b"Tw", b"Tz", b"TL") and o:
                        inre[x] = float(o[0])
                    elif x == b"Tf" and len(o) == 2:
                        inre[b"Tf"] = (o[0], float(o[1]))
                    elif x == b"Tm" and len(o) == 6:
                        tlm = [float(v) for v in o]
                    elif x in (b"Td", b"TD") and len(o) == 2:
                        tlm = _mult6([1, 0, 0, 1, float(o[0]), float(o[1])], tlm)
                        if x == b"TD":
                            inre[b"TL"] = -float(o[1])
                    elif x == b"T*":
                        tlm = _mult6([1, 0, 0, 1, 0, -inre[b"TL"]], tlm)
                    elif x in (b"q", b"Q", b"cm"):
                        kandidat = False  # ogiltigt i ett textobjekt: rör det inte
                    if kandidat and k == visa[0]:
                        delar = _tj_delar(o[0] if o else [], inre, fonter)
                        if delar is False:
                            return False  # en TJ som borde delas går inte att räkna: rör inte sidan
                        if delar:
                            dela[k] = (tlm, delar)
                lage = inre
                i = j
            i += 1
    except (TypeError, ValueError, IndexError, KeyError, AttributeError):
        return False
    if not dela:
        return False

    ut = []
    for k, (operander, op) in enumerate(ops):
        if k not in dela:
            ut.append((operander, op))
            continue
        tlm, delar = dela[k]
        for nr, (x, element) in enumerate(delar):
            if nr:
                ut.extend([([], b"ET"), ([], b"BT")])
            if nr or x:  # första delen står kvar, utom när TJ:n börjar med en stor förskjutning
                ut.append(([tal(v) for v in _mult6([1, 0, 0, 1, x, 0], tlm)], b"Tm"))
            ut.append(([ArrayObject(element)], b"TJ"))
    ny = ContentStream(None, None)
    ny.operations = ut
    sida[NameObject("/Contents")] = ny
    return True


def _tj_delar(matris, lage, fonter):
    """[(x, element)] för en TJ som ska delas vid stora förskjutningar, x i textrymd från TJ:ns början. None när TJ:n
    inte ska delas, False när den borde delas men inte går att räkna (typsnitt eller bredd saknas)."""
    tal = [float(v) for v in matris if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not any(-v >= STOR_FORSKJUTNING for v in tal) or any(v >= STOR_FORSKJUTNING for v in tal):
        return None
    if lage[b"Tf"] is None or lage[b"Tf"][0] not in fonter:
        return False
    namn, storlek = lage[b"Tf"]
    bredder = _teckenbredder(fonter[namn])
    if bredder is None:
        return False
    bredd, steg, mellanslag = bredder
    th = lage[b"Tz"] / 100
    delar, x = [(0.0, [])], 0.0  # (delens x, delens element)
    for v in matris:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            x -= float(v) / 1000 * storlek * th
            if -float(v) >= STOR_FORSKJUTNING:
                delar.append((x, []))  # nästa del börjar efter luckan
            else:
                delar[-1][1].append(v)
            continue
        b = _strangens_byte(v)
        if len(b) % steg:
            return False
        for p in range(0, len(b), steg):
            kod = int.from_bytes(b[p:p + steg], "big")
            w = bredd(kod)
            if w is None:
                return False
            x += (w / 1000 * storlek + lage[b"Tc"] + (lage[b"Tw"] if kod == mellanslag else 0)) * th
        delar[-1][1].append(v)
    delar = [(x0, element) for x0, element in delar if element]
    return delar if len(delar) > 1 else None


STRANGLUCKA = 1.0  # em: ett glapp så brett eller bredare mellan två tecken i samma textsträng skiljer två fält
STRANGLUCKA_MELLANSLAG = 2  # så många mellanslag i rad skiljer också två fält, hur smala de än är
RADSTRANG = re.compile(rb" {2,}")  # det som skiljer två fält i en sträng: minst två mellanslag i rad
BELOPPSFALT = re.compile(rb"[-(\x96\x97]?\d[\d .,\xa0]*\)?")  # ett fält som är ett tal: "-12", "(345)", "50 000"


TUSENTAL = re.compile(rb"[-(\x96\x97]?\d{1,3}(?:[ \xa0]\d{3})+\)?")  # ett belopp med tusentalsavgränsning


def _blanka_koder(font, steg):
    """Koderna som är mellanslag i typsnittet (issue #97): de som /ToUnicode ger U+0020 för, och i ett enkelt
    typsnitt kod 32 när /ToUnicode inte ger den något annat tecken. Hårt mellanslag (U+00A0) räknas inte: det står
    mellan tusentalen. None för ett sammansatt typsnitt utan /ToUnicode, där mellanslagen inte går att avgöra."""
    tu = font.get_object().get("/ToUnicode")
    if tu is None:
        return {32} if steg == 1 else None
    try:
        text = tu.get_object().get_data().decode("latin-1")
    except Exception:
        return {32} if steg == 1 else None
    siffror, blanka, satta = 2 * steg, set(), set()
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for kod, mal in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            if len(kod) == siffror:
                satta.add(int(kod, 16))
                if int(mal, 16) == 0x20:
                    blanka.add(int(kod, 16))
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for a, b, mal in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            if len(a) != siffror:
                continue
            a, b, bas = int(a, 16), int(b, 16), int(mal, 16)
            if a <= 32 <= b:
                satta.add(32)
            if bas <= 0x20 <= bas + b - a:
                blanka.add(a + 0x20 - bas)
    if steg == 1 and 32 not in satta:
        blanka.add(32)
    return blanka


def _strangens_falt(matris, lage, fonter, cache=None):
    """[(x, element)] för en textvisning som har ett glapp mellan två tecken som inte är mellanslag, minst
    STRANGLUCKA em eller minst STRANGLUCKA_MELLANSLAG mellanslag i rad: ett fält per sträcka mellan glappen, x i textrymd från visningens början och element som i
    TJ-matrisen (byte och förskjutningar), utan mellanslagen och förskjutningarna i glappen. Mellanslagen inne i ett
    fält (tusentalen i "50 000") står kvar. Det första fältet har x 0 och börjar med det som står före dess första
    tecken, så att det ritas precis som förut, och det sista slutar med det som står efter dess sista tecken, så att
    textmatrisen efter visningen är densamma som förut. Returnerar (fält eller None, bredd): None när visningen inte ska delas.
    bredd är hur långt visningen flyttar textmatrisen, None när den inte går att räkna. cache: en dict som
    bredderna och mellanslagen sparas i per typsnittsnamn på sidan, så att /Widths och /ToUnicode tolkas en gång per sida."""
    namn, storlek = lage[b"Tf"]
    font = fonter.get(namn) if namn is not None else None
    if font is None:
        return None, None
    if cache is not None and namn in cache:  # namnen är unika i sidans /Font
        bredder, blanka = cache[namn]
    else:
        bredder = _teckenbredder(font)
        blanka = _blanka_koder(font, bredder[1]) if bredder is not None else None
        if cache is not None:
            cache[namn] = (bredder, blanka)
    if bredder is None:
        return None, None
    bredd, steg, mellanslag = bredder
    th = lage[b"Tz"] / 100
    poster, x = [], 0.0  # ("k", förskjutning) och ("g", byte, x0, x1, blank)
    for v in matris:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            x -= float(v) / 1000 * storlek * th
            poster.append(("k", v))
            continue
        b = _strangens_byte(v)
        if len(b) % steg:
            return None, None
        for p in range(0, len(b), steg):
            kod = int.from_bytes(b[p:p + steg], "big")
            w = bredd(kod)
            if w is None:
                return None, None
            poster.append(("g", b[p:p + steg], x, x + w / 1000 * storlek * th, blanka is None or kod in blanka))
            x += (w / 1000 * storlek + lage[b"Tc"] + (lage[b"Tw"] if kod == mellanslag else 0)) * th
    if blanka is None:
        return None, x
    grans = STRANGLUCKA * storlek * th
    falt, vantande, slut = [], [], None  # vantande: mellanslag och förskjutningar efter fältets senaste tecken
    for post in poster:
        if post[0] == "g" and not post[4]:
            blanka_i_rad = sum(1 for v in vantande if v[0] == "g")
            if slut is None:  # första fältet står kvar där visningen börjar, med det som står före det
                falt.append((0.0, vantande))
            elif post[2] - slut >= grans or blanka_i_rad >= STRANGLUCKA_MELLANSLAG:
                falt.append((post[2], []))
            else:
                falt[-1][1].extend(vantande)
            vantande = []
            falt[-1][1].append(post)
            slut = post[3]
        else:
            vantande.append(post)
    if len(falt) < 2:
        return None, x
    falt[-1][1].extend(vantande)  # det som står efter sista tecknet följer med, så att textmatrisen hamnar rätt
    ut = []
    for x0, delar in falt:
        element = []
        for post in delar:
            if post[0] == "k":
                element.append(post[1])
            elif element and isinstance(element[-1], bytes):
                element[-1] += post[1]
            else:
                element.append(post[1])
        ut.append((x0, element))
    return ut, x


def _ser_ut_som_tabellrad(matris):
    """True när en textvisning ser ut att ha beloppskolumner (issue #97): minst två fält som är tal, eller ett belopp
    med tusentalsavgränsning ("1 795 000"), med minst två mellanslag (RADSTRANG) eller en förskjutning på minst
    STOR_FORSKJUTNING mellan fälten. Rader som "Org.nr  556677-8899" eller "Sida  3" i en sidfot har inga belopp och
    räknas inte; annars skulle en enda sådan rad göra alla tabeller på sidan osäkra."""
    text = b""
    for v in matris:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if -float(v) >= STOR_FORSKJUTNING and text:
                text += b"  "
            continue
        text += _strangens_byte(v).replace(b"\x00", b"")
    falt = [f.strip() for f in RADSTRANG.split(text)]
    tal = [f for f in falt[1:] if f and BELOPPSFALT.fullmatch(f)]
    return len(tal) >= 2 or any(TUSENTAL.fullmatch(f) for f in tal)


def _osaker_visning(matris, bredd, lage, fonter):
    """True när en textvisning ser ut som en tabellrad (_ser_ut_som_tabellrad) men bredderna saknas, så att
    kolumnerna inte går att läsa ut säkert. Inte när bredderna saknas för att pypdf saknar standardtabellen."""
    namn = lage[b"Tf"][0] if lage[b"Tf"] is not None else None
    if bredd is not None or namn is None or _bredder_okanda(fonter.get(namn)):
        return False
    return _ser_ut_som_tabellrad(matris)


def _dela_strangrader(sida, ops=None):
    """Delar en textsträng som är en hel tabellrad i ett textobjekt per fält, med fältets x räknat ur
    teckenbredderna (issue #97, två filer i fas 4-gruppens material från olika pdf-program).

    En del program skriver varje tabellrad som en enda sträng, "(Belopp vid årets ingång      50 000      -30 000)
    Tj", där kolumnernas läge bara framgår av mellanslagen och teckenbredderna. pypdf:s layoutläge skriver strängen
    tecken för tecken, så att ett mellanslag (en fjärdedels em) tar lika stor plats som en siffra (en halv em).
    Beloppen hamnar då längre åt höger ju fler mellanslag som står före dem: i eget kapital-tabellen blev tre
    kolumner sex, och belopp som står under varandra i pdf:en hamnade i olika kolumner.

    Varje tecken i en textvisning (Tj eller TJ) får sitt läge ur bredderna, Tc, Tw, Tz och förskjutningarna. Ett glapp
    mellan två tecken som inte är mellanslag skiljer två fält när det är minst STRANGLUCKA em brett eller är minst
    två mellanslag i rad (programmets utfyllnad). Ett ensamt mellanslag (en fjärdedels em) gör det aldrig, så
    "50 000" står kvar som ett belopp; ett ensamt mellanslag som är minst en em brett (ordavstånd) delar. Med stort
    Tw kan marginaljusterad brödtext då bli ett textobjekt per ord, men det är ofarligt: varje ord får sitt läge ur
    geometrin och står där det stod, så layouttexten blir densamma utom mellanrummen.

    Det första fältet står kvar i textobjektet som förut. Varje följande fält får ett eget textobjekt med en Tm som
    sätter dess läge, och mellanslagen och förskjutningarna i glappen tas bort. Geometrin är oförändrad. En visning
    delas inte när en ny visning i samma textobjekt fortsätter där den slutade och en placering från radens början
    (Td, TD, T*, ' eller ") kommer senare i objektet: det sista fältets Tm har då flyttat radens början. Typsnittets
    bredder och mellanslag ska gå att läsa (_teckenbredder, _blanka_koder).

    Så ser raderna ut i en av filerna i issuen: varje belopp är "-12", " " och "345" i samma textobjekt, och beloppet
    i nästa kolumn står i samma TJ efter en stor förskjutning ("[(345) -5200 (12)] TJ", påhittade tal).

    Returnerar (ändrad, osäker): osäker är True när en visning ser ut som en tabellrad (_ser_ut_som_tabellrad) men
    bredderna saknas, så att kolumnerna inte går att läsa ut säkert. ops: sidans
    operationer om de redan är tolkade."""
    from pypdf.generic import ArrayObject, ByteStringObject, ContentStream, FloatObject, NameObject, NumberObject

    ops = _operationer(sida) if ops is None else ops
    if ops is None:
        return False, False
    res = sida.get("/Resources")
    res = res.get_object() if res is not None else {}
    fonter = res.get("/Font")
    fonter = fonter.get_object() if fonter is not None else {}

    def tal(v):
        v = float(v)
        return NumberObject(int(v)) if v.is_integer() else FloatObject(round(v, 6))

    lage = {b"Tc": 0.0, b"Tw": 0.0, b"Tz": 100.0, b"Tf": None, b"TL": 0.0}
    stack, dela, osaker = [], {}, False  # index för visningen -> (textmatris, fält, radmatris, mer efter)
    cache = {}  # typsnittets namn -> (bredder, mellanslag), för _strangens_falt
    placering = (b"Tm", b"Td", b"TD", b"T*", b"'", b'"')
    n, i = len(ops), 0
    try:
        while i < n:
            operander, op = ops[i]
            if op == b"q":
                stack.append(dict(lage))
            elif op == b"Q":
                lage = stack.pop() if stack else lage
            elif op in (b"Tc", b"Tw", b"Tz", b"TL") and operander:
                lage[op] = float(operander[0])
            elif op == b"Tf" and len(operander) == 2:
                lage[b"Tf"] = (operander[0], float(operander[1]))
            elif op == b"BT":
                j = i + 1
                while j < n and ops[j][1] != b"ET":
                    j += 1
                tlm = tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
                inre = dict(lage)
                efter = {}  # k -> (nästa placering eller visning efter k, kommer en placering från radens början senare)
                nasta, relativ = None, False
                for k in range(j - 1, i, -1):  # bakifrån, så att ett stort textobjekt inte gås igenom en gång per visning
                    efter[k] = (nasta, relativ)
                    y = ops[k][1]
                    if y in placering or y in (b"Tj", b"TJ"):
                        nasta = y
                    relativ = relativ or y in placering[1:]
                for k in range(i + 1, j):
                    o, x = ops[k]
                    if x in (b"Tc", b"Tw", b"Tz", b"TL") and o:
                        inre[x] = float(o[0])
                    elif x == b"Tf" and len(o) == 2:
                        inre[b"Tf"] = (o[0], float(o[1]))
                    elif x == b"Tm" and len(o) == 6:
                        tlm = tm = [float(v) for v in o]
                    elif x in (b"Td", b"TD") and len(o) == 2:
                        tlm = tm = _mult6([1, 0, 0, 1, float(o[0]), float(o[1])], tlm)
                        if x == b"TD":
                            inre[b"TL"] = -float(o[1])
                    elif x in (b"T*", b"'", b'"'):
                        tlm = tm = _mult6([1, 0, 0, 1, 0, -inre[b"TL"]], tlm)
                        tm = None if x != b"T*" else tm  # ' och " visar text: läget efter dem räknas inte
                        if x != b"T*" and o and not isinstance(o[-1], (int, float)):
                            osaker = osaker or _osaker_visning([o[-1]], _strangens_falt([o[-1]], inre, fonter, cache)[1],
                                                               inre, fonter)
                    elif x in (b"q", b"Q", b"cm"):
                        break  # ogiltigt i ett textobjekt: rör inte resten av det
                    elif x in (b"Tj", b"TJ") and o:
                        matris = o[0] if x == b"TJ" else [o[0]]
                        if x == b"TJ" and not isinstance(matris, list):
                            break
                        falt, bredd = _strangens_falt(matris, inre, fonter, cache)
                        osaker = osaker or _osaker_visning(matris, bredd, inre, fonter)
                        if tm is None:
                            continue
                        nasta, relativ = efter[k]
                        if falt and (not relativ or nasta in placering):
                            dela[k] = (tm, falt, tlm, relativ, x)
                        tm = _mult6([1, 0, 0, 1, bredd, 0], tm) if bredd is not None else None
                lage = inre
                i = j
            i += 1
    except (TypeError, ValueError, IndexError, KeyError, AttributeError):
        return False, osaker
    if not dela:
        return False, osaker

    ut = []
    for k, (operander, op) in enumerate(ops):
        if k not in dela:
            ut.append((operander, op))
            continue
        tm, falt, tlm, mer, slag = dela[k]
        for nr, (x, element) in enumerate(falt):
            if nr:  # första fältet står kvar i textobjektet, där visningen stod (som i _dela_tj)
                ut.extend([([], b"ET"), ([], b"BT"), ([tal(v) for v in _mult6([1, 0, 0, 1, x, 0], tm)], b"Tm")])
            if slag == b"Tj":
                ut.append(([ByteStringObject(b"".join(element))], b"Tj"))
            else:
                ut.append(([ArrayObject([ByteStringObject(e) if isinstance(e, bytes) else e for e in element])],
                           b"TJ"))
        if mer:  # det som följer i textobjektet flyttar från radens början (Td, TD, T*, ' eller ")
            ut.extend([([], b"ET"), ([], b"BT"), ([tal(v) for v in tlm], b"Tm")])
    ny = ContentStream(None, None)
    ny.operations = ut
    sida[NameObject("/Contents")] = ny
    return True, osaker


class PdfFel(ValueError):
    """En pdf som inte går att öppna alls (0.6.46: lösenord, AES utan paketet cryptography, trasig fil).
    kod och text används på FRÅGA-raden: FRÅGA (<kod>): <text>."""

    def __init__(self, kod, text):
        super().__init__(text)
        self.kod, self.text = kod, text


def las_pdf(path):
    """PdfReader som är upplåst om det går (0.6.46, genomgång av pdf-format 2026-12-02).

    En pdf med bara ägarlösenord (utskrifts- eller kopieringsskydd) öppnas med det tomma lösenordet, som i en
    pdf-läsare. Förut kraschade kedjan med FileNotDecryptedError när ett användarlösenord krävdes, utan besked.
    Nu blir det PdfFel med kod pdf-losenord, och med kod pdf-krypterad när pdf:en är AES-krypterad och miljön
    saknar paketet cryptography (pypdf kan då inte läsa den)."""
    from pypdf import PdfReader
    from pypdf.errors import DependencyError, PdfReadError

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    namn = Path(path).name
    utan_skydd = ("Be användaren om en kopia utan lösenordsskydd (öppna pdf:en och skriv ut den till en ny pdf, "
                  "t.ex. med Microsoft Print to PDF), ett Excel-utkast, eller granska inte bolaget.")
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            if not reader.decrypt(""):
                raise PdfFel("pdf-losenord", f"{namn} är lösenordsskyddad och kan inte öppnas utan lösenordet. "
                             + utan_skydd)
            if len(reader.pages):  # en AES-krypterad ström avkodas först här
                innehall = reader.pages[0].get_contents()
                if innehall is not None:
                    innehall.get_data()
        len(reader.pages)
    except PdfFel:
        raise
    except DependencyError as e:
        raise PdfFel("pdf-krypterad", f"{namn} är krypterad (AES), och Python-paketet cryptography som behövs "
                     f"för att läsa den saknas i miljön ({e}). " + utan_skydd) from e
    except (PdfReadError, OSError, ValueError, KeyError) as e:
        raise PdfFel("pdf-trasig", f"{namn} gick inte att öppna som pdf ({type(e).__name__}: {e}). Be användaren "
                     "om en ny pdf ur programmet där årsredovisningen gjordes, ett Excel-utkast, eller granska inte "
                     "bolaget.") from e
    return reader


# --- Text i layoutläge -------------------------------------------------------------

# Ligaturer och mjuka bindestreck (0.6.46): "ﬁnansiella" (ett tecken för fi) hittades inte som "finansiella", så
# "Summa finansiella poster" och "Resultat efter finansiella poster" blev ej matchade. Typografiskt minus (−) lämnas
# som det är: beloppstolkningen hanterar det redan, och källbankens text ska inte ändras.
TECKENBYTE = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
                            "\ufb05": "st", "\ufb06": "st", "\u00ad": ""})


def rensa(text):
    return text.translate(TECKENBYTE) if text else (text or "")


def _tecken(text):
    return len("".join((text or "").split()))


def _layout_ra(sida):
    try:
        return sida.extract_text(extraction_mode="layout") or ""
    except TypeError:  # äldre pypdf
        return sida.extract_text() or ""


def _vrid(sida, grader):
    """Vrider sidans innehåll exakt `grader` moturs (90, 180 eller 270) och tar bort /Rotate. Matrisen har exakta
    heltal, så att pypdf:s layoutläge ser texten som upprätt."""
    from pypdf.generic import ContentStream, FloatObject, NameObject, NumberObject, RectangleObject

    def tal(v):
        return NumberObject(int(v)) if float(v).is_integer() else FloatObject(v)
    box = sida.mediabox
    x0, y0, b, h = float(box.left), float(box.bottom), float(box.width), float(box.height)
    m = {90: [0, 1, -1, 0, h, 0], 180: [-1, 0, 0, -1, b, h], 270: [0, -1, 1, 0, 0, b]}[grader]
    ops = ContentStream(sida.get_contents(), None).operations
    ny = ContentStream(None, None)
    ny.operations = ([([], b"q"), ([tal(v) for v in m], b"cm"), ([tal(1), tal(0), tal(0), tal(1), tal(-x0), tal(-y0)],
                                                                 b"cm")] + ops + [([], b"Q")])
    sida[NameObject("/Contents")] = ny
    nb, nh = (h, b) if grader in (90, 270) else (b, h)
    sida[NameObject("/MediaBox")] = RectangleObject([0, 0, nb, nh])
    if "/CropBox" in sida:
        del sida["/CropBox"]
    sida[NameObject("/Rotate")] = NumberObject(0)


def _ratta_vriden_text(sida, layouttext_nu=None):
    """Vrider sidan när layoutläget tappar texten (0.6.46): pypdf:s layoutläge stryker text som är vriden mot sidan
    (liggande sidor med /Rotate, eller en tabell som står på tvären), och sidan gav 0 rader. Sidan vrids då
    90, 180 eller 270 grader, och den vridning som ger mest text i layoutläget behålls. Grader eller None.
    En sida där oppna() har sett att all text står upprätt (_upprat) prövas inte (issue #73)."""
    from pypdf.generic import ContentStream

    if getattr(sida, "_gs_upprat", False):
        return None
    vanlig = _tecken(sida.extract_text())
    if vanlig < 20 or sida.get_contents() is None:
        return None
    layout = _tecken(_layout_ra(sida) if layouttext_nu is None else layouttext_nu)
    if layout >= 0.8 * vanlig:
        return None
    original = (sida.get("/Contents"), sida.get("/MediaBox"), sida.get("/CropBox"), sida.get("/Rotate"))
    try:
        ContentStream(sida.get_contents(), None)
    except Exception:
        return None
    bast, bast_n = None, layout
    for grader in (90, 270, 180):
        _vrid(sida, grader)
        n = _tecken(_layout_ra(sida))
        if n > bast_n:
            bast, bast_n = grader, n
        _aterstall(sida, original)
    if bast is None or bast_n < 1.5 * max(layout, 1):
        return None
    _vrid(sida, bast)
    return bast


def _aterstall(sida, original):
    from pypdf.generic import NameObject
    for nyckel, varde in zip(("/Contents", "/MediaBox", "/CropBox", "/Rotate"), original):
        if varde is None:
            if nyckel in sida:
                del sida[nyckel]
        else:
            sida[NameObject(nyckel)] = varde


BOKSTAVSORD = re.compile(r"[A-Za-zÅÄÖåäöÉé]{3,}")


def _dela_uppslag(text, bredd, hojd):
    """Vänster och höger halva av ett uppslag med två sidor per ark (0.6.46), annars None.

    Layoutläget ger varje rad som "vänster sidas rad    höger sidas rad", så att resultaträkningen och
    balansräkningen blandades ihop. Ett liggande ark (bredd/höjd 1,25–1,6) delas där en kolumn mitt på arket är
    tom på alla rader, och bara när båda halvorna har ord (minst 3 bokstäver) på minst 40 % av sina rader: en
    liggande tabell med benämningar till vänster och belopp till höger delas alltså inte."""
    if not hojd or not 1.25 <= bredd / hojd <= 1.6:
        return None
    rader = [r.rstrip() for r in text.splitlines()]
    ifyllda = [r for r in rader if r.strip()]
    if len(ifyllda) < 10:
        return None
    langd = max(len(r) for r in ifyllda)
    mitt = langd // 2
    kandidater = []
    for c in range(int(langd * 0.38), int(langd * 0.62)):
        if all(not r[c - 1:c + 2].strip() for r in ifyllda):
            kandidater.append(c)
    if not kandidater:
        return None
    c = min(kandidater, key=lambda x: abs(x - mitt))
    vanster = [r[:c].rstrip() for r in rader]
    hoger = [r[c:].rstrip() for r in rader]

    def ordandel(delrader):
        fyllda = [r for r in delrader if r.strip()]
        if len(fyllda) < 0.25 * len(ifyllda):
            return 0
        return sum(1 for r in fyllda if BOKSTAVSORD.search(r)) / len(fyllda)
    if ordandel(vanster) < 0.4 or ordandel(hoger) < 0.4:
        return None
    ind = min((len(r) - len(r.lstrip()) for r in hoger if r.strip()), default=0)
    return "\n".join(vanster), "\n".join(r[ind:] for r in hoger)


def layouttext(sida):
    """Sidans text i layoutläge som kedjan läser den (0.6.46): ligaturer upplösta och ett uppslag med två sidor
    per ark uppdelat, vänster sida först. Använd i stället för extract_text(extraction_mode="layout")."""
    text = getattr(sida, "_gs_layout", None)  # oppna() har redan läst sidan
    if text is None:
        text = rensa(_layout_ra(sida))
    box = sida.mediabox
    delar = _dela_uppslag(text, abs(float(box.width)), abs(float(box.height)))
    return "\n".join(delar) if delar else text


def vanlig_text(sida):
    """Sidans text utan layout (som extract_text()), med ligaturerna upplösta. Ett uppslag delas, och en sida som
    oppna() har vridit upprätt tas ur layouttexten: pypdf:s vanliga läge tappade å, ä och ö på en vriden sida."""
    text = getattr(sida, "_gs_layout", None)
    box = sida.mediabox
    delar = _dela_uppslag(text if text is not None else rensa(_layout_ra(sida)), abs(float(box.width)),
                          abs(float(box.height)))
    if delar or getattr(sida, "_gs_vriden", False):
        kalla = "\n".join(delar) if delar else (text if text is not None else rensa(_layout_ra(sida)))
        return "\n".join(" ".join(r.split()) for r in kalla.splitlines() if r.strip())
    return rensa(sida.extract_text() or "")


# 0.6.51 (formattestet 2026-12-02): signeringstjänsternas stämpel på varje sida. Penneo ("Penneo dokumentnyckel:
# XXXXX-…") står i marginalen på samma layoutrad som sidans sista beloppsrad, så raden lästes inte (Årets resultat i
# Hallandshärad, en notrad i Björkäng). Scrive ("Transaktion 0922… Signerat DB, EK") skrivs ovanpå skannade sidor,
# så sidorna räknades som textsidor och bildavlästes aldrig. Capego SmartSign ("Document ID:
# <uuid>") och GetAccept ("… signeringstjänsten GetAccept.", "Fingerprint: <hex>") gör likadant.
STAMPEL_ID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|\b[0-9a-f]{16,}\b|\b\d{12,}\b"
                        r"|\b[A-Z0-9]{4,}(?:-[A-Z0-9]{4,}){3,}\b", re.I)
STAMPEL_ORD = re.compile(r"signer|signatur|signature|envelope id", re.I)
STAMPEL_MINST = 12  # kortare fält räknas aldrig som stämpel


def _falt(rad):
    """Radens fält: text åtskild av minst tre blanksteg, som las_arsredovisning delar raderna."""
    return [f for f in re.split(r" {3,}", rad.strip()) if f]


def stamplar(sidtexter):
    """Fälten som är en signeringsstämpel: samma text (blanksteg ihopslagna) på minst hälften av sidorna och minst
    två sidor, minst STAMPEL_MINST tecken, och med ett id (uuid, långt hexadecimalt tal eller nummer, nyckel i
    grupper som Penneos) eller ordet signera/signatur. Sidhuvuden som bolagsnamn och "Org.nr 556540-9751" har
    inget sådant id och står kvar här; rensning.utan_sidhuvud tar dem om de upprepas. Returnerar en mängd
    fälttexter."""
    n = len(sidtexter)
    if n < 2:
        return set()
    forekomst = {}
    for i, text in enumerate(sidtexter):
        for rad in (text or "").splitlines():
            for f in _falt(rad):
                nyckel = " ".join(f.split())
                if len(nyckel) >= STAMPEL_MINST and (STAMPEL_ID.search(nyckel) or STAMPEL_ORD.search(nyckel)):
                    forekomst.setdefault(nyckel, set()).add(i)
    grans = max(2, (n + 1) // 2)
    return {f for f, sidor in forekomst.items() if len(sidor) >= grans}


def utan_stamplar(text, stampel):
    """Texten utan stämpelfälten. Fältet ersätts med blanksteg, så att övriga kolumner står kvar på samma plats
    (las_arsredovisning jämför kolumnlägen); en rad som bara var stämpel tas bort."""
    if not stampel or not text:
        return text
    ut = []
    for rad in text.splitlines():
        ny = rad
        for f in _falt(rad):
            if " ".join(f.split()) in stampel:
                ny = ny.replace(f, " " * len(f), 1)
        if ny.strip() or not rad.strip():
            ut.append(ny.rstrip() if ny is not rad else rad)
    return "\n".join(ut)


def ar_stampelfalt(falt):
    """True när fältet ser ut som en signeringsstämpel: minst STAMPEL_MINST tecken och ett id eller ordet
    signera/signatur, som i stamplar() men utan kravet att texten upprepas på flera sidor."""
    nyckel = " ".join(falt.split())
    return len(nyckel) >= STAMPEL_MINST and bool(STAMPEL_ID.search(nyckel) or STAMPEL_ORD.search(nyckel))


def utan_stampelrader(text):
    """Texten utan de rader där varje fält ser ut som en signeringsstämpel (issue #94). Används bara för sidor som en
    bild täcker: en skannad sida vars textlager är en signeringsrad som skiljer sig mellan sidorna (sidnummer,
    datum, id per sida) räknas då inte som text, fast stamplar() inte hittar samma rad på flera sidor."""
    if not text:
        return text
    return "\n".join(r for r in text.splitlines() if not (_falt(r) and all(ar_stampelfalt(f) for f in _falt(r))))


def oppna(path):
    """Upplåst PdfReader med lagade sidor och typsnitt. reader.lagningar = {"formular": [sidor], "typsnitt": antal,
    "vridna": [sidor], "uppslag": [sidor]}. En pdf som inte går att öppna ger PdfFel."""
    reader = las_pdf(path)
    lag = {"formular": [], "typsnitt": 0, "vridna": [], "uppslag": []}
    tolkade = {}  # (objektnummer, generation) -> operationer, för strömmar som de står i filen (issue #73)
    for nr, sida in enumerate(reader.pages, start=1):
        try:
            if _platta_formular(sida, tolkade):
                lag["formular"].append(nr)
        except Exception:
            continue
    # Innehållet tolkas en gång för båda lagningarna och prövningen av upprätt text (issue #73): förut tolkade varje
    # lagning sidan på nytt. Skrev en lagning om sidan läser _operationer den omskrivna sidans operationer utan ny
    # tolkning.
    for nr, sida in enumerate(reader.pages, start=1):
        try:
            ops = _operationer(sida, tolkade)
        except Exception:
            ops = None
        if ops is None:
            continue
        try:
            if _normalisera_textmatris(sida, ops):
                lag.setdefault("textmatris", []).append(nr)
                ops = _operationer(sida)
        except Exception:
            pass
        try:
            if _normalisera_ctm(sida, ops):
                lag.setdefault("ctm", []).append(nr)
                ops = _operationer(sida)
        except Exception:
            pass
        try:
            if _dela_textobjekt(sida, ops):
                lag.setdefault("textobjekt", []).append(nr)
                ops = _operationer(sida)
        except Exception:
            pass
        try:
            if _dela_tj(sida, ops):
                lag.setdefault("tj", []).append(nr)
                ops = _operationer(sida)
        except Exception:
            pass
        try:
            andrad, osaker = _dela_strangrader(sida, ops)
            if andrad:
                lag.setdefault("strangrader", []).append(nr)
                ops = _operationer(sida)
            if osaker:
                lag.setdefault("osakra_kolumner", []).append(nr)
        except Exception:
            pass
        try:
            if ops is not None and _ta_bort_text_utanfor_sidan(sida, ops):
                lag.setdefault("utanfor", []).append(nr)
                ops = _operationer(sida)
        except Exception:
            pass
        sida._gs_upprat = ops is not None and _upprat(sida, ops, tolkade)
    fonts, sett = [], set()
    for sida in reader.pages:
        res = sida.get("/Resources")
        res = res.get_object() if res is not None else {}
        f = res.get("/Font")
        for ref in (f.get_object().values() if f is not None else []):
            font = ref.get_object()
            if id(font) not in sett:
                sett.add(id(font))
                fonts.append(font)
    grund = _grundglyfer(fonts)
    if grund:
        for font in fonts:
            lag["typsnitt"] += _laga_typsnitt(font, grund)
    for nr, sida in enumerate(reader.pages, start=1):
        try:
            lay = _layout_ra(sida)
            if _ratta_vriden_text(sida, lay):
                lag["vridna"].append(nr)
                sida._gs_vriden = True
                lay = _layout_ra(sida)
            sida._gs_layout = rensa(lay)  # layouttext() och vanlig_text() läser inte sidan en gång till
            box = sida.mediabox
            if _dela_uppslag(sida._gs_layout, abs(float(box.width)), abs(float(box.height))):
                lag["uppslag"].append(nr)
        except Exception:
            continue
    stampel = stamplar([getattr(s, "_gs_layout", "") or "" for s in reader.pages])
    if stampel:
        lag["stamplar"] = sorted(stampel)
        for sida in reader.pages:
            if getattr(sida, "_gs_layout", None) is not None:
                sida._gs_layout = utan_stamplar(sida._gs_layout, stampel)
    reader.lagningar = lag
    reader.tolkade = tolkade  # sidklass.klassa återanvänder tolkningarna
    return reader


def lagningar(reader):
    return getattr(reader, "lagningar", {"formular": [], "typsnitt": 0, "vridna": [], "uppslag": []})


def beskrivning(reader):
    """En rad för loggen, eller None när inget lagades."""
    lag = lagningar(reader)
    delar = []
    if lag["formular"]:
        delar.append(f"{len(lag['formular'])} sidor som formulärobjekt lades direkt på sidan")
    if lag.get("textmatris"):
        delar.append(f"{len(lag['textmatris'])} sidor med skalad textmatris räknades om till teckenstorlek")
    if lag.get("ctm"):
        delar.append(f"{len(lag['ctm'])} sidor med skalad CTM och stor teckenstorlek räknades om till teckenstorlek")
    if lag.get("textobjekt"):
        delar.append(f"{len(lag['textobjekt'])} sidor med flera fält i samma textobjekt delades upp per fält")
    if lag.get("tj"):
        delar.append(f"{len(lag['tj'])} sidor med flera fält i samma TJ delades upp per fält")
    if lag.get("strangrader"):
        delar.append(f"{len(lag['strangrader'])} sidor med hela tabellrader i en textsträng delades upp per fält")
    if lag.get("osakra_kolumner"):
        delar.append(f"{len(lag['osakra_kolumner'])} sidor med hela tabellrader i en textsträng kunde inte delas "
                     "upp (teckenbredderna saknas)")
    if lag["typsnitt"]:
        delar.append(f"{lag['typsnitt']} felkodade bokstäver (å, ä, ö) lagades")
    if lag.get("vridna"):
        delar.append(f"{len(lag['vridna'])} sidor med vriden text vreds upprätt")
    if lag.get("uppslag"):
        delar.append(f"{len(lag['uppslag'])} ark med två sidor delades i vänster och höger sida")
    if lag.get("stamplar"):
        delar.append("signeringsstämpeln togs bort (" + "; ".join(s[:60] for s in lag["stamplar"]) + ")")
    return "Textlagret: " + ", ".join(delar) + "." if delar else None


if __name__ == "__main__":
    import sys
    r = oppna(sys.argv[1])
    print(beskrivning(r) or "Inget att laga.")
    if len(sys.argv) > 2:
        print(layouttext(r.pages[int(sys.argv[2]) - 1]))
