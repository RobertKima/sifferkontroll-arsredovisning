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

Formatet för en läsning (INSTRUKTION) är vanlig text med | mellan fälten i tabellrader. Koden ställer upp fälten i
kolumner, högerställda räknat från höger, så att avläsaren aldrig behöver räkna mellanslag. En fil utan | läses som
layouttext.
"""
import difflib
import hashlib
import json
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

INSTRUKTION = """Skriv av sidan exakt som den står tryckt, en tryckt rad per rad i filen. Räkna aldrig, rätta aldrig
och fyll aldrig i något som inte syns på sidan.

- Rubriker och löptext: skriv raden som den står.
- Tabellrader: etikett | not | belopp | belopp, med | mellan fälten. Notfältet kan utelämnas när tabellen inte har
  notkolumn. Varje rad i en tabell har lika många beloppsfält som tabellen har beloppskolumner; en tom cell blir ett
  tomt fält, till exempel "Övriga fordringar | 12 000 |".
- Kolumnrubriker: tomt först och sedan rubrikerna i beloppens ordning, till exempel "| Not | 2026-12-31 | 2025-12-31".
  En rubrik på två rader blir två rader.
- Belopp som de står: tusental med mellanslag, minus som det står (-, − eller parentes), decimaltal med komma. Ett
  tankstreck för noll skrivs som tankstreck.
- Ett belopp, notnummer eller tecken du inte kan läsa säkert skrivs [?]. Gissa aldrig.
- Sidhuvud och sidfot (bolagsnamn, sidnummer) skrivs som vanliga rader.
"""


def mapp_for(fil, bas=None):
    """Mappen för en fils avläsning: <bas>/<namn>_avlasning, där bas som standard är filens egen mapp."""
    fil = Path(fil)
    return Path(bas or fil.resolve().parent) / f"{fil.stem}_avlasning"


def _sha1(fil):
    return hashlib.sha1(Path(fil).read_bytes()).hexdigest()


def _lasningsfil(nr, lasning):
    return f"sida{nr:02d}_{lasning}.txt"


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
            return upp
    for gammal in list(mapp.glob("sida*.png")) + list(mapp.glob("sida*_[AB].txt")):
        gammal.unlink()
    bilder = sidbilder.ta_ut(inlast.kalla, inlast.skannade_sidor, mapp)
    sidor = [{**s, **{x: _lasningsfil(s["sida"], x) for x in LASNINGAR}} for s in bilder["sidor"]]
    upp = {"schema": SCHEMA, "kalla": str(inlast.kalla), "sha1": sha, "instruktion": INSTRUKTION, "sidor": sidor,
           "fel": bilder["fel"], "lag_upplosning": bilder["lag_upplosning"]}
    upp_fil.write_text(json.dumps(upp, ensure_ascii=False, indent=1), encoding="utf-8")
    return upp


def _klara(upp, mapp):
    """{sida: [rader i läsning A]} för sidor där båda läsningarna finns."""
    ut = {}
    for s in upp["sidor"]:
        p = {x: Path(mapp) / s[x] for x in LASNINGAR}
        if all(f.is_file() and f.read_text(encoding="utf-8").strip() for f in p.values()):
            ut[s["sida"]] = p["A"].read_text(encoding="utf-8").splitlines()
    return ut


def avbrott_for(inlast, upp, mapp):
    """Avbrottet efter underskrifterna (se konvertering/underskrifter.py) när det går att se: textsidorna och de
    skannade sidor där båda läsningarna finns prövas tillsammans. Skannade sidor utan läsning är okända. None när
    underskrifterna inte hittats än."""
    klara = rendera(_klara(upp, mapp), kanter_i_texten(inlast, {s["sida"] for s in upp["sidor"]}))
    sidor = [(nr, klara.get(nr, rader)) for nr, rader in inlast.sidor]
    okanda = [s for s in inlast.skannade_sidor if s not in klara]
    return avbryt(replace(inlast, sidor=sidor, skannade_sidor=okanda, avbrott=None)).avbrott


def saknade(upp, mapp, inlast=None):
    """[(sida, läsning, sökväg)] för läsningar som inte är gjorda (filen saknas eller är tom). Med inlast räknas bara
    sidorna före avbrottet efter underskrifterna, när det går att se: sidor efter underskrifterna läses inte."""
    gran = None
    if inlast is not None:
        a = avbrott_for(inlast, upp, mapp)
        gran = a["forsta_avskuren"] if a else None
    ut = []
    for s in upp["sidor"]:
        if gran is not None and s["sida"] >= gran:
            continue
        for x in LASNINGAR:
            p = Path(mapp) / s[x]
            if not p.is_file() or not p.read_text(encoding="utf-8").strip():
                ut.append((s["sida"], x, p))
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
    lasta = {s["sida"]: (Path(mapp) / s[lasning]).read_text(encoding="utf-8").splitlines() for s in upp["sidor"]
             if (Path(mapp) / s[lasning]).is_file()}  # sidor efter underskrifterna behöver ingen läsning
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
    for f in upp["fel"]:
        dok["varningar"].append({"sida": f["sida"], "text": f"Sidbilden kunde inte tas ut: {f['orsak']}."})
    if upp["lag_upplosning"]:
        dok["varningar"].append({"sida": upp["lag_upplosning"][0], "text": "Sidorna "
                                 f"{', '.join(map(str, upp['lag_upplosning']))} är skannade i låg upplösning; "
                                 "fler belopp kan bli osäkra."})
    return dok
