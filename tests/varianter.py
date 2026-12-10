"""Varianter av testårsredovisningarna: samma siffror i andra format, och planterade fel.

Varianterna härmar det som skiljer mellan bokslutsprogram och signeringsverktyg: kolumner som flyttar sig mellan
sidor, ojämna högerkanter, kostnader utan minustecken, negativa belopp inom parentes, ingen notkolumn, etiketter
som bryts på två rader, versaler, signeringsstämpel i marginalen, sidbrytning mitt i resultaträkningen och
tankstreck för noll. Dessutom det som skiljer i Accrus systemkartläggning 2026-12 (6 bokslutsprogram och 12
signeringsverktyg): smala mellanslag som tusentalsavgränsare, belopp utan tusentalsavgränsare, typografiskt minus,
sidfot med signerings-id och sidnummer (Verified, Oneflow m.fl.) och en bifogad signeringssida med logg. Och från
piloten: sidhuvud med bolagsnamn, organisationsnummer och "Årsredovisning 2026" på varje sida. Alla bolag och
personer är påhittade. Pilotfilernas kolumnmönster (issue #17, #21): summarader upp till 58 tecken längre till höger
än delraderna, och radgrupper som flyttas olika mycket.
"""
import random
import re

from sifferkontroll.belopp import formatera
from sifferkontroll.konvertering.avsnitt import avsnittstyp
from sifferkontroll.konvertering.motor import ETIKETT_FORE_RUBRIKER
from sifferkontroll.konvertering.rader import tolka_rad

SIDA = re.compile(r"^=== SIDA (\d+) ===$")
ARTAL_I_TEXT = re.compile(r"(?:19|20)\d\d")
ENHET_I_ETIKETT = re.compile(r"(?i)\b(t?kr|m?sek|mkr)\b")
DATUM_ELLER_AR = re.compile(r"(?:19|20)\d\d(?:-\d\d-\d\d)?[-–—]?")


def _sidor(text):
    """[(sidnummer, [rader])] ur en text med sidmarkeringar."""
    ut = []
    for rad in text.splitlines():
        m = SIDA.match(rad)
        if m:
            ut.append([int(m.group(1)), []])
        elif ut:
            ut[-1][1].append(rad)
    return ut


def _text(sidor):
    return "\n".join(f"=== SIDA {nr} ===\n" + "\n".join(rader) for nr, rader in sidor) + "\n"


def _sida_med(sidor, rubrik):
    """Sidan där delen med rubriken har belopp (inte innehållsförteckningen)."""
    for i, (_, rader) in enumerate(sidor):
        if any(r.strip() == rubrik for r in rader) and any(_beloppsfalt(r) for r in rader):
            return i
    raise ValueError(rubrik)


def _beloppsfalt(rad):
    r = tolka_rad(1, 1, rad)
    return [f for f in r.falt if f.typ in ("belopp", "not")]


def _forsta_lucka_fore(rad, pos):
    """Index i raden mitt i den sista luckan med minst två blanksteg före pos."""
    m = None
    for x in re.finditer(r" {2,}", rad[:pos]):
        m = x
    return (m.start() + 1) if m else None


def kolumnskift(text, rubrik, delta):
    """Flytta alla belopp på sidan med rubriken delta tecken åt höger, som när ett program lägger kolumnerna
    olika på olika sidor."""
    sidor = _sidor(text)
    i = _sida_med(sidor, rubrik)
    ny = []
    for rad in sidor[i][1]:
        falt = _beloppsfalt(rad)
        perioder = [f for f in tolka_rad(1, 1, rad).falt if f.typ == "period"]
        forsta = min([f.start for f in falt + perioder], default=None)
        lucka = _forsta_lucka_fore(rad, forsta) if forsta else None
        ny.append(rad[:lucka] + " " * delta + rad[lucka:] if lucka else rad)
    sidor[i][1] = ny
    return _text(sidor)


