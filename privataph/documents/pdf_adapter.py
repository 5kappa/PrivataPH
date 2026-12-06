"""Production PDF ingestion adapter producing NormalizedDocument records.

Uses `pypdf` for eligibility and structural checks and `pdfplumber` for upright,
ordinary single-column linear text extraction and calibrated visual-wrap
reconstruction. Zero dependency on `re`/`regex`, `automata`, `engine`,
`catalog`, `reportlab`, `ui`, or `bridge`.
"""

from __future__ import annotations

from dataclasses import dataclass
import io
import logging
from pathlib import Path
from statistics import median
import time
from typing import Any, Callable

import pdfplumber
from pypdf import PdfReader
from pypdf.generic import NullObject

from privataph.documents.models import (
    AnchorPrecision,
    BoundaryKind,
    DocumentFormat,
    DocumentImportCancelledError,
    DocumentImportError,
    DocumentWarning,
    NormalizedDocument,
    SoftJoin,
    SourceAnchor,
    StructuralBoundary,
    TextUnit,
    UnitKind,
    WarningSeverity,
)

PDF_ADAPTER_VERSION = "0.1.0"
PDF_ADAPTER_NAME = "pdfplumber_pypdf_adapter"

DEFAULT_MAX_PDF_BYTES = 5 * 1024 * 1024
DEFAULT_MAX_PDF_PAGES = 50
DEFAULT_MAX_PDF_OBJECTS = 25_000
DEFAULT_MAX_PDF_CHARS = 500_000
DEFAULT_MAX_PDF_UNITS = 10_000

_BULLET_PREFIXES = ("• ", "- ", "* ", "– ", "— ")
_TEXT_ANNOTATION_SUBTYPES = frozenset({"/Text", "/FreeText", "/Popup", "/Stamp"})

# Suppress third-party pdfminer DEBUG logs that dump raw PDF content-stream tokens.
logging.getLogger("pdfminer").setLevel(logging.WARNING)


@dataclass(frozen=True)
class PdfGeometryConfig:
    """Fixture-calibrated pdfplumber tolerances and visual-wrap geometry thresholds."""

    x_tolerance_pt: float = 3.0
    y_tolerance_pt: float = 3.0
    max_font_height_diff_ratio: float = 0.15
    min_wrap_vertical_gap_ratio: float = -0.25
    max_wrap_vertical_gap_ratio: float = 0.65
    max_wrap_line_step_ratio: float = 1.65
    max_left_margin_delta_pt: float = 6.0
    max_first_line_indent_pt: float = 36.0
    min_prose_span_page_ratio: float = 0.55
    min_wrap_line_fill_ratio: float = 0.65
    wrap_overflow_tolerance_pt: float = 14.0
    multi_col_min_gutter_pt: float = 36.0
    multi_col_min_gutter_font_ratio: float = 3.0
    multi_col_min_side_width_pt: float = 40.0
    multi_col_min_aligned_rows: int = 2


DEFAULT_PDF_GEOMETRY = PdfGeometryConfig()


@dataclass(frozen=True)
class _PdfLine:
    """Internal extracted visual line on a single PDF page."""

    page_index: int
    line_index: int
    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    height: float
    first_word_width: float
    first_hyphen_width: float


def _resolve_pdf_obj(obj: Any) -> Any:
    if hasattr(obj, "get_object"):
        return obj.get_object()
    return obj


def _count_xref_objects(reader: PdfReader) -> int:
    xref = getattr(reader, "xref", None)
    if isinstance(xref, dict):
        return sum(
            len(table) for table in xref.values() if isinstance(table, dict)
        )
    if isinstance(xref, (list, tuple)):
        return sum(len(table) for table in xref if hasattr(table, "__len__"))
    return 0


