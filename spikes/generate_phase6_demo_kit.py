"""Deterministic generator for the Phase 6 self-contained synthetic offline demo kit.

Generates strictly synthetic fixtures under `demo_kit/` with zero real personal
data and writes `demo_kit/expectations.json` and `demo_kit/README.md`.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import struct
import zipfile
import zlib

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = REPO_ROOT / "demo_kit"
FONT_REGULAR = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Regular.ttf"
FONT_BOLD = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Bold.ttf"


def _ensure_fonts() -> None:
    registered = set(pdfmetrics.getRegisteredFontNames())
    if "NotoSans" not in registered:
        pdfmetrics.registerFont(TTFont("NotoSans", str(FONT_REGULAR)))
    if "NotoSans-Bold" not in registered:
        pdfmetrics.registerFont(TTFont("NotoSans-Bold", str(FONT_BOLD)))


def _make_solid_png(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    r, g, b = rgb
    raw_row = b"\x00" + bytes([r, g, b]) * width
    raw = raw_row * height

    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw))
        + _chunk(b"IEND", b"")
    )


def _write_01_paste_and_txt() -> Path:
    lines = [
        "PrivataPH Offline Demo — Synthetic Paste & UTF-8 TXT Showcase",
        "Applicant Name (out of scope, untouched): Juan Dela Cruz (Synthetic)",
        "PCN: 0000-1111-2222-3333",
        "TIN: 000-111-222",
        "SSS Number: 0000111122",
        "PhilHealth PIN (grouped): 00-111111111-2",
        "Pag-IBIG MID (grouped): 0000-1111-2222",
        "Mobile Number: +63 900 111 2222",
        "Unlabeled 12-digit overlap: 000011112222",
        "PhilHealth PIN: 000011112222",
        "TIN / Pag-IBIG MID: 000011112222",
        "Non-BMP offset check: 📄000011112222",
        "Boundary edge (17 digits, rejected): 99998888777766665",
        "Label with invalid shape (rejected): TIN: 12345",
    ]
    path = DEMO_DIR / "01_paste_and_txt_showcase.txt"
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return path


def _write_02_ordinary_pdf() -> Path:
    _ensure_fonts()
    path = DEMO_DIR / "02_ordinary_text_document.pdf"
    margin_x = 56.69  # 20 mm
    max_x = A4[0] - margin_x
    c = canvas.Canvas(str(path), pagesize=A4)

    # Page 1
    c.setFont("NotoSans-Bold", 13)
    c.drawString(margin_x, 780, "PrivataPH Offline Demo — Ordinary Text PDF")

    c.setFont("NotoSans", 11)
    y = 752
    c.drawString(margin_x, y, "Synthetic Applicant: Maria Clara (Sample)")
    y -= 24
    c.drawString(margin_x, y, "TIN: 000-111-222")
    y -= 20
    c.drawString(margin_x, y, "Unlabeled 12-digit reference: 000011112222")
    y -= 24

    # Visually wrapped single logical paragraph (triggers visual_line_wrap SoftJoin)
    line1_prefix = "Please contact our synthetic records coordinator at Mobile Number: "
    wrapped_num = "0900 111"
    # Pad spacing naturally so line1 approaches the right margin cleanly
    line1 = "Synthetic records desk contact number for verification is Mobile No.: 0900 111"
    w1 = pdfmetrics.stringWidth(line1, "NotoSans", 11)
    if w1 < (max_x - margin_x) * 0.72:
        line1 = (
            "Please contact the synthetic Philippine documentation desk at Mobile No.: 0900 111"
        )
    c.drawString(margin_x, y, line1)
    y -= 15
    c.drawString(margin_x, y, "2222 for ordinary scheduling confirmation.")
    y -= 36
    c.drawString(margin_x, y, "End of page one trailing digits 123456")
    c.showPage()

    # Page 2
    c.setFont("NotoSans", 11)
    c.drawString(margin_x, 780, "7890 start of page two (must not merge across page break).")
    c.drawString(margin_x, 756, "PCN: 0000-1111-2222-3333")
    c.drawString(margin_x, 736, "SSS Number: 0000111122")
    c.showPage()
    c.save()
    return path


def _write_03_ineligible_pdf() -> Path:
    path = DEMO_DIR / "03_ineligible_scanned_image_only.pdf"
    png_bytes = _make_solid_png(120, 80, (220, 226, 232))
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawImage(ImageReader(io.BytesIO(png_bytes)), 120, 520, width=320, height=200)
    c.showPage()
    c.save()
    return path


def _write_04_ordinary_docx() -> Path:
    path = DEMO_DIR / "04_ordinary_split_runs_and_table.docx"
    ct = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    # Use Noto-supported characters only so DOCX -> TXT, PDF, and DOCX exports all succeed.
    body_xml = (
        "<w:p>"
        '<w:r><w:t xml:space="preserve">TIN: </w:t></w:r>'
        '<w:r><w:rPr><w:b/></w:rPr><w:t>000-</w:t></w:r>'
        '<w:r><w:rPr><w:i/></w:rPr><w:t>111-</w:t></w:r>'
        "<w:r><w:t>222</w:t></w:r>"
        "</w:p>"
        "<w:p>"
        '<w:r><w:t xml:space="preserve">PCN: </w:t></w:r>'
        "<w:r><w:t>0000-</w:t></w:r>"
        "<w:r><w:t>1111-</w:t></w:r>"
        "<w:r><w:t>2222-3333</w:t></w:r>"
        "</w:p>"
        "<w:p>"
        "<w:r><w:t>12345</w:t><w:br/><w:t>67890</w:t></w:r>"
        "</w:p>"
        "<w:tbl>"
        "<w:tr>"
        "<w:tc><w:p><w:r><w:t>TIN</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>000011112222</w:t></w:r></w:p></w:tc>"
        "</w:tr>"
        "<w:tr>"
        "<w:tc><w:p><w:r><w:t>Pag-IBIG MID</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>111122223333</w:t></w:r></w:p></w:tc>"
        "</w:tr>"
        "<w:tr>"
        "<w:tc><w:p><w:r><w:t>PhilHealth PIN</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>222233334444</w:t></w:r></w:p></w:tc>"
        "</w:tr>"
        "</w:tbl>"
        "<w:tbl>"
        "<w:tr>"
        "<w:tc><w:p><w:r><w:t>SSS Number</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Synthetic Row</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>3333444455</w:t></w:r></w:p></w:tc>"
        "</w:tr>"
        "</w:tbl>"
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<w:body>{body_xml}<w:sectPr/></w:body>"
        "</w:document>"
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)
    return path


def _write_05_foi_memorandum_pdf() -> Path:
    """Generate a realistic 3-page synthetic Philippine FOI disclosure memorandum PDF."""
    _ensure_fonts()
    path = DEMO_DIR / "05_foi_memorandum_sample.pdf"
    page_w, page_h = A4
    margin_x = 56.69  # 20 mm
    content_w = page_w - (2 * margin_x)

    navy = colors.HexColor("#1B365D")
    tint_bg = colors.HexColor("#EEF2F7")
    card_bg = colors.HexColor("#F8FAFC")
    rule_gray = colors.HexColor("#CBD5E1")
    ink = colors.HexColor("#1E293B")
    muted = colors.HexColor("#475569")

    c = canvas.Canvas(str(path), pagesize=A4)

    def draw_footer(page_num: int) -> None:
        c.setStrokeColor(rule_gray)
        c.setLineWidth(0.6)
        c.line(margin_x, 48, page_w - margin_x, 48)
        c.setFillColor(muted)
        c.setFont("NotoSans", 8.5)
        c.drawCentredString(
            page_w / 2.0,
            34,
            f"DSPR-FOI-2026-0418 | Synthetic FOI Sample Document — Page {page_num} of 3",
        )

    def draw_section_bar(y_top: float, title: str) -> float:
        c.setFillColor(tint_bg)
        c.rect(margin_x, y_top - 18, content_w, 20, stroke=0, fill=1)
        c.setFillColor(navy)
        c.rect(margin_x, y_top - 18, 3.5, 20, stroke=0, fill=1)
        c.setFont("NotoSans-Bold", 10.5)
        c.drawString(margin_x + 10, y_top - 12, title)
        return y_top - 32

    # ------------------------------------------------------------------
    # PAGE 1: Official FOI Transmittal Memorandum & Request Summary
    # ------------------------------------------------------------------
    c.setFillColor(navy)
    c.setFont("NotoSans", 9)
    c.drawCentredString(page_w / 2.0, page_h - 46, "REPUBLIC OF THE PHILIPPINES")
    c.setFont("NotoSans-Bold", 12.5)
    c.drawCentredString(
        page_w / 2.0,
        page_h - 62,
        "DEPARTMENT OF SYNTHETIC PUBLIC RECORDS (DSPR)",
    )
    c.setFillColor(muted)
    c.setFont("NotoSans", 8.8)
    c.drawCentredString(
        page_w / 2.0,
        page_h - 76,
        "Freedom of Information (FOI) Receiving Office — Synthetic Central Office, Quezon City",
    )

    c.setStrokeColor(navy)
    c.setLineWidth(1.6)
    c.line(margin_x, page_h - 86, page_w - margin_x, page_h - 86)
    c.setLineWidth(0.6)
    c.line(margin_x, page_h - 89, page_w - margin_x, page_h - 89)

    # Tinted memorandum banner
    c.setFillColor(tint_bg)
    c.rect(margin_x, page_h - 124, content_w, 26, stroke=0, fill=1)
    c.setFillColor(navy)
    c.rect(margin_x, page_h - 124, 4.5, 26, stroke=0, fill=1)
    c.setFont("NotoSans-Bold", 11)
    c.drawString(
        margin_x + 12,
        page_h - 115,
        "FOI DISCLOSURE MEMORANDUM — PARTIAL RELEASE RECORD (SYNTHETIC DEMO)",
    )

    # Single-column memorandum metadata block (18pt spacing prevents line-wrap joins)
    c.setFillColor(ink)
    c.setFont("NotoSans", 9.8)
    y = page_h - 146
    meta_lines = [
        "MEMORANDUM NO.: DSPR-FOI-2026-0418",
        "FOI TRACKING NO.: #DSPR-2026-0418",
        "DATE: December 9, 2026",
        "FOR: Office of the FOI Decision Maker (FDM), Records Management Division",
        "FROM: Freedom of Information Receiving Officer (FRO), Public Assistance Desk",
        "SUBJECT: Pre-Release Review of Barangay Livelihood Grant Disbursements (Batch 2026-Q3)",
    ]
    for line in meta_lines:
        c.drawString(margin_x, y, line)
        y -= 17

    c.setStrokeColor(rule_gray)
    c.setLineWidth(0.75)
    c.line(margin_x, y + 6, page_w - margin_x, y + 6)
    y -= 12

    # Section I
    y = draw_section_bar(y, "I. BACKGROUND AND REQUEST SUMMARY")
    c.setFillColor(ink)
    c.setFont("NotoSans", 10)
    sec1_lines = [
        "Pursuant to Executive Order No. 2 (s. 2016) on Freedom of Information in the Executive",
        "Branch, this office received a request for disbursement records under the Synthetic",
        "Community Livelihood Assistance Program (Batch 2026-Q3, total allocation PHP 1,250,000.00).",
    ]
    for line in sec1_lines:
        c.drawString(margin_x, y, line)
        y -= 14.5

    y -= 6
    c.drawString(
        margin_x,
        y,
        "Requestor (manual FOI review): Atty. Elena Bautista (Synthetic), e.bautista@example.invalid",
    )
    y -= 20

    # Visually wrapped logical paragraph so Mobile No. wraps naturally across two lines
    wrap_line_1 = (
        "For official verification, release coordination, and status follow-up, contact Mobile No.: 0900 111"
    )
    wrap_line_2 = "2222 during standard weekday receiving hours."
    c.drawString(margin_x, y, wrap_line_1)
    y -= 14.5
    c.drawString(margin_x, y, wrap_line_2)
    y -= 24

    # Section II
    y = draw_section_bar(y, "II. LEGAL BASIS FOR PARTIAL REDACTION")
    c.setFillColor(ink)
    c.setFont("NotoSans", 10)
    sec2_bullets = [
        "• Section 4 of E.O. No. 2 (s. 2016) and the FOI Inventory of Exceptions require protecting",
        "  personal information whose disclosure constitutes an unwarranted invasion of privacy.",
        "• Under Republic Act No. 10173 (Data Privacy Act of 2012), government-issued identification",
        "  numbers and personal contact numbers in Annex A and Annex B must be masked prior to release.",
        "• Automated redaction covers the six Philippine ID families; free-form names, residential",
        "  addresses, and email addresses remain visible here and require manual FOI officer review.",
    ]
    for line in sec2_bullets:
        c.drawString(margin_x, y, line)
        y -= 14.5

    draw_footer(1)
    c.showPage()

    # ------------------------------------------------------------------
    # PAGE 2: Annex A — Beneficiary Verification & Disbursement Schedule
    # ------------------------------------------------------------------
    c.setFillColor(navy)
    c.setFont("NotoSans-Bold", 11.5)
    c.drawCentredString(
        page_w / 2.0,
        page_h - 48,
        "ANNEX A — SYNTHETIC BENEFICIARY VERIFICATION SCHEDULE (BATCH 2026-Q3)",
    )
    c.setStrokeColor(navy)
    c.setLineWidth(1.0)
    c.line(margin_x, page_h - 58, page_w - margin_x, page_h - 58)

    c.setFillColor(muted)
    c.setFont("NotoSans", 9.2)
    c.drawString(
        margin_x,
        page_h - 76,
        "Each record card below contains synthetic disbursement and identity entries for FOI review.",
    )

    def draw_record_card(y_top: float, header: str, rows: list[str]) -> float:
        card_h = 24 + (len(rows) * 18) + 10
        c.setFillColor(card_bg)
        c.setStrokeColor(rule_gray)
        c.setLineWidth(0.8)
        c.rect(margin_x, y_top - card_h, content_w, card_h, stroke=1, fill=1)

        c.setFillColor(tint_bg)
        c.rect(margin_x, y_top - 22, content_w, 22, stroke=1, fill=1)
        c.setFillColor(navy)
        c.setFont("NotoSans-Bold", 9.8)
        c.drawString(margin_x + 10, y_top - 15, header)

        c.setFillColor(ink)
        c.setFont("NotoSans", 9.6)
        row_y = y_top - 40
        for row_text in rows:
            c.drawString(margin_x + 12, row_y, row_text)
            row_y -= 18
        return y_top - card_h - 16

    y2 = page_h - 96
    y2 = draw_record_card(
        y2,
        "RECORD 1 — VOUCHER NO. VCH-2026-001 (DISBURSED: PHP 450,000.00)",
        [
            "Full Name (manual FOI review): Juan Dela Cruz (Synthetic)",
            "Address (manual FOI review): 14 Sample Narra St., Brgy. Maligaya, Quezon City",
            "PhilSys Card Number: 0000-1111-2222-3333",
            "Taxpayer Identification Number: 000-111-222",
            "SSS Number: 0000111122",
            "Mobile Number: +63 900 111 2222",
        ],
    )
    y2 = draw_record_card(
        y2,
        "RECORD 2 — VOUCHER NO. VCH-2026-002 (DISBURSED: PHP 420,000.00)",
        [
            "Full Name (manual FOI review): Maria Clara Santos (Synthetic)",
            "Address (manual FOI review): 28 Demo Sampaguita Ave., Brgy. San Isidro, Cebu City",
            "PhilHealth PIN: 00-111111111-2",
            "Pag-IBIG MID: 0000-1111-2222",
            "Branch Registry TIN: 000-222-333-000",
            "Mobile No.: 0900-222-3333",
        ],
    )
    y2 = draw_record_card(
        y2,
        "RECORD 3 — VOUCHER NO. VCH-2026-003 (DISBURSED: PHP 380,000.00)",
        [
            "Full Name (manual FOI review): Jose Protacio Reyes (Synthetic)",
            "Unlabeled 12-digit registry entry: 000011112222",
            "PhilHealth PIN: 111122223333",
            "Batch Audit Serial (17 digits, non-ID boundary): 99998888777766665",
        ],
    )

    draw_footer(2)
    c.showPage()

    # ------------------------------------------------------------------
    # PAGE 3: Annex B — Field Verification Notes, Checklist & Signatory
    # ------------------------------------------------------------------
    c.setFillColor(navy)
    c.setFont("NotoSans-Bold", 11.5)
    c.drawCentredString(
        page_w / 2.0,
        page_h - 48,
        "ANNEX B — FOI PROCESSING NOTES AND OFFICER CERTIFICATION",
    )
    c.setStrokeColor(navy)
    c.setLineWidth(1.0)
    c.line(margin_x, page_h - 58, page_w - margin_x, page_h - 58)

    y3 = draw_section_bar(page_h - 76, "III. FIELD VERIFICATION NOTES")
    c.setFillColor(ink)
    c.setFont("NotoSans", 10)
    notes_lines = [
        "1. Verified PhilSys Card Number: 1111222233334444",
        "2. Verified Pag-IBIG MID Number: 222233334444",
        "3. Regional Liaison Mobile Number: +639003334444",
        "4. Conflicting Registry Entry — TIN / Pag-IBIG MID: 333344445555",
        "5. Invalid shape entry kept literal for inspection: TIN: 12345",
    ]
    for line in notes_lines:
        c.drawString(margin_x, y3, line)
        y3 -= 20

    y3 -= 8
    y3 = draw_section_bar(y3, "IV. PRE-RELEASE CHECKLIST (FOI OFFICER ACTION REQUIRED)")
    c.setFillColor(ink)
    c.setFont("NotoSans", 9.8)
    checklist_lines = [
        "• Confirm all six Philippine ID families are masked to [REDACTED] in the sanitized export.",
        "• Review unredacted requestor and beneficiary names, addresses, and emails manually.",
        "• Retain only the verified sanitized release copy for FOI portal transmittal.",
    ]
    for line in checklist_lines:
        c.drawString(margin_x, y3, line)
        y3 -= 18

    y3 -= 10
    y3 = draw_section_bar(y3, "V. CERTIFICATION AND SIGNATORY BLOCK")
    c.setFillColor(ink)
    c.setFont("NotoSans", 9.8)
    c.drawString(
        margin_x,
        y3,
        "Prepared and reviewed for synthetic demonstration under DSPR FOI Processing Protocol:",
    )
    y3 -= 42

    c.setStrokeColor(ink)
    c.setLineWidth(0.75)
    c.line(margin_x, y3, margin_x + 220, y3)
    y3 -= 14
    c.setFont("NotoSans-Bold", 9.8)
    c.drawString(margin_x, y3, "ANDRES BONIFACIO LIM (SYNTHETIC)")
    y3 -= 14
    c.setFont("NotoSans", 9.2)
    c.setFillColor(muted)
    c.drawString(margin_x, y3, "Freedom of Information Receiving Officer III — Date: December 9, 2026")

    y3 -= 40
    c.setStrokeColor(ink)
    c.line(margin_x, y3, margin_x + 220, y3)
    y3 -= 14
    c.setFillColor(ink)
    c.setFont("NotoSans-Bold", 9.8)
    c.drawString(margin_x, y3, "GABRIELA SILANG CRUZ (SYNTHETIC)")
    y3 -= 14
    c.setFont("NotoSans", 9.2)
    c.setFillColor(muted)
    c.drawString(margin_x, y3, "FOI Decision Maker / Director IV — Approved for Synthetic Release")

    draw_footer(3)
    c.showPage()
    c.save()
    return path


def _write_expectations_and_readme() -> None:
    expectations = {
        "01_paste_and_txt_showcase": {
            "filename": "01_paste_and_txt_showcase.txt",
            "expected_unit_count": 15,
            "expected_finding_count": 10,
            "expected_classifications": [
                "PHILSYS_PCN",
                "BIR_TIN",
                "SSS_NUMBER",
                "PHILHEALTH_PIN",
                "PAGIBIG_MID",
                "PH_MOBILE",
                "OVERLAPPING_FORMATS",
                "PHILHEALTH_PIN",
                "OVERLAPPING_FORMATS",
                "OVERLAPPING_FORMATS",
            ],
            "expected_untouched_substrings": [
                "Juan Dela Cruz (Synthetic)",
                "99998888777766665",
                "TIN: 12345",
            ],
            "forbidden_substrings": [
                "0000-1111-2222-3333",
                "000-111-222",
                "0000111122",
                "00-111111111-2",
                "0000-1111-2222",
                "+63 900 111 2222",
                "000011112222",
            ],
        },
        "02_ordinary_text_document": {
            "filename": "02_ordinary_text_document.pdf",
            "expected_page_count": 2,
            "expected_unit_count": 9,
            "expected_soft_join_count": 1,
            "expected_finding_count": 5,
            "expected_classifications": [
                "BIR_TIN",
                "OVERLAPPING_FORMATS",
                "PH_MOBILE",
                "PHILSYS_PCN",
                "SSS_NUMBER",
            ],
            "expected_untouched_substrings": [
                "Maria Clara (Sample)",
                "123456",
                "7890",
            ],
            "forbidden_substrings": [
                "000-111-222",
                "000011112222",
                "0900 111 2222",
                "0000-1111-2222-3333",
                "0000111122",
            ],
        },
        "03_ineligible_scanned_image_only": {
            "filename": "03_ineligible_scanned_image_only.pdf",
            "expected_error_code": "PDF_IMAGE_ONLY",
        },
        "04_ordinary_split_runs_and_table": {
            "filename": "04_ordinary_split_runs_and_table.docx",
            "expected_unit_count": 13,
            "expected_table_cell_count": 9,
            "expected_relationship_count": 5,
            "expected_finding_count": 6,
            "expected_classifications": [
                "BIR_TIN",
                "PHILSYS_PCN",
                "BIR_TIN",
                "PAGIBIG_MID",
                "PHILHEALTH_PIN",
                "CONTEXT_REQUIRED",
            ],
            "expected_untouched_substrings": [
                "12345",
                "67890",
                "Synthetic Row",
            ],
            "forbidden_substrings": [
                "000-111-222",
                "0000-1111-2222-3333",
                "000011112222",
                "111122223333",
                "222233334444",
                "3333444455",
            ],
        },
        "05_foi_memorandum_sample": {
            "filename": "05_foi_memorandum_sample.pdf",
            "expected_page_count": 3,
            "expected_unit_count": 59,
            "expected_soft_join_count": 6,
            "expected_finding_count": 15,
            "expected_classifications": [
                "PH_MOBILE",
                "PHILSYS_PCN",
                "BIR_TIN",
                "SSS_NUMBER",
                "PH_MOBILE",
                "PHILHEALTH_PIN",
                "PAGIBIG_MID",
                "BIR_TIN",
                "PH_MOBILE",
                "OVERLAPPING_FORMATS",
                "PHILHEALTH_PIN",
                "PHILSYS_PCN",
                "PAGIBIG_MID",
                "PH_MOBILE",
                "OVERLAPPING_FORMATS",
            ],
            "expected_untouched_substrings": [
                "Atty. Elena Bautista (Synthetic)",
                "Juan Dela Cruz (Synthetic)",
                "Maria Clara Santos (Synthetic)",
                "Jose Protacio Reyes (Synthetic)",
                "99998888777766665",
                "TIN: 12345",
            ],
            "forbidden_substrings": [
                "0900 111 2222",
                "0000-1111-2222-3333",
                "000-111-222",
                "0000111122",
                "+63 900 111 2222",
                "00-111111111-2",
                "0000-1111-2222",
                "000-222-333-000",
                "0900-222-3333",
                "000011112222",
                "111122223333",
                "1111222233334444",
                "222233334444",
                "+639003334444",
                "333344445555",
            ],
        },
    }
    (DEMO_DIR / "expectations.json").write_text(
        json.dumps(expectations, indent=2) + "\n", encoding="utf-8"
    )

    readme = """# PrivataPH Synthetic Offline Demo Kit

