"""Non-destructive, verified regenerated sanitized DOCX exporter.

Accepts ONLY a validated `SanitizedDocument`, builds a brand-new minimal OOXML
`.docx` package containing only sanitized paragraphs and ordinary tables,
reopens the temporary candidate to verify well-formed XML, exact non-whitespace
code-point parity via `docx2python`, and zero-hit rescan parity, and publishes
atomically.

Zero dependency on Python's `re` or `regex` modules, and zero imports from
`NormalizedDocument`, input adapters, UI, or bridge layers.
"""

from __future__ import annotations

import io
import os
from pathlib import Path
import tempfile
from typing import Any, Callable
import zipfile

from docx2python import docx2python
from lxml import etree

from privataph.documents.models import BoundaryKind, UnitKind
from privataph.engine.models import SanitizedDocument, SanitizedUnit
from privataph.exporters.txt_exporter import ExportError, ExportReceipt, ExportStatus

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_XML_NS = "http://www.w3.org/XML/1998/namespace"
_CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_CP_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
_DC_NS = "http://purl.org/dc/elements/1.1/"

_ALLOWED_CONTROL_CHARS = frozenset({"\t", "\n", "\r"})
_EXPECTED_DOCX_PARTS = frozenset(
    {
        "[content_types].xml",
        "_rels/.rels",
        "word/_rels/document.xml.rels",
        "word/document.xml",
        "docprops/core.xml",
    }
)


def _normalized_real_path(path: Path) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


def _strip_unicode_whitespace(text: str) -> str:
    return "".join(ch for ch in text if not ch.isspace())


def _w(local_name: str) -> str:
    return f"{{{_W_NS}}}{local_name}"


def _make_safe_xml_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        dtd_validation=False,
        load_dtd=False,
        huge_tree=False,
    )


def _validate_xml_chars(sanitized: SanitizedDocument) -> None:
    """Reject control/surrogate characters that XML 1.0 cannot legally encode."""
    for unit in sanitized.units:
        for ch in unit.redacted_text:
            if ch in _ALLOWED_CONTROL_CHARS:
                continue
            code = ord(ch)
            if code < 0x20 or code in (0x7F, 0xFFFE, 0xFFFF) or (0xD800 <= code <= 0xDFFF):
                raise ExportError(
                    "DOCX_INVALID_XML_CHAR",
                    (
                        f"Sanitized DOCX export cannot encode control/invalid XML character "
                        f"U+{code:04X}. Sanitized TXT export remains available."
                    ),
                )


def _table_group_prefix(table_row_id: str | None) -> str | None:
    if not table_row_id:
        return None
    if "_" in table_row_id:
        return table_row_id.split("_", 1)[0]
    return table_row_id


def _append_sanitized_runs(p_elem: etree._Element, text: str) -> None:
    """Append sanitized text as `<w:r><w:t>` runs, preserving tabs and line breaks."""
    if text == "":
        return

    buf: list[str] = []

    def _flush_text() -> None:
        if not buf:
            return
        segment = "".join(buf)
        buf.clear()
        r_elem = etree.SubElement(p_elem, _w("r"))
        t_elem = etree.SubElement(r_elem, _w("t"))
        if segment[0].isspace() or segment[-1].isspace():
            t_elem.set(f"{{{_XML_NS}}}space", "preserve")
        t_elem.text = segment

    for ch in text:
        if ch == "\n":
            _flush_text()
            r_br = etree.SubElement(p_elem, _w("r"))
            etree.SubElement(r_br, _w("br"))
        elif ch == "\t":
            _flush_text()
            r_tab = etree.SubElement(p_elem, _w("r"))
            etree.SubElement(r_tab, _w("tab"))
        else:
            buf.append(ch)
    _flush_text()


