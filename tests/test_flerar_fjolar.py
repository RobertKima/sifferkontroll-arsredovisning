"""S8: äldre år i flerårsöversikten mot samma år i fjolårets flerårsöversikt (issue #62), på testpaketets påhittade
bolag och syntetiska varianter av det. Inga verkliga årsredovisningar används.

Varje år i årets översikt som är äldre än räkenskapsåret och som också står i fjolårets översikt jämförs med samma år
och rad där: grönt när beloppet stämmer, rött med båda beloppen när det avviker. Ett år som bara står i den ena
översikten får ingen anmärkning. Raderna paras på namn med några fasta omskrivningar; ett nyckeltal som bytt namn på
annat sätt paras inte och kan inte kontrolleras, med fjolårets oparade rader i skälet. Kr mot tkr räknas om (#50),
procent och kvoter jämförs som de står. Saknas fjolåret, eller är det skannat utan text, faller bara jämförelsen med
fjolåret bort (#42)."""
import re

from conftest import text

from sifferkontroll import kontroller, rapport
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

AR = text("k2-testpaket", "arsredovisning_2026.txt")
FG = text("k2-testpaket", "fg_arsredovisning_2025.txt")
HUVUD_FG = next(r for r in FG.split("\n") if r.startswith("Belopp i tkr") and "2022" in r)
HUVUD_AR = next(r for r in AR.split("\n") if r.startswith("Belopp i tkr") and "2023" in r)
RES = "Resultat efter finansiella poster"


def _byt(t, gammal, ny, antal=1):
    assert gammal in t, gammal
    return t.replace(gammal, ny, antal)


def _namn(t, gammal, ny):
    """Byt radnamnet i flerårsöversikten och behåll kolumnernas lägen."""
    assert len(ny) <= len(gammal)
    return _byt(t, gammal, ny.ljust(len(gammal)))


def _dok(tmp_path, t, namn):
    p = tmp_path / namn
    p.write_text(t, encoding="utf-8")
    return konvertera(las(p))


def _kor(tmp_path, ar=AR, fg=FG, **mer):
    dok = _dok(tmp_path, ar, "ar.txt")
    fjol = _dok(tmp_path, fg, "fjol.txt") if fg is not None else None
    return dok, kontroller.kor(dok, fjolar=fjol, **mer)


def _flerar_s8(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["avsnittstyp"] == "flerarsoversikt"]


def _celler(res):
    """{(radnamn, kolumnens rubrik): belopp} för flerårsöversikten."""
    return {(c["text"], c["kolumn"]): c for c in res["belopp"] if c["avsnittstyp"] == "flerarsoversikt"}


def _cell(res, namn, kolumn):
    return next(c for c in res["belopp"] if c["avsnittstyp"] == "flerarsoversikt" and c["text"] == namn
                and c["kolumn"] == kolumn)


def _per_ar(res):
    """{(radnamn, år): status} för S8:s jämförelser i flerårsöversikten."""
    ut = {}
    for k in _flerar_s8(res):
        m = re.match(r"(.*): (\d{4}) mot samma år i fjolårets flerårsöversikt$", k["text"])
        assert m, k["text"]
        ut[(m.group(1), int(m.group(2)))] = k["status"]
    return ut


# --- grundfallet: äldre år gröna, ett fel rött med båda beloppen ---

def test_aldre_ar_jamfors_med_samma_ar_i_fjol(tmp_path):
    _, res = _kor(tmp_path)
    per_ar = _per_ar(res)
    # årets översikt 2026–2023, fjolårets 2025–2022: 2025, 2024 och 2023 jämförs, 2026 och 2022 inte
    assert {ar for _, ar in per_ar} == {2025, 2024, 2023}
    assert per_ar[("Nettoomsättning", 2024)] == per_ar[("Nettoomsättning", 2023)] == "stammer"
    assert per_ar[("Soliditet (%)", 2023)] == "stammer"
    # testpaketets kända fel: raden 2023 står 450 i år och 410 i fjol
    assert per_ar[(RES, 2023)] == "avviker"
    # beloppen i de äldre åren blir gröna av kontrollen (kolumn 2 = 2024, 3 = 2023)
    assert _cell(res, "Nettoomsättning", 2)["status"] == "stammer"
    assert _cell(res, "Nettoomsättning", 3)["status"] == "stammer"
    assert _cell(res, "Soliditet (%)", 3)["status"] == "stammer"
    assert _cell(res, RES, 3)["status"] == "avviker"


