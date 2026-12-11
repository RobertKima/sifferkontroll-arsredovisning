# Plan: Sifferkontroll för årsredovisningar

Status: utkast, 2026-12-08. Fas 1 och 2 klara (se avsnitt 8). Ägare: Robert Klima (Accru Partners). Pilot: About Value och Grissle.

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

## 4. Principer

1. **Läs av exakt.** Årsredovisningens egen uppställning är facit för strukturen. Ingen mall bestämmer var en rad
   hör hemma.
2. **Konvertera först, kontrollera sedan.** All inläsning landar i ett gemensamt format. Kontrollerna vet inget om
   Capego, Penneo eller pdf:er.
3. **Kod räknar, AI räknar aldrig.** Alla kontroller är deterministiska Python. AI används bara för att starta
   körningen och för att läsa av skannade sidor: två oberoende läsningar som koden jämför, och bara belopp som
   lästs lika används.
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

Avrundning: i tkr/Mkr godtas högst en enhet per rad, som i dag. Belopp i olika enheter (flerår i tkr, RR i kr) räknas om till den grövre enheten och
en enhet godtas. Detaljer och utdataformatet: [docs/kontroller-1.md](docs/kontroller-1.md).

### 5.4 Rapport

En Excel-fil som speglar årsredovisningen rad för rad, med årets och fjolårets belopp. Varje belopp får färg:
grön (stämmer), röd (avviker, med beräknat värde i kommentar), grå (kunde inte kontrolleras, med skäl). Först en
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

## 8. Faser (förslag, stäms av med piloten)

