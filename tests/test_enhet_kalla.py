"""Varifrån tabellens enhet kommer (issue #25), och eget kapital-tabellen i kronor när räkningarna står i tusental
(issue #26). Återskapat på det fiktiva testbolaget HAN-REN; inga verkliga årsredovisningar används.

Konverteringen ger varje tabell `enhet_kalla`: `tabell`, `avsnitt`, `rader` eller `dokument`. S3 och S7 bestämmer en
tabells enhet på samma sätt (`gemensamt.Enhet`): enheten som står vid tabellen, annars den som delens text anger,
annars kr om årsredovisningen står i kr, annars den enda enhet där raderna stämmer med räkningarna."""
from test_disposition_enhet import HAN, I_KR, _avviker, _byt, _kor, _s7_mot_br, _till_tkr

EK_RUBRIK = "Förändringar i eget kapital\nBelopp i kr"
EK = r"Förändringar i eget kapital\n"
DISP = r"Resultatdisposition\n"


def _tabell(dok, typ):
    return next(a for a in dok["avsnitt"] if a["typ"] == typ)["tabeller"][0]


def _ek_utan_rubrik(t=HAN):
    """Eget kapital-tabellen utan "Belopp i kr" i huvudet; kolumnerna står kvar på sina platser."""
    return _byt(t, EK_RUBRIK, EK_RUBRIK.replace("Belopp i kr", " " * len("Belopp i kr")))


def _s3_ek(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S3" and k["avsnittstyp"] == "eget_kapital"
            and "Totalt = summan" not in k["text"]]


def _i_ek(t, ersattningar):
    """Byt belopp bara i eget kapital-tabellen."""
    i = t.index("Förändringar i eget kapital")
    j = t.index("Resultatdisposition", i)
    del_ = t[i:j]
    for gammal, ny in ersattningar:
        assert gammal in del_, gammal
        del_ = del_.replace(gammal, ny)
    return t[:i] + del_ + t[j:]


# --- #25: dokument/1 säger varifrån enheten kommer ---

def test_enhet_kalla_i_dokument_1(tmp_path):
    dok, _ = _kor(tmp_path, _till_tkr(_ek_utan_rubrik(), behall=(DISP, EK)))
    assert dok["enhet"] == "tkr"
    assert (_tabell(dok, "flerarsoversikt")["enhet"], _tabell(dok, "flerarsoversikt")["enhet_kalla"]) == ("tkr", "tabell")
    assert (_tabell(dok, "resultatrakning")["enhet"], _tabell(dok, "resultatrakning")["enhet_kalla"]) == ("tkr", "tabell")
    # Ingen enhet vid tabellen: dokumentets enhet, och det syns att den är ärvd.
    assert (_tabell(dok, "eget_kapital")["enhet"], _tabell(dok, "eget_kapital")["enhet_kalla"]) == ("tkr", "dokument")
    assert (_tabell(dok, "resultatdisposition")["enhet"],
            _tabell(dok, "resultatdisposition")["enhet_kalla"]) == ("tkr", "dokument")
    assert all(t.get("enhet_kalla") in ("tabell", "avsnitt", "rader", "dokument")
               for a in dok["avsnitt"] for t in a["tabeller"])


def test_enhet_kalla_rader(kor):
    from test_kolumnrubriker import _flerar_med_enheter, _tabeller
    dok, _ = kor(_flerar_med_enheter(["tkr", "tkr", "%"], huvud=""), namn="b.txt")
    (t,) = _tabeller(dok, "flerarsoversikt")
    assert (t["enhet"], t["enhet_kalla"]) == ("tkr", "rader")


def test_s7_enhet_vid_tabellen_galler_aven_nar_den_ar_dokumentets(tmp_path):
    """Dispositionen har "Belopp i tkr" vid tabellen men beloppen står i kr. Förut räknades en enhet lika med
    dokumentets som ärvd, och S7 härledde kr ur beloppen; nu är den angiven och raderna avviker."""
    t = _byt(_till_tkr(HAN), I_KR, "Styrelsen föreslår att till förfogande stående vinstmedel:\nBelopp i tkr")
    dok, res = _kor(tmp_path, t)
    assert _tabell(dok, "resultatdisposition")["enhet_kalla"] == "tabell"
    s7 = _s7_mot_br(res)
    assert {k["status"] for k in s7.values()} == {"avviker"} and len(s7) == 2, s7


# --- #26: eget kapital-tabellen i kronor, räkningarna i tusental ---
#
# 12 jämförelser med räkningarna: utgång och ingång i fyra kolumner mot balansräkningen (8), raden Årets resultat i
# kolumnerna Årets resultat och Totalt mot resultaträkningen (2), och utgång och ingång i kolumnen Årets resultat mot
# resultaträkningen (2, issue #63).

