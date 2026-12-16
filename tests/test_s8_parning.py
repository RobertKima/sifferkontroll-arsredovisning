"""S8: när blir ett jämförelsetal grönt utan att ha parats med fjolåret? (issue #3, Annas fynd 2026-12-08 kl. 15.44)

Regeln "raden finns inte i fjolårets årsredovisning; 0 stämmer med det" gav grönt också när fjolårets not hade en rad
med belopp som inte kunde paras, till exempel för att raden heter något annat i år. Då är 0 i årets jämförelsekolumn
just det belopp som borde ha jämförts, och grönt döljer att fjolåret sa något annat. Återskapat på det fiktiva
testbolaget HAN-REN; inga verkliga årsredovisningar används."""
from conftest import text

HAN = text("HAN-REN", "arsredovisning_2026.txt")
HAN_FJOL = text("HAN-REN", "fg_arsredovisning_2025.txt")
ETIKETT = "Skulder som förfaller senare än fem år efter balansdagen"


def _kor(tmp_path, ar, fjol):
    from sifferkontroll import kontroller
    from sifferkontroll.inlasning import las
    from sifferkontroll.konvertering import konvertera
    p, f = tmp_path / "ar.txt", tmp_path / "fjol.txt"
    p.write_text(ar, encoding="utf-8")
    f.write_text(fjol, encoding="utf-8")
    return kontroller.kor(konvertera(las(p)), fjolar=konvertera(las(f)))


def _byt(t, gammal, ny):
    assert gammal in t, gammal
    return t.replace(gammal, ny, 1)


def _rad(t, borjan):
    return next(r for r in t.splitlines() if r.startswith(borjan))


def _nytt_namn(t, namn, jamforelsetal=None):
    """Byt namnet på not 4:s förfallorad (samma bredd, så att kolumnerna står kvar) och eventuellt jämförelsetalet."""
    rad = _rad(t, ETIKETT)
    ny = namn.ljust(len(ETIKETT)) + rad[len(ETIKETT):]
    if jamforelsetal is not None:
        ny = ny[:-len("250 000")] + jamforelsetal.rjust(len("250 000"))
    return _byt(t, rad, ny)


def _belopp(res, borjan, kolumn):
    return [c for c in res["belopp"] if c["text"].startswith(borjan) and c["kolumn"] == kolumn]


def test_skuldnotens_jamforelsetal_ar_gront_for_att_det_ar_fjolarets_belopp(tmp_path):
    """Det Anna såg, på fiktiva siffror: jämförelsetalet 250 000 i skuldnoten blir grönt bara genom S8, och S8 har
    parat det med samma rad i fjolårets not 4, där årets kolumn säger 250 000."""
    res = _kor(tmp_path, HAN, HAN_FJOL)
    cell = _belopp(res, ETIKETT, 1)
    assert [c["status"] for c in cell] == ["stammer"]
    ks = [res["kontroller"][i] for i in cell[0]["kontroller"]]
    # S13 (issue #92) prövar också raden, men bara att delen inte är större än posten: den prickar inte av
    assert [(k["kontroll"], k["status"]) for k in ks if not k.get("ej_avprickad")] == [("S8", "stammer")]
    assert {k["kontroll"] for k in ks if k.get("ej_avprickad")} <= {"S13"}
    ks = [k for k in ks if k["kontroll"] == "S8"]
    assert ks[0]["fjolar"]["text"] == ETIKETT and ks[0]["beraknat"] == 250000
    # Årets belopp (0) prövas inte av S8 och är inte grönt.
    assert [c["status"] for c in _belopp(res, ETIKETT, 0)] == ["ej_kontrollerad"]


def test_noll_pa_rad_med_nytt_namn_ar_inte_gront_nar_fjolaret_har_en_oparad_rad(tmp_path):
    ar = _nytt_namn(HAN, "Amortering efter mer än fem år", jamforelsetal="0")
    res = _kor(tmp_path, ar, HAN_FJOL)
    cell = _belopp(res, "Amortering efter mer än fem år", 1)
    assert [c["status"] for c in cell] == ["ej_kontrollerad"], cell
    assert "250 000" in cell[0]["orsak"] and ETIKETT in cell[0]["orsak"], cell[0]["orsak"]
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["text"].startswith("Amortering")]
    assert [k["status"] for k in s8] == ["kan_ej_kontrolleras"]


def test_noll_pa_ny_rad_ar_gront_nar_fjolaret_inte_har_nagon_oparad_rad_med_belopp(tmp_path):
    """Regeln står kvar när den är säker: fjolårets oparade rad är 0, så det finns inget belopp som 0 kan dölja."""
    ar = _nytt_namn(HAN, "Amortering efter mer än fem år", jamforelsetal="0")
    fjol_rad = _rad(HAN_FJOL, ETIKETT)
    fjol = _byt(HAN_FJOL, fjol_rad, fjol_rad.replace("250 000", "      0", 1))
    res = _kor(tmp_path, ar, fjol)
    cell = _belopp(res, "Amortering efter mer än fem år", 1)
    assert [c["status"] for c in cell] == ["stammer"], cell


def test_noll_i_not_med_ny_rubrik_ar_inte_gront_nar_en_not_med_belopp_saknas_i_ar(tmp_path):
    ar = _nytt_namn(HAN, ETIKETT, jamforelsetal="0")
    fjol = _byt(HAN_FJOL, "Not 4 Övriga skulder till kreditinstitut", "Not 4 Långfristiga skulder")
    res = _kor(tmp_path, ar, fjol)
    cell = _belopp(res, ETIKETT, 1)
    assert [c["status"] for c in cell] == ["ej_kontrollerad"], cell
    assert "noten finns inte i fjolårets årsredovisning" in cell[0]["orsak"], cell[0]["orsak"]
