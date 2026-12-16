"""Avläsning av skannade sidor: två oberoende läsningar, och koden avgör vilka belopp som går att använda.

En skannad sida (bild utan text) har inget textlager att läsa. Claude läser då av sidbilden två gånger, oberoende av
varandra (läsning A och B), och skriver av den som text. Koden gör resten:

1. forbered: tar ut sidbilderna och skriver uppdrag.json med vilka läsningar som behövs och hur de ska skrivas.
2. konvertera_med_avlasning: kör konverteringsmotorn på årsredovisningen två gånger, en gång med läsning A och en
   gång med läsning B för de skannade sidorna, och jämför de två dokumenten belopp för belopp (samma tabell, samma
   rad, samma kolumn). Ett belopp används bara när båda läsningarna har läst det säkert och lika. Annars blir det
   osäkert och "kan inte kontrolleras" i varje kontroll som berör det. Ingen läsning väger tyngre än den andra, och
   ingen kontroll används för att välja mellan läsningarna: en summa som stämmer får aldrig avgöra vilket av två
   olika avlästa tal som är rätt.

Sedan körs samma kontroller som för en vanlig pdf. Att summor, noter och balans går ihop är då också ett tecken på
att avläsningen blev rätt; en avläsning som är fel på samma sätt två gånger fångas oftast av en summa som inte
stämmer.

Ordningen och låsningen är kod, inte en uppmaning (issue #72). ta_emot tar emot läsningsfilerna som avläsaren skrivit:
en läsning låses (kopieras till undermappen inlamnat/, skrivskyddas och registreras med kontrollsumma i
inlamnat/logg.json) och filen tas bort ur arbetsmappen. Läsning B tas emot först när läsning A av samma sida låstes
vid en tidigare körning; en läsning B som skrivs innan dess avvisas och måste göras om. En låst läsning går inte att
byta ut: en ny fil med samma namn avvisas, och en låst fil som ändrats stoppar avläsningen (AvlasningStoppad). Är
läsning A och B lika i varje tecken på en sida med många belopp noteras det i utskriften och rapporten, eftersom två
oberoende läsningar nästan alltid skiljer sig i något tecken. saknade lämnar ut nästa läsning per sida: A först, B
när A är låst. Jämförelsen läser bara låsta läsningar.

Formatet för en läsning (INSTRUKTION) är vanlig text med | mellan fälten i tabellrader. Koden ställer upp fälten i
kolumner, högerställda räknat från höger, så att avläsaren aldrig behöver räkna mellanslag. En fil utan | läses som
layouttext.
"""
import difflib
import hashlib
import json
import os
import re
import shutil
import stat
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from .belopp import normalisera_namn
from .inlasning import sidbilder
from .konvertering import konvertera
from .konvertering.underskrifter import avbryt

SCHEMA = "avlasning/1"
LASNINGAR = ("A", "B")
MELLANRUM = 4
INLAMNAT = "inlamnat"  # låsta läsningar och logg.json
AVVISADE = "avvisade"  # läsningar som inte togs emot
MANGA_BELOPP = 10  # så många beloppsfält gör att två teckenidentiska läsningar noteras

INSTRUKTION = """Skriv av sidan exakt som den står tryckt, en tryckt rad per rad i filen. Räkna aldrig, rätta aldrig
och fyll aldrig i något som inte syns på sidan.

- Rubriker och löptext: skriv raden som den står.
- Tabellrader: etikett | not | belopp | belopp, med | mellan fälten. Notfältet kan utelämnas när tabellen inte har
  notkolumn. Varje rad i en tabell har lika många beloppsfält som tabellen har beloppskolumner; en tom cell blir ett
  tomt fält, till exempel "Övriga fordringar | 12 000 |".
- Kolumnrubriker: tomt först och sedan rubrikerna i beloppens ordning, till exempel "| Not | 2026-12-31 | 2025-12-31".
  En rubrik på två rader blir två rader. Står en rubrik som "Balansräkning" på samma rad som kolumnrubrikerna, skriv
  rubriken på en egen rad och kolumnrubrikerna på nästa.
- Belopp som de står: tusental med mellanslag, minus som det står (-, − eller parentes), decimaltal med komma. Ett
  tankstreck för noll skrivs som tankstreck.
- Ett belopp, notnummer eller tecken du inte kan läsa säkert skrivs [?]. Gissa aldrig.
- Sidhuvud och sidfot (bolagsnamn, sidnummer) skrivs som vanliga rader, utan |.
- Text som står lodrätt i marginalen (arkivnummer, stämplar) skrivs inte av.

Läs bara den bild du har fått (läsning A: hela sidan; läsning B: de två inzoomade halvorna) och skriv bara den fil du
har fått. Halvorna är sidans övre och nedre del och överlappar något i mitten: skriv varje tryckt rad en gång.
Öppna inga andra filer i mappen. Programmet tar emot läsning B först när läsning A av sidan är inlämnad, och en
inlämnad läsning kan inte ändras.
"""


