# Namnmatchningen från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/jamforelse.py
# (namnnyckel, samma_namn, synonymer; portade till sifferkontroll/namn.py) och idén i jamfor_sektion, jamfor_noter och
# flerar_fg. Ändrat: ingen parning på likhetsgrad eller på belopp. Rader paras bara på samma namn (i ordning, och med
# rubriken ovanför när namnet förekommer olika många gånger); en rad som inte kan paras säkert kontrolleras inte.
"""S8: jämförelsekolumnen mot fjolårets årsredovisning.

Årets jämförelsetal ska vara fjolårets belopp. Kontrollen körs bara när fjolårets årsredovisning anges
(`--fjolar`). Den gäller

- resultat- och balansräkningen: jämförelsekolumnen mot fjolårets årskolumn;
- noterna: noterna paras på rubrik (numret kan ändras mellan åren), raderna på namn;
- flerårsöversikten: varje år som är äldre än räkenskapsåret och som också står i fjolårets översikt, mot samma år och
  rad där (issue #62, se _flerar). Ett år som bara står i den ena översikten jämförs inte och får ingen anmärkning;
- eget kapital: årets ingång mot fjolårets utgång, kolumn för kolumn.

Står fjolårets årsredovisning i en annan enhet än årets räknas jämförelsetalen om (se _enheterna, issue #50).

Rader paras på namn, aldrig på belopp. Ett namn som förekommer lika många gånger båda åren paras i ordning; annars
med rubriken ovanför. En rad med jämförelsetal som inte finns i fjolårets årsredovisning kan inte kontrolleras (med
skäl); är beloppet 0 stämmer det, men bara när fjolårets del (noten, räkningen) inte har någon rad med belopp som
inte kunde paras: då kan 0 vara just det beloppet under ett nytt namn. En not som är ny i år stämmer aldrig, inte heller
med 0 (issue #89): noten kan vara en ny upplysning om belopp som fanns i fjol (en del av en post i räkningarna), och
inget belopp i fjolåret har prövats. Undantag i noterna (issue #84): ett jämförelsetal som inte är 0 på en ny rad avviker när fjolåret är läst som text,
noten finns där och alla andra rader i noten paras; har en av fjolårets oparade rader samma belopp räknas den som
samma rad under ett nytt namn. En not som är ny i år avviker inte: jämförelsetalen i en ny not kan vara hämtade ur
fjolårets räkningar (till exempel "Skulder som avser flera poster"), och de kan inte kontrolleras.
En notrad som bara är en del av posten ("varav", "som avser", koncernföretag) blir aldrig grön av 0 (issue #7). En rad
eller not i fjolårets årsredovisning som saknas i år redovisas också.

Undantag som bara minskar bruset, aldrig täckningen:
- En summarad (Summa, Totalt eller ett belopp utan text under andra rader) som bara finns ena året redovisas inte:
  programmen skriver summarader olika, och raderna den summerar jämförs var för sig. Står den i år direkt under notens
  enda rad, är lika med raden och saknas i fjolårets not, jämförs den med fjolårets rad (issue #90, _envardes).
- En not som inte finns i fjolårets årsredovisning ger en enda rad i listan, inte en per belopp. Beloppen i
  jämförelsekolumnen är ändå inte kontrollerade mot fjolåret och blir gråa.
- Redovisningsprinciperna jämförs inte: siffrorna där är avskrivningstider och liknande (år, procent), inte
  belopp. Noten räknas som samma not även när rubriken skiljer ("Redovisningsprinciper" / "Redovisnings- och
  värderingsprinciper"), så att den inte heller redovisas som saknad.
"""
import re
from datetime import date, timedelta

from ..belopp import formatera, normalisera_namn
from ..namn import namnnyckel, samma_namn
from .eget_kapital import INGANG, UTGANG, balansar
from .enheter import obestamd, tabellernas_enheter, varifran
from .gemensamt import (annan_enhet_an_tabellen, ar_belopp, belopp_per_rad, cell, dokumentets_ar, faktor,
                        hopklistrad, hopklistrad_rubrik, jamfor, kolumn_for_ar, kolumnens_ar, kolumnernas_ar, omraknat,
                        post,
                        radens_belopp_ar_kronor, ref, rubrikens_antal_ar, rubrikens_ar, tolerans_avrundning)
from .noter import _ar_del
from .summor import notens_tabeller

DELAR = {"resultatrakning": "resultaträkning", "balansrakning": "balansräkning"}


def _etikett(r):
    """Radens text, eller vad raden är när den saknar text (en summa utan etikett)."""
    return r["text"] or ("summarad utan text" if r.get("summaord") else "rad utan text")


def _ensam_summarad(t, r):
    """Summarad (Summa, Totalt, eller belopp utan text) med andra beloppsrader ovanför i samma tabell."""
    if not (r.get("summaord") == "stark" or (not r["text"].strip() and r.get("summaord"))):
        return False
    rader = [x for x in t["rader"] if x["typ"] == "belopp"]
    return any(x is not r for x in rader[:rader.index(r)]) if r in rader else False


def _envardes(ar_rader, i):
    """Index för årets rad som summaraden ar_rader[i] upprepar, eller None (issue #90). Summaraden ska sakna text eller
    heta "Summa ...", och stå direkt under tabellens enda beloppsrad: en envärdesnot med en rad och en summarad
    utan text under. En rad med eget namn under raden, eller en rubrik emellan, gör den inte till en sådan summa."""
    a, t, r, _ = ar_rader[i]
    if not _ensam_summarad(t, r):
        return None
    pos = next(n for n, x in enumerate(t["rader"]) if x is r)
    if r.get("summaord") != "stark" and _noten_rader(a, t)[-1] is not r:
        return None  # en rad utan text med belopp efter sig i noten är en post, inte en summa (som i S5)
    if pos == 0 or [x for x in t["rader"][:pos] if x["typ"] == "belopp"] != [t["rader"][pos - 1]]:
        return None
    return next((j for j, x in enumerate(ar_rader) if x[2] is t["rader"][pos - 1]), None)


