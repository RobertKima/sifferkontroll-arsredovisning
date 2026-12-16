"""Issue #12: en not som bara specificerar koncerninterna räntor kan inte stämmas av mot resultaträkningen. Den får
aldrig bli grön, och den avviker om den är större än raden. En not som också tar med övriga räntor är en
specifikation och ska stämma som förut. Återskapat på det fiktiva testbolaget HAN-REN, där Räntekostnader och
liknande resultatposter är -92 000 (-104 000). Inga verkliga årsredovisningar används."""
from conftest import text

from sifferkontroll import kontroller
from sifferkontroll.inlasning import las
from sifferkontroll.konvertering import konvertera

HAN = text("HAN-REN", "arsredovisning_2026.txt")
BREDD = 113  # högerkanten för årets kolumn i HAN-REN:s noter
RR_RAD = "Räntekostnader och liknande resultatposter"


def _rad(namn, i_ar, i_fjol):
    return namn + " " * (BREDD - len(namn) - len(i_ar)) + i_ar + " " * (24 - len(i_fjol)) + i_fjol


def _med_not(rader, rr_rad=RR_RAD):
    """HAN-REN där raden i resultaträkningen hänvisar till not 7, och not 7 har raderna [(namn, i år, i fjol)]."""
    t = HAN.splitlines()
    i = next(n for n, r in enumerate(t) if r.startswith(RR_RAD))
    kol = next(r for r in t if r.startswith("Inventarier, verktyg och installationer ") and r.rstrip()[-1] == "0")
    notkol = len(kol) - len(kol[kol.index("3 "):])  # kolumnen där notnumret står i räkningarna
    rad = t[i].replace(RR_RAD, rr_rad.ljust(len(RR_RAD)), 1) if rr_rad != RR_RAD else t[i]
    t[i] = rad[:notkol] + "7" + rad[notkol + 1:]
    rubrik = next(n for n, r in enumerate(t) if r.startswith("Not 4 "))
    arsrad = t[rubrik + 1]
    j = next(n for n, r in enumerate(t) if r.startswith("Bolaget har inga eventualförpliktelser"))
    t[j + 1:j + 1] = ["", f"Not 7 {rr_rad}", arsrad] + [_rad(*x) for x in rader]
    return "\n".join(t) + "\n"


def _kor(tmp_path, t):
    p = tmp_path / "ar.txt"
    p.write_text(t, encoding="utf-8")
    dok = konvertera(las(p))
    return kontroller.kor(dok)


def _s4_not7(res):
    return [k for k in res["kontroller"] if k["kontroll"] == "S4" and k["text"].startswith("Not 7")]


def _celler(res, radtext):
    """Beloppen på raden radtext i not 7 (den sista nottabellen)."""
    not7 = [c for c in res["belopp"] if c["avsnittstyp"] == "noter"]
    tabell = not7[-1]["tabell"]
    return [c for c in not7 if c["tabell"] == tabell and c["text"] == radtext]


def test_ren_koncernnot_mindre_an_raden_blir_inte_gron(tmp_path):
    res = _kor(tmp_path, _med_not([("Räntekostnader, koncernföretag", "40 000", "35 000"),
                                   ("Summa", "40 000", "35 000")]))
    assert _s4_not7(res) == [], _s4_not7(res)
    for radtext in ("Räntekostnader, koncernföretag", "Summa"):
        cs = _celler(res, radtext)
        assert len(cs) == 2 and all(c["status"] != "stammer" for c in cs), cs


def test_ren_koncernnot_lika_med_raden_blir_inte_gron(tmp_path):
    """Också när all ränta är koncernintern: noten säger bara koncerndelen, och den kan inte stämmas av."""
    res = _kor(tmp_path, _med_not([("Räntekostnader till koncernföretag", "92 000", "104 000"),
                                   ("Summa", "92 000", "104 000")]))
    assert _s4_not7(res) == [], _s4_not7(res)
    cs = _celler(res, "Räntekostnader till koncernföretag")
    assert len(cs) == 2 and all(c["status"] != "stammer" for c in cs), cs


def test_ren_koncernnot_storre_an_raden_avviker(tmp_path):
    res = _kor(tmp_path, _med_not([("Räntekostnader, koncernföretag", "120 000", "35 000")]))
    fel = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert len(fel) == 1, fel
    assert fel[0]["kontroll"] == "S13" and "större än hela posten" in fel[0]["orsak"]  # S4 före issue #92
    assert fel[0]["differens"] == 28_000


