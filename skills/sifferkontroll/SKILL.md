---
name: sifferkontroll
description: "Sifferkontroll av en svensk årsredovisning (pdf eller Excel-utkast, K2 eller K3): prickar av summor, balans, årets resultat, eget kapital, noter mot RR/BR, flerårsöversikt, resultatdisposition och jämförelsetal mot fjolårets årsredovisning, och skriver en Excel-rapport där varje belopp är grönt, rött eller grått. Kod räknar, aldrig AI. Triggers: 'pricka av årsredovisningen', 'sifferkontroll', 'stäm av siffrorna i årsredovisningen', 'stämmer summorna', 'kontrollera jämförelsetalen mot fjolåret', /sifferkontroll. Inte för: textgranskning, regelkontroller mot K2/K3/ÅRL, checklistor, revisionsuppfattning."
---

# Sifferkontroll av årsredovisning

Du startar en färdig, deterministisk kontroll och visar resultatet. Du räknar aldrig själv, ändrar aldrig ett
belopp och bedömer aldrig om årsredovisningen är korrekt. Allt räknas av Python-paketet i pluginet.

## Innan körningen

- En kunds årsredovisning är opublicerat klientmaterial. Följ byråns AI-policy (skillen `accru-ai-policy-gate` om
  den finns) innan du kör på en verklig årsredovisning.
- Ta reda på **årets fil** (pdf eller xlsx) och, om den finns, **fjolårets årsredovisning** för kontrollen av
  jämförelsetalen. Fråga efter fjolårets fil om användaren inte nämnt den, men kör utan om de inte har den.
- Lägg aldrig kunders filer eller rapporter i ett git-repo.

## Körningen

Kör skriptet, med citattecken runt sökvägarna:

```
python "${CLAUDE_PLUGIN_ROOT}/skills/sifferkontroll/scripts/kor.py" "<årets fil>" --fjolar "<fjolårets fil>"
```

Är `${CLAUDE_PLUGIN_ROOT}` inte ersatt med en sökväg, kör `scripts/kor.py` i den här skillens mapp. Utan `--fjolar`
om fjolårets fil saknas. Finns inte `python`, prova `py -3`.

Rapporten heter `<namn>_sifferkontroll_UTKAST.xlsx`. I Claude Code hamnar den bredvid årets fil; i Claude Chat i
`/mnt/user-data/outputs`, så att användaren kan ladda ner den. Utskriftens sista rad säger var. Ange
`--rapport <fil.xlsx>` för en annan plats.

Slutkoder: 0 inga avvikelser, 1 minst en avvikelse, 3 filen gick inte att läsa (skälet skrivs ut), 4 Python, ett
paket eller sifferkontrollens programkod saknas (skriptet skriver vad som behövs). Fråga innan du installerar något
på användarens dator; i Chats körmiljö får du installera `pypdf` och `openpyxl` med pip.

## Visa resultatet

Svara kort, på svenska och utan teknisk jargong:

1. Bolag och räkenskapsår, och om jämförelsetalen kontrollerades mot fjolåret.
2. Antal belopp, hur många som prickades av, avvek och inte kunde kontrolleras.
3. Varje avvikelse som den står i utskriften: var (sida), vad, beloppet som står, det beräknade och differensen.
   Hitta inte på förklaringar till varför det avviker.
4. Det som inte kunde kontrolleras, med skälet från utskriften.
5. Rapporten (sökvägen i Code; i Chat som fil att ladda ner), och att den är ett utkast till underlag för den ansvariga medarbetaren. Den intygar
   inte att årsredovisningen är korrekt och bildar ingen revisionsuppfattning.

Ta bara med siffror som står i utskriften. Räkna inte om, avrunda inte och dra inga slutsatser om vilket belopp som
är rätt. Frågar användaren varför något avviker: hänvisa till kommentaren på beloppet i rapporten och till
årsredovisningen; den ansvariga medarbetaren avgör.

Med slutkod 3: säg vad som inte gick att läsa. Skannade pdf:er (bara bild) kan inte läsas i version 1; be om pdf:en
från bokslutsprogrammet eller Excel-utkastet.
