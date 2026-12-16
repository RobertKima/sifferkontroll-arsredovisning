"""Kör sifferkontrollen på en årsredovisning.

Användning:
    python -m sifferkontroll <årsredovisning.pdf|.xlsx|.txt> [--fjolar <fjolårets årsredovisning>]
                             [--utan-avlasning-fjolar] [--rapport rapport.xlsx] [--avlasning <mapp>]
                             [--dokument dokument.json] [--ut kontroller.json] [--notnummer-gront]

Har en pdf skannade sidor läses de av först (avlasning.py): körningen tar ut sidbilderna, skriver vilka läsningar
som behövs och slutar med slutkod 5. När läsningarna finns ger samma kommando kontrollen.

Är fjolårets fil skannad (eller har bara en signeringsstämpel i textlagret) läses den av som årets (issue #94). Är
årets fil klar körs årets kontroller ändå direkt och rapporten skrivs, med S8 som "kan inte kontrolleras" tills
fjolårets sidor är avlästa; slutkoden är 5 så länge läsningar återstår. Med --utan-avlasning-fjolar (användaren vill
inte läsa av fjolåret) uteblir S8 med ett skäl och inga sidbilder tas ut (issue #42).

Läsningarna lämnas in genom att filerna skrivs och kommandot körs: varje körning låser de läsningar som finns
(avlasning.ta_emot). Läsning B av en sida lämnas ut och tas emot först när läsning A av sidan är låst.

Rapporten, dokumentet, kontrollerna och avläsningsmappen skrivs aldrig inuti ett git-repo (slutkod 7), så att en
kunds årsredovisning inte kan hamna i en commit.

Slutkod 0: inga avvikelser. 1: minst en avvikelse. 3: filen gick inte att läsa (orsaken skrivs ut). 5: skannade
sidor behöver läsas av (vilka och hur skrivs ut; återstår bara fjolårets sidor är rapporten utan S8 redan skriven).
6: klart och inga avvikelser, men utan jämförelse med fjolåret (fjolårets fil är skannad och
--utan-avlasning-fjolar angavs). 7: en spärr stoppade körningen (en inlämnad läsning har ändrats, eller
en utfil skulle hamna i ett git-repo); vad som hänt och vad som ska göras skrivs ut. Avviker något ges 1 också när
jämförelsen uteblev.
"""
import argparse
import json
import sys
from pathlib import Path

from . import avlasning, kontroller, rapport
from .belopp import formatera
from .inlasning import LasFel, las
from .konvertering import konvertera
from .konvertering.underskrifter import avbryt


def _tal(k, falt):
    """Beloppet som det står; procent och nyckeltal med en decimal."""
    return formatera(k.get(falt), 1 if isinstance(k.get("angivet"), float) else None)


def _var(k):
    return f"sida {k['sida']}" if k.get("sida") else "fjolårets årsredovisning" if k.get("fjolar") else "dokumentet"


def sammanfattning(dok, res):
    s = res["sammanfattning"]
    rader = [f"{Path(dok['kalla']).name}: {dok.get('bolag') or 'okänt bolag'}"
             f"{', ' + dok['orgnr'] if dok.get('orgnr') else ''}"
             f"{', räkenskapsår ' + rapport.rakenskapsar_text(dok['rakenskapsar']) if dok.get('rakenskapsar') else ''}"]
    for lag in dok.get("lagningar", []):
        rader.append(lag)
    if res.get("fjolar"):
        rader.append(f"Jämförelsetalen kontrolleras mot {Path(res['fjolar']).name}.")
    if res.get("fjolar_ej_last"):
        rader.append(f"OBS: {res['fjolar_ej_last']}")
    if dok.get("avbrott"):
        rader.append(dok["avbrott"]["text"])
    for anm in res.get("anmarkningar", []):
        rader.append(f"Att notera: {anm}.")
    rader.append(f"Belopp: {s['belopp_totalt']}, prövade och stämmer {s['belopp_provade']}, bara i summa "
                 f"{s['belopp_bara_i_summa']} (avprickade tillsammans {s['belopp_avprickade']}), avviker "
                 f"{s['belopp_avviker']}, ej kontrollerade {s['belopp_ej_kontrollerade']}.")
    if "notnummer_totalt" in s:
        rader.append(f"PROTOTYP (issue #64): notnumret är grönt på {s['notnummer_garna']} av {s['notnummer_totalt']} "
                     f"rader med not; {s['belopp_notkopplade']} belopp prövades bara mot en not och är ofärgade.")
    if s.get("belopp_bara_i_summa"):
        rader.append("Bara i summa: beloppet ingår i en summa som stämmer men är inte prövat mot något annat.")
    for k in res["kontroller"]:
        if k["status"] == "avviker":
            kol = k.get("kolumnnamn") or ("kolumn " + str(k["kolumn"] + 1) if k.get("kolumn") is not None else "")
            if k.get("beraknat") is None and k.get("orsak"):  # till exempel en not som saknas
                rader.append(f"  AVVIKER {k['kontroll']} {_var(k)}: {k['text']} ({kol}): {k['orsak']}")
                continue
            rader.append(f"  AVVIKER {k['kontroll']} {_var(k)}: {k['text']} ({kol})"
                         f" står {_tal(k, 'angivet')}, beräknat {_tal(k, 'beraknat')}"
                         f" (differens {_tal(k, 'differens')})")
    for k in res["kontroller"]:
        if k["status"] == "kan_ej_kontrolleras":
            kol = f" ({k['kolumnnamn']})" if k.get("kolumnnamn") else ""
            rader.append(f"  KAN EJ KONTROLLERAS {k['kontroll']} {_var(k)}: {k['text']}{kol}: {k.get('orsak')}")
    for v in dok.get("varningar", []):
        rader.append(f"  VARNING sida {v['sida']}: {v['text']}")
    return "\n".join(rader)