def test_avvikelsen_anger_bada_beloppen(tmp_path):
    _, res = _kor(tmp_path)
    k = next(k for k in _flerar_s8(res) if k["status"] == "avviker")
    assert (k["angivet"], k["beraknat"], k["differens"], k["kolumnnamn"]) == (450, 410, 40, "2023")
    assert k["fjolar"]["dokument"] == "fjolar" and k["fjolar"]["text"] == RES and k["fjolar"]["sida"]
    beskrivning = rapport._beskriv(k)
    assert "2023 mot samma år i fjolårets flerårsöversikt" in beskrivning
    assert "Står 450, i fjolårets årsredovisning 410, differens 40." in beskrivning  # issue #93
    assert f"I fjolårets årsredovisning, {RES}, sida {k['fjolar']['sida']}: 410." in beskrivning


def test_rapportens_kontrollkolumn_sager_samma_ar(tmp_path):
    _, res = _kor(tmp_path)
    k = next(k for k in _flerar_s8(res) if k["text"].startswith("Nettoomsättning: 2024"))
    assert rapport._vad(k, (k["tabell"], k["rad"], k["kolumn"])) == "mot samma år i fjolårets flerårsöversikt"


# --- år som bara finns i den ena översikten ---

def _utan_kolumn(t, huvud, ar):
    """Ta bort årets kolumn ur flerårsöversikten (sista kolumnen) genom att korta raderna."""
    sista = huvud.rindex(str(ar))
    rader = t.split("\n")
    i = rader.index(huvud)
    for j in range(i, i + 4):
        rader[j] = rader[j][:sista].rstrip()
    return "\n".join(rader)


def test_aldsta_aret_i_fjol_ger_ingen_anmarkning(tmp_path):
    _, res = _kor(tmp_path)
    assert not any("2022" in (k.get("text") or "") for k in res["kontroller"] if k["kontroll"] == "S8")


def test_ar_som_saknas_i_fjolarets_oversikt_ger_ingen_anmarkning(tmp_path):
    # fjolårets översikt har bara 2025–2023: årets 2023 kan inte jämföras och lämnas utan anmärkning
    fg = _utan_kolumn(FG, HUVUD_FG, 2022)
    fg = _utan_kolumn(fg, HUVUD_FG[:HUVUD_FG.rindex("2022")].rstrip(), 2023)
    _, res = _kor(tmp_path, fg=fg)
    assert {ar for _, ar in _per_ar(res)} == {2025, 2024}
    assert all(k["status"] != "avviker" for k in _flerar_s8(res))
    c = _cell(res, RES, 3)
    assert c["status"] == "ej_kontrollerad" and "fjolår" not in c["orsak"], c


# --- översikten delad i flera tabeller och kolumner utan år ---

def test_fjolarets_oversikt_delad_i_tva_tabeller(tmp_path):
    fg = _byt(FG, "Soliditet (%)", HUVUD_FG + "\nSoliditet (%)")
    fjol = _dok(tmp_path, fg, "fjol_delad.txt")
    assert len([t for a in fjol["avsnitt"] if a["typ"] == "flerarsoversikt" for t in a["tabeller"]]) == 2
    _, res = _kor(tmp_path, fg=fg)
    assert _per_ar(res) == _per_ar(_kor(tmp_path)[1])


def test_arets_oversikt_delad_i_tva_tabeller(tmp_path):
    ar = _byt(AR, "Soliditet (%)", HUVUD_AR + "\nSoliditet (%)")
    _, res = _kor(tmp_path, ar=ar)
    assert _per_ar(res) == _per_ar(_kor(tmp_path)[1])


def test_fjolarets_oversikt_utan_arsrubriker_lases_i_ordning(tmp_path):
    fg = _byt(FG, HUVUD_FG, "Belopp i tkr")
    _, res = _kor(tmp_path, fg=fg)
    assert _per_ar(res) == _per_ar(_kor(tmp_path)[1])
    k = next(k for k in _flerar_s8(res) if k["status"] == "stammer")
    assert "fjolårets flerårsöversikt anger inga år i kolumnrubrikerna" in k["anmarkning"]


