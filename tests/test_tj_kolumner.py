"""Issue #86: e-signerade filer (samma filtyp som i #77) där varje textrad är en enda TJ.

Varje textrad ritas som "q s 0 0 s 0 0 cm BT 0 Tr /F1 327.68 Tf 1 0 0 -1 x y Tm [...] TJ ET Q" i ett formulärobjekt
som speglar y och skalar 0,75. TJ-matrisen har en sträng per tecken (Type0, Identity-H, två byte per tecken) med små
förskjutningar emellan, och cellerna i en tabellrad skiljs åt av stora negativa förskjutningar; en tom cell har ett
ensamt blanktecken. pypdf:s layoutläge mätte luckorna i mellanslag, så i Förändringar i eget kapital hamnade beloppen
på rader med tomma celler i fel kolumn och märktes osäkra.

De verkliga filerna finns inte i repot. Allt här är påhittat: det fiktiva testbolaget HAN-REN med eget kapital-
tabellen från issue #80 (fem kolumner, delrader med tomma celler), satt som pdf och omskriven med
pdfbygge.esignerad_tj efter uppbyggnaden som är uppmätt på de verkliga filerna.
"""
import pytest
from conftest import text
from test_eget_kapital_kolumner import (
    FEM,
    RADER,
    VANTAT,
    _arsredovisning,
    _avvikelser,
    _kolumner_och_belopp,
    _kor,
    _pilotpdf,
    _vagratt,
)

from sifferkontroll.inlasning import pdftext
from sifferkontroll.konvertering.avsnitt import avsnittstyp

pytest.importorskip("reportlab")
from pdfbygge import (  # noqa: E402
    bygg_pdf,
    esignerad,
    esignerad_tj,
    teckenvis,
    wkhtmltopdf_lik,
)

HAN = text("HAN-REN", "arsredovisning_2026.txt")


def _tjpdf(tmp_path, t=None):
    rak = bygg_pdf(_arsredovisning() if t is None else t, tmp_path / "rak.pdf", rubrikstorlek=11.52, hogerkant=540)
    return esignerad_tj(rak, tmp_path / "tj.pdf")


def _utan_tj(monkeypatch):
    """Utan uppdelningen av TJ. Uppdelningen av textsträngar (issue #97) delar också en TJ vid stora luckor, så den
    stängs av med."""
    monkeypatch.setattr(pdftext, "_dela_tj", lambda sida, ops=None: False)
    monkeypatch.setattr(pdftext, "_dela_strangrader", lambda sida, ops=None: (False, False))


def _ek_sida(reader):
    return next(s for s in reader.pages if "Förändringar i eget kapital" in pdftext.layouttext(s))


def test_testfilen_har_uppbyggnaden_i_issuen(tmp_path, monkeypatch):
    """Efter de tidigare lagningarna (utan uppdelningen av TJ) ska sidan se ut som i issuen, annars prövar testerna
    inget: varje textrad ett eget textobjekt med 0 Tr, Tf i punkter och Tm "1 0 0 -1 x y", en enda TJ, en sträng per
    tecken på två byte, små förskjutningar mellan tecknen och stora mellan cellerna, ensamma blanktecken."""
    _utan_tj(monkeypatch)
    reader = pdftext.oppna(_tjpdf(tmp_path))
    assert "skalad CTM" in pdftext.beskrivning(reader)
    ops = pdftext._operationer(_ek_sida(reader))
    bt = [i for i, (_, op) in enumerate(ops) if op == b"BT"]
    assert len(bt) > 10
    stora, sma, ensamma = [], [], 0
    for i in bt:
        j = next(k for k in range(i, len(ops)) if ops[k][1] == b"ET")
        inne = [op for _, op in ops[i + 1:j]]
        assert inne == [b"Tr", b"Tf", b"Tm", b"TJ"], inne
        tm = [float(v) for v in ops[i + 3][0]]
        assert tm[:4] == [1, 0, 0, -1]
        assert 6 <= float(ops[i + 2][0][1]) <= 12  # punkter (11 i de verkliga filerna)
        matris = ops[i + 4][0][0]
        strangar = [pdftext._strangens_byte(v) for v in matris if not isinstance(v, (int, float))]
        assert all(len(s) == 2 for s in strangar)  # ett tecken per sträng, två byte
        tal = [float(v) for v in matris if isinstance(v, (int, float))]
        stora += [v for v in tal if -v >= pdftext.STOR_FORSKJUTNING]
        sma += [v for v in tal if abs(v) < pdftext.STOR_FORSKJUTNING]
        ensamma += sum(1 for a, b, c in zip(matris, matris[1:], matris[2:])
                       if isinstance(a, (int, float)) and isinstance(c, (int, float)) and -a >= 1000 and -c >= 1000)
    assert sma and all(-17 <= v <= 13 for v in sma)
    assert stora and max(-v for v in stora) > 7000
    assert ensamma  # tomma celler: ett ensamt blanktecken mellan två stora förskjutningar
    assert pdftext._teckenbredder(_ek_sida(reader)["/Resources"]["/Font"][ops[bt[0] + 2][0][0]])[1] == 2


