# Sifferkontroll årsredovisning

Prickar av beloppen i en svensk årsredovisning: summor, balans, noter, eget kapital, flerårsöversikt och
jämförelsetal mot fjolåret. Oberoende av regelverk (K2, K3).

Ersätter sifferdelen av pluginet `granskningsstod-arsredovisning` med en enklare kärna som läser av exakt det som
står i årsredovisningen, utan uppställningsmall. En konverteringsmotor gör om pdf:en till ett gemensamt format;
verktyget integreras inte med bokslutsprogram eller signeringsverktyg.

**Status:** fas 2 klar: inläsning, konverteringsmotor, kontrollerna S1–S12, Excel-rapport och plugin. Skannade
pdf:er läses av (två läsningar som koden jämför).
Pilot pågår hos About Value och Grissle. Se [PLAN.md](PLAN.md).

Utkast för pilot hos About Value och Grissle. Inte godkänt för skarpa uppdrag. Resultatet är underlag för den
ansvariga medarbetarens granskning och bildar ingen revisionsuppfattning.

**Lägg aldrig verkliga årsredovisningar, SIE-filer eller huvudböcker i repot.** Testdata är påhittade bolag.

## Köra

Kräver Python 3.10 eller senare med `pypdf` och `openpyxl`, och `Pillow` för skannade pdf:er.

```powershell
python -m pip install -e .[test]
```

```powershell
python -m sifferkontroll arsredovisning.pdf --fjolar fjolarets_arsredovisning.pdf --rapport rapport.xlsx
```

`--ai-kommentar` är ett tillval: när något avviker skriver körningen ett uppdrag bredvid rapporten, en AI-modell
(skillen) läser sidan och skriver en trolig orsak per avvikelse, och samma kommando lägger kommentarerna i rapporten.
De är märkta som AI, är inte prövade och ändrar aldrig ett resultat.

`--fjolar` behövs bara för kontrollen av jämförelsetalen (S8). `--dokument` och `--ut` sparar det konverterade
dokumentet och kontrollerna som JSON.

Utskriften visar hur många belopp som prickades av, varje avvikelse med beräknat värde, och det som inte kunde
kontrolleras med skäl. Slutkod 1 betyder minst en avvikelse, 3 att filen inte gick att läsa, 5 att skannade sidor
behöver läsas av (en skannad fjolårsfil läses av utan att någon ber om det, och ingen rapport skrivs förrän den är
avläst; misslyckas avläsningen blir det slutkod 3 utan rapport), 6 att kontrollen är klar utan avvikelser men utan
jämförelse med fjolåret, eftersom fjolårets fil är skannad och `--utan-avlasning-fjolar` angavs, 7 att en spärr
stoppade körningen (en inlämnad läsning har ändrats, eller rapporten eller avläsningen skulle hamna i ett git-repo).