def mapp_for(fil, bas=None, tillagg=""):
    """Mappen för en fils avläsning: <bas>/<namn><tillagg>_avlasning, där bas som standard är filens egen mapp.
    tillagg skiljer två filer med samma namn åt när de delar bas (årets och fjolårets)."""
    fil = Path(fil)
    return Path(bas or fil.resolve().parent) / f"{fil.stem}{tillagg}_avlasning"


def _sha1(fil):
    return hashlib.sha1(Path(fil).read_bytes()).hexdigest()


def _lasningsfil(nr, lasning):
    return f"sida{nr:02d}_{lasning}.txt"


class AvlasningStoppad(Exception):
    """En inlämnad läsning har ändrats eller tagits bort. Programmet använder den inte, och avläsningen måste göras
    om. text säger vad som hänt och vad användaren ska göra."""

    def __init__(self, text):
        super().__init__(text)
        self.text = text


def _ta_bort(sokvag):
    """Tar bort en fil eller mapp, också skrivskyddade filer (inlämnade läsningar, och Windows)."""
    sokvag = Path(sokvag)
    if not sokvag.exists():
        return
    if sokvag.is_dir():
        for f in sokvag.rglob("*"):
            os.chmod(f, stat.S_IWRITE | stat.S_IREAD | (stat.S_IEXEC if f.is_dir() else 0))
        shutil.rmtree(sokvag)
    else:
        os.chmod(sokvag, stat.S_IWRITE | stat.S_IREAD)
        sokvag.unlink()


def forbered(inlast, mapp):
    """Tar ut sidbilderna för de skannade sidorna och skriver uppdrag.json. Gör inget om uppdraget redan finns för
    samma fil; är filen en annan tas den förra körningens bilder och läsningar bort, så att de aldrig blandas in."""
    mapp = Path(mapp)
    mapp.mkdir(parents=True, exist_ok=True)
    sha = _sha1(inlast.kalla)
    upp_fil = mapp / "uppdrag.json"
    if upp_fil.is_file():
        upp = json.loads(upp_fil.read_text(encoding="utf-8"))
        if upp.get("sha1") == sha and all((mapp / s["bild"]).is_file() for s in upp["sidor"]):
            return _gor_om_misslyckade(inlast, mapp, upp) if upp.get("fel") else upp
    for gammal in list(mapp.glob("sida*.png")) + list(mapp.glob("sida*_[AB].txt")):
        _ta_bort(gammal)
    _ta_bort(mapp / INLAMNAT)
    _ta_bort(mapp / AVVISADE)
    bilder = sidbilder.ta_ut(inlast.kalla, inlast.skannade_sidor, mapp)
    sidor = [{**s, **{x: _lasningsfil(s["sida"], x) for x in LASNINGAR}} for s in bilder["sidor"]]
    upp = {"schema": SCHEMA, "kalla": str(inlast.kalla), "sha1": sha, "instruktion": INSTRUKTION, "sidor": sidor,
           "fel": bilder["fel"], "lag_upplosning": bilder["lag_upplosning"]}
    upp_fil.write_text(json.dumps(upp, ensure_ascii=False, indent=1), encoding="utf-8")
    return upp


def _gor_om_misslyckade(inlast, mapp, upp):
    """Ett misslyckat uttag (saknad Pillow, diskfel, minnesbrist) sparas inte som slutgiltigt: sidorna i fel tas ut
    på nytt och läggs till i uppdraget. Redan uttagna sidor och inlämnade läsningar rörs inte."""
    nya = sidbilder.ta_ut(inlast.kalla, [f["sida"] for f in upp["fel"]], mapp)
    sidor = sorted(upp["sidor"] + [{**s, **{x: _lasningsfil(s["sida"], x) for x in LASNINGAR}} for s in nya["sidor"]],
                   key=lambda s: s["sida"])
    upp = {**upp, "sidor": sidor, "fel": nya["fel"],
           "lag_upplosning": sorted(set(upp["lag_upplosning"]) | set(nya["lag_upplosning"]))}
    (Path(mapp) / "uppdrag.json").write_text(json.dumps(upp, ensure_ascii=False, indent=1), encoding="utf-8")
    return upp


