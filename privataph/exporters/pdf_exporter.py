"""Non-destructive, verified regenerated sanitized PDF exporter.

Accepts ONLY a validated `SanitizedDocument`, renders fresh A4 pages with the
bundled static Noto Sans Regular/Bold fonts via ReportLab Platypus, reopens the
temporary candidate with `pypdf`, enforces exact non-whitespace code-point
equality and zero-hit rescan parity, and publishes atomically.

Zero dependency on Python's `re` or `regex` modules, and zero imports from
`NormalizedDocument`, input adapters, UI, or bridge layers.
"""

from __future__ import annotations

import io
import os
from pathlib import Path
import tempfile
import threading
from typing import Callable
from xml.sax.saxutils import escape as xml_escape

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from privataph.documents.models import BoundaryKind, UnitKind
from privataph.engine.models import SanitizedDocument, SanitizedUnit
from privataph.exporters.txt_exporter import ExportError, ExportReceipt, ExportStatus

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FONT_REGULAR_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Regular.ttf"
FONT_BOLD_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Bold.ttf"

_FONT_REGULAR_NAME = "NotoSans"
_FONT_BOLD_NAME = "NotoSans-Bold"
_FONT_LOCK = threading.Lock()
_ALLOWED_CONTROL_CHARS = frozenset({"\t", "\n", "\r"})


def _normalized_real_path(path: Path) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


def _ensure_noto_fonts_registered() -> None:
    """Register bundled static Noto Sans Regular and Bold TTF fonts once per process."""
    with _FONT_LOCK:
        registered = set(pdfmetrics.getRegisteredFontNames())
        if _FONT_REGULAR_NAME not in registered:
            if not FONT_REGULAR_PATH.is_file():
                raise ExportError(
                    "PDF_FONT_ASSET_MISSING",
                    "Bundled Noto Sans Regular font file is missing.",
                )
            pdfmetrics.registerFont(TTFont(_FONT_REGULAR_NAME, str(FONT_REGULAR_PATH)))
        if _FONT_BOLD_NAME not in registered:
            if not FONT_BOLD_PATH.is_file():
                raise ExportError(
                    "PDF_FONT_ASSET_MISSING",
                    "Bundled Noto Sans Bold font file is missing.",
                )
            pdfmetrics.registerFont(TTFont(_FONT_BOLD_NAME, str(FONT_BOLD_PATH)))


def strip_unicode_whitespace(text: str) -> str:
    """Remove all Unicode whitespace code points without altering any other character."""
    return "".join(ch for ch in text if not ch.isspace())


def check_pdf_font_coverage(sanitized: SanitizedDocument) -> tuple[str, ...]:
    """Return sorted unique non-whitespace characters unsupported by bundled Noto Sans."""
    if not isinstance(sanitized, SanitizedDocument):
        raise TypeError(
            "check_pdf_font_coverage accepts only a validated SanitizedDocument."
        )
    _ensure_noto_fonts_registered()
    regular_widths = pdfmetrics.getFont(_FONT_REGULAR_NAME).face.charWidths
    unsupported: set[str] = set()
    for unit in sanitized.units:
        for ch in unit.redacted_text:
            if ch in _ALLOWED_CONTROL_CHARS:
                continue
            code = ord(ch)
            if code < 0x20 or code == 0x7F:
                unsupported.add(ch)
                continue
            if ch.isspace():
                continue
            if code not in regular_widths:
                unsupported.add(ch)
    return tuple(sorted(unsupported))


def _escape_para_text(text: str) -> str:
    escaped = xml_escape(text, {"'": "&apos;", '"': "&quot;"})
    return escaped.replace("\n", "<br/>")


