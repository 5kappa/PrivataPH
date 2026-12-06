"""Production DOCX ingestion adapter producing NormalizedDocument records.

Uses `docx2python` for body paragraph and ordinary non-nested table extraction,
entity-safe `lxml` + bounded ZIP inspection for out-of-scope OOXML coverage
checks, and exact `<w:r>` run-boundary reconstruction.

Zero dependency on `re`/`regex`, `automata`, `engine`, `catalog`, `reportlab`,
`ui`, or `bridge`.
"""

from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path
import time
from typing import Any, Callable
import zipfile
import zlib

from docx2python import docx2python
from lxml import etree

from privataph.documents.models import (
    AnchorPrecision,
    BoundaryKind,
    DocumentFormat,
    DocumentImportCancelledError,
    DocumentImportError,
    DocumentWarning,
    NormalizedDocument,
    RelationshipKind,
    SoftJoin,
    SourceAnchor,
    StructuralBoundary,
    TextUnit,
    UnitKind,
    UnitRelationship,
    WarningSeverity,
)

DOCX_ADAPTER_VERSION = "0.1.0"
DOCX_ADAPTER_NAME = "docx2python_lxml_adapter"

DEFAULT_MAX_DOCX_BYTES = 5 * 1024 * 1024
DEFAULT_MAX_DOCX_ZIP_MEMBERS = 500
DEFAULT_MAX_DOCX_EXPANDED_BYTES = 15 * 1024 * 1024
DEFAULT_MAX_DOCX_CHARS = 500_000
DEFAULT_MAX_DOCX_UNITS = 10_000

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_XML_NS = "http://www.w3.org/XML/1998/namespace"
_NS = {"w": _W_NS, "r": _R_NS, "a": _A_NS}

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_READ_CHUNK_BYTES = 64 * 1024


def _make_safe_xml_parser() -> etree.XMLParser:
    """Create a strict, entity-safe, network-free XML parser."""
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        dtd_validation=False,
        load_dtd=False,
        huge_tree=False,
    )