def test_utan_uppdelningen_hamnar_beloppen_i_fel_kolumn(tmp_path, monkeypatch):
    """Testfilen återskapar felet i issuen: utan uppdelningen hamnar beloppen på raderna med tomma celler i fel
    kolumn och märks osäkra ("kunde inte tolkas säkert")."""
    _utan_tj(monkeypatch)
    _, dok, _ = _kor(_tjpdf(tmp_path))
    assert _kolumner_och_belopp(dok) != (FEM, VANTAT)
    osakra = [v["text"] for v in dok["varningar"] if "kunde inte tolkas säkert" in v["text"]]
    assert any("Balanseras i ny räkning" in v for v in osakra), dok["varningar"]
    assert any("'Årets resultat'" in v for v in osakra), dok["varningar"]


def test_med_uppdelningen_hamnar_varje_belopp_i_sin_kolumn(tmp_path):
    inlast, dok, res = _kor(_tjpdf(tmp_path))
    assert any("samma TJ" in r for r in inlast.lagningar), inlast.lagningar
    assert _kolumner_och_belopp(dok) == (FEM, VANTAT)
    assert dok["varningar"] == []
    assert _avvikelser(res) == []
    assert _vagratt(res) == {r.strip(): "stammer" for r, belopp in RADER if belopp}


def test_planterad_fel_radsumma_avviker(tmp_path):
    rader = [(e, ["", "", "468 370", "-468 370", "10"]) if "Balanseras" in e else (e, b) for e, b in RADER]
    _, dok, res = _kor(_tjpdf(tmp_path, _arsredovisning(rader)))
    assert dok["varningar"] == []
    assert _vagratt(res)["Balanseras i ny räkning"] == "avviker"


def test_varje_del_borjar_dar_faltet_stod(tmp_path, monkeypatch):
    """Geometrin är oförändrad: varje fält på eget kapital-sidan börjar efter uppdelningen där ReportLab satte det
    (inom 0,05 punkter), räknat som pypdf:s layoutläge räknar tecknens lägen. Utan uppdelningen räknar layoutläget
    fram andra lägen för fälten efter en stor förskjutning."""
    import pypdf
    from pypdf._text_extraction._layout_mode._fixed_width_page import (
        recurse_to_target_op,
    )
    from pypdf._text_extraction._layout_mode._text_state_manager import TextStateManager
    from pypdf.generic import ContentStream

    def lagen(reader):
        sida = _ek_sida(reader)
        # som layoutläget läser sidan: strängarna som byte
        ops = iter(ContentStream(sida["/Contents"].get_object(), sida.pdf, "bytes").operations + [([], b"Q")])
        _, tj = recurse_to_target_op(ops, TextStateManager(), b"Q", sida._layout_mode_fonts(), True)
        return [(t.tx, t.ty) for t in tj if t.text.strip()]

    p = _tjpdf(tmp_path)
    falt = []
    for sida in pypdf.PdfReader(str(tmp_path / "rak.pdf")).pages:
        ops = ContentStream(sida.get_contents(), None).operations
        if any(op == b"Tj" and "Förändringar i eget kapital" in str(o[0]) for o, op in ops):
            falt = [(float(o[4]), float(o[5])) for o, op in ops if op == b"Tm"]
    assert len(falt) > 30

    def saknas(lagen_):
        return [f for f in falt if not any(abs(f[0] - x) < 0.05 and abs(f[1] - y) < 0.05 for x, y in lagen_)]

    assert saknas(lagen(pdftext.oppna(p))) == []
    _utan_tj(monkeypatch)
    assert saknas(lagen(pdftext.oppna(p)))