def _inspect_pypdf_eligibility(
    data: bytes,
    *,
    max_pages: int,
    max_objects: int,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
) -> tuple[int, tuple[DocumentWarning, ...]]:
    """Run preflight PDF validity, encryption, form, attachment, and rotation checks."""
    if not data or b"%PDF-" not in data[:1024]:
        raise DocumentImportError(
            "PDF_MALFORMED",
            "The selected file is not a valid PDF document.",
        )

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
    except Exception as exc:
        raise DocumentImportError(
            "PDF_MALFORMED",
            "The selected PDF file is corrupted or malformed and cannot be processed.",
        ) from exc

    if reader.is_encrypted:
        raise DocumentImportError(
            "PDF_ENCRYPTED",
            "Encrypted or password-protected PDF files are not supported.",
        )

    try:
        root = _resolve_pdf_obj(reader.trailer["/Root"])
        pages = reader.pages
        page_count = len(pages)
    except Exception as exc:
        raise DocumentImportError(
            "PDF_MALFORMED",
            "The selected PDF structure is malformed and cannot be inspected.",
        ) from exc

    if page_count == 0:
        raise DocumentImportError(
            "PDF_EMPTY",
            "The selected PDF contains no pages.",
        )
    if page_count > max_pages:
        raise DocumentImportError(
            "PDF_TOO_MANY_PAGES",
            f"PDF exceeds the maximum admitted page limit ({max_pages:,} pages).",
        )

    object_count = _count_xref_objects(reader)
    if object_count > max_objects:
        raise DocumentImportError(
            "PDF_TOO_MANY_OBJECTS",
            f"PDF exceeds the maximum admitted structural object limit ({max_objects:,} objects).",
        )

    # Check AcroForm / XFA / Widget annotations.
    acroform_obj = _resolve_pdf_obj(root.get("/AcroForm")) if isinstance(root, dict) else None
    has_acroform = acroform_obj is not None and not isinstance(acroform_obj, NullObject)
    if has_acroform:
        raise DocumentImportError(
            "PDF_FORM_UNSUPPORTED",
            "PDF files with interactive form fields (AcroForm/XFA) are outside the supported extraction contract.",
        )

    try:
        fields = reader.get_fields()
    except Exception:
        fields = None
    if fields:
        raise DocumentImportError(
            "PDF_FORM_UNSUPPORTED",
            "PDF files with interactive form fields (AcroForm/XFA) are outside the supported extraction contract.",
        )

    # Check embedded files / attachments at document catalog level.
    try:
        attachments = reader.attachments
    except Exception:
        attachments = {}
    if attachments:
        raise DocumentImportError(
            "PDF_ATTACHMENTS_UNSUPPORTED",
            "PDF files containing embedded files or attachments are outside the supported extraction contract.",
        )
    if isinstance(root, dict) and "/Names" in root:
        names_obj = _resolve_pdf_obj(root.get("/Names"))
        if isinstance(names_obj, dict) and "/EmbeddedFiles" in names_obj:
            raise DocumentImportError(
                "PDF_ATTACHMENTS_UNSUPPORTED",
                "PDF files containing embedded files or attachments are outside the supported extraction contract.",
            )

    annotation_warning_pages: list[int] = []
    for page_idx, page in enumerate(pages):
        if cancel_check is not None and cancel_check():
            raise DocumentImportCancelledError("Operation cancelled.")
        if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
            raise DocumentImportError(
                "PROCESSING_TIMEOUT",
                "PDF processing exceeded the configured time budget.",
            )
        try:
            rotation = int(page.get("/Rotate", 0) or 0) % 360
        except Exception:
            rotation = 0
        if rotation != 0:
            raise DocumentImportError(
                "PDF_ROTATED_UNSUPPORTED",
                "PDF files with rotated pages are outside the supported linear-text extraction contract.",
            )

        annots_raw = page.get("/Annots")
        annots_obj = _resolve_pdf_obj(annots_raw) if annots_raw is not None else None
        if not isinstance(annots_obj, list):
            continue
        for annot_ref in annots_obj:
            annot = _resolve_pdf_obj(annot_ref)
            if not isinstance(annot, dict):
                continue
            subtype = str(annot.get("/Subtype", ""))
            if subtype == "/Widget":
                raise DocumentImportError(
                    "PDF_FORM_UNSUPPORTED",
                    "PDF files with interactive form fields (AcroForm/XFA) are outside the supported extraction contract.",
                )
            if subtype == "/FileAttachment":
                raise DocumentImportError(
                    "PDF_ATTACHMENTS_UNSUPPORTED",
                    "PDF files containing embedded files or attachments are outside the supported extraction contract.",
                )
            if subtype in _TEXT_ANNOTATION_SUBTYPES:
                contents = annot.get("/Contents")
                if contents is not None and str(contents).strip():
                    if page_idx not in annotation_warning_pages:
                        annotation_warning_pages.append(page_idx)

    warnings = tuple(
        DocumentWarning(
            code="PDF_UNEXAMINED_ANNOTATIONS",
            severity=WarningSeverity.BLOCKING,
            message=(
                f"Page {page_idx + 1} contains text-bearing PDF annotations outside "
                "the supported extraction contract; export is blocked."
            ),
            anchor=SourceAnchor(
                precision=AnchorPrecision.CONTAINER,
                page_index=page_idx,
                container_id=f"page:{page_idx + 1}",
            ),
        )
        for page_idx in annotation_warning_pages
    )
    return page_count, warnings


