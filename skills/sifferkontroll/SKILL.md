---
name: sifferkontroll
description: "Sifferkontroll av en svensk årsredovisning (pdf eller Excel-utkast, K2 eller K3): prickar av summor, balans, årets resultat, eget kapital, noter mot RR/BR, flerårsöversikt, resultatdisposition, belopp i förvaltningsberättelsens text och jämförelsetal mot fjolårets årsredovisning, och skriver en Excel-rapport där varje belopp är grönt, blårandigt (bara i summa), rött eller grått. Kod räknar, aldrig AI. Triggers: 'pricka av årsredovisningen', 'sifferkontroll', 'stäm av siffrorna i årsredovisningen', 'stämmer summorna', 'kontrollera jämförelsetalen mot fjolåret', /sifferkontroll. Inte för: textgranskning, regelkontroller mot K2/K3/ÅRL, checklistor, revisionsuppfattning."
---

# Sifferkontroll av årsredovisning

Du startar en färdig, deterministisk kontroll och visar resultatet. Allt räknas av Python-paketet i pluginet; i
svaret återger du utskriften. Frågar användaren om en summa eller ett belopp: hänvisa till utskriften och rapporten,
och säg att det är den ansvariga medarbetaren som bedömer om årsredovisningen är korrekt.

Programmet stoppar det som inte får ske: det tar emot läsning B av en skannad sida först när läsning A är inlämnad,
låser inlämnade läsningar och skriver aldrig rapporter eller sidbilder i ett git-repo. Det som står kvar som regler
nedan gäller samtalet med användaren och själva läsandet av en bild, som programmet inte ser.

## Innan körningen

- En kunds årsredovisning är opublicerat klientmaterial. Följ byråns AI-policy (skillen `accru-ai-policy-gate` om
  den finns) innan du kör på en verklig årsredovisning. Den prövas en gång per konversation.
- Ta reda på **årets fil** (pdf eller xlsx) och, om den finns, **fjolårets årsredovisning** för kontrollen av
  jämförelsetalen. Fråga efter fjolårets fil om användaren inte nämnt den, men kör utan om de inte har den.
- Kunders filer och rapporter hör inte hemma i ett git-repo. Programmet vägrar skriva rapporten, dokumentet och
  sidbilderna i ett git-repo (slutkod 7); välj då en mapp utanför repot med `--rapport` och `--avlasning`.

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
att läsa eller läsas av (skälet skrivs ut, ingen rapport), 4 Python, ett paket eller sifferkontrollens programkod saknas (skriptet skriver vad som
behövs), 5 skannade sidor behöver läsas av (nedan), 6 klart och inga avvikelser men utan jämförelse med fjolåret
(användaren ville inte att den skannade fjolårsfilen läses av, se nedan), 7 en spärr stoppade körningen (nedan).
Rapporten är skriven vid 0, 1 och 6, aldrig vid 3 eller 5.

Saknas ett paket (slutkod 4): i Chats körmiljö installerar du `pypdf`, `openpyxl` och `Pillow` med pip. På
användarens egen dator frågar du först, med kommandot som skriptet skrev ut; säger användaren nej, säg att
kontrollen inte kan köras utan paketen.

## Skannad fjolårsfil

Fjolårets fil från Bolagsverket är ofta inskannat papper, och en fil där textlagret bara är en signeringsrad räknas
också som skannad. Skriptet läser då av fjolårets sidor på samma sätt som årets, och avläsningen startar direkt
(slutkod 5, nedan). Fråga inte användaren först: gör läsningarna, och säg kort att fjolårets sidor är skannade
och läses av. Ingen rapport skrivs förrän fjolåret är avläst.

Avstå från fjolåret bara om användaren själv ber om det, före eller under avläsningen: kör då samma kommando med
`--utan-avlasning-fjolar`. Föreslå det inte. Då blir körningen klar utan jämförelsen med fjolåret (S8), slutkod 6 om inget avviker,
och utskriften och rapporten säger varför. Beloppen i jämförelsekolumnen är då inte kontrollerade mot fjolåret: de
blir varken gröna eller avvikelser av det. Be gärna om en pdf från bokslutsprogrammet för fjolåret om de har den.

## Skannade sidor (slutkod 5)

En skannad årsredovisning (till exempel från Bolagsverket) har sidor som bara är bilder. Skriptet har då tagit ut
sidbilderna och skrivit ut mappen och vilken läsning som behövs härnäst på varje sida. Säg kort till användaren vilka
filer som är skannade och hur många sidor, att varje sida läses av två gånger och att ett belopp bara används när
båda läsningarna är lika. Gäller det fjolårets fil: säg också att jämförelsetalen kontrolleras när avläsningen är
klar och att den som inte vill vänta kan be dig hoppa över fjolåret.

Programmet styr ordningen. Läsning A görs ur hela sidbilden, läsning B ur de två inzoomade halvorna. Varje körning
lämnar in och låser de läsningsfiler som finns, och flyttar dem ur arbetsmappen. Läsning B av en sida tas emot först
när läsning A av sidan låstes vid en tidigare körning; en läsning B som skrevs före det avvisas och måste göras om.
En inlämnad läsning kan inte ändras.

