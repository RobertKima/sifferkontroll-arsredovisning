# Formatet dokument/1

Konverteringsmotorn gör om varje årsredovisning till det här formatet, oavsett om den kommer som pdf (från
vilket bokslutsprogram eller signeringsverktyg som helst), Excel-utkast eller textfil. Kontrollerna läser bara
dokument/1 och vet inget om filformat.

Motorn läser av det som står, i den ordning det står. Den använder ingen uppställningsmall och flyttar aldrig en
rad. Ett belopp som inte går att tolka säkert får `osaker: true` och en varning; det räknas aldrig som ett tal.

## Dokumentet

| Fält | Innehåll |
|---|---|
| `schema` | `"dokument/1"` |
| `kalla`, `format` | filen och `pdf`, `excel` eller `text` |
| `bolag`, `orgnr`, `rakenskapsar` | ur första sidan (`rakenskapsar` = `{start, slut}`, eller `{start: null, slut: null, ar}` när försättsbladet bara anger årtalet), eller `null` |
| `enhet` | dokumentets enhet: `kr`, `tkr` eller `mkr`. Den enhet som resultat- och balansräkningen själva anger vid sina tabeller (inte läst ur radernas enhetsfält), annars den första enhetsangivelsen i texten utanför flerårsöversiktens tabeller ("Om inte annat särskilt anges ..."), annars `kr`. Flerårsöversiktens enhetsrad blir aldrig dokumentets enhet (issue #106) |
| `lagningar` | vad inläsningen lagade i pdf:ens textlager (formulärsidor, felkodade å/ä/ö, stämplar) och vad den tog bort (sidnummer, sidhuvud och sidfot som upprepas på minst hälften av sidorna) |
| `skannade_sidor` | sidor som bara är bild och inte kunde läsas |
| `avbrott` | `null`, eller `{efter_sida, forsta_avskuren, avskurna_sidor, ej_lasta_sidor, avkortad_sida, text}` när avläsningen avbröts efter underskrifterna (issue #60): sidorna efter dem, till exempel en efterhängd revisionsberättelse eller signeringstjänstens logg, är inte inlästa. `text` visas i rapporten och utskriften. `ej_lasta_sidor` är skannade sidor som kapades utan att kunna ses |
| `avsnitt` | årsredovisningens delar i ordning, se nedan |
| `varningar` | `{sida, text}` för sådant som inte kunde läsas säkert |

## Avsnitt

En del av årsredovisningen, som dokumentet självt rubricerar den. `typ` är en av `inledning`,
`forvaltningsberattelse`, `flerarsoversikt`, `eget_kapital`, `resultatdisposition`, `resultatrakning`,
`balansrakning`, `kassaflodesanalys`, `noter`, `underskrifter`, `revisionsberattelse`, `innehall`.

| Fält | Innehåll |
|---|---|
| `id` | `a1`, `a2`, ... |
| `rubrik`, `sidor` | rubriken som den står och sidorna delen finns på |
| `kontrolleras` | `true` för delar med tabeller som sifferkontrollerna läser |
| `tabeller` | se nedan |
| `stycken` | löptext `{sida, text}`: rader som är meningar. En marginaljusterad rad där pdf-läsaren satt flera mellanslag mellan orden är också en mening, inte en tabellrad, när ett belopp följs direkt av ett valutaord ("om  1 250 000  kronor  (1 500 000  kronor)  redovisas") och minst fyra ord står före beloppet eller meningen fortsätter efter det; en parentes i den är då jämförelseårets belopp och inget minustecken (issue #49, #53) |
| `text` | all text i delen rad för rad `{sida, radnr, text}`, också korta rader utan belopp (rubriker, rader som en mening bryts på); S9 läser den, och S4 läser med `radnr` vilken text i noten Skulder som avser flera poster som står före notens tabell (issue #71) |
| `noter` | bara i delen `noter`: alla notrubriker `{nr, rubrik, sida}`, också noter som bara är text |

En rubrik som står direkt före en annan rubrik är en rad i innehållsförteckningen och startar ingen del. En rubrik
som upprepas på nästa sida ("Balansräkning" igen) fortsätter samma del.

Rubriken känns igen också med enheten efter sig ("Flerårsöversikt (tkr)", "Flerårsöversikt, belopp i tkr") och när
pdf:ens textlager har delat ett ord i två ("Flerårs översikt"). Flerårsöversikten heter också Flerårsjämförelse,
Femårsöversikt, Nyckeltal eller Ekonomisk översikt (issue #52). Står rubriken på samma rad som kolumnrubrikerna med
årtal ("Flerårsöversikt (tkr)   2026   2025   2024   2023") är årtalen kolumnrubriker och rubriken startar delen
(issue #38).

## Tabell

| Fält | Innehåll |
|---|---|
| `id` | `t1`, `t2`, ... unikt i dokumentet |
| `rubrik`, `not` | notens rubrik och nummer för en nottabell, annars `null` |
| `enhet` | tabellens enhet: från kolumnrubriken ("Belopp i tkr"), raden före tabellen, delens rubrik, radernas enhetsfält (när alla anger samma) eller dokumentet |
| `enhet_kalla` | varifrån enheten kommer: `tabell` (kolumnrubriken eller raden före tabellen), `avsnitt` (delens rubrik), `rader` (radernas enhetsfält), `tidigare` (en not utan egen enhet som ärver närmast föregående enhetsangivelse i notavsnittet: en rad som bara anger enheten, "Tkr" under rubriken Noter, eller en tidigare nots enhet, också över sidbrott) eller `dokument` (ingen enhet vid tabellen, så den är ärvd från dokumentets `enhet`) |
| `notkolumn` | `true` när tabellen har en kolumn med notnummer |
| `kolumner` | `{index, namn, hoger}`: beloppskolumnerna från vänster; `namn` från kolumnrubrikerna (`null` när rubriken inte säkert hör till kolumnen), `hoger` = högerkantens läge |
| `rader` | se nedan |

En ärvd enhet (`enhet_kalla: "dokument"`) är ingen uppgift om tabellen. Ett dokument som säger att beloppen står i
tkr säger det om räkningarna och noterna; resultatdispositionen och eget kapital-tabellen kan stå i kr utan egen
enhetsrubrik, och detsamma gäller flerårsöversikten och enstaka noter. S3, S4, S6 och S7 bestämmer då själva
tabellens enhet ([kontroller/1](kontroller-1.md)). S9 jämför med räkningarna, som är de tabeller dokumentets enhet
avser, och läser deras enhet som den står.

Kolumnerna hittas där beloppen står: högerkanterna grupperas, och två grupper som aldrig står på samma rad och
ligger nära varandra är samma kolumn (kolumner som flyttar sig lite mellan sidor). En kolumn med bara små heltal
under rubriken Not är notkolumnen.

Kolumnrubriker i text (eget kapital-tabellens Aktiekapital, Fritt eget kapital, Totalt eget kapital) kan stå på två
eller tre rader, höger-, vänster- eller centrerade, och vara avstavade ("Aktie-" / "kapital" blir "Aktiekapital").
Delarna förs samman efter lägena (issue #63); en kolumn kan ha text på bara en av raderna ("Totalt"). En rubrikrad som börjar längre in än 20 tecken
har ingen etikett till vänster, så att också dess första fält är en kolumnrubrik (högerställda rubriker utan "Belopp i
kr" före, issue #40). Rubrikerna räknas och tar kolumnerna i ordning när de är lika många som beloppen på de
fullständiga raderna; annars får kolumnerna `namn: null` och inget belopp prövas mot fel kolumn.

## Rad

| Fält | Innehåll |
|---|---|
| `nr` | radens nummer i tabellen, från 1 |
| `sida`, `radnr` | var raden står i filen |
| `typ` | `rubrik` (text utan belopp) eller `belopp` |
| `text` | etiketten som den står, utan radens enhetsfält; en etikett som brutits på två rader är ihopslagen (`skarvad_fran_rad`) |
| `not` | notnummer som text (`"2"`, `"4, 5"`) eller `null` |
| `enhet` | bara när raden har ett eget enhetsfält mellan namnet och beloppen: `kr`, `tkr`, `mkr`, `%`, `st`, `kr/kvm` |
| `summaord` | `stark` (Summa, Totalt), `svag` (Årets resultat, Utgående ..., Redovisat värde, en daterad rad i eget kapital-tabellen som "Eget kapital 2026-12-31") eller `null` |
| `celler` | `{kolumn, text, varde, osaker}` per belopp; en tom cell finns inte med, ett tankstreck är 0 |

`summaord` säger bara vad namnet brukar betyda. Sifferkontrollen avgör om raden är en summa.
