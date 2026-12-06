"""Verified PDF finding geometry, kept out of recognition and sanitized exports."""
from __future__ import annotations

from dataclasses import dataclass
import io
import math
from typing import Callable, Sequence

import pdfplumber

from privataph.documents.models import AnchorPrecision, DocumentFormat, NormalizedDocument
from privataph.documents.pdf_adapter import (
    DEFAULT_PDF_GEOMETRY, _build_page_units, _clean_line_text, _extract_page_lines,
)
from privataph.engine.models import Finding


@dataclass(frozen=True)
class PdfHighlight:
    finding_id: str
    page_index: int
    bbox: tuple[float, float, float, float]


@dataclass(frozen=True)
class PdfHighlightMapping:
    rectangles: tuple[PdfHighlight, ...]
    unmapped_ids: tuple[str, ...]


def _box(char):
    box = tuple(float(char[key]) for key in ("x0", "top", "x1", "bottom"))
    if not all(math.isfinite(value) for value in box) or box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError("Invalid glyph geometry.")
    return box


def _line_maps(page, check_active):
    """Keep pdfplumber's offset map, including implicit spaces and expanded glyphs."""
    cfg = DEFAULT_PDF_GEOMETRY
    textmap = page.get_textmap(x_tolerance=cfg.x_tolerance_pt, y_tolerance=cfg.y_tolerance_pt)
    # The importer admits upright text; reordered render directions are not mapped.
    if "".join(letter for letter, _ in textmap.tuples) != textmap.as_string:
        return []
    groups = [[]]
    for offset, (letter, char) in enumerate(textmap.tuples):
        if offset % 1024 == 0:
            check_active()
        if len(letter) != 1:
            return []
        if letter == "\n":
            groups.append([])
        else:
            groups[-1].append((letter.replace("\r", " "), char))
    lines = []
    for group in groups:
        check_active()
        raw_text = "".join(letter for letter, _ in group)
        text = _clean_line_text(raw_text)
        if not text:
            continue
        start = len(raw_text) - len(raw_text.lstrip())
        glyphs = [char for _, char in group[start:start + len(text)]]
        try:
            boxes = [_box(char) for char in glyphs if char is not None]
            bbox = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                    max(b[2] for b in boxes), max(b[3] for b in boxes))
        except (KeyError, TypeError, ValueError, OverflowError):
            return []
        previous = None
        ordered = True
        for offset, char in enumerate(glyphs):
            if offset % 1024 == 0:
                check_active()
            if char is None or char is previous:
                continue
            if previous is not None and _box(char)[0] < _box(previous)[2] - 0.01:
                ordered = False
                break
            previous = char
        lines.append((text, bbox, glyphs if ordered else None))
    lines.sort(key=lambda line: (line[1][1], line[1][0]))
    return lines


def _span_box(glyphs, text, start, end):
    # A logical offset must not split an expanded glyph into partial highlights.
    if ((start > 0 and glyphs[start] is not None and glyphs[start] is glyphs[start - 1])
            or (end < len(glyphs) and glyphs[end - 1] is not None and glyphs[end - 1] is glyphs[end])):
        return None
    selected = []
    for index in range(start, end):
        char = glyphs[index]
        if char is None:
            if not text[index].isspace():
                return None
        else:
            selected.append(_box(char))
    if not selected:
        return None
    return (min(b[0] for b in selected), min(b[1] for b in selected),
            max(b[2] for b in selected), max(b[3] for b in selected))


def _unit_segments(unit, lines, canonical):
    """Translate verified visual lines into the importer's logical offset space."""
    segments = []
    offset = 0
    for index, anchor in enumerate(unit.anchors):
        if index:
            join = unit.soft_joins[index - 1]
            if join.offset != offset:
                return None
            if join.reason == "visual_line_wrap":
                offset += 1  # The importer inserts one space, with no printed glyph.
            elif join.reason != "hyphen_wrap_continuation":
                return None
        text, bbox, glyphs = lines[anchor.line_index]
        line = canonical[anchor.line_index]
        rounded = tuple(round(value, 2) for value in bbox)
        if (glyphs is None or text != line.text or rounded != anchor.bbox
                or rounded != tuple(round(value, 2) for value in (line.x0, line.top, line.x1, line.bottom))):
            return None
        segments.append((offset, text, glyphs))
        offset += len(text)
    return segments if offset == len(unit.text) else None


def map_pdf_findings(
    source_bytes: bytes,
    document: NormalizedDocument,
    findings: Sequence[Finding],
    *,
    check_active: Callable[[], None],
) -> PdfHighlightMapping:
    """Map verified line spans from an admitted snapshot; uncertain findings stay unmapped."""
    units = {unit.unit_id: unit for unit in document.units}
    pending = {}
    if document.source_format is DocumentFormat.PDF:
        for finding in findings:
            unit = units.get(finding.unit_id)
            if unit is None or not unit.anchors:
                continue
            anchor = unit.anchors[0]
            if (anchor.precision is not AnchorPrecision.REGION
                    or type(anchor.page_index) is not int or anchor.page_index < 0
                    or type(anchor.line_index) is not int or anchor.line_index < 0
                    or any(a.page_index != anchor.page_index for a in unit.anchors)
                    or type(finding.start) is not int or type(finding.end) is not int
                    or not 0 <= finding.start < finding.end <= len(unit.text)):
                continue
            pending.setdefault(anchor.page_index, []).append((finding, unit))
    rectangles = {}
    check_active()
    if pending:
        with pdfplumber.open(io.BytesIO(source_bytes)) as pdf:
            for page_index, requests in pending.items():
                check_active()
                if page_index >= len(pdf.pages):
                    continue
                page = pdf.pages[page_index]
                try:
                    lines = _line_maps(page, check_active)
                    if not lines:
                        continue
                    canonical = _extract_page_lines(page, page_index, DEFAULT_PDF_GEOMETRY)
                    if len(lines) != len(canonical):
                        continue
                    rebuilt, _ = _build_page_units(canonical, page_index, float(page.width), DEFAULT_PDF_GEOMETRY)
                    rebuilt = {unit.unit_id: unit for unit in rebuilt}
                    segment_cache = {}
                    for finding, unit in requests:
                        check_active()
                        if unit.unit_id not in segment_cache:
                            segment_cache[unit.unit_id] = (
                                _unit_segments(unit, lines, canonical) if rebuilt.get(unit.unit_id) == unit else None
                            )
                        segments = segment_cache[unit.unit_id]
                        if segments is None:
                            continue
                        selected = []
                        complete = True
                        for offset, text, glyphs in segments:
                            check_active()
                            start = max(0, finding.start - offset)
                            end = min(len(text), finding.end - offset)
                            if start >= end:
                                continue
                            box = _span_box(glyphs, text, start, end)
                            viewport = page.cropbox
                            if (box is None or not (viewport[0] <= box[0] < box[2] <= viewport[2]
                                                    and viewport[1] <= box[1] < box[3] <= viewport[3])):
                                complete = False
                                break
                            selected.append(PdfHighlight(finding.finding_id, page_index, box))
                        if complete and selected:
                            rectangles[finding.finding_id] = tuple(selected)
                finally:
                    page.flush_cache()
    check_active()
    return PdfHighlightMapping(
        tuple(rect for f in findings for rect in rectangles.get(f.finding_id, ())),
        tuple(f.finding_id for f in findings if f.finding_id not in rectangles),
    )