def summaindrag(text, delta=45):
    """Summaraderna läggs delta tecken längre till höger än delraderna, som flera bokslutsprogram gör
    (pilotfynd: samma kolumn hade högerkanter mellan tecken 96 och 154). Jitter flyttar ett tecken hit och dit;
    det här flyttar en hel radgrupp, vilket är det som faktiskt spräcker kolumnerna."""
    from sifferkontroll.konvertering.motor import summaord

    ut = []
    for rad in text.splitlines():
        falt = _beloppsfalt(rad)
        r = tolka_rad(1, 1, rad)
        if not falt or SIDA.match(rad) or summaord(r.etikett) != "stark":
            ut.append(rad)
            continue
        lucka = _forsta_lucka_fore(rad, falt[0].start)
        ut.append(rad[:lucka] + " " * delta + rad[lucka:] if lucka else rad)
    return "\n".join(ut) + "\n"


def _flytta_belopp(rad, delta):
    """Raden med alla belopp (och notnumret) delta tecken längre till höger."""
    falt = _beloppsfalt(rad)
    lucka = _forsta_lucka_fore(rad, falt[0].start) if falt else None
    return rad[:lucka] + " " * delta + rad[lucka:] if lucka and delta else rad


def _belopp_utom_not(rad):
    falt = [f for f in _beloppsfalt(rad) if f.typ == "belopp"]
    if len(falt) >= 2 and re.fullmatch(r"\d{1,2}", falt[0].text):
        falt = falt[1:]  # notnumret
    return falt


RESULTATRAD = re.compile(r"^(?:rörelseresultat|resultat (?:efter|före) )", re.IGNORECASE)


def summaindrag_grupper(text, delar=(0, 12, 4, 9), summor=(45, 58, 47, 52), resultat=30):
    """Pilotmönstret i #17 hårdare än summaindrag: radgrupperna flyttas olika mycket. Delraderna i varje grupp
    (raderna mellan två summarader) får nästa förskjutning i delar, summaraderna nästa i summor (upp till 58
    tecken, pilotfilernas största) och nettoraderna i resultaträkningen (Rörelseresultat, Resultat efter
    finansiella poster) resultat. Pilotens högerkanter för en och samma kolumn låg mellan tecken 96 och 154:
    delrader 96-109, summor 152-154. Bara tabeller med ett eller två år (rader med högst två belopp utöver
    notnumret) flyttas: pilotmönstret sågs där, och i en tabell med fyra kolumner tätt intill varandra hamnar en
    delrad som flyttas tolv tecken under grannkolumnen även för en människa."""
    from sifferkontroll.konvertering.motor import summaord

    ut, grupp, nsumma, idelar = [], 0, 0, 0
    for rad in text.splitlines():
        if SIDA.match(rad) or not _beloppsfalt(rad) or len(_belopp_utom_not(rad)) > 2:
            ut.append(rad)
            continue
        etikett = tolka_rad(1, 1, rad).etikett
        if summaord(etikett) == "stark":
            ut.append(_flytta_belopp(rad, summor[nsumma % len(summor)]))
            nsumma += 1
            grupp = 1
        elif RESULTATRAD.match(etikett.strip()):
            ut.append(_flytta_belopp(rad, resultat))
            grupp = 1
        else:
            if grupp:  # första delraden efter en summa: ny grupp
                idelar += 1
                grupp = 0
            ut.append(_flytta_belopp(rad, delar[idelar % len(delar)]))
    return "\n".join(ut) + "\n"


def jitter(text, fro=1):
    """Högerkanterna hamnar en tecken fel här och var, som i pypdf:s layoutläge."""
    rnd = random.Random(fro)
    ut = []
    for rad in text.splitlines():
        falt = _beloppsfalt(rad)
        if not falt or SIDA.match(rad):
            ut.append(rad)
            continue
        for f in sorted(falt, key=lambda f: -f.start):
            d = rnd.choice((-1, 0, 1))
            if d == 1:
                rad = rad[:f.start] + " " + rad[f.start:]
            elif d == -1 and rad[f.start - 3:f.start] == "   ":
                rad = rad[:f.start - 1] + rad[f.start:]
        ut.append(rad)
    return "\n".join(ut) + "\n"


