"""Deterministic generator for Phase 2 synthetic TXT, PDF, and DOCX test probes.

All probes contain 100% synthetic placeholder names and numbers (zero real PII).
"""

from __future__ import annotations

import io
from pathlib import Path
import zipfile

from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

REPO_ROOT = Path(__file__).resolve().parent.parent
FONT_REGULAR_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Regular.ttf"
FONT_BOLD_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Bold.ttf"
PROBES_DIR = REPO_ROOT / "tests" / "fixtures" / "phase2_probes"


def _register_fonts() -> None:
    if "NotoSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans", str(FONT_REGULAR_PATH)))
    if "NotoSans-Bold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans-Bold", str(FONT_BOLD_PATH)))


def _write_txt_probes(out_dir: Path) -> None:
    sample_text = (
        "\ufeffSYNTHETIC EXAMPLE APPLICANT: Niño Santos\r\n"
        "Label: 📄000-111-222\r"
        "End line\r\n"
    )
    (out_dir / "sample_utf8_bom_crlf.txt").write_bytes(sample_text.encode("utf-8"))
    (out_dir / "invalid_utf8.txt").write_bytes(b"SYNTHETIC\xff\xfeINVALID")


def _build_ordinary_pdf_bytes() -> bytes:
    _register_fonts()
    buf = io.BytesIO()
    margin = 20 * mm
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title="Synthetic Phase 2 Probe",
        author="PrivataPH Synthetic Fixture Generator",
    )
    heading_style = ParagraphStyle(
        "ProbeHeading",
        fontName="NotoSans-Bold",
        fontSize=13,
        leading=18,
        spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "ProbeBody",
        fontName="NotoSans",
        fontSize=11,
        leading=15,
        spaceAfter=6,
    )
    story = [
        Paragraph("SYNTHETIC PHASE 2 PDF PROBE", heading_style),
        Paragraph("Applicant: José Dela Cruz — Niño", body_style),
        Paragraph("TIN: 000-111-222", body_style),
        Paragraph(
            "This synthetic ordinary paragraph intentionally spans multiple visual "
            "lines within a single logical block so that pdfplumber character and "
            "word bounding coordinates can be inspected across line wraps using "
            "the documented tolerances.",
            body_style,
        ),
        PageBreak(),
        Paragraph("SYNTHETIC PAGE TWO", heading_style),
        Spacer(1, 4),
        Paragraph("Mobile No.: 09001112222", body_style),
    ]
    doc.build(story)
    return buf.getvalue()


def _write_pdf_probes(out_dir: Path) -> None:
    ordinary_bytes = _build_ordinary_pdf_bytes()
    (out_dir / "ordinary_single_col.pdf").write_bytes(ordinary_bytes)

    # Encrypted probe
    reader = PdfReader(io.BytesIO(ordinary_bytes))
    writer = PdfWriter()
    writer.append_pages_from_reader(reader)
    writer.encrypt("synthetic-test-only")
    with (out_dir / "encrypted_probe.pdf").open("wb") as f:
        writer.write(f)

    # Rotated probe (upright canvas text on a /Rotate 90 page)
    rot_buf = io.BytesIO()
    c = canvas.Canvas(rot_buf, pagesize=A4)
    c.setFont("NotoSans", 11)
    c.drawString(120, 400, "SYNTHETIC ROTATED TEXT 000-111-222")
    c.showPage()
    c.save()
    rot_reader = PdfReader(io.BytesIO(rot_buf.getvalue()))
    rot_writer = PdfWriter()
    page = rot_reader.pages[0]
    page.rotate(90)
    rot_writer.add_page(page)
    with (out_dir / "rotated_probe.pdf").open("wb") as f:
        rot_writer.write(f)

    # Image-only probe
    img = Image.new("RGB", (120, 60), color=(220, 230, 240))
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    img_buf.seek(0)
    pdf_img_buf = io.BytesIO()
    c_img = canvas.Canvas(pdf_img_buf, pagesize=A4)
    from reportlab.lib.utils import ImageReader

    c_img.drawImage(ImageReader(img_buf), 72, 650, width=120, height=60)
    c_img.showPage()
    c_img.save()
    (out_dir / "image_only_probe.pdf").write_bytes(pdf_img_buf.getvalue())

    # AcroForm probe
    form_buf = io.BytesIO()
    c_form = canvas.Canvas(form_buf, pagesize=A4)
    c_form.setFont("NotoSans", 11)
    c_form.drawString(72, 720, "SYNTHETIC ACROFORM PROBE")
    c_form.showPage()
    c_form.save()
    form_reader = PdfReader(io.BytesIO(form_buf.getvalue()))
    form_writer = PdfWriter()
    form_writer.append_pages_from_reader(form_reader)
    widget = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/T"): TextStringObject("synthetic_field"),
            NameObject("/V"): TextStringObject("000-111-222"),
            NameObject("/Rect"): ArrayObject(
                [
                    NumberObject(72),
                    NumberObject(680),
                    NumberObject(260),
                    NumberObject(700),
                ]
            ),
        }
    )
    widget_ref = form_writer._add_object(widget)
    first_page = form_writer.pages[0]
    first_page[NameObject("/Annots")] = ArrayObject([widget_ref])
    acroform = DictionaryObject(
        {
            NameObject("/Fields"): ArrayObject([widget_ref]),
        }
    )
    form_writer._root_object[NameObject("/AcroForm")] = form_writer._add_object(acroform)
    with (out_dir / "acroform_probe.pdf").open("wb") as f:
        form_writer.write(f)