def _local_name(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _namespace_uri(tag: object) -> str:
    if not isinstance(tag, str) or not tag.startswith("{") or "}" not in tag:
        return ""
    return tag[1:].split("}", 1)[0]


def _check_budget(
    cancel_check: Callable[[], bool] | None,
    deadline_monotonic: float | None,
) -> None:
    if cancel_check is not None and cancel_check():
        raise DocumentImportCancelledError("Operation cancelled.")
    if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
        raise DocumentImportError(
            "PROCESSING_TIMEOUT",
            "DOCX processing exceeded the configured time budget.",
        )


@dataclass(frozen=True)
class _ExtractedParagraph:
    """Internal representation of one `<w:p>` element with run-merge offsets."""

    text: str
    run_boundaries: tuple[int, ...]


@dataclass(frozen=True)
class _BodyParagraphBlock:
    """Consecutive top-level `<w:p>` elements matching one docx2python paragraph block."""

    paragraphs: tuple[tuple[int, _ExtractedParagraph], ...]


@dataclass(frozen=True)
class _BodyTableBlock:
    """One top-level `<w:tbl>` element with row/cell/paragraph hierarchy."""

    table_index: int
    has_nested_table: bool
    rows: tuple[tuple[tuple[_ExtractedParagraph, ...], ...], ...]


def _extract_run_segments(r_elem: etree._Element) -> list[str]:
    """Extract logical characters from a single `<w:r>` element."""
    pieces: list[str] = []
    for child in r_elem:
        if _namespace_uri(child.tag) != _W_NS:
            continue
        lname = _local_name(child.tag)
        if lname in ("rPr", "drawing", "pict", "object", "fldChar", "instrText"):
            continue
        if lname in ("t", "delText"):
            if child.text:
                pieces.append(child.text)
        elif lname == "tab":
            pieces.append("\t")
        elif lname in ("br", "cr"):
            pieces.append("\n")
        elif lname == "noBreakHyphen":
            pieces.append("-")
    return pieces


def _extract_paragraph_segments(p_elem: etree._Element) -> _ExtractedParagraph:
    """Reconstruct paragraph logical text and exact `<w:r>` merge boundary offsets."""
    run_texts: list[str] = []

    def _walk(node: etree._Element) -> None:
        for child in node:
            ns = _namespace_uri(child.tag)
            lname = _local_name(child.tag)
            if ns == _W_NS:
                if lname in (
                    "pPr",
                    "del",
                    "moveFrom",
                    "drawing",
                    "pict",
                    "object",
                    "footnoteReference",
                    "endnoteReference",
                    "commentReference",
                    "bookmarkStart",
                    "bookmarkEnd",
                    "proofErr",
                ):
                    continue
                if lname == "r":
                    seg = "".join(_extract_run_segments(child))
                    if seg:
                        run_texts.append(seg)
                    continue
                if lname in ("hyperlink", "smartTag", "fldSimple", "ins", "moveTo"):
                    _walk(child)
                    continue
            _walk(child)

    _walk(p_elem)

    boundaries: list[int] = []
    pos = 0
    for idx, seg in enumerate(run_texts):
        if idx > 0:
            boundaries.append(pos)
        pos += len(seg)

    return _ExtractedParagraph(
        text="".join(run_texts),
        run_boundaries=tuple(boundaries),
    )


def _read_zip_parts_bounded(
    data: bytes,
    *,
    max_zip_members: int,
    max_expanded_bytes: int,
    cancel_check: Callable[[], bool] | None,
    deadline_monotonic: float | None,
) -> tuple[dict[str, bytes], dict[str, str]]:
    """Validate ZIP container and read all members within strict count/byte bounds."""
    if data.startswith(_OLE2_MAGIC):
        if (
            b"E\x00n\x00c\x00r\x00y\x00p\x00t\x00e\x00d\x00P\x00a\x00c\x00k\x00a\x00g\x00e" in data
            or b"E\x00n\x00c\x00r\x00y\x00p\x00t\x00i\x00o\x00n\x00I\x00n\x00f\x00o" in data
        ):
            raise DocumentImportError(
                "DOCX_ENCRYPTED",
                "Encrypted or password-protected DOCX files are not supported.",
            )
        if b"W\x00o\x00r\x00d\x00D\x00o\x00c\x00u\x00m\x00e\x00n\x00t" in data:
            raise DocumentImportError(
                "DOCX_LEGACY_DOC_UNSUPPORTED",
                "Legacy binary .doc files are not supported; only ordinary .docx files are accepted.",
            )
        raise DocumentImportError(
            "DOCX_MALFORMED",
            "The selected file is not a valid DOCX archive.",
        )

    try:
        zf = zipfile.ZipFile(io.BytesIO(data), "r")
    except (zipfile.BadZipFile, OSError, zlib.error) as exc:
        raise DocumentImportError(
            "DOCX_MALFORMED",
            "The selected DOCX file is corrupted or not a valid ZIP archive.",
        ) from exc

    parts_by_lower: dict[str, bytes] = {}
    original_names: dict[str, str] = {}

    with zf:
        infos = zf.infolist()
        if len(infos) > max_zip_members:
            raise DocumentImportError(
                "DOCX_TOO_MANY_MEMBERS",
                f"DOCX archive exceeds the maximum admitted ZIP member limit ({max_zip_members:,} entries).",
            )

        declared_total = 0
        for info in infos:
            if info.flag_bits & 0x1:
                raise DocumentImportError(
                    "DOCX_ENCRYPTED",
                    "Encrypted or password-protected DOCX archives are not supported.",
                )
            declared_total += max(0, int(info.file_size))
            if declared_total > max_expanded_bytes:
                raise DocumentImportError(
                    "DOCX_EXPANDED_TOO_LARGE",
                    f"DOCX expanded content exceeds the maximum admitted limit ({max_expanded_bytes:,} bytes).",
                )
            lower_name = info.filename.lower()
            if lower_name.endswith("vbaproject.bin") or "/vbaproject" in lower_name:
                raise DocumentImportError(
                    "DOCX_MACRO_UNSUPPORTED",
                    "Macro-enabled Word documents (.docm / VBA projects) are outside the supported extraction contract.",
                )

        actual_total = 0
        for info in infos:
            _check_budget(cancel_check, deadline_monotonic)
            try:
                with zf.open(info, "r") as member_stream:
                    chunks: list[bytes] = []
                    while True:
                        _check_budget(cancel_check, deadline_monotonic)
                        chunk = member_stream.read(_READ_CHUNK_BYTES)
                        if not chunk:
                            break
                        actual_total += len(chunk)
                        if actual_total > max_expanded_bytes:
                            raise DocumentImportError(
                                "DOCX_EXPANDED_TOO_LARGE",
                                f"DOCX expanded content exceeds the maximum admitted limit ({max_expanded_bytes:,} bytes).",
                            )
                        chunks.append(chunk)
                    raw_member = b"".join(chunks)
            except DocumentImportError:
                raise
            except DocumentImportCancelledError:
                raise
            except RuntimeError as exc:
                raise DocumentImportError(
                    "DOCX_ENCRYPTED",
                    "Encrypted or password-protected DOCX archives are not supported.",
                ) from exc
            except (zipfile.BadZipFile, zlib.error, OSError, EOFError) as exc:
                raise DocumentImportError(
                    "DOCX_MALFORMED",
                    "The selected DOCX archive contains corrupted or unreadable entries.",
                ) from exc

            lower_name = info.filename.lower()
            parts_by_lower[lower_name] = raw_member
            original_names[lower_name] = info.filename

    return parts_by_lower, original_names


def _parse_xml_part(raw_xml: bytes, parser: etree.XMLParser) -> etree._Element:
    try:
        return etree.fromstring(raw_xml, parser=parser)
    except (etree.XMLSyntaxError, ValueError) as exc:
        raise DocumentImportError(
            "DOCX_MALFORMED",
            "The selected DOCX contains malformed XML and cannot be processed safely.",
        ) from exc


def _has_nonempty_notes(
    root: etree._Element,
    elem_name: str,
) -> bool:
    """Return True if footnotes/endnotes XML has non-separator text content."""
    type_attr = f"{{{_W_NS}}}type"
    notes = root.xpath(f".//w:{elem_name}", namespaces=_NS)
    if not notes:
        return bool("".join(root.itertext()).strip())
    for note in notes:
        note_type = str(note.get(type_attr, "")).strip().lower()
        if note_type in ("separator", "continuationseparator", "continuationnotice"):
            continue
        if "".join(note.itertext()).strip():
            return True
    return False


def _inspect_ooxml_coverage(
    parts_by_lower: dict[str, bytes],
    original_names: dict[str, str],
) -> tuple[etree._Element, tuple[DocumentWarning, ...], bool, bool]:
    """Run entity-safe lxml coverage checks across OOXML parts and body XML."""
    if "word/document.xml" not in parts_by_lower:
        raise DocumentImportError(
            "DOCX_MALFORMED",
            "The selected DOCX is missing its main document body (word/document.xml).",
        )

    parser = _make_safe_xml_parser()

    if "[content_types].xml" in parts_by_lower:
        ct_root = _parse_xml_part(parts_by_lower["[content_types].xml"], parser)
        for elem in ct_root.iter():
            ctype = str(elem.get("ContentType", "")).lower()
            if "macroenabled" in ctype:
                raise DocumentImportError(
                    "DOCX_MACRO_UNSUPPORTED",
                    "Macro-enabled Word documents (.docm / VBA projects) are outside the supported extraction contract.",
                )

    doc_root = _parse_xml_part(parts_by_lower["word/document.xml"], parser)
    warnings: list[DocumentWarning] = []
    has_embedded_images = False
    distorts_docx2python = False

    # 1. Inspect external story parts (headers, footers, footnotes, endnotes, comments, media, embeddings).
    for lower_name in sorted(parts_by_lower):
        orig_name = original_names[lower_name]
        if lower_name.startswith("word/header") and lower_name.endswith(".xml"):
            root = _parse_xml_part(parts_by_lower[lower_name], parser)
            if "".join(root.itertext()).strip():
                warnings.append(
                    DocumentWarning(
                        code="DOCX_UNSUPPORTED_HEADER",
                        severity=WarningSeverity.BLOCKING,
                        message=(
                            "Document header contains text outside the supported body/table "
                            "extraction contract; export is blocked."
                        ),
                        anchor=SourceAnchor(
                            precision=AnchorPrecision.CONTAINER,
                            container_id=f"part:{orig_name}",
                        ),
                    )
                )
        elif lower_name.startswith("word/footer") and lower_name.endswith(".xml"):
            root = _parse_xml_part(parts_by_lower[lower_name], parser)
            if "".join(root.itertext()).strip():
                warnings.append(
                    DocumentWarning(
                        code="DOCX_UNSUPPORTED_FOOTER",
                        severity=WarningSeverity.BLOCKING,
                        message=(
                            "Document footer contains text outside the supported body/table "
                            "extraction contract; export is blocked."
                        ),
                        anchor=SourceAnchor(
                            precision=AnchorPrecision.CONTAINER,
                            container_id=f"part:{orig_name}",
                        ),
                    )
                )
        elif lower_name == "word/footnotes.xml":
            root = _parse_xml_part(parts_by_lower[lower_name], parser)
            if _has_nonempty_notes(root, "footnote"):
                distorts_docx2python = True
                warnings.append(
                    DocumentWarning(
                        code="DOCX_UNSUPPORTED_FOOTNOTES",
                        severity=WarningSeverity.BLOCKING,
                        message=(
                            "Document footnotes are outside the supported body/table "
                            "extraction contract; export is blocked."
                        ),
                        anchor=SourceAnchor(
                            precision=AnchorPrecision.CONTAINER,
                            container_id=f"part:{orig_name}",
                        ),
                    )
                )
        elif lower_name == "word/endnotes.xml":
            root = _parse_xml_part(parts_by_lower[lower_name], parser)
            if _has_nonempty_notes(root, "endnote"):
                distorts_docx2python = True
                warnings.append(
                    DocumentWarning(
                        code="DOCX_UNSUPPORTED_ENDNOTES",
                        severity=WarningSeverity.BLOCKING,
                        message=(
                            "Document endnotes are outside the supported body/table "
                            "extraction contract; export is blocked."
                        ),
                        anchor=SourceAnchor(
                            precision=AnchorPrecision.CONTAINER,
                            container_id=f"part:{orig_name}",
                        ),
                    )
                )
        elif lower_name == "word/comments.xml":
            root = _parse_xml_part(parts_by_lower[lower_name], parser)
            if "".join(root.itertext()).strip():
                warnings.append(
                    DocumentWarning(
                        code="DOCX_UNSUPPORTED_COMMENTS",
                        severity=WarningSeverity.BLOCKING,
                        message=(
                            "Document comments are outside the supported body/table "
                            "extraction contract; export is blocked."
                        ),
                        anchor=SourceAnchor(
                            precision=AnchorPrecision.CONTAINER,
                            container_id=f"part:{orig_name}",
                        ),
                    )
                )
        elif lower_name.startswith("word/embeddings/"):
            warnings.append(
                DocumentWarning(
                    code="DOCX_UNSUPPORTED_EMBEDDINGS",
                    severity=WarningSeverity.BLOCKING,
                    message=(
                        "Embedded files or OLE objects are outside the supported extraction "
                        "contract; export is blocked."
                    ),
                    anchor=SourceAnchor(
                        precision=AnchorPrecision.CONTAINER,
                        container_id=f"part:{orig_name}",
                    ),
                )
            )
        elif lower_name.startswith("word/media/"):
            has_embedded_images = True

    # 2. Inspect main body XML for unsupported structural constructs.
    if doc_root.xpath(".//w:tc//w:tbl", namespaces=_NS):
        distorts_docx2python = True
        warnings.append(
            DocumentWarning(
                code="DOCX_NESTED_TABLE",
                severity=WarningSeverity.BLOCKING,
                message=(
                    "Nested tables are outside the supported ordinary non-nested table "
                    "contract; export is blocked."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    container_id="body:nested_table",
                ),
            )
        )

    has_textbox = bool(
        doc_root.xpath(".//w:txbxContent", namespaces=_NS)
        or doc_root.xpath(".//*[local-name()='textbox']")
        or any(
            (el.text or "").strip()
            for el in doc_root.xpath(
                ".//*[local-name()='t' and namespace-uri()='http://schemas.openxmlformats.org/drawingml/2006/main']"
            )
        )
    )
    if has_textbox:
        distorts_docx2python = True
        warnings.append(
            DocumentWarning(
                code="DOCX_UNSUPPORTED_TEXTBOX",
                severity=WarningSeverity.BLOCKING,
                message=(
                    "Text boxes or shape-contained text are outside the supported body/table "
                    "extraction contract; export is blocked."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    container_id="body:textbox",
                ),
            )
        )

    if doc_root.xpath(".//w:ins | .//w:del | .//w:moveFrom | .//w:moveTo", namespaces=_NS):
        warnings.append(
            DocumentWarning(
                code="DOCX_TRACKED_CHANGES",
                severity=WarningSeverity.BLOCKING,
                message=(
                    "Tracked changes or revision markup were detected and are outside the "
                    "supported extraction contract; export is blocked."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    container_id="body:revisions",
                ),
            )
        )

    if doc_root.xpath(".//*[local-name()='OLEObject']") and not any(
        w.code == "DOCX_UNSUPPORTED_EMBEDDINGS" for w in warnings
    ):
        warnings.append(
            DocumentWarning(
                code="DOCX_UNSUPPORTED_EMBEDDINGS",
                severity=WarningSeverity.BLOCKING,
                message=(
                    "Embedded OLE objects are outside the supported extraction contract; "
                    "export is blocked."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    container_id="body:ole_object",
                ),
            )
        )

    if doc_root.xpath(".//w:ffData", namespaces=_NS):
        warnings.append(
            DocumentWarning(
                code="DOCX_UNSUPPORTED_FORM_FIELDS",
                severity=WarningSeverity.BLOCKING,
                message=(
                    "Legacy Word form fields are outside the supported extraction contract; "
                    "export is blocked."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    container_id="body:form_fields",
                ),
            )
        )

    sdt_elems = doc_root.xpath(".//w:sdt", namespaces=_NS)
    if any("".join(sdt.itertext()).strip() for sdt in sdt_elems):
        distorts_docx2python = True
        warnings.append(
            DocumentWarning(
                code="DOCX_UNSUPPORTED_CONTENT_CONTROLS",
                severity=WarningSeverity.BLOCKING,
                message=(
                    "Structured document tags (content controls) are outside the supported "
                    "body/table extraction contract; export is blocked."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    container_id="body:content_controls",
                ),
            )
        )

    # Check inline/floating drawings & VML pictures that are not pure textboxes.
    if doc_root.xpath(".//w:pict", namespaces=_NS):
        has_embedded_images = True
    else:
        for drawing in doc_root.xpath(".//w:drawing", namespaces=_NS):
            if not drawing.xpath(".//w:txbxContent", namespaces=_NS) and not drawing.xpath(
                ".//*[local-name()='textbox']"
            ):
                has_embedded_images = True
                break

    return doc_root, tuple(warnings), has_embedded_images, distorts_docx2python


def _parse_body_structure(
    doc_root: etree._Element,
) -> list[_BodyParagraphBlock | _BodyTableBlock]:
    """Parse top-level `<w:p>` and `<w:tbl>` children of `<w:body>` in document order."""
    body_elems = doc_root.xpath("./w:body", namespaces=_NS)
    if not body_elems:
        raise DocumentImportError(
            "DOCX_MALFORMED",
            "The selected DOCX is missing <w:body> inside word/document.xml.",
        )
    body = body_elems[0]

    blocks: list[_BodyParagraphBlock | _BodyTableBlock] = []
    pending_paras: list[tuple[int, _ExtractedParagraph]] = []
    para_idx = 0
    table_idx = 0

    def _flush_paras() -> None:
        nonlocal pending_paras
        if pending_paras:
            blocks.append(_BodyParagraphBlock(paragraphs=tuple(pending_paras)))
            pending_paras = []

    for child in body:
        if _namespace_uri(child.tag) != _W_NS:
            continue
        lname = _local_name(child.tag)
        if lname == "p":
            pending_paras.append((para_idx, _extract_paragraph_segments(child)))
            para_idx += 1
        elif lname == "tbl":
            _flush_paras()
            has_nested = bool(child.xpath(".//w:tc//w:tbl", namespaces=_NS))
            rows_out: list[tuple[tuple[_ExtractedParagraph, ...], ...]] = []
            for tr in child.xpath("./w:tr", namespaces=_NS):
                row_cells: list[tuple[_ExtractedParagraph, ...]] = []
                for tc in tr.xpath("./w:tc", namespaces=_NS):
                    cell_paras = [
                        _extract_paragraph_segments(p)
                        for p in tc.xpath("./w:p", namespaces=_NS)
                    ]
                    if not cell_paras:
                        cell_paras = [_ExtractedParagraph(text="", run_boundaries=())]
                    row_cells.append(tuple(cell_paras))
                if row_cells:
                    rows_out.append(tuple(row_cells))
            blocks.append(
                _BodyTableBlock(
                    table_index=table_idx,
                    has_nested_table=has_nested,
                    rows=tuple(rows_out),
                )
            )
            table_idx += 1

    _flush_paras()
    return blocks


def _build_docx2python_stream(
    raw_bytes: bytes,
    doc_root: etree._Element,
    parts_by_lower: dict[str, bytes],
) -> io.BytesIO:
    """Ensure `xmlns:r` is declared on `<w:document>` before invoking docx2python 3.7.2."""
    if doc_root.nsmap.get("r") is not None:
        return io.BytesIO(raw_bytes)

    patched_root = etree.fromstring(
        parts_by_lower["word/document.xml"],
        parser=_make_safe_xml_parser(),
    )
    nsmap = dict(patched_root.nsmap)
    nsmap["r"] = _R_NS
    rebuilt = etree.Element(patched_root.tag, attrib=patched_root.attrib, nsmap=nsmap)
    rebuilt.text = patched_root.text
    for child in patched_root:
        rebuilt.append(child)
    patched_doc_xml = etree.tostring(
        rebuilt,
        xml_declaration=True,
        encoding="UTF-8",
        standalone="yes",
    )

    out_buf = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zin,
        zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as zout,
    ):
        for info in zin.infolist():
            if info.filename.lower() == "word/document.xml":
                zout.writestr(info.filename, patched_doc_xml)
            else:
                zout.writestr(info.filename, zin.read(info.filename))
    out_buf.seek(0)
    return out_buf


