# Issue #64: notnumret grönt i stället för beloppet (prototyp)

Status: prototyp för att titta på. Förslaget kommer från Anna i piloten och väntar på svar från övriga i piloten.
Det är inte beslutat, och standardbeteendet är oförändrat. Växeln är av som standard.

## Filerna

Samma påhittade testfil (`tests/testkorpus/HOL-REN`, årets fil med fjolårets som jämförelse), körd två gånger:

| Fil | Körning |
|---|---|
| `HOL-REN_vaxel-av.xlsx` | `python -m sifferkontroll .../arsredovisning_2026.txt --fjolar .../fg_arsredovisning_2025.txt --rapport ...` |
| `HOL-REN_vaxel-pa.xlsx` | samma kommando med `--notnummer-gront` |

Excelfilerna är bara skapade av testkorpusen (fiktivt bolag). `*.xlsx` ligger i `.gitignore` för att hålla kunddata
ute ur repot; de här två är tillagda med `git add -f`.

## Vad som skiljer mellan de två rapporterna

Mätt i `kontroller/1` (alla kontroller är desamma, 0 avvikelser i båda):

| | Växel av | Växel på |
|---|---|---|
| Belopp som är prövade och stämmer (grönt) | 109 | 106 |
| Belopp bara i summa (blå ränder) | 28 | 31 |
| Avprickade tillsammans (målet i PLAN.md) | 137 | 137 |
| Notnummer gröna (fliken Årsredovisning, kolumn Not) | 0 | 3 av 3 rader med not |

I fliken Årsredovisning, kolumn Not och kolumn D (årets belopp), för posterna som har en not:

- Övriga ränteintäkter och liknande resultatposter (not 3), Andelar i koncernföretag (not 4) och Fordringar hos
  koncernföretag (not 5): beloppet är grönt med växeln av. Med växeln på är notnumret grönt och beloppet blå ränder
  (Bara i summa), eftersom beloppet ingår i en summa som stämmer och bara noten prövade det.
- Personalkostnader (not 2): inte prövad mot noten (medelantal), ingen skillnad.
- Notnumrets kommentar säger vad som gäller för året och för jämförelseåret. Översiktsfliken och förklaringsraden
  säger att körningen är en prototyp.

Inte granskat i Excel av en människa. Cellernas fyllning är kontrollerad med openpyxl i testerna. Utseendet i Excel (färgstyrka, kolumnbredd, blå ränder)
är inte kontrollerat visuellt.

## Fråga 4: vad blir kvar som grönt på belopp i BR och RR

Kartläggning, `sifferkontroll/kontroller/__init__.py` (`_roller`, `_provade`, `_avprickning`). Ett belopp i BR/RR är grönt
när det är prövat i en kontroll som stämmer: det är kontrollens eget belopp, eller motparten som det jämförs med.

| Kontroll | Vad den prövar i BR/RR | Ren notkoppling? | Efter ändringen |
|---|---|---|---|
| S1 summor och delsummor | summaraden (termerna är bara i summa) | nej | grönt, oförändrat |
| S2 balansen går ihop | summa tillgångar och summa eget kapital och skulder | nej | grönt |
| S3 årets resultat, eget kapital | årets resultat RR mot BR, eget kapital mot BR | nej | grönt |
| S4 not mot post (`noter.py`, `flera_poster.py`) | posten är motparten till notens summarad, via notnumret på raden | **ja** | notnumret grönt, beloppet färgas inte av den |
| S6 flerårsöversikt mot RR/BR | posten är motparten | nej | grönt |
| S7 resultatdisposition mot BR | posten är motparten | nej | grönt |
| S8 jämförelsetal mot fjolåret | jämförelsetalen (årets belopp berörs inte) | nej | grönt |
| S10 avskrivningar i noterna mot RR | avskrivningsraden | nej, se nedan | grönt |
| S9 belopp i texten | färgar inget belopp i dag (kontrollen har ingen cell) | nej | oförändrat |

Svar: grönt på belopp i BR och RR kvarstår för summor och delsummor (S1), balansen (S2), årets resultat och eget
kapital (S3), flerårsöversikten (S6), dispositionen (S7), jämförelsetalen mot fjolåret (S8) och avskrivningsraden (S10).
Bara S4 är en ren notkoppling.

Två saker att avgöra som kartläggningen visar:

1. S10 jämför summan av notens avskrivningsrader med avskrivningsraden i RR. Det är en kopplingskontroll mot noterna,
   men den går inte via notnumret på raden. Prototypen låter den vara grön
   på beloppet. Vill ägaren att all kontroll mot noter ska ligga på notnumret är det en ändring av `_notkoppling`.
2. Ett belopp som med växeln på bara prövades av S4 blir inte ofärgat i praktiken utan Bara i summa (blå ränder),
   eftersom nästan varje post i BR och RR är term i en summa. Ofärgat (status `notkopplad`) blir beloppet bara när
   inget annat berör det (en post utanför varje summa). Följden pekar åt samma håll som #43, men beloppet är inte
   färglöst: det har ränder. Vill ägaren ha ofärgat även för de beloppen är det en ändring i `_avprickning`.
   Dessutom faller summor vars enda prövning var kedjan "summa med en enda rad upprepar raden" (till exempel Summa
   materiella anläggningstillgångar och Summa anläggningstillgångar när Inventarier är den enda posten) från grönt till
   Bara i summa, eftersom raden under dem inte längre är prövad. Det syns i `HAN-REN`, `FAS-REN`, `KON-REN` och
   `k2-testpaket`.

## Fråga 2: en cell i notkolumnen, två årskolumner

Byggt (tydligast, enligt min bedömning): notnumret är grönt när notkopplingen stämmer för alla år som prövades, annars
ofärgat. Det är samma regel som för belopp i dag: grönt bara när allt som prövades stämmer. Ett år utan belopp
prövas inte och räknas inte. Cellens kommentar säger per år vad som gäller ("2026: stämmer. 2025: avviker."), och
kontrollkolumnerna till höger säger detsamma i klartext. Fördel: en grön cell betyder aldrig mer än den lovar.
Nackdel: ett avvikande fjolår tar bort grönt från årets nummer, så läsaren måste titta på vilket år det gäller.

Alternativ (inte byggt): två notceller per rad, en för året och en för jämförelseåret, som kontrollkolumnerna i #44.
Fördel: varje år har sin egen färg och inget döljs. Nackdel: en ny kolumn i varje tabell, och i Årsredovisningsflikens
nuvarande uppställning (som speglar PDF:ens en Not-kolumn) bryter det mot att fliken ska likna årsredovisningen. Ett
tredje alternativ, grönt bara efter årets notkoppling och fjolåret bara i kommentaren, döljer ett avvikande fjolår och
rekommenderas inte.

## Fråga 3: var hamnar rött

Förslaget i issuen: beloppet som avviker blir rött som i dag, och notnumret blir inte grönt. Prototypen gör så för
notnumret (ofärgat, med kommentar som säger att noten avviker), men observera vad "som i dag" är:

När en not avviker mot sin post blir i dag **beloppet i noten** rött (S4 och S5 avviker där), och **beloppet i BR/RR blir
grått** med skälet att det ingår i en kontroll som avviker och att det inte går att säga vilket belopp som är fel
(`_avprickning`, grenen för avvikelser). Beloppet i BR/RR blir alltså inte rött i dag. Prototypen ändrar inte det:
notnumret är ofärgat och beloppet grått, som med växeln av. Vill ägaren att notnumret ska vara rött vid avvikelse är det
en rad i `rapport._notcell`.

## Vad som är gjort i koden

- `kontroller.kor(..., notnummer_gront=False)`: av som standard. På: S4 som stämmer gör inte posten i räkningen prövad,
  nya status `notkopplad`, nyckeln `notmarkering` (en post per notrad med status per år) och tre extra fält i
  `sammanfattning`. Av: resultatet är identiskt med förut (bevakas av testet `test_standard_ar_oforandrat`).
- `rapport.skriv` läser `notmarkering` ur resultatet: grön notcell med kommentar, ofärgade belopp med förklaring.
- `python -m sifferkontroll --notnummer-gront`. Skillens `kor.py` är inte ändrad: prototypen är inte nåbar för
  användare av pluginet.
- `tests/test_notnummer_gront.py`: växeln av (oförändrat resultat och rapport), på (vilka belopp som ändras och hur),
  avvikelse (året, ett av två år, planterat fel i testpaketet) och kommandoraden.
- Versionsnumret, `CHANGELOG` och `PLAN.md` är inte ändrade.