def _build_sanitized_pdf_bytes(sanitized: SanitizedDocument) -> tuple[bytes, str]:
    """Render a fresh A4 ReportLab PDF from sanitized logical units only."""
    _ensure_noto_fonts_registered()
    expected_text = "\n".join(unit.redacted_text for unit in sanitized.units)
    if not strip_unicode_whitespace(expected_text):
        raise ExportError(
            "EMPTY_OUTPUT",
            "Cannot export an empty sanitized document.",
        )

    unsupported = check_pdf_font_coverage(sanitized)
    if unsupported:
        first_cp = f"U+{ord(unsupported[0]):04X}"
        raise ExportError(
            "PDF_FONT_COVERAGE_UNSUPPORTED",
            (
                f"Sanitized PDF export cannot render {len(unsupported)} unsupported "
                f"character(s) with the bundled Noto Sans font (e.g., {first_cp}). "
                "Sanitized TXT export remains available."
            ),
        )

    body_style = ParagraphStyle(
        "PrivataPHSanitizedBody",
        fontName=_FONT_REGULAR_NAME,
        fontSize=11,
        leading=15,
        spaceAfter=6,
        splitLongWords=1,
        embeddedHyphenation=0,
    )
    cell_style = ParagraphStyle(
        "PrivataPHSanitizedCell",
        fontName=_FONT_REGULAR_NAME,
        fontSize=10,
        leading=14,
        splitLongWords=1,
        embeddedHyphenation=0,
    )

    boundary_map = {
        boundary.after_unit_id: boundary.kind for boundary in sanitized.boundaries
    }

    story: list[object] = []
    units = sanitized.units
    total = len(units)
    idx = 0

    while idx < total:
        unit = units[idx]
        if unit.kind is UnitKind.TABLE_CELL:
            rows: list[list[Paragraph]] = []
            current_row: list[SanitizedUnit] = []
            current_row_key = unit.table_row_id
            last_table_unit: SanitizedUnit = unit

            while idx < total and units[idx].kind is UnitKind.TABLE_CELL:
                cell_unit = units[idx]
                row_changed = (
                    current_row
                    and (
                        (cell_unit.table_row_id is not None and cell_unit.table_row_id != current_row_key)
                        or boundary_map.get(last_table_unit.unit_id) is BoundaryKind.ROW_BREAK
                        or boundary_map.get(last_table_unit.unit_id) is BoundaryKind.PAGE_BREAK
                    )
                )
                if row_changed:
                    rows.append(
                        [Paragraph(_escape_para_text(c.redacted_text), cell_style) for c in current_row]
                    )
                    current_row = []
                    current_row_key = cell_unit.table_row_id
                current_row.append(cell_unit)
                last_table_unit = cell_unit
                idx += 1
                if boundary_map.get(cell_unit.unit_id) is BoundaryKind.PAGE_BREAK:
                    break

            if current_row:
                rows.append(
                    [Paragraph(_escape_para_text(c.redacted_text), cell_style) for c in current_row]
                )

            if rows:
                max_cols = max(len(r) for r in rows)
                for row in rows:
                    while len(row) < max_cols:
                        row.append(Paragraph("", cell_style))
                table = Table(
                    rows,
                    style=TableStyle(
                        [
                            ("FONTNAME", (0, 0), (-1, -1), _FONT_REGULAR_NAME),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
                            ("LEFTPADDING", (0, 0), (-1, -1), 5),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                            ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ]
                    ),
                )
                story.append(table)
                story.append(Spacer(1, 6))

            if (
                idx < total
                and boundary_map.get(last_table_unit.unit_id) is BoundaryKind.PAGE_BREAK
            ):
                story.append(PageBreak())
            continue

        if strip_unicode_whitespace(unit.redacted_text):
            story.append(Paragraph(_escape_para_text(unit.redacted_text), body_style))
        else:
            story.append(Spacer(1, 15))

        if (
            idx + 1 < total
            and boundary_map.get(unit.unit_id) is BoundaryKind.PAGE_BREAK
        ):
            story.append(PageBreak())
        idx += 1

    buf = io.BytesIO()
    margin = 20 * mm
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title="PrivataPH Sanitized Document",
        author="PrivataPH",
        subject="",
        creator="PrivataPH",
    )
    try:
        doc.build(story)
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(
            "PDF_GENERATION_FAILED",
            "Unable to render the sanitized PDF document cleanly. Sanitized TXT export remains available.",
        ) from exc

    return buf.getvalue(), expected_text


