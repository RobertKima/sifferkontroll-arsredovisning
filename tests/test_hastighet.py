"""Inläsningen av en pdf tolkar varje sidas innehåll färre gånger (issue #73), utan att läsa annorlunda.

Förut tolkades en textsidas innehållsström fem gånger: textmatrisen, text utanför sidan, layoutläget, vanligt läge
(för prövningen av vriden text) och sidklassningen. En skannad sida där sidbilden ligger i ett formulärobjekt
tolkades tre gånger till: när formulären plattades, i vanligt läge och i sidklassningen. Nu tolkas varje ström i
filen en gång (pdftext.tolka) och delas med sidklassningen, och en sida där all text står upprätt läses inte i
vanligt läge. Bara layoutläget tolkar sidan på egen hand.
"""
import pytest
from conftest import text

from sifferkontroll.inlasning import las, pdftext, sidklass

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


def _formularskanning(ut, sidor=3):
    """Skannad pdf där varje sida ritar ett formulärobjekt utan text med sidbilden som inline-bild (JPEG), och en
    signeringsstämpel i text på sidan. Så ser de skannade sidorna ut som tolkades tre gånger i issue #73."""
    import io

    from PIL import Image, ImageDraw

    obj = []

    def ny(b):
        obj.append(b)
        return len(obj)

    font = ny(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    sidor_nr = ny(b"")
    barn = []
    for nr in range(1, sidor + 1):
        im = Image.new("L", (620, 877), 255)
        ImageDraw.Draw(im).text((40, 40), f"Exempelbolaget AB sida {nr}   Summa tillgangar   1 234 567", fill=0)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
        form = (b"q 595 0 0 842 0 0 cm BI /W 620 /H 877 /BPC 8 /CS /G /F /DCT ID " + buf.getvalue() + b" EI Q")
        f = ny(b"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Length %d >>\nstream\n" % len(form)
               + form + b"\nendstream")
        inn = b"q /Skan Do Q BT /F1 7 Tf 20 10 Td (Transaktion 09222115557000000001 Signerat AA, BB) Tj ET"
        c = ny(b"<< /Length %d >>\nstream\n" % len(inn) + inn + b"\nendstream")
        barn.append(ny(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 595 842] /Contents %d 0 R /Resources "
                       b"<< /Font << /F1 %d 0 R >> /XObject << /Skan %d 0 R >> >> >>" % (sidor_nr, c, font, f)))
    kids = b" ".join(b"%d 0 R" % k for k in barn)
    obj[sidor_nr - 1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(barn), kids)
    katalog = ny(b"<< /Type /Catalog /Pages %d 0 R >>" % sidor_nr)
    data, lagen = bytearray(b"%PDF-1.4\n"), []
    for i, b in enumerate(obj, 1):
        lagen.append(len(data))
        data += b"%d 0 obj\n" % i + b + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(obj) + 1)
    for o in lagen:
        data += b"%010d 00000 n \n" % o
    data += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(obj) + 1, katalog, xref)
    ut.write_bytes(bytes(data))
    return ut


def test_textsida_tolkas_tva_ganger(tmp_path, monkeypatch):
    pdf = bygg_pdf(text("HOL-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")
    n = _tolkningar(monkeypatch)
    inl = las(pdf)
    assert inl.sidor and not inl.skannade_sidor
    assert n["antal"] <= 2 * len(inl.sidor)  # en tolkning som delas, och layoutläget


def test_skannad_sida_i_formular_tolkas_en_gang_per_strom(tmp_path, monkeypatch):
    pdf = _formularskanning(tmp_path / "skannad.pdf")
    n = _tolkningar(monkeypatch)
    inl = las(pdf)
    assert inl.skannade_sidor == [1, 2, 3]
    # per sida: sidans ström och formuläret en gång var, och layoutläget (förut 7 per sida)
    assert n["antal"] <= 3 * 3


def test_sidklassningen_blir_densamma_med_delade_tolkningar(tmp_path):
    """klassa ger samma resultat med oppnas tolkningar som när den tolkar allt själv."""
    filer = [_formularskanning(tmp_path / "skannad.pdf"),
             bygg_pdf(text("KON-REN", "arsredovisning_2026.txt"), tmp_path / "ar.pdf")]
    for fil in filer:
        reader = pdftext.oppna(fil)
        assert reader.tolkade
        assert sidklass.klassa(str(fil), None, reader.tolkade) == sidklass.klassa(str(fil))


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