1. Läs `instruktion` i `uppdrag.json` i mappen.
2. Gör läsningarna som utskriften listar (första gången läsning A av varje sida), skriv dem till filerna som står där
   och kör samma kommando igen. Upprepa tills slutkoden inte längre är 5: nästa körning listar läsning B.
3. Kan du starta underagenter, gör läsningarna i underagenter, alla i samma våg samtidigt. En underagent får göra
   samma läsning av flera sidor i följd (till exempel fem sidor läsning A), men läsning A och läsning B av en sida
   görs alltid av olika underagenter. Ge underagenten bara sökvägarna till sidbilderna (eller halvorna), instruktionen
   och filerna den ska skriva, ingen annan läsning.
4. Kan du inte starta underagenter, gör läsningarna själv: först läsning A av alla sidor, kör kommandot, sedan
   läsning B av alla sidor ur halvorna. Läsning A finns då i samtalet, så läsningarna är inte helt oberoende. Skriv
   det i svaret till användaren: "Läsning B gjordes i samma samtal som läsning A, utan underagent."

Programmet ser inte hur du läser en bild. Därför gäller vid själva läsandet:
- Skriv av det som står. Ett belopp du inte kan läsa säkert skrivs `[?]`, och en summa som inte går ihop skrivs av
  som den står: kontrollen ska få se den.
- Står en läsning B som avvisad i utskriften (`AVLÄSNING:`), gör en ny läsning B ur halvorna. Öppna inte den avvisade
  filen eller läsning A.
- Skiljer sig läsningarna åt blir beloppet osäkert; det är information, inte ett fel att rätta. Avviker en kontroll på
  en skannad sida, redovisa det som andra avvikelser. Användaren kan jämföra med sidbilden.

## AI-kommentar på avvikelser (tillval)

Bara när användaren ber om det ("varför avviker det", "kommentera avvikelserna", "med AI-kommentar"): lägg till
`--ai-kommentar` i kommandot. Föreslå det gärna en gång när något avviker, men kör det inte oombett.

1. Avviker något skriver utskriften en rad som börjar med `AI-KOMMENTAR:` med två filer: uppdraget och svarsfilen.
2. Läs `instruktion` i uppdraget. Öppna sidan i årsredovisningen för varje avvikelse och skriv en mening om den
   troliga orsaken, till exempel hur noten är uppställd. Skriv svarsfilen som instruktionen säger.
3. Kör samma kommando igen. Kommentarerna står då i rapporten och utskriften, märkta som AI.

Det här är det enda stället där du läser årsredovisningen själv. Kommentaren ändrar ingen status: avvikelsen är röd
med och utan den. Skriv aldrig att årsredovisningen är rätt eller fel eller att avvikelsen kan bortses från. I svaret
till användaren återger du kommentaren med märkningen från utskriften och säger att den inte är prövad.

## Spärr (slutkod 7)

Utskriften börjar med `Spärr:` och säger vad som hände. Gör inte om körningen på ett sätt som går runt spärren.

- Utfilen eller avläsningsmappen ligger i ett git-repo: kör igen med `--rapport` och `--avlasning` i en mapp utanför
  repot, och säg till användaren var rapporten hamnade.
- En inlämnad läsning har ändrats eller tagits bort: skriv till användaren att avläsningen av filen stoppades
  eftersom en inlämnad läsning ändrades, och att den måste göras om från början. Ta bort avläsningsmappen bara om
  användaren säger ja.

## Visa resultatet

Svara kort, på svenska och utan teknisk jargong:

1. Bolag och räkenskapsår, och om jämförelsetalen kontrollerades mot fjolåret (annars varför inte).
2. Antal belopp: hur många som är prövade och stämmer, hur många som är bara i summa, hur många som avvek och hur
   många som inte kunde kontrolleras. Bara i summa betyder att beloppet ingår i en summa som stämmer men inte är
   prövat mot något annat; kalla dem "bara i summa", inte "stämmer" eller "kontrollerade".
3. Varje avvikelse som den står i utskriften: var (sida), vad, beloppet som står, det beräknade och differensen.
   Förklaringen till en avvikelse är den som står i utskriften; har utskriften ingen, ge ingen.
4. Det som inte kunde kontrolleras, med skälet från utskriften, och varje VARNING om avläsningen.
5. Rapporten (sökvägen i Code; i Chat som fil att ladda ner), och att den är ett utkast till underlag för den ansvariga medarbetaren. Den intygar
   inte att årsredovisningen är korrekt och bildar ingen revisionsuppfattning.

Ta siffrorna ur utskriften som de står, utan omräkning eller avrundning. Två olika belopp redovisas båda, utan
slutsats om vilket som är rätt. Frågar användaren varför något avviker: hänvisa till kommentaren på beloppet i
rapporten och till årsredovisningen; den ansvariga medarbetaren avgör.

Med slutkod 3: säg vad som inte gick att läsa och be om en annan fil (pdf:en från bokslutsprogrammet, Excel-utkastet
eller en ny skanning). Börjar utskriften med att avläsningen misslyckades, säg det rakt ut: ingen rapport skrevs och
inget resultat finns, varken för årets fil eller jämförelsen. Ge inga siffror ur läsningarna och gissa inte.
