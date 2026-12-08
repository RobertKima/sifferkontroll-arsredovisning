# Sifferkontroll årsredovisning

Prickar av beloppen i en svensk årsredovisning: summor, balans, noter, eget kapital, flerårsöversikt och
jämförelsetal mot fjolåret. Oberoende av regelverk (K2, K3).

Ersätter sifferdelen av pluginet `granskningsstod-arsredovisning` med en enklare kärna som läser av exakt det som
står i årsredovisningen, utan uppställningsmall. En konverteringsmotor gör om pdf:en till ett gemensamt format;
verktyget integreras inte med bokslutsprogram eller signeringsverktyg.

**Status:** fas 2 klar: inläsning, konverteringsmotor, kontrollerna S1–S8, Excel-rapport och Claude Code-plugin.
Nästa steg är pilot hos About Value och Grissle. Se [PLAN.md](PLAN.md).

Utkast för pilot hos About Value och Grissle. Inte godkänt för skarpa uppdrag. Resultatet är underlag för den
ansvariga medarbetarens granskning och bildar ingen revisionsuppfattning.

**Lägg aldrig verkliga årsredovisningar, SIE-filer eller huvudböcker i repot.** Testdata är påhittade bolag.

## Köra

Kräver Python 3.10 eller senare med `pypdf` och `openpyxl`.

```powershell
python -m pip install -e .[test]
```

```powershell
python -m sifferkontroll arsredovisning.pdf --fjolar fjolarets_arsredovisning.pdf --rapport rapport.xlsx
```

`--fjolar` behövs bara för kontrollen av jämförelsetalen (S8). `--dokument` och `--ut` sparar det konverterade
dokumentet och kontrollerna som JSON.

Utskriften visar hur många belopp som prickades av, varje avvikelse med beräknat värde, och det som inte kunde
kontrolleras med skäl. Slutkod 1 betyder minst en avvikelse, 3 att filen inte gick att läsa.

**Rapporten** (Excel, märkt utkast) har tre flikar: Översikt (antal och alla avvikelser med länk till beloppet),
Årsredovisning (rad för rad, varje belopp grönt = stämmer, rött = avviker med beräknat värde i kommentaren, grått =
inte kontrollerat med skäl) och Kontroller (allt som kördes).

## I Claude Code

Repot är ett Claude Code-plugin (`.claude-plugin/`). Lägg till det som marknadsplats och installera pluginet
`sifferkontroll-arsredovisning`, och kör sedan:

```
/sifferkontroll arsredovisning.pdf fjolarets_arsredovisning.pdf
```

Kommandot och skillen `sifferkontroll` startar `skills/sifferkontroll/scripts/kor.py`, som kör hela kedjan i
Python. Claude startar bara körningen och återger utskriften; den räknar aldrig. Rapporten hamnar bredvid årets fil
som `<namn>_sifferkontroll_UTKAST.xlsx`. Python 3.10+ med `pypdf` och `openpyxl` måste finnas på datorn.

## Kedjan

| Steg | Kod | Vad |
|---|---|---|
| Inläsning | `sifferkontroll/inlasning/` | pdf, Excel eller layouttext till sidor med rader; lagar kända pdf-fel |
| Konvertering | `sifferkontroll/konvertering/` | sidorna till [dokument/1](docs/dokument-1.md): delar, tabeller, kolumner, rader |
| Kontroller | `sifferkontroll/kontroller/` | S1–S8, status per belopp ([kontroller/1](docs/kontroller-1.md)) |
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

## Tester

```powershell
python -m pytest
```

Testkorpusen (`tests/testkorpus/`) har fem påhittade bolag med årets och fjolårets årsredovisning. Testerna kör
dem som text, som pdf satt med proportionellt typsnitt (kräver `reportlab`), som Excel och i tio varianter som
härmar olika program (`tests/varianter.py`), och med planterade fel som ska hittas. Testpaketets årsredovisning har kända fel
enligt det gamla pluginets facit (summa rörelsekostnader, nettoomsättning och soliditet i flerårsöversikten,
kundfordringar och övriga fordringar mot fjolåret, flerårsraden 2023, not 2 som saknas); alla hittas.