def _is_upright_horizontal_char(ch: dict[str, Any]) -> bool:
    """Return True only if the extracted character is upright and unrotated."""
    if not bool(ch.get("upright", True)):
        return False
    matrix = ch.get("matrix")
    if isinstance(matrix, (tuple, list)) and len(matrix) >= 4:
        a, b, c, d = float(matrix[0]), float(matrix[1]), float(matrix[2]), float(matrix[3])
        if a <= 0.0 or d <= 0.0 or abs(b) > 1e-3 or abs(c) > 1e-3:
            return False
    return True


def _detect_multi_column_page(
    page: Any,
    cfg: PdfGeometryConfig,
) -> bool:
    """Detect aligned horizontal gutters across multiple rows indicative of multi-column text."""
    words = page.extract_words(
        x_tolerance=cfg.x_tolerance_pt,
        y_tolerance=cfg.y_tolerance_pt,
    )
    if len(words) < 4:
        return False

    sorted_words = sorted(words, key=lambda w: (float(w["top"]), float(w["x0"])))
    rows: list[list[dict[str, Any]]] = []
    for word in sorted_words:
        w_top = float(word["top"])
        if rows and abs(w_top - float(rows[-1][0]["top"])) <= cfg.y_tolerance_pt:
            rows[-1].append(word)
        else:
            rows.append([word])

    heights = [
        max(1.0, float(w["bottom"]) - float(w["top"]))
        for w in sorted_words
    ]
    median_h = median(heights) if heights else 11.0
    min_gutter = max(cfg.multi_col_min_gutter_pt, cfg.multi_col_min_gutter_font_ratio * median_h)

    row_gutters: list[list[tuple[float, float]]] = []
    for row in rows:
        if len(row) < 2:
            continue
        row.sort(key=lambda w: float(w["x0"]))
        row_start = float(row[0]["x0"])
        row_end = float(row[-1]["x1"])
        gutters: list[tuple[float, float]] = []
        for idx in range(len(row) - 1):
            gap_left = float(row[idx]["x1"])
            gap_right = float(row[idx + 1]["x0"])
            gap_width = gap_right - gap_left
            left_span = gap_left - row_start
            right_span = row_end - gap_right
            if (
                gap_width >= min_gutter
                and left_span >= cfg.multi_col_min_side_width_pt
                and right_span >= cfg.multi_col_min_side_width_pt
            ):
                gutters.append((gap_left, gap_right))
        if gutters:
            row_gutters.append(gutters)

    if len(row_gutters) < cfg.multi_col_min_aligned_rows:
        return False

    # Check whether any candidate gutter interval aligns across >= min_aligned_rows rows.
    min_overlap = min_gutter * 0.5
    candidates = [interval for row_g in row_gutters for interval in row_g]
    for cand_left, cand_right in candidates:
        aligned = 0
        for row_g in row_gutters:
            if any(
                min(cand_right, g_right) - max(cand_left, g_left) >= min_overlap
                for g_left, g_right in row_g
            ):
                aligned += 1
        if aligned >= cfg.multi_col_min_aligned_rows:
            return True
    return False


def _compute_first_token_widths(raw_line: dict[str, Any], clean_text: str) -> tuple[float, float]:
    """Measure the first whitespace-delimited word and pre-hyphen segment width in points."""
    line_width = max(0.0, float(raw_line["x1"]) - float(raw_line["x0"]))
    chars = raw_line.get("chars")
    if isinstance(chars, list) and chars:
        non_ws: list[dict[str, Any]] = []
        started = False
        for ch in chars:
            ch_txt = str(ch.get("text", ""))
            if not ch_txt or ch_txt in ("\r", "\n"):
                continue
            if ch_txt.isspace():
                if started:
                    break
                continue
            started = True
            non_ws.append(ch)
        if non_ws:
            start_x0 = float(non_ws[0]["x0"])
            first_word_width = max(0.0, float(non_ws[-1]["x1"]) - start_x0)
            first_hyphen_width = first_word_width
            for ch in non_ws:
                if str(ch.get("text", "")) == "-":
                    first_hyphen_width = max(0.0, float(ch["x1"]) - start_x0)
                    break
            return first_word_width, first_hyphen_width

    # Fallback approximation if char list is unavailable.
    avg_char_w = line_width / max(len(clean_text), 1)
    first_word = clean_text.split()[0] if clean_text.split() else clean_text
    first_word_w = len(first_word) * avg_char_w
    dash_idx = first_word.find("-")
    first_hyphen_w = (dash_idx + 1) * avg_char_w if dash_idx != -1 else first_word_w
    return first_word_w, first_hyphen_w


