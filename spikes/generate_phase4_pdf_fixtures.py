"""Deterministic generator for Phase 4 synthetic PDF fixtures.

All fixtures use 100% synthetic placeholder names and numbers (zero real PII).
"""

from __future__ import annotations

import io
from pathlib import Path
import zipfile  # noqa: F401 - kept parallel with phase 2 script conventions

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

REPO_ROOT = Path(__file__).resolve().parent.parent
FONT_REGULAR_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Regular.ttf"
FONT_BOLD_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Bold.ttf"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "phase4_pdf"


def _register_fonts() -> None:
    if "NotoSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans", str(FONT_REGULAR_PATH)))
    if "NotoSans-Bold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans-Bold", str(FONT_BOLD_PATH)))


def _write_ordinary_identifiers_pdf(dest: Path) -> None:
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
        title="Synthetic Phase 4 Ordinary PDF",
        author="PrivataPH Synthetic Fixture Generator",
    )
    heading_style = ParagraphStyle(
        "P4Heading",
        fontName="NotoSans-Bold",
        fontSize=13,
        leading=18,
        spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "P4Body",
        fontName="NotoSans",
        fontSize=11,
        leading=15,
        spaceAfter=6,
    )
    story = [
        Paragraph("SYNTHETIC PHASE 4 ORDINARY PDF", heading_style),
        Paragraph("Applicant: José Dela Cruz — Niño Santos", body_style),
        Paragraph("Taxpayer Identification Number: 000-111-222", body_style),
        Paragraph("PhilSys Card Number: 1234-5678-9012-3456", body_style),
        Paragraph("Social Security Number: 1122334455", body_style),
        Paragraph("PhilHealth PIN: 00-111111111-2", body_style),
        Paragraph("Pag-IBIG MID: 0000-1111-2222", body_style),
        Paragraph("Mobile No.: +63 900 111 2222", body_style),
        Paragraph("Unlabeled reference: 556677889900", body_style),
        Paragraph("XML &amp; ligature note: &lt;ref&gt; &amp; &quot;note&quot; official profile filing offline", body_style),
        Paragraph("Trailing boundary check: 123456", body_style),
        PageBreak(),
        Paragraph("SYNTHETIC PAGE TWO CONTINUATION", heading_style),
        Spacer(1, 4),
        Paragraph("6789", body_style),
        Paragraph("Compact mobile: 09002223333", body_style),
    ]
    doc.build(story)
    dest.write_bytes(buf.getvalue())


def _write_wrapped_identifiers_pdf(dest: Path) -> None:
    """Create a single-column PDF exercising visual wraps, hyphen wraps, and hard short breaks."""
    _register_fonts()
    # Measure exact wrapped lines via Platypus first for prose blocks, and add
    # calibrated right-edge hyphen-wrapped lines + tight short standalone lines.
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    left_x = 56.69  # 20 mm

    def draw_block(lines: list[str], top_y: float, step: float = 15.0, font: str = "NotoSans", size: float = 11.0) -> float:
        c.setFont(font, size)
        y = top_y
        for text in lines:
            c.drawString(left_x, y, text)
            y -= step
        return y

    y = 770.0
    # 1. Label-to-TIN visual wrap (first line reaches ~520pt; next word "000-111-222" would overflow)
    y = draw_block(
        [
            "Applicant verification summary for the synthetic Taxpayer Identification Number",
            "000-111-222 confirmed on file.",
        ],
        y,
    )
    y -= 6.0

    # 2. Space-grouped PH mobile wrapped after "+63"
    y = draw_block(
        [
            "Primary applicant contact number listed on synthetic application record is +63",
            "900 111 2222 for callbacks.",
        ],
        y,
    )
    y -= 6.0

    # 3. Hyphen-wrapped PhilSys PCN ("1234-5678-" at right margin, "9012-3456" on next line)
    y = draw_block(
        [
            "Synthetic identity confirmation card reference PhilSys Card Number: 1234-5678-",
            "9012-3456 recorded cleanly.",
        ],
        y,
    )
    y -= 6.0

    # 4. Hyphen-wrapped BIR TIN ("000-111-" at right margin, "222" on next line)
    y = draw_block(
        [
            "Secondary tax filing record referencing synthetic applicant BIR TIN 000-111-",
            "222 verified locally.",
        ],
        y,
    )
    y -= 6.0

    # 5. Short standalone lines with tight leading (spaceAfter=0 equivalent) that MUST NOT join
    y = draw_block(
        [
            "12345",
            "67890",
        ],
        y,
        step=15.0,
    )

    c.showPage()
    c.save()
    dest.write_bytes(buf.getvalue())


