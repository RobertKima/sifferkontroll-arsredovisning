# Så fungerar sifferkontrollen

En genomgång av kedjan från fil till rapport, hur konverteringsmotorn läser en årsredovisning och vad var och en av
kontrollerna S1–S12 gör. Formaten beskrivs fält för fält i [dokument/1](dokument-1.md) och
[kontroller/1](kontroller-1.md); den här sidan förklarar logiken.

Två principer gäller hela vägen:

- **Ingen AI räknar.** Allt som räknas och jämförs är vanlig Python: samma fil ger alltid samma svar. Claude läser
  bara av skannade sidor, och då två gånger, så att koden kan jämföra läsningarna.
- **Ingen mall.** Motorn läser av det som står, i den ordning det står, och flyttar aldrig en rad. Strukturen (vilka
  rader en summa omfattar, vilken not som hör till vilken post) tas ur dokumentet självt. Kan något inte avgöras
  säkert blir det *kan inte kontrolleras* med skäl, aldrig en gissning.

## Kedjan

![Kedjan från årsredovisning till rapport](bilder/kedjan.svg)

| Steg | Kod | In | Ut |
|---|---|---|---|
| Inläsning | `sifferkontroll/inlasning/` | pdf, xlsx eller txt | `Inlast`: sidor med textrader (mellanrummen kvar) |
| Avläsning | `sifferkontroll/avlasning.py` | skannade sidor | två läsningar (A och B) som koden jämför |
| Konvertering | `sifferkontroll/konvertering/` | `Inlast` | `dokument/1`: avsnitt, tabeller, kolumner, rader, celler |
| Kontroller | `sifferkontroll/kontroller/` | `dokument/1` (+ fjolårets) | `kontroller/1`: en post per kontroll och per belopp |
| Rapport | `sifferkontroll/rapport.py` | `dokument/1` + `kontroller/1` | Excel-utkast |

`dokument/1` är kontraktet mellan de två halvorna. Allt före det handlar om filformat, allt efter det bara om
siffror: kontrollerna vet inte om dokumentet kom som pdf, Excel eller text.

### Inläsning

`las()` väljer läsare på filändelsen.