def _noten_rader(a, t):
    """Beloppsrader med belopp i hela noten som tabellen t ingår i, också i de andra tabellerna i noten (en ny
    kolumnrubrik mitt i noten eller en upprepad notrubrik efter en sidbrytning)."""
    return [x for u in notens_tabeller(a["tabeller"], t) for x in u["rader"] if x["typ"] == "belopp"
            and any(c["varde"] is not None or c["osaker"] for c in x.get("celler", []))]


def _enda_beloppsrad(fa, ft, fr):
    """True när fjolårets rad fr är den enda beloppsraden i hela fjolårets not: då har noten ingen summarad, vare sig
    under raden, längre ner eller i en senare tabell."""
    return _noten_rader(fa, ft) == [fr]


ENVARDES = ("fjolårets not har ingen summarad; summaraden är lika med raden ovanför och jämförs med den raden i "
            "fjolårets not")


def _fjolref(a, t, r, ki):
    return dict(ref(a, t, r, ki), dokument="fjolar")


def _overgripande(text, orsak, **mer):
    """Ett resultat som inte gäller en cell i årets årsredovisning."""
    return {"kontroll": "S8", "avsnitt": None, "avsnittstyp": mer.pop("avsnittstyp", None), "tabell": None,
            "rad": None, "sida": mer.pop("sida", None), "text": text, "kolumn": None, "kolumnnamn": None,
            "angivet": None, "status": "kan_ej_kontrolleras", "orsak": orsak, **mer}


# ---------- parning ----------

def _rader(dokument, typ, tabeller=None):
    """[(avsnitt, tabell, rad, rubrik)] för beloppsraderna, med närmast föregående rubrikrad som sammanhang."""
    ut, rubrik = [], ""
    par = tabeller if tabeller is not None else [(a, t) for a in dokument["avsnitt"] if a["typ"] == typ
                                                  for t in a["tabeller"]]
    for a, t in par:
        for r in t["rader"]:
            if r["typ"] == "rubrik" or not any(c["varde"] is not None or c["osaker"] for c in r.get("celler", [])):
                rubrik = namnnyckel(r["text"])  # också "Kortfristiga skulder  6": notnummer men inga belopp
            else:
                ut.append((a, t, r, rubrik))
    return ut


def para(ar_rader, fg_rader, nyckel=namnnyckel):
    """Indexpar (i, j) mellan årets och fjolårets rader. Bara säkra par. nyckel ger namnet som raderna paras på
    (flerårsöversikten har några egna omskrivningar, se _flerarsnyckel)."""
    def grupper(rader):
        g = {}
        for i, x in enumerate(rader):
            g.setdefault(nyckel(x[2]["text"]), []).append(i)
        return g

    ga, gf = grupper(ar_rader), grupper(fg_rader)
    par = []
    for namn, ia in ga.items():
        jf = gf.get(namn, [])
        if len(ia) == len(jf):
            par.extend(zip(ia, jf))
            continue
        # Olika många: para med rubriken ovanför när den gör paret entydigt.
        for i in ia:
            ctx = ar_rader[i][3]
            kand = [j for j in jf if fg_rader[j][3] == ctx]
            if len(kand) == 1 and sum(1 for x in ia if ar_rader[x][3] == ctx) == 1:
                par.append((i, kand[0]))
    # Felkodade å/ä/ö: en ensam oparad rad med nästan samma namn.
    fria_a = [i for i in range(len(ar_rader)) if i not in {p[0] for p in par}]
    fria_f = [j for j in range(len(fg_rader)) if j not in {p[1] for p in par}]
    for i in fria_a:
        kand = [j for j in fria_f if samma_namn(ar_rader[i][2]["text"], fg_rader[j][2]["text"])]
        if len(kand) == 1 and sum(1 for x in fria_a if samma_namn(ar_rader[x][2]["text"],
                                                                     fg_rader[kand[0]][2]["text"])) == 1:
            par.append((i, kand[0]))
            fria_f.remove(kand[0])
    return sorted(par)


def _kostnader_med_minus(dokument):
    """True när resultaträkningens kostnadsposter har minustecken, False när de saknar det, None om okänt."""
    rader = _rader(dokument, "resultatrakning")
    poster = [c["varde"] for _, _, r, _ in rader if not r.get("summaord") for c in r.get("celler", [])
              if c["varde"] is not None]
    if not poster:
        return None
    return any(v < 0 for v in poster)


# ---------- jämförelse av två rader ----------

# Enheten (issue #50). Står fjolårets årsredovisning i en annan enhet än årets räknas jämförelsetalen om till den
# grövre enheten och en enhet godtas (gemensamt.jamfor), och kommentaren säger vad som räknades om. En tabell som inte
# anger sin enhet (eget kapital-tabellen, en not eller flerårsöversikten i kronor i en årsredovisning i tusental) har
# fått dokumentets enhet i konverteringen; dess enhet tas då från S3, S4 eller S6 (gemensamt.Enhet), i båda årens
# årsredovisningar. Går den inte att fastställa jämförs tabellerna ändå när båda har ärvt samma enhet, eftersom
# enheten då inte påverkar jämförelsen; annars kan raden inte kontrolleras, med skälet.

def _enheterna(t, ft, enh):
    """(årets tabell, fjolårets tabell, anmärkning, orsak) med enheterna som S8 jämför i. orsak när en enhet inte går
    att fastställa och jämförelsen inte kan göras; tabellerna är då None."""
    sidor = []
    for tab, best, vems in ((t, enh[0].get(t["id"]), "årets"), (ft, enh[1].get(ft["id"]), "fjolårets")):
        arvd = tab.get("enhet") or "kr"
        if best is None or best.vid_tabellen:
            sidor.append((arvd, arvd, False, best, vems))
        else:
            sidor.append((best.enhet, arvd, True, best, vems))
    (ea, arvd_a, bestamd_a, _, _), (ef, arvd_f, bestamd_f, _, _) = sidor
    if ea is None or ef is None:
        if bestamd_a and bestamd_f and arvd_a == arvd_f:
            return t, ft, None, None  # samma ärvda enhet båda åren: enheten påverkar inte jämförelsen
        _, _, _, best, vems = sidor[0] if ea is None else sidor[1]
        return None, None, None, (f"enheten i {vems} {obestamd(best.namn)} går inte att fastställa: {varifran(best)}; "
                                  f"den kan därför inte jämföras med {'fjolårets' if vems == 'årets' else 'årets'}")
    anm = [f"{vems} {obestamd(best.namn)} anger ingen enhet; den är i {e} ({varifran(best)})"
           for e, arvd, bestamd, best, vems in sidor if bestamd and e != arvd]
    return dict(t, enhet=ea), dict(ft, enhet=ef), "; ".join(anm) or None, None