def test_ek_i_kr_utan_enhet_och_rakningarna_i_tkr_ger_inga_avvikelser(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(_ek_utan_rubrik(), behall=(DISP, EK)))
    assert _avviker(res) == []
    s3 = _s3_ek(res)
    assert len(s3) == 12 and {k["status"] for k in s3} == {"stammer"}, s3
    utg = next(k for k in s3 if k["text"] == "Belopp vid årets utgång" and k["angivet"] == 5_265_474)
    assert (utg["beraknat"], utg["enhetsbyte"]) == (5_265_000, "kr mot tkr")
    assert "5 265 tkr = 5 265 000 kr" in utg["anmarkning"] and "anger ingen enhet" in utg["anmarkning"], utg
    ek = [c for c in res["belopp"] if c["avsnittstyp"] == "eget_kapital"]
    # avprickade: prövade, eller termer i tabellens summor (bara i summa, issue #43)
    assert ek and all(c["status"] in ("stammer", "bara_i_summa") for c in ek), [c for c in ek if c["status"] not in ("stammer", "bara_i_summa")]


def test_ek_i_kr_med_rubrik_och_rakningarna_i_tkr(tmp_path):
    # _till_tkr byter varje "Belopp i kr" mot tkr; eget kapital-tabellens rubrik ska stå kvar i kr.
    t = _byt(_till_tkr(HAN, behall=(DISP, EK)), "Förändringar i eget kapital\nBelopp i tkr", EK_RUBRIK + " ")
    dok, res = _kor(tmp_path, t)
    assert (_tabell(dok, "eget_kapital")["enhet"], _tabell(dok, "eget_kapital")["enhet_kalla"]) == ("kr", "tabell")
    assert _avviker(res) == []
    s3 = _s3_ek(res)
    assert len(s3) == 12 and {k["status"] for k in s3} == {"stammer"}, s3
    assert all("tabellens rubrik anger kr" in k["anmarkning"] for k in s3 if k.get("enhetsbyte")), s3


def test_ek_i_kr_med_verkligt_fel_larmar(tmp_path):
    # Balanserat resultat 100 000 kr för högt vid både ingång och utgång, med Totalt följt: tabellens egna summor
    # stämmer, och bara jämförelsen med balansräkningen kan hitta felet.
    t = _i_ek(_ek_utan_rubrik(), [("5 197 104", "5 297 104"), ("5 765 474", "5 865 474"),
                                  ("5 265 474", "5 365 474"), ("5 886 248", "5 986 248")])
    _, res = _kor(tmp_path, _till_tkr(t, behall=(DISP, EK)))
    assert sorted(_avviker(res)) == [("S3", "Belopp vid årets ingång", 5_297_104, 5_197_000),
                                     ("S3", "Belopp vid årets ingång", 5_865_474, 5_765_000),
                                     ("S3", "Belopp vid årets utgång", 5_365_474, 5_265_000),
                                     ("S3", "Belopp vid årets utgång", 5_986_248, 5_886_000)]


def test_ek_enheten_gar_inte_att_faststalla_kan_inte_kontrolleras(tmp_path):
    # Raderna som jämförs med räkningarna stämmer inte i någon enhet.
    t = _i_ek(_ek_utan_rubrik(), [("100 000", "300 000"), ("5 197 104", "5 397 104"), ("5 265 474", "5 765 474"),
                                  ("468 370", "668 370"), ("520 774", "720 774"), ("5 765 474", "6 165 474"),
                                  ("5 886 248", "6 686 248")])
    _, res = _kor(tmp_path, _till_tkr(t, behall=(DISP, EK)))
    s3 = _s3_ek(res)
    assert len(s3) == 12 and {k["status"] for k in s3} == {"kan_ej_kontrolleras"}, s3
    assert all("enheten i eget kapital-tabellen går inte att fastställa" in k["orsak"] for k in s3), s3
    assert not [k for k in _avviker(res) if k[0] == "S3" and "Totalt = summan" not in k[1]]


def test_ek_i_tkr_utan_enhet_i_dokument_i_tkr_stammer_som_forut(tmp_path):
    _, res = _kor(tmp_path, _till_tkr(_ek_utan_rubrik()))
    assert _avviker(res) == []
    s3 = _s3_ek(res)
    assert len(s3) == 12 and {k["status"] for k in s3} == {"stammer"}, s3
    assert not any(k.get("enhetsbyte") for k in s3)
