"""AI-kommentarer på avvikelser (tillval, --ai-kommentar; beslutat 2026-12-16).

En avvikelse kan bero på hur årsredovisningen är uppställd och inte på ett fel i den, till exempel en not som visar
en skuld före och efter ett avdrag. Med --ai-kommentar får den som kör skillen (en AI-modell) läsa sidan och skriva
en mening om den troliga orsaken bredvid avvikelsen. Koden gör tre saker och inget annat:

1. skriver ett uppdrag (`<rapport>_ai_uppdrag.json`) med avvikelserna som saknar kommentar;
2. läser kommentarerna (`<rapport>_ai_kommentarer.json`) och fäster dem på sina avvikelser;
3. visar dem i rapporten och utskriften, märkta som AI och som inte prövade.

Princip 3 gäller som förut för allt som räknas: en kommentar ändrar aldrig en status, ett belopp eller ett antal.
En avvikelse är röd med och utan kommentar, och slutkoden är densamma. Det är den ansvariga medarbetaren som avgör.

En kommentar hör till en avvikelse genom ett id som räknas ur filens innehåll och avvikelsens kontroll, plats och
belopp. Ändras årsredovisningen eller avvikelsen passar id:t inte längre, och kommentaren tas inte med.
"""
import hashlib
import json
from pathlib import Path

MAXLANGD = 400
MARKNING = "AI-kommentar (skriven av AI, inte prövad; ändrar inte resultatet)"
FALT = ("kontroll", "avsnitt", "tabell", "rad", "kolumn", "text", "angivet", "beraknat", "differens")

INSTRUKTION = (
    "Läs sidan i årsredovisningen för varje avvikelse nedan och skriv EN mening om den troligaste orsaken till att "
    "kontrollen avviker, till exempel hur noten är uppställd eller vilka rader som hör ihop. Skriv bara det som "
    "står på sidan, och ange gärna beloppen som de står. Räkna inte om kontrollen och ändra inget. Skriv inte att "
    "årsredovisningen är rätt eller fel, och inte att avvikelsen kan bortses från: den ansvariga medarbetaren avgör. "
    "Ser du ingen trolig orsak på sidan, skriv 'Ingen trolig orsak hittad på sidan.' Högst "
    f"{MAXLANGD} tecken per kommentar, på en rad. Skriv svaret till filen i 'svarsfil' som JSON: "
    '{"kommentarer": [{"id": "<avvikelsens id>", "kommentar": "<en mening>"}]}. Kör sedan samma kommando igen.')


def filhash(sokvag):
    return hashlib.sha256(Path(sokvag).read_bytes()).hexdigest()


def nyckel(k, kalla):
    """Avvikelsens id: ändras filen, platsen eller beloppen blir id:t ett annat."""
    underlag = json.dumps([kalla] + [k.get(f) for f in FALT], ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(underlag.encode("utf-8")).hexdigest()[:12]


def filer(rapport):
    """(uppdragsfilen, kommentarsfilen) bredvid rapporten."""
    r = Path(rapport)
    return r.with_name(r.stem + "_ai_uppdrag.json"), r.with_name(r.stem + "_ai_kommentarer.json")


def _avvikelser(res):
    return [k for k in res["kontroller"] if k["status"] == "avviker"]


def las(sokvag, res, kalla):
    """Fäster kommentarerna i filen på sina avvikelser (fältet ai_kommentar). Returnerar skälen till de kommentarer
    som inte togs med. Inget annat i resultatet ändras."""
    sokvag = Path(sokvag)
    if not sokvag.is_file():
        return []
    try:
        data = json.loads(sokvag.read_text(encoding="utf-8"))
        poster = data["kommentarer"]
        assert isinstance(poster, list)
    except (ValueError, KeyError, TypeError, AssertionError):
        return [f'{sokvag.name} går inte att läsa som {{"kommentarer": [{{"id": ..., "kommentar": ...}}]}}']
    per_id = {nyckel(k, kalla): k for k in _avvikelser(res)}
    avvisade = []
    for p in poster:
        ident, text = (p.get("id"), p.get("kommentar")) if isinstance(p, dict) else (None, None)
        if not isinstance(text, str) or not " ".join(text.split()):
            avvisade.append(f"kommentaren för {ident} är tom")
            continue
        text = " ".join(text.split())
        if ident not in per_id:
            avvisade.append(f"id {ident} hör inte till någon avvikelse i den här körningen")
        elif len(text) > MAXLANGD:
            avvisade.append(f"kommentaren för {ident} är längre än {MAXLANGD} tecken")
        else:
            per_id[ident]["ai_kommentar"] = text
    return avvisade


def uppdrag(dok, res, kalla, svarsfil, beskriv):
    """Uppdraget för avvikelserna som saknar kommentar, eller None när ingen saknar. beskriv(k) är rapportens
    förklaring av avvikelsen."""
    kvar = [k for k in _avvikelser(res) if not k.get("ai_kommentar")]
    if not kvar:
        return None
    return {"schema": "ai-kommentar/1", "instruktion": INSTRUKTION, "arsredovisning": dok["kalla"],
            "svarsfil": str(svarsfil),
            "avvikelser": [{"id": nyckel(k, kalla), "sida": k.get("sida"), "kontroll": k["kontroll"],
                            "kolumn": k.get("kolumnnamn"), "forklaring": beskriv(k)} for k in kvar]}


def hantera(dok, res, arets_fil, rapport, beskriv):
    """Läser kommentarerna som finns och skriver uppdraget för dem som saknas. Returnerar raderna att skriva ut."""
    uppdragsfil, svarsfil = filer(rapport)
    if not _avvikelser(res):
        return []
    kalla = filhash(arets_fil)
    rader = [f"AI-KOMMENTAR: togs inte med: {skal}." for skal in las(svarsfil, res, kalla)]
    u = uppdrag(dok, res, kalla, svarsfil, beskriv)
    if u is None:
        if uppdragsfil.exists():
            uppdragsfil.unlink()
        return rader
    uppdragsfil.parent.mkdir(parents=True, exist_ok=True)
    uppdragsfil.write_text(json.dumps(u, ensure_ascii=False, indent=1), encoding="utf-8")
    rader.append(f"AI-KOMMENTAR: {len(u['avvikelser'])} avvikelser saknar kommentar. Läs {uppdragsfil}, skriv "
                 f"{svarsfil} och kör samma kommando igen. Resultatet ovan ändras inte av kommentarerna.")
    return rader