def _jamfor_rad(x, k_a, y, k_f, tecken_fritt, vad, enh, beskrivning=None):
    a, t, r, _ = x
    fa, ft, fr, _ = y
    c_a, c_f = cell(r, k_a), cell(fr, k_f)
    p = post("S8", a, t, r, k_a, text=f"{_etikett(r)}: {beskrivning or 'jämförelsetal mot fjolårets ' + vad}",
             fjolar=_fjolref(fa, ft, fr, k_f), jamfort_med=f"fjolårets {vad}")
    if c_a[0] == "osaker" or c_f[0] == "osaker":
        return dict(p, status="kan_ej_kontrolleras", orsak="ett av beloppen kunde inte läsas säkert")
    va = c_a[1] if c_a[0] == "varde" else 0
    vf = c_f[1] if c_f[0] == "varde" else 0
    p["angivet"] = va
    belopp = ar_belopp(r["text"], va, vf, oversikt=a["typ"] == "flerarsoversikt") and radens_belopp_ar_kronor(r) and radens_belopp_ar_kronor(fr)
    anm = None
    if belopp:
        t, ft, anm, orsak = _enheterna(t, ft, enh)
        if orsak:
            return dict(p, status="kan_ej_kontrolleras", orsak=orsak)
    orsak = annan_enhet_an_tabellen(t, r) or annan_enhet_an_tabellen(ft, fr)
    if orsak:
        return dict(p, status="kan_ej_kontrolleras", orsak=orsak)
    tol = None if belopp else tolerans_avrundning(r, k_a, fr, k_f)
    p.update(jamfor(va, t.get("enhet"), vf, ft.get("enhet"), tecken_fritt=tecken_fritt, belopp=belopp, tolerans=tol))
    if p.get("enhetsbyte") and vf:
        # Omräkningen skrivs från den grövre enheten till den finare: "5 197 tkr = 5 197 000 kr".
        ea, ef = t.get("enhet") or "kr", ft.get("enhet") or "kr"
        om = omraknat(abs(vf), ef, ea) if faktor(ef) > faktor(ea) else omraknat(abs(va), ea, ef)
        anm = "; ".join(x for x in (om, anm) if x)
    if anm:
        p["anmarkning"] = f"{p['anmarkning']}; {anm}" if p.get("anmarkning") else anm
    return p


def _oparade_fg(fg_rader, parade_f, kol_f):
    """[(fjolårets rad, kolumn, belopp)] för fjolårets rader med belopp som ingen av årets rader parades med.
    Summarader som bara finns i fjol räknas inte: raderna de summerar jämförs var för sig."""
    ut = []
    for j, y in enumerate(fg_rader):
        if j in parade_f:
            continue
        fa, ft, fr, _ = y
        k_f = None if _hopklistrad(fa, ft) else kol_f(ft)
        c = cell(fr, k_f) if k_f is not None else ("tom",)
        if c[0] != "varde" or c[1] == 0 or _ensam_summarad(ft, fr):
            continue
        ut.append((y, k_f, c[1]))
    return ut


# En notrad som bara är en del av posten ("varav", "som avser", koncernföretag) går inte att stämma av. Den blir
# därför inte grön av att den är 0 och saknas i fjol (issue #7).
DEL_UTAN_FJOL = ("raden är en del av posten och finns inte i {var}; "
                 "0 i jämförelsekolumnen kan inte stämmas av mot fjolåret")


_KOLUMNRAD_ORD = re.compile(r"(?i)belopp|tusental|kronor|t?kr|mkr|t?sek|msek|not|\bi\b|(?:19|20)\d\d(?:-\d\d-\d\d)?"
                            r"|[\d()\s:–—/.,-]")


def _hopklistrad(a, t):
    """Kolumnrubriken med flera år i ett fält för tabellen t i avsnittet a, annars None (issue #77). Det är en
    kolumnrubrik (hopklistrad_rubrik), eller, när ingen kolumn har ett år, närmaste rubrikrad ovanför tabellen i
    avsnittets text: blev rubrikraden ingen kolumnrubrik ("Belopp i tkr Not2025-12-31 2024-12-31"), fick tabellen
    en kolumn utan namn som annars lästes efter läge. I båda fallen bara när raderna typiskt har färre belopp än
    rubriken har år (belopp_per_rad); har de ett belopp per år skiljdes kolumnerna åt, och läget avgör som förut."""
    namn = hopklistrad_rubrik(t)
    if namn or any(kolumnens_ar(k["namn"]) for k in t["kolumner"]):
        return namn
    forsta = {}
    for r in t["rader"]:
        forsta[r["sida"]] = min(r["radnr"], forsta.get(r["sida"], r["radnr"]))
    for sida, radnr in forsta.items():
        ovanfor = [x["text"] for x in a.get("text", []) if x["sida"] == sida and x["radnr"] < radnr
                   and rubrikens_ar(x["text"]) and not _KOLUMNRAD_ORD.sub("", x["text"])]
        if ovanfor and hopklistrad(ovanfor[-1]) and rubrikens_antal_ar(ovanfor[-1]) > belopp_per_rad(t):
            return ovanfor[-1]  # raderna har typiskt färre belopp än år: kolumnerna gick inte att skilja åt
    return None


# Issue #77: en kolumnrubrik med flera år i ett fält ("2024-12-312023-12-31") betyder att inläsningen tappade
# avståndet mellan kolumnerna, och beloppen under står ihop på samma sätt. Tabellen jämförs då inte alls.
HOPKLISTRAD = ("kolumnrubriken i {vems} {vad} är flera år i ett fält ({namn!r}): kolumnerna gick inte att skilja åt "
               "när årsredovisningen lästes, så det går inte att se vilket belopp som avser vilket år")