def git_repo(sokvag):
    """Mappen med .git som sökvägen ligger i, eller None."""
    p = Path(sokvag).resolve()
    for mapp in [p] + list(p.parents):
        if (mapp / ".git").exists():
            return mapp
    return None


def _dokument(fil, bas, saknas, hoppa_over=None, meddelanden=None, mapptillagg=""):
    """dokument/1 för filen. Har den skannade sidor utan färdig avläsning läggs de till i saknas och None returneras.
    hoppa_over (en lista): skannad fil som inte ska läsas av; den läggs i listan i stället för i saknas.
    mapptillagg läggs till i namnet på avläsningsmappen (när årets och fjolårets fil heter lika)."""
    inl = avbryt(las(fil))  # sidor efter underskrifterna läses och avläses inte
    if not inl.skannade_sidor:
        return konvertera(inl)
    if hoppa_over is not None:
        hoppa_over.append((fil, len(inl.skannade_sidor)))
        return None
    mapp = avlasning.mapp_for(fil, bas, mapptillagg)
    repo = git_repo(mapp)
    if repo is not None:
        raise Spard(f"Sidbilderna och läsningarna av {Path(fil).name} skulle hamna i git-repot {repo}. En kunds "
                    "årsredovisning får inte ligga i ett git-repo. Kör igen med --avlasning <mapp> utanför repot.")
    upp = avlasning.forbered(inl, mapp)
    medd = avlasning.ta_emot(upp, mapp)  # låser läsningarna; B tas bara emot när A redan är låst
    if meddelanden is not None:
        meddelanden.extend(f"{Path(fil).name}: {m}" for m in medd)
    kvar = avlasning.saknade(upp, mapp, inl)
    if kvar:
        saknas.append((fil, mapp, upp, kvar))
        return None
    return avlasning.konvertera_med_avlasning(inl, mapp)


class Spard(Exception):
    """En spärr stoppade körningen (slutkod 7)."""


def _skannade(saknas):
    rader = []
    for fil, mapp, upp, kvar in saknas:
        sidor = sorted({s for s, _, _ in kvar})
        rader.append(f"SKANNADE SIDOR: {Path(fil).name} har {len(sidor)} skannade sidor som måste läsas av innan "
                     "kontrollen kan köras.")
        rader.append(f"Mapp: {mapp.resolve()}")
        rader.append("Varje sida läses av två gånger, oberoende av varandra, enligt \"instruktion\" i uppdrag.json i "
                     "mappen. Läsning A görs ur hela sidbilden, läsning B ur de två inzoomade halvorna. Programmet tar "
                     "emot läsning B av en sida först när läsning A av sidan är inlämnad: skriv läsningarna nedan "
                     "(i samma mapp) och kör kommandot igen, så lämnas de in och låses och nästa läsningar visas. "
                     "Läs sidorna i ordning och kör kommandot igen när underskrifterna är avlästa: sidorna efter dem "
                     "behöver inte läsas av.")
        bild = {s["sida"]: s for s in upp["sidor"]}
        for sida, x, p in kvar:
            b = bild[sida]
            kalla = b["bild"] if x == "A" else " och ".join(b["halvor"])
            rader.append(f"  sida {sida}: läsning {x} ur {kalla} -> {p.name}")
        for f in upp["fel"]:
            rader.append(f"  sida {f['sida']}: sidbilden kunde inte tas ut ({f['orsak']}); sidan kontrolleras inte.")
    rader.append("Kör sedan samma kommando igen.")
    return "\n".join(rader)


def _fjolar_ej_last(fil, antal):
    return (f"Fjolårets fil är skannad och har inte lästs av ({Path(fil).name}, {antal} sidor). Jämförelsen med "
            "fjolåret (S8) gjordes inte och jämförelsetalen är inte kontrollerade mot fjolåret. Vill du läsa av "
            "fjolårets sidor (två läsningar per sida), kör samma kommando utan --utan-avlasning-fjolar")


