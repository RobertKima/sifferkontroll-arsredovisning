"""S5: noternas summor. Samma kontroll som S1 (summor.kontrollera_tabell), körd på varje nottabell.

Varje summarad i en not (Summa, Utgående anskaffningsvärden, Redovisat värde ...) ska vara summan av raderna den
omfattar. Raderna tas ur noten själv, aldrig ur en mall.

En summa som bara upprepar en enda post (en enradig not med summarad) stämmer inte av något och ger ingen
kontroll; en summa av en enda delsumma som själv kontrollerats (Redovisat värde = Utgående anskaffningsvärden) gör det.
"""
from .summor import kontrollera_tabell


def kontrollera(dokument):
    ut = []
    for a in dokument["avsnitt"]:
        if a["typ"] != "noter":
            continue
        for t in a["tabeller"]:
            ut.extend(kontrollera_tabell(a, t, kontroll="S5"))
    return ut