def test_samma_ar_i_tva_kolumner_jamfors_inte(tmp_path):
    fg = _byt(FG, HUVUD_FG, HUVUD_FG.replace("2022", "2023"))
    _, res = _kor(tmp_path, fg=fg)
    assert 2023 not in {ar for _, ar in _per_ar(res)}
    assert {ar for _, ar in _per_ar(res)} == {2025, 2024}


# --- parning av rader mellan åren ---

def test_ordningen_mellan_raderna_spelar_ingen_roll(tmp_path):
    rader = FG.split("\n")
    i = next(n for n, r in enumerate(rader) if r.startswith("Nettoomsättning  "))
    rader[i], rader[i + 1] = rader[i + 1], rader[i]
    _, res = _kor(tmp_path, fg="\n".join(rader))
    assert _per_ar(res) == _per_ar(_kor(tmp_path)[1])


def test_fasta_omskrivningar_paras(tmp_path):
    for ny in ("Resultat efter finansnetto", "Res. efter fin. poster", "Resultat efter fin. poster"):
        _, res = _kor(tmp_path, fg=_namn(FG, RES + "  ", ny))
        assert _per_ar(res)[(RES, 2023)] == "avviker", ny
        assert _per_ar(res)[(RES, 2024)] == "stammer", ny


def test_annat_namn_paras_inte_och_skalet_namnger_fjolarets_rad(tmp_path):
    _, res = _kor(tmp_path, fg=_namn(FG, RES, "Resultat före skatt"))
    k = [k for k in _flerar_s8(res) if k["text"].startswith(RES)]
    assert k and all(x["status"] == "kan_ej_kontrolleras" for x in k)
    assert all("Resultat före skatt" in x["orsak"] for x in k), k[0]["orsak"]
    # raderna som paras jämförs som förut
    assert _per_ar(res)[("Nettoomsättning", 2023)] == "stammer"
    # beloppet 2023 är grått med skälet, inte rött
    assert _cell(res, RES, 3)["status"] == "ej_kontrollerad"


def test_tva_rader_som_kan_vara_samma_paras_inte(tmp_path):
    # Årets översikt har Balansomslutning, fjolårets både Summa tillgångar och Totala tillgångar: två kandidater
    # under andra namn, och ingen av dem paras.
    rad_ar = f"Balansomslutning{' ' * 54}5 000              4 800               4 600              4 400"
    rad_fg = f"Summa tillgångar{' ' * 54}4 800              4 600               4 400              4 200"
    rad_fg2 = f"Totala tillgångar{' ' * 53}4 800              4 600               4 400              4 200"
    ar = _byt(AR, "Soliditet (%)", rad_ar + "\nSoliditet (%)")
    fg = _byt(FG, "Soliditet (%)", rad_fg + "\n" + rad_fg2 + "\nSoliditet (%)")
    _, res = _kor(tmp_path, ar=ar, fg=fg)
    k = [k for k in _flerar_s8(res) if k["text"].startswith("Balansomslutning")]
    assert k and all(x["status"] == "kan_ej_kontrolleras" for x in k)
    assert all("Summa tillgångar, Totala tillgångar" in x["orsak"] for x in k), k[0]["orsak"]
    # med en enda kandidat under ett annat namn för samma uppgift paras raden
    fg1 = _byt(FG, "Soliditet (%)", rad_fg + "\nSoliditet (%)")
    _, res = _kor(tmp_path, ar=ar, fg=fg1)
    assert {x["status"] for x in _flerar_s8(res) if x["text"].startswith("Balansomslutning")} == {"stammer"}


# --- enheter ---

def _hogerstallt(rad, gammal, ny):
    """Byt beloppet gammal mot ny i raden och behåll var beloppet slutar."""
    i = rad.index(gammal)
    slut = i + len(gammal)
    start = slut - len(ny)
    assert rad[start:i].strip() == "", (rad, gammal)
    return rad[:start] + ny + rad[slut:]