# --- inlämningen ----------------------------------------------------------------------------------------------

def _sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _nyckel(sida, lasning):
    return f"{sida}{lasning}"


def _logg(mapp):
    f = Path(mapp) / INLAMNAT / "logg.json"
    if f.is_file():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"lasningar": {}, "identiska": [], "avvisade": []}


def _skriv_logg(mapp, logg):
    (Path(mapp) / INLAMNAT).mkdir(exist_ok=True)
    (Path(mapp) / INLAMNAT / "logg.json").write_text(json.dumps(logg, ensure_ascii=False, indent=1), encoding="utf-8")


def _normal(text):
    """Texten utan skillnader som inte syns: radslut och blanksteg sist på raderna, tomma rader först och sist."""
    return "\n".join(r.rstrip() for r in text.replace("\r\n", "\n").replace("\r", "\n").strip().split("\n"))


def antal_belopp(text):
    """Antalet ifyllda fält med siffror i tabellraderna (| mellan fälten) i en läsning, utom [?]."""
    return sum(1 for r in text.splitlines() if "|" in r for f in r.split("|")[1:]
               if f.strip() and f.strip() != "[?]" and any(t.isdigit() for t in f))


def inlamnade(upp, mapp):
    """{(sida, läsning): text} för de låsta läsningarna. Stoppar (AvlasningStoppad) om en låst läsning har ändrats
    eller tagits bort efter inlämningen: en sådan läsning används aldrig."""
    mapp = Path(mapp)
    logg = _logg(mapp)
    ut = {}
    for s in upp["sidor"]:
        for x in LASNINGAR:
            post = logg["lasningar"].get(_nyckel(s["sida"], x))
            if post is None:
                continue
            f = mapp / INLAMNAT / s[x]
            text = f.read_text(encoding="utf-8") if f.is_file() else None
            if text is None or _sha256(text) != post["sha256"]:
                raise AvlasningStoppad(
                    f"Läsning {x} av sida {s['sida']} ({INLAMNAT}/{s[x]}) har ändrats eller tagits bort efter att den "
                    "lämnades in. Programmet använder aldrig en läsning som ändrats efter inlämningen, så avläsningen "
                    f"av {Path(upp['kalla']).name} måste göras om från början: ta bort mappen {mapp.resolve()} och "
                    "kör samma kommando igen.")
            ut[(s["sida"], x)] = text
    return ut


def _avvisa(mapp, fil, logg, sida, lasning, skal):
    (Path(mapp) / AVVISADE).mkdir(exist_ok=True)
    nr = len(logg["avvisade"]) + 1
    mal = Path(mapp) / AVVISADE / f"{fil.stem}_avvisad{nr}{fil.suffix}"
    fil.replace(mal)
    logg["avvisade"].append({"sida": sida, "lasning": lasning, "fil": mal.name, "skal": skal})
    _skriv_logg(mapp, logg)  # loggen följer med varje flytt: ett avbrott senare i körningen tappar ingen läsning
    return mal


