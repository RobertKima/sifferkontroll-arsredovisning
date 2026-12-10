"""Inläsningen av en pdf tolkar varje sidas innehåll färre gånger (issue #73), utan att läsa annorlunda.

Förut tolkades en textsidas innehållsström fem gånger: textmatrisen, text utanför sidan, layoutläget, vanligt läge
(för prövningen av vriden text) och sidklassningen. Nu delar de två lagningarna en tolkning, och en sida där all
text står upprätt läses inte i vanligt läge.
"""
import pytest
from conftest import text

from sifferkontroll.inlasning import las, pdftext

pytest.importorskip("reportlab")
from pdfbygge import bygg_pdf  # noqa: E402


def _tolkningar(monkeypatch):
    from pypdf.generic import ContentStream

    n = {"antal": 0}
    orig = ContentStream._parse_content_stream

    def raknad(self, *a, **k):
        n["antal"] += 1
        return orig(self, *a, **k)

    monkeypatch.setattr(ContentStream, "_parse_content_stream", raknad)
    return n


def _vrid_sida(pdf, ut, sida=2):
    """Samma pdf där en sidas innehåll står vridet 90 grader på ett liggande blad med /Rotate 90, som en liggande
    sida ur ett bokslutsprogram. pypdf:s layoutläge tappar den texten tills oppna() vrider sidan upprätt."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ContentStream, FloatObject, NameObject, NumberObject, RectangleObject

    w = PdfWriter()
    for p in PdfReader(str(pdf)).pages:
        w.add_page(p)
    p = w.pages[sida]
    b, h = float(p.mediabox.width), float(p.mediabox.height)
    ops = ContentStream(p.get_contents(), w).operations
    vrid = [NumberObject(0), NumberObject(-1), NumberObject(1), NumberObject(0), NumberObject(0), FloatObject(b)]
    ny = ContentStream(None, w)
    ny.operations = [([], b"q"), (vrid, b"cm")] + ops + [([], b"Q")]
    p.replace_contents(ny)
    p[NameObject("/MediaBox")] = RectangleObject([0, 0, h, b])
    p[NameObject("/Rotate")] = NumberObject(90)
    w.write(str(ut))
    return ut


def test_textsida_tolkas_tre_ganger(tmp_path, monkeypatch):
    pdf = bygg_pdf(text("HOL-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    n = _tolkningar(monkeypatch)
    inl = las(pdf)
    assert inl.sidor and not inl.skannade_sidor
    assert n["antal"] <= 3 * len(inl.sidor)  # lagningarna, layoutläget och sidklassningen


def test_upprat_sida_kanns_igen_och_vriden_inte(tmp_path):
    pdf = bygg_pdf(text("HOL-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    vriden = _vrid_sida(pdf, tmp_path / "vriden.pdf")
    for fil, vantat in ((pdf, [True] * 7), (vriden, [True, True, False, True, True, True, True])):
        reader = pdftext.las_pdf(fil)
        assert [pdftext._upprat(s, pdftext._operationer(s)) for s in reader.pages] == vantat


def test_vriden_sida_vrids_fortfarande_uppratt(tmp_path):
    """Genvägen för upprätta sidor får inte hoppa över en vriden sida: den läses som förut."""
    t = text("HOL-REN", "arsredovisning_2026.txt")
    pdf = bygg_pdf(t, tmp_path / "ar.pdf")
    vanlig = las(pdf)
    vriden = las(_vrid_sida(pdf, tmp_path / "vriden.pdf"))
    assert any("vriden text vreds upprätt" in x for x in vriden.lagningar)
    sida3 = dict(vriden.sidor)[3]
    assert [r.split() for r in sida3 if r.strip()] == [r.split() for r in dict(vanlig.sidor)[3] if r.strip()]