| Fas | Innehåll | Mål |
|---|---|---|
| 0 | Repo, plan, återkoppling till piloten per mail | 2026-12-08 |
| 1 | Inläsning + konverteringsmotor + S1–S2 på testkorpusen | Klar 2026-12-08 (bara påhittade testfiler) |
| 2 | S3–S8 + Excel-rapport + plugin med ett kommando | Klar 2026-12-08 (bara påhittade testfiler; testpaketets alla kända fel hittas) |
| 2b | Skannade pdf:er: sidbilder, två oberoende avläsningar, jämförelse i kod | Klar 2026-12-08 (prövat med genererade sidbilder och läsningar ur facit; Claudes avläsning av riktiga skanningar är inte prövad) |
| 2c | Varianter för programmen och signeringsverktygen i systemkartläggningen | Klar 2026-12-08 (0.3.1; generiska varianter, inte riktiga pdf:er från programmen) |
| 3 | Pilot hos About Value och Grissle, S9, rättningar | Pågår v. 51–52 (0.4.14, 2026-12-11: fyra layouter som lämnade belopp okontrollerade i testbankens verkliga filer: skattenotens summor (Skatt på årets resultat, Redovisad skattekostnad) stäms av, en lång mellanrubrik delar inte kassaflödesanalysen, en resultatdisposition där summan står med bara enheten som text (kronor) och första raden heter Balanserade vinstmedel kontrolleras, och kolumnen Fritt eget kapital jämförs med balansräkningens summa också när den saknar namn. 0.4.13, 2026-12-11: eget kapital-tabellen i e-signerade filer får beloppen i rätt kolumn också på rader med tomma celler (#86), funnet med en oberoende kolumnkontroll mot pdf:ens positioner. 0.4.12, 2026-12-11: ur en genomgång mot verkliga filer, där ett belopp i taget ändrades för att se om kontrollerna larmar: avrundningstoleransen i summor följer antalet rader (en enhet för två och tre rader, förut en per rad), soliditet utan angiven definition avviker när ingen vanlig definition stämmer (#82), en post med två noter jämförs med notens summarad med postens namn (#83), ett jämförelsetal på en rad som inte finns i fjolårets not avviker (#84, pilotens önskemål), noten Skulder som avser flera poster paras med balansraden under samma rubrik (#85), Driftnetto och Årets vinst/förlust räknas som summor i resultaträkningen, och `verktyg/mutation.py` mäter på testbanken hur många avprickade belopp som kan ändras utan larm. 0.4.11, 2026-12-11: ur pilotens återkoppling på tolv årsredovisningar: fjolårsfiler från e-signeringstjänst läses med rätt kolumner (#77), S10 räknar återförda nedskrivningar och avskrivning i uppskrivningsblock (#78), notenhet ärvs över sidbrott (#79), eget kapital-tabellens belopp i rätt kolumn (#80), Årets resultat i balansräkningen är aldrig en summa (#81), och `verktyg/regress.py` jämför en testbank utanför repot mot ett facit före varje ihopslagning. 0.4.10, 2026-12-10: ur pilotens fem sista meddelanden och en körning på nio påhittade testfall med facit och en publicerad årsredovisning (filerna ligger inte i repot). Principnoten tas bort ur avläsningen och de blå ränderna är ljusare (issue #69). Ny kontroll S11: årets ingående värden i noterna mot jämförelsekolumnens utgående och mot fjolårets fil (issue #70). Not Skulder som avser flera poster: beloppet i den inledande texten jämförs med uppdelningens summa i fler formuleringar, osäkert belopp ger kan ej kontrolleras (issue #71). Spärrar i koden: läsning B tas emot först när läsning A är låst, inlämnade läsningar skrivskyddas och kontrolleras, teckenidentiska läsningar ger en varning, rapporter skrivs aldrig i ett git-repo; Hogia-layout prövad på en påhittad sida (issue #72). Varje ström i pdf:en tolkas en gång, och skill och command ger färre turer; programmet går från 7,3 till 4,4 s på det tyngsta riktiga paret med samma utdata (issue #73). S1: rubriken avgränsar summan, förutbetalda och upplupna kostnader dras aldrig av, och samma följd gäller i alla kolumner; en felsumma i testbanken blev förut grön (issue #74). S10 räknar årets avskrivningar på uppskrivet belopp (issue #75; ett falsklarm i den publicerade årsredovisningen). En hänvisning till en not som saknas avviker i stället för att vara grå (beslut 2026-12-10). Ett belopp som inte kunde läsas säkert och ändå avviker behåller skälet; förut sade rapporten att läsningarna gav samma belopp. Mätt: de tre riktiga paren 149 av 166, 170 av 207 och 319 av 393 avprickade, inga avvikelser; testbanken fångar de inplanterade fel som syns i en pdf utom kassaflödesanalysen, som ingen kontroll omfattar. Inte prövat: pilotens egna filer för #69, #70, #71 och Hogia, och turerna i en riktig Claude-session. (0.4.9, 2026-12-10: ur pilotens återkoppling och en körning på tre riktiga årsredovisningspar (filerna ligger inte i repot). Avläsningen avbryts efter underskrifterna, så att en efterhängd revisionsberättelse och signeringstjänstens logg inte läses; underskrifterna känns också igen på raden "Min revisionsberättelse har lämnats" när rubrik och ort-och-datum-rad saknas, och räkenskapsåret läses när datumen har hårt bindestreck (issue #60, #66). Sidnummer i fler former tas bort, också på avlästa skannade sidor, och ett ensamt tal stryks bara när det följer sidornas numrering (issue #61; inte bekräftat mot pilotens fil). Äldre år i flerårsöversikten jämförs med fjolårets översikt också när översikten är delad i flera tabeller eller ett nyckeltal har bytt till ett synonymt namn (issue #62). Kolumnrubrikerna i eget kapital-tabellen förs samman efter sina lägen i stället för med två specialfall, och Årets resultat stäms av mot resultaträkningen (issue #63, del 1 till 3; del 4 väntar på piloten). En rad som står förskjuten i sidled placeras i kolumnerna när avstånden mellan beloppen bara passar en följd av kolumner, med en anmärkning i rapporten, och en rad med ett osäkert belopp räknas som osäker i alla kolumner (issue #65; två falska avvikelser på en riktig fil före rättningen). Ett organisationsnummer ensamt på en rad i sidhuvudet tas bort, så att en not som fortsätter på nästa sida inte delas, och notens enhet härleds ur samma rader som S4 jämför (issue #67). Prototyp bakom växeln `--notnummer-gront`, av som standard: notnumret blir grönt i stället för beloppet när notkopplingen stämmer (issue #64; beslutet är öppet). Mätt på de tre paren: 149 av 166, 170 av 207 och 318 av 393 avprickade belopp, inga avvikelser; före rättningarna 149, 163 och 308, med två falska avvikelser i det andra paret. Två av de tre fjolårsfilerna är skannade och lästes inte av, så S8 är bara prövad på ett par. 0.4.8, 2026-12-09: grönt betyder att beloppet självt är prövat, som summa eller mot en annan del av årsredovisningen eller fjolåret. Ett belopp som bara ingår i en summa som stämmer får den egna statusen Bara i summa, med blå ränder och förklaring (issue #43, från Anna; huvudsessionens beslut på ägarens uppdrag). Målet i avsnitt 2 och golvet i testerna mäts som förut på avprickade belopp, alltså prövade och bara i summa tillsammans; de två talen redovisas var för sig. I testfilerna är ungefär hälften av beloppen prövade utan fjolårsfil och tre fjärdedelar med. Ny kontroll S10: summan av årets avskrivningar i anläggningsnoterna mot avskrivningsraden i resultaträkningen; koncernredovisning och funktionsindelad resultaträkning utan avskrivningsrad ger ingen kontroll, leasingnoter kan inte kontrolleras (issue #48). Inte prövat på pilotens filer, och blå ränder är inte granskade i Excel. 0.4.7: eget kapital-tabellen kontrolleras också när kolumnrubrikerna är högerställda på två rader utan etikett till vänster, och när raderna är daterade ("Eget kapital 2025-12-31"); en daterad rad jämförs med balansräkningens kolumn för året datumet avser, och ett datum mitt i året kan inte kontrolleras (issue #40). En Summa-rad i en not med en enda rad avviker när den inte är lika med raden, och en notsumma som är större än posten också läst i kronor avviker fast notens enhet inte går att fastställa, eftersom den då är större i varje enhet (issue #47). Flerårsöversikten känns igen under rubrikerna "Ekonomisk översikt", "Flerårsöversikt, belopp i tkr" och med delat ord (issue #52; om det var pilotens fall är inte bekräftat). Två verkliga bolagsnamn togs bort ur en kommentar i inläsningen. Inte prövat på pilotens filer. 0.4.6: rättningar efter en körning på två pilotårsredovisningar från samma bokslutsprogram (filerna ligger inte i repot). En avsnittsrubrik som står på samma rad som kolumnrubrikerna med årtal i stället för datum ("Resultaträkning   Not   2026   2025") kastades, eftersom årtalen läses som belopp: resultaträkningen blev inget eget avsnitt, S3 kördes inte alls, S1 prövade ingen delsumma i resultaträkningen och S4 kunde inte para en not mot en post där (issue #38). Enhetsmeningen i singular ("redovisas alla belopp i tusental kronor") känns igen; förut lästes hela årsredovisningen som kronor och gav tre falsklarm i S6 och S7 på en ren fil (issue #39). En not som avslutas med en rad som heter precis som posten prövas mot den raden i stället för mot en Summa-rad som kan vara summan av en delgrupp (issue #41). Testkorpusen har varianten rubrik_pa_kolumnraden i alla filer. Mätt på de två pilotfilerna: 265 till 297 respektive 129 till 159 avprickade belopp, och noll avvikelser i båda, mot tre respektive en falsk avvikelse före. Kvar på samma filer: eget kapital-tabellen kontrolleras inte när kolumnrubrikerna står på två rader (issue #40). 0.4.5, 2026-12-09, ur pilotens återkoppling: en skannad fjolårsfil stoppar inte längre körningen; årets kontroller körs, S8 uteblir med skälet, avläsningen av fjolåret är ett val (`--avlas-fjolar`) och slutkod 6 betyder klart utan avvikelser men utan jämförelse med fjolåret (issue #42). Grå kommentarer säger skälet först och det som stämde efteråt, med etiketten "Ej helt kontrollerat" när något stämde (issue #45). Fliken Årsredovisning har två kontrollkolumner, en för årets belopp och en för jämförelseåret (issue #44). En marginaljusterad mening med belopp och valutaord läses som löptext och inte som tabellrad, så att parentesen är jämförelseåret och inte minus (issue #49, #53); summan i noten Skulder som avser flera poster avviker när notens enhet inte går att fastställa och summan är fel i kr, tkr och Mkr. S8 räknar om mellan kr och tkr också för tabeller som inte anger sin enhet (issue #50). Rapporten skriver tabellens enhet som kontrollen bestämde den, och rubriken "Resultatdisposition (kronor)" känns igen (issue #51). Inte prövat på pilotens filer. 0.4.4: en delnot som inte anger sin enhet tar den från notavsnittets övriga noter, när de noter vars enhet går att fastställa alla står i samma enhet (issue #36, beslut 2026-12-09). En not räcker som underlag när ingen annan säger emot; en not som bara har ärvt dokumentets enhet räknas inte. Därmed avviker en delnot som är större än posten igen i en årsredovisning i tusental. Känd kostnad: en delnot som ensam står i kronor utan att säga det, bland noter i tkr, läses i tkr och kan ge ett falsklarm; kommentaren säger varifrån enheten kom. Inte ändrat: noten Skulder som avser flera poster har samma läge när ingen rad är lika med sin balansrad. Inte prövat på pilotfilerna. 0.4.3, 2026-12-09: S4 och S6 bestämmer tabellens enhet med samma kod som S3 och S7 (issue #33). Påhittade testfall med en not respektive en flerårsöversikt i kronor utan enhetsrubrik i en årsredovisning i tusental gav falsklarm i alla vägar i S4 och i S6 före rättningen; S9 hade inte felet. En del av posten räknas nu om mellan enheter. En delnot utan angiven enhet som var större än posten bara läst i tkr blev i 0.4.3 kan inte kontrolleras; det ändrades i 0.4.4. Inte ändrat: S5 tar toleransen ur tabellens enhet, och S8 mot fjolårets noter och översikt med ärvd enhet är inte prövat. Inte prövat på pilotfilerna. 0.4.2, 2026-12-09: det som återstod efter 0.4.1. Varje tabell i `dokument/1` säger varifrån dess enhet kommer (`enhet_kalla`: tabell, avsnitt, rader eller dokument), och S3 bestämmer eget kapital-tabellens enhet med samma kod som S7: en påhittad tabell i kronor i en årsredovisning i tusental gav 10 falsklarm före rättningen (issue #25, #26). En enhet som står vid dispositionen gäller nu före härledningen, också när den är lika med dokumentets. Samma notnummer på flera rader i resultaträkningen prövas mot radernas summa när raderna har samma tecken; har de olika tecken räknas de aldrig ihop (issue #27; antagandet att noten avser raderna tillsammans också när de heter olika är inte bekräftat av piloten). Inte prövat på pilotfilerna. 0.4.1, 2026-12-09: rättningar efter Lisas tre pilotfiler, som gav 23 % avprickning och 56 falsklarm med grön svit. Bolagsnamnet tas ur sidhuvudet när försättsbladet saknar det, och ett räkenskapsår som bara anges som årtal känns igen (issue #18, #19). Avstavade kolumnrubriker på två rader i eget kapital-tabellen räknas i stället för att placeras efter läge, och ett enhetsfält i raden (tkr, %) hör inte till radnamnet (issue #22, #20). Resultatdispositionen i kronor jämförs med balansräkningen i tusental; anger dispositionen ingen enhet härleds den som den enda enhet där raderna stämmer, annars kan den inte kontrolleras (issue #23, beslut 2026-12-09: härledningen behålls, och avrundningen är en hel enhet i den grövre enheten). En not vars nummer står på flera balansrader prövas mot radernas summa (issue #24). En notrad som bara är en del av posten blir inte grön av att 0 saknas i fjol (issue #7). Testkorpusen härmar pilotmönstren och sviten bevakar ett golv för avprickningen: 90 % utan fjolår, 97 % med (issue #21). Inget av detta är prövat på pilotfilerna; de finns inte i repot. 0.4.0, 2026-12-09: kolumnerna hittas i pdf:er från bokslutsprogrammen: teckenstorlek 1 med skalning via textmatrisen, och summarader som ligger längre till höger än delraderna (issue #16, #17). 0.3.7, 2026-12-08: sidhuvud och sidfot som upprepas på flera sidor läses inte (issue #11; rader med belopp, också korta i tkr, står alltid kvar), och en not som bara specificerar koncerninterna räntor blir aldrig grön, bara röd om den är större än resultaträkningens rad (issue #12; formuleringarna är inte bekräftade av piloten). 0.3.6, 2026-12-08: efter Annas kommentarer (issue #1, #2, #3, #5) blir en enradig not inte grön av sin summa, delnoter och noten Skulder som avser flera poster prövas bara med att noten inte är större än posten (rad för rad, och notens summa mot beloppet i texten), rapporten visar kontrollernas namn i klartext och fjolårets rad, sida och belopp, och 0 i jämförelsekolumnen blir inte grönt när en rad i fjol inte kunde paras; varför ett belopp i Annas skuldnot blev grönt är inte bekräftat på hennes fil. Avskrivningstider mot fjolåret (#4) väntar på beslut om v1 eller v2. S9 och tusentalspunkt i 0.3.5; S9 är inte prövad på en verklig årsredovisning med belopp i texten. 0.3.2–0.3.4, 2026-12-08: rättningar efter Grissles två första årsredovisningar; del av en post som är större än posten markeras som avvikelse; grönt bara när allt som prövades stämmer; byte kr/tkr och olika decimaler noteras; mindre brus i jämförelsen med fjolåret: förfallotider paras oavsett formulering, en rad per not som saknas i fjol, ensamma summarader och redovisningsprinciperna jämförs inte) |
| 4 | Utökad testgrupp (Henrik), skannade pdf:er från Bolagsverket i skarp miljö | Före årsskiftet |
| 5 | Bred utrullning till byråerna; separat beslut om tjänst med databas | Efter årsskiftet |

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

## 10. Styrning

- Pilotkörningar på kunders årsredovisningar sker i Accrus godkända Claude-miljö. Den ansvariga medarbetaren svarar
  för kundens samtycke där uppdragsvillkoren kräver det och för dokumentation i uppdraget.
- Rapporten är ett utkast till underlag. Den intygar inte att årsredovisningen är korrekt.