def utan_minus(text, rubrik="Resultaträkning"):
    """Kostnaderna i resultaträkningen skrivs utan minustecken, och Summa rörelsekostnader likaså. Nettorader
    (Summa finansiella poster, resultaten) behåller sitt tecken, som i program som visar kostnader positivt."""
    from sifferkontroll.konvertering.motor import summaord

    sidor = _sidor(text)
    i = _sida_med(sidor, rubrik)
    ny = []
    for r in sidor[i][1]:
        etikett = tolka_rad(1, 1, r).etikett
        if summaord(etikett) is None or etikett.lower().startswith("summa rörelsekostnader"):
            r = re.sub(r"(?<= )-(?=\d)", " ", r)
        ny.append(r)
    sidor[i][1] = ny
    return _text(sidor)


def parentes_for_minus(text):
    """Negativa belopp inom parentes: "-1 234" blir "(1 234)" med samma högerkant."""
    return "\n".join(re.sub(r" -(\d{1,3}(?: \d{3})*)(?=\s|$)", r"(\1)", r) for r in text.splitlines()) + "\n"


def utan_notkolumn(text):
    """Ingen Not-kolumn: rubriken Not och notnumren tas bort."""
    ut = []
    for rad in text.splitlines():
        r = tolka_rad(1, 1, rad)
        for f in r.falt:
            if f.typ == "period" and f.text == "Not":
                rad = rad[:f.start] + "   " + rad[f.slut:]
        falt = [f for f in r.falt if f.typ in ("belopp", "not")]
        if len(falt) >= 3 and re.fullmatch(r"\d{1,2}", falt[0].text):
            f = falt[0]
            rad = rad[:f.start] + " " * (f.slut - f.start) + rad[f.slut:]
        ut.append(rad)
    return "\n".join(ut) + "\n"


def radbryt(text, etikett, efter_ord):
    """Bryt etiketten efter efter_ord ord, så att resten med beloppen står på nästa rad."""
    ut = []
    for rad in text.splitlines():
        if rad.startswith(etikett):
            ord_ = etikett.split()
            forsta, resten = " ".join(ord_[:efter_ord]), " ".join(ord_[efter_ord:])
            ut.append(forsta)
            ut.append(resten + rad[len(etikett):].rjust(len(rad) - len(resten)))
        else:
            ut.append(rad)
    return "\n".join(ut) + "\n"


def versaler(text):
    """Summarader och rubriker med versaler."""
    ut = []
    for rad in text.splitlines():
        m = re.match(r"^(Summa [^\d-]+?)(\s{2,}.*)$", rad)
        ut.append(m.group(1).upper() + m.group(2) if m else rad)
    return "\n".join(ut) + "\n"


def stampel(text, nyckel="Penneo dokumentnyckel: K3XQ2-9WPLA-77FDR-QM2ZT-8HB4N-PL0QE"):
    """Signeringsstämpel i marginalen på sidans sista rad, som Penneo gör."""
    sidor = _sidor(text)
    for s in sidor:
        for j in range(len(s[1]) - 1, -1, -1):
            if s[1][j].strip():
                s[1][j] = s[1][j] + "      " + nyckel
                break
    return _text(sidor)


