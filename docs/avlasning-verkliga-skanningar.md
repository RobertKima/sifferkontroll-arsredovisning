# Avläsning av verkliga skanningar (issue #94, 2026-12-16)

Första gången avläsningen prövades på riktiga skanningar. Tre fjolårsfiler från piloten, 51 skannade sidor i 300 dpi:

| Fil | Sidor | Textlager |
|---|---|---|
| Bokslutsprogram, räkenskapsår 2024 | 20 | inget |
| Signerad med Scrive, räkenskapsår 2024 | 15 | bara signeringsstämpeln på sida 1–13, verifikat på 14–15 |
| Bokslutsprogram, signerad med Oneflow, brutet räkenskapsår 2025 | 18 | inget |

För den signerade filen finns årets årsredovisning i testbanken (samma bolag, och fjolårsfilen är samma fil som
bankens fjolårsfil), så där mättes jämförelsen med fjolåret (S8). De två andra kördes som egna årsredovisningar.
Deras summor, balans och noter är då ett prov på att läsningarna inte bara är lika utan också rätt.

Läsningarna gjordes som skillen beskriver: underagenter, alla i samma våg. Varje agent fick fyra eller fem sidor av
samma läsning, så att det blev 11 agenter per våg i stället för en agent per läsning (102). Läsning A och läsning B av
samma sida gjordes alltid av olika agenter, och ingen agent såg den andra läsningen. Läsningarna är låsta och
sparade utanför git; siffrorna nedan är räknade av programmet.

## Utfall

| | Signerad | Bokslutsprogram 1 | Bokslutsprogram 2 |
|---|---|---|---|
| Avlästa sidor (före underskrifterna) | 13 | 17 | 14 |
| Belopp lika i båda läsningarna, före rättningen | 206 av 206 | 161 av 214 | 149 av 275 |
| Belopp lika i båda läsningarna, efter rättningen | 206 av 206 | 208 av 208 | 252 av 252 |
| Summor som stämmer (S1 och S5) | ej mätt | 48 | 77 |
| Avvikelser i den avlästa filen | ej mätt | 1 (S7, se nedan) | 0 |
| Jämförelse med fjolåret (S8) i årets fil | 99 stämmer, 1 kan ej, 0 avviker | ingen årsfil | ingen årsfil |

I årets fil för det signerade bolaget gick avprickade belopp från 182 till 199 av 207 när fjolåret lästes av, utan
avvikelser.

Antalet belopp sjönk efter rättningen (214 till 208, 275 till 252) eftersom arkivnummer och signeringsstämplar inte
längre räknas som belopp.

Tid och kostnad: varje våg tog 1–1,5 minuter med 11 parallella agenter, och varje agent använde 90 000–125 000
tokens. 102 läsningar blev ungefär 2,4 miljoner tokens. Första körningen med den signerade filen, med årets
kontroller och uttaget av 13 sidbilder, tog ungefär 8 sekunder.

## Vad som fungerar

- **Klassningen.** Alla 51 sidor klassas som bild. Scrive-stämpeln på sida 1–13 i den signerade filen räknas inte
  som text, och verifikatsidorna 14–15 läses ur textlagret.
- **Siffrorna.** Ingen läsare skrev `[?]` i läsning A. I läsning B skrevs `[?]` fem gånger, på sidor i början av en
  fil. Efter rättningen nedan lästes varje belopp lika i båda läsningarna.
- **Läsningarna är troligen rätt, inte bara lika.** I de två filerna som kontrollerades som egna årsredovisningar
  stämmer alla 125 summor (S1 och S5), balansen (S2) och årets resultat (S3). Två läsningar som är fel på samma sätt
  skulle oftast ge en summa som inte stämmer.
- **Underskrifterna.** Sidorna efter underskrifterna (revisionsberättelse, verifikat) används inte, också när de
  har lästs av.

## Vad som inte fungerade (rättat i #94)

1. **Fjolårets avläsning startade inte utan kommando.** Sedan 0.4.5 (issue #42) krävde den flaggan
   `--avlas-fjolar`, och skillen skulle fråga användaren först. Nu startar avläsningen direkt, enligt pilotens krav
   G1 (2026-12-15). Ingen rapport skrivs förrän fjolåret är avläst. `--utan-avlasning-fjolar` används bara när
   användaren själv avstår. Misslyckas avläsningen (krav G3) blir det slutkod 3 utan rapport: en sidbild går inte
   att ta ut, eller inget belopp på de skannade sidorna lästes lika i båda läsningarna. Enstaka osäkra belopp blir
   som förut grå.
2. **Läsarna skrev samma sak på olika sätt, och beloppen kastades.** Före rättningen användes bara 161 av 214 och
   149 av 275 belopp. Nästan alla de övriga (137 av 179) blev osäkra av skälet "olika kolumner eller enhet", inte för
   att en siffra lästes olika. Orsakerna:
   - Ett arkivnummer som står lodrätt i marginalen skrevs av i den ena läsningen och inte i den andra. Numret lästes
     som ett belopp i en egen kolumn, och hela tabeller fick olika kolumner.
   - En signeringsstämpel i sidfoten ("Transaktion … Signerat …") skrevs av i bara den ena läsningen.
   - Sidhuvudet skrevs ibland med `|` före sidnumret, så att sidnumret blev ett belopp.
   - En rubrik som står på samma tryckta rad som kolumnrubrikerna skrevs ibland på en rad och ibland på två.

   Rättning: programmet gör de här skrivsätten lika i båda läsningarna innan de jämförs
   (`avlasning.normalisera`). Inget belopp ändras, och ingen läsning väger tyngre än den andra. Instruktionen till
   läsarna säger också hur de ska skrivas. Siffrorna efter rättningen kommer från samma låsta läsningar.
3. **Instruktionen sa inte att halvorna överlappar.** Halvorna för läsning B överlappar med 4 % av sidhöjden, så
   en läsare kan skriva mittraderna två gånger. Raden lades till före läsningarna, så effekten är inte mätt.
4. **Signeringsrad som skiljer sig mellan sidorna.** Pilotens fil klassades redan rätt, eftersom stämpeln är
   densamma på varje sida. En stämpel med sidnummer eller ett id per sida gjorde sidan till en textsida. Nu räknas en
   rad som bara är en signeringsstämpel inte som text på en sida som en bild täcker.

## Vad som återstår

- **En S7-avvikelse i en av filerna.** Dispositionen står i kr och balansräkningen i tkr. Efter omräkning skiljer
  de sig med lite mer än en tkr. Båda läsningarna är lika, så det är troligen avrundning i dokumentet och inte en
  felläsning, men det är inte granskat mot sidbilden. Frågan är om S7 ska avrunda kronbeloppet innan det jämförs.
- **Varningen "lika i varje tecken" ger falsklarm på rena skanningar.** Tre av 51 sidor, tabellsidor med 30–39
  belopp, lästes teckenidentiskt av olika agenter. På tydliga skanningar i 300 dpi händer det. Varningen säger att
  programmet inte kan visa att läsningarna var oberoende, vilket är sant, men den kommer också när de var det.
- **S8 är bara mätt på en fil**, eftersom årets filer för de två bokslutsprogramfilerna saknas.
- **Inte prövat:** Claude Chat utan underagenter (läsning B i samma samtal), skanningar i lägre upplösning, sneda
  sidor och handskrivna belopp.