# Issue #84: ett jämförelsetal som inte är 0 på en notrad som inte finns i fjolårets not avviker, men bara när noten
# säkert är samma not och allt annat i den gick att para. Annars är det troligare att paringen missade än att raden är
# ny, och raden kan inte kontrolleras som förut. Har en av fjolårets oparade rader samma belopp räknas den som samma
# rad under ett nytt namn (_namnbyten).

def _namnbyten(ar_rader, par, oparade, kol_a, tecken_fritt, vad, enh):
    """{i: n}: årets rad i, som inte parades på namn, har samma jämförelsetal (inte 0) som fjolårets oparade rad
    oparade[n], och ingen annan av årets eller fjolårets oparade rader har det beloppet (issue #84)."""
    traffar = {}
    for i, x in enumerate(ar_rader):
        a, t, r, _ = x
        if i in par or _hopklistrad(a, t) or _ensam_summarad(t, r):
            continue
        k_a = kol_a(t)
        c = cell(r, k_a) if k_a is not None else ("tom",)
        if c[0] != "varde" or c[1] == 0:
            continue
        traffar[i] = [n for n, (y, k_f, _) in enumerate(oparade)
                      if _jamfor_rad(x, k_a, y, k_f, tecken_fritt, vad, enh)["status"] == "stammer"]
    return {i: ns[0] for i, ns in traffar.items()
            if len(ns) == 1 and sum(ns[0] in m for m in traffar.values()) == 1}


def _har_belopp(r):
    return any(c["varde"] is not None or c["osaker"] for c in r.get("celler", []))


def _oparade_ar(ar_rader, upptagna, kol_a):
    """Index för årets rader som inte parades och vars jämförelsetal inte är 0: ett belopp, ett osäkert belopp, eller
    en rad i en tabell där jämförelsekolumnen inte går att hitta. Summarader som bara finns i år räknas inte."""
    ut = []
    for i, (a, t, r, _) in enumerate(ar_rader):
        if i in upptagna or _ensam_summarad(t, r):
            continue
        k_a = None if _hopklistrad(a, t) else kol_a(t)
        c = cell(r, k_a) if k_a is not None else (("osaker",) if _har_belopp(r) else ("tom",))
        if c[0] == "osaker" or (c[0] == "varde" and c[1] != 0):
            ut.append(i)
    return ut


def _oklara_fg(fg_rader, upptagna, kol_f):
    """True när fjolårets del har en rad utan par vars belopp inte går att läsa: osäkert belopp, hopklistrade
    kolumner eller ingen kolumn för året. En sådan rad kan vara årets rad under ett annat namn."""
    for j, (fa, ft, fr, _) in enumerate(fg_rader):
        if j in upptagna:
            continue
        k_f = None if _hopklistrad(fa, ft) else kol_f(ft)
        if (k_f is None and _har_belopp(fr)) or (k_f is not None and cell(fr, k_f)[0] == "osaker"):
            return True
    return False


SAKNAS_I_FJOL_NOT = ("raden finns inte i fjolårets {vad}: noten finns där och dess övriga rader paras med årets, men "
                     "ingen rad motsvarar den här, så jämförelsetalet {belopp} står inte i fjolårets årsredovisning")


