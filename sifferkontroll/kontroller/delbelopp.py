"""S13: delbelopp i noterna mot posten i resultat- eller balansräkningen (issue #92).

En not vars beloppsrader alla säger att de är en del av posten som hänvisar till noten ("varav från
koncernföretag", "... som avser skulder till koncernföretag", "skulder som ska betalas senare än fem år efter
balansdagen", se `noter._ar_del`) kan inte stämmas av mot posten, men delen kan aldrig vara större än helheten.
Prövningen fanns förr i S4 och gav bara ett resultat när delen var större; nu är den en egen kontroll som också
redovisar när delen inte är större.

- Delen är större än posten (till beloppet, utan hänsyn till tecken): avviker, med båda beloppen.
- Delen är inte större: stämmer, men beloppet prickas inte av (`ej_avprickad`). Att delen inte är större visar
  inte att den är rätt: den kan ändras utan att något larmar, och ett grönt belopp ska betyda att det är prövat.
  Beloppet står kvar som grått med skälet "bara prövat mot att det inte är större än posten", och rapporten säger
  vad som prövades. Posten i räkningen berörs inte av ett sådant resultat.
- Beloppet eller notens enhet kan inte läsas säkert: kan inte kontrolleras, med skälet.
- 0 prövas inte: det är aldrig större än posten, och ett resultat för det säger ingenting.

Vilka noter som prövas: bara en delnot, där varje namngiven beloppsrad utom notens summarader är en del av posten.
Då prövas delarna och notens Summa-rader och rader utan text under raderna, eftersom summan av delarna också är en del
av posten. En rad i noten med postens namn eller Redovisat värde (S4:s summarader) prövas inte: den upprepar posten.
Smalare än S4 var förut, eftersom ett "inte större än" nu redovisas och falska larm är värre än gråa belopp
(regressionskörningen mot testbanken, issue #92):

- En not som specificerar posten och har en varav-rad prövas inte (S4 jämför summan); varav-raden kan höra till
  raden ovanför, och ett taxeringsvärde "varav mark" kan vara större än posten.
- En not med andra rader än delar prövas inte, inte heller under en rubrik med nothänvisning: en not om ställda
  säkerheter som raden också hänvisar till ("Fastighetsinteckning", "varav till förmån för koncernföretag" är en del
  av inteckningen, inte av posten), en not om finansiella instrument som rubrikerna "Kortfristiga fordringar" och
  "Kortfristiga skulder" båda hänvisar till.
- Koncernbidrag är aldrig en del i den här meningen: Bokslutsdispositioner är ett nettobelopp, och ett erhållet
  koncernbidrag kan vara större än det.
- En not vars rubrik säger att den gäller något annat än posten (ställda säkerheter, eventualförpliktelser,
  ansvarsförbindelser, beviljad kredit, verkligt värde, taxeringsvärde, panter) prövas aldrig.

Har delnoten också en rad som bara dras av (Förutbetalda låneomkostnader, belopp noll eller mindre) prövas bara
notens summarader: posten är redovisad efter avdraget, och delen före avdraget får vara större än den.

Helheten: posten som hänvisar till noten, eller för en rubrik utan belopp ("Långfristiga skulder  5") gruppens
summarad ("Summa långfristiga skulder"). Hänvisar flera poster till samma delnot är helheten deras summa till
beloppet; delen kan vara större än en av dem men aldrig än alla tillsammans. Posterna ska då stå i samma enhet.
Notens enhet bestäms som i S4 (`noter._delens_enhet`, `flera_poster.storre_an_posten`).
"""
import re

from ..belopp import normalisera_namn
from ..namn import jamforelsenamn
from . import flera_poster
from . import noter as noter_modul
from .gemensamt import cell, kolumn_for_ar, post, ref