def export_pdf(
    sanitized: SanitizedDocument,
    destination: Path,
    *,
    rescan_fn: Callable[[str], int],
    source_path_guard: Path | None = None,
    allow_overwrite: bool = False,
    pre_publish_check: Callable[[], None] | None = None,
) -> ExportReceipt:
    """Write, reopen, verify non-whitespace text + rescan, and atomically publish a sanitized PDF."""
    if not isinstance(sanitized, SanitizedDocument):
        raise TypeError("export_pdf accepts only a validated SanitizedDocument.")
    if not isinstance(destination, Path):
        destination = Path(destination)

    if source_path_guard is not None:
        if _normalized_real_path(destination) == _normalized_real_path(source_path_guard):
            raise ExportError(
                "SOURCE_PATH_FORBIDDEN",
                "Export destination cannot overwrite the selected source file.",
            )

    if destination.exists():
        if destination.is_dir():
            raise ExportError(
                "INVALID_DESTINATION",
                "Export destination must be a file path, not a directory.",
            )
        if not allow_overwrite:
            raise ExportError(
                "DESTINATION_EXISTS",
                "Destination file already exists. Explicit confirmation is required to replace it.",
            )

    parent_dir = destination.parent
    if not parent_dir.is_dir():
        raise ExportError(
            "INVALID_DESTINATION",
            "The selected export folder does not exist.",
        )

    pdf_bytes, expected_text = _build_sanitized_pdf_bytes(sanitized)
    expected_compact = strip_unicode_whitespace(expected_text)

    tmp_path: Path | None = None
    try:
        fd, raw_tmp = tempfile.mkstemp(
            prefix=".privataph-tmp-",
            suffix=".pdf",
            dir=str(parent_dir),
        )
        tmp_path = Path(raw_tmp)
        with os.fdopen(fd, "wb") as handle:
            handle.write(pdf_bytes)
            handle.flush()
            os.fsync(handle.fileno())

        try:
            with tmp_path.open("rb") as fh:
                reader = PdfReader(fh)
                if reader.is_encrypted:
                    raise ExportError(
                        "PDF_VERIFICATION_FAILED",
                        "Generated PDF verification failed: output unexpectedly encrypted.",
                    )
                if len(reader.pages) < 1:
                    raise ExportError(
                        "PDF_VERIFICATION_FAILED",
                        "Generated PDF verification failed: output contains no pages.",
                    )
                root = reader.trailer.get("/Root")
                if isinstance(root, dict) and "/AcroForm" in root:
                    raise ExportError(
                        "PDF_VERIFICATION_FAILED",
                        "Generated PDF verification failed: unexpected form dictionary.",
                    )
                extracted_pages = [
                    (page.extract_text() or "").replace("\r\n", "\n").replace("\r", "\n")
                    for page in reader.pages
                ]
        except ExportError:
            raise
        except Exception as exc:
            raise ExportError(
                "PDF_VERIFICATION_FAILED",
                "Generated PDF could not be reopened cleanly for verification.",
            ) from exc

        extracted_text = "\n".join(extracted_pages)
        if strip_unicode_whitespace(extracted_text) != expected_compact:
            raise ExportError(
                "PDF_VERIFICATION_FAILED",
                (
                    "Generated PDF verification failed: extracted text did not match "
                    "sanitized logical content. Sanitized TXT export remains available."
                ),
            )

        remaining_hits = rescan_fn(extracted_text)
        if remaining_hits != 0:
            raise ExportError(
                "RESCAN_LEAK_DETECTED",
                "Export verification failed: actionable identifier pattern remained after sanitization.",
            )

        if pre_publish_check is not None:
            pre_publish_check()

        try:
            if allow_overwrite:
                os.replace(str(tmp_path), str(destination))
            else:
                if destination.exists():
                    raise ExportError(
                        "DESTINATION_EXISTS",
                        "Destination file already exists. Explicit confirmation is required to replace it.",
                    )
                os.rename(str(tmp_path), str(destination))
            tmp_path = None
        except ExportError:
            raise
        except FileExistsError as exc:
            raise ExportError(
                "DESTINATION_EXISTS",
                "Destination file already exists. Explicit confirmation is required to replace it.",
            ) from exc
        except OSError as exc:
            raise ExportError(
                "PUBLICATION_FAILED",
                "Unable to publish the verified PDF file to the selected destination.",
            ) from exc

        status = (
            ExportStatus.EXPORTED_WITH_WARNINGS
            if sanitized.warning_codes
            else ExportStatus.VERIFIED
        )
        return ExportReceipt(
            status=status,
            output_format="pdf",
            output_size_bytes=len(pdf_bytes),
            redaction_count=sanitized.redaction_count,
            warning_codes=sanitized.warning_codes,
            catalog_version=sanitized.catalog_version,
            catalog_hash=sanitized.catalog_hash,
            compiler_version=sanitized.compiler_version,
        )
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
