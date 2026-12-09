"""Kolumnrubriker i text och enhetsfält i raden (issue #22 och resten av #20).

Allt bygger på påhittade tabeller och det fiktiva testbolaget HAN-REN. Inga verkliga årsredovisningar används.
"""
from conftest import text

HAN = text("HAN-REN", "arsredovisning_2026.txt")

HAN_EK = """Belopp i kr                                              Aktiekapital            Balanserat          Årets resultat                   Totalt
                                                                                     resultat
Belopp vid årets ingång                                      100 000              5 197 104                 468 370              5 765 474
Utdelning                                                                           -400 000                                      -400 000
Balanseras i ny räkning                                                              468 370               -468 370
Årets resultat                                                                                              520 774                520 774
Belopp vid årets utgång                                      100 000              5 265 474                 520 774              5 886 248
"""

HAN_FLERAR = """Belopp i tkr                                                     2026                    2025                   2024                   2023
Nettoomsättning                                                22 386                 20 930                 20 140                 19 300
Resultat efter finansiella poster                                 869                     748                    794                    705
Soliditet (%)                                                     61,1                   58,9                   58,0                   55,2
"""


def _byt(t, gammal, ny):
    assert gammal in t, gammal
    return t.replace(gammal, ny, 1)


def _rad(etikett, falt):
    """En rad i layoutläge: etiketten till vänster och varje text högerställd mot sin högerkant."""
    rad = etikett
    for slut, t in sorted(falt.items()):
        assert slut - len(t) >= len(rad) + 2, (etikett, falt)
        rad = rad.ljust(slut - len(t)) + t
    return rad


def _status(res, kontroll=None):
    return sorted((k["kontroll"], k["text"], k["status"]) for k in res["kontroller"]
                  if k["status"] != "stammer" and (kontroll is None or k["kontroll"] == kontroll))


def _tabeller(dok, typ):
    return [t for a in dok["avsnitt"] if a["typ"] == typ for t in a.get("tabeller", [])]


def _per_kolumn(tabell):
    """{radnamn: {kolumnnamn: belopp}}: vad som står i vilken kolumn, oberoende av lägena."""
    namn = {k["index"]: k["namn"] for k in tabell["kolumner"]}
    return {r["text"]: {namn[c["kolumn"]]: (c["varde"], c["osaker"]) for c in r.get("celler", [])}
            for r in tabell["rader"] if r["typ"] == "belopp"}


# --- #22: avstavade kolumnrubriker på två rader ---
#
# Pilotfilens mönster: de fullständiga raderna (ingång, utgång) står i ett läge, delraderna några tecken till höger
# om det, och rubrikerna långt till höger om beloppen. Klustringen ger då fler kolumner än rubrikerna, och
# rubrikerna lades förut på närmaste läge, så att kolumnerna förskjöts.

SEX = [60, 90, 120, 150, 180, 210]  # de fullständiga radernas högerkanter
DELRAD = 14  # delraderna står så här mycket längre till höger
RUBRIK = 8  # rubrikernas högerkanter står så här mycket längre till höger än beloppen

EN_RAD = ["Aktiekapital", "Uppskrivningsfond", "Reservfond", "Balanserat resultat", "Årets resultat", "Totalt"]
TVA_RADER = (["Aktie-", "Uppskriv-", "Reserv-", "Balanserat", "Årets", "Totalt"],
             ["kapital", "ningsfond", "fond", "resultat", "resultat", ""])

# Påhittat bolag i tkr. Raderna summerar vågrätt och lodrätt.
SEX_RADER = [
    ("Belopp vid årets ingång", 0, ["20 000", "1 757", "4 082", "1 327", "1 420", "28 586"]),
    ("Utdelning", DELRAD, ["", "", "", "-1 000", "", "-1 000"]),
    ("Balanseras i ny räkning", DELRAD, ["", "", "", "1 420", "-1 420", ""]),
    ("Upplösning av uppskrivningsfond", DELRAD, ["", "-39", "", "39", "", ""]),
    ("Årets resultat", DELRAD, ["", "", "", "", "219", "219"]),
    ("Belopp vid årets utgång", 0, ["20 000", "1 718", "4 082", "1 786", "219", "27 805"]),
]


def _sex_kolumner(huvudrader, rader=SEX_RADER):
    ut = ["Förändringar i eget kapital"]
    for i, rubriker in enumerate(huvudrader):
        ut.append(_rad("Belopp i tkr" if i == 0 else "", {s + RUBRIK: r for s, r in zip(SEX, rubriker) if r}))
    for etikett, indrag, belopp in rader:
        ut.append(_rad(etikett, {s + indrag: b for s, b in zip(SEX, belopp) if b}))
    return "\n".join(ut) + "\n"


