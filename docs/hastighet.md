# Hastighet: turer, anrop och programtid (issue #73)

Det mesta av tiden ligger i turerna runt programmet. Programmet tar några sekunder; varje tur i Claude tar
gissningsvis 5 till 15 sekunder, och en sidbild som läses av tar längre. Den här sidan räknar turer, verktygsanrop
och sidbilder steg för steg enligt `commands/sifferkontroll.md` och `skills/sifferkontroll/SKILL.md`, före och
efter ändringarna i issue #73, och visar programtiden mätt på påhittade bolag.

Mätt och uppskattat hålls isär: programtiderna och antalet tolkningar är **mätta** på syntetiska filer (testbolagen
i `tests/testkorpus`, påhittade). Turer och anrop är **räknade ur skillens och commandens text**, alltså vad
instruktionerna leder till, inte uppmätt i en Claude-session. Tiden per tur är en gissning.

Förutsättningar i räkningen: Claude Code, `/sifferkontroll årets.pdf fjolårets.pdf`, en verklig kunds fil där
AI-policyn inte är prövad i konversationen, 7 sidor (som testbolaget HOL-REN).

## Textfil (pdf med textlager)

| Steg | Före: turer | Före: anrop | Efter: turer | Efter: anrop |
|---|---|---|---|---|
| Ladda skillen `sifferkontroll` (commanden hänvisar dit) | 1 | 1 | 1 (med policyn) | 1 |
| Pröva AI-policyn (skillen säger det under Innan körningen) | 1 | 1 | samma tur | 1 |
| Kör `kor.py` | 1 | 1 | 1 | 1 |
| Öppna rapporten för kontroll (var inte förbjudet) | 0–1 | 0–1 | 0 (förbjudet) | 0 |
| Svar | 1 | 0 | 1 | 0 |
| **Summa** | **4–5** | **3–4** | **3** | **3** |

Är AI-policyn redan prövad i konversationen laddas skillen i samma svar som körningen: **2 turer, 2 anrop** (före:
3–4 turer). Inga sidbilder läses.

## Skannad fil (7 sidor, med underagenter)

| Steg | Före: turer | Före: anrop | Sidbilder | Efter: turer | Efter: anrop |
|---|---|---|---|---|---|
| Ladda skillen och pröva AI-policyn | 2 | 2 | 0 | 1 | 2 |
| Kör `kor.py`: slutkod 5, sidbilderna tas ut | 1 | 1 | 0 | 1 | 1 |
| Läs `uppdrag.json` (instruktionen) och ge ett kort besked | 1 | 1 | 0 | 1 | 1 |
| Avläsning: 2 × 7 = 14 underagenter samtidigt | 1 | 14 (+ cirka 28 i underagenterna) | 14 | 1 | 14 (+ 28) |
| Kör `kor.py` igen | 1 | 1 | 0 | 1 | 1 |
| Svar | 1 | 0 | 0 | 1 | 0 |
| **Summa i huvudsessionen** | **7** | **19** | **14** | **6** | **19** |

Utan underagenter läser huvudsessionen själv: läsning A ur hela sidan och läsning B ur två halvor, alltså 3
sidbilder och cirka 5 anrop per sida. För 7 sidor blir det 21 sidbilder och 35 anrop, i minst 7 till 14 turer bara
för avläsningen.

Avläsningen ändras inte i issue #73 (issue #72 ändrar den samtidigt). Förslagen för den står i kommentaren på issue
#73 och i avsnittet nedan; den största risken är att programmets utskrift ber om att sidorna läses i ordning med en ny
körning efter underskrifterna, medan skillen ber om alla läsningar samtidigt. Följs utskriften sida för sida blir
det upp till en extra körning och tur per sida.

## Programmet (mätt)

Median av fem körningar av `kor.py` med fjolåret och rapport, samma maskin. "Tung" är samma årsredovisning med tre
gånger så många sidor och varje tecken satt med egen kerning (`TJ`), som många bokslutsprogram skriver pdf:en; det
ger en körtid i nivå med de riktiga filerna (2 till 8 sekunder).

| Fil (påhittat bolag) | Sidor per år | Före | Efter |
|---|---|---|---|
| KON-REN, text-pdf | 6 | 0,72 s | 0,65 s |
| HOL-REN, text-pdf | 7 | 0,79 s | 0,69 s |
| KON-REN, tung pdf | 18 | 3,14 s | 1,93 s |
| HOL-REN, tung pdf | 21 | 3,46 s | 2,20 s |
| HOL-REN text-pdf + fjolår skannat i formulärobjekt (JPEG) | 7 + 7 | 0,84 s | 0,69 s |
| HOL-REN, skannad, första körningen (sidbilderna tas ut, 150 dpi) | 7 | 0,77 s | oförändrad |

Inläsningen, sidklassningen och lagningarna är identiska före och efter för 16 syntetiska filer (text, tung,
skannad, skannad i formulärobjekt, vriden sida, 300 dpi), och utskriften är tecken för tecken densamma för paren.

Profileringen (cProfile) visade att pypdf tolkade varje sidas innehållsström flera gånger. En textsida tolkades fem
gånger: lagningen av textmatrisen, borttagningen av text utanför sidan, layoutläget, vanligt läge (bara för att pröva
om texten var vriden) och sidklassningen. På tre riktiga par (mätt i kommentaren på issue #73, 2,0 till 7,4 s) var
det dyra de skannade sidorna där sidbilden ligger i ett formulärobjekt: formuläret tolkades när formulären plattades,
i vanligt läge och i sidklassningen.

Nu tolkas varje ström i filen en gång (`pdftext.tolka`, en cache per objektnummer i `oppna`), och sidklassningen får
samma tolkningar (`reader.tolkade`). Bara strömmar som de står i filen sparas, aldrig en sida som en lagning har
skrivit om. En sida där all text står upprätt (ingen `/Rotate`, ingen vriden eller speglad matris, och formulärobjekt
som själva står upprätt) läses inte i vanligt läge. Vridna sidor prövas som förut. Mätt: 35 → 14 tolkningar för
HOL-REN som text-pdf (7 sidor), 35 → 21 för samma bolag skannat i formulärobjekt (sidan, formuläret och layoutläget
en gång var). `tests/test_hastighet.py` håller fast antalen och att sidklassningen blir densamma.

Kvar och inte åtgärdat, eftersom det är litet: Excel-rapporten tar 0,2 s, importen av pypdf och openpyxl 0,4 s, och
sidklassningen öppnar pdf:en en andra gång (den läser sidorna som de är, före lagningarna; tolkningarna delas nu).
Layoutläget tolkar sidan på egen hand inne i pypdf och går inte att dela utan att ändra i pypdf. Uttaget av
sidbilder tar 0,2 s per sida i 300 dpi.

## Sidbildernas storlek (mätt, underlag för förslag)

Sju sidor i 300 dpi (A4, 2480 × 3508 px), påhittat bolag:

| Längsta sida (`MAXPX`) | Helsida | Helsidor, 7 st | Halvor, 14 st | Uttag |
|---|---|---|---|---|
| 3600 (nu) | 2480 × 3508 | 1,97 MB | 2,11 MB | 1,54 s |
| 2000 | 1414 × 2000 | 0,89 MB | 0,95 MB | 1,28 s |
| 1568 | 1109 × 1568 | 0,61 MB | 0,65 MB | 1,22 s |

Om modellen skalar ned stora bilder innan den läser dem ser den ungefär samma bild vid 2000 som vid 3600 px. Det är
inte verifierat för den modell som kör pluginet; kontrollera Anthropics dokumentation om bildstorlek innan
`MAXPX` ändras.