def _jamfor_rader(ar_rader, fg_rader, kol_a, kol_f, tecken_fritt, vad, ut, enh, saknas_fg=True, notrubrik=None,
                  nyckel=namnnyckel, beskrivning=None, anmarkning=None, saker=False):
    """Para raderna och jämför. kol_a(tabell) och kol_f(tabell) ger kolumnen för jämförelseåret. notrubrik anges
    för en not: en rad som bara är en del av posten blir då inte grön av att 0 saknas i fjol (issue #7). nyckel ger
    namnet som raderna paras på, beskrivning vad som jämförs ("2023 mot samma år i fjolårets flerårsöversikt") och
    anmarkning läggs till varje jämförelse som gick att göra. saker anges för en not som säkert är samma not båda
    åren och vars fjolår är läst som text: en ny rad med jämförelsetal som inte är 0 avviker då (issue #84)."""
    par = dict(para(ar_rader, fg_rader, nyckel))
    parade_f = set(par.values())
    oparade = _oparade_fg(fg_rader, parade_f, kol_f)
    namnbyte = {}
    if notrubrik is not None:  # namnbyte med samma belopp i en not (issue #84)
        namnbyte = {i: oparade[n] for i, n in _namnbyten(ar_rader, par, oparade, kol_a, tecken_fritt, vad,
                                                          enh).items()}
        bytta = {id(y[2]) for y, _, _ in namnbyte.values()}
        oparade = [o for o in oparade if id(o[0][2]) not in bytta]
    ny_rad = None  # årets enda nya rad med jämförelsetal, när den avviker (issue #84)
    if saker and notrubrik is not None and (par or namnbyte) and not oparade:
        upptagna_f = parade_f | {j for j, y in enumerate(fg_rader) if id(y[2]) in {id(z[2]) for z, _, _ in
                                                                                   namnbyte.values()}}
        nya = _oparade_ar(ar_rader, set(par) | set(namnbyte), kol_a)
        if len(nya) == 1 and not _oklara_fg(fg_rader, upptagna_f, kol_f):
            ny_rad = nya[0]
    for i, x in enumerate(ar_rader):
        a, t, r, _ = x
        hop = _hopklistrad(a, t)
        k_a = None if hop else kol_a(t)
        if k_a is None:
            ki = next((c["kolumn"] for c in r.get("celler", []) if c["varde"] is not None or c["osaker"]), None)
            if hop and ki is not None:  # kolumnerna gick inte att skilja åt: ingen cell är jämförelseåret
                ut.append(dict(post("S8", a, t, r, ki, text=f"{_etikett(r)}: "
                                    f"{beskrivning or 'jämförelsetal mot fjolårets ' + vad}",
                                    jamfort_med=f"fjolårets {vad}"),
                               status="kan_ej_kontrolleras", orsak=HOPKLISTRAD.format(vems="årets", vad=vad, namn=hop)))
            continue
        c = cell(r, k_a)
        if c[0] == "tom":
            continue
        if i in par:
            y = fg_rader[par[i]]
            hop = _hopklistrad(y[0], y[1])
            k_f = None if hop else kol_f(y[1])
            if k_f is None:
                if hop:  # fjolårets kolumner gick inte att skilja åt: jämför inte med en av dem
                    p = post("S8", a, t, r, k_a, text=f"{_etikett(r)}: "
                             f"{beskrivning or 'jämförelsetal mot fjolårets ' + vad}",
                             fjolar=_fjolref(y[0], y[1], y[2], None), jamfort_med=f"fjolårets {vad}")
                    ut.append(dict(p, status="kan_ej_kontrolleras",
                                   orsak=HOPKLISTRAD.format(vems="fjolårets", vad=vad, namn=hop)))
                continue
            p = _jamfor_rad(x, k_a, y, k_f, tecken_fritt, vad, enh, beskrivning)
            if anmarkning and p["status"] != "kan_ej_kontrolleras":
                p["anmarkning"] = f"{p['anmarkning']}; {anmarkning}" if p.get("anmarkning") else anmarkning
            ut.append(p)
            continue
        if i in namnbyte:
            y, k_f, _ = namnbyte[i]
            p = _jamfor_rad(x, k_a, y, k_f, tecken_fritt, vad, enh, beskrivning)
            byte = (f"raden heter {y[2]['text']!r} i fjolårets {vad}; den räknas som samma rad eftersom beloppet är "
                    "detsamma och ingen annan rad utan par har det beloppet")
            p["anmarkning"] = f"{p['anmarkning']}; {byte}" if p.get("anmarkning") else byte
            ut.append(p)
            continue
        j = _envardes(ar_rader, i) if notrubrik is not None else None
        if j is not None and j in par and c[0] == "varde" and cell(ar_rader[j][2], k_a) == c:
            # Summaraden under notens enda rad finns inte i fjol: jämför den med fjolårets rad (issue #90).
            y = fg_rader[par[j]]
            k_f = None if _hopklistrad(y[0], y[1]) else kol_f(y[1])
            if k_f is not None and _enda_beloppsrad(y[0], y[1], y[2]):
                p = _jamfor_rad(x, k_a, y, k_f, tecken_fritt, vad, enh, beskrivning)
                if p["status"] != "kan_ej_kontrolleras":
                    p["anmarkning"] = f"{p['anmarkning']}; {ENVARDES}" if p.get("anmarkning") else ENVARDES
                ut.append(p)
                continue
        if _ensam_summarad(t, r):
            continue  # summaraden finns inte i fjol; raderna den summerar jämförs var för sig
        p = post("S8", a, t, r, k_a, text=f"{_etikett(r)}: {beskrivning or 'jämförelsetal mot fjolårets ' + vad}",
                 jamfort_med=f"fjolårets {vad}")
        if c[0] == "varde" and c[1] == 0 and notrubrik is not None and _ar_del(r["text"], notrubrik):
            ut.append(dict(p, status="kan_ej_kontrolleras", orsak=DEL_UTAN_FJOL.format(var=f"fjolårets {vad}")))
        elif c[0] == "varde" and c[1] == 0 and not oparade:
            ut.append(dict(p, status="stammer", beraknat=0, differens=0,
                           anmarkning="raden finns inte i fjolårets årsredovisning; 0 stämmer med det"))
        elif c[0] == "varde" and c[1] == 0:
            namn = ", ".join(f"{y[2]['text']} ({formatera(v)})" for y, _, v in oparade[:2])
            namn += f" och {len(oparade) - 2} till" if len(oparade) > 2 else ""
            ut.append(dict(p, status="kan_ej_kontrolleras",
                           orsak=f"raden finns inte under samma namn i fjolårets {vad}, och där finns rader med "
                                 f"belopp som inte kunde paras: {namn}; 0 kan vara samma post under ett nytt namn"))
        elif i == ny_rad and c[0] == "varde" and not _ar_del(r["text"], notrubrik):
            ut.append(dict(p, status="avviker", angivet=c[1],
                           orsak=SAKNAS_I_FJOL_NOT.format(vad=vad, belopp=formatera(c[1]))))
        else:
            orsak = f"raden finns inte i fjolårets {vad} (eller kan inte paras säkert)"
            ovriga = [y[2]["text"] for j, y in enumerate(fg_rader) if j not in parade_f and kol_f(y[1]) is not None
                      and cell(y[2], kol_f(y[1]))[0] == "varde"]
            if nyckel is not namnnyckel and ovriga:
                # flerårsöversikten: namnge fjolårets rader som inte kunde paras, så att ett namnbyte syns (issue #62)
                namn = ", ".join(dict.fromkeys(ovriga))
                orsak = (f"raden finns inte under samma namn i fjolårets {vad}; där finns rader som inte kunde paras "
                         f"säkert: {namn}")
            ut.append(dict(p, status="kan_ej_kontrolleras", orsak=orsak))
    if not saknas_fg:
        return
    for (fa, ft, fr, _), k_f, v in oparade:
        ut.append(_overgripande(f"{fr['text']} ({formatera(v)}) i fjolårets {vad}",
                                f"raden finns i fjolårets {vad} men inte i årets jämförelsekolumn",
                                avsnittstyp=fa["typ"], fjolar=_fjolref(fa, ft, fr, k_f)))


# ---------- delarna ----------

def _rakningar(dok, fjol, ar, fg, ut, enh):
    konv_a, konv_f = _kostnader_med_minus(dok), _kostnader_med_minus(fjol)
    for typ, vad in DELAR.items():
        tecken_fritt = typ == "resultatrakning" and konv_a is not None and konv_f is not None and konv_a != konv_f
        _jamfor_rader(_rader(dok, typ), _rader(fjol, typ), lambda t: kolumn_for_ar(t, fg, 1),
                      lambda t: kolumn_for_ar(t, fg, 0), tecken_fritt, vad, ut, enh)


PRINCIPER = "redovisningsprinciper"


def _notrubrik(n):
    nyckel = namnnyckel(re.sub(r"^\s*not\s+\d{1,3}\s*[.:–-]?\s*", "", n or "", flags=re.I))
    return PRINCIPER if "principer" in nyckel else nyckel