def sidbrytning(text, efter="Rörelseresultat", rubrik="Resultaträkning"):
    """Sidbrytning mitt i resultaträkningen. Rubriken och kolumnrubrikerna upprepas på nästa sida."""
    sidor = _sidor(text)
    i = _sida_med(sidor, rubrik)
    rader = sidor[i][1]
    j = next(k for k, r in enumerate(rader) if r.startswith(efter))
    huvud = [r for r in rader[:j] if r.lstrip().startswith("Belopp") or re.search(r"\d{4}-\d\d-\d\d\s*$", r)]
    sidor[i][1] = rader[:j + 1]
    ny = [sidor[i][0] + 1, [f"{rubrik} (forts.)", ""] + huvud + rader[j + 1:]]
    for s in sidor[i + 1:]:
        s[0] += 1
    sidor.insert(i + 1, ny)
    return _text(sidor)


def tankstreck(text, efter="Övriga fordringar", ny="Kortfristiga placeringar"):
    """En ny post med tankstreck för noll i båda kolumnerna, efter raden efter."""
    ut = []
    for rad in text.splitlines():
        ut.append(rad)
        if rad.startswith(efter):
            falt = [f for f in _beloppsfalt(rad) if f.typ == "belopp"][-2:]
            linje = list(ny.ljust(max(f.slut for f in falt)))
            for f in falt:
                linje[f.slut - 1] = "–"
            ut.append("".join(linje).rstrip())
    return "\n".join(ut) + "\n"


_BELOPP = re.compile(r"(?<=\s)(-?)(\d{1,3}(?: \d{3})+)(?=\s|$)")


def _per_rad(text, f):
    return "\n".join(f(r) for r in text.splitlines()) + "\n"


def smala_mellanslag(text):
    """Tusentalsavgränsaren är ett smalt mellanslag (U+2009), som vissa program sätter i pdf:en."""
    return _per_rad(text, lambda r: _BELOPP.sub(lambda m: m.group(1) + m.group(2).replace(" ", "\u2009"), r))


def utan_tusental(text):
    """Belopp utan tusentalsavgränsare ("22386000"), med samma högerkant."""
    return _per_rad(text, lambda r: _BELOPP.sub(
        lambda m: " " * m.group(2).count(" ") + m.group(1) + m.group(2).replace(" ", ""), r))


def tusentalspunkt(text):
    """Punkt som tusentalsavgränsare ("22.386.000"), med samma högerkant."""
    return _per_rad(text, lambda r: _BELOPP.sub(lambda m: m.group(1) + m.group(2).replace(" ", "."), r))


def typografiskt_minus(text):
    """Minus som U+2212 i stället för bindestreck."""
    return _per_rad(text, lambda r: re.sub(r"(?<= )-(?=\d)", "\u2212", r))


def sidfot(text, mall="Verifierat med Verified   Dokument-ID 8F3A2C1D   Sida {n} av {antal}"):
    """En sidfot på varje sida med signeringstjänstens id och sidnumret, på en egen rad."""
    sidor = _sidor(text)
    for s in sidor:
        s[1] += ["", mall.format(n=s[0], antal=len(sidor))]
    return _text(sidor)


def _forstasidan(sidor):
    """(bolagsnamn, organisationsnummer, räkenskapsårets slutår) ur första sidan."""
    rader = [r.strip() for r in sidor[0][1]]
    bolag = next(r[len("Årsredovisning för "):] for r in rader if r.startswith("Årsredovisning för "))
    orgnr = next(m.group() for r in rader for m in [re.search(r"\d{6}-\d{4}", r)] if m)
    ar = next(re.findall(r"(?:19|20)\d\d", r)[-1] for r in rader if r.startswith("Räkenskapsåret"))
    return bolag, orgnr, ar


def sidhuvud(text):
    """Ett sidhuvud överst på varje sida: bolagsnamn och organisationsnummer till vänster, "Årsredovisning 2026"
    till höger, som många bokslutsprogram sätter det."""
    sidor = _sidor(text)
    bolag, orgnr, ar = _forstasidan(sidor)
    for s in sidor:
        s[1][:0] = [f"{bolag}, org.nr {orgnr}".ljust(80) + f"Årsredovisning {ar}", ""]
    return _text(sidor)