_RELS_PACKAGE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>
"""


def _write_ordinary_docx(dest: Path) -> None:
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>
"""
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:body>
    <w:p>
      <w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">TIN: </w:t></w:r>
      <w:r><w:t>000-</w:t></w:r>
      <w:r><w:rPr><w:i/></w:rPr><w:t>111-</w:t></w:r>
      <w:r><w:t>222</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t>Applicant: Niño Santos</w:t></w:r>
    </w:p>
    <w:tbl>
      <w:tr>
        <w:tc><w:p><w:r><w:t>PhilHealth PIN</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>00-111111111-2</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Pag-IBIG MID</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>0000-1111-2222</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
    <w:sectPr/>
  </w:body>
</w:document>
"""
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/document.xml", document_xml)


def _write_unsupported_docx(dest: Path) -> None:
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>
  <Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/>
</Types>
"""
    doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>
</Relationships>
"""
    header_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:p><w:r><w:t>SYNTHETIC HEADER TEXT</w:t></w:r></w:p>
</w:hdr>
"""
    footnotes_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:footnote w:id="1">
    <w:p><w:r><w:t>SYNTHETIC FOOTNOTE TEXT</w:t></w:r></w:p>
  </w:footnote>
</w:footnotes>
"""
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:body>
    <w:p>
      <w:r><w:t>SYNTHETIC BODY PARAGRAPH</w:t></w:r>
      <w:r><w:footnoteReference w:id="1"/></w:r>
    </w:p>
    <w:tbl>
      <w:tr>
        <w:tc>
          <w:p><w:r><w:t>OUTER CELL</w:t></w:r></w:p>
          <w:tbl>
            <w:tr>
              <w:tc><w:p><w:r><w:t>NESTED CELL TEXT</w:t></w:r></w:p></w:tc>
            </w:tr>
          </w:tbl>
        </w:tc>
      </w:tr>
    </w:tbl>
    <w:sectPr>
      <w:headerReference w:type="default" r:id="rId1"/>
    </w:sectPr>
  </w:body>
</w:document>
"""
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", _RELS_PACKAGE)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/header1.xml", header_xml)
        zf.writestr("word/footnotes.xml", footnotes_xml)


def generate_all(out_dir: Path = PROBES_DIR) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_txt_probes(out_dir)
    _write_pdf_probes(out_dir)
    _write_ordinary_docx(out_dir / "ordinary_body_and_table.docx")
    _write_unsupported_docx(out_dir / "unsupported_structures.docx")


if __name__ == "__main__":
    generate_all()
    print(f"Generated Phase 2 probes in {PROBES_DIR}")