def ta_emot(upp, mapp):
    """Tar emot läsningsfilerna i mappen och låser dem. Returnerar ett meddelande per läsning som inte togs emot, för
    utskriften.

    - Läsning A låses när filen finns.
    - Läsning B låses bara om läsning A av samma sida låstes vid en tidigare körning. Annars avvisas den: den kan ha
      skrivits samtidigt som läsning A eller före den, och programmet kan inte visa att den är oberoende.
    - En läsning som redan är låst kan inte bytas ut: en ny fil med samma namn och annat innehåll avvisas.
    - Är läsning B lika med läsning A i varje tecken, på en sida med minst MANGA_BELOPP belopp, noteras det i loggen
      och blir en varning i dokumentet (utskriften och rapporten).

    Låsta läsningar flyttas till inlamnat/ och skrivskyddas, avvisade till avvisade/, så att arbetsmappen bara har
    sidbilderna och de läsningar som återstår."""
    mapp = Path(mapp)
    lasta = inlamnade(upp, mapp)
    logg = _logg(mapp)
    fore = set(logg["lasningar"])
    medd = []
    for s in upp["sidor"]:
        nr = s["sida"]
        for x in LASNINGAR:
            fil = mapp / s[x]
            if not fil.is_file():
                continue
            text = fil.read_text(encoding="utf-8")
            if not text.strip():
                continue
            nyckel = _nyckel(nr, x)
            if nyckel in logg["lasningar"]:
                if _sha256(text) == logg["lasningar"][nyckel]["sha256"]:
                    fil.unlink()
                    continue
                mal = _avvisa(mapp, fil, logg, nr, x, "redan inlämnad")
                medd.append(f"Sida {nr}: läsning {x} är redan inlämnad och kan inte ändras. Den nya filen används inte "
                            f"(flyttad till {AVVISADE}/{mal.name}); den inlämnade läsningen gäller.")
                continue
            if x == "B" and _nyckel(nr, "A") not in fore:
                mal = _avvisa(mapp, fil, logg, nr, x, "läsning A inte inlämnad före läsning B")
                medd.append(f"Sida {nr}: läsning B togs inte emot, eftersom läsning A av sidan inte var inlämnad när "
                            f"läsning B skrevs (flyttad till {AVVISADE}/{mal.name}). Läsning B lämnas ut nedan när "
                            "läsning A är inlämnad; gör den på nytt, utan läsning A.")
                continue
            (mapp / INLAMNAT).mkdir(exist_ok=True)
            mal = mapp / INLAMNAT / s[x]
            if mal.exists():
                os.chmod(mal, stat.S_IREAD | stat.S_IWRITE)  # skrivskyddad kopia som en avbruten körning inte loggade
            mal.write_text(text, encoding="utf-8")
            os.chmod(mal, stat.S_IREAD)
            logg["lasningar"][nyckel] = {"sida": nr, "lasning": x, "sha256": _sha256(text),
                                         "ordning": len(logg["lasningar"]) + 1}
            lasta[(nr, x)] = text
            if x == "B" and _normal(text) == _normal(lasta[(nr, "A")]) and antal_belopp(text) >= MANGA_BELOPP:
                logg["identiska"].append(nr)  # varning i dokumentet, se konvertera_med_avlasning
            _skriv_logg(mapp, logg)  # först loggen, sedan tas filen bort ur arbetsmappen
            fil.unlink()
    _skriv_logg(mapp, logg)
    return medd


def identisk_text(sida, belopp):
    return (f"Läsning A och B av sida {sida} är lika i varje tecken ({belopp} belopp). Två oberoende läsningar av en "
            "skannad sida skiljer sig nästan alltid i något tecken, så programmet kan inte visa att de gjordes "
            "oberoende av varandra. Jämför beloppen på sidan med sidbilden.")


def _klara(upp, mapp):
    """{sida: [rader i läsning A]} för sidor där båda läsningarna är inlämnade."""
    lasta = inlamnade(upp, mapp)
    return {s["sida"]: normalisera(lasta[(s["sida"], "A")]) for s in upp["sidor"]
            if all((s["sida"], x) in lasta for x in LASNINGAR)}


def avbrott_for(inlast, upp, mapp):
    """Avbrottet efter underskrifterna (se konvertering/underskrifter.py) när det går att se: textsidorna och de
    skannade sidor där båda läsningarna finns prövas tillsammans. Skannade sidor utan läsning är okända. None när
    underskrifterna inte hittats än."""
    klara = rendera(_klara(upp, mapp), kanter_i_texten(inlast, {s["sida"] for s in upp["sidor"]}))
    sidor = [(nr, klara.get(nr, rader)) for nr, rader in inlast.sidor]
    okanda = [s for s in inlast.skannade_sidor if s not in klara]
    return avbryt(replace(inlast, sidor=sidor, skannade_sidor=okanda, avbrott=None)).avbrott


def saknade(upp, mapp, inlast=None):
    """[(sida, läsning, sökväg)] för nästa läsning som behövs på varje sida: läsning A tills den är inlämnad, sedan
    läsning B. Läsning B lämnas alltså aldrig ut för en sida vars läsning A inte är inlämnad. Med inlast räknas bara
    sidorna före avbrottet efter underskrifterna, när det går att se: sidor efter underskrifterna läses inte."""
    gran = None
    if inlast is not None:
        a = avbrott_for(inlast, upp, mapp)
        gran = a["forsta_avskuren"] if a else None
    lasta = inlamnade(upp, mapp)
    ut = []
    for s in upp["sidor"]:
        if gran is not None and s["sida"] >= gran:
            continue
        x = next((x for x in LASNINGAR if (s["sida"], x) not in lasta), None)
        if x is not None:
            ut.append((s["sida"], x, Path(mapp) / s[x]))
    return ut