All files in `demo_kit/` contain **100% synthetic placeholder values** (zero real personal data).

| File | Purpose | Expected Outcome |
| --- | --- | --- |
| `01_paste_and_txt_showcase.txt` | Paste & UTF-8 TXT input covering all 6 identifier families, overlapping 12-digit IDs (unlabeled, inline-labeled, conflicting), non-BMP emoji UTF-16 offset, 17-digit boundary edge case, invalid labeled shape, and untouched free-form name | 10 findings redacted to `[REDACTED]`; TXT & DOCX exports verified (PDF blocked cleanly by Noto font check on `📄`) |
| `02_ordinary_text_document.pdf` | Ordinary 2-page upright single-column PDF with visual line wrap (`[wrapped]`) and page-break digit boundary (`123456` / `7890`) | 5 findings redacted; regenerated PDF & TXT exports verified with zero rescan hits |
| `03_ineligible_scanned_image_only.pdf` | Image-only raster PDF with zero machine-readable text layer | Rejected safely with `PDF_IMAGE_ONLY` (OCR out of scope) |
| `04_ordinary_split_runs_and_table.docx` | Ordinary DOCX with split `<w:r>` runs (`[split-runs]`), `<w:br/>` hard break, and `ADJACENT_TABLE_LABEL` 2-col vs non-adjacent 3-col table cells | 6 findings redacted; regenerated DOCX, PDF & TXT exports verified with zero rescan hits |
| `05_foi_memorandum_sample.pdf` | 3-page synthetic Philippine FOI disclosure memorandum with official header, narrative legal basis, visual line wrap, 3 beneficiary record cards, field notes, and signatory block | 15 findings across all 6 ID families redacted (0 blocking warnings); regenerated PDF, TXT & DOCX exports verified with zero rescan hits |

## Launch Command (Windows PowerShell, Offline)

```powershell
.\\.venv\\Scripts\\python.exe -m privataph
```
"""
    (DEMO_DIR / "README.md").write_text(readme, encoding="utf-8")


def main() -> int:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    _write_01_paste_and_txt()
    _write_02_ordinary_pdf()
    _write_03_ineligible_pdf()
    _write_04_ordinary_docx()
    _write_05_foi_memorandum_pdf()
    _write_expectations_and_readme()
    print(f"Generated synthetic demo kit in {DEMO_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
