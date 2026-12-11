"""S8: ett jämförelsetal som inte står i fjolårets årsredovisning avviker (issue #84).

Pilotens önskan: en rad som "Omklassificeringar" med ett jämförelsetal som inte fanns i fjolårets not ska bli röd, inte
grå. Risken är falska röda när paringen missar, så S8 avviker bara när noten säkert är samma not och allt annat i den
gick att para. Återskapat på det fiktiva testbolaget HAN-REN med påhittade belopp; inga verkliga årsredovisningar."""
import pytest

from conftest import text
from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
HAN_FJOL = text("HAN-REN", "fg_arsredovisning_2025.txt")
MALL = "Inköp                                                                                                    240 000                  210 000"
FJOL_MALL = "Inköp                                                                                                    210 000                  165 000"


def _rad(mall, namn, ar, fg):
    """En beloppsrad med samma kolumnlägen som mallen: jämförelsetalet högerställt vid radens slut och årets belopp
    högerställt 25 tecken före (där mallens belopp slutar)."""
    vanster = namn.ljust(len(mall) - 25 - len(ar)) + ar
    return vanster + fg.rjust(len(mall) - len(vanster))


def _byt(t, gammal, ny):
    assert gammal in t, gammal
    return t.replace(gammal, ny, 1)


def _infoga_efter(t, mall, rad):
    assert mall in t, mall
    return t.replace(mall, mall + "\n" + rad, 1)


def _kor(tmp_path, ar, fjol, fjolar_dok=None):
    p, f = tmp_path / "ar.txt", tmp_path / "fjol.txt"
    p.write_text(ar, encoding="utf-8")
    f.write_text(fjol, encoding="utf-8")
    fjolar = konvertera(las(f))
    if fjolar_dok:
        fjolar_dok(fjolar)
    return kontroller.kor(konvertera(las(p)), fjolar=fjolar)


def _s8(res, borjan):
    return [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["text"].startswith(borjan)]


def _belopp(res, borjan, kolumn=1):
    return [c for c in res["belopp"] if c["text"].startswith(borjan) and c["kolumn"] == kolumn]


def test_raden_ar_byggd_med_mallens_kolumnlagen():
    assert _rad(MALL, "Inköp", "240 000", "210 000") == MALL


# ---------- punkt 1: raden saknas i fjolårets not ----------

def _ny_rad(namn="Omklassificeringar", fg="50 000"):
    return _infoga_efter(HAN, MALL, _rad(MALL, namn, "0", fg))


def test_ny_rad_med_jamforelsetal_avviker(tmp_path):
    res = _kor(tmp_path, _ny_rad(), HAN_FJOL)
    s8 = _s8(res, "Omklassificeringar")
    assert [k["status"] for k in s8] == ["avviker"], s8
    assert s8[0]["angivet"] == 50000 and s8[0].get("beraknat") is None
    assert "raden finns inte i fjolårets not" in s8[0]["orsak"] and "50 000" in s8[0]["orsak"]
    assert [c["status"] for c in _belopp(res, "Omklassificeringar")] == ["avviker"]
    # de andra raderna i noten paras och stämmer som förut
    assert [k["status"] for k in _s8(res, "Ingående anskaffningsvärden")] == ["stammer"]


def test_ny_rad_med_noll_stammer_som_forut(tmp_path):
    res = _kor(tmp_path, _ny_rad(fg="0"), HAN_FJOL)
    assert [k["status"] for k in _s8(res, "Omklassificeringar")] == ["stammer"]


def test_ny_rad_kan_ej_kontrolleras_nar_en_annan_rad_i_noten_inte_heller_paras(tmp_path):
    """Två nya rader i samma not: paringen kan ha missat, så ingen av dem blir röd."""
    ar = _infoga_efter(_ny_rad(), MALL, _rad(MALL, "Avyttringar", "0", "-30 000"))
    res = _kor(tmp_path, ar, HAN_FJOL)
    for namn in ("Omklassificeringar", "Avyttringar"):
        assert [k["status"] for k in _s8(res, namn)] == ["kan_ej_kontrolleras"], namn


def test_ny_rad_kan_ej_kontrolleras_nar_fjolaret_har_en_oparad_rad_med_annat_belopp(tmp_path):
    """Fjolårets not har en rad som inte parades och har ett annat belopp: kanske samma rad med nytt namn."""
    fjol = _infoga_efter(HAN_FJOL, FJOL_MALL, _rad(FJOL_MALL, "Omföringar", "70 000", "0"))
    res = _kor(tmp_path, _ny_rad(), fjol)
    assert [k["status"] for k in _s8(res, "Omklassificeringar")] == ["kan_ej_kontrolleras"]