def _extract_docx2python_body(
    raw_bytes: bytes,
    doc_root: etree._Element,
    parts_by_lower: dict[str, bytes],
) -> list[Any]:
    """Invoke docx2python on the validated archive and return `doc.body`."""
    stream = _build_docx2python_stream(raw_bytes, doc_root, parts_by_lower)
    try:
        with docx2python(stream, html=False) as doc:
            return list(doc.body)
    except Exception as exc:
        raise DocumentImportError(
            "DOCX_MALFORMED",
            "The selected DOCX file could not be extracted cleanly and may be corrupted or unsupported.",
        ) from exc


def _split_lines_with_soft_joins(
    text: str,
    run_boundaries: tuple[int, ...],
) -> list[tuple[str, tuple[SoftJoin, ...]]]:
    """Split `<w:br/>` line breaks while projecting run-merge SoftJoins per line."""
    if "\n" not in text:
        joins = tuple(
            SoftJoin(offset=pos, reason="xml_run_merge")
            for pos in run_boundaries
            if 0 < pos < len(text)
        )
        return [(text, joins)]

    segments: list[tuple[str, tuple[SoftJoin, ...]]] = []
    offset = 0
    for part in text.split("\n"):
        end = offset + len(part)
        joins = tuple(
            SoftJoin(offset=pos - offset, reason="xml_run_merge")
            for pos in run_boundaries
            if offset < pos < end
        )
        segments.append((part, joins))
        offset = end + 1
    return segments