def _clean_line_text(raw_text: str) -> str:
    return raw_text.replace("\r", " ").replace("\n", " ").strip()


def _extract_page_lines(
    page: Any,
    page_index: int,
    cfg: PdfGeometryConfig,
) -> list[_PdfLine]:
    raw_lines = page.extract_text_lines(
        x_tolerance=cfg.x_tolerance_pt,
        y_tolerance=cfg.y_tolerance_pt,
    )
    cleaned: list[tuple[float, float, float, float, str, float, float]] = []
    for raw in raw_lines:
        text = _clean_line_text(str(raw.get("text", "")))
        if not text:
            continue
        x0 = float(raw["x0"])
        top = float(raw["top"])
        x1 = float(raw["x1"])
        bottom = float(raw["bottom"])
        first_word_w, first_hyphen_w = _compute_first_token_widths(raw, text)
        cleaned.append((top, x0, x1, bottom, text, first_word_w, first_hyphen_w))

    cleaned.sort(key=lambda item: (item[0], item[1]))
    lines: list[_PdfLine] = []
    for idx, (top, x0, x1, bottom, text, fw_w, fh_w) in enumerate(cleaned):
        lines.append(
            _PdfLine(
                page_index=page_index,
                line_index=idx,
                text=text,
                x0=x0,
                top=top,
                x1=x1,
                bottom=bottom,
                height=max(1.0, bottom - top),
                first_word_width=fw_w,
                first_hyphen_width=fh_w,
            )
        )
    return lines


def _is_bullet_start(text: str) -> bool:
    return text.startswith(_BULLET_PREFIXES)


def _is_hyphen_continuation(prev_text: str, curr_text: str) -> bool:
    return (
        prev_text.endswith("-")
        and len(prev_text) >= 2
        and (not prev_text[-2].isspace())
        and bool(curr_text)
        and curr_text[0].isalnum()
    )


def _passes_line_compatibility(
    prev: _PdfLine,
    curr: _PdfLine,
    block_left: float,
    cfg: PdfGeometryConfig,
) -> bool:
    h_max = max(prev.height, curr.height, 1.0)
    if abs(prev.height - curr.height) / h_max > cfg.max_font_height_diff_ratio:
        return False

    h_avg = max((prev.height + curr.height) / 2.0, 1.0)
    gap = curr.top - prev.bottom
    step = curr.top - prev.top
    if gap < cfg.min_wrap_vertical_gap_ratio * h_avg:
        return False
    if gap > cfg.max_wrap_vertical_gap_ratio * h_avg:
        return False
    if step > cfg.max_wrap_line_step_ratio * h_avg:
        return False

    same_left = abs(curr.x0 - prev.x0) <= cfg.max_left_margin_delta_pt
    hanging_or_first_line_indent = (
        0.0 < (prev.x0 - curr.x0) <= cfg.max_first_line_indent_pt
        and abs(curr.x0 - block_left) <= cfg.max_left_margin_delta_pt
    )
    if not (same_left or hanging_or_first_line_indent):
        return False

    if _is_bullet_start(curr.text):
        return False

    return True


def _should_soft_join(
    prev: _PdfLine,
    curr: _PdfLine,
    block_left: float,
    block_right: float,
    cfg: PdfGeometryConfig,
) -> tuple[bool, bool, bool]:
    """Return `(should_join, is_hyphen_wrap, compatible_geometry)`."""
    compatible = _passes_line_compatibility(prev, curr, block_left, cfg)
    is_hyphen = _is_hyphen_continuation(prev.text, curr.text)
    if not compatible:
        return False, is_hyphen, False

    line_span = max(block_right - block_left, 1.0)
    fill_ratio = (prev.x1 - block_left) / line_span
    remaining_width = block_right - prev.x1

    h_avg = max((prev.height + curr.height) / 2.0, 1.0)
    if is_hyphen:
        space_width = 0.0
        next_token_width = curr.first_hyphen_width
    else:
        space_width = 0.28 * h_avg
        next_token_width = curr.first_word_width

    fills_margin = fill_ratio >= cfg.min_wrap_line_fill_ratio
    token_would_overflow = (
        remaining_width <= next_token_width + space_width + cfg.wrap_overflow_tolerance_pt
    )
    return (fills_margin and token_would_overflow), is_hyphen, True