SIDNUMMER = re.compile(r"(sida\s*)?\d{1,3}\s*(\(\s*\d{1,3}\s*\)|(/|av)\s*\d{1,3})|sida\s*\d{1,3}", re.I)
MARGINALNUMMER = re.compile(r"\d{9,}")
KOLUMNRUBRIK = re.compile(r"not|\d{4}(/\d{2}|[-/]\d{2}[-/]\d{2})?(\s*[-–]\s*\d{4}([-/]\d{2}[-/]\d{2})?)?", re.I)


def normalisera(text):
    """Läsningens rader, med två skrivsätt som skiljer läsare åt fast de läst samma sak gjorda lika (issue #94):

    - Sidhuvud eller sidfot med | före sidnumret ("Bolaget AB | 4 (18)") blir en vanlig rad. Annars blev sidnumret
      ett belopp i en egen kolumn i den ena läsningen men inte i den andra, och tabellerna fick olika kolumner.
    - En rubrik på samma tryckta rad som kolumnrubrikerna ("Balansräkning | Not | 2025-06-30 | 2024-06-30") delas i
      rubriken och kolumnrubrikerna ("| Not | 2025-06-30 | 2024-06-30"), som instruktionen skriver dem.
    - En rad utan | som bara är ett långt nummer (arkivnummer som står lodrätt i marginalen) eller en
      signeringsstämpel ("Transaktion … Signerat …") tas bort. Den ena läsaren skriver av dem och den andra inte, och
      numret lästes som ett belopp i en egen kolumn.

    Båda läsningarna normaliseras på samma sätt, så ingen av dem väger tyngre och inget belopp ändras."""
    from .inlasning.pdftext import ar_stampelfalt

    ut = []
    for rad in text.splitlines():
        falt = [f.strip() for f in rad.split("|")] if "|" in rad else None
        if falt is None and (MARGINALNUMMER.fullmatch(rad.strip()) or ar_stampelfalt(rad)):
            continue
        varden = [f for f in falt[1:] if f] if falt else []
        if falt and falt[0] and len(varden) == 1 and SIDNUMMER.fullmatch(varden[0]):
            ut.append(f"{falt[0]}    {varden[0]}")
        elif (falt and falt[0] and len(varden) >= 2 and all(KOLUMNRUBRIK.fullmatch(f) for f in varden)
              and any(f.lower() != "not" for f in varden)):
            ut += [falt[0], "| " + " | ".join(falt[1:])]
        else:
            ut.append(rad)
    return ut


def rendera(sidor, kanter=None):
    """{sida: [rader]} där tabellrader har | mellan fälten -> samma sidor i layoutläge. Fälten ställs upp i kolumner
    räknat från höger, med samma kolumnbredder i hela läsningen, så att belopp i samma kolumn får samma högerkant
    också när en rad saknar notfält. Med kanter (högerkanter räknat från höger, se kanter_i_texten) hamnar
    kolumnerna där textsidornas kolumner står, om alla rader får plats så."""
    delade = {nr: [[f.strip() for f in r.split("|")] if "|" in r else None for r in rader]
              for nr, rader in sidor.items()}
    etikett, bredd = 0, {}
    for rader in delade.values():
        for f in rader:
            if f is None:
                continue
            etikett = max(etikett, len(f[0]))
            for j, falt in enumerate(reversed(f[1:]), start=1):
                bredd[j] = max(bredd.get(j, 0), len(falt))
    antal = max(bredd, default=0)
    egna = {}  # högerkant (index efter sista tecknet) per kolumn räknat från höger, i läsningens egen uppställning
    kant = etikett + sum(MELLANRUM + bredd[j] for j in range(1, antal + 1))
    for j in range(1, antal + 1):
        egna[j] = kant
        kant -= bredd[j] + MELLANRUM
    hoger = egna
    if kanter:  # samma högerkanter som pdf:ens textsidor, om alla rader får plats så
        prov = dict(egna)
        for j in range(1, antal + 1):
            prov[j] = kanter[j - 1] if j <= len(kanter) else prov[j - 1] - bredd[j - 1] - MELLANRUM
        if all(_rad(f, prov) is not None for rader in delade.values() for f in rader if f is not None):
            hoger = prov
    ut = {}
    for nr, rader in sidor.items():
        ut[nr] = [ra.rstrip() if f is None else (_rad(f, hoger) or _rad(f, egna)) for ra, f in zip(rader, delade[nr])]
    return ut