def _flerar_i_kr(t, huvud, namn=("Nettoomsättning", RES)):
    """Flerårsöversiktens belopp i kr i stället för tkr; soliditeten står kvar."""
    rader = t.split("\n")
    i = rader.index(huvud)
    rader[i] = rader[i].replace("Belopp i tkr", "Belopp i kr  ")
    for j in range(i + 1, i + 4):
        if rader[j].startswith(namn):
            for tal in re.findall(r"\d{1,3}(?: \d{3})*(?![\d,])", rader[j][40:]):
                rader[j] = _hogerstallt(rader[j], tal, f"{int(tal.replace(' ', '')) * 1000:,}".replace(",", " "))
    return "\n".join(rader)


def test_fjolarets_oversikt_i_kr_raknas_om(tmp_path):
    _, res = _kor(tmp_path, fg=_flerar_i_kr(FG, HUVUD_FG))
    assert _per_ar(res) == _per_ar(_kor(tmp_path)[1])
    k = next(k for k in _flerar_s8(res) if k["text"].startswith("Nettoomsättning: 2024"))
    assert k["status"] == "stammer" and k["enhetsbyte"] == "tkr mot kr", k
    sol = next(k for k in _flerar_s8(res) if k["text"].startswith("Soliditet (%): 2024"))
    assert sol["status"] == "stammer" and not sol.get("enhetsbyte")
    fel = next(k for k in _flerar_s8(res) if k["status"] == "avviker")
    assert (fel["angivet"], fel["beraknat"]) == (450, 410)


def test_kvoter_utan_procenttecken_raknas_inte_om(tmp_path):
    # Kassalikviditet 125 i båda årens översikter, fjolåret i kr och året i tkr: samma tal, ingen omräkning.
    ny_ar = f"Kassalikviditet{' ' * 56}130                125                 118                 110"
    ny_fg = f"Kassalikviditet{' ' * 56}125                118                 110                 105"
    ar = _byt(AR, "Soliditet (%)", ny_ar + "\nSoliditet (%)")
    fg = _flerar_i_kr(_byt(FG, "Soliditet (%)", ny_fg + "\nSoliditet (%)"), HUVUD_FG)
    _, res = _kor(tmp_path, ar=ar, fg=fg)
    k = [x for x in _flerar_s8(res) if x["text"].startswith("Kassalikviditet")]
    assert {x["status"] for x in k} == {"stammer"} and not any(x.get("enhetsbyte") for x in k), k


# --- fjolåret saknas eller kan inte läsas (#42) ---

def test_utan_fjolar_far_aldre_ar_skalet(tmp_path):
    _, res = _kor(tmp_path, fg=None)
    assert not _flerar_s8(res)
    c = _cell(res, "Nettoomsättning", 3)
    assert c["status"] == "ej_kontrollerad" and "som inte angavs" in c["orsak"]
    assert _cell(res, "Nettoomsättning", 1)["status"] == "stammer"  # jämförelseåret mot räkningarna (S6)


def test_skannad_fjolar_far_aldre_ar_skalet(tmp_path):
    skal = "fjolårets årsredovisning är skannad och lästes inte av"
    _, res = _kor(tmp_path, fg=None, fjolar_skal=skal)
    c = _cell(res, "Nettoomsättning", 3)
    assert c["status"] == "ej_kontrollerad" and skal in c["orsak"]
    # årets kontroller körs ändå
    assert any(k["kontroll"] == "S6" and k["status"] == "stammer" for k in res["kontroller"])


def test_fjolar_utan_flerarsoversikt(tmp_path):
    start = FG.index("Flerårsöversikt\n")
    slut = FG.index("Förändringar i eget kapital\n")
    _, res = _kor(tmp_path, fg=FG[:start] + FG[slut:])
    k = _flerar_s8(res)
    assert len(k) == 1 and k[0]["status"] == "kan_ej_kontrolleras"
    assert "ingen flerårsöversikt hittades i fjolårets årsredovisning" in k[0]["orsak"]
    # de äldre åren (2024, 2023) blir gråa med skälet; jämförelseåret prövas mot räkningarna och är grönt
    for kol in (2, 3):
        c = _cell(res, "Nettoomsättning", kol)
        assert c["status"] == "ej_kontrollerad" and "ingen flerårsöversikt" in c["orsak"]
    assert _cell(res, "Nettoomsättning", 1)["status"] == "stammer"