def _compute_block_edges(lines: list[_PdfLine], page_width: float, cfg: PdfGeometryConfig) -> tuple[float, float]:
    page_min_x0 = min(ln.x0 for ln in lines)
    page_max_x1 = max(ln.x1 for ln in lines)
    if (page_max_x1 - page_min_x0) >= cfg.min_prose_span_page_ratio * page_width:
        block_right = page_max_x1
    else:
        block_right = min(
            page_width - 18.0,
            max(page_max_x1, page_width - min(page_min_x0, 90.0)),
        )
    return page_min_x0, block_right


def _build_page_units(
    lines: list[_PdfLine],
    page_index: int,
    page_width: float,
    cfg: PdfGeometryConfig,
) -> tuple[list[TextUnit], list[DocumentWarning]]:
    """Group extracted visual lines on one page into logical PARAGRAPH TextUnits."""
    if not lines:
        return [], []

    block_left, block_right = _compute_block_edges(lines, page_width, cfg)
    units: list[TextUnit] = []
    warnings: list[DocumentWarning] = []

    current_lines: list[_PdfLine] = [lines[0]]
    current_text = lines[0].text
    current_joins: list[SoftJoin] = []

    def flush_group(local_idx: int) -> None:
        unit_id = f"p{page_index}_u{local_idx}"
        anchors = tuple(
            SourceAnchor(
                precision=AnchorPrecision.REGION,
                page_index=page_index,
                line_index=ln.line_index,
                bbox=(
                    round(ln.x0, 2),
                    round(ln.top, 2),
                    round(ln.x1, 2),
                    round(ln.bottom, 2),
                ),
                container_id=f"page:{page_index + 1}",
            )
            for ln in current_lines
        )
        units.append(
            TextUnit(
                unit_id=unit_id,
                kind=UnitKind.PARAGRAPH,
                text=current_text,
                anchors=anchors,
                soft_joins=tuple(current_joins),
            )
        )

    for nxt in lines[1:]:
        prev = current_lines[-1]
        should_join, is_hyphen, compatible = _should_soft_join(
            prev, nxt, block_left, block_right, cfg
        )
        if should_join:
            join_offset = len(current_text)
            if is_hyphen:
                current_text = current_text + nxt.text
                current_joins.append(
                    SoftJoin(offset=join_offset, reason="hyphen_wrap_continuation")
                )
            else:
                current_text = current_text + " " + nxt.text
                current_joins.append(
                    SoftJoin(offset=join_offset, reason="visual_line_wrap")
                )
            current_lines.append(nxt)
            continue

        if is_hyphen and compatible:
            warnings.append(
                DocumentWarning(
                    code="PDF_UNCERTAIN_LINE_SPLIT",
                    severity=WarningSeverity.BLOCKING,
                    message=(
                        f"Page {page_index + 1} has an ambiguous hyphenated line break "
                        "whose continuation could not be reliably confirmed; export is blocked."
                    ),
                    unit_id=f"p{page_index}_u{len(units)}",
                    anchor=SourceAnchor(
                        precision=AnchorPrecision.REGION,
                        page_index=page_index,
                        line_index=prev.line_index,
                        bbox=(
                            round(prev.x0, 2),
                            round(prev.top, 2),
                            round(prev.x1, 2),
                            round(prev.bottom, 2),
                        ),
                        container_id=f"page:{page_index + 1}",
                    ),
                )
            )

        flush_group(len(units))
        current_lines = [nxt]
        current_text = nxt.text
        current_joins = []

    flush_group(len(units))
    return units, warnings


