# Plan: Sifferkontroll för årsredovisningar

Status: pilot pågår, uppdaterad 2026-12-18 (version 0.4.22). Fas 1 och 2 klara, fas 3 pågår (se avsnitt 8). Pilotens
kravspecifikation (2026-12-15) är införd som kriterier för pilotversionen (avsnitt 2.1). Ägare: Robert Klima (Accru
Partners). Pilot: About Value och Grissle.

## 1. Bakgrund och beslut

På synkmötet 2026-12-08 (Caroline Korske, Albin Ekeblom, Lisa Grissle, Anna Leksjö, Henrik Berglind, Robert Klima)
bestämdes att version 1 av granskningsstödet **enbart ska göra sifferkontroll, oavsett regelverk**.

Problemen med nuvarande plugin (`granskningsstod-arsredovisning`, zip 0.5.34):

- Inläsningen matchar varje rad mot en fast K2/K3-uppställningsmall. Rader som inte passar placeras in i mallen
  ändå (`placera_ej_matchade` i `niva_a.py`), så poster hamnar på fel ställe och ger felmeddelanden som inte är fel.
  Verktyget är "för smart": det tolkar i stället för att läsa av exakt.
- Olika bokslutsprogram (Capego m.fl.) och signeringsverktyg (Penneo, Scrive, SmartSign) ger olika pdf:er.
- 244 regler, ingen godkänd. Specialister, regelkataloger och checklistor gör körningen 5–6 minuter längre och
  svaren varierar mellan användare.

Vi bygger därför **något nytt** och tar med det som fungerar. Det befintliga pluginet ändras inte; det finns kvar
som referens och för den som redan använder det.

## 2. Mål för version 1

Upprättaren ska slippa pricka av årsredovisningens hundratals belopp för hand. Verktyget prickar av, och människan
gör den kvalificerade granskningen.

**Klart när:**

1. Varje belopp i årets årsredovisning har en status: *stämmer*, *avviker* (med beräknat värde och differens) eller
   *kunde inte kontrolleras* (med skäl).
2. På rena testårsredovisningar i alla format i testkorpusen blir det **noll falska larm**.
3. Alla planterade fel i testkorpusen hittas.
4. Samma fil ger alltid samma resultat, oavsett vem som kör.
5. About Value och Grissle har kört verktyget på egna årsredovisningar och godkänt det för en större testgrupp.
   Vad godkännandet prövas mot står i avsnitt 2.1.

### 2.1 Pilotversionen: vad som levereras

Piloten skickade sin kravspecifikation 2026-12-15 (Caroline, för About Value och Grissle). Den säger i sak samma
sak som avsnitt 2–4: v1 stämmer av årsredovisningen mot sig själv och mot fjolårets årsredovisning, och granskning
mot regelverk, underlag och register väntar. Kraven nedan är därför kriterierna för mål 5. De är tolkade så att
pilotversionen går att leverera och testa före och strax efter årsskiftet, utan att verktyget blir större än i dag.

**Generella krav**