def _rad(falt, hoger):
    """En rad med fälten högerställda mot kanterna (kolumn j från höger slutar vid hoger[j]), eller None när den inte
    får plats med minst två mellanslag mellan fälten."""
    rad, rest = falt[0], falt[1:]
    for j in range(len(rest), 0, -1):
        f = rest[-j]
        if not f:
            continue
        start = hoger[j] - len(f)
        if start < len(rad) + 2:
            return None
        rad = rad.ljust(start) + f
    return rad.rstrip()


def kanter_i_texten(inlast, skannade):
    """Högerkanterna för de vanligaste beloppskolumnerna på pdf:ens textsidor, räknat från höger, eller None. Då
    hamnar en avläst sidas belopp i samma kolumner som textsidornas, när en tabell fortsätter från en skannad sida
    till en textsida."""
    from collections import Counter

    from .konvertering.rader import tolka_rad

    par, tripplar = Counter(), Counter()
    for nr, rader in inlast.sidor:
        if nr in skannade:
            continue
        for i, ra in enumerate(rader, start=1):
            k = [f.slut for f in tolka_rad(nr, i, ra).falt[1:] if f.typ in ("belopp", "not")]
            if len(k) >= 2:
                par[tuple(k[-2:])] += 1
            if len(k) >= 3:
                tripplar[tuple(k[-3:])] += 1
    if not par:
        return None
    (e2, e1), _ = par.most_common(1)[0]
    tre = [t for t, _ in tripplar.most_common() if t[1:] == (e2, e1)]
    return [e1, e2] + ([tre[0][0]] if tre else [])


def _med_lasning(inlast, mapp, upp, lasning, ej_lasta=()):
    inl = inlamnade(upp, mapp)  # bara inlämnade, låsta läsningar; sidor efter underskrifterna behöver ingen läsning
    lasta = {s["sida"]: normalisera(inl[(s["sida"], lasning)]) for s in upp["sidor"] if (s["sida"], lasning) in inl}
    lasta = rendera(lasta, kanter_i_texten(inlast, set(lasta) | {s["sida"] for s in upp["fel"]}))
    sidor = [(nr, lasta.get(nr, rader)) for nr, rader in inlast.sidor]
    olasta = sorted({s["sida"] for s in upp["fel"]} | set(ej_lasta))  # ej lästa: efter underskrifterna, kapas
    sidor, lag, huvuden = _rensa_avlasta(sidor, set(lasta))
    return replace(inlast, sidor=sidor, skannade_sidor=olasta, avbrott=inlast.avbrott, lagningar=list(inlast.lagningar) + lag,
                   sidhuvuden=list(inlast.sidhuvuden) + [h for h in huvuden if h not in inlast.sidhuvuden])


def _rensa_avlasta(sidor, avlasta):
    """Sidnummer och upprepade sidhuvuden och sidfötter bort på de avlästa sidorna (issue #61). Avläsningen skriver
    dem som vanliga rader (se INSTRUKTION) och sidorna kom efter inläsningens rensning, så de rensas här. Bara de
    avlästa sidorna rensas: textsidorna är redan rensade och rensas inte en gång till."""
    from .inlasning import rensning

    ren = [(nr, rader) for nr, rader in sidor if nr in avlasta]
    ren, l1 = rensning.utan_sidnummer(ren)
    ren, l2, huvuden = rensning.utan_sidhuvud_och_texter(ren)
    ren = dict(ren)
    return [(nr, ren.get(nr, rader)) for nr, rader in sidor], [f"Skannade sidor: {x}" for x in l1 + l2], huvuden


# --- jämförelsen ---------------------------------------------------------------------------------------------

