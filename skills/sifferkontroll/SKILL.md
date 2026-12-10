---
name: sifferkontroll
description: "Sifferkontroll av en svensk årsredovisning (pdf eller Excel-utkast, K2 eller K3): prickar av summor, balans, årets resultat, eget kapital, noter mot RR/BR, flerårsöversikt, resultatdisposition, belopp i förvaltningsberättelsens text och jämförelsetal mot fjolårets årsredovisning, och skriver en Excel-rapport där varje belopp är grönt, blårandigt (bara i summa), rött eller grått. Kod räknar, aldrig AI. Triggers: 'pricka av årsredovisningen', 'sifferkontroll', 'stäm av siffrorna i årsredovisningen', 'stämmer summorna', 'kontrollera jämförelsetalen mot fjolåret', /sifferkontroll. Inte för: textgranskning, regelkontroller mot K2/K3/ÅRL, checklistor, revisionsuppfattning."
---

# Sifferkontroll av årsredovisning

Du startar en färdig, deterministisk kontroll och visar resultatet. Du räknar aldrig själv, ändrar aldrig ett
belopp och bedömer aldrig om årsredovisningen är korrekt. Allt räknas av Python-paketet i pluginet.

## Innan körningen

- En kunds årsredovisning är opublicerat klientmaterial. Följ byråns AI-policy (skillen `accru-ai-policy-gate` om
  den finns) innan du kör på en verklig årsredovisning. Den prövas en gång per konversation.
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

Så går körningen fort (issue #73):
- Kör skriptet så snart filerna är kända. Öppna, lista eller förhandsgranska inte filerna först, och pröva inte
  Python eller paketen i förväg: skriptet säger själv vad som saknas (slutkod 4).
- Utskriften är hela underlaget för svaret. Öppna inte rapporten, läs inte JSON-filer och kör inte programmet igen
  för att kontrollera: programmet har räknat allt och skrivit rapporten.
- Skriv inga mellanrapporter i chatten utöver beskedet om skannade sidor nedan. Visa resultatet i ett svar.

Rapporten heter `<namn>_sifferkontroll_UTKAST.xlsx`. I Claude Code hamnar den bredvid årets fil; i Claude Chat i
`/mnt/user-data/outputs`, så att användaren kan ladda ner den. Utskriftens sista rad säger var. Ange
`--rapport <fil.xlsx>` för en annan plats.

Slutkoder: 0 inga avvikelser, 1 minst en avvikelse (också när jämförelsen med fjolåret uteblev), 3 filen gick inte
att läsa (skälet skrivs ut), 4 Python, ett paket eller sifferkontrollens programkod saknas (skriptet skriver vad som
behövs), 5 skannade sidor behöver läsas av (nedan), 6 klart och inga avvikelser men utan jämförelse med fjolåret
(skannad fjolårsfil som inte lästes av, se nedan). Rapporten är skriven vid 0, 1 och 6. Fråga innan du installerar något på användarens dator; i Chats körmiljö får du installera `pypdf`,
`openpyxl` och `Pillow` med pip.

## Skannad fjolårsfil (slutkod 6)

Fjolårets fil från Bolagsverket är ofta inskannat papper, och en fil där textlagret bara är en signeringsstämpel
räknas också som skannad. Skriptet läser då inte av den av sig självt. Det kör årets kontroller, skriver rapporten
och säger i utskriften och i rapporten att fjolårets fil är skannad, hur många sidor det är och att jämförelsen
med fjolåret (S8) inte gjordes. Beloppen i jämförelsekolumnen är inte kontrollerade mot fjolåret: de blir varken
gröna eller avvikelser av det.

Avläsningen är ett val som användaren gör. Visa resultatet av årets kontroller först. Berätta sedan att S8 uteblev
och **fråga användaren** om fjolårets sidor ska läsas av (antalet står i utskriften; varje sida läses två gånger,
vilket tar tid). Starta aldrig avläsningen utan svar. Säger användaren ja, kör samma kommando med `--avlas-fjolar`
och följ avsnittet nedan (slutkod 5); när läsningarna finns ger samma kommando hela kontrollen med S8. Säger
användaren nej, är körningen klar. Be gärna om en pdf från bokslutsprogrammet för fjolåret om de har den.

## Skannade sidor (slutkod 5)

En skannad årsredovisning (till exempel från Bolagsverket) har sidor som bara är bilder. Skriptet har då tagit ut
sidbilderna och skrivit ut mappen, sidorna och vilka filer som ska skrivas. Säg kort till användaren att sidorna är
skannade och läses av två gånger, och att ett belopp bara används när båda läsningarna är lika.

1. Läs `instruktion` i `uppdrag.json` i mappen. Följ den exakt.
2. Läs av varje sida **två gånger, oberoende av varandra**:
   - Kan du starta underagenter: en underagent per läsning (A och B för varje sida), alla samtidigt. Varje underagent
     får bara sökvägen till sidbilden, instruktionen och filen den ska skriva, aldrig den andra läsningen.
   - Annars: läsning A ur hela sidbilden (`sidaNN.png`), och skriv filen. Läsning B ur de två inzoomade halvorna
     (`sidaNN_ovre.png`, `sidaNN_nedre.png`) utan att öppna eller titta tillbaka på läsning A.
3. Skriv varje läsning till filen som utskriften anger (`sidaNN_A.txt`, `sidaNN_B.txt` i samma mapp).
4. Kör samma kommando igen.

Regler för avläsningen:
- Skriv av det som står. Räkna aldrig, rätta aldrig ett belopp så att en summa går ihop, och fyll aldrig i något
  som inte syns. Ett belopp du inte kan läsa säkert skrivs `[?]`.
- Ändra aldrig en läsning efter att du har sett den andra läsningen eller resultatet av kontrollen. Att två
  läsningar skiljer sig är information, inte ett fel som ska rättas: koden markerar beloppet som osäkert.
- Avviker en kontroll på en skannad sida, redovisa det som andra avvikelser. Användaren kan jämföra med sidbilden.

## Visa resultatet

Svara kort, på svenska och utan teknisk jargong:

1. Bolag och räkenskapsår, och om jämförelsetalen kontrollerades mot fjolåret (annars varför inte).
2. Antal belopp: hur många som är prövade och stämmer, hur många som är bara i summa, hur många som avvek och hur
   många som inte kunde kontrolleras. Bara i summa betyder att beloppet ingår i en summa som stämmer men inte är
   prövat mot något annat; säg aldrig att de beloppen stämmer eller är kontrollerade.
3. Varje avvikelse som den står i utskriften: var (sida), vad, beloppet som står, det beräknade och differensen.
   Hitta inte på förklaringar till varför det avviker.
4. Det som inte kunde kontrolleras, med skälet från utskriften.
5. Rapporten (sökvägen i Code; i Chat som fil att ladda ner), och att den är ett utkast till underlag för den ansvariga medarbetaren. Den intygar
   inte att årsredovisningen är korrekt och bildar ingen revisionsuppfattning.

Ta bara med siffror som står i utskriften. Räkna inte om, avrunda inte och dra inga slutsatser om vilket belopp som
är rätt. Frågar användaren varför något avviker: hänvisa till kommentaren på beloppet i rapporten och till
årsredovisningen; den ansvariga medarbetaren avgör.

Med slutkod 3: säg vad som inte gick att läsa och be om en annan fil (pdf:en från bokslutsprogrammet, Excel-utkastet
eller en ny skanning).