def _notnummer(tabeller):
    """Notnumret för varje tabell i ordning. En tabell utan notnummer efter en nottabell hör till samma not: en ny
    kolumnrubrik mitt i noten startar en ny tabell (summor.notens_tabeller). Pilotfynd 2026-12-18: en not med först en
    specifikation per dotterföretag och sedan en rörelsetabell med egen datumrubrik lästes som om rörelsetabellen inte
    fanns, och varje rad i årets not blev "finns inte i fjolårets not"."""
    ut, nr = [], None
    for t in tabeller:
        if t.get("not"):
            nr = str(t["not"])
        ut.append(nr)
    return ut


def _noter(dok):
    """{titelnyckel: (nr, rubrik, [(avsnitt, tabell)])}; titlar som förekommer flera gånger tas inte med."""
    ut, dubbla = {}, set()
    for a in dok["avsnitt"]:
        if a["typ"] != "noter":
            continue
        rubriker = {str(n["nr"]): n["rubrik"] for n in a.get("noter", [])}
        for t in a["tabeller"]:
            if t.get("not"):
                rubriker.setdefault(str(t["not"]), t["rubrik"])
        nummer = _notnummer(a["tabeller"])
        for nr, rubrik in rubriker.items():
            nyckel = _notrubrik(rubrik)
            if nyckel in ut and ut[nyckel][0] != nr:
                dubbla.add(nyckel)
            tabeller = [(a, t) for t, n in zip(a["tabeller"], nummer) if n == nr]
            ut.setdefault(nyckel, (nr, rubrik, []))[2].extend(tabeller)
    return {k: v for k, v in ut.items() if k not in dubbla}


def _last_som_text(d):
    """True när hela årsredovisningen är läst ur textlagret: inga skannade sidor, varken olästa eller avlästa."""
    return not d.get("skannade_sidor") and not d.get("avlasning")


def _har_ar(t):
    return any(kolumnernas_ar(t).values())


def _fortsattning(tabeller, i):
    """True för en tabell utan några kolumnrubriker som kommer efter en tabell med årsrubriker och har lika många
    kolumner: en not som fortsätter efter en sidbrytning. Den läses efter läge. En specifikation per dotterföretag
    har ofta också oläsliga rubriker men står före årstabellen eller har andra kolumner."""
    t = tabeller[i][1]
    return (not _har_ar(t) and not any(k["namn"] for k in t["kolumner"])
            and any(_har_ar(u) and len(u["kolumner"]) == len(t["kolumner"]) for _, u in tabeller[:i]))


def _notens_kolumn(tabeller, ar, lage):
    """kolumn_for_ar för tabellerna i en not, men utan läget när en annan tabell i noten har årsrubriker. Då är en
    tabell utan år en specifikation (per dotterföretag: antal, eget kapital, resultat, redovisat värde), och dess
    första kolumn är inte årets belopp. En tabell utan några kolumnrubriker (not som fortsätter efter en sidbrytning)
    läses som förut efter läge. Pilotfynd 2026-12-18: antal andelar och kapitalandel i fjolårets
    specifikation lästes som fjolårets belopp och gav en rad var i listan över rader som saknades i år."""
    med_ar = any(_har_ar(t) for _, t in tabeller)

    forts = {id(t) for i, (_, t) in enumerate(tabeller) if _fortsattning(tabeller, i)}

    def kol(t):
        return None if med_ar and not _har_ar(t) and id(t) not in forts else kolumn_for_ar(t, ar, lage)
    return kol


def _jamfor_noter(dok, fjol, fg, ut, enh):
    na, nf = _noter(dok), _noter(fjol)
    for n in (na, nf):
        n.pop(PRINCIPER, None)  # avskrivningstider och liknande är inga belopp

    def med_belopp(fg_tabeller):
        return any(cell(r, k)[0] == "varde" and cell(r, k)[1] != 0 for _, t in fg_tabeller
                   for k in [kolumn_for_ar(t, fg, 0)] if k is not None for r in t["rader"])

    for nyckel, (nr, rubrik, tabeller) in na.items():
        if nyckel not in nf:
            # Noten finns inte i fjolårets årsredovisning: inget jämförelsetal i den kan stämma, inte heller 0 och
            # inte en summarad (issue #89). Noten kan vara en ny upplysning om belopp som fanns i fjol.
            ej = []  # (avsnitt, tabell, rad, kolumn) med jämförelsetal som inte kan kontrolleras
            for a, t in tabeller:
                k_a = kolumn_for_ar(t, fg, 1)
                if k_a is None:
                    continue
                for r in t["rader"]:
                    if r["typ"] == "belopp" and cell(r, k_a)[0] != "tom":
                        ej.append((a, t, r, k_a))
            if ej:  # en rad för hela noten, inte en per belopp
                a, t, r, k_a = ej[0]
                p = post("S8", a, t, r, k_a, text=f"{rubrik}: jämförelsetalen i noten mot fjolåret",
                         jamfort_med="fjolårets noter",
                         omfattar=[[x[1]["id"], x[2]["nr"], x[3]] for x in ej[1:]])
                antal = f"{len(ej)} belopp" if len(ej) > 1 else "ett belopp"
                ut.append(dict(p, status="kan_ej_kontrolleras",
                               orsak=f"noten finns inte i fjolårets årsredovisning; jämförelsekolumnen ({antal}) "
                                     "kan inte kontrolleras mot fjolåret"))
            continue
        _, _, fg_tabeller = nf[nyckel]
        _jamfor_rader(_rader(dok, "noter", tabeller), _rader(fjol, "noter", fg_tabeller),
                      _notens_kolumn(tabeller, fg, 1), _notens_kolumn(fg_tabeller, fg, 0), False,
                      f"not ({rubrik})", ut, enh, notrubrik=rubrik, saker=_last_som_text(fjol))
    for nyckel, (nr, rubrik, fg_tabeller) in nf.items():
        # En not som bara är text (händelser efter årets slut) får skifta mellan åren; en not med belopp redovisas.
        if nyckel not in na and med_belopp(fg_tabeller):
            ut.append(_overgripande(f"{rubrik} i fjolårets årsredovisning",
                                    "noten finns i fjolårets årsredovisning men inte i årets", avsnittstyp="noter"))


