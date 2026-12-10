---
description: Pricka av beloppen i en årsredovisning och skriv en Excel-rapport (utkast)
argument-hint: <årets årsredovisning> [fjolårets årsredovisning]
---

Kör sifferkontrollen enligt skillen `sifferkontroll` på: $ARGUMENTS

Första filen är årets årsredovisning, en eventuell andra fil är fjolårets (för jämförelsetalen). Saknas årets fil,
fråga efter den. Kör

```
python "${CLAUDE_PLUGIN_ROOT}/skills/sifferkontroll/scripts/kor.py" "<årets fil>" [--fjolar "<fjolårets fil>"]
```

och visa resultatet som skillen beskriver, med siffrorna som de står i utskriften.