# --- Spärrar: andra filtyper ska ge exakt samma text som förut ---


def _texter(sokvag):
    reader = pdftext.oppna(sokvag)
    return ([pdftext.layouttext(s) for s in reader.pages], [pdftext.vanlig_text(s) for s in reader.pages],
            pdftext.beskrivning(reader))


def _filtyper(tmp_path):
    for namn in ("lla", "llb"):
        (tmp_path / namn).mkdir()
    rak = bygg_pdf(HAN, tmp_path / "han.pdf")
    return {
        "reportlab": rak,
        "wkhtmltopdf_teckenvis": teckenvis(rak, tmp_path / "wk.pdf", fetstil=lambda t: bool(avsnittstyp(t))),
        "wkhtmltopdf_dubbel": wkhtmltopdf_lik(bygg_pdf(HAN, tmp_path / "rak11.pdf", storlek=11, rubrikstorlek=12),
                                              tmp_path / "wk2.pdf"),
        "llpdflib_formular": _pilotpdf(_arsredovisning(), tmp_path / "lla", flytt=None),
        "llpdflib_ett_textobjekt": _pilotpdf(_arsredovisning(), tmp_path / "llb", flytt="Td"),
        "esignerad_tj_per_textbit": esignerad(rak, tmp_path / "esign.pdf"),
    }


@pytest.mark.parametrize("filtyp", ["reportlab", "wkhtmltopdf_teckenvis", "wkhtmltopdf_dubbel", "llpdflib_formular",
                                    "llpdflib_ett_textobjekt", "esignerad_tj_per_textbit"])
def test_andra_filtyper_ger_samma_text_med_och_utan_uppdelningen(filtyp, tmp_path, monkeypatch):
    p = _filtyper(tmp_path)[filtyp]
    med = _texter(p)
    assert "samma TJ" not in (med[2] or "")
    _utan_tj(monkeypatch)
    assert _texter(p) == med


def _sida_utan_uppdelning(tmp_path, monkeypatch):
    """E-signeringssidan efter de tidigare lagningarna, före uppdelningen av TJ."""
    with monkeypatch.context() as m:
        _utan_tj(m)
        reader = pdftext.oppna(_tjpdf(tmp_path))
    return _ek_sida(reader)


def test_textobjekt_med_flera_textvisningar_delas_inte(tmp_path, monkeypatch):
    """Ett textobjekt med en Tj efter TJ:n (texten fortsätter där TJ:n slutade) rörs inte."""
    from pypdf.generic import TextStringObject

    sida = _sida_utan_uppdelning(tmp_path, monkeypatch)
    ops = list(pdftext._operationer(sida))
    ny = []
    for operander, op in ops:
        if op == b"ET":
            ny.append(([TextStringObject("x")], b"Tj"))
        ny.append((operander, op))
    assert pdftext._dela_tj(sida, ny) is False


def test_sida_med_mest_tj_utan_stora_luckor_rors_inte(tmp_path, monkeypatch):
    """TJ med bara små förskjutningar (kerning, som en ordbehandlare skriver) delas inte."""
    from pypdf.generic import ArrayObject, NumberObject

    sida = _sida_utan_uppdelning(tmp_path, monkeypatch)
    ny = []
    for operander, op in pdftext._operationer(sida):
        if op == b"TJ":
            operander = [ArrayObject(NumberObject(-900) if isinstance(v, (int, float)) and -v >= 1000 else v
                                     for v in operander[0])]
        ny.append((operander, op))
    assert pdftext._dela_tj(sida, ny) is False


def test_okant_typsnitt_ror_inte_sidan(tmp_path, monkeypatch):
    """Går bredderna inte att läsa (en annan kodning än Identity-H) rörs sidan inte alls."""
    from pypdf.generic import NameObject

    sida = _sida_utan_uppdelning(tmp_path, monkeypatch)
    for ref in sida["/Resources"]["/Font"].values():
        ref.get_object()[NameObject("/Encoding")] = NameObject("/UniGB-UCS2-H")
    assert pdftext._dela_tj(sida) is False


