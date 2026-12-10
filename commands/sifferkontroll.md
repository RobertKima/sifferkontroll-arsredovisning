---
description: Pricka av beloppen i en årsredovisning och skriv en Excel-rapport (utkast)
argument-hint: <årets årsredovisning> [fjolårets årsredovisning]
---

Kör sifferkontrollen enligt skillen `sifferkontroll` på: $ARGUMENTS

Första filen är årets årsredovisning, en eventuell andra fil är fjolårets (för jämförelsetalen). Saknas årets fil,
fråga efter den. Gör det på så få turer som möjligt:

1. Är filen en verklig kunds årsredovisning och är AI-policyn inte redan prövad i konversationen: pröva den först
   (skillen `accru-ai-policy-gate` om den finns), och ladda skillen `sifferkontroll` i samma svar.
2. Kör kommandot direkt, utan att först öppna eller lista filerna. Är skillen inte laddad än, ladda den i samma svar
   som kommandot:

```
python "${CLAUDE_PLUGIN_ROOT}/skills/sifferkontroll/scripts/kor.py" "<årets fil>" [--fjolar "<fjolårets fil>"]
```

3. Visa resultatet som skillen beskriver, i ett svar, med siffrorna som de står i utskriften. Räkna aldrig själv.
