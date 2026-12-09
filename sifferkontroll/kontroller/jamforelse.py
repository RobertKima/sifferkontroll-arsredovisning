# Namnmatchningen från granskningsstod-arsredovisning 0.5.34, skills/k2-granskning/scripts/jamforelse.py
# (namnnyckel, samma_namn, synonymer; portade till sifferkontroll/namn.py) och idén i jamfor_sektion, jamfor_noter och
# flerar_fg. Ändrat: ingen parning på likhetsgrad eller på belopp. Rader paras bara på samma namn (i ordning, och med
# rubriken ovanför när namnet förekommer olika många gånger); en rad som inte kan paras säkert kontrolleras inte.
"""S8: jämförelsekolumnen mot fjolårets årsredovisning.

Årets jämförelsetal ska vara fjolårets belopp. Kontrollen körs bara när fjolårets årsredovisning anges
(`--fjolar`). Den gäller

- resultat- och balansräkningen: jämförelsekolumnen mot fjolårets årskolumn;
- noterna: noterna paras på rubrik (numret kan ändras mellan åren), raderna på namn;
- flerårsöversikten: varje äldre år mot samma år i fjolårets översikt;
- eget kapital: årets ingång mot fjolårets utgång, kolumn för kolumn.

Står fjolårets årsredovisning i en annan enhet än årets räknas jämförelsetalen om (se _enheterna, issue #50).

Rader paras på namn, aldrig på belopp. Ett namn som förekommer lika många gånger båda åren paras i ordning; annars
med rubriken ovanför. En rad med jämförelsetal som inte finns i fjolårets årsredovisning kan inte kontrolleras (med
skäl); är beloppet 0 stämmer det, men bara när fjolårets del (noten, räkningen) inte har någon rad med belopp som
inte kunde paras: då kan 0 vara just det beloppet under ett nytt namn. Detsamma gäller en not som är ny i år.
En notrad som bara är en del av posten ("varav", "som avser", koncernföretag) blir aldrig grön av 0 (issue #7). En rad
eller not i fjolårets årsredovisning som saknas i år redovisas också.

Undantag som bara minskar bruset, aldrig täckningen:
- En summarad (Summa, Totalt eller ett belopp utan text under andra rader) som bara finns ena året redovisas inte:
  programmen skriver summarader olika, och raderna den summerar jämförs var för sig.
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
from .gemensamt import (annan_enhet_an_tabellen, ar_belopp, cell, dokumentets_ar, faktor, jamfor, kolumn_for_ar, kolumnens_ar,
                        omraknat, post, radens_belopp_ar_kronor, ref, tolerans_avrundning)
from .noter import _ar_del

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


def para(ar_rader, fg_rader):
    """Indexpar (i, j) mellan årets och fjolårets rader. Bara säkra par."""
    def grupper(rader):
        g = {}
        for i, x in enumerate(rader):
            g.setdefault(namnnyckel(x[2]["text"]), []).append(i)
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


def _jamfor_rad(x, k_a, y, k_f, tecken_fritt, vad, enh):
    a, t, r, _ = x
    fa, ft, fr, _ = y
    c_a, c_f = cell(r, k_a), cell(fr, k_f)
    p = post("S8", a, t, r, k_a, text=f"{_etikett(r)}: jämförelsetal mot fjolårets {vad}",
             fjolar=_fjolref(fa, ft, fr, k_f), jamfort_med=f"fjolårets {vad}")
    if c_a[0] == "osaker" or c_f[0] == "osaker":
        return dict(p, status="kan_ej_kontrolleras", orsak="ett av beloppen kunde inte läsas säkert")
    va = c_a[1] if c_a[0] == "varde" else 0
    vf = c_f[1] if c_f[0] == "varde" else 0
    p["angivet"] = va
    belopp = ar_belopp(r["text"], va, vf) and radens_belopp_ar_kronor(r) and radens_belopp_ar_kronor(fr)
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
        k_f = kol_f(ft)
        c = cell(fr, k_f) if k_f is not None else ("tom",)
        if c[0] != "varde" or c[1] == 0 or _ensam_summarad(ft, fr):
            continue
        ut.append((y, k_f, c[1]))
    return ut


# En notrad som bara är en del av posten ("varav", "som avser", koncernföretag) går inte att stämma av. Den blir
# därför inte grön av att den är 0 och saknas i fjol (issue #7).
DEL_UTAN_FJOL = ("raden är en del av posten och finns inte i {var}; "
                 "0 i jämförelsekolumnen kan inte stämmas av mot fjolåret")


def _jamfor_rader(ar_rader, fg_rader, kol_a, kol_f, tecken_fritt, vad, ut, enh, saknas_fg=True, notrubrik=None):
    """Para raderna och jämför. kol_a(tabell) och kol_f(tabell) ger kolumnen för jämförelseåret. notrubrik anges
    för en not: en rad som bara är en del av posten blir då inte grön av att 0 saknas i fjol (issue #7)."""
    par = dict(para(ar_rader, fg_rader))
    parade_f = set(par.values())
    oparade = _oparade_fg(fg_rader, parade_f, kol_f)
    for i, x in enumerate(ar_rader):
        a, t, r, _ = x
        k_a = kol_a(t)
        if k_a is None:
            continue
        c = cell(r, k_a)
        if c[0] == "tom":
            continue
        if i in par:
            y = fg_rader[par[i]]
            k_f = kol_f(y[1])
            if k_f is None:
                continue
            ut.append(_jamfor_rad(x, k_a, y, k_f, tecken_fritt, vad, enh))
            continue
        if _ensam_summarad(t, r):
            continue  # summaraden finns inte i fjol; raderna den summerar jämförs var för sig
        p = post("S8", a, t, r, k_a, text=f"{_etikett(r)}: jämförelsetal mot fjolårets {vad}",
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
        else:
            ut.append(dict(p, status="kan_ej_kontrolleras",
                           orsak=f"raden finns inte i fjolårets {vad} (eller kan inte paras säkert)"))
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
        for nr, rubrik in rubriker.items():
            nyckel = _notrubrik(rubrik)
            if nyckel in ut and ut[nyckel][0] != nr:
                dubbla.add(nyckel)
            tabeller = [(a, t) for t in a["tabeller"] if str(t.get("not")) == nr]
            ut.setdefault(nyckel, (nr, rubrik, []))[2].extend(tabeller)
    return {k: v for k, v in ut.items() if k not in dubbla}


def _jamfor_noter(dok, fjol, fg, ut, enh):
    na, nf = _noter(dok), _noter(fjol)
    for n in (na, nf):
        n.pop(PRINCIPER, None)  # avskrivningstider och liknande är inga belopp

    def med_belopp(fg_tabeller):
        return any(cell(r, k)[0] == "varde" and cell(r, k)[1] != 0 for _, t in fg_tabeller
                   for k in [kolumn_for_ar(t, fg, 0)] if k is not None for r in t["rader"])

    # Fjolårets noter med belopp som inte finns i år: en ny not i år kan vara någon av dem med ny rubrik, och då
    # säger 0 i jämförelsekolumnen inte att fjolåret var 0.
    saknade_fg = [rubrik for nyckel, (_, rubrik, t) in nf.items() if nyckel not in na and med_belopp(t)]
    for nyckel, (nr, rubrik, tabeller) in na.items():
        if nyckel not in nf:
            ej = []  # (avsnitt, tabell, rad, kolumn) med jämförelsetal som inte kan kontrolleras
            for a, t in tabeller:
                k_a = kolumn_for_ar(t, fg, 1)
                if k_a is None:
                    continue
                for r in t["rader"]:
                    c = cell(r, k_a)
                    if r["typ"] != "belopp" or c[0] == "tom":
                        continue
                    if c[0] == "varde" and c[1] == 0 and not saknade_fg and not _ar_del(r["text"], rubrik):
                        p = post("S8", a, t, r, k_a, text=f"{_etikett(r)}: jämförelsetal mot fjolårets not",
                                 jamfort_med="fjolårets noter")
                        ut.append(dict(p, status="stammer", beraknat=0, differens=0,
                                       anmarkning="noten finns inte i fjolårets årsredovisning; 0 stämmer"))
                    else:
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
                      lambda t: kolumn_for_ar(t, fg, 1), lambda t: kolumn_for_ar(t, fg, 0), False,
                      f"not ({rubrik})", ut, enh, notrubrik=rubrik)
    for nyckel, (nr, rubrik, fg_tabeller) in nf.items():
        # En not som bara är text (händelser efter årets slut) får skifta mellan åren; en not med belopp redovisas.
        if nyckel not in na and med_belopp(fg_tabeller):
            ut.append(_overgripande(f"{rubrik} i fjolårets årsredovisning",
                                    "noten finns i fjolårets årsredovisning men inte i årets", avsnittstyp="noter"))


def _flerar(dok, fjol, ar, ut, enh):
    ta = [(a, t) for a in dok["avsnitt"] if a["typ"] == "flerarsoversikt" for t in a["tabeller"]]
    tf = [(a, t) for a in fjol["avsnitt"] if a["typ"] == "flerarsoversikt" for t in a["tabeller"]]
    if len(ta) != 1 or len(tf) != 1:
        return
    (_, t_a), (_, t_f) = ta[0], tf[0]
    ar_a = {k["index"]: kolumnens_ar(k["namn"]) for k in t_a["kolumner"]}
    ar_f = {k["index"]: kolumnens_ar(k["namn"]) for k in t_f["kolumner"]}
    if all(ar_a.values()) and all(ar_f.values()):
        kolpar = [(ka, next(kf for kf, y in ar_f.items() if y == ya)) for ka, ya in ar_a.items()
                  if ya and ar and ya < ar and list(ar_f.values()).count(ya) == 1]
    elif not any(ar_a.values()) and not any(ar_f.values()):
        kolpar = [(k["index"], t_f["kolumner"][i - 1]["index"]) for i, k in enumerate(t_a["kolumner"])
                  if 1 <= i <= len(t_f["kolumner"])]
    else:
        return
    rader_a, rader_f = _rader(dok, "flerarsoversikt"), _rader(fjol, "flerarsoversikt")
    for ka, kf in kolpar:
        _jamfor_rader(rader_a, rader_f, lambda t, ka=ka: ka, lambda t, kf=kf: kf, False, "flerårsöversikt", ut, enh,
                      saknas_fg=False)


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