def test_varav_rad_avviker_inte(tmp_path):
    """En rad som bara är en del av posten ("varav") blir inte röd av att den saknas i fjol."""
    res = _kor(tmp_path, _ny_rad(namn="varav från koncernföretag"), HAN_FJOL)
    assert [k["status"] for k in _s8(res, "varav från koncernföretag")] == ["kan_ej_kontrolleras"]


# ---------- punkt 2: namnbytesskyddet ----------

def test_namnbyte_med_samma_belopp_stammer(tmp_path):
    fjol = _infoga_efter(HAN_FJOL, FJOL_MALL, _rad(FJOL_MALL, "Omföringar", "50 000", "0"))
    res = _kor(tmp_path, _ny_rad(), fjol)
    s8 = _s8(res, "Omklassificeringar")
    assert [k["status"] for k in s8] == ["stammer"], s8
    assert s8[0]["fjolar"]["text"] == "Omföringar" and s8[0]["beraknat"] == 50000
    assert "raden heter 'Omföringar' i fjolårets not" in s8[0]["anmarkning"]
    # fjolårets rad redovisas inte längre som saknad i år
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["text"].startswith("Omföringar")]


def test_namnbyte_paras_inte_nar_tva_av_fjolarets_rader_har_beloppet(tmp_path):
    fjol = _infoga_efter(HAN_FJOL, FJOL_MALL, _rad(FJOL_MALL, "Omföringar", "50 000", "0"))
    fjol = _infoga_efter(fjol, FJOL_MALL, _rad(FJOL_MALL, "Fusion", "50 000", "0"))
    res = _kor(tmp_path, _ny_rad(), fjol)
    assert [k["status"] for k in _s8(res, "Omklassificeringar")] == ["kan_ej_kontrolleras"]


def test_namnbyte_paras_inte_nar_tva_av_arets_rader_har_beloppet(tmp_path):
    fjol = _infoga_efter(HAN_FJOL, FJOL_MALL, _rad(FJOL_MALL, "Omföringar", "50 000", "0"))
    ar = _infoga_efter(_ny_rad(), MALL, _rad(MALL, "Avyttringar", "0", "50 000"))
    res = _kor(tmp_path, ar, fjol)
    for namn in ("Omklassificeringar", "Avyttringar"):
        assert [k["status"] for k in _s8(res, namn)] == ["kan_ej_kontrolleras"], namn


# ---------- punkt 3: hela noten saknas i fjolårets årsredovisning ----------

NY_NOT = ("\nNot 7 Byggnader och mark\n"
          "                                                                                                             2026                     2025\n"
          + _rad(MALL, "Ingående anskaffningsvärden", "8 000 000", "7 400 000") + "\n"
          + _rad(MALL, "Inköp", "500 000", "600 000") + "\n"
          + _rad(MALL, "Utgående anskaffningsvärden", "8 500 000", "8 000 000") + "\n")
NOT6 = "Not 6 Eventualförpliktelser\nBolaget har inga eventualförpliktelser.\n"


def _med_ny_not(t=HAN):
    return _byt(t, NOT6, NOT6 + NY_NOT)


def test_ny_not_med_jamforelsetal_avviker(tmp_path):
    res = _kor(tmp_path, _med_ny_not(), HAN_FJOL)
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k.get("sida") and "fjolårets not" in k["text"]
          and k["status"] == "avviker"]
    assert {k["angivet"] for k in s8} == {7400000, 600000, 8000000}, s8
    assert all("noten (Not 7 Byggnader och mark) finns inte i fjolårets årsredovisning" in k["orsak"] for k in s8)
    for namn in ("Ingående anskaffningsvärden", "Utgående anskaffningsvärden"):
        tabeller = {k["tabell"] for k in s8}
        assert [c["status"] for c in _belopp(res, namn) if c["tabell"] in tabeller] == ["avviker"], namn


def test_ny_not_med_noll_stammer_som_forut(tmp_path):
    ny = NY_NOT.replace("7 400 000", "        0").replace("  600 000", "        0").replace("8 000 000\n", "        0\n")
    res = _kor(tmp_path, _byt(HAN, NOT6, NOT6 + ny), HAN_FJOL)
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8" and "fjolårets not" in k["text"]
          and k["status"] != "stammer" and "Byggnader" in str(k.get("orsak"))]
    assert s8 == []


