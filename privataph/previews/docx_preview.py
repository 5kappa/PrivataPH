"""Original-page previews: Word conversion for DOCX, direct snapshots for PDF.

The returned PDF contains original content. It is never an exporter input.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import base64
import io
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time
import zipfile
from typing import Callable, Sequence

from privataph.documents.models import DocumentFormat, NormalizedDocument, UnitKind
from privataph.engine.models import Finding, codepoint_to_utf16_offset
from privataph.previews.pdf_highlights import PdfHighlightMapping, map_pdf_findings


class PreviewError(RuntimeError):
    """Safe preview failure without document text, paths, or COM diagnostics."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class DocxPreview:
    """Session PDF shared by both viewers; name retained for existing callers."""
    pdf_bytes: bytes = field(repr=False)
    page_count: int
    mapped_ids: tuple[str, ...]
    unmapped_ids: tuple[str, ...]
    pdf_mapping: PdfHighlightMapping | None = field(default=None, repr=False)
    finding_pages: tuple[tuple[str, int], ...] = ()


_HELPER = Path(__file__).with_name("word_preview.ps1")
_MESSAGES = {
    "WORD_UNAVAILABLE": "Desktop Word is unavailable for the original-page preview.",
    "PREVIEW_CANCELLED": "Original-page preview was cancelled.",
    "PREVIEW_TIMEOUT": "Original-page preparation exceeded its time limit.",
    "PREVIEW_UNSUPPORTED": "This document cannot use the original-page preview.",
    "PREVIEW_CONVERSION_FAILED": "Original-page conversion failed; extracted text remains available.",
    "PREVIEW_CLEANUP_FAILED": "Original-page preview cleanup could not be confirmed.",
}


def _fail(code: str) -> PreviewError:
    return PreviewError(code, _MESSAGES[code])


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _bookmark_table_paragraphs(
    source_bytes: bytes, findings: Sequence[Finding], table_shapes: list[list[int]],
) -> tuple[bytes, dict[str, str]]:
    """Preserve source cell identity across Word's adjacent-table merging."""
    from lxml import etree
    from privataph.documents.docx_adapter import DEFAULT_MAX_DOCX_EXPANDED_BYTES, DEFAULT_MAX_DOCX_ZIP_MEMBERS

    paragraph_ids = tuple(dict.fromkeys(f.unit_id.split("_l")[0] for f in findings if f.unit_id.startswith("t")))
    if not paragraph_ids:
        return source_bytes, {}
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    w = "{" + ns["w"] + "}"
    bookmarks: dict[str, str] = {}
    try:
        output = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as original:
            members = original.infolist()
            if (len(members) > DEFAULT_MAX_DOCX_ZIP_MEMBERS
                    or sum(item.file_size for item in members) > DEFAULT_MAX_DOCX_EXPANDED_BYTES):
                raise _fail("PREVIEW_UNSUPPORTED")
            part = next(item for item in members if item.filename.lower() == "word/document.xml")
            root = etree.fromstring(original.read(part), etree.XMLParser(resolve_entities=False, no_network=True))
            if root.getroottree().docinfo.doctype:
                raise _fail("PREVIEW_UNSUPPORTED")
            tables = root.findall("./w:body/w:tbl", ns)
            rows = [[row for row in table.findall(w + "tr") if row.findall(w + "tc")] for table in tables]
            if [[len(row.findall(w + "tc")) for row in table_rows] for table_rows in rows] != table_shapes:
                raise _fail("PREVIEW_UNSUPPORTED")
            markers = root.findall(".//w:bookmarkStart", ns) + root.findall(".//w:bookmarkEnd", ns)
            used_ids = {int(node.get(w + "id")) for node in markers}
            used_names = {node.get(w + "name", "").casefold() for node in markers}
            index = 0
            for unit_id in paragraph_ids:
                ti, ri, ci, pi = (int(part[1:]) for part in unit_id.split("_"))
                paragraph = rows[ti][ri].findall(w + "tc")[ci].findall(w + "p")[pi]
                while index in used_ids or ("PrivataPH_preview_" + str(index)).casefold() in used_names:
                    index += 1
                name = "PrivataPH_preview_" + str(index)
                start = etree.Element(w + "bookmarkStart", {w + "id": str(index), w + "name": name})
                end = etree.Element(w + "bookmarkEnd", {w + "id": str(index)})
                paragraph.insert(1 if len(paragraph) and paragraph[0].tag == w + "pPr" else 0, start)
                paragraph.append(end)
                bookmarks[unit_id] = name
                index += 1
            xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            if sum(item.file_size for item in members) - part.file_size + len(xml) > DEFAULT_MAX_DOCX_EXPANDED_BYTES:
                raise _fail("PREVIEW_UNSUPPORTED")
            with zipfile.ZipFile(output, "w") as marked:
                for item in members:
                    marked.writestr(item, xml if item is part else original.read(item))
        return output.getvalue(), bookmarks
    except PreviewError:
        raise
    except Exception:
        raise _fail("PREVIEW_UNSUPPORTED") from None