VANTAT = {
    "Belopp vid årets ingång": {"Aktiekapital": 20_000, "Uppskrivningsfond": 1_757, "Reservfond": 4_082,
                                "Balanserat resultat": 1_327, "Årets resultat": 1_420, "Totalt": 28_586},
    "Utdelning": {"Balanserat resultat": -1_000, "Totalt": -1_000},
    "Balanseras i ny räkning": {"Balanserat resultat": 1_420, "Årets resultat": -1_420},
    "Upplösning av uppskrivningsfond": {"Uppskrivningsfond": -39, "Balanserat resultat": 39},
    "Årets resultat": {"Årets resultat": 219, "Totalt": 219},
    "Belopp vid årets utgång": {"Aktiekapital": 20_000, "Uppskrivningsfond": 1_718, "Reservfond": 4_082,
                                "Balanserat resultat": 1_786, "Årets resultat": 219, "Totalt": 27_805},
}


def test_rubriker_pa_en_rad_ger_ratt_kolumner(kor):
    dok, _ = kor(_sex_kolumner([EN_RAD]))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == EN_RAD
    per = _per_kolumn(t)
    assert {r: {k: v for k, (v, _) in c.items()} for r, c in per.items()} == VANTAT
    assert not any(o for c in per.values() for _, o in c.values())


def test_avstavade_rubriker_pa_tva_rader_ger_samma_kolumner_som_pa_en_rad(kor):
    en, _ = kor(_sex_kolumner([EN_RAD]), namn="en.txt")
    tva, _ = kor(_sex_kolumner(TVA_RADER), namn="tva.txt")
    (t_en,), (t_tva,) = _tabeller(en, "eget_kapital"), _tabeller(tva, "eget_kapital")
    assert [k["namn"] for k in t_tva["kolumner"]] == [k["namn"] for k in t_en["kolumner"]] == EN_RAD
    assert _per_kolumn(t_tva) == _per_kolumn(t_en)


def test_sista_rubriken_bruten_utan_bindestreck(kor):
    """"To" / "talt": delarna paras på läget, och kolumnen är Totalt för kontrollen."""
    rubriker = (TVA_RADER[0][:-1] + ["To"], TVA_RADER[1][:-1] + ["talt"])
    dok, res = kor(_sex_kolumner(rubriker))
    (t,) = _tabeller(dok, "eget_kapital")
    namn = [k["namn"] for k in t["kolumner"]]
    assert namn[:5] == EN_RAD[:5] and namn[5].replace(" ", "") == "Totalt", namn
    vagratt = [k for k in res["kontroller"] if k["kontroll"] == "S3" and "Totalt = summan" in k["text"]]
    assert vagratt and all(k["status"] == "stammer" for k in vagratt), vagratt


def test_delrad_mitt_emellan_tva_kolumner_kan_inte_kontrolleras(kor):
    """En delrad som står lika långt från två kolumner placeras inte: beloppet blir osäkert, inte gissat."""
    rader = SEX_RADER[:1] + [("Utdelning", 15, ["", "", "", "-1 000", "", "-1 000"])] + SEX_RADER[2:]
    dok, res = kor(_sex_kolumner(TVA_RADER, rader))
    (t,) = _tabeller(dok, "eget_kapital")
    assert [k["namn"] for k in t["kolumner"]] == EN_RAD
    utdelning = next(r for r in t["rader"] if r["text"] == "Utdelning")
    assert utdelning["celler"][0]["osaker"], utdelning  # mitt emellan Balanserat resultat och Årets resultat
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def _han_ek(huvud, delrad=DELRAD, rubrik=RUBRIK):
    """HAN-REN:s eget kapital-tabell i pilotfilens mönster: delraderna till höger om de fullständiga raderna och
    rubrikerna långt till höger om beloppen."""
    lagen = [61, 91, 121, 151]
    rader = [("Belopp vid årets ingång", 0, ["100 000", "5 197 104", "468 370", "5 765 474"]),
             ("Utdelning", delrad, ["", "-400 000", "", "-400 000"]),
             ("Balanseras i ny räkning", delrad, ["", "468 370", "-468 370", ""]),
             ("Årets resultat", delrad, ["", "", "520 774", "520 774"]),
             ("Belopp vid årets utgång", 0, ["100 000", "5 265 474", "520 774", "5 886 248"])]
    ut = []
    for i, rubriker in enumerate(huvud):
        hoger = [lagen[-1] + rubrik - 30 * (len(rubriker) - 1 - j) for j in range(len(rubriker))]
        ut.append(_rad("Belopp i kr" if i == 0 else "", {s: r for s, r in zip(hoger, rubriker) if r}))
    for etikett, indrag, belopp in rader:
        ut.append(_rad(etikett, {s + indrag: b for s, b in zip(lagen, belopp) if b}))
    return _byt(HAN, HAN_EK, "\n".join(ut) + "\n")