@pytest.mark.parametrize("gammal, ny, skal", [
    # not 5 i fjol saknas i numreringen (1-4, 6-7): en notrubrik kan ha lästs fel, till exempel hopklistrad
    ("Not 6 Eventualförpliktelser", "Not 7 Eventualförpliktelser", "lucka"),
    # rubriken till not 5 lästes inte som notrubrik: dess tabell hör inte till någon not
    ("Not 5 Ställda säkerheter", "Ställda säkerheter", "inte hör till någon not"),
])
def test_ny_not_kan_ej_kontrolleras_nar_fjolarets_noter_inte_paras_sakert(tmp_path, gammal, ny, skal):
    from sifferkontroll.kontroller.jamforelse import _noterna_sakra
    skalen = []
    res = _kor(tmp_path, _med_ny_not(), _byt(HAN_FJOL, gammal, ny),
               fjolar_dok=lambda d: skalen.append(_noterna_sakra(d, set())))
    assert skal in skalen[0]
    nya = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["text"].startswith("Not 7 Byggnader och mark")]
    assert [k["status"] for k in nya] == ["kan_ej_kontrolleras"], nya
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["status"] == "avviker"
                and "Byggnader" in str(k.get("orsak"))]


def test_ny_not_kan_ej_kontrolleras_nar_en_not_med_belopp_saknas_i_ar(tmp_path):
    """Fjolårets not 5 har belopp och finns inte i år: den nya noten kan vara samma not med ny rubrik."""
    fjol = _byt(HAN_FJOL, "Not 5 Ställda säkerheter", "Not 5 Säkerheter för skulder")
    res = _kor(tmp_path, _med_ny_not(), fjol)
    ny = [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["text"].startswith("Not 7 Byggnader och mark")]
    assert [k["status"] for k in ny] == ["kan_ej_kontrolleras"]


def _skannad_sida(fjolar):
    fjolar["skannade_sidor"] = [7]  # en sida i fjolårets fil är skannad och har inte lästs av


def _avlast(fjolar):
    fjolar["avlasning"] = {"sidor": [6], "belopp": 4, "lika": 4, "osakra": 0}


def test_ny_not_och_ny_rad_avviker_inte_nar_fjolaret_har_en_olast_skannad_sida(tmp_path):
    ar = _infoga_efter(_med_ny_not(), MALL, _rad(MALL, "Omklassificeringar", "0", "50 000"))
    res = _kor(tmp_path, ar, HAN_FJOL, fjolar_dok=_skannad_sida)
    assert [k["status"] for k in _s8(res, "Not 7 Byggnader och mark")] == ["kan_ej_kontrolleras"]
    assert [k["status"] for k in _s8(res, "Omklassificeringar")] == ["kan_ej_kontrolleras"]
    assert not [k for k in res["kontroller"] if k["kontroll"] == "S8" and k["status"] == "avviker"
                and k.get("orsak") and "inte i fjolårets" in k["orsak"]]


def test_ny_not_avviker_inte_nar_fjolaret_ar_avlast_och_inte_last_som_text(tmp_path):
    res = _kor(tmp_path, _med_ny_not(), HAN_FJOL, fjolar_dok=_avlast)
    assert [k["status"] for k in _s8(res, "Not 7 Byggnader och mark")] == ["kan_ej_kontrolleras"]


def test_fjolaret_skannat_och_inte_last_ger_ingen_avvikelse(tmp_path):
    """Fjolårets fil kunde inte läsas alls (skannad, inte avläst): S8 körs inte, och den nya noten blir inte röd."""
    p = tmp_path / "ar.txt"
    p.write_text(_infoga_efter(_med_ny_not(), MALL, _rad(MALL, "Omklassificeringar", "0", "50 000")),
                 encoding="utf-8")
    res = kontroller.kor(konvertera(las(p)), fjolar_skal="fjolårets fil är skannad och har inte lästs av")
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8"]
    assert [k["status"] for k in s8] == ["kan_ej_kontrolleras"]
    assert not [c for c in res["belopp"] if c["status"] == "avviker" and c["kolumn"] == 1
                and any(res["kontroller"][i]["kontroll"] == "S8" for i in c["kontroller"])]


# ---------- punkt 4: S11 berörs inte ----------

def test_s11_ar_oforandrad(tmp_path):
    """S11 ger samma resultat när S8 körs som när bara S11 körs, för en fil med en ny rad och en ny not, och dess
    notparning (jamforelse._noter) är densamma som förut."""
    from sifferkontroll.kontroller import jamforelse
    ar = _infoga_efter(_med_ny_not(), MALL, _rad(MALL, "Omklassificeringar", "0", "50 000"))
    p, f = tmp_path / "a.txt", tmp_path / "f.txt"
    p.write_text(ar, encoding="utf-8")
    f.write_text(HAN_FJOL, encoding="utf-8")
    dok, fjol = konvertera(las(p)), konvertera(las(f))
    bara = kontroller.kor(dok, valda={"S11"}, fjolar=fjol)["kontroller"]
    alla = [k for k in kontroller.kor(dok, fjolar=fjol)["kontroller"] if k["kontroll"] == "S11"]
    assert bara and [(k["text"], k["status"]) for k in alla] == [(k["text"], k["status"]) for k in bara]
    assert jamforelse._noter(fjol).keys() == jamforelse._noter(fjol, set()).keys()