def render_docx_page(preview: DocxPreview, page_index: int) -> str:
    """Render one bounded page in memory; callers retain only the displayed image."""
    import pdfplumber

    if type(page_index) is not int or not 0 <= page_index < preview.page_count:
        raise _fail("PREVIEW_UNSUPPORTED")
    try:
        with pdfplumber.open(io.BytesIO(preview.pdf_bytes)) as pdf:
            if len(pdf.pages) != preview.page_count:
                raise _fail("PREVIEW_CONVERSION_FAILED")
            page = pdf.pages[page_index]
            if not all(math.isfinite(x) and x > 0 for x in (page.width, page.height)):
                raise _fail("PREVIEW_UNSUPPORTED")
            scale = min(1000 / page.width, 4096 / page.height,
                        math.sqrt(4_000_000 / (page.width * page.height)))
            page_image = page.to_image(resolution=72 * scale)
            try:
                if preview.pdf_mapping is not None:
                    page_image.draw_rects(
                        [rect.bbox for rect in preview.pdf_mapping.rectangles if rect.page_index == page_index],
                        fill=(255, 255, 0, 80), stroke_width=0,
                    )
                with io.BytesIO() as output:
                    page_image.annotated.save(output, format="PNG")
                    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")
            finally:
                page_image.annotated.close()
                page_image.original.close()
    except PreviewError:
        raise
    except Exception:
        raise _fail("PREVIEW_CONVERSION_FAILED") from None


def prepare_pdf_preview(
    source_bytes: bytes,
    findings: Sequence[Finding],
    *,
    document: NormalizedDocument,
    max_pages: int = 50,
    cancel_check: Callable[[], bool] | None = None,
    timeout_seconds: float = 30,
) -> DocxPreview:
    """Use an admitted PDF unchanged and prepare verified PNG highlight geometry."""
    from pypdf import PdfReader

    deadline = time.monotonic() + timeout_seconds

    def check_active():
        if cancel_check and cancel_check():
            raise _fail("PREVIEW_CANCELLED")
        if time.monotonic() >= deadline:
            raise _fail("PREVIEW_TIMEOUT")

    try:
        check_active()
        page_count = len(PdfReader(io.BytesIO(source_bytes)).pages)
        if not 0 < page_count <= max_pages:
            raise _fail("PREVIEW_UNSUPPORTED")
        mapping = map_pdf_findings(source_bytes, document, findings, check_active=check_active)
        finding_pages = tuple(
            (f.finding_id, f.anchors[0].page_index) for f in findings
            if f.anchors and type(f.anchors[0].page_index) is int
            and 0 <= f.anchors[0].page_index < page_count
            and all(a.page_index == f.anchors[0].page_index for a in f.anchors)
        )
        return DocxPreview(source_bytes, page_count,
                           tuple(dict.fromkeys(rect.finding_id for rect in mapping.rectangles)), mapping.unmapped_ids,
                           mapping, finding_pages)
    except PreviewError:
        raise
    except Exception:
        raise PreviewError("PREVIEW_FAILED", "Original pages are unavailable; extracted text remains available.") from None