- **Pdf** (`pdftext.py`) tar ut textlagret i layoutläge, så att varje rad behåller sina mellanrum. Kända pdf-fel lagas
  på vägen: formulärsidor plattas till, en skalad textmatris räknas om, ett textobjekt med flera placerade fält
  delas upp per fält (annars mäter layoutläget avstånden i mellanslag och delraderna hamnar i fel kolumn, issue
  #80), felkodade å/ä/ö rättas, vriden text vrids tillbaka, uppslag delas och signeringsstämplar tas bort. Vad som lagades skrivs i `lagningar`.
- **Excel** läses blad för blad. Varje kolumn får en fast bredd, text vänsterställd och tal högerställda, så att
  beloppen hamnar under varandra precis som i en pdf.
- **Text** är layouttext med `=== SIDA n ===` mellan sidorna (testkorpusen).

Sedan rensas sidorna (`rensning.py`): dubbelskriven "fejkad fetstil", sidnummer och sidhuvud/sidfot som upprepas på
flera sidor blir blanksteg, så att radnumren och kolumnlägena står kvar. Inläsningen ändrar aldrig ett belopp.

### Avläsning av skannade sidor

En sida som bara är en bild (`sidklass.py`) har inget textlager. Första körningen tar ut sidbilderna och skriver
`uppdrag.json` (slutkod 5). Claude läser av varje sida två gånger, oberoende av varandra: läsning A ur hela
sidbilden, läsning B ur de två inzoomade halvorna. När båda läsningarna är inlämnade konverterar körningen
dokumentet en gång med läsning A och en gång med läsning B och jämför dem belopp för belopp: samma tabell, rad och
kolumn. Ett belopp används bara när båda läsningarna är lika. Annars blir det osäkert, och ingen kontroll får välja
mellan två olika läsningar.

Ordningen är kod, inte en uppmaning (`ta_emot`, issue #72):

| Spärr | Vad programmet gör |
|---|---|
| A före B | Varje körning lämnar in läsningsfilerna som finns. Läsning B av en sida tas emot bara om läsning A av sidan låstes vid en tidigare körning; annars flyttas den till `avvisade/` och måste göras om. Utskriften lämnar ut läsning B först när läsning A är låst. |
| Låsning | En inlämnad läsning kopieras till `inlamnat/`, skrivskyddas, registreras med SHA-256 i `inlamnat/logg.json` och tas bort ur arbetsmappen. En ny fil med samma namn avvisas. Har en låst läsning ändrats eller tagits bort stoppas avläsningen (slutkod 7) och måste göras om. Jämförelsen läser bara låsta läsningar. |
| Teckenidentiska läsningar | Är läsning A och B lika i varje tecken (radslut och blanksteg sist på raden räknas inte) på en sida med minst tio ifyllda tal, noteras sidan i `inlamnat/logg.json` och i dokumentet (`avlasning.identiska`). Det blir ingen varning i utskriften eller rapporten: på rena skanningar blev två oberoende läsningar lika på 16 av 68 sidor, så varningen var ett falsklarm (issue #112). Beloppen används som förut. Det som hindrar en avskriven läsning är ordningen och låsningen ovan. |

Programmet kan inte se om läsning B gjordes i en egen underagent eller i samma samtal som läsning A; det står i
skillen, som säger vad Claude ska skriva i svaret när det inte gick.

Rapporten, dokumentet, kontrollerna och avläsningsmappen skrivs aldrig inuti ett git-repo (en mapp med `.git` ovanför
sökvägen); körningen stoppas då med slutkod 7.

## Konverteringen

![Konverteringsmotorns sex steg](bilder/konvertering.svg)

`konvertera()` i `konvertering/motor.py`:

1. **Tolka rader** (`rader.py`, `tolka_rad`). Två eller fler mellanslag skiljer fälten åt. Varje fält får sitt
   teckenläge och en typ: text, belopp, not (`"2, 3"`) eller period (`2026-12-31`, `Not`, `tkr`). Belopp tolkas i
   `belopp.py`: mellanslag som tusentalsavgränsare, minus som `-`, `−` eller parentes, tankstreck = 0. Ett fält som
   kan delas i belopp på mer än ett sätt blir `osaker`.
2. **Skarva etiketter.** En etikett som bryts på två rader ("Av- och nedskrivningar av materiella och" /
   "immateriella anläggningstillgångar  -120 000") blir en rad.
3. **Dela i avsnitt** (`avsnitt.py`). Dokumentets egna rubriker avgör delen: förvaltningsberättelse,
   flerårsöversikt, eget kapital, resultatdisposition, resultaträkning, balansräkning, kassaflödesanalys, noter
   ("Not 3 Inventarier"), underskrifter. En rubrik direkt före en annan rubrik är en rad i innehållsförteckningen; en
   rubrik som upprepas på nästa sida fortsätter samma del.
4. **Gruppera tabeller.** En rad med kolumnrubriker (år, datum, "Not") startar en tabell, en notrubrik startar en
   nottabell, långa meningar blir löptext (`stycken`).
5. **Hitta kolumner** (`_kolumner`, `_kluster`). Se nedan.
6. **Bygg celler.** Varje belopp blir `{kolumn, text, varde, osaker}`; notnumret läggs på raden. Två belopp i samma
   kolumn på samma rad blir osäkra. `summaord` säger bara vad namnet brukar betyda ("stark" för Summa/Totalt,
   "svag" för Årets resultat, Utgående ...); kontrollerna avgör om raden är en summa.

### Kolumner utan mall

![Från layouttext till celler](bilder/kolumner.svg)

Kolumnerna hittas där beloppen *slutar*. Beloppen är högerställda, så deras högerkanter står i rader. Högerkanter
som ligger högst 3 tecken isär är samma kolumn. Två grupper som aldrig står på samma rad och ligger högst 12 tecken
isär slås ihop (kolumner som flyttar sig lite mellan sidor). En första grupp med bara små heltal under rubriken Not
är notkolumnen. Kolumnens namn tas från kolumnrubriken som står närmast ovanför.

När högerkanterna inte går att lita på (en del program lägger summaraderna eller delraderna i ett annat läge, så
att klustringen ger fler kolumner än tabellen har) får ordningen på raden avgöra: de rader som har ett belopp i
varje kolumn ger kolumnernas lägen, och övriga belopp placeras på närmaste läge. Ett belopp som står lika nära två
kolumner, eller för långt från båda, blir osäkert. Namnger huvudet kolumnerna med text (eget kapital-tabellens
Aktiekapital, Reservfond ...) räknas rubrikerna i stället för att läggas på läge, eftersom rubrikerna ofta står
långt till höger om beloppen. Rubriker på flera rader förs samman på läget, utan antaganden om ord eller antal
kolumner: fält som överlappar eller nuddar varandra på någon rad bildar ett block, två grannblock med text på olika
rader slås ihop med den närmaste, och står rubrikerna så tätt att en rad har flera fält i ett block får varje fält
den rubrik på ankarraden det överlappar mest. En grupprubrik ovanför ("Bundet eget kapital") hör inte till någon
kolumn, och ett fält som inte går att föra till en enda rubrik ger inga namn hellre än fel namn (issue #63). Är rubrikerna lika
många som beloppen på de fullständiga raderna får de kolumnerna i ordning; annars får kolumnerna inget namn och
beloppen kan inte kontrolleras mot balansräkningen.

Ett enhetsfält mellan radnamnet och beloppen ("Nettoomsättning   tkr   22 386", "Soliditet   %   61,1") är ingen
kolumn och ingen del av radnamnet. Det sparas som radens `enhet`. En rad i en annan kronenhet än tabellen räknas
inte om och kan inte kontrolleras.

## Kontrollerna S1–S12

![Vad kontrollerna jämför](bilder/kontroller.svg)

Alla kontroller läser bara `dokument/1` och ger en post per kontrollerad cell med status `stammer`, `avviker` (med
beräknat värde och differens) eller `kan_ej_kontrolleras` (med skäl). Gemensamt (`gemensamt.py`):

- **Kolumnen** hittas på året i kolumnrubriken ("2026", "2026-12-31", "2025/26"). Har tabellen inga årsrubriker
  står årets belopp först och jämförelseåret därefter.
- **Rader paras på namn**, aldrig på belopp (`namn.py`). Två rader med samma namn ger ingen träff: då vet koden inte
  vilken som avses.
- **Avrundning och enheter.** I kr ska beloppen vara exakt lika; i tkr och mkr godtas en enhet. Står beloppen i olika
  enheter räknas de om till den grövre och en enhet godtas. Procent jämförs med det antal decimaler som står.
- **Tabellens enhet i S3 och S7** (`Enhet`). Konverteringen säger varifrån varje tabells enhet kommer
  (`enhet_kalla`). Står ingen enhet vid eget kapital-tabellen eller resultatdispositionen är dokumentets enhet bara
  ärvd, och den gäller ofta inte: dokumentet säger tkr om räkningarna, tabellen står i kr. Enheten tas då ur delens
  text, annars kr om hela årsredovisningen står i kr, annars som den enda enhet där raderna stämmer med räkningarna.
  Går den inte att fastställa kan raderna inte kontrolleras mot räkningarna.

### S1 Summor i räkningarna

Varje summarad i resultaträkningen, balansräkningen, eget kapital-tabellen och kassaflödesanalysen ska vara summan
av raderna den omfattar, kolumn för kolumn (`summor.py`). Vilka rader det är tas ur tabellen: de närmast föregående
raderna och delsummorna vars summa stämmer i flest kolumner. Den följden och det sättet gäller för alla kolumner i
summaraden; en kolumn där den inte stämmer avviker. Finns en rubrik med samma namn ("Summa kortfristiga fordringar" →
"Kortfristiga fordringar") räknas inga rader ovanför den, och stämmer ingen följd används raderna under den. Beloppen
räknas som de står, som absolutbelopp eller som första raden minus resten (kostnader utan minustecken); i
resultaträkningen och noterna också med radernas namn (kostnader dras av, förutbetalda och upplupna kostnader räknas
inte som kostnader). En summa som stämmer bara när tecknet byts på någon rad får en anmärkning som namnger raderna
(issue #74). När en summa stämmer om en avvikande delsumma räknas om, rapporteras felet bara på delsumman (`foljd_av`).

### S2 Balansräkningen går ihop

Summa tillgångar = summa eget kapital och skulder, kolumn för kolumn (`balans.py`). I kr exakt; i tkr och mkr blir en
skillnad på högst två enheter *kan inte kontrolleras* med avrundning som skäl, inte en avvikelse.

### S3 Årets resultat och eget kapital

`eget_kapital.py`:

1. Årets resultat i balansräkningen mot resultaträkningen, båda åren.
2. Tabellen Förändringar i eget kapital: raden Årets resultat mot resultaträkningen; Belopp vid årets utgång per
   kolumn mot balansräkningen; Belopp vid årets ingång mot balansräkningens jämförelsekolumn Kolumnen Årets
   resultat på ingångs-, utgångs- och daterade rader jämförs också med resultaträkningen (issue #63).
3. Vågrätt: Totalt = summan av de andra kolumnerna på varje rad; en rad utan Totalt (Balanseras i ny räkning) ska bli 0.

Kolumnerna paras med balansräkningens rader på namn ("Balanserat" = "Balanserat resultat", "Totalt" = "Summa eget
kapital"). Tabellens enhet bestäms som i S7.

### S4 Noterna mot räkningarna

En rad som hänvisar till en not ("Inventarier  3") jämförs med notens summarad (`noter.py`). Summaraden väljs i
ordningen Redovisat/Bokfört värde, Summa/Totalt, en ensam Utgående-rad. I resultaträkningen godtas omvänt tecken,
eftersom noter ofta visar kostnader utan minus. En not utan summarad (Medelantal anställda) är ingen specifikation och
jämförs inte; en rad som hänvisar till en not som saknas avviker.

Antal personer är aldrig en summarad (issue #96, `noter._antalsrader`). Rader under en rubrik om medelantalet
anställda ("Medelantalet anställda", "Antal anställda", också notens egen rubrik) fram till blockets första summarad
räknas som antal, liksom rader som själva säger det ("varav män", "Kvinnor"). En rubrik som också nämner löner
("Medelantalet anställda samt löner, andra ersättningar ...") öppnar inget sådant block. Har noten bara antal prövas
kopplingen till Personalkostnader inte, och raderna får skälet "antal anställda, jämförs inte med
resultaträkningen". Har den också löner jämförs bara kronbeloppen. S5 summerar antalsraderna som förut, S13 prövar
dem inte som delar av posten, och S8 behandlar "varav män" som en del, som förut.

Tre fall blir aldrig gröna av att beloppen är lika, eftersom noten bara visar en del av posten:

- **Delar av posten.** Alla beloppsrader säger att de är en del ("varav", "förfaller senare än fem år"). Noten
  jämförs inte med posten här; att delen inte är större prövas av S13.
- **Koncerninterna belopp.** "Räntekostnader, koncernföretag" är en del av "Räntekostnader och liknande
  resultatposter" och prövas som en del (S13). Heter posten själv koncernföretag är noten en specifikation.
- **Skulder som avser flera poster** (`flera_poster.py`). Varje rad i noten paras på namn med raden i
  balansräkningen och avviker bara om noten är större. Står ett totalbelopp i notens text ("banklån om 1 250 000 kr
  redovisas under följande poster") ska notens rader summera till det.

### S5 Noternas summor

Samma kontroll som S1, körd inom varje not (`notsummor.py`): Summa, Utgående anskaffningsvärden, Redovisat värde
ska vara summan av raderna de omfattar. En summa som bara upprepar en enda post stämmer inte av något och ger ingen
kontroll.

### S6 Flerårsöversikten

Årets och jämförelseårets kolumn jämförs med räkningarna, på namn med vanliga benämningar (Balansomslutning = Summa
tillgångar) (`flerar.py`). Översikten är ofta i tkr och räkningarna i kr; då räknas om och en tkr godtas. Soliditeten
räknas om: (eget kapital + andel av obeskattade reserver) / summa tillgångar, med andelen ur årsredovisningens egen
definition. Saknas definitionen används 79,4 %; stämmer det blir soliditeten avprickad med en anmärkning, annars
grå, aldrig avvikande. Äldre år stäms av i S8.

### S7 Resultatdispositionen

Den första Summa-raden skiljer medlen till förfogande från dispositionen (`disposition.py`).

1. Varje rad före summan mot balansräkningens eget kapital, årets kolumn ("Balanserad vinst" = "Balanserat resultat").
2. Summa till förfogande = raderna före den.
3. Disponerat = summa till förfogande; en egen Summa-rad ska vara summan av raderna ovanför.

Dispositionen står ofta i kr när räkningarna står i tkr; enheten bestäms som i S3 (se Tabellens enhet ovan).

### S8 Jämförelsetalen mot fjolåret

Körs bara med `--fjolar` (`jamforelse.py`). Fjolårets årsredovisning går genom samma kedja. Årets jämförelsetal ska
vara fjolårets belopp:

- resultat- och balansräkningen: jämförelsekolumnen mot fjolårets årskolumn;
- noterna: paras på rubrik (numret kan ändras), raderna på namn; en tabell efter en ny kolumnrubrik mitt i noten
  hör till noten (#126), och en tabell utan år i en not där en annan tabell har år läses inte efter läge (#127);
- flerårsöversikten: varje äldre år mot samma år i fjol;
- eget kapital: årets ingång mot fjolårets utgång.

Ett namn som förekommer lika många gånger båda åren paras i ordning, annars med rubriken ovanför. En rad som saknas
i fjol stämmer bara om beloppet är 0 och fjolårets del inte har någon rad som inte kunde paras (annars kan 0 vara
samma post under ett nytt namn). Summarader som bara finns ena året och redovisningsprinciperna jämförs inte.
Noten om redovisnings- och värderingsprinciper (känd på rubriken, inte på numret) tas inte med i dokumentet alls: talen där
(avskrivningstider, procent) är inga belopp och räknas inte bland beloppen (issue #69).

### S9 Belopp i förvaltningsberättelsens text

"Nettoomsättningen uppgick till 22,4 Mkr (20,9 Mkr)" jämförs med raden i räkningarna, årets belopp mot årets kolumn
och beloppet inom parentes mot jämförelsekolumnen (`lopande_text.py`). Bara säkra fall: texten ska nämna posten
(nettoomsättning, rörelseresultat, resultat efter finansiella poster, resultat före skatt, årets resultat,
balansomslutning, eget kapital) och direkt därefter beloppet med enhet. Förändringar ("ökade med"), andra bolag
("dotterbolagets") och noterna jämförs inte. Textens avrundning godtas. S9 färgar inga belopp, eftersom beloppet står
i texten.

### S11 Ingående värden i noterna mot utgående

I en not med ingående och utgående värden (anskaffningsvärden, ackumulerade av- och nedskrivningar, uppskrivningar,
andelar, fordringar) är årets ingående värde fjolårets utgående (`ingaende.py`, issue #70). Raden "Ingående X" i
årets kolumn jämförs med raden "Utgående X" i jämförelsekolumnen i samma not, och med `--fjolar` också med raden
"Utgående X" i fjolårets kolumn i fjolårets not (noterna paras på rubrik som i S8). Paren tas ur notens struktur: en
ingående rad och närmast följande utgående rad med samma namn. En avvikelse visas på den ingående raden.

### S12 Omklassificeringarna i noterna tar ut varandra

En omklassificering ut ur en anläggningsnot ska motsvaras av en lika stor in i en annan (`omklassificeringar.py`,
issue #91). Per årskolumn summeras raderna "Omklassificeringar" (och "Omföringar", "Omfördelningar") i alla noter, var
för sig bland anskaffningsvärdena och bland ackumulerade av-, ned- och uppskrivningar; blocket läses ur raderna
"Ingående ..." och "Utgående ..." runt raden. Summan 0: varje rad stämmer. En rad utan motpost bland
omklassificeringarna kan inte kontrolleras (motposten kan vara bokförd som inköp eller gälla en omsättningstillgång
utan not). Annars avviker raderna, med summan som differens. Noterna i en grupp ska ha samma enhet.

### S13 Delbelopp i noterna mot posten

En delnot ("varav från koncernföretag", "räntekostnader som avser skulder till koncernföretag", "skulder som ska
betalas senare än fem år efter balansdagen") prövas mot posten som hänvisar till den (`delbelopp.py`, issue #92):
delen får inte vara större till beloppet. Större avviker. Inte större: kontrollen stämmer men prickar inte av
beloppet (`ej_avprickad`), eftersom det inte visar att delen är rätt; beloppet förblir grått och skälet säger vad som
prövades. Bara rena delnoter prövas, och aldrig noter om ställda säkerheter, eventualförpliktelser, krediter,
verkligt värde eller taxeringsvärde. Förr gjorde S4 prövningen och gav bara resultat när delen var större.

## Avprickningen: grönt, blå ränder, rött och grått

`_avprickning` i `kontroller/__init__.py` ger varje belopp i årsredovisningen en status:

| Status | När |
|---|---|
| Grön (`stammer`) | beloppet är prövat i minst en kontroll som stämmer (som summan, eller jämfört med en annan plats: not, annan del, fjolåret), och ingen annan kontroll av det avviker eller kunde inte göras |
| Ljusblå ränder (`bara_i_summa`, "Bara i summa") | som grön, men beloppet ingår bara som term i summor som stämmer och är inte prövat på annat sätt (issue #43). Vilka roller som räknas som prövade: [kontroller-1.md](kontroller-1.md) |
| Röd (`avviker`) | beloppet är det som kontrolleras i en kontroll som avviker |
| Grå (`ej_kontrollerad`) | ingen kontroll omfattar beloppet, en kontroll kunde inte göras, beloppet ingår i en summa som avviker, eller beloppet är en del av en post och bara prövat mot att det inte är större än posten (S13) |

En rad i en summa som avviker blir grå, inte röd: det är summan som avviker, och det går inte att säga vilken av
raderna som är fel. Grönt betyder alltså att allt som prövades för beloppet stämde.

## Rapporten

`rapport.py` skriver ett Excel-utkast med tre flikar: Översikt (antal och alla avvikelser med länk till beloppet),
Årsredovisning (rad för rad, varje belopp färgat med kommentar) och Kontroller (allt som kördes). Resultatet är
underlag för den ansvariga medarbetarens granskning och bildar ingen revisionsuppfattning.