def sidhuvud_tva_rader(text):
    """Ett sidhuvud på två rader: bolagsnamnet och organisationsnumret i egna kolumner, och under dem årtalet,
    ett datum och sidnumret ("sida 3") som ändras från sida till sida."""
    sidor = _sidor(text)
    bolag, orgnr, ar = _forstasidan(sidor)
    for s in sidor:
        s[1][:0] = [bolag.ljust(60) + orgnr,
                    "Årsredovisning för räkenskapsåret".ljust(40) + ar.ljust(20) + "2027-03-14".ljust(20)
                    + f"sida {s[0]}", ""]
    return _text(sidor)


SIGNERINGSSIDA = [
    "Verifikat",
    "Dokumentet har signerats elektroniskt av följande parter.",
    "",
    "Signerat av               Datum och tid                  Metod            IP-adress",
    "Anna Exempelsson          2027-03-14 10:23:45 CET        BankID           192.168.10.24",
    "Bertil Testsson           2027-03-14 11:02:17 CET        BankID           10.0.4.211",
    "Revisor Påhittad          2027-03-20 09:15:02 CET        BankID           172.16.0.9",
    "",
    "Dokument-ID: 4a1f9c2e-77b3-4d1e-9a0c-5e2d8f6b1a30",
    "Antal sidor: 8",
    "Händelselogg",
    "2027-03-14 10:20:11   Dokumentet skickades för signering",
    "2027-03-20 09:15:02   Dokumentet är signerat av alla parter",
]


def signeringssida(text):
    """En sista sida med signeringstjänstens verifikat: namn, tider, IP-adresser och dokument-id."""
    sidor = _sidor(text)
    sidor.append([sidor[-1][0] + 1, list(SIGNERINGSSIDA)])
    return _text(sidor)

REVISIONSBERATTELSE = [
    "Revisionsberättelse",
    "Till bolagsstämman i det påhittade bolaget",
    "Rapport om årsredovisningen",
    "Uttalanden",
    "Jag har utfört en revision av årsredovisningen. Enligt min uppfattning har årsredovisningen upprättats i",
    "enlighet med årsredovisningslagen och ger en i alla väsentliga avseenden rättvisande bild.",
    "",
    # Rader med belopp och en rubrik som en tabell: ska varken ge rader i rapporten eller larm.
    "Kontrollerade poster                      Not          2026          2025",
    "Efterhängd testpost                                 999 111       111 999",
    "Summa kontrollerade poster                         1 000 000       200 000",
    "",
    "Stockholm den 24 mars 2027",
    "",
    "________________________________",
    "Revisor Påhittad",
    "Auktoriserad revisor",
]


def revisionsberattelse_efter(text):
    """En efterhängd revisionsberättelse på egna sidor efter underskrifterna, med belopp som inte stämmer."""
    sidor = _sidor(text)
    nr = sidor[-1][0]
    sidor.append([nr + 1, list(REVISIONSBERATTELSE[:11])])
    sidor.append([nr + 2, REVISIONSBERATTELSE[11:]])
    return _text(sidor)


def revisionsberattelse_samma_sida(text):
    """Revisionsberättelsen börjar på samma sida som underskrifterna slutar."""
    sidor = _sidor(text)
    sidor[-1][1] += [""] + REVISIONSBERATTELSE
    return _text(sidor)


def revisionsberattelse_och_logg(text):
    """Revisionsberättelse och sist signeringstjänstens logg."""
    return signeringssida(revisionsberattelse_efter(text))