def convert_docx_preview(
    source_bytes: bytes,
    document: NormalizedDocument,
    findings: Sequence[Finding],
    *,
    cancel_check: Callable[[], bool] | None = None,
    timeout_seconds: float = 30,
    max_source_bytes: int = 5 * 1024 * 1024,
    max_pdf_bytes: int = 15 * 1024 * 1024,
    max_pages: int = 50,
) -> DocxPreview:
    """Convert once, return session-only bytes, and clean all operation-owned files."""
    if (document.source_format is not DocumentFormat.DOCX or document.has_blocking_warnings
            or not isinstance(source_bytes, bytes) or not 0 < len(source_bytes) <= max_source_bytes
            or len(document.units) > 10_000 or document.total_code_points > 500_000 or len(findings) > 5_000
            or not 0 < timeout_seconds <= 30 or max_pdf_bytes <= 0 or max_pages <= 0):
        raise _fail("PREVIEW_UNSUPPORTED")
    if cancel_check and cancel_check():
        raise _fail("PREVIEW_CANCELLED")
    if os.name != "nt":
        raise _fail("WORD_UNAVAILABLE")

    units = {u.unit_id: u for u in document.units}
    request = []
    for finding in findings:
        unit = units.get(finding.unit_id)
        if unit is None or not 0 <= finding.start < finding.end <= len(unit.text):
            raise _fail("PREVIEW_UNSUPPORTED")
        request.append({
            "id": finding.finding_id, "unit_id": unit.unit_id,
            "text": unit.text[finding.start:finding.end],
            "start": codepoint_to_utf16_offset(unit.text, finding.start),
            "end": codepoint_to_utf16_offset(unit.text, finding.end),
        })
    ids = [f.finding_id for f in findings]
    if len(set(ids)) != len(ids):
        raise _fail("PREVIEW_UNSUPPORTED")
    table_rows: dict[int, dict[int, int]] = {}
    for unit in document.units:
        if unit.kind is UnitKind.TABLE_CELL:
            table, row, column = (int(part[1:]) for part in unit.unit_id.split("_")[:3])
            rows = table_rows.setdefault(table, {})
            rows[row] = max(rows.get(row, 0), column + 1)
    shapes = []
    for table in range(max(table_rows, default=-1) + 1):
        rows = table_rows.get(table, {})
        shapes.append([rows.get(row, 0) for row in range(max(rows) + 1)] if rows else [])
    conversion_bytes, table_bookmarks = _bookmark_table_paragraphs(source_bytes, findings, shapes)
    if len(conversion_bytes) > max_source_bytes:
        raise _fail("PREVIEW_UNSUPPORTED")
    if cancel_check and cancel_check():
        raise _fail("PREVIEW_CANCELLED")

    powershell = Path(os.environ["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    proc = None
    root = None
    result = None
    error = None
    cleanup_ok = True
    try:
        with tempfile.TemporaryDirectory(prefix="privataph-preview-") as directory:
            root = Path(directory)
            try:
                (root / "source.docx").write_bytes(conversion_bytes)
                (root / "request.json").write_text(json.dumps({
                    "findings": request, "max_pages": max_pages, "table_bookmarks": table_bookmarks,
                    "units": {item["unit_id"]: units[item["unit_id"]].text for item in request},
                }), encoding="utf-8")
                command = [str(powershell), "-NoProfile", "-STA", "-File", str(_HELPER), "-Root", str(root)]
                try:
                    proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                            creationflags=subprocess.CREATE_NO_WINDOW)
                except OSError:
                    raise _fail("WORD_UNAVAILABLE") from None
                deadline = time.monotonic() + timeout_seconds
                while proc.poll() is None:
                    if cancel_check and cancel_check():
                        raise _fail("PREVIEW_CANCELLED")
                    if time.monotonic() >= deadline:
                        raise _fail("PREVIEW_TIMEOUT")
                    pdf_path = root / "preview.pdf"
                    if pdf_path.exists() and pdf_path.stat().st_size > max_pdf_bytes:
                        raise _fail("PREVIEW_UNSUPPORTED")
                    try:
                        proc.wait(timeout=0.05)
                    except subprocess.TimeoutExpired:
                        pass
                if cancel_check and cancel_check():
                    raise _fail("PREVIEW_CANCELLED")
                metadata = _read_json(root / "result.json")
                if not metadata.get("ok"):
                    code = metadata.get("code")
                    raise _fail(code if code in ("WORD_UNAVAILABLE", "PREVIEW_UNSUPPORTED") else "PREVIEW_CONVERSION_FAILED")
                mapped, unmapped = metadata["mapped_ids"], metadata["unmapped_ids"]
                finding_pages = metadata["finding_pages"]
                if (not isinstance(mapped, list) or not isinstance(unmapped, list)
                        or any(not isinstance(i, str) for i in mapped + unmapped)
                        or len(mapped + unmapped) != len(ids) or set(mapped + unmapped) != set(ids)
                        or not metadata.get("settings_restored")
                        or type(metadata["pages"]) is not int or not 0 < metadata["pages"] <= max_pages):
                    raise _fail("PREVIEW_CONVERSION_FAILED")
                if (not isinstance(finding_pages, dict)
                        or not set(finding_pages).issubset(mapped)
                        or any(type(page) is not int or not 0 <= page < metadata["pages"]
                               for page in finding_pages.values())):
                    raise _fail("PREVIEW_CONVERSION_FAILED")
                with (root / "preview.pdf").open("rb") as handle:
                    pdf = handle.read(max_pdf_bytes + 1)
                if not pdf.startswith(b"%PDF-") or len(pdf) > max_pdf_bytes:
                    raise _fail("PREVIEW_UNSUPPORTED")
                result = DocxPreview(pdf, metadata["pages"], tuple(mapped), tuple(unmapped),
                                     finding_pages=tuple(finding_pages.items()))
            except PreviewError as exc:
                error = exc
            except Exception:
                error = _fail("PREVIEW_CONVERSION_FAILED")
            finally:
                if proc is not None and proc.poll() is None:
                    try:
                        proc.kill()  # Only this helper; Word termination requires verified ownership below.
                        proc.wait(timeout=5)
                    except Exception:
                        cleanup_ok = False
                if (root / "owner.json").exists():
                    try:
                        cleanup = subprocess.run(
                            [str(powershell), "-NoProfile", "-STA", "-File", str(_HELPER),
                             "-Root", str(root), "-CleanupOnly"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=10,
                        )
                        cleanup_ok = cleanup_ok and cleanup.returncode == 0 and _read_json(root / "cleanup.json").get("ok") is True
                    except Exception:
                        cleanup_ok = False
                elif error and error.code in ("PREVIEW_TIMEOUT", "PREVIEW_CANCELLED"):
                    # No owner handshake: do not guess which new Word process belongs to us.
                    cleanup_ok = False
    except Exception:
        cleanup_ok = False
    if not cleanup_ok or (root is not None and root.exists()):
        raise _fail("PREVIEW_CLEANUP_FAILED") from None
    if error:
        raise error from None
    if result is None:
        raise _fail("PREVIEW_CONVERSION_FAILED")
    return result