def _make_synthetic_png() -> bytes:
    img = Image.new("RGB", (140, 60), color=(215, 228, 242))
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def _write_mixed_text_and_image_page_pdf(dest: Path) -> None:
    _register_fonts()
    png_bytes = _make_synthetic_png()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("NotoSans", 11)
    c.drawString(56.69, 760, "SYNTHETIC MIXED PDF PAGE 1")
    c.drawString(56.69, 740, "TIN: 000-111-222")
    c.showPage()
    c.drawImage(ImageReader(io.BytesIO(png_bytes)), 72, 650, width=140, height=60)
    c.showPage()
    c.save()
    dest.write_bytes(buf.getvalue())


def _write_text_with_embedded_logo_pdf(dest: Path) -> None:
    _register_fonts()
    png_bytes = _make_synthetic_png()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawImage(ImageReader(io.BytesIO(png_bytes)), 56.69, 740, width=100, height=42)
    c.setFont("NotoSans", 11)
    c.drawString(56.69, 700, "SYNTHETIC DOCUMENT WITH EMBEDDED IMAGE")
    c.drawString(56.69, 680, "TIN: 000-111-222")
    c.showPage()
    c.save()
    dest.write_bytes(buf.getvalue())


def _write_two_column_pdf(dest: Path) -> None:
    _register_fonts()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("NotoSans", 11)
    rows = [
        ("Left column applicant line one", "Right column summary line one"),
        ("TIN: 000-111-222", "Mobile: 09001112222"),
        ("Left column closing remarks", "Right column closing remarks"),
    ]
    for idx, (left_txt, right_txt) in enumerate(rows):
        y = 760 - idx * 16
        c.drawString(56.69, y, left_txt)
        c.drawString(320.0, y, right_txt)
    c.showPage()
    c.save()
    dest.write_bytes(buf.getvalue())


def _write_malformed_pdf(dest: Path) -> None:
    dest.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages ")


def _write_empty_no_text_pdf(dest: Path) -> None:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.showPage()
    c.save()
    dest.write_bytes(buf.getvalue())


def _write_attachment_pdf(dest: Path) -> None:
    _register_fonts()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("NotoSans", 11)
    c.drawString(56.69, 760, "SYNTHETIC PDF WITH EMBEDDED ATTACHMENT")
    c.showPage()
    c.save()

    reader = PdfReader(io.BytesIO(buf.getvalue()))
    writer = PdfWriter()
    writer.append_pages_from_reader(reader)
    writer.add_attachment("synthetic_note.txt", b"TIN: 000-111-222")
    with dest.open("wb") as handle:
        writer.write(handle)


def generate_all(out_dir: Path = FIXTURES_DIR) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_ordinary_identifiers_pdf(out_dir / "ordinary_identifiers.pdf")
    _write_wrapped_identifiers_pdf(out_dir / "wrapped_identifiers.pdf")
    _write_mixed_text_and_image_page_pdf(out_dir / "mixed_text_and_image_page.pdf")
    _write_text_with_embedded_logo_pdf(out_dir / "text_with_embedded_logo.pdf")
    _write_two_column_pdf(out_dir / "two_column_layout.pdf")
    _write_malformed_pdf(out_dir / "malformed_corrupt.pdf")
    _write_empty_no_text_pdf(out_dir / "empty_no_text.pdf")
    _write_attachment_pdf(out_dir / "attachment_probe.pdf")


if __name__ == "__main__":
    generate_all()
    print(f"Generated Phase 4 PDF fixtures in {FIXTURES_DIR}")