def _build_table_element(
    table_units: list[SanitizedUnit],
    boundary_map: dict[str, BoundaryKind],
) -> etree._Element:
    """Build an ordinary non-nested `<w:tbl>` element from contiguous TABLE_CELL units."""
    tbl = etree.Element(_w("tbl"))
    tbl_pr = etree.SubElement(tbl, _w("tblPr"))
    borders = etree.SubElement(tbl_pr, _w("tblBorders"))
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = etree.SubElement(borders, _w(edge))
        b.set(_w("val"), "single")
        b.set(_w("sz"), "4")
        b.set(_w("space"), "0")
        b.set(_w("color"), "999999")

    rows_data: list[list[list[SanitizedUnit]]] = []
    current_row: list[list[SanitizedUnit]] = []
    current_cell: list[SanitizedUnit] = []
    prev_unit: SanitizedUnit | None = None

    for cell_unit in table_units:
        if prev_unit is None:
            current_cell = [cell_unit]
            current_row = [current_cell]
        else:
            bkind = boundary_map.get(prev_unit.unit_id)
            same_row = (
                cell_unit.table_row_id == prev_unit.table_row_id
                and bkind is not BoundaryKind.ROW_BREAK
            )
            if not same_row:
                rows_data.append(current_row)
                current_cell = [cell_unit]
                current_row = [current_cell]
            else:
                same_col = (
                    cell_unit.table_col_index == prev_unit.table_col_index
                    and bkind is not BoundaryKind.CELL_BREAK
                )
                if same_col:
                    current_cell.append(cell_unit)
                else:
                    current_cell = [cell_unit]
                    current_row.append(current_cell)
        prev_unit = cell_unit

    if current_row:
        rows_data.append(current_row)

    max_cols = max((len(r) for r in rows_data), default=1)
    for row in rows_data:
        tr = etree.SubElement(tbl, _w("tr"))
        for col_idx in range(max_cols):
            tc = etree.SubElement(tr, _w("tc"))
            if col_idx < len(row):
                for p_unit in row[col_idx]:
                    p_elem = etree.SubElement(tc, _w("p"))
                    _append_sanitized_runs(p_elem, p_unit.redacted_text)
            else:
                etree.SubElement(tc, _w("p"))
    return tbl


def _build_content_types_xml() -> bytes:
    root = etree.Element("Types", nsmap={None: _CT_NS})
    d_rels = etree.SubElement(root, "Default")
    d_rels.set("Extension", "rels")
    d_rels.set(
        "ContentType",
        "application/vnd.openxmlformats-package.relationships+xml",
    )
    d_xml = etree.SubElement(root, "Default")
    d_xml.set("Extension", "xml")
    d_xml.set("ContentType", "application/xml")

    o_doc = etree.SubElement(root, "Override")
    o_doc.set("PartName", "/word/document.xml")
    o_doc.set(
        "ContentType",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    )
    o_core = etree.SubElement(root, "Override")
    o_core.set("PartName", "/docProps/core.xml")
    o_core.set(
        "ContentType",
        "application/vnd.openxmlformats-package.core-properties+xml",
    )
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def _build_package_rels_xml() -> bytes:
    root = etree.Element("Relationships", nsmap={None: _REL_NS})
    rel_doc = etree.SubElement(root, "Relationship")
    rel_doc.set("Id", "rId1")
    rel_doc.set(
        "Type",
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument",
    )
    rel_doc.set("Target", "word/document.xml")

    rel_core = etree.SubElement(root, "Relationship")
    rel_core.set("Id", "rId2")
    rel_core.set(
        "Type",
        "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
    )
    rel_core.set("Target", "docProps/core.xml")
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def _build_document_rels_xml() -> bytes:
    root = etree.Element("Relationships", nsmap={None: _REL_NS})
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def _build_core_props_xml() -> bytes:
    root = etree.Element(
        f"{{{_CP_NS}}}coreProperties",
        nsmap={"cp": _CP_NS, "dc": _DC_NS},
    )
    title = etree.SubElement(root, f"{{{_DC_NS}}}title")
    title.text = "PrivataPH Sanitized Document"
    creator = etree.SubElement(root, f"{{{_DC_NS}}}creator")
    creator.text = "PrivataPH"
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def _build_sanitized_docx_bytes(sanitized: SanitizedDocument) -> tuple[bytes, str]:
    """Build a fresh sanitized OOXML `.docx` package from SanitizedDocument only."""
    expected_text = "\n".join(unit.redacted_text for unit in sanitized.units)
    if not _strip_unicode_whitespace(expected_text):
        raise ExportError(
            "EMPTY_OUTPUT",
            "Cannot export an empty sanitized document.",
        )

    _validate_xml_chars(sanitized)

    doc_root = etree.Element(_w("document"), nsmap={"w": _W_NS, "r": _R_NS})
    body = etree.SubElement(doc_root, _w("body"))
    boundary_map = {
        boundary.after_unit_id: boundary.kind for boundary in sanitized.boundaries
    }

    units = sanitized.units
    total = len(units)
    idx = 0

    while idx < total:
        unit = units[idx]
        if unit.kind is UnitKind.TABLE_CELL:
            table_units: list[SanitizedUnit] = [unit]
            table_prefix = _table_group_prefix(unit.table_row_id)
            idx += 1
            while idx < total and units[idx].kind is UnitKind.TABLE_CELL:
                prev_u = table_units[-1]
                cand_u = units[idx]
                bkind = boundary_map.get(prev_u.unit_id)
                if bkind is BoundaryKind.PAGE_BREAK:
                    break
                if _table_group_prefix(cand_u.table_row_id) != table_prefix:
                    break
                if bkind is BoundaryKind.PARAGRAPH_BREAK:
                    same_cell = (
                        prev_u.table_row_id is not None
                        and prev_u.table_row_id == cand_u.table_row_id
                        and prev_u.table_col_index == cand_u.table_col_index
                    )
                    if not same_cell:
                        break
                table_units.append(cand_u)
                idx += 1

            body.append(_build_table_element(table_units, boundary_map))
            last_t_unit = table_units[-1]
            if idx < total and boundary_map.get(last_t_unit.unit_id) is BoundaryKind.PAGE_BREAK:
                p_pb = etree.SubElement(body, _w("p"))
                r_pb = etree.SubElement(p_pb, _w("r"))
                br_pb = etree.SubElement(r_pb, _w("br"))
                br_pb.set(_w("type"), "page")
            continue

        p_elem = etree.SubElement(body, _w("p"))
        _append_sanitized_runs(p_elem, unit.redacted_text)
        if idx + 1 < total and boundary_map.get(unit.unit_id) is BoundaryKind.PAGE_BREAK:
            p_pb = etree.SubElement(body, _w("p"))
            r_pb = etree.SubElement(p_pb, _w("r"))
            br_pb = etree.SubElement(r_pb, _w("br"))
            br_pb.set(_w("type"), "page")
        idx += 1

    etree.SubElement(body, _w("sectPr"))
    document_xml = etree.tostring(
        doc_root,
        xml_declaration=True,
        encoding="UTF-8",
        standalone="yes",
    )

    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _build_content_types_xml())
        zf.writestr("_rels/.rels", _build_package_rels_xml())
        zf.writestr("word/_rels/document.xml.rels", _build_document_rels_xml())
        zf.writestr("docProps/core.xml", _build_core_props_xml())
        zf.writestr("word/document.xml", document_xml)
    return out_buf.getvalue(), expected_text


