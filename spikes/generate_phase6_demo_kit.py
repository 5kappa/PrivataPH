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
    _write_expectations_and_readme()
    print(f"Generated synthetic demo kit in {DEMO_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
