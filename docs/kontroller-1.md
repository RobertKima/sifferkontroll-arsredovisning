# Sifferkontrollerna och formatet kontroller/1

Kontrollerna läser bara [dokument/1](dokument-1.md). De är vanlig Python-kod: samma fil ger alltid samma svar, och
ingen AI räknar. En kontroll som inte kan avgöra något säkert säger det, med skäl, i stället för att gissa.

## Kontrollerna

| Kod | Kontroll | Hur strukturen tas fram |
|---|---|---|
| S1 | Varje summarad = summan av raderna den omfattar (RR, BR, eget kapital, kassaflöde) | Ur tabellen själv: närmast föregående rader vars summa stämmer i flest kolumner, samma rader och sätt i alla kolumner, aldrig rader ovanför rubriken med samma namn; stämmer ingen följd, raderna under den rubriken. Stämmer summan bara med bytt tecken på någon rad får den en anmärkning (issue #74) |
| S2 | Summa tillgångar = summa eget kapital och skulder | Två ankarrader på namn |
| S3 | Årets resultat RR = BR = eget kapital-tabellen. Eget kapital-tabellen: utgång per kolumn mot BR, ingång mot BR:s jämförelsekolumn, kolumnen Årets resultat på ingångs-, utgångs- och daterade rader också mot RR för det år raden avser (issue #63), och vågrätt (Totalt = summan av kolumnerna; en rad utan Totalt ska bli 0) | Kolumnrubrikerna paras med BR:s rader på namn ("Balanserat" = "Balanserat resultat", "Totalt" = "Summa eget kapital"). Eget kapital-tabellens enhet bestäms som dispositionens i S7; går den inte att fastställa kan tabellen inte jämföras med räkningarna, men den vågräta summeringen prövas ändå. En rad som anger balansdagen i stället för ingång eller utgång ("Eget kapital 2025-12-31", "Eget kapital 2026-01-01", "Ingående balans 2026-01-01", "Eget kapital per 2026-12-31") jämförs med balansräkningens kolumn för det år vars utgång datumet avser: räkenskapsårets sista dag avser det året, dagen efter avser året före (räkenskapsårets slut tas ur försättsbladet, så att ett brutet räkenskapsår får sina egna datum). En tabell över två år får så fjolårets utgång jämförd med jämförelsekolumnen och årets utgång med årets kolumn; fjolårets ingång finns inte i balansräkningen och jämförs inte. Ett datum som varken är räkenskapsårets sista dag eller dagen efter kan inte kontrolleras, med det skälet. Går kolumnrubrikerna inte att para säkert med beloppen (fler belopp än rubriker) kan raderna inte kontrolleras, och varje belopp får skälet i stället för att stå utan kontroll (issue #40) |
| S4 | Noterna mot RR/BR | Notnumret som står på raden. Notens summarad: Redovisat/Bokfört värde, annars Summa/Totalt, annars en ensam Utgående-rad. I RR godtas omvänt tecken (noter visar kostnader utan minus). En not vars beloppsrader alla är delar av posten ("varav", "förfaller senare än fem år"), med eller utan egen Summa-rad, prövas bara med att delen inte är större än posten: större avviker, annars inget resultat, aldrig grönt. En rad om koncernföretag ("Räntekostnader, koncernföretag") är en sådan del när posten själv inte gäller koncernföretag. Noten Skulder som avser flera poster jämförs inte som summa mot posten: varje rad paras på namn med raden i balansräkningen (rubriken ovanför avgör när namnet står flera gånger) och avviker bara om noten är större; ett totalbelopp i notens inledande text ("banklån om 1 250 000 kr redovisas under följande poster") ska vara summan av notens rader, med textens avrundning. Står jämförelseårets belopp inom parentes efter årets ("om 1 250 000 kronor (1 500 000 kronor)", "om 1 250 tkr (1 500)") prövas det mot notens jämförelsekolumn; parentesen är inget minustecken (issue #49). Står notnumret på flera rader i balansräkningen ("Skulder till kreditinstitut" under både långfristiga och kortfristiga skulder) jämförs noten med radernas summa, och kommentaren namnger raderna; stämmer inte summan men varje rad för sig gäller det, och rader med olika namn prövas annars var för sig. Samma gäller notnummer på flera rader i resultaträkningen (issue #27): noten jämförs med radernas summa utan hänsyn till tecken och kommentaren namnger raderna, och här avser noten alltid raderna tillsammans, inte var för sig; stämmer noten med en rad men inte med summan kan den inte kontrolleras. Har raderna olika tecken (en intäkt och en kostnad) gissar kontrollen aldrig hur de ska räknas ihop: stämmer varje rad för sig med sin egen Redovisat värde-rad blir de gröna, annars kan noten inte kontrolleras, med ett resultat och inget larm per rad Heter raderna lika och stämmer noten med en av dem men inte med summan kan den inte kontrolleras: namnen räcker inte för att avgöra vilka rader noten avser. Notens enhet bestäms som dispositionens i S7 (`gemensamt.Enhet`, issue #33): enheten vid tabellen, annars den som notens egen text anger, annars kr om hela årsredovisningen står i kr, annars den enda enhet där notens summarader stämmer med posterna (båda åren, utan hänsyn till tecken; mot radernas summa när notnumret står på flera rader). Går den inte att fastställa kan noten inte jämföras med posten, och det sägs, utom när notens summarad är större än posten (till beloppet) också läst i kr: då är den större i varje enhet den kan stå i (kr, tkr, Mkr), ingen enhet behöver väljas, och den avviker; kommentaren säger det, och det beräknade beloppet är posten i kr. Det gäller också mot summan av raderna när notnumret står på flera rader. Är summaraden större bara läst i tkr eller Mkr kan den inte kontrolleras, som förut (issue #47). En del av posten prövas i samma enhet som posten. Har noten ingen egen enhet och ingen rad att härleda den ur tar den enheten från de övriga noterna, när de noter vars enhet går att fastställa (angiven vid tabellen eller i notens text, eller härledd ur notens rader) alla står i samma enhet; en not räcker när ingen annan säger emot, och kommentaren säger att enheten är hämtad från de övriga noterna och vilka (issue #36). Står de övriga noterna i olika enheter, eller går ingen att fastställa, kan delen inte kontrolleras när den är större än posten bara i dokumentets enhet, och avviker när den är större också läst i kr. Känd kostnad: en delnot som ensam står i kr utan att säga det, bland noter i tkr, avviker om den läst i tkr är större än posten. Skulder som avser flera poster härleder enheten ur raderna som är lika med sin balansrad, aldrig ur texten som noten sedan prövas mot. Enheten i meningen ("kronor", "tkr") gäller meningens belopp och blir aldrig tabellens enhet. Går notens enhet inte att fastställa avviker summan ändå när den är fel i varje enhet noten kan stå i (kr, tkr, Mkr); stämmer den i någon enhet kan den inte kontrolleras, och kommentaren säger i vilken (issue #49) |
| S5 | Noternas summor | Som S1, inom varje not. En summa som bara upprepar en enda post ger ingen kontroll (den stämmer av ingenting); en summa av en kontrollerad delsumma gör det. En Summa-rad som inte är lika med sin enda rad avviker däremot: summan kan inte vara något annat än raden (issue #47). Det gäller den tabell som börjar med notens rubrik; har raden inget belopp i kolumnen kan summan inte kontrolleras, och i en senare tabell i samma not (en ny kolumnrubrik mitt i noten) kan summan omfatta rader ovanför och kontrolleras inte så |
| S6 | Flerårsöversikten mot RR/BR, årets och jämförelseårets kolumn; soliditeten räknas om | Namn med vanliga benämningar (Balansomslutning = Summa tillgångar). Andelen av obeskattade reserver läses ur årsredovisningens egen definition. Översiktens enhet bestäms som dispositionens i S7 (`gemensamt.Enhet`, issue #33); går den inte att fastställa kan raderna inte jämföras med räkningarna, och det sägs |
| S7 | Resultatdispositionen mot BR (balanserat resultat, årets resultat), summa till förfogande och disponerat = summa | Den första Summa-raden skiljer medlen från dispositionen. Dispositionens enhet: den som står vid tabellen (`enhet_kalla` är inte `dokument`), annars den som dispositionens text anger ("vinstmedel (kr):"), annars kr om hela årsredovisningen står i kr, annars den enda enhet där raderna stämmer med balansräkningen. Går enheten inte att fastställa kan raderna inte jämföras med balansräkningen; summorna prövas ändå. Kommentaren säger vad som räknades om ("5 265 tkr = 5 265 000 kr") och varifrån enheten kom |
| S8 | Jämförelsekolumnen mot fjolårets årsredovisning: RR, BR, noter, flerårsöversiktens äldre år, eget kapital (årets ingång = fjolårets utgång; en daterad rad avgörs på datumet som i S3) | Rader paras på namn (`sifferkontroll/namn.py`), i ordning när namnet förekommer lika många gånger, annars med rubriken ovanför. Noter paras på rubrik, inte nummer. En rad (eller not) som saknas i fjol stämmer bara om jämförelsetalet är 0 och fjolårets del inte har någon rad (eller not) med belopp som inte kunde paras; annars kan 0 vara samma post under ett nytt namn. Står fjolårets årsredovisning i en annan enhet än årets (kr mot tkr) räknas jämförelsetalen om till den grövre enheten och en enhet godtas; kommentaren säger vad som räknades om ("5 197 tkr = 5 197 000 kr") och översikten att enheten har bytts (issue #50). Flerårsöversikten (issue #62): varje år i årets översikt som är äldre än räkenskapsåret och som också står i fjolårets översikt jämförs med samma år och rad där; ett år som bara står i den ena översikten jämförs inte och får ingen anmärkning. Kolumnerna knyts till år genom rubriken; en översikt som delas i flera tabeller läses som en, en översikt utan årsrubriker läses i ordning med räkenskapsåret först (kommentaren säger det), och ett år som står i två kolumner jämförs inte. Raderna paras på namn med fasta omskrivningar för samma uppgift (Resultat efter finansnetto = Resultat efter finansiella poster, Balansomslutning = Summa tillgångar = Totala tillgångar, Rörelseintäkter = Rörelsens intäkter = Summa rörelseintäkter, Eget kapital = Summa eget kapital); ett nyckeltal som bytt namn på annat sätt paras inte och kan inte kontrolleras, och skälet namnger fjolårets rader som blev över. Procent och kvoter (soliditet, kassalikviditet, avkastning, marginaler, skuldsättningsgrad) räknas aldrig om mellan kr och tkr. Har fjolårets årsredovisning ingen flerårsöversikt får de äldre åren det skälet; jämförelseåret prövas ändå mot räkningarna (S6). En tabell som inte anger sin enhet (eget kapital-tabellen, en not, flerårsöversikten) får i båda årens årsredovisningar samma enhet som i S3, S4 och S6, också en delnot som tar enheten från de övriga noterna. Går en sådan tabells enhet inte att fastställa jämförs den ändå när båda åren har ärvt samma enhet från sina årsredovisningar, annars kan raden inte kontrolleras, med skälet. Körs bara med `--fjolar` |
| S9 | Belopp i förvaltningsberättelsens text mot RR/BR: årets belopp mot årets kolumn, beloppet inom parentes mot jämförelsekolumnen | Bara när texten nämner posten (nettoomsättning, rörelseresultat, resultat efter finansiella poster, resultat före skatt, årets resultat, balansomslutning, eget kapital) och direkt därefter beloppet med enhet. Textens avrundning godtas ("22,4 Mkr"). Förändringar ("ökade med"), andra bolag ("dotterbolagets") och noterna jämförs inte. Beloppet inom parentes är jämförelseårets och läses aldrig som minus, också när raden är marginaljusterad (issue #53). Färgar inga belopp, eftersom beloppet står i texten |
| S10 | Årets avskrivningar i anläggningsnoterna mot raden för avskrivningar i resultaträkningen, årets kolumn och jämförelseårets (issue #48). Beloppen jämförs till beloppet: noterna visar ofta avskrivningarna med minus, resultaträkningen som kostnad med minus. Varje not räknas om till kr med sin enhet, bestämd som i S4 (`gemensamt.Enhet`); hänvisar ingen rad till noten med nummer härleds enheten ur balansraden som heter som notens rubrik, aldrig ur avskrivningarna som prövas. En hel enhet i den grövre enheten godtas per not. Det prövade beloppet är resultaträkningens rad; notraderna är delar (`delar`), och kommentaren säger vilka noter och belopp som summerades. Går en not inte att läsa (osäkert belopp, ingen kolumn för året, enheten går inte att fastställa, det går inte att säga vilken rad som är årets avskrivning) kan kontrollen inte göras, och skälet säger vilken not det gäller; är summan av noterna som går att läsa ändå större än raden, med noter av okänd enhet lästa i kr, avviker den, eftersom ingen tolkning kan få den att stämma. Ingen avskrivningsrad och inga anläggningsnoter: ingen kontroll. Det ena utan det andra: kan inte kontrolleras, med skälet. Ingen kontroll alls för en funktionsindelad resultaträkning utan avskrivningsrad (avskrivningarna ligger i funktionerna) och för koncernredovisning (utanför version 1; noterna har koncernens och moderbolagets kolumner). En not vars rubrik säger leasing kan inte kontrolleras: det går inte att säga om avskrivningarna redan ingår i en annan not | Resultaträkningens rad på namn: "Avskrivningar", "Avskrivningar enligt plan" eller "Av- och nedskrivningar", eventuellt följt av "av materiella och immateriella anläggningstillgångar" (eller bara den ena). Flera sådana rader med olika namn räknas ihop; samma namn två gånger, eller bara en av dem med nedskrivningar, kan inte kontrolleras. Notraderna på namn och notens struktur: en rad räknas när den står före "Utgående (ackumulerade) avskrivningar" (eller nedskrivningar) och heter "Årets avskrivningar", "Årets avskrivning" eller "Årets avskrivningar enligt plan", eller "Avskrivningar" när blocket börjar med "Ingående (ackumulerade) avskrivningar". "Årets nedskrivningar" (och "Nedskrivningar" i ett fullt block) räknas bara när resultaträkningens rad heter "Av- och nedskrivningar ..."; "Årets av- och nedskrivningar" kan inte delas och kan inte kontrolleras mot en rad som bara gäller avskrivningar. Försäljningar, utrangeringar, avyttringar och återförda avskrivningar räknas aldrig. En annan rad i blocket som talar om av- eller nedskrivningar ("Avskrivningar på uppskrivet belopp"), och "Årets avskrivningar" utanför ett block, kan inte kontrolleras. En not om överavskrivningar eller obeskattade reserver är ingen anläggningsnot. En not som resultaträkningens rad själv hänvisar till och som saknar avskrivningsblock är en specifikation av raden och prövas av S4 |

Kolumner hittas på året i kolumnrubriken ("2026", "2026-12-31", "2025/26"). Har en tabell inga årsrubriker står
årets belopp först och jämförelseåret därefter.

**Avrundning och enheter.** I kr måste beloppen vara exakt lika. I tkr och mkr godtas en enhet per rad. När två
belopp står i olika enheter (flerårsöversikt i tkr, resultaträkning i kr) räknas de om till den grövre enheten och en
enhet godtas, i alla kontroller (en halv enhet räcker för ett korrekt avrundat belopp, men program som jämnar ut
avrundningen så att summorna går ihop flyttar enstaka rader en hel enhet). Ett dokument som säger att beloppen står i
tkr säger det om räkningarna och noterna; resultatdispositionen, eget kapital-tabellen, flerårsöversikten och enstaka
noter kan ändå stå i kr utan egen enhetsrubrik (S3, S4, S6, S7, S10). Deras enhet tas i ordningen: enheten vid tabellen, enheten i delens text, kr om hela
årsredovisningen står i kr, den enda enhet där raderna stämmer med räkningarna (`gemensamt.Enhet`). Annars kan
raderna inte jämföras med räkningarna, med det skälet. Undantag: en delnot i S4 utan egen enhet och utan rader att härleda den ur tar enheten från de övriga noterna när de som går att fastställa står i samma enhet (issue #36). Procent jämförs med det antal decimaler som står (soliditet 58,0 godtar 57,95–58,05).

## Resultatet: kontroller/1

| Fält | Innehåll |
|---|---|
| `schema` | `"kontroller/1"` |
| `kalla`, `fjolar` | årets fil och fjolårets (eller `null`) |
| `kontroller` | en post per kontrollerad cell, se nedan |
| `belopp` | en post per belopp i årsredovisningen, se nedan |
| `anmarkningar` | att notera för hela körningen (enhetsbyte mot fjolåret, olika många decimaler) |
| `enheter` | `{tabellens id: {enhet, kalla}}` för tabeller vars enhet inte står vid tabellen och som S3, S4, S6 eller S7 bestämmer: `enhet` (`null` när den inte går att fastställa) och `kalla` (varifrån den kom, eller varför den inte går att fastställa). Rapporten skriver den enheten i tabellens kolumnrubrik i stället för dokumentets (issue #51) |
| `sammanfattning` | antal kontroller per status, avvikelser, och antal belopp: `belopp_totalt`, `belopp_provade` (prövade och stämmer, status `stammer`), `belopp_bara_i_summa` (status `bara_i_summa`), `belopp_avprickade` (de två tillsammans: det gamla måttet, som golvet i testerna och målet i PLAN.md mäts med), `belopp_avviker` och `belopp_ej_kontrollerade` |

### En kontroll

| Fält | Innehåll |
|---|---|
| `kontroll` | `S1` ... `S10`. Koderna är arbetsnamn: Excel-rapporten visar kontrollens namn i klartext ("Jämförelse med fjolårets årsredovisning"), inte koden |
| `status` | `stammer`, `avviker` eller `kan_ej_kontrolleras` |
| `avsnitt`, `avsnittstyp`, `tabell`, `rad`, `sida`, `kolumn`, `kolumnnamn` | cellen som kontrolleras. `null` för en S8-post som inte gäller en cell i årets årsredovisning (en not som bara finns i fjol) och för S9 (beloppet står i texten; `sida` anges) |
| `text` | vad som kontrolleras, i klartext |
| `angivet`, `beraknat`, `differens` | beloppet som står, det som det borde vara enligt kontrollen, och skillnaden |
| `orsak` | varför det inte gick att kontrollera |
| `rader` | S1, S5, S7: radnumren som summan omfattar |
| `delar` | övriga celler `[tabell, rad, kolumn]` som kontrollen omfattar (vågrät summa, soliditet, S4: balansraderna som en not summerar; S10: notraderna med årets avskrivningar och resultaträkningens övriga avskrivningsrader) |
| `mot` | cellen i samma dokument som beloppet jämförs med `{avsnitt, tabell, rad, sida, text, kolumn}` |
| `fjolar` | S8: cellen i fjolårets årsredovisning (`dokument: "fjolar"`) |
| `omfattar` | fler celler `[tabell, rad, kolumn]` som samma kontroll gäller, när den inte kunde göras (S8: en not som saknas i fjol, alla belopp i jämförelsekolumnen); de blir gråa med samma skäl |
| `jamfort_med` | "resultaträkningen", "fjolårets balansräkning" ... |
| `avrundning`, `enhetsbyte`, `anmarkning` | när beloppen stämmer inom avrundning, står i olika enheter, eller stämmer med omvänt tecken |
| `foljd_av` | S1/S5: summan stämmer när en avvikande delsumma räknas om; felet rapporteras bara på delsumman |
| `formel` | S6 soliditet: hur den räknades |

### Ett belopp

| Fält | Innehåll |
|---|---|
| `avsnitt`, `avsnittstyp`, `tabell`, `rad`, `sida`, `text`, `kolumn`, `belopp` | var beloppet står och hur det står |
| `status` | `stammer` (beloppet är prövat i en kontroll som stämmer, se nedan), `bara_i_summa` (beloppet ingår bara som term i summor som stämmer och är inte prövat på annat sätt; issue #43), `avviker` (det kontrollerade beloppet i en kontroll som avviker), `ej_kontrollerad`. `stammer` och `bara_i_summa` kräver båda att ingen kontroll av beloppet avviker eller inte kunde göras |
| `orsaker` | för `ej_kontrollerad`: skälen till att beloppet inte är avprickat, ett per kontroll som inte kunde avgöra eller summa som avviker, annars att ingen kontroll omfattar beloppet. Bara skälen: vilka kontroller som ändå stämde står i `kontroller` (issue #45) |
| `orsak` | `orsaker` som en text, åtskilda med semikolon |
| `kontroller` | index i `kontroller` för alla kontroller som rör beloppet |

Ett belopp som ingår i en summa som avviker prickas inte av: det är summan som avviker, men det går inte att säga
vilken av raderna som är fel.

### Prövat eller bara i summa (issue #43)

Att en summa stämmer visar att termerna och summan hänger ihop, inte att något av beloppen är rätt. Ett belopp är
därför `stammer` bara när det självt är prövat: som summan i en summakontroll, eller jämfört med en annan plats (en
not, en annan del av årsredovisningen, fjolårets årsredovisning). Ett belopp som bara är term i summor som stämmer är
`bara_i_summa`. Rollen läses ur kontrollens fält: cellen som kontrollen gäller (`tabell`, `rad`, `kolumn`) och `mot`
(när den inte står i `rader` eller `delar`) är prövade; `rader` och `delar` är termer. Undantag: har en kontroll som jämför med en annan plats
(`jamfort_med`) en enda del, är delen motparten och prövad (S10 med en enda anläggningsnot: notens rad är samma tal
som resultaträkningens).

| Kontroll | Prövat | Bara term |
|---|---|---|
| S1 | summaraden | raderna summan omfattar (`rader`) |
| S2 | summa tillgångar och summa eget kapital och skulder, mot varandra | |
| S3 | eget kapital-tabellens belopp mot balans- eller resultaträkningen, och raden där (`mot`); Totalt i en vågrät summa | kolumnernas belopp i en vågrät summa (`delar`); en rad utan Totalt som ska bli 0: båda beloppen |
| S4 | notens summarad (eller rad) och posten den jämförs med (`mot`); notens summa mot beloppet i notens text | balansraderna som noten jämförs med summan av (`delar`); notens rader i summan som jämförs med texten (`rader`) |
| S5 | notens summarad | notens rader (`rader`) |
| S6 | översiktens belopp och raden i räkningarna (`mot`); soliditeten | eget kapital och summa tillgångar i soliditeten (`delar`) |
| S7 | dispositionens rad och balansräkningens rad (`mot`); summorna; summa disponerat mot summa till förfogande | dispositionens rader i summorna (`rader`) |
| S8 | jämförelsetalet (cellen i fjolårets årsredovisning räknas inte) | |
| S9 | färgar inga belopp | |

Särfall:

- En delsumma som stämmer är prövad, också när den samtidigt är term i en större summa: den är summan i sin egen
  kontroll.
- En summa med en enda term upprepar termen; de två beloppen är samma tal. Är det ena prövat på annat sätt (och inte
  grått) är båda det, annars är båda `bara_i_summa`. Det gäller också i flera led (Summa anläggningstillgångar =
  Summa materiella anläggningstillgångar = Inventarier, som stämmer mot noten). S5 ger redan ingen kontroll för en
  not med en enda post (issue #1), men en notsumma av en enda kontrollerad delsumma blir prövad på samma sätt.
- En term vars summa också är prövad på annat sätt (mot en not) blir inte prövad av det, inte heller när alla andra
  termer är prövade. Det vore en slutsats i flera steg som kontrollerna inte drar.
- Grått och rött ändras inte: en term i en summa som avviker är grå med skälet, och ett belopp som är prövat i en
  kontroll men inte kunde prövas i en annan är grått.