RAKNINGAR = {"resultatrakning": "resultaträkningen", "balansrakning": "balansräkningen"}
ANNAT_AN_POSTEN = re.compile(r"säkerhet|eventualförpliktelse|ansvarsförbindelse|checkräkningskredit|beviljad kredit"
                             r"|kreditram|kreditlimit|verkligt värde|taxeringsvärde|\bpant"
                             r"|leasing|hyresavtal|hyreskontrakt|åtagande|framtida (?:minimi)?(?:avgifter|hyror)")
FORFALLER_INOM = re.compile(r"\b(?:förfaller|ska betalas|skall betalas)\b.*\binom\b")
KONCERNBIDRAG = re.compile(r"koncernbidrag")
EJ_AVPRICKAD = "delen är bara prövad mot att den inte är större än posten; det visar inte att beloppet är rätt"


def _helheter(dokument, noter, rubriker, flera):
    """{notnummer: [(avsnitt, tabell, posten, rubrik)]}: raderna i räkningarna som hänvisar till noten. För en rubrik
    utan belopp är posten gruppens summarad och rubrik True."""
    ut = {}
    for a in dokument["avsnitt"]:
        if a["typ"] not in RAKNINGAR:
            continue
        for t in a["tabeller"]:
            for r in t["rader"]:
                if not r.get("not"):
                    continue
                rubrik = not any(c["varde"] is not None for c in r.get("celler", []))
                p = noter_modul._helhet_for_rubrik(t, r) if rubrik else (r if r["typ"] == "belopp" else None)
                if p is None:
                    continue
                for nr in noter_modul.notnummer(r["not"]):
                    if nr not in flera and nr in rubriker and noter.get(nr):
                        ut.setdefault(nr, []).append((a, t, p, rubrik))
    return ut


def _delnot(tabeller, poster):
    """Raderna som prövas, eller [] när noten inte är en delnot för alla posterna (se modulens beskrivning)."""
    if any(ANNAT_AN_POSTEN.search(normalisera_namn(t.get("rubrik") or "")) for _, t in tabeller):
        return []
    belopp = [r for _, t in tabeller for r in t["rader"] if r["typ"] == "belopp"]
    kandidater = {id(x[2]) for _, _, p, _ in poster for x in noter_modul._summarader(tabeller, p["text"])[1]}

    def ar_del(r):
        return not KONCERNBIDRAG.search(normalisera_namn(r["text"])) and \
            all(noter_modul._ar_kronedel(r["text"], p["text"]) for _, _, p, _ in poster)

    def summarad(r):
        return r.get("summaord") == "stark" or not jamforelsenamn(r["text"])

    namngivna = [r for r in belopp if not summarad(r) and id(r) not in kandidater]
    # Delen före och efter ett avdrag (pilotfynd 2026-12-16): "Skulder som ska betalas senare än fem år 403 850",
    # "Förutbetalda låneomkostnader -738" och en summarad 403 112. Posten i balansräkningen är redovisad efter
    # avdraget, så det är summaraden som prövas. Delen före avdraget får vara större än posten och prövas inte.
    avdrag = [r for r in namngivna if not ar_del(r) and flera_poster._ar_avdragsrad(r)]
    if avdrag:
        ovriga = [r for r in namngivna if r not in avdrag]
        if not ovriga or not all(ar_del(r) for r in ovriga):
            return []
        return [r for r in belopp if summarad(r)]
    if not namngivna or not all(ar_del(r) for r in namngivna):
        return []
    if sum(bool(FORFALLER_INOM.search(normalisera_namn(r["text"]))) for r in namngivna) > 1:
        return namngivna  # en förfallotrappa (till exempel leasingavgifter): Summa gäller flera år och är ingen del
    return [r for r in belopp if r in namngivna or summarad(r)]