class _Jamforelse:
    def __init__(self, lasta):
        self.lasta = set(lasta)
        self.varningar = []

    def osaker(self, rad, c, skal, a=None, b=None):
        if rad["sida"] not in self.lasta:
            return
        c.update(varde=None, osaker=True, orsak=skal, avlast=True, avlasning={"A": a, "B": b})

    def rad_osaker(self, rad, skal):
        for c in rad.get("celler", []):
            self.osaker(rad, c, skal, c["text"])

    def tabell_osaker(self, tabell, skal):
        for r in tabell["rader"]:
            self.rad_osaker(r, skal)

    def celler(self, ra, rb):
        if ra["typ"] != rb["typ"] or ra.get("summaord") != rb.get("summaord"):
            self.rad_osaker(ra, "de två avläsningarna läste raden olika")
            return
        if ra.get("not") != rb.get("not") and ra["sida"] in self.lasta:
            self.varningar.append({"sida": ra["sida"], "text": f"Notnumret på raden {ra['text']!r} lästes olika "
                                   f"({ra.get('not') or 'inget'} och {rb.get('not') or 'inget'}); raden kopplas inte till någon not."})
            ra["not"] = None
        ca = {c["kolumn"]: c for c in ra.get("celler", [])}
        cb = {c["kolumn"]: c for c in rb.get("celler", [])}
        for k in sorted(set(ca) | set(cb)):
            a, b = ca.get(k), cb.get(k)
            if a is None:
                a = {"kolumn": k, "text": b["text"], "varde": None, "osaker": True}
                ra.setdefault("celler", []).append(a)
                ra["celler"].sort(key=lambda c: c["kolumn"])
            if ra["sida"] not in self.lasta:
                continue
            ta, tb = (a["text"] if k in ca else None), (b["text"] if b else None)
            if b and k in ca and not a["osaker"] and not b["osaker"] and a["varde"] == b["varde"]:
                a["avlast"] = True
            else:
                if b is None or k not in ca:
                    skal = "beloppet finns bara i den ena av de två avläsningarna"
                elif a["osaker"] or b["osaker"]:
                    skal = "beloppet kunde inte läsas säkert på den skannade sidan"
                else:
                    skal = "de två avläsningarna av den skannade sidan gav olika belopp"
                self.osaker(ra, a, f"{skal} (läsning A: {ta or 'inget'}, läsning B: {tb or 'inget'})", ta, tb)

    def tabell(self, ta, tb):
        if (len(ta["kolumner"]) != len(tb["kolumner"]) or ta["enhet"] != tb["enhet"]
                or ta.get("enhet_kalla") != tb.get("enhet_kalla")):
            self.tabell_osaker(ta, "de två avläsningarna gav tabellen olika kolumner eller enhet")
            return
        ka = [(r["typ"], normalisera_namn(r["text"])) for r in ta["rader"]]
        kb = [(r["typ"], normalisera_namn(r["text"])) for r in tb["rader"]]
        rad_bara_i_b = False
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ka, kb, autojunk=False).get_opcodes():
            if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
                for ra, rb in zip(ta["rader"][i1:i2], tb["rader"][j1:j2]):
                    self.celler(ra, rb)
                continue
            for ra in ta["rader"][i1:i2]:
                self.rad_osaker(ra, "raden finns bara i den ena av de två avläsningarna")
            if j2 > j1:
                rad_bara_i_b = True
                for rb in tb["rader"][j1:j2]:
                    if rb["sida"] in self.lasta:
                        self.varningar.append({"sida": rb["sida"], "text": f"Raden {rb['text']!r} finns bara i den ena "
                                               "avläsningen; summorna i tabellen kontrolleras inte."})
        if rad_bara_i_b:
            for r in ta["rader"]:
                if r.get("summaord"):
                    self.rad_osaker(r, "en rad i tabellen finns bara i den ena av de två avläsningarna")