**Skannade pdf:er** (till exempel från Bolagsverket) läses av i två steg. Första körningen tar ut sidbilderna till
`<namn>_avlasning/` (bredvid filen, eller i mappen `--avlasning`) och skriver i `uppdrag.json` vilka läsningar som
behövs och hur de ska skrivas. Claude läser av varje sida två gånger, oberoende av varandra (`sidaNN_A.txt` ur
hela sidbilden, `sidaNN_B.txt` ur de inzoomade halvorna). Varje körning lämnar in och låser läsningarna som finns;
läsning B av en sida tas emot först när läsning A är inlämnad, en inlämnad läsning kan inte ändras, och två
läsningar som är lika i varje tecken på en sida med många belopp noteras i loggen (issue #72, #112). När båda är inlämnade
jämför körningen läsningarna belopp för belopp: ett belopp används bara när båda är lika, annars
blir det *kan inte kontrolleras* med båda läsningarna som skäl. Ingen kontroll används för att välja mellan två olika
läsningar. Se `sifferkontroll/avlasning.py`.

**Underskrifterna avgör var avläsningen slutar.** Sidor efter styrelsens underskrifter (en efterhängd revisionsberättelse,
signeringstjänstens logg) läses inte in och ger inga rader. Rapportens översikt och utskriften anger efter vilken sida
avläsningen avbröts. Finns en del som kontrolleras (resultaträkning, balansräkning, noter) efter den påstådda
underskriften avbryts inget. En skannad underskriftssida känns igen först efter avläsningen: läs skannade sidor i
ordning, så behöver sidorna efter underskrifterna inte läsas av.

**Rapporten** (Excel, märkt utkast) har tre flikar: Översikt (antal och alla avvikelser med länk till beloppet),
Årsredovisning (rad för rad, varje belopp grönt = allt som prövades stämmer, rött = avviker med beräknat värde i
kommentaren, grått = inte kontrollerat eller inte helt kontrollerat, med skäl) och Kontroller (allt som kördes).

## Dela med användarna (zip)

Slutanvändare får pluginet som en zip-fil, på samma sätt som det gamla pluginet delades ut. Bygg den med:

```powershell
python verktyg/bygg_plugin.py
```

Det ger `dist/sifferkontroll-arsredovisning-<version>.zip`, med programkoden inuti skillen. Användaren laddar upp
zippen som plugin i Claude (samma ställe som det gamla pluginet; provat 2026-12-08) och behöver varken terminal,
GitHub eller egen Python-installation. Körmiljön måste ha `pypdf` och `openpyxl`, precis som för det gamla pluginet, och
`Pillow` för skannade pdf:er.

## I Claude Code

Repot är ett Claude Code-plugin (`.claude-plugin/`) som var och en installerar själv; det ligger inte i Accrus
gemensamma bibliotek. Installationen gäller bara den egna användaren, och terminalen, skrivbordsappens Code-flik och
VS Code på samma dator delar den.

Har du repot på datorn: lägg till mappen som marknadsplats. Pluginet läses då direkt från mappen, så en `git pull`
syns i nästa session utan ominstallation. Byt sökvägen mot din egen och behåll citattecknen:

```
claude plugin marketplace add "C:\sökväg\till\sifferkontroll-arsredovisning"
```

```
claude plugin install sifferkontroll-arsredovisning@sifferkontroll
```

Utan lokal kopia går det att lägga till GitHub-repot i stället. Repot är privat, så datorn måste ha läsbehörighet till
det (till exempel via `gh auth login` och `gh auth setup-git`), och nya versioner hämtas med
`claude plugin marketplace update sifferkontroll`:

```
claude plugin marketplace add RobertKima/sifferkontroll-arsredovisning
```

```
claude plugin install sifferkontroll-arsredovisning@sifferkontroll
```

Samma kommandon fungerar som `/plugin ...` inne i en Claude Code-session i terminalen. Kör sedan:

```
/sifferkontroll arsredovisning.pdf fjolarets_arsredovisning.pdf
```

Kommandot och skillen `sifferkontroll` startar `skills/sifferkontroll/scripts/kor.py`, som kör hela kedjan i
Python. Claude startar bara körningen och återger utskriften; den räknar aldrig. Rapporten hamnar bredvid årets fil
som `<namn>_sifferkontroll_UTKAST.xlsx`. Python 3.10+ med `pypdf` och `openpyxl` måste finnas på datorn.

## Bara skillen

Pluginet laddas upp i Claude som zip (ovan). Vill någon i stället ladda upp bara skillen (Anpassa > Skills), måste
skill-mappen innehålla programkoden:

```powershell
python verktyg/bygg_skill.py
```

Det ger mappen `dist/sifferkontroll/`. Packa den som zip (mappen `sifferkontroll` överst i arkivet) och ladda upp
den under Anpassa > Skills. Ladda sedan upp årsredovisningen i en chatt och be om en sifferkontroll. Rapporten
kommer som en fil att ladda ner. I Claude-appen körs kontrollen i Claudes körmiljö, inte på den
egna datorn; den miljön ska enligt Accrus inställning vara godkänd för konfidentiella data. Prova först med
testpaketet i `tests/testkorpus/k2-testpaket/`.


## Regressionsspärr på verkliga filer

Testsviten bygger på påhittade bolag. Före varje ihopslagning körs dessutom en testbank med verkliga
årsredovisningar, som ligger utanför repot, mot ett facit:

```
python verktyg/regress.py <mapp med testbanken>
```

Testbanken har filer som heter `<namn>.ar.pdf` och `<namn>.fg.pdf` och ett `facit-<version>.json`. En fil som
prickar av färre belopp, eller får andra avvikelser än i facit, stoppar ihopslagningen tills skillnaden är granskad.
Nytt facit skrivs med `--skriv-facit` när utfallet är granskat.

Regressionsspärren mäter hur många belopp som prickas av. Mutationsspärren mäter om avprickningen betyder något:

```
python verktyg/mutation.py <mapp med testbanken>
```

Den ändrar ett belopp i taget i varje årsredovisning (+100 och +3 enheter), kör om kontrollerna och räknar hur många
avprickade belopp som kan ändras utan att någon avvikelse uppstår. Facit heter `mutation-<version>.json`. En fil där
fler ändringar än i facit går obemärkta förbi stoppar ihopslagningen. `--lista` skriver ut vilka belopp det gäller.

## Kedjan

Hur kedjan, konverteringen och kontrollerna fungerar, med diagram: [Så fungerar sifferkontrollen](docs/arkitektur.md).
Turer, anrop och programtid per steg, för textfil och skannad fil: [Hastighet](docs/hastighet.md).

| Steg | Kod | Vad |
|---|---|---|
| Inläsning | `sifferkontroll/inlasning/` | pdf, Excel eller layouttext till sidor med rader; lagar kända pdf-fel |
| Konvertering | `sifferkontroll/konvertering/` | sidorna till [dokument/1](docs/dokument-1.md): delar, tabeller, kolumner, rader |
| Kontroller | `sifferkontroll/kontroller/` | S1–S15, status per belopp ([kontroller/1](docs/kontroller-1.md)) |
| Rapport | `sifferkontroll/rapport.py` | Excel-rapporten |

| Kod | Kontroll |
|---|---|
| S1 | Summor och delsummor i RR, BR och eget kapital |
| S2 | Balansräkningen går ihop |
| S3 | Årets resultat RR = BR = eget kapital; eget kapital-tabellen mot BR och vågrätt |
| S4 | Noterna mot RR/BR via notnumret |
| S5 | Noternas summor |
| S6 | Flerårsöversikten mot RR/BR, soliditeten räknad |
| S7 | Resultatdispositionen mot BR och dess summor |
| S8 | Jämförelsetalen mot fjolårets årsredovisning |
| S9 | Belopp i förvaltningsberättelsens text mot RR/BR ("Nettoomsättningen uppgick till 22,4 Mkr") |
| S10 | Summan av årets avskrivningar i anläggningsnoterna mot avskrivningsraden i resultaträkningen |
| S11 | Årets ingående värden i noterna mot utgående: jämförelsekolumnen i samma not, och fjolårets not med `--fjolar` |
| S12 | Omklassificeringarna i noterna tar ut varandra, bland anskaffningsvärden och avskrivningar var för sig |
| S13 | Delbelopp i noterna ("varav från koncernföretag", "senare än fem år") inte större än posten i RR/BR; grått, bara rött om delen är större |
| S14 | Kassaflödesanalysen mot räkningarna: rörelseresultat, räntor (grått när de skiljer sig) och likvida medel |
| S15 | Skattenotens resultat före skatt mot resultaträkningen |

## Tester

```powershell
python -m pytest
```

Testkorpusen (`tests/testkorpus/`) har fem påhittade bolag med årets och fjolårets årsredovisning. Testerna kör
dem som text, som pdf satt med proportionellt typsnitt (kräver `reportlab`), som Excel och i tio varianter som
härmar olika program (`tests/varianter.py`), och med planterade fel som ska hittas. Testpaketets årsredovisning har kända fel
enligt det gamla pluginets facit (summa rörelsekostnader, nettoomsättning och soliditet i flerårsöversikten,
kundfordringar och övriga fordringar mot fjolåret, flerårsraden 2023, not 2 som saknas); alla hittas.