def import_pdf_bytes(
    raw_bytes: bytes,
    *,
    generation: int = 1,
    max_bytes: int = DEFAULT_MAX_PDF_BYTES,
    max_pages: int = DEFAULT_MAX_PDF_PAGES,
    max_objects: int = DEFAULT_MAX_PDF_OBJECTS,
    max_chars: int = DEFAULT_MAX_PDF_CHARS,
    max_units: int = DEFAULT_MAX_PDF_UNITS,
    geometry: PdfGeometryConfig = DEFAULT_PDF_GEOMETRY,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
    extra_warnings: tuple[DocumentWarning, ...] = (),
) -> NormalizedDocument:
    """Validate and normalize an ordinary upright single-column PDF into NormalizedDocument."""
    if not isinstance(raw_bytes, (bytes, bytearray)):
        raise DocumentImportError(
            "INVALID_INPUT_TYPE",
            "PDF adapter requires raw byte input.",
        )
    data = bytes(raw_bytes)
    if len(data) > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"PDF file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )

    if cancel_check is not None and cancel_check():
        raise DocumentImportCancelledError("Operation cancelled.")
    if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
        raise DocumentImportError(
            "PROCESSING_TIMEOUT",
            "PDF processing exceeded the configured time budget.",
        )

    page_count, preflight_warnings = _inspect_pypdf_eligibility(
        data,
        max_pages=max_pages,
        max_objects=max_objects,
        cancel_check=cancel_check,
        deadline_monotonic=deadline_monotonic,
    )

    units: list[TextUnit] = []
    boundaries: list[StructuralBoundary] = []
    warnings: list[DocumentWarning] = [*extra_warnings, *preflight_warnings]

    total_non_ws_chars = 0
    total_images = 0
    total_chars_accum = 0
    image_only_pages: list[int] = []
    pages_with_images_and_text: list[int] = []
    last_unit_id: str | None = None
    last_unit_page: int | None = None

    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) != page_count:
                page_count = len(pdf.pages)
            if page_count == 0:
                raise DocumentImportError(
                    "PDF_EMPTY",
                    "The selected PDF contains no pages.",
                )

            for page_idx, page in enumerate(pdf.pages):
                if cancel_check is not None and cancel_check():
                    raise DocumentImportCancelledError("Operation cancelled.")
                if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
                    raise DocumentImportError(
                        "PROCESSING_TIMEOUT",
                        "PDF processing exceeded the configured time budget.",
                    )

                try:
                    chars = page.chars
                    images = page.images
                    non_ws_chars = [
                        ch for ch in chars if not str(ch.get("text", "")).isspace()
                    ]
                    if any(not _is_upright_horizontal_char(ch) for ch in non_ws_chars):
                        raise DocumentImportError(
                            "PDF_ROTATED_UNSUPPORTED",
                            "PDF files containing rotated or non-upright text are outside the supported extraction contract.",
                        )

                    total_non_ws_chars += len(non_ws_chars)
                    total_images += len(images)

                    if len(non_ws_chars) == 0:
                        if len(images) > 0:
                            image_only_pages.append(page_idx)
                        continue

                    if len(images) > 0:
                        pages_with_images_and_text.append(page_idx)

                    if _detect_multi_column_page(page, geometry):
                        raise DocumentImportError(
                            "PDF_UNCERTAIN_READING_ORDER",
                            "Multi-column or uncertain reading-order PDF layout detected; only ordinary single-column linear PDFs are supported.",
                        )

                    page_lines = _extract_page_lines(page, page_idx, geometry)
                    if not page_lines:
                        continue

                    page_units, page_warnings = _build_page_units(
                        page_lines,
                        page_idx,
                        float(page.width),
                        geometry,
                    )
                    warnings.extend(page_warnings)

                    for unit in page_units:
                        if len(units) + 1 > max_units:
                            raise DocumentImportError(
                                "TOO_MANY_UNITS",
                                f"PDF exceeds the maximum admitted logical unit limit ({max_units:,} units).",
                            )
                        total_chars_accum += len(unit.text)
                        if total_chars_accum > max_chars:
                            raise DocumentImportError(
                                "INPUT_TOO_LARGE",
                                f"PDF extracted text exceeds the maximum admitted character limit ({max_chars:,} characters).",
                            )

                        if last_unit_id is not None:
                            bkind = (
                                BoundaryKind.PAGE_BREAK
                                if last_unit_page != page_idx
                                else BoundaryKind.PARAGRAPH_BREAK
                            )
                            boundaries.append(
                                StructuralBoundary(
                                    after_unit_id=last_unit_id,
                                    before_unit_id=unit.unit_id,
                                    kind=bkind,
                                )
                            )

                        units.append(unit)
                        last_unit_id = unit.unit_id
                        last_unit_page = page_idx
                finally:
                    flush = getattr(page, "flush_cache", None)
                    if callable(flush):
                        flush()
    except (DocumentImportError, DocumentImportCancelledError):
        raise
    except Exception as exc:
        raise DocumentImportError(
            "PDF_MALFORMED",
            "The selected PDF file could not be extracted cleanly and may be corrupted or unsupported.",
        ) from exc

    if total_non_ws_chars == 0 or not units:
        if total_images > 0:
            raise DocumentImportError(
                "PDF_IMAGE_ONLY",
                "This PDF appears to be scanned or image-only (no machine-readable text layer). OCR is intentionally out of scope.",
            )
        raise DocumentImportError(
            "PDF_EMPTY_TEXT",
            "The selected PDF contains no extractable machine-readable text.",
        )

    for img_page_idx in image_only_pages:
        warnings.append(
            DocumentWarning(
                code="PDF_IMAGE_ONLY_PAGE",
                severity=WarningSeverity.BLOCKING,
                message=(
                    f"Page {img_page_idx + 1} contains image content with no extractable "
                    "text layer; OCR is out of scope, so export is blocked."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    page_index=img_page_idx,
                    container_id=f"page:{img_page_idx + 1}",
                ),
            )
        )

    if pages_with_images_and_text:
        page_nums = ", ".join(str(p + 1) for p in pages_with_images_and_text)
        warnings.append(
            DocumentWarning(
                code="PDF_EMBEDDED_IMAGES_NOT_INSPECTED",
                severity=WarningSeverity.BLOCKING,
                message=(
                    f"Embedded images on page(s) {page_nums} are not inspected because "
                    "OCR is out of scope."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    page_index=pages_with_images_and_text[0],
                    container_id=f"page:{pages_with_images_and_text[0] + 1}",
                ),
            )
        )

    return NormalizedDocument(
        generation=generation,
        source_format=DocumentFormat.PDF,
        adapter_name=PDF_ADAPTER_NAME,
        adapter_version=PDF_ADAPTER_VERSION,
        units=tuple(units),
        boundaries=tuple(boundaries),
        relationships=(),
        warnings=tuple(warnings),
    )