def test_pilotfilens_monster_ger_inga_avvikelser(kor):
    _, ren = kor(HAN)
    huvud = (["Aktie-", "Balanserat", "Årets", "To"], ["kapital", "resultat", "resultat", "talt"])
    dok, res = kor(_han_ek(huvud), namn="b.txt")
    (t,) = _tabeller(dok, "eget_kapital")
    namn = [k["namn"] for k in t["kolumner"]]
    assert namn[:3] == ["Aktiekapital", "Balanserat resultat", "Årets resultat"], namn
    assert _status(res) == _status(ren)
    s3 = [k for k in res["kontroller"] if k["kontroll"] == "S3"]
    assert len(s3) == len([k for k in ren["kontroller"] if k["kontroll"] == "S3"])


def test_fler_rubriker_an_belopp_provas_aldrig_mot_fel_kolumn(kor):
    """Huvudet namnger fem kolumner men raderna har fyra belopp: vilken rubrik som hör till vilket belopp går inte
    att avgöra. Beloppen blir inte kontrollerade i stället för att prövas mot fel kolumn."""
    huvud = (["Aktie-", "Reserv-", "Balanserat", "Årets", "To"], ["kapital", "fond", "resultat", "resultat", "talt"])
    dok, res = kor(_han_ek(huvud), namn="b.txt")
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]
    (t,) = _tabeller(dok, "eget_kapital")
    assert not any(k["namn"] for k in t["kolumner"]), t["kolumner"]


# --- #20: enhetsfält i raden ---

def _flerar_med_enheter(enheter, huvud="Belopp i tkr", netto=("22 386", "20 930", "20 140", "19 300")):
    """HAN-REN:s flerårsöversikt med ett enhetsfält mellan radnamnet och beloppen."""
    ar = [65, 89, 112, 135]
    rader = [("Nettoomsättning", list(netto)),
             ("Resultat efter finansiella poster", ["869", "748", "794", "705"]),
             ("Soliditet", ["61,1", "58,9", "58,0", "55,2"])]
    ut = [_rad(huvud, dict(zip(ar, ["2026", "2025", "2024", "2023"])))]
    for (etikett, belopp), e in zip(rader, enheter):
        ut.append(_rad(etikett, {41: e, **dict(zip(ar, belopp))} if e else dict(zip(ar, belopp))))
    return _byt(HAN, HAN_FLERAR, "\n".join(ut) + "\n")


def _s6(res):
    return sorted((k["kontroll"], k.get("kolumn"), k["status"], k.get("angivet")) for k in res["kontroller"]
                  if k["kontroll"] == "S6")


def test_enhetsfalt_i_raden_ger_samma_arskoppling_som_utan(kor):
    dok_utan, utan = kor(_flerar_med_enheter(["", "", ""]), namn="a.txt")
    dok_med, med = kor(_flerar_med_enheter(["tkr", "tkr", "%"]), namn="b.txt")
    (t_utan,), (t_med,) = _tabeller(dok_utan, "flerarsoversikt"), _tabeller(dok_med, "flerarsoversikt")
    assert [r["text"] for r in t_med["rader"]] == ["Nettoomsättning", "Resultat efter finansiella poster", "Soliditet"]
    assert [r.get("enhet") for r in t_med["rader"]] == ["tkr", "tkr", "%"]
    assert [r["celler"] for r in t_med["rader"]] == [r["celler"] for r in t_utan["rader"]]
    assert t_med["kolumner"] == t_utan["kolumner"]
    assert _s6(med) == _s6(utan)
    assert len(_s6(med)) == 6 and all(s == "stammer" for _, _, s, _ in _s6(med))


def test_alla_enheter_i_raden_ar_ingen_kolumn(kor):
    _, utan = kor(_flerar_med_enheter(["", "", ""]), namn="a.txt")
    for e in ("kr", "Mkr", "st", "kr/kvm", "(tkr)", "KSEK", "%"):
        dok, _ = kor(_flerar_med_enheter(["", e, ""]), namn="b.txt")
        (t,) = _tabeller(dok, "flerarsoversikt")
        rad = t["rader"][1]
        assert rad["text"] == "Resultat efter finansiella poster", (e, rad)
        assert [c["kolumn"] for c in rad["celler"]] == [0, 1, 2, 3], (e, rad)


def test_enheten_i_raden_ger_tabellens_enhet_nar_huvudet_saknar_den(kor):
    _, utan = kor(_flerar_med_enheter(["", "", ""]), namn="a.txt")
    dok, med = kor(_flerar_med_enheter(["tkr", "tkr", "%"], huvud=""), namn="b.txt")
    (t,) = _tabeller(dok, "flerarsoversikt")
    assert t["enhet"] == "tkr"
    assert _s6(med) == _s6(utan)


def test_annan_enhet_i_raden_an_i_tabellen_provas_inte(kor):
    """Raden står i Mkr i en tabell i tkr: beloppet räknas inte om på en gissning, och det larmar inte."""
    _, res = kor(_flerar_med_enheter(["Mkr", "", ""], netto=("22,4", "20,9", "20,1", "19,3")))
    netto = [k for k in res["kontroller"] if k["kontroll"] == "S6" and "Nettoomsättning" in k["text"]]
    assert netto and all(k["status"] == "kan_ej_kontrolleras" for k in netto), netto
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]