# ---------- flerårsöversikten (issue #62) ----------
#
# Varje år i årets flerårsöversikt som är äldre än räkenskapsåret och som också står i fjolårets översikt jämförs med
# samma år och rad där. Jämförelseåret prövas också mot räkningarna (S6); de äldre åren prövas bara här. Ett år som
# bara står i den ena översikten jämförs inte och får ingen anmärkning.
#
# Kolumnerna knyts till år genom kolumnrubriken. En översikt som delas i flera tabeller (årsrubriken upprepas efter en
# sidbrytning eller före nyckeltalen) läses som en: raderna i alla tabellerna paras med varandra, och varje rad
# jämförs i den kolumn som har året i sin egen tabell. Har en översikt inga årsrubriker alls läses kolumnerna i
# ordning med räkenskapsåret först, som i övriga kontroller, och kommentaren säger det. Ett år som står i två
# kolumner i samma tabell jämförs inte.
#
# Raderna paras på namn som i resten av S8, med några fasta omskrivningar som avser samma uppgift (FLERAR_SAMMA).
# Ett nyckeltal som har bytt namn på annat sätt paras inte: hellre för lite än fel. Raden kan då inte kontrolleras,
# och skälet namnger fjolårets rader som blev över, så att den som granskar ser namnbytet.

FLERAR_SAMMA = [
    ("resultat efter finansiella poster", "resultat efter finansnetto"),
    ("balansomslutning", "summa tillgångar", "totala tillgångar"),
    ("rörelseintäkter", "rörelsens intäkter", "summa rörelseintäkter"),
    ("eget kapital", "summa eget kapital"),
]
_FLERAR_NYCKEL = {namnnyckel(namn): namnnyckel(grupp[0]) for grupp in FLERAR_SAMMA for namn in grupp}


def _flerarsnyckel(text):
    n = namnnyckel(text)
    return _FLERAR_NYCKEL.get(n, n)


def _flerars_ar(t, dok_ar):
    """({kolumnindex: år}, i_ordning) för en tabell i flerårsöversikten. i_ordning är True när tabellen saknar
    årsrubriker och åren lästs i ordning (räkenskapsåret först). Kolumner utan år och år som står i flera kolumner
    tas inte med."""
    if hopklistrad_rubrik(t):
        return {}, False  # flera år i en kolumnrubrik (issue #77): läs aldrig kolumnerna i ordning
    rubriker = {k["index"]: kolumnens_ar(k["namn"]) for k in t["kolumner"]}
    if any(rubriker.values()):
        antal = list(rubriker.values())
        return {ki: y for ki, y in rubriker.items() if y and antal.count(y) == 1}, False
    if dok_ar is None:
        return {}, False
    return {k["index"]: dok_ar - i for i, k in enumerate(t["kolumner"])}, True


def _aldre_celler(tabeller, aldst_an):
    """[(avsnitt, tabell, rad, kolumn)] för beloppen i årets översikt för år äldre än aldst_an."""
    ut = []
    for a, t, kol, _ in tabeller:
        for ki, y in kol.items():
            if y >= aldst_an:
                continue
            ut.extend((a, t, r, ki) for r in t["rader"] if r["typ"] == "belopp" and cell(r, ki)[0] != "tom")
    return ut


def _en_rad_for_alla(celler, text, orsak):
    """Ett resultat som gäller flera belopp (omfattar), som när en not saknas i fjol."""
    a, t, r, ki = celler[0]
    p = post("S8", a, t, r, ki, text=text, jamfort_med="fjolårets flerårsöversikt",
             omfattar=[[x[1]["id"], x[2]["nr"], x[3]] for x in celler[1:]])
    return dict(p, status="kan_ej_kontrolleras", orsak=orsak)


def _flerar(dok, fjol, ar, ut, enh):
    def tabeller(d):
        d_ar = dokumentets_ar(d)
        return [(a, t, *(({}, False) if _hopklistrad(a, t) else _flerars_ar(t, d_ar))) for a in d["avsnitt"]
                if a["typ"] == "flerarsoversikt" for t in a["tabeller"]]

    ta, tf = tabeller(dok), tabeller(fjol)
    if not ta or ar is None:
        return
    # Issue #77: en tabell vars kolumnrubrik är flera år i ett fält går inte att knyta till år. I årets översikt blir
    # dess belopp en rad som inte kan kontrolleras; i fjolårets kan de äldre åren inte jämföras med den.
    for a, t, _, _ in ta:
        hop = _hopklistrad(a, t)
        celler = [(a, t, r, c["kolumn"]) for r in t["rader"] if r["typ"] == "belopp" for c in r.get("celler", [])
                  if c["varde"] is not None or c["osaker"]] if hop else []
        if celler:
            ut.append(_en_rad_for_alla(celler, "Flerårsöversiktens äldre år mot fjolårets flerårsöversikt",
                                       HOPKLISTRAD.format(vems="årets", vad="flerårsöversikt", namn=hop)))
    hop_f = next((h for a, t, _, _ in tf for h in [_hopklistrad(a, t)] if h), None)
    if hop_f:
        celler = _aldre_celler(ta, ar - 1)
        if celler:
            ut.append(_en_rad_for_alla(celler, "Flerårsöversiktens äldre år mot fjolårets flerårsöversikt",
                                       HOPKLISTRAD.format(vems="fjolårets", vad="flerårsöversikt", namn=hop_f)
                                       + "; de äldre åren kan inte jämföras med den"))
        return
    if not tf:
        # Ingen översikt att jämföra med. Jämförelseåret prövas ändå mot räkningarna (S6); de äldre åren får skälet.
        celler = _aldre_celler(ta, ar - 1)
        if celler:
            ut.append(_en_rad_for_alla(celler, "Flerårsöversiktens äldre år mot fjolårets flerårsöversikt",
                                       "ingen flerårsöversikt hittades i fjolårets årsredovisning; de äldre åren "
                                       "kan inte jämföras med den"))
        return
    ar_f = {y for _, _, kol, _ in tf for y in kol.values()}
    i_ordning = [vems for vems, tab in (("årets", ta), ("fjolårets", tf)) if any(o for _, _, kol, o in tab if kol)]
    anm = (f"{' och '.join(i_ordning)} flerårsöversikt anger inga år i kolumnrubrikerna; kolumnerna lästes i ordning "
           "med räkenskapsåret först") if i_ordning else None
    for y in sorted({y for _, _, kol, _ in ta for y in kol.values() if y < ar}, reverse=True):
        if y not in ar_f:
            continue  # året står bara i årets översikt (issue #62: ingen anmärkning)
        kol_a = {t["id"]: ki for _, t, kol, _ in ta for ki, k_ar in kol.items() if k_ar == y}
        kol_f = {t["id"]: ki for _, t, kol, _ in tf for ki, k_ar in kol.items() if k_ar == y}
        rader_a = _rader(dok, "flerarsoversikt", [(a, t) for a, t, _, _ in ta if t["id"] in kol_a])
        rader_f = _rader(fjol, "flerarsoversikt", [(a, t) for a, t, _, _ in tf if t["id"] in kol_f])
        _jamfor_rader(rader_a, rader_f, lambda t, k=kol_a: k.get(t["id"]), lambda t, k=kol_f: k.get(t["id"]),
                      False, "flerårsöversikt", ut, enh, saknas_fg=False, nyckel=_flerarsnyckel,
                      beskrivning=f"{y} mot samma år i fjolårets flerårsöversikt", anmarkning=anm)