def _helhet(poster, artal, lage):
    """(helhet till beloppet, tabell, [(avsnitt, tabell, rad, kolumn)], skäl) för posterna i årets kolumn; helhet
    None och skäl None när ingen post har ett belopp det året."""
    celler = []
    for a, t, p, _ in poster:
        ki = kolumn_for_ar(t, artal, lage)
        c = cell(p, ki) if ki is not None else ("tom",)
        if c[0] == "osaker":
            return None, None, [], f"{p['text']} i {RAKNINGAR[a['typ']]} kunde inte läsas säkert"
        if c[0] == "varde":
            celler.append((a, t, p, ki, c[1]))
    if not celler:
        return None, None, [], None
    if len({t.get("enhet") or "kr" for _, t, _, _, _ in celler}) > 1:
        return None, None, [], "posterna som hänvisar till noten står i olika enheter"
    return (sum(abs(v) for *_, v in celler), celler[0][1], [(a, t, p, ki) for a, t, p, ki, _ in celler], None)


def _namn(celler):
    namn = [p["text"] for _, _, p, _ in celler]
    if len(namn) == 1:
        return namn[0]
    return f"summan av {', '.join(namn[:-1])} och {namn[-1]}"


def _prova(nr, na, nt, nrad, artal, lage, poster, enheter):
    nk = kolumn_for_ar(nt, artal, lage)
    d = cell(nrad, nk) if nk is not None else ("tom",)
    if d[0] == "tom" or (d[0] == "varde" and d[1] == 0):
        return None
    helhet, bt, celler, skal = _helhet(poster, artal, lage)
    if helhet is None and skal is None:
        return None
    namn = _namn(celler) if celler else _namn([(a, t, p, None) for a, t, p, _ in poster])
    vad = RAKNINGAR[(celler[0][0] if celler else poster[0][0])["typ"]]
    text = f"Not {nr}: {nrad['text'] or 'summan'} är en del av {namn}"
    if len(celler) == 1:
        a, t, p, ki = celler[0]
        p_ = post("S13", na, nt, nrad, nk, text=text, mot=ref(a, t, p, ki), jamfort_med=vad)
    else:
        p_ = post("S13", na, nt, nrad, nk, text=text, jamfort_med=vad,
                  delar=[[t["id"], p["nr"], ki] for _, t, p, ki in celler])
    if skal:
        return dict(p_, status="kan_ej_kontrolleras", orsak=skal)
    if d[0] == "osaker":
        return dict(p_, status="kan_ej_kontrolleras", orsak="beloppet kunde inte läsas säkert")
    best, skal = noter_modul._delens_enhet(enheter[nt["id"]], f"noten visar bara delar av {namn}")
    if best is not enheter[nt["id"]]:
        p_["anmarkning"] = best.fran_ovriga
    storre = flera_poster.storre_an_posten(best, nt, d[1], bt, helhet, skal)
    if storre is None:
        if best.enhet is None:
            return dict(p_, status="kan_ej_kontrolleras", orsak=best.orsak(skal))
        return dict(p_, status="stammer", ej_avprickad=EJ_AVPRICKAD)
    status, over, tillagg, enhet = storre
    if status == "kan_ej_kontrolleras":
        return dict(p_, status=status, orsak=tillagg)
    et = bt.get("enhet") or "kr"
    return dict(p_, status="avviker", beraknat=None, differens=over,
                orsak=f"delen ({flera_poster.belopp_med_enhet(d[1], enhet, et)}) är större än hela posten {namn} "
                      f"({flera_poster.belopp_med_enhet(helhet, et, enhet)}){', ' + tillagg if tillagg else ''}, "
                      "vilket inte går")


def kontrollera(dokument):
    ar, fg, noter, rubriker, flera, samlade = noter_modul._underlag(dokument)
    enheter = noter_modul._notens_enheter(dokument, ar, fg, noter, flera, samlade)
    ut = []
    for nr, poster in _helheter(dokument, noter, rubriker, flera).items():
        tabeller = noter[nr]
        rader = {id(r) for r in _delnot(tabeller, poster)}
        for na, nt in tabeller:
            for nrad in nt["rader"]:
                if id(nrad) not in rader:
                    continue
                for artal, lage in ((ar, 0), (fg, 1)):
                    p = _prova(nr, na, nt, nrad, artal, lage, poster, enheter)
                    if p is not None:
                        ut.append(p)
    return ut
