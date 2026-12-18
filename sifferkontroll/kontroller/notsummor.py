"""S5: noternas summor. Samma kontroll som S1 (summor.kontrollera_tabell), körd på varje nottabell.

Varje summarad i en not (Summa, Utgående anskaffningsvärden, Redovisat värde ...) ska vara summan av raderna den
omfattar. Raderna tas ur noten själv, aldrig ur en mall.

En summa som bara upprepar en enda post (en enradig not med summarad) stämmer inte av något och ger ingen
kontroll; en summa av en enda delsumma som själv kontrollerats (Redovisat värde = Utgående anskaffningsvärden) gör det.
En Summa-rad som INTE är lika med sin enda rad avviker däremot (issue #47): summan kan inte vara något annat än raden.
En summarad utan text eller "Summa ..." direkt under notens enda rad prövas mot raden (issue #90): lika ger en kontroll
som stämmer, men beloppen blir bara i summa tills raden är prövad på annat sätt (S8); olika avviker.
"Utgående X" direkt under "Ingående X" (inget har ändrats under året) prövas på samma sätt mot den ingående raden.
Det gäller nottabellen som börjar med notens rubrik; i en senare tabell i samma not (en ny kolumnrubrik mitt i noten)
kan summan omfatta rader ovanför kolumnrubriken, och där kan den inte kontrolleras som förut.
"""
from .summor import kontrollera_tabell, notens_tabeller


def kontrollera(dokument):
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] != "noter":
            continue
        tabeller = a["tabeller"]
        for n, t in enumerate(tabeller):
            # Senare tabeller i samma not (tills en annan not börjar) med belopp: summan kan stå där.
            noten = notens_tabeller(tabeller, t)
            efter = noten[next(k for k, x in enumerate(noten) if x is t) + 1:]
            fortsatter = any(r["typ"] == "belopp" for u in efter for r in u["rader"])
            ut.extend(kontrollera_tabell(a, t, kontroll="S5", enradig=bool(t.get("not")), fortsatter=fortsatter))
    return ut