def rubrik_pa_kolumnraden(text):
    """Avsnittsrubriken står på samma rad som kolumnrubrikerna, med årtal i stället för datum, och enheten i
    rubriken ("Resultaträkning (kr)   Not   2026   2025"). Så skriver flera bokslutsprogram, och åren läses då som
    belopp, vilket förut gjorde att rubriken kastades och delen aldrig blev ett eget avsnitt (issue #38)."""
    rader = text.splitlines()
    ut, i = [], 0
    while i < len(rader):
        rad = rader[i]
        if not avsnittstyp(rad.strip()) or _beloppsfalt(rad):
            ut.append(rad)
            i += 1
            continue
        j = i + 1
        while j < len(rader) and not rader[j].strip():
            j += 1
        huvud = tolka_rad(1, 1, rader[j]) if j < len(rader) else None
        if huvud is None or not huvud.falt or not ETIKETT_FORE_RUBRIKER.match(huvud.falt[0].text):
            ut.append(rad)
            i += 1
            continue
        sista, slut_i = huvud, j
        if j + 1 < len(rader) and _bara_arsfalt(rader[j + 1]):
            sista, slut_i = tolka_rad(1, 1, rader[j + 1]), j + 1
        kolumner = [f for f in sista.falt if f is not huvud.falt[0] and f.text != "Not"]
        if not kolumner or not all(DATUM_ELLER_AR.fullmatch(f.text) for f in kolumner):
            ut.append(rad)  # brutet räkenskapsår ("2025/26") skrivs inte om: året skulle byta betydelse
            i += 1
            continue
        enhet = ENHET_I_ETIKETT.search(huvud.falt[0].text)
        ny_rad = rad.strip() + (f" ({enhet.group(1)})" if enhet else "")
        not_ = next((f for f in huvud.falt if f.typ == "period" and f.text == "Not"), None)
        if not_ is not None:
            ny_rad = ny_rad.ljust(not_.slut - 3) + "Not"
        for f in kolumner:
            ny_rad = ny_rad.ljust(f.slut - 4) + ARTAL_I_TEXT.search(f.text).group(0)
        ut.append(ny_rad)
        i = slut_i + 1
    return "\n".join(ut) + "\n"


def _bara_arsfalt(rad):
    """Fortsättningsraden i ett kolumnhuvud som brutits ("2026-01-01–" / "2026-12-31"): bara datum till höger."""
    r = tolka_rad(1, 1, rad)
    return bool(r.falt) and r.falt[0].start > 20 and all(DATUM_ELLER_AR.fullmatch(f.text) for f in r.falt)


EK_TVA_RADER = {"aktiekapital": ("Aktie-", "kapital"), "balanserat": ("Balanserat", "resultat"),
                "balanserat resultat": ("Balanserat", "resultat"), "årets resultat": ("Årets", "resultat"),
                "totalt": ("Totalt eget", "kapital")}


def ek_tva_rader_datum(text):
    """Eget kapital-tabellen som i pilotfilerna i issue #40: kolumnrubrikerna högerställda på två rader utan etikett
    till vänster ("Aktie-" / "kapital", "Totalt eget" / "kapital"), enheten på en egen rad före, och ingång och
    utgång som daterade rader ("Eget kapital 2026-01-01", "Eget kapital 2026-12-31"). Räkenskapsårets datum tas ur
    försättsbladet, så att ett brutet räkenskapsår får sina egna datum."""
    rar = re.search(r"Räkenskapsåret (\d{4}-\d\d-\d\d) – (\d{4}-\d\d-\d\d)", text)
    start, slut = rar.group(1), rar.group(2)
    rader = text.splitlines()
    i = next(i for i, r in enumerate(rader) if avsnittstyp(r.strip()) == "eget_kapital")
    j = next(j for j in range(i + 1, len(rader)) if rader[j].startswith("Belopp vid årets ingång"))
    huvud = [tolka_rad(1, 1, r) for r in rader[i + 1:j] if r.strip()]
    etikett = huvud[0].falt[0].text if ETIKETT_FORE_RUBRIKER.match(huvud[0].falt[0].text) else None
    namn = [f.text for f in huvud[0].falt if f.text != etikett]
    for h in huvud[1:]:  # "Balanserat" / "resultat"
        for f in h.falt:
            k = min(range(len(namn)), key=lambda n: abs(huvud[0].falt[n + (1 if etikett else 0)].slut - f.slut))
            namn[k] = f"{namn[k]} {f.text}"
    kanter = [f.slut for f in tolka_rad(1, 1, rader[j]).falt if f.typ == "belopp"]
    assert len(kanter) == len(namn), (namn, kanter)
    ut = [etikett] if etikett else []
    for n in (0, 1):
        rad = ""
        for kant, k in zip(kanter, namn):
            del_ = EK_TVA_RADER[k.lower()][n]
            rad = rad.ljust(kant - len(del_)) + del_
        ut.append(rad)
    tabell = []
    for r in rader[j:]:
        if not r.strip() or avsnittstyp(r.strip()):
            break
        # Lika långa namn: beloppen står kvar i sina kolumner.
        tabell.append(r.replace("Belopp vid årets ingång", f"Eget kapital {start}", 1)
                      .replace("Belopp vid årets utgång", f"Eget kapital {slut}", 1))
    return "\n".join(rader[:i + 1] + ut + tabell + rader[j + len(tabell):]) + "\n"


