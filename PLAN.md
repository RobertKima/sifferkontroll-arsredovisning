# Plan: Sifferkontroll för årsredovisningar

Status: pilot pågår, uppdaterad 2026-12-14 (version 0.4.14). Fas 1 och 2 klara, fas 3 pågår (se avsnitt 8). Ägare: Robert Klima (Accru Partners). Pilot: About Value och Grissle.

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
  ett belopp i taget och mäter hur många ändringar som inte ger larm.

## 8. Faser (förslag, stäms av med piloten)

| Fas | Innehåll | Mål |
|---|---|---|
| 0 | Repo, plan, återkoppling till piloten per mail | 2026-12-08 |
| 1 | Inläsning + konverteringsmotor + S1–S2 på testkorpusen | Klar 2026-12-08 (bara påhittade testfiler) |
| 2 | S3–S8 + Excel-rapport + plugin med ett kommando | Klar 2026-12-08 (bara påhittade testfiler; testpaketets alla kända fel hittas) |
| 2b | Skannade pdf:er: sidbilder, två oberoende avläsningar, jämförelse i kod | Klar 2026-12-08 (prövat med genererade sidbilder och läsningar ur facit; Claudes avläsning av riktiga skanningar är inte prövad) |
| 2c | Varianter för programmen och signeringsverktygen i systemkartläggningen | Klar 2026-12-08 (0.3.1; generiska varianter, inte riktiga pdf:er från programmen) |
| 3 | Pilot hos About Value och Grissle, S9 till S11, rättningar | Pågår v. 51–52. Version 0.4.14 (2026-12-11) är ute hos piloten. Läget står i avsnitt 8.1, historiken per version i [docs/versionshistorik.md](docs/versionshistorik.md) |
| 4 | Utökad testgrupp (Henrik), skannade pdf:er från Bolagsverket i skarp miljö | Före årsskiftet |
| 5 | Bred utrullning till byråerna; separat beslut om tjänst med databas | Efter årsskiftet |

### 8.1 Läge 2026-12-14

Mätt på main efter 0.4.14:

- Testsviten: 2289 godkända, 1 överhoppad (ett valfritt beroende).
- Testbanken, 18 filer, ingen sämre än facit 0.4.14. Nio verkliga årsredovisningar: 1 633 av 1 806 belopp avprickade
  (90 %) och 4 avvikelser, som inte är granskade var för sig här. Nio påhittade testfall med planterade fel:
  1 435 av 1 605 avprickade och 36 avvikelser.
- Mutationsspärren på samma bank: av 3 068 avprickade belopp ger 7 inget larm när beloppet ändras med 100, och 47
  när det ändras med 3.
- Avläsningen är prövad på tre verkliga skannade fjolårsfiler från piloten (issue #94, 2026-12-16): efter rättningarna
  lästes alla belopp lika i båda läsningarna, och summorna i de avlästa filerna stämmer. Utfall, fel och det som
  återstår: [docs/avlasning-verkliga-skanningar.md](docs/avlasning-verkliga-skanningar.md). En av bankens
  fjolårsfiler är skannad; regressionen har inga läsningar av den, så S8 uteblir där som förut.

Öppna issues:

| Issue | Vad som återstår |
|---|---|
| #61 Sidnummer som belopp | Rättat i 0.4.9. Väntar på att pilotens skannade fil körs om |
| #63 Eget kapital-tabellen | Del 1 till 3 rättade i 0.4.9, inte bekräftade på pilotens fil. Del 4 (fler kontroller mot tabellens rader, troligen Utdelning mot fjolårets resultatdisposition) väntar på besked om vilka rader som avses |
| #64 Notnumret grönt i stället för beloppet | Prototyp bakom `--notnummer-gront`. Väntar på pilotgruppens beslut |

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
   startar den? (Pilotgruppen)

## 10. Styrning

- Pilotkörningar på kunders årsredovisningar sker i Accrus godkända Claude-miljö. Den ansvariga medarbetaren svarar
  för kundens samtycke där uppdragsvillkoren kräver det och för dokumentation i uppdraget.
- Rapporten är ett utkast till underlag. Den intygar inte att årsredovisningen är korrekt.