def jamfor(dok_a, dok_b, lasta_sidor):
    """Dokumentet ur läsning A, där varje belopp på de avlästa sidorna som läsning B inte bekräftar är osäkert."""
    dok = deepcopy(dok_a)
    j = _Jamforelse(lasta_sidor)
    for falt in ("bolag", "orgnr", "rakenskapsar", "enhet"):
        if dok_a.get(falt) != dok_b.get(falt):
            j.varningar.append({"sida": None, "text": f"De två avläsningarna gav olika {falt} "
                                f"({dok_a.get(falt)} och {dok_b.get(falt)})."})
    aa, ab = dok["avsnitt"], dok_b["avsnitt"]
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [a["typ"] for a in aa], [a["typ"] for a in ab],
                                                      autojunk=False).get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for a, b in zip(aa[i1:i2], ab[j1:j2]):
                nyckel = lambda t: (normalisera_namn(t["rubrik"] or ""), t["not"])
                ta, tb = a["tabeller"], b["tabeller"]
                for op2, k1, k2, m1, m2 in difflib.SequenceMatcher(None, [nyckel(t) for t in ta], [nyckel(t) for t in tb],
                                                                   autojunk=False).get_opcodes():
                    if op2 == "equal" or (op2 == "replace" and k2 - k1 == m2 - m1):
                        for x, y in zip(ta[k1:k2], tb[m1:m2]):
                            j.tabell(x, y)
                    else:
                        for x in ta[k1:k2]:
                            j.tabell_osaker(x, "tabellen finns bara i den ena av de två avläsningarna")
            continue
        for a in aa[i1:i2]:
            for t in a["tabeller"]:
                j.tabell_osaker(t, "delen finns bara i den ena av de två avläsningarna")
    # Varje belopp på en avläst sida är antingen bekräftat av båda läsningarna eller osäkert.
    belopp = lika = 0
    for a in dok["avsnitt"]:
        for t in a["tabeller"]:
            for r in t["rader"]:
                for c in r.get("celler", []):
                    if r["sida"] not in j.lasta or (c["varde"] is None and not c["osaker"]):
                        continue
                    if not c.get("avlast"):
                        j.osaker(r, c, "beloppet kunde inte jämföras mellan de två avläsningarna", c["text"])
                    belopp += 1
                    lika += not c["osaker"]
    dok["varningar"] = dok_a["varningar"] + j.varningar
    sidor = sorted(j.lasta)
    dok["avlasning"] = {"sidor": sidor, "belopp": belopp, "lika": lika, "osakra": belopp - lika}
    dok["lagningar"] = list(dok.get("lagningar", [])) + [
        f"Skannade sidor {', '.join(map(str, sidor))} lästes av två gånger: {belopp} belopp, {lika} lästes lika och "
        f"används, {belopp - lika} lästes olika eller osäkert och kontrolleras inte."]
    dok["skannade_sidor"] = dok_a.get("skannade_sidor", [])
    return dok


def konvertera_med_avlasning(inlast, mapp):
    """dokument/1 för en pdf med skannade sidor, när båda läsningarna finns i mapp (se forbered och saknade)."""
    upp = json.loads((Path(mapp) / "uppdrag.json").read_text(encoding="utf-8"))
    avbrott = avbrott_for(inlast, upp, mapp)
    klara = _klara(upp, mapp)
    gran = avbrott["forsta_avskuren"] if avbrott else None
    # Sidor utan läsning, och sidor efter underskrifterna också när en läsning av dem råkar finnas, läses inte.
    ej_lasta = [s["sida"] for s in upp["sidor"] if s["sida"] not in klara or (gran is not None and s["sida"] >= gran)]
    if avbrott:
        upp = {**upp, "sidor": [s for s in upp["sidor"] if gran is None or s["sida"] < gran],
               "fel": [f for f in upp["fel"] if gran is None or f["sida"] < gran],
               "lag_upplosning": [n for n in upp["lag_upplosning"] if gran is None or n < gran]}
    dok_a = konvertera(_med_lasning(inlast, mapp, upp, "A", ej_lasta))
    dok_b = konvertera(_med_lasning(inlast, mapp, upp, "B", ej_lasta))
    dok = jamfor(dok_a, dok_b, [s["sida"] for s in upp["sidor"]])
    lasta = inlamnade(upp, mapp)
    identiska = [s["sida"] for s in upp["sidor"] if s["sida"] in _logg(mapp)["identiska"]]
    for nr in identiska:
        dok["varningar"].append({"sida": nr, "text": identisk_text(nr, antal_belopp(lasta[(nr, "B")]))})
    dok["avlasning"]["identiska"] = identiska
    for f in upp["fel"]:
        dok["varningar"].append({"sida": f["sida"], "text": f"Sidbilden kunde inte tas ut: {f['orsak']}."})
    if upp["lag_upplosning"]:
        dok["varningar"].append({"sida": upp["lag_upplosning"][0], "text": "Sidorna "
                                 f"{', '.join(map(str, upp['lag_upplosning']))} är skannade i låg upplösning; "
                                 "fler belopp kan bli osäkra."})
    return dok