VARIANTER = {
    "kolumnskift": lambda t: kolumnskift(t, "EGET KAPITAL OCH SKULDER", 7),
    "summaindrag": summaindrag,
    "summaindrag_58": lambda t: summaindrag(t, 58),
    "summaindrag_grupper": summaindrag_grupper,
    "jitter": jitter,
    "utan_minus": utan_minus,
    "parentes": parentes_for_minus,
    "utan_notkolumn": utan_notkolumn,
    "radbrytning": lambda t: radbryt(t, "Av- och nedskrivningar av materiella och immateriella anläggningstillgångar", 5),
    "versaler": versaler,
    "stampel": stampel,
    "sidbrytning": sidbrytning,
    "tankstreck": tankstreck,
    "smala_mellanslag": smala_mellanslag,
    "utan_tusental": utan_tusental,
    "tusentalspunkt": tusentalspunkt,
    "typografiskt_minus": typografiskt_minus,
    "sidfot": sidfot,
    "sidfot_oneflow": lambda t: sidfot(t, "Oneflow ID 4512397                     Sida {n} / {antal}"),
    "signeringssida": signeringssida,
    "revisionsberattelse_efter": revisionsberattelse_efter,
    "revisionsberattelse_samma_sida": revisionsberattelse_samma_sida,
    "revisionsberattelse_och_logg": revisionsberattelse_och_logg,
    "sidhuvud": sidhuvud,
    "sidhuvud_tva_rader": sidhuvud_tva_rader,
    "rubrik_pa_kolumnraden": rubrik_pa_kolumnraden,
    "ek_tva_rader_datum": ek_tva_rader_datum,
}


def plantera(text, etikett, kolumn, andring, forekomst=1):
    """Ändra beloppet i kolumnen (0 = årets, 1 = jämförelseåret) på raden som börjar med etikett. Beloppet skrivs
    med samma högerkant. Returnerar (ny text, nytt belopp)."""
    ut, sett, nytt = [], 0, None
    for rad in text.splitlines():
        if rad.strip().startswith(etikett) and nytt is None:
            sett += 1
            if sett == forekomst:
                falt = [f for f in _beloppsfalt(rad) if f.typ == "belopp"]
                if len(falt) >= 3 and re.fullmatch(r"\d{1,2}", falt[0].text):
                    falt = falt[1:]  # notnumret
                f = falt[kolumn]
                nytt = f.varde + andring
                s = formatera(nytt)
                bredd = f.slut - f.start
                start = f.slut - max(len(s), bredd)
                rad = rad[:start] + s.rjust(max(len(s), bredd)) + rad[f.slut:]
        ut.append(rad)
    if nytt is None:
        raise ValueError(f"hittar inte {etikett!r}")
    return "\n".join(ut) + "\n", nytt
