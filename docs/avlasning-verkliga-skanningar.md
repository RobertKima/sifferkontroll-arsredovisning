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
  Åtgärdat i issue #112: lika läsningar noteras bara i loggen och i dokumentet.
- **S8 är bara mätt på en fil**, eftersom årets filer för de två bokslutsprogramfilerna saknas.
- **Inte prövat:** Claude Chat utan underagenter (läsning B i samma samtal), skanningar i lägre upplösning, sneda
  sidor och handskrivna belopp.

# Fas 4: åtta skannade årsredovisningar (0.4.15, 2026-12-16)

Fas 4-gruppen skickade 25 årsredovisningar 2026-12-15. Åtta av dem saknar textlager helt och lästes av med 0.4.15
som skillen beskriver. Det var första gången årets fil (inte fjolårets) lästes av på riktiga skanningar. Filerna
kommer från flera bokslutsprogram, och några är signerade med en e-signeringstjänst. Ingen hade en fjolårsfil, så
jämförelsen med fjolåret (S8) prövades inte.

Läsningarna gjordes i underagenter, alla i samma våg: 18 agenter för läsning A och 21 för läsning B, med 3–7 sidor
var. Läsning A och B av samma sida gjordes alltid av olika agenter. Varje agent använde 90 000–122 000 tokens, totalt
ungefär 4 miljoner för 84 sidor. En våg tog under en minut. Läsningar och rapporter ligger utanför git.

## Utfall

| Fil | Sidor (avlästa före underskrifterna) | Belopp lika i båda läsningarna | Avprickade | Röda | Bedömning av de röda |
|---|---|---|---|---|---|
| 1 | 11 (8) | 178 av 178 | 160 av 176 | 2 | falsklarm, #96 |
| 2 | 8 (8) | 148 av 148 | 115 av 146 | 2 | falsklarm, #96 |
| 3 | 14 (11) | 226 av 231 | 158 av 189 | 2 | falsklarm, #96 |
| 4 | 16 (9) | 151 av 151 | 133 av 147 | 2 | falsklarm, #96 |
| 5 | 8 (8) | 137 av 137 | 128 av 137 | 0 | |
| 6 | 7 (7) | 128 av 128 | 115 av 128 | 1 | verklig avvikelse i dokumentet (S6, se nedan) |
| 7 | 8 (8) | 112 av 112 | 103 av 112 | 0 | |
| 8 | 12 (9) | 196 av 196 | 172 av 194 | 6 | 2 falsklarm #96, 4 falsklarm #106 |
| **Summa** | **84 (68)** | **1 276 av 1 281** | **1 084 av 1 229 (88 %)** | **15** | **14 falsklarm, 1 verklig** |

"Avprickade" är prövade och stämmer plus bara i summa. Varje rött belopp är jämfört med sidbilden.

## Vad det visar

- **Avläsningen håller.** Alla åtta filer lästes av. 1 276 av 1 281 belopp lästes lika i båda läsningarna. De fem
  som skilde sig var tre sidnummer i en innehållsförteckning, som inte kontrolleras, och två belopp i en not där en
  rubrikrad över dotterföretagen bara fanns i den ena läsningen. De blev grå, inte röda. Ingen avvikelse beror på en
  felläsning: ingen summa, ingen balans och inget årets resultat avviker, utom där enheten blev fel (#106).
- **Underskrifterna.** I fyra filer slutade avläsningen vid underskrifterna, och 16 sidor revisionsberättelse och
  signeringslogg användes inte. Läsning A gjordes ändå för alla sidor, eftersom programmet först ser var
  underskrifterna står när läsningarna finns. Läsning B begärdes också för sidorna efter underskrifterna.
- **Signeringsstämpeln** (ett id i sidfoten) i en fil togs bort som sidfot och blev inget belopp.
- **Falsklarm finns kvar** (krav 2 i pilotens kravspec). Ingen av orsakerna har med skanningen att göra.
  - #96 (S4, medelantalet anställda jämförs med Personalkostnader): 10 av 14. Fem av åtta filer har en personalnot
    med bara medelantal, och resultaträkningen hänvisar till den.
  - #106 (ny): dokumentets enhet tas från flerårsöversiktens "Belopp i Tkr", fast resten av årsredovisningen står i
    kronor. Balansräkningens andra sida tappar dessutom sin "Belopp i kr". S3 och S7 räknar då om mellan kr och
    tkr: 4 av 14.
- **Den verkliga avvikelsen.** I en fil stämmer soliditeten för fjolåret i flerårsöversikten inte med fjolårets
  kolumn i balansräkningen. Siffran i översikten går ihop med en balansräkning där en negativ kassa och en negativ
  skatteskuld är omförda. Troligen är den hämtad ur fjolårets årsredovisning utan att räknas om. Det är en avvikelse
  i dokumentet, inte i programmet. Den ansvariga medarbetaren bedömer den.

## Vad som återstår

- **Varningen "lika i varje tecken"** kom på 16 av 68 avlästa sidor (förut 3 av 51). Agenterna var olika och såg
  aldrig den andra läsningen, så varningen är ett falsklarm på alla 16. På rena skanningar av tabellsidor är
  teckenidentiska läsningar vanliga, och varningen bör ses över innan den visas för användare. Åtgärdat i issue
  #112: varningen visas inte längre, och sidorna noteras bara i loggen och i dokumentet.
- **Läsning B efter underskrifterna** kostar tokens utan att användas, här 16 av 84 sidor. Programmet kunde begära
  läsning B bara för sidorna före underskrifterna, när läsning A visar var de står.
- **Fas 4-gruppens fjolårsfil** (en skannad fjolårsfil till en av textfilerna) är inte avläst.