EK_TOTALT = {"totalt", "summa", "summaegetkapital", "egetkapital", "totaltegetkapital"}


def _ek_kolumn(namn):
    """Kolumnnamnet i eget kapital-tabellen som det jämförs: summakolumnen heter olika ("Totalt", "Summa eget
    kapital") mellan åren och program."""
    n = namnnyckel(namn or "")
    return "totalt" if n in EK_TOTALT else n


def _balansrader(d, tabell, namn, ar_bakat):
    """Raderna i eget kapital-tabellen som avser utgången av året (ar_bakat = 0) eller av året före (1, årets
    ingång). En daterad rad ("Eget kapital 2025-12-31") avgörs på datumet; annars på namnet (Belopp vid årets
    ingång, Utgående eget kapital). Issue #40."""
    ar = dokumentets_ar(d)
    belopp = [r for r in tabell["rader"] if r["typ"] == "belopp"]
    datum = {r["nr"]: balansar(d, r["text"]) for r in belopp}
    daterade = [r for r in belopp if ar is not None and datum[r["nr"]] == ("ar", ar - ar_bakat)]
    if daterade:
        return daterade
    return [r for r in belopp if not datum[r["nr"]] and namn.match(normalisera_namn(r["text"]))]


def _eget_kapital(dok, fjol, ut, enh):
    def tabell(d):
        t = [(a, t) for a in d["avsnitt"] if a["typ"] == "eget_kapital" for t in a["tabeller"]]
        return t[0] if len(t) == 1 else None

    xa, xf = tabell(dok), tabell(fjol)
    if not xa or not xf:
        return
    (a, t), (fa, ft) = xa, xf
    ing = _balansrader(dok, t, INGANG, 1)
    utg = _balansrader(fjol, ft, UTGANG, 0)
    if len(ing) != 1 or not utg:
        return
    r, fr = ing[0], utg[-1]
    kol_f = {_ek_kolumn(k["namn"]): k["index"] for k in ft["kolumner"]}
    for k in t["kolumner"]:
        ki = k["index"]
        if cell(r, ki)[0] == "tom":
            continue
        kf = kol_f.get(_ek_kolumn(k["namn"]))
        if kf is None or not k["namn"]:
            ut.append(dict(post("S8", a, t, r, ki, text=f"{r['text']}: mot fjolårets utgående eget kapital"),
                           status="kan_ej_kontrolleras",
                           orsak=f"kolumnen {k['namn']!r} finns inte i fjolårets eget kapital-tabell"))
            continue
        x, y = (a, t, r, ""), (fa, ft, fr, "")
        res = _jamfor_rad(x, ki, y, kf, False, "eget kapital-tabell", enh)
        res["text"] = f"{r['text']}: mot fjolårets {fr['text'].lower()}"
        ut.append(res)


def _samma_bolag(dok, fjol, ar):
    if dok.get("orgnr") and fjol.get("orgnr") and dok["orgnr"] != fjol["orgnr"]:
        return (f"fjolårets årsredovisning gäller ett annat organisationsnummer ({fjol['orgnr']}) än årets "
                f"({dok['orgnr']})")
    fg_ar = dokumentets_ar(fjol)
    if ar is None or fg_ar is None:
        return (f"räkenskapsåret kunde inte fastställas: årets årsredovisning lästes som avseende "
                f"{ar if ar else 'okänt år'} och fjolårets som {fg_ar if fg_ar else 'okänt år'}. "
                "Jämförelsen med fjolåret gjordes därför inte")
    if (dok.get("rakenskapsar") or {}).get("start") and (fjol.get("rakenskapsar") or {}).get("slut"):
        slut = date.fromisoformat(fjol["rakenskapsar"]["slut"])
        start = date.fromisoformat(dok["rakenskapsar"]["start"])
        if slut + timedelta(days=1) != start:
            return (f"fjolårets räkenskapsår slutar {slut.isoformat()}, men årets börjar {start.isoformat()}: det är "
                    "inte närmast föregående år")
    elif fg_ar != ar - 1:
        return f"fjolårets årsredovisning avser {fg_ar}, inte {ar - 1}"
    return None


def kontrollera(dokument, fjolar=None):
    if fjolar is None:
        return []
    ar = dokumentets_ar(dokument)
    fel = _samma_bolag(dokument, fjolar, ar)
    if fel:
        return [_overgripande("Fjolårets årsredovisning", fel)]
    fg = ar - 1
    ut = []
    enh = (tabellernas_enheter(dokument), tabellernas_enheter(fjolar))
    _rakningar(dokument, fjolar, ar, fg, ut, enh)
    _jamfor_noter(dokument, fjolar, fg, ut, enh)
    _flerar(dokument, fjolar, ar, ut, enh)
    _eget_kapital(dokument, fjolar, ut, enh)
    return ut


kontrollera.behover_fjolar = True