def import_docx_bytes(
    raw_bytes: bytes,
    *,
    generation: int = 1,
    max_bytes: int = DEFAULT_MAX_DOCX_BYTES,
    max_zip_members: int = DEFAULT_MAX_DOCX_ZIP_MEMBERS,
    max_expanded_bytes: int = DEFAULT_MAX_DOCX_EXPANDED_BYTES,
    max_chars: int = DEFAULT_MAX_DOCX_CHARS,
    max_units: int = DEFAULT_MAX_DOCX_UNITS,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
    extra_warnings: tuple[DocumentWarning, ...] = (),
) -> NormalizedDocument:
    """Validate and normalize an ordinary DOCX file into NormalizedDocument."""
    if not isinstance(raw_bytes, (bytes, bytearray)):
        raise DocumentImportError(
            "INVALID_INPUT_TYPE",
            "DOCX adapter requires raw byte input.",
        )
    data = bytes(raw_bytes)
    if len(data) > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"DOCX file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )

    _check_budget(cancel_check, deadline_monotonic)

    parts_by_lower, original_names = _read_zip_parts_bounded(
        data,
        max_zip_members=max_zip_members,
        max_expanded_bytes=max_expanded_bytes,
        cancel_check=cancel_check,
        deadline_monotonic=deadline_monotonic,
    )

    doc_root, coverage_warnings, has_embedded_images, distorts_docx2python = (
        _inspect_ooxml_coverage(parts_by_lower, original_names)
    )
    body_blocks = _parse_body_structure(doc_root)
    d2p_body = _extract_docx2python_body(data, doc_root, parts_by_lower)

    can_use_d2p = (not distorts_docx2python) and (len(d2p_body) == len(body_blocks))

    units: list[TextUnit] = []
    boundaries: list[StructuralBoundary] = []
    relationships: list[UnitRelationship] = []

    total_chars = 0
    total_non_ws = 0
    last_unit_id: str | None = None
    last_kind: UnitKind | None = None
    last_table_idx: int | None = None
    last_row_id: str | None = None
    last_col_idx: int | None = None

    def _append_unit(
        unit: TextUnit,
        *,
        table_idx: int | None = None,
        line_cont: bool = False,
    ) -> None:
        nonlocal total_chars, total_non_ws
        nonlocal last_unit_id, last_kind, last_table_idx, last_row_id, last_col_idx

        _check_budget(cancel_check, deadline_monotonic)
        if len(units) + 1 > max_units:
            raise DocumentImportError(
                "TOO_MANY_UNITS",
                f"DOCX exceeds the maximum admitted logical unit limit ({max_units:,} units).",
            )
        total_chars += len(unit.text)
        if total_chars > max_chars:
            raise DocumentImportError(
                "INPUT_TOO_LARGE",
                f"DOCX extracted text exceeds the maximum admitted character limit ({max_chars:,} characters).",
            )
        if unit.text.strip():
            total_non_ws += sum(1 for ch in unit.text if not ch.isspace())

        if last_unit_id is not None:
            if line_cont:
                bkind = BoundaryKind.LINE_BREAK
            elif (
                unit.kind is UnitKind.TABLE_CELL
                and last_kind is UnitKind.TABLE_CELL
                and table_idx == last_table_idx
            ):
                if unit.table_row_id != last_row_id:
                    bkind = BoundaryKind.ROW_BREAK
                elif unit.table_col_index != last_col_idx:
                    bkind = BoundaryKind.CELL_BREAK
                else:
                    bkind = BoundaryKind.PARAGRAPH_BREAK
            else:
                bkind = BoundaryKind.PARAGRAPH_BREAK

            boundaries.append(
                StructuralBoundary(
                    after_unit_id=last_unit_id,
                    before_unit_id=unit.unit_id,
                    kind=bkind,
                )
            )

        units.append(unit)
        last_unit_id = unit.unit_id
        last_kind = unit.kind
        last_table_idx = table_idx
        last_row_id = unit.table_row_id
        last_col_idx = unit.table_col_index

    for block_idx, block in enumerate(body_blocks):
        _check_budget(cancel_check, deadline_monotonic)
        d2p_block = d2p_body[block_idx] if can_use_d2p else None

        if isinstance(block, _BodyParagraphBlock):
            d2p_paras: list[str] | None = None
            if (
                isinstance(d2p_block, list)
                and len(d2p_block) == 1
                and isinstance(d2p_block[0], list)
                and len(d2p_block[0]) == 1
                and isinstance(d2p_block[0][0], list)
                and len(d2p_block[0][0]) == len(block.paragraphs)
            ):
                d2p_paras = [str(item) for item in d2p_block[0][0]]

            for local_idx, (para_idx, xml_para) in enumerate(block.paragraphs):
                if d2p_paras is not None:
                    raw_text = d2p_paras[local_idx]
                    run_bounds = (
                        xml_para.run_boundaries
                        if raw_text == xml_para.text
                        else ()
                    )
                else:
                    raw_text = xml_para.text
                    run_bounds = xml_para.run_boundaries

                if raw_text == "":
                    continue

                line_parts = _split_lines_with_soft_joins(raw_text, run_bounds)
                anchor = SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    container_id=f"body:p{para_idx}",
                )
                for line_idx, (line_text, soft_joins) in enumerate(line_parts):
                    unit_id = (
                        f"p{para_idx}"
                        if len(line_parts) == 1
                        else f"p{para_idx}_l{line_idx}"
                    )
                    _append_unit(
                        TextUnit(
                            unit_id=unit_id,
                            kind=UnitKind.PARAGRAPH,
                            text=line_text,
                            anchors=(anchor,),
                            soft_joins=soft_joins,
                        ),
                        table_idx=None,
                        line_cont=line_idx > 0,
                    )
        else:
            d2p_rows = (
                d2p_block
                if (
                    isinstance(d2p_block, list)
                    and len(d2p_block) == len(block.rows)
                )
                else None
            )

            for r_idx, row in enumerate(block.rows):
                row_id = f"t{block.table_index}_r{r_idx}"
                d2p_cells = (
                    d2p_rows[r_idx]
                    if (
                        d2p_rows is not None
                        and isinstance(d2p_rows[r_idx], list)
                        and len(d2p_rows[r_idx]) == len(row)
                    )
                    else None
                )

                row_cell_units: list[list[TextUnit]] = []
                for c_idx, cell_paras in enumerate(row):
                    d2p_cell_paras: list[str] | None = None
                    if (
                        d2p_cells is not None
                        and isinstance(d2p_cells[c_idx], list)
                        and len(d2p_cells[c_idx]) == len(cell_paras)
                    ):
                        d2p_cell_paras = [str(item) for item in d2p_cells[c_idx]]

                    cell_emitted: list[TextUnit] = []
                    anchor = SourceAnchor(
                        precision=AnchorPrecision.CONTAINER,
                        container_id=f"table:{block.table_index}:r{r_idx}:c{c_idx}",
                    )
                    for cp_idx, xml_para in enumerate(cell_paras):
                        if d2p_cell_paras is not None:
                            raw_text = d2p_cell_paras[cp_idx]
                            run_bounds = (
                                xml_para.run_boundaries
                                if raw_text == xml_para.text
                                else ()
                            )
                        else:
                            raw_text = xml_para.text
                            run_bounds = xml_para.run_boundaries

                        if raw_text == "":
                            continue

                        line_parts = _split_lines_with_soft_joins(raw_text, run_bounds)
                        for line_idx, (line_text, soft_joins) in enumerate(line_parts):
                            base_id = (
                                f"t{block.table_index}_r{r_idx}_c{c_idx}_p{cp_idx}"
                            )
                            unit_id = (
                                base_id
                                if len(line_parts) == 1
                                else f"{base_id}_l{line_idx}"
                            )
                            unit = TextUnit(
                                unit_id=unit_id,
                                kind=UnitKind.TABLE_CELL,
                                text=line_text,
                                anchors=(anchor,),
                                soft_joins=soft_joins,
                                table_row_id=row_id,
                                table_col_index=c_idx,
                            )
                            _append_unit(
                                unit,
                                table_idx=block.table_index,
                                line_cont=line_idx > 0,
                            )
                            cell_emitted.append(unit)

                    if not cell_emitted:
                        empty_unit = TextUnit(
                            unit_id=f"t{block.table_index}_r{r_idx}_c{c_idx}_p0",
                            kind=UnitKind.TABLE_CELL,
                            text="",
                            anchors=(anchor,),
                            soft_joins=(),
                            table_row_id=row_id,
                            table_col_index=c_idx,
                        )
                        _append_unit(
                            empty_unit,
                            table_idx=block.table_index,
                            line_cont=False,
                        )
                        cell_emitted.append(empty_unit)

                    row_cell_units.append(cell_emitted)

                # Emit ADJACENT_TABLE_LABEL only for ordinary non-nested tables.
                if not block.has_nested_table:
                    for c_idx in range(len(row_cell_units) - 1):
                        left_units = row_cell_units[c_idx]
                        right_units = row_cell_units[c_idx + 1]
                        if len(left_units) == 1 and left_units[0].text.strip():
                            src_uid = left_units[0].unit_id
                            for target_unit in right_units:
                                if target_unit.text.strip():
                                    relationships.append(
                                        UnitRelationship(
                                            kind=RelationshipKind.ADJACENT_TABLE_LABEL,
                                            source_unit_id=src_uid,
                                            target_unit_id=target_unit.unit_id,
                                        )
                                    )

    if total_non_ws == 0 or not units:
        if has_embedded_images:
            raise DocumentImportError(
                "DOCX_IMAGE_ONLY",
                "This DOCX contains embedded images or drawings with no extractable body text. OCR is intentionally out of scope.",
            )
        raise DocumentImportError(
            "DOCX_EMPTY_TEXT",
            "The selected DOCX contains no extractable body or table text.",
        )

    warnings: list[DocumentWarning] = [*extra_warnings, *coverage_warnings]
    if has_embedded_images:
        warnings.append(
            DocumentWarning(
                code="DOCX_EMBEDDED_IMAGES_NOT_INSPECTED",
                severity=WarningSeverity.BLOCKING,
                message=(
                    "Embedded images or drawings are not inspected because OCR is out of scope."
                ),
                anchor=SourceAnchor(
                    precision=AnchorPrecision.CONTAINER,
                    container_id="part:word/media",
                ),
            )
        )

    return NormalizedDocument(
        generation=generation,
        source_format=DocumentFormat.DOCX,
        adapter_name=DOCX_ADAPTER_NAME,
        adapter_version=DOCX_ADAPTER_VERSION,
        units=tuple(units),
        boundaries=tuple(boundaries),
        relationships=tuple(relationships),
        warnings=tuple(warnings),
    )