def _fjolar_avlases(fil, kvar):
    sidor = len({s for s, _, _ in kvar})
    return (f"Fjolårets fil är skannad och avläsningen av den är inte klar ({Path(fil).name}, {sidor} sidor kvar att "
            "läsa av). Jämförelsen med fjolåret (S8) är inte gjord än och jämförelsetalen är inte kontrollerade mot "
            "fjolåret. Den görs när fjolårets sidor är avlästa")


def _skriv(a, dok, res):
    if a.dokument:
        Path(a.dokument).write_text(json.dumps(dok, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.ut:
        Path(a.ut).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.rapport:
        rapport.skriv(dok, res, a.rapport)


def _utfiler_i_git(a):
    for namn, fil in (("rapporten", a.rapport), ("dokumentet", a.dokument), ("kontrollerna", a.ut)):
        repo = git_repo(fil) if fil else None
        if repo is not None:
            return (f"Spärr: {namn} ({fil}) skulle hamna i git-repot {repo}. En kunds årsredovisning och rapporter "
                    "om den får inte ligga i ett git-repo. Ange en plats utanför repot (till exempel --rapport "
                    "<mapp utanför repot>/rapport.xlsx).")
    return None


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="sifferkontroll", description="Sifferkontroll av en årsredovisning.")
    ap.add_argument("fil")
    ap.add_argument("--fjolar", help="fjolårets årsredovisning, för kontrollen av jämförelsetalen (S8)")
    ap.add_argument("--utan-avlasning-fjolar", action="store_true",
                    help="läs inte av fjolårets skannade sidor; jämförelsen med fjolåret (S8) uteblir då")
    ap.add_argument("--avlas-fjolar", action="store_true", help=argparse.SUPPRESS)  # standard sedan issue #94
    ap.add_argument("--notnummer-gront", action="store_true",
                    help="PROTOTYP (issue #64, inte beslutat): notnumret blir grönt när noten stämmer med posten i "
                         "resultat- eller balansräkningen, i stället för beloppet. Av som standard")
    ap.add_argument("--rapport", help="skriv Excel-rapporten (utkast) hit")
    ap.add_argument("--avlasning", help="mapp för avläsningen av skannade sidor (standard: filens egen mapp)")
    ap.add_argument("--dokument", help="skriv det konverterade dokumentet (dokument/1) hit")
    ap.add_argument("--ut", help="skriv kontrollerna (kontroller/1) hit")
    a = ap.parse_args(argv)
    spard = _utfiler_i_git(a)
    if spard:
        print(spard)
        return 7
    meddelanden = []
    try:
        saknas = []
        dok = _dokument(a.fil, a.avlasning, saknas, meddelanden=meddelanden)
        hoppad = []
        # Samma filnamn i två mappar ger annars samma avläsningsmapp, och den ena filen rensar den andras läsningar.
        lika_namn = bool(a.fjolar) and Path(a.fil).stem.casefold() == Path(a.fjolar).stem.casefold()
        fjol = (_dokument(a.fjolar, a.avlasning, saknas, hoppad if a.utan_avlasning_fjolar else None, meddelanden,
                          "_fjolar" if lika_namn else "")
                if a.fjolar else None)
    except LasFel as e:
        print(f"Filen går inte att läsa ({e.kod}): {e.text}")
        return 3
    except Spard as e:
        print(f"Spärr: {e}")
        return 7
    except avlasning.AvlasningStoppad as e:
        print(f"Spärr: {e.text}")
        return 7
    for m in meddelanden:
        print(f"AVLÄSNING: {m}")
    if saknas:
        if dok is not None:
            # Bara fjolårets sidor återstår (issue #94): årets kontroller körs nu och rapporten skrivs utan S8, så att
            # ett resultat finns medan fjolåret läses av. Avläsningen fortsätter utan att någon behöver be om den.
            skal = _fjolar_avlases(saknas[0][0], saknas[0][3])
            res = kontroller.kor(dok, fjolar=None, fjolar_skal=skal, notnummer_gront=a.notnummer_gront)
            _skriv(a, dok, res)
            s = res["sammanfattning"]
            print(f"Årets kontroller är körda utan jämförelse med fjolåret: {s['belopp_avprickade']} av "
                  f"{s['belopp_totalt']} belopp avprickade, {s['belopp_avviker']} avviker."
                  + (f" Rapport utan S8 (preliminär): {Path(a.rapport).resolve()}" if a.rapport else "")
                  + " Hela resultatet, med jämförelsen, visas när fjolårets sidor är avlästa.")
        print(_skannade(saknas))
        return 5
    skal = _fjolar_ej_last(*hoppad[0]) if hoppad else None
    res = kontroller.kor(dok, fjolar=fjol, fjolar_skal=skal, notnummer_gront=a.notnummer_gront)
    _skriv(a, dok, res)
    print(sammanfattning(dok, res))
    if a.rapport:
        print(f"Rapport (utkast): {Path(a.rapport).resolve()}")
    if res["sammanfattning"]["avvikelser"]:
        return 1
    return 6 if skal else 0


if __name__ == "__main__":
    sys.exit(main())