def import_pdf_file(
    path: Path,
    *,
    generation: int = 1,
    max_bytes: int = DEFAULT_MAX_PDF_BYTES,
    max_pages: int = DEFAULT_MAX_PDF_PAGES,
    max_objects: int = DEFAULT_MAX_PDF_OBJECTS,
    max_chars: int = DEFAULT_MAX_PDF_CHARS,
    max_units: int = DEFAULT_MAX_PDF_UNITS,
    geometry: PdfGeometryConfig = DEFAULT_PDF_GEOMETRY,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
    extra_warnings: tuple[DocumentWarning, ...] = (),
) -> NormalizedDocument:
    """Read a user-selected PDF file read-only without modifying it."""
    return import_pdf_bytes(
        read_pdf_file_bytes(path, max_bytes=max_bytes),
        generation=generation,
        max_bytes=max_bytes,
        max_pages=max_pages,
        max_objects=max_objects,
        max_chars=max_chars,
        max_units=max_units,
        geometry=geometry,
        cancel_check=cancel_check,
        deadline_monotonic=deadline_monotonic,
        extra_warnings=extra_warnings,
    )


def read_pdf_file_bytes(path: Path, *, max_bytes: int = DEFAULT_MAX_PDF_BYTES) -> bytes:
    """Capture one bounded snapshot for analysis and the original-page viewer."""
    if not isinstance(path, Path):
        path = Path(path)

    try:
        stat = path.stat()
    except OSError as exc:
        raise DocumentImportError(
            "FILE_READ_ERROR",
            "Unable to inspect the selected PDF file.",
        ) from exc

    if not path.is_file():
        raise DocumentImportError(
            "FILE_NOT_FOUND",
            "The selected PDF file could not be opened.",
        )

    if stat.st_size > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"PDF file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )

    try:
        with path.open("rb") as handle:
            raw_bytes = handle.read(max_bytes + 1)
    except OSError as exc:
        raise DocumentImportError(
            "FILE_READ_ERROR",
            "Unable to read the selected PDF file.",
        ) from exc

    if len(raw_bytes) > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"PDF file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )

    return raw_bytes