def test_not_med_koncern_och_ovriga_rantor_ar_en_specifikation(tmp_path):
    res = _kor(tmp_path, _med_not([("Räntekostnader, koncernföretag", "40 000", "35 000"),
                                   ("Övriga räntekostnader", "52 000", "69 000"),
                                   ("Summa", "92 000", "104 000")]))
    s4 = _s4_not7(res)
    assert len(s4) == 2 and all(k["status"] == "stammer" for k in s4), s4


def test_specifikation_med_fel_summa_avviker_fortfarande(tmp_path):
    res = _kor(tmp_path, _med_not([("Räntekostnader, koncernföretag", "40 000", "35 000"),
                                   ("Övriga räntekostnader", "62 000", "69 000"),
                                   ("Summa", "102 000", "104 000")]))
    assert [k["status"] for k in _s4_not7(res)].count("avviker") == 1, _s4_not7(res)


def test_post_som_sjalv_galler_koncernforetag_stammer_som_forut(tmp_path):
    """Heter posten i resultaträkningen själv koncernföretag är noten en specifikation av den."""
    post = "Räntekostnader till koncernföretag"
    res = _kor(tmp_path, _med_not([("Räntekostnader till koncernföretag", "92 000", "104 000"),
                                   ("Summa", "92 000", "104 000")], rr_rad=post))
    s4 = _s4_not7(res)
    assert len(s4) == 2 and all(k["status"] == "stammer" for k in s4), s4


# --- Issue #7: 0 i jämförelsekolumnen blir inte grönt av S8 när raden bara är en del av posten ---

HAN_FJOL = text("HAN-REN", "fg_arsredovisning_2025.txt")
KONCERNRAD = "Räntekostnader som avser skulder till koncernföretag"


def _kor_med_fjol(tmp_path, t, fjol=HAN_FJOL):
    p, f = tmp_path / "ar.txt", tmp_path / "fjol.txt"
    p.write_text(t, encoding="utf-8")
    f.write_text(fjol, encoding="utf-8")
    return kontroller.kor(konvertera(las(p)), fjolar=konvertera(las(f)))


def test_koncernrad_med_noll_i_fjol_blir_inte_gron_nar_noten_ar_ny(tmp_path):
    """Noten finns inte i fjolårets årsredovisning. Jämförelsebeloppet 0 är inte avstämt mot något."""
    res = _kor_med_fjol(tmp_path, _med_not([(KONCERNRAD, "40 000", "0")]))
    cs = _celler(res, KONCERNRAD)
    assert len(cs) == 2 and all(c["status"] == "ej_kontrollerad" for c in cs), cs
    assert not [k for k in res["kontroller"] if k["status"] == "avviker"]


def test_koncernrad_med_noll_i_fjol_blir_inte_gron_nar_raden_ar_ny(tmp_path):
    """Noten finns båda åren, men raden om koncernföretag är ny i år."""
    ar = _med_not([("Övriga räntekostnader", "52 000", "104 000"), (KONCERNRAD, "40 000", "0")])
    fjol = _fjol_med_not([("Övriga räntekostnader", "104 000", "98 000")])
    res = _kor_med_fjol(tmp_path, ar, fjol)
    cs = _celler(res, KONCERNRAD)
    assert len(cs) == 2 and all(c["status"] == "ej_kontrollerad" for c in cs), cs
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8" and KONCERNRAD in k["text"]]
    assert len(s8) == 1 and "del av posten" in s8[0]["orsak"], s8


def test_vanlig_notrad_med_noll_som_saknas_i_fjol_stammer_som_forut(tmp_path):
    """Nollregeln gäller fortfarande en rad som inte är en del av posten."""
    ar = _med_not([("Övriga räntekostnader", "52 000", "104 000"), ("Räntekostnader, leasing", "40 000", "0"),
                   ("Summa", "92 000", "104 000")])
    fjol = _fjol_med_not([("Övriga räntekostnader", "104 000", "98 000"), ("Summa", "104 000", "98 000")])
    res = _kor_med_fjol(tmp_path, ar, fjol)
    s8 = [k for k in res["kontroller"] if k["kontroll"] == "S8" and "leasing" in k["text"]]
    assert len(s8) == 1 and s8[0]["status"] == "stammer", s8


def _fjol_med_not(rader):
    """Fjolårets HAN-REN med en not 7 under samma rubrik som _med_not ger årets."""
    t = HAN_FJOL.splitlines()
    rubrik = next(n for n, r in enumerate(t) if r.startswith("Not 4 "))
    j = next(n for n, r in enumerate(t) if r.startswith("Bolaget har inga eventualförpliktelser"))
    t[j + 1:j + 1] = ["", f"Not 7 {RR_RAD}", t[rubrik + 1]] + [_rad(*x) for x in rader]
    return "\n".join(t) + "\n"