def _flatten_docx2python_body(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, (list, tuple)):
        out: list[str] = []
        for item in node:
            out.extend(_flatten_docx2python_body(item))
        return out
    return []


def export_docx(
    sanitized: SanitizedDocument,
    destination: Path,
    *,
    rescan_fn: Callable[[str], int],
    source_path_guard: Path | None = None,
    allow_overwrite: bool = False,
    pre_publish_check: Callable[[], None] | None = None,
) -> ExportReceipt:
    """Write, reopen, XML-validate, rescan, and atomically publish a sanitized DOCX."""
    if not isinstance(sanitized, SanitizedDocument):
        raise TypeError("export_docx accepts only a validated SanitizedDocument.")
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

    docx_bytes, expected_text = _build_sanitized_docx_bytes(sanitized)
    expected_compact = _strip_unicode_whitespace(expected_text)

    tmp_path: Path | None = None
    try:
        fd, raw_tmp = tempfile.mkstemp(
            prefix=".privataph-tmp-",
            suffix=".docx",
            dir=str(parent_dir),
        )
        tmp_path = Path(raw_tmp)
        with os.fdopen(fd, "wb") as handle:
            handle.write(docx_bytes)
            handle.flush()
            os.fsync(handle.fileno())

        parser = _make_safe_xml_parser()
        try:
            with zipfile.ZipFile(tmp_path, "r") as zf:
                names_lower = {name.lower(): name for name in zf.namelist()}
                if set(names_lower) != _EXPECTED_DOCX_PARTS:
                    raise ExportError(
                        "DOCX_VERIFICATION_FAILED",
                        "Generated DOCX verification failed: unexpected archive parts.",
                    )
                for orig_name in names_lower.values():
                    raw_part = zf.read(orig_name)
                    etree.fromstring(raw_part, parser=parser)

            with docx2python(tmp_path, html=False) as d2p:
                extracted_parts = _flatten_docx2python_body(d2p.body)
        except ExportError:
            raise
        except Exception as exc:
            raise ExportError(
                "DOCX_VERIFICATION_FAILED",
                "Generated DOCX could not be reopened cleanly for verification.",
            ) from exc

        extracted_text = "\n".join(extracted_parts).replace("\r\n", "\n").replace("\r", "\n")
        if _strip_unicode_whitespace(extracted_text) != expected_compact:
            raise ExportError(
                "DOCX_VERIFICATION_FAILED",
                (
                    "Generated DOCX verification failed: extracted text did not match "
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
                "Unable to publish the verified DOCX file to the selected destination.",
            ) from exc

        status = (
            ExportStatus.EXPORTED_WITH_WARNINGS
            if sanitized.warning_codes
            else ExportStatus.VERIFIED
        )
        return ExportReceipt(
            status=status,
            output_format="docx",
            output_size_bytes=len(docx_bytes),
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