def test_sida_med_mest_tj_ar_villkoret(tmp_path, monkeypatch):
    """Är färre än hälften av sidans textvisningar TJ rörs sidan inte (TJ_ANDEL)."""
    from pypdf.generic import TextStringObject

    sida = _sida_utan_uppdelning(tmp_path, monkeypatch)
    ops = list(pdftext._operationer(sida))
    n = sum(op == b"TJ" for _, op in ops)
    extra = [([], b"BT"), ([TextStringObject("x")], b"Tj"), ([], b"ET")] * (n + 1)
    assert pdftext._dela_tj(sida, ops + extra) is False
    assert pdftext._dela_tj(sida, ops) is True


def test_tj_som_borjar_med_stor_forskjutning_far_flyttad_tm(tmp_path, monkeypatch):
    """Står en stor förskjutning först i TJ:n blir första delen tom; nästa del ska ändå börja på rätt x."""
    from pypdf.generic import ArrayObject, NumberObject

    sida = _sida_utan_uppdelning(tmp_path, monkeypatch)
    ops = list(pdftext._operationer(sida))
    k = next(i for i, (o, op) in enumerate(ops) if op == b"TJ"
             if any(isinstance(v, (int, float)) and -v >= 1000 for v in o[0]))
    tm = [float(v) for v in ops[k - 1][0]]
    assert ops[k - 1][1] == b"Tm"
    ops[k] = ([ArrayObject([NumberObject(-2000)] + list(ops[k][0][0]))], b"TJ")
    storlek = next(float(o[1]) for o, op in reversed(ops[:k]) if op == b"Tf")
    assert pdftext._dela_tj(sida, ops) is True
    nya = pdftext._operationer(sida)
    tm_efter = [[float(v) for v in o] for o, op in nya if op == b"Tm"]
    # textmatrisen [1 0 0 -1 x y]: första delen börjar 2 em till höger om radens början
    assert any(m[5] == pytest.approx(tm[5]) and m[4] == pytest.approx(tm[4] + 2 * storlek, abs=1e-4) for m in tm_efter)


@pytest.mark.parametrize("utanfor", ["fore forsta BT", "i ett tidigare BT"])
def test_radavstandet_gar_med_in_i_textobjektet_fran_utanfor(utanfor, tmp_path, monkeypatch):
    """TL är textläge och gäller över BT/ET: sätts det utanför textobjektet ska T* före en TJ som delas ändå
    flytta en rad, så att delarna efter den första står på samma rad som TJ:n ritades."""
    from pypdf.generic import FloatObject

    sida = _sida_utan_uppdelning(tmp_path, monkeypatch)
    ops = list(pdftext._operationer(sida))
    k = next(i for i, (o, op) in enumerate(ops) if op == b"TJ"
             if any(isinstance(v, (int, float)) and -v >= 1000 for v in o[0]))
    tm = [float(v) for v in ops[k - 1][0]]
    assert ops[k - 1][1] == b"Tm"
    bt = max(i for i in range(k) if ops[i][1] == b"BT")
    tl = ([FloatObject(13.5)], b"TL")
    ny = ops[:k] + [([], b"T*")] + ops[k:]
    if utanfor == "fore forsta BT":
        ny.insert(bt, tl)
    else:
        ny[bt:bt] = [([], b"BT"), tl, ([], b"ET")]
    assert pdftext._dela_tj(sida, ny) is True
    nya = [[float(v) for v in o] for o, op in pdftext._operationer(sida) if op == b"Tm"]
    # Tm [1 0 0 -1 x y] flyttas av T* till y + TL; alla delar efter den första ska stå på den raden
    assert any(m[5] == pytest.approx(tm[5] + 13.5) and m[4] > tm[4] for m in nya), nya
    assert not any(m[5] == pytest.approx(tm[5]) and m[4] > tm[4] for m in nya)


def test_uppdelningen_av_textstrangar_klarar_ocksa_filen(tmp_path, monkeypatch):
    """Uppdelningen av textsträngar (issue #97) räknar läget för varje tecken i en TJ, också förskjutningarna, och
    ger samma kolumner som uppdelningen av TJ när den ensam får dela sidan."""
    monkeypatch.setattr(pdftext, "_dela_tj", lambda sida, ops=None: False)
    inlast, dok, _ = _kor(_tjpdf(tmp_path))
    assert any("textsträng delades upp per fält" in r for r in inlast.lagningar), inlast.lagningar
    assert _kolumner_och_belopp(dok) == (FEM, VANTAT)
    assert dok["varningar"] == []