| Nr | Krav (i sak) | Så möter v1 det | Läge 2026-12-16 |
|---|---|---|---|
| G1 | Fjolårets årsredovisning läses alltid in; går det inte, sägs det utan gissningar | Skannad fjolårsfil läses av som standard, utan att användaren behöver be om det. Användaren kan avstå om den själv ber om det | Uppfyllt i 0.4.15 (#94). Inte prövat hos piloten |
| G2 | Avläsning med AI när skript inte räcker; användaren får veta det | AI läser av skannade sidor, två oberoende läsningar, bara lika belopp används. Textfiler läses bara med kod (princip 3). Utskriften säger när sidor har lästs av | Tre riktiga skannade fjolårsfiler från piloten lästes lika i båda läsningarna (0.4.15, #94). Fas 4-gruppens åtta skannade årsfiler lästes av med 0.4.15: 1 276 av 1 281 belopp lika i båda läsningarna ([docs/avlasning-verkliga-skanningar.md](docs/avlasning-verkliga-skanningar.md)). Varningen för teckenidentiska läsningar gav falsklarm och visas inte längre för användaren (0.4.17, #112) |
| G3 | En fil som inte har lästs av ger ingen rapport, och misslyckandet sägs tydligt | Årets fil som inte går att läsa: ingen rapport (slutkod 3, som i dag). Fjolårsfil vars avläsning misslyckas helt: ingen rapport som ser fullständig ut, utan ett besked. Enstaka belopp som inte lästs lika blir grå, som i dag | Uppfyllt i 0.4.15 (#94) |
| G4–G5 | Stöd för alla signeringsverktyg och bokslutsprogram inom Accru | Pilotversionen: varje program och verktyg som finns som riktig fil i testbanken ger inga kända falsklarm. Övriga program prövas i fas 4 när filer finns (avsnitt 9 fråga 2) | Testbanken har riktiga filer från pilotbyråerna, som använder Capego och Kapel. Fas 4-gruppens 16 textfiler ligger i en egen bank, `testbank-fas4/` (avsnitt 8.1). Deras 12 kända falsklarm (#95–#97) är rättade i 0.4.16. Kartlagt ur filernas metadata och layout (2026-12-16): 11 digitalt inlämnade (iXBRL omritad med wkhtmltopdf, två layouter; bokslutsprogrammet syns inte), 4 från ett program som skriver med DynamicPDF for .NET (programmet syns inte), 1 från Visma Skatt & Bokslut, och 9 skannade (8 årsfiler och en fjolårsfil). Signeringsverktyg som syns: Verified 2, Visma Sign 1 |
| G6 | Kr eller tkr avgörs ur dokumentet och båda kan kontrolleras | `gemensamt.Enhet` (S3, S4, S6, S7, S10) | Uppfyllt |
| G7 | RR och BR läses med den uppställning som står i pdf:en | Princip 1, ingen mall | Uppfyllt |

**Kontrollområden** (för årets kolumn och jämförelseåret, där underlag finns)

| Nr | Område | Kontroll i v1 | Läge 2026-12-16 |
|---|---|---|---|
| K1 | Uppställningsform i RR/BR | Princip 1 | Uppfyllt |
| K2 | Flerårsöversikt post för post mot RR/BR; äldre år mot fjolårets årsredovisning; kr i en årsredovisning i tkr | S6, S8 | Uppfyllt. Texten "beräknat" om en jämförelse är rättad i 0.4.15 (#93) |
| K3 | Resultatdisposition mot BR och RR, summorna | S7 | Uppfyllt. Falsklarmet vid enradig disposition är rättat i 0.4.16 (#95) |
| K4 | Eget kapital mot BR och fjolåret, i kr eller tkr; som tabell i förvaltningsberättelsen eller som not | S3, S8 | #63 del 4 väntar på besked. Eget kapital som not är inte prövat på riktig fil |
| K5 | Jämförelsetal och ingående balanser mot fjolårets årsredovisning | S8, S11 | Uppfyllt. Summarader i noter som saknas i fjolåret rättade i 0.4.15 (#89, #90), inte prövat på pilotens fil |
| K6 | Noterna mot RR och BR | S4, S5 | Falsklarmet när RR hänvisar till noten om medelantal anställda är rättat i 0.4.16 (#96). Delbelopp ("varav", "senare än fem år") prövas av S13 i 0.4.15 och förblir grå med skälet (#92) |
| K7 | Avskrivningarna i noterna mot RR | S10 | Uppfyllt |
| K8 | Summeringar i RR och BR | S1, S2 | Uppfyllt |
| K9 | Resultatet som Excel där det är lätt att se rätt och fel | Rapporten (avsnitt 5.4) | Uppfyllt. Notnummer grönt väntar på beslut (#64) |

Utöver kravspecen finns S9 (belopp i förvaltningsberättelsens text) och S11, och #91 (omklassificeringar) har
kommit från piloten. De ingår i pilotversionen bara om de inte ger falsklarm på testbankens verkliga filer; annars
väntar de.

**Pilotversionen är klar när**

1. G1 och G3 är uppfyllda (#94), och minst en riktig skannad fjolårsfil har gått igenom hela kedjan.
2. Inga kända falsklarm är öppna från pilotens filer och fas 4-gruppens textfiler (#95, #96, #97 och #106 rättade i 0.4.16; inga kända öppna).
3. `regress.py` och `mutation.py` är körda på hela testbanken och varje avvikelse på en verklig fil är granskad:
   verkligt fel eller rättat falsklarm.
4. About Value och Grissle har kört pilotversionen på egna filer och sagt ja till en större testgrupp (mål 5).

Det som inte behövs för pilotversionen: täckning av varje bokslutsprogram och signeringsverktyg (G4–G5 prövas
vidare i fas 4), nya kontroller utöver K1–K9, och något ur version 2-listan i avsnitt 3.

## 3. Avgränsning

| Med i v1 | Inte med i v1 |
|---|---|
| Summor och delsummor i RR, BR och alla tabeller | Regelkataloger och regelkontroller (K2/K3/ÅRL) |
| Balansräkningen går ihop | Textgranskning och AI-specialister |
| Årets resultat RR = BR | Manuella kontroller och checklistor |
| Förändringar i eget kapital mot RR och BR | K2→K3-övergång |
| Noternas summor och noterna mot RR/BR | Storleksbedömning, underskrifter |
| Flerårsöversikten mot RR/BR | Avstämning mot underlag (marknadsvärdefiler, säkerheter): steg 2 |
| Resultatdispositionen mot BR | SIE-avstämning (kan komma senare) |
| Jämförelsetal mot fjolårets årsredovisning | Beslut/arkiv mellan körningar |
| Belopp i löptext mot RR/BR (sista fasen i v1) | Koncernredovisning |

Version 2 enligt pilotens kravspecifikation (2026-12-15), överenskommet att vänta: visuellt uttryck, koppling till
mappar för uppladdning och sparande per kund, flera årsredovisningar i samma körning, K2→K3-konvertering, avstämning
mot underlag (marknadsvärde, ställda säkerheter), undertecknare mot Bolagsverket, språkgranskning,
regelverksgranskning (förvaltningsberättelse, obligatoriska delar, struktur, noter, redovisningsprinciper), resultatet
också som pdf, och en stämpel där en kvalitetsgranskare går i god för årsredovisningen.

## 4. Principer

1. **Läs av exakt.** Årsredovisningens egen uppställning är facit för strukturen. Ingen mall bestämmer var en rad
   hör hemma.
2. **Konvertera först, kontrollera sedan.** All inläsning landar i ett gemensamt format. Kontrollerna vet inget om
   Capego, Penneo eller pdf:er.
3. **Kod räknar, AI räknar aldrig.** Alla kontroller är deterministiska Python. AI används bara för att starta
   körningen och för att läsa av skannade sidor: två oberoende läsningar som koden jämför, och bara belopp som
   lästs lika används. Tillval sedan 2026-12-16 (`--ai-kommentar`, beslut efter pilotens falsklarm i #93): AI får
   skriva en trolig orsak bredvid en avvikelse. Kommentaren är märkt som AI, är inte prövad och ändrar aldrig en
   status, ett belopp eller ett antal; den ansvariga medarbetaren avgör. Inte prövat i piloten än.
4. **Gissa aldrig.** Ett belopp som kan tolkas på flera sätt blir *kunde inte kontrolleras*, inte ett antagande.
5. **Liten kärna.** En skill, ett kommando, en rapport. Kärnan är ett Python-paket utan beroende till Claude, så att
   den kan flyttas till en tjänst med databas senare utan omskrivning.
6. **Utkast, inte intyg.** Rapporten är underlag för den ansvariga medarbetaren. Verktyget bildar ingen
   revisionsuppfattning (Accrus AI-policy).

## 5. Arkitektur

```
pdf / xlsx ──► 1. Inläsning ──► 2. Konvertering ───► 3. Sifferkontroller ──► 4. Rapport (Excel)
               textlager,        dokument/1:            summor, balans,          årsredovisningen rad
               sidtyp, lagning   sidor → tabeller →     korskopplingar,          för rad, varje belopp
               av kända fel      rader → belopp         jämförelse mot fjolår    färgat efter status
```

### 5.1 Inläsning

Öppnar pdf:en, lagar kända fel i textlagret och klassar sidorna (text, bild, tom). Excel-utkast läses blad för blad.

### 5.2 Konverteringsmotorn (kärnan i v1)

Gör om varje årsredovisning till samma format, `dokument/1`. Det är **ingen systemintegration**: verktyget kopplar
inte upp sig mot bokslutsprogram eller signeringsverktyg. Det läser bara den färdiga pdf:en (eller Excel-utkastet)
som byrån redan har. Bokslutsprogrammen spelar roll bara för testningen, eftersom deras pdf:er ser olika ut och
motorn måste klara alla varianter som pilotbyråerna använder.

- **Avsnitt** som dokumentet själv rubricerar: förvaltningsberättelse, flerårsöversikt, eget kapital,
  resultatdisposition, resultaträkning, balansräkning, noter.
- **Tabeller** med kolumnhuvuden (år, "Not"), enhet (kr, tkr, Mkr) och sidnummer.
- **Rader** i dokumentets ordning: text, notnummer, belopp per kolumn, sida och radtyp (rubrik, post, delsumma,
  summa) utifrån dokumentets egen formatering och ordalydelse, inte en mall.

Ingen rad placeras om. En rad som inte går att tolka säkert flaggas.

### 5.3 Sifferkontroller

| Kod | Kontroll | Hur strukturen tas fram |
|---|---|---|
| S1 | Varje summarad = summan av raderna den omfattar, alla kolumner | Ur tabellen själv: närmast föregående poster och delsummor vars summa stämmer i flest kolumner (idén från `summakontroll.py`) |
| S2 | Summa tillgångar = summa eget kapital och skulder | Några få ankarrader identifieras på namn |
| S3 | Årets resultat RR = BR = eget kapital-specifikationen | Ankarrader |
| S4 | Noter mot RR/BR | Notnumret som dokumentet anger på raden |
| S5 | Notsummor | Som S1, inom noten |
| S6 | Flerårsöversikt mot RR/BR | Namnmatchning med synonymer |
| S7 | Resultatdisposition mot BR, och dess summor (S1 räknar inte dispositionen) | Ankarrader; första Summa-raden skiljer medlen från dispositionen |
| S8 | Jämförelsekolumnen mot fjolårets årsredovisning | Namnmatchning mellan åren |
| S9 | Belopp i löptext mot RR/BR | Från `belopp_i_text.py` |
| S10 | Årets avskrivningar i anläggningsnoterna mot resultaträkningen | Ny 0.4.8 (issue #48, från piloten) |
| S11 | Årets ingående värden i noterna mot jämförelsekolumnens utgående och mot fjolårets fil | Ny 0.4.10 (issue #70, från piloten) |
| S12 | Omklassificeringarna i noterna tar ut varandra | Issue #91, från piloten |

Avrundning: i tkr/Mkr godtas högst en enhet per rad, som i dag. Belopp i olika enheter (flerår i tkr, RR i kr) räknas om till den grövre enheten och
en enhet godtas. Detaljer och utdataformatet: [docs/kontroller-1.md](docs/kontroller-1.md).

### 5.4 Rapport

En Excel-fil som speglar årsredovisningen rad för rad, med årets och fjolårets belopp. Varje belopp får färg:
grön (beloppet självt är prövat och stämmer), blå ränder (bara i summa: beloppet ingår i en summa som stämmer men är
inte prövat för sig, sedan 0.4.8), röd (avviker, med beräknat värde i kommentar), grå (kunde inte kontrolleras, med
skäl). Först en
översikt: antal avprickade belopp, avvikelser och okontrollerade. Rapporten märks som utkast.

## 6. Vad vi tar från det befintliga pluginet

| Modul (zip 0.5.34) | Beslut | Varför |
|---|---|---|
| `pdftext.py` | Tas med i stort sett oförändrad | Lagar Penneo-felkodade å/ä/ö och formulärobjekt-pdf:er. Exakt det formatproblem vi har |
| `ar_util.py` (`dela_belopp`, `_till_tal`, `formatera`) | Tas med | Tolkar svenska belopp och flaggar flertydiga rader i stället för att gissa |
| `extrahera_text.py`, `sidklass.py` | Tas med | Textutdrag med sidnummer, upptäcker skannade sidor |
| `summakontroll.py` | Logiken för att hitta en summas rader lyfts ut | Den kräver ingen mall. I dag används den bara för skannade pdf:er |
| `jamforelse.py` (`namnnyckel`, synonymer) | Namnmatchningen tas med | Bekräftad mot riktiga utkast |
| `niva_a.py` (noter, flerår, eget kapital) | Idéerna portas, koden skrivs om mot `dokument/1` | Logiken är bra men bygger på mallens nycklar |
| `belopp_i_text.py` | Tas med i fas 3 | Fristående och deterministisk |
| `las_arsredovisning.py` | Ersätts. Delar återanvänds: avsnittsrubriker, notrubriker, räkenskapsår, radskarvning | Mallmatchningen är grundorsaken till problemen |
| `tid.py`, personnummerstoppet i `skydd.py` | Tas med | Små och användbara |
| Testfallen (påhittade bolag) och facit | Tas med som start på testkorpusen | Redan rensade från verkliga data |
| Bildavläsning (`sidbilder`, `avlasning`, `dubbellasning`, `ocr_till_text`) | Behövs i v1 (svar 2026-12-08) | Skannade pdf:er är vanliga hos piloten (Bolagsverket). Principen behålls: två oberoende avläsningar, ett tal godtas bara när båda är lika, annars "kan ej kontrolleras"; kod jämför och räknar |
| Regelkataloger, specialister, `notkrav`, `hamta_regler`, `storlek`, `underskrifter`, `overgang`, `bolagsmapp`, `markera`, K2/K3-profiler | Tas inte med | Utanför v1 |

Varje portad fil får en rad överst om varifrån den kommer (fil och version), så att arbetet går att spåra.

## 7. Testning

- **Testkorpus** med genererade årsredovisningar som varierar det som skiljer i verkligheten: bokslutsprogram och
  uppställning, kostnadsslags- och funktionsindelad RR, kr och tkr, Penneo- och Scrive-signerade pdf:er, sidbrytningar
  mitt i tabeller, noter med delsummor.
- Varje fil finns i en ren version och i versioner med **planterade fel** (ändrad summa, fel jämförelsetal, not som
  inte stämmer mot BR).
- Mått: andel avprickade belopp, falska larm (mål 0), missade planterade fel (mål 0).
- **Inga verkliga årsredovisningar i repot.** Pilotbyråerna kör på egna filer lokalt och rapporterar fel som
  anonymiserade testfall.
- **Testbank med verkliga filer, aldrig i git.** `verktyg/regress.py` kör banken mot ett facit före varje
  ihopslagning: en fil är sämre när färre belopp prickas av eller avvikelserna ändras. `verktyg/mutation.py` ändrar
  ett belopp i taget och mäter hur många ändringar som inte ger larm. Bankerna är `testbank/` (piloten och påhittade
  testfall) och `testbank-fas4/` (fas 4-gruppens textfiler, se avsnitt 8.1). Rättningar som rör fas 4-filerna körs
  mot båda.

## 8. Faser (förslag, stäms av med piloten)

| Fas | Innehåll | Mål |
|---|---|---|
| 0 | Repo, plan, återkoppling till piloten per mail | 2026-12-08 |
| 1 | Inläsning + konverteringsmotor + S1–S2 på testkorpusen | Klar 2026-12-08 (bara påhittade testfiler) |
| 2 | S3–S8 + Excel-rapport + plugin med ett kommando | Klar 2026-12-08 (bara påhittade testfiler; testpaketets alla kända fel hittas) |
| 2b | Skannade pdf:er: sidbilder, två oberoende avläsningar, jämförelse i kod | Klar 2026-12-08 (prövat med genererade sidbilder och läsningar ur facit; Claudes avläsning av riktiga skanningar är inte prövad) |
| 2c | Varianter för programmen och signeringsverktygen i systemkartläggningen | Klar 2026-12-08 (0.3.1; generiska varianter, inte riktiga pdf:er från programmen) |
| 3 | Pilot hos About Value och Grissle, S9 till S11, rättningar | Pågår v. 51–52. Version 0.4.14 (2026-12-11) är ute hos piloten; 0.4.15 till 0.4.18 (2026-12-16) är klara men inte utskickade. Läget står i avsnitt 8.1, historiken per version i [docs/versionshistorik.md](docs/versionshistorik.md) |
| 3b | Pilotversionen enligt avsnitt 2.1: G1/G3 för skannade fjolårsfiler och kända falsklarm rättade | V. 52. G1, G3 och #89 till #92 finns i 0.4.15, falsklarmen #95 till #97 och #106 är rättade i 0.4.16. Nästa steg är att piloten kör om och tar ställning till mål 5 |
| 4 | Utökad testgrupp (Henrik), skannade pdf:er från Bolagsverket i skarp miljö | Första materialet kom 2026-12-15 (avsnitt 8.1). Testgruppen igång kring årsskiftet; realistiskt före jul är att byråerna är utsedda |
| 5 | Bred utrullning till byråerna; separat beslut om tjänst med databas | Efter årsskiftet |

### 8.1 Läge 2026-12-16

Mätt på 0.4.18 (2026-12-16): testsviten 2501 godkända, 1 överhoppad. Testbanken, 18 filer: 3 122 av 3 411 belopp
avprickade och 40 avvikelser, alla 18 filer lika med facit 0.4.16. Fas 4-banken, 16 filer: 1 617 av 1 787 belopp
avprickade och 6 avvikelser, alla 16 lika med facit 0.4.16, och de 5 bedömda verkliga felen är kvar. Rapporterna
är också jämförda i sin helhet mot 0.4.17: två filer ändrades i innehållet med oförändrade belopp och status, båda
granskade mot sidan i pdf:en. S1 väljer nu rätt rader för en summa över en delsumma utan rubrik (en bankfil), och S13
prövar summaraden i not 6 mot resultaträkningens rad (två nya kontroller som stämmer, en bankfil). Facit 0.4.18 är
skrivet för båda bankerna. Skuldnoten med bruttorad och avdragsrad (#93) och beslutsraden finns inte i någon bankfil
och är prövade bara av enhetstester. Mutationsspärren är inte omkörd på 0.4.18 (senast mätt på 0.4.16).

Mätt på 0.4.16 (2026-12-16): testsviten 2477 godkända, 1 överhoppad. Testbanken och mutationsspärren är oförändrade
mot 0.4.15, alla 18 filer lika med facit, och facit 0.4.16 är skrivet. Fas 4-gruppens textfiler i `testbank-fas4/`:
1 617 av 1 787 belopp avprickade (90 %; 1 567 av 1 781), 6 avvikelser (17). Alla 12 falsklarm (#95, #96, #97) är
borta och de 5 bedömda verkliga felen är kvar. En ny avvikelse i S7 är ett verkligt fel i dokumentet: förslaget till
disposition är 1 kr större än medlen till förfogande. Byrån har inte bekräftat den. Facit 0.4.16 är skrivet för
banken. Rättningen av #106 är prövad på påhittade filer, inte på de skannade fas 4-filerna där felet syntes.

Mätt på 0.4.15 (2026-12-16; 0.4.14 inom parentes):

- Testsviten: 2399 godkända, 1 överhoppad (ett valfritt beroende).
- Testbanken, 18 filer, granskad mot facit 0.4.14 och skriven som facit 0.4.15. Nio verkliga årsredovisningar: 1 681
  av 1 806 belopp avprickade (93 %; 1 633) och samma 4 avvikelser. Två filer fick färre avprickade, granskat: nollor
  i en not som saknas i fjol är grå (#89), och en omklassificering utan motpost är grå (S12). S12 och S13 ger inga
  nya avvikelser i banken. Nio påhittade testfall med planterade fel: 1 441 av 1 605 avprickade (1 435) och 36
  avvikelser.
- Mutationsspärren på samma bank: av 3 122 avprickade belopp ger 6 inget larm när beloppet ändras med 100, och 46
  när det ändras med 3 (7 och 47 av 3 068).
- Avläsningen är prövad på tre verkliga skannade fjolårsfiler från piloten (issue #94, 2026-12-16): efter rättningarna
  lästes alla belopp lika i båda läsningarna, och summorna i de avlästa filerna stämmer. Utfall, fel och det som
  återstår: [docs/avlasning-verkliga-skanningar.md](docs/avlasning-verkliga-skanningar.md). En av bankens
  fjolårsfiler är skannad; regressionen har inga läsningar av den, så S8 uteblir där som förut.

Fas 4-gruppens första material (2026-12-15, 25 filer från en byrå, de flesta hämtade från AllaBolag), kört på 0.4.14
utanför testbanken (`inkommande/`, aldrig i git):

- 16 filer har textlager: 1 532 av 1 781 belopp avprickade (86 %), 17 röda. 5 av de röda bedöms vara verkliga fel i
  årsredovisningarna, men byrån har inte bekräftat det (avrundning mellan BR och disposition, avskrivningar som noten inte förklarar, en rad i kr i en
  flerårsöversikt i tkr). 12 är falsklarm med tre orsaker (#95, #96, #97).
- 8 filer är skannade och är inte avlästa. Tillsammans med tre skannade fjolårsfiler från piloten är det de första
  riktiga skanningarna (#94).
- Textfilerna ligger sedan 2026-12-16 i en egen regressbank, `testbank-fas4/` i huvudcheckouten (utanför git, med en
  `LASMIG.md` som pekar ut falsklarmen). Facit 0.4.15 är nuläget med de kända falsklarmen: 1 567 av 1 781 belopp
  avprickade (88 %), 17 avvikelser, varav 12 falsklarm (#95 4, #96 4, #97 4) och 5 bedömda verkliga fel. Rättningarna
  ska alltså ge färre avvikelser i just de filerna, vilket `regress.py` visar som sämre tills facit skrivs om.
  Mutationsspärren: 37 av 1 567 avprickade belopp ger inget larm, alla i fem filer, och fyra av dem är #95-filerna.
- Program per fil, ur metadata (Producer/Creator), typsnitt, sidhuvud och intyg:

  | Ursprung | Filer | Kännetecken |
  |---|---|---|
  | Digitalt inlämnad (iXBRL), layout 1 | 5 | wkhtmltopdf 0.12.6 / Qt 4.8.7, Times New Roman, innehållsförteckning med sidnummer, elektroniskt fastställelseintyg på sidan 1 |
  | Digitalt inlämnad (iXBRL), layout 2 | 6 | Som layout 1, rubriken på flera rader, oftast även Liberation Serif. Fyra av sex har #95-falsklarmet |
  | Bokslutsprogram som skriver med DynamicPDF for .NET | 4 | Arial, sidhuvud "Bolagsnamn 1(n)", fastställelseintyg för papperskopia. En utskriven med Microsoft Print to PDF, en omskriven vid e-signeringen. #96 och #97 kommer härifrån |
  | Visma Skatt & Bokslut | 1 | Producer "Skatt & Bokslut", sidhuvud "Bolagsnamn 1/8" |
  | Skannad | 9 | 3-Heights Image to PDF Converter, samma som pilotens skanningar från Bolagsverket (8 årsfiler, en fjolårsfil) |

  Vilket program som gjort iXBRL-filerna syns inte i pdf:en, och inte heller vilket program som använder DynamicPDF;
  det får byrån svara på. Signeringsverktyg som syns: Verified 2 (DynamicPDF-gruppen) och Visma Sign 1. De digitalt
  inlämnade bär det elektroniska fastställelseintyget men inget signeringsverktyg. Ingen textfil har spår av
  AllaBolag eller Bolagsverket; de 11 digitalt inlämnade är skapade samma dag som fastställelseintyget, alltså vid
  inlämningen. Varifrån byrån hämtat filerna syns inte i dem.
- Byråns egna fyra kända fel är text eller saknad not, alltså utanför v1.

Öppna issues:

| Issue | Vad som återstår |
|---|---|
| #61 Sidnummer som belopp | Rättat i 0.4.9. Väntar på att pilotens skannade fil körs om |
| #63 Eget kapital-tabellen | Del 1 till 3 rättade i 0.4.9, inte bekräftade på pilotens fil. Del 4 (fler kontroller mot tabellens rader, troligen Utdelning mot fjolårets resultatdisposition) väntar på besked om vilka rader som avses |
| #64 Notnumret grönt i stället för beloppet | Prototyp bakom `--notnummer-gront`. Väntar på pilotgruppens beslut |
| #89, #90 Summarader i noter (S5, S8) | Rättat i 0.4.15. Väntar på att pilotens fil körs om |
| #91 Omklassificeringar mot varandra | S12 i 0.4.15, inga falsklarm i testbanken. Väntar på att pilotens fil körs om |
| #92 Delbelopp i noter syns som prövade (S4) | S13 i 0.4.15: delen prövas mot att den inte är större än posten och förblir grå med skälet |
| #93 S8-text och skuldnoter | Texten rättad i 0.4.15. Pilotens fil kom 2026-12-16: Not 8 ger inget falsklarm i 0.4.17. Noten Skulder som avser flera poster med brutto, avdrag (Förutbetalda låneomkostnader) och summarad gav fem falska avvikelser och fyra grå; rättat i 0.4.18 (summaraden mot balansraden, bruttot mot texten). Väntar på version och pilotens omkörning |
| #94 Skannade fjolårsfiler (G1, G3) | Rättat i 0.4.15 och prövat på pilotens tre skannade fjolårsfiler. Väntar på pilotens omkörning |
| #95, #96, #97, #106 Falsklarm i fas 4-materialet | Rättade i 0.4.16. #106 är inte prövad på de skannade filerna där felet syntes |
| #110 Grått i stället för rött när ena enheten är ärvd (S3, S7) | Punkt 3 ur #106. Rättat i 0.4.20: grått bara när beloppen stämmer i en annan enhet; fel i varje enhet är rött som förut |
| #126, #127 Fjolårets gemensamma koncernnot delad i två noter i år (pilotfynd 2026-12-18) | Fjolårets not med specifikation per dotterföretag och en rörelsetabell under en egen datumrubrik gav grått på varje rad i årets not och sex rader för organisationsnummer och säte. Rättat i 0.4.22: rörelsetabellen hör till noten (S8, S11), och specifikationen läses inte efter läge. Återskapat på påhittat testbolag; pilotens fil (skannat fjolår) är inte omkörd här. Väntar på pilotens omkörning |
| #128 Specifikationsnot utbruten ur fjolårets gemensamma not, org.nr och säte | Inte beslutat: ska specifikationen paras med fjolårets not på bolagsnamn, och ligger flyttade org.nr/säte inom v1? Noten ger i dag en grå rad som ny not |
| Pilotfynd 2026-12-18, inget issue än: utgående lika med ingående blårandig | I en anläggningsnot utan förändring under året var utgående anskaffningsvärden blårandig och delsumman för avskrivningarna grön. Rättat i 0.4.21: raden prövas som summa av den ingående raden och blir grön när den är prövad (S11). Väntar på pilotens omkörning |
| Pilotfynd 2026-12-16, inget issue än: delsumma prövad mot en rad för mycket (S1) | En delsumma i resultaträkningen som var 1 kr fel i jämförelseåret gav differensen 4 999 och följdfelet -5 000 på summan under. Rättat i 0.4.18: vid lika väljs raderna under närmaste rubrik. Kvar på pilotens fil: 1 kr på delsumman, som är en verklig differens i utkastet. Fjolårsfilen (14 skannade sidor) är inte avläst här. Väntar på version och pilotens omkörning |
| Pilotfynd 2026-12-16, inget issue än: beslutsraden som belopp | "Årsredovisningen beslutades 2026-  -" i ett utkast lästes som en rad med beloppet 0 i sista noten. Rättat i 0.4.18: raden hör till underskrifterna. Väntar på version och pilotens omkörning |
| Pilotens önskemål 2026-12-14: skulder senare än fem år inte större än balansräkningen (S13) | Delnot med avdragsrad (Förutbetalda låneomkostnader) prövades inte alls. Sedan 0.4.18 prövas notens summarad mot posten; delen före avdraget prövas inte. Räntor från koncernföretag prövades redan. Väntar på version och pilotens omkörning |

Mål 5 i avsnitt 2 är inte nått: piloten har inte godkänt verktyget för en större testgrupp.

## 9. Öppna frågor

1. Vilken version av det befintliga pluginet är den senaste? `plugin.json` säger 0.5.34, men `SKILL.md` hänvisar till
   ändringar upp till 0.6.57. (Albin)
2. Vilka bokslutsprogram och signeringsverktyg används hos pilotbyråerna? **Svar 2026-12-08:** Accrus
   systemkartläggning (31 byråer, sammanställd 2026-12-07). Bokslutsprogram: Capego 19, Visma Bokslut 6, Hogia
   Bokslut 5, Wolters Kluwer 2, Fortnox Bokslut & Skatt 1, Kapel 1 (plus Fortnox Avstämning och Excelmall som stöd
   för avstämning). Signeringsverktyg: Verified 8, Penneo 7, Capego SmartSign, Oneflow, Scrive och Visma Sign 3
   vardera, Accountec, Blick och Hogia Sign 2, Fortnox, Resly och Sign it 1. About Value: Capego, signerar med
   Capego SmartSign, Scrive och Fortnox. Grissle: Capego (koncern) och Kapel, signerar med Penneo.
   Testkorpusen har fått varianter för det som skiljer: smala mellanslag som tusentalsavgränsare (rättat i 0.3.1),
   belopp utan tusentalsavgränsare, typografiskt minus, sidfot med signerings-id och sidnummer och en bifogad
   signeringssida. Stämplar från alla tolv signeringsverktygen (på beloppsraden, i sidfot och sidhuvud, vriden i
   marginalen) prövades och gav inga falska larm. **Inte prövat:** riktiga pdf:er från respektive program. Varianterna
   är generiska och härmar inte ett visst programs exakta layout; det prövas när piloten kör egna filer.
   Tusentalspunkt ("1.234.567") stöds sedan 0.3.5, men bara med exakt tre siffror mellan punkterna.
3. Hur vanliga är skannade årsredovisningar? **Svar 2026-12-08:** vanliga. Piloten hämtar ofta årsredovisningar från
   Bolagsverket, och där är de inskannade papper. Bildavläsningen behöver därför komma med i v1; hur och när
   beslutas (se förslag i 6 om bildavläsningen).
4. Hur vill upprättarna se resultatet: Excel som speglar pdf:en, eller kommentarer direkt i pdf:en? **Svar
   2026-12-08:** Excel räcker i steg 1 (en pilotbyrå; övriga får gärna lämna synpunkter).
5. Var ska repot ägas långsiktigt (Accru-organisation på GitHub)?
6. Budget och resurser för en mer robust tjänst med databas. (Henrik, Robert)
7. Ska notnumret bli grönt i stället för beloppet när en post stämmer med sin not (issue #64)? Förslag från en
   pilotanvändare 2026-12-10, övriga har inte svarat. (Pilotgruppen)
8. Vad krävs för att piloten ska godkänna verktyget för en större testgrupp (mål 5), vilka ingår i gruppen och när
   startar den? (Pilotgruppen) **Delvis besvarad 2026-12-15:** kravspecifikationen ger kriterierna, tolkade i
   avsnitt 2.1. Tolkningen ska stämmas av med piloten. Vilka som ingår i testgruppen och när den startar är öppet.
9. Krav G2 säger att AI ska läsa av "när skript inte räcker". Avses bara skannade sidor, som i princip 3, eller
   också textfiler som koden läser fel? Förslag: bara skannade sidor; fel i textfiler rättas i koden. (Pilotgruppen)
10. Krav K4 nämner eget kapital som not hos större bolag. Det är inte prövat på en riktig fil. Kan piloten skicka en
    sådan årsredovisning? (Pilotgruppen)

## 10. Styrning

- Pilotkörningar på kunders årsredovisningar sker i Accrus godkända Claude-miljö. Den ansvariga medarbetaren svarar
  för kundens samtycke där uppdragsvillkoren kräver det och för dokumentation i uppdraget.
- Rapporten är ett utkast till underlag. Den intygar inte att årsredovisningen är korrekt.