def read_docx_file_bytes(
    path: Path,
    *,
    max_bytes: int = DEFAULT_MAX_DOCX_BYTES,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
) -> bytes:
    """Capture a bounded read-only snapshot for detection and original-page preview."""
    _check_budget(cancel_check, deadline_monotonic)
    if not isinstance(path, Path):
        path = Path(path)

    try:
        stat = path.stat()
    except OSError as exc:
        raise DocumentImportError(
            "FILE_READ_ERROR",
            "Unable to inspect the selected DOCX file.",
        ) from exc

    if not path.is_file():
        raise DocumentImportError(
            "FILE_NOT_FOUND",
            "The selected DOCX file could not be opened.",
        )

    if stat.st_size > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"DOCX file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )

    try:
        with path.open("rb") as handle:
            raw_bytes = handle.read(max_bytes + 1)
    except OSError as exc:
        raise DocumentImportError(
            "FILE_READ_ERROR",
            "Unable to read the selected DOCX file.",
        ) from exc

    if len(raw_bytes) > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"DOCX file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )

    _check_budget(cancel_check, deadline_monotonic)
    return raw_bytes


def import_docx_file(
    path: Path,
    *,
    generation: int = 1,
    max_bytes: int = DEFAULT_MAX_DOCX_BYTES,
    max_zip_members: int = DEFAULT_MAX_DOCX_ZIP_MEMBERS,
    max_expanded_bytes: int = DEFAULT_MAX_DOCX_EXPANDED_BYTES,
    max_chars: int = DEFAULT_MAX_DOCX_CHARS,
    max_units: int = DEFAULT_MAX_DOCX_UNITS,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
    extra_warnings: tuple[DocumentWarning, ...] = (),
) -> NormalizedDocument:
    """Read a user-selected DOCX file read-only without modifying it."""
    return import_docx_bytes(
        read_docx_file_bytes(
            path,
            max_bytes=max_bytes,
            cancel_check=cancel_check,
            deadline_monotonic=deadline_monotonic,
        ),
        generation=generation,
        max_bytes=max_bytes,
        max_zip_members=max_zip_members,
        max_expanded_bytes=max_expanded_bytes,
        max_chars=max_chars,
        max_units=max_units,
        cancel_check=cancel_check,
        deadline_monotonic=deadline_monotonic,
        extra_warnings=extra_warnings,
    )
