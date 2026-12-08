# Sifferkontroll årsredovisning

Prickar av beloppen i en svensk årsredovisning: summor, balans, noter, eget kapital, flerårsöversikt och
jämförelsetal mot fjolåret. Oberoende av regelverk (K2, K3).

Ersätter sifferdelen av pluginet `granskningsstod-arsredovisning` med en enklare kärna som läser av exakt det som
står i årsredovisningen, utan uppställningsmall. En konverteringsmotor gör om pdf:en till ett gemensamt format;
verktyget integreras inte med bokslutsprogram eller signeringsverktyg.

**Status:** fas 1 klar (inläsning, konverteringsmotor, S1 summor, S2 balans). Se [PLAN.md](PLAN.md).

Utkast för pilot hos About Value och Grissle. Inte godkänt för skarpa uppdrag. Resultatet är underlag för den
ansvariga medarbetarens granskning och bildar ingen revisionsuppfattning.

**Lägg aldrig verkliga årsredovisningar, SIE-filer eller huvudböcker i repot.** Testdata är påhittade bolag.

## Köra

Kräver Python 3.10 eller senare med `pypdf` och `openpyxl`.

```powershell
python -m pip install -e .[test]
```

```powershell
python -m sifferkontroll arsredovisning.pdf --dokument dokument.json --ut kontroller.json
```

Utskriften visar hur många belopp som prickades av, varje avvikelse med beräknat värde, och det som inte kunde
kontrolleras med skäl. Slutkod 1 betyder minst en avvikelse, 3 att filen inte gick att läsa.

## Kedjan

| Steg | Kod | Vad |
|---|---|---|
| Inläsning | `sifferkontroll/inlasning/` | pdf, Excel eller layouttext till sidor med rader; lagar kända pdf-fel |
| Konvertering | `sifferkontroll/konvertering/` | sidorna till [dokument/1](docs/dokument-1.md): delar, tabeller, kolumner, rader |
| Kontroller | `sifferkontroll/kontroller/` | S1 summor, S2 balans; status per belopp |

## Tester

```powershell
python -m pytest
```

Testkorpusen (`tests/testkorpus/`) har fem påhittade bolag med årets och fjolårets årsredovisning. Testerna kör
dem som text, som pdf satt med proportionellt typsnitt (kräver `reportlab`), som Excel och i tio varianter som
härmar olika program (`tests/varianter.py`), och med planterade fel som ska hittas.
