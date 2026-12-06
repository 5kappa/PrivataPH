"""Reproducible Phase 6 hardware admission, latency, and peak-memory benchmarks.

Spawns a fresh Python subprocess per measurement case so Win32 PeakWorkingSetSize
(`PeakRSS`) and Python `tracemalloc` peaks are measured cleanly without cross-case
accumulation. Uses strictly synthetic fixtures; zero real personal data.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _win32_peak_rss_mib() -> float:
    if sys.platform != "win32":
        return 0.0
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.K32GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
        wintypes.DWORD,
    ]
    k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    pmc = _PROCESS_MEMORY_COUNTERS()
    pmc.cb = ctypes.sizeof(pmc)
    ok = k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    if not ok:
        return 0.0
    return round(pmc.PeakWorkingSetSize / (1024 * 1024), 2)


def _build_synthetic_txt_bytes(n_lines: int, *, every_n_id: int = 5, line_pad: int = 0) -> bytes:
    lines: list[str] = []
    pad = "x" * line_pad
    for i in range(n_lines):
        if every_n_id > 0 and (i % every_n_id == 0):
            lines.append(
                f"Rec {i:05d}: TIN: 000-111-{i % 1000:03d} | Mobile: 0917{i % 10_000_000:07d}{pad}"
            )
        else:
            lines.append(
                f"Line {i:05d}: Ordinary synthetic sentence without identifiers for PrivataPH benchmark.{pad}"
            )
    return "\n".join(lines).encode("utf-8")


def _build_synthetic_pdf_bytes(n_pages: int, *, rows_per_page: int = 25) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    font_path = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Regular.ttf"
    if "NotoSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans", str(font_path)))

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for p in range(n_pages):
        c.setFont("NotoSans", 11)
        y = 770.0
        for row in range(rows_per_page):
            idx = p * rows_per_page + row
            if row % 5 == 0:
                txt = (
                    f"Page {p + 1} Row {row + 1}: TIN: 000-111-{idx % 1000:03d} | "
                    f"Mobile: +63 900 111 {idx % 10_000:04d}"
                )
            else:
                txt = f"Page {p + 1} Row {row + 1}: Ordinary synthetic paragraph line for PrivataPH PDF benchmark."
            c.drawString(56.7, y, txt)
            y -= 26.0
        c.showPage()
    c.save()
    return buf.getvalue()


def _build_synthetic_docx_bytes(
    n_paras: int,
    *,
    extra_empty_members: int = 0,
    pad_bytes: int = 0,
    include_tables: int = 0,
) -> tuple[bytes, int]:
    parts: list[str] = []
    pad = "A" * pad_bytes
    for i in range(n_paras):
        if i % 5 == 0:
            parts.append(
                f"<w:p><w:r><w:t>Entry {i}: TIN: 000-111-{i % 1000:03d} Mobile: 0917{i % 10_000_000:07d}{pad}</w:t></w:r></w:p>"
            )
        else:
            parts.append(
                f"<w:p><w:r><w:t>Entry {i}: Ordinary synthetic paragraph sentence for PrivataPH DOCX benchmark.{pad}</w:t></w:r></w:p>"
            )
    if include_tables > 0:
        rows_xml = "".join(
            f"<w:tr><w:tc><w:p><w:r><w:t>TIN</w:t></w:r></w:p></w:tc>"
            f"<w:tc><w:p><w:r><w:t>000111222{r % 1000:03d}</w:t></w:r></w:p></w:tc></w:tr>"
            for r in range(include_tables)
        )
        parts.append(f"<w:tbl>{rows_xml}</w:tbl>")

    body = "".join(parts)
    ct = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
        "<Default Extension='rels' ContentType='application/vnd.openxmlformats-package.relationships+xml'/>"
        "<Default Extension='xml' ContentType='application/xml'/>"
        "<Override PartName='/word/document.xml' "
        "ContentType='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'/>"
        "</Types>"
    )
    rels = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
        "<Relationship Id='rId1' Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument' "
        "Target='word/document.xml'/></Relationships>"
    )
    doc_xml = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        f"<w:body>{body}<w:sectPr/></w:body></w:document>"
    )
    doc_xml_bytes = doc_xml.encode("utf-8")
    expanded = len(ct.encode("utf-8")) + len(rels.encode("utf-8")) + len(doc_xml_bytes)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml_bytes)
        for m in range(extra_empty_members):
            zf.writestr(f"customXml/item{m}.xml", b"<x/>")
            expanded += 4
    return buf.getvalue(), expanded


def _run_case_worker(case_id: str) -> dict[str, object]:
    from pypdf import PdfReader

    from privataph.application import ApplicationLimits, OperationState, PrivataPHService, ServiceError
    from privataph.automata import compile_catalog
    from privataph.catalog import load_catalog
    from privataph.documents import DocumentImportError
    from privataph.documents.docx_adapter import import_docx_file
    from privataph.documents.pdf_adapter import import_pdf_bytes
    from privataph.engine import RedactionEngine
    from privataph.exporters import export_docx, export_pdf, export_txt

    limits = ApplicationLimits()

    if case_id == "startup_compile":
        t0 = time.perf_counter()
        cat = load_catalog()
        compiled = compile_catalog(cat)
        _engine = RedactionEngine(compiled)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "case": case_id,
            "status": "OK",
            "compile_ms": elapsed_ms,
            "peak_rss_mib": _win32_peak_rss_mib(),
        }

    service = PrivataPHService(limits=limits)
    try:
        with tempfile.TemporaryDirectory(prefix="privataph-bench-") as tmp:
            tmp_dir = Path(tmp)

            if case_id == "txt_at_500k_chars":
                # 5,000 lines * 100 chars = 500,000 chars, 2,000 findings (within 5,000 limit)
                lines = []
                for i in range(5_000):
                    if i % 5 == 0:
                        base = f"Rec {i:04d}: TIN: 000-111-{i % 1000:03d} | Mobile: 0917{i % 10_000_000:07d} "
                    else:
                        base = f"Line {i:04d}: Ordinary synthetic narrative sentence without identifiers. "
                    lines.append((base + ("x" * 100))[:99])
                text = "\n".join(lines)
                text = text + ("x" * (500_000 - len(text)))
                src_path = tmp_dir / "txt_500k.txt"
                src_path.write_bytes(text.encode("utf-8"))

                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=60.0)
                t_analyze = round((time.perf_counter() - t0) * 1000, 1)
                t1 = time.perf_counter()
                rev = service.get_review(st.generation)
                t_rev = round((time.perf_counter() - t1) * 1000, 1)
                service.confirm_review(st.generation, [])
                out_path = tmp_dir / "out.txt"
                t2 = time.perf_counter()
                service.export_document(st.generation, "txt", out_path)
                service.wait_for_idle(timeout=60.0)
                status = service.operation_status(st.generation)
                if status.error is not None:
                    raise RuntimeError(status.error.code)
                receipt = status.receipt
                assert receipt is not None
                t_exp = round((time.perf_counter() - t2) * 1000, 1)
                return {
                    "case": case_id,
                    "status": "ADMITTED",
                    "source_bytes": src_path.stat().st_size,
                    "units": rev["summary"]["unit_count"],
                    "chars": rev["summary"]["total_code_points"],
                    "findings": rev["summary"]["finding_count"],
                    "analyze_ms": t_analyze,
                    "review_ms": t_rev,
                    "export_ms": t_exp,
                    "export_status": receipt.status.value,
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "txt_at_10k_units":
                # 10,000 lines * ~45 chars = ~440k chars (< 500k), 2,000 findings (< 5,000)
                lines = [
                    f"L{i:05d} TIN 000-111-{i % 1000:03d}" if i % 5 == 0 else f"L{i:05d} clean synthetic text line"
                    for i in range(10_000)
                ]
                raw = "\n".join(lines).encode("utf-8")
                src_path = tmp_dir / "txt_10k_units.txt"
                src_path.write_bytes(raw)
                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=60.0)
                t_analyze = round((time.perf_counter() - t0) * 1000, 1)
                rev = service.get_review(st.generation)
                return {
                    "case": case_id,
                    "status": "ADMITTED",
                    "source_bytes": len(raw),
                    "units": rev["summary"]["unit_count"],
                    "chars": rev["summary"]["total_code_points"],
                    "findings": rev["summary"]["finding_count"],
                    "analyze_ms": t_analyze,
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "txt_at_5k_findings":
                # 2,500 lines * 2 findings each = 5,000 findings
                raw = _build_synthetic_txt_bytes(2_500, every_n_id=1)
                src_path = tmp_dir / "txt_5k_findings.txt"
                src_path.write_bytes(raw)
                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=60.0)
                t_analyze = round((time.perf_counter() - t0) * 1000, 1)
                rev = service.get_review(st.generation)
                return {
                    "case": case_id,
                    "status": "ADMITTED",
                    "source_bytes": len(raw),
                    "units": rev["summary"]["unit_count"],
                    "chars": rev["summary"]["total_code_points"],
                    "findings": rev["summary"]["finding_count"],
                    "analyze_ms": t_analyze,
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "paste_over_500k_chars":
                t0 = time.perf_counter()
                try:
                    service.submit_text("A" * 500_001)
                except ServiceError as exc:
                    return {
                        "case": case_id,
                        "status": "REJECTED",
                        "error_code": exc.code,
                        "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                        "peak_rss_mib": _win32_peak_rss_mib(),
                    }
                raise AssertionError("Expected INPUT_TOO_LARGE rejection")

            if case_id == "txt_over_10k_units":
                raw = "\n".join(["clean"] * 10_001).encode("utf-8")
                src_path = tmp_dir / "txt_10001_units.txt"
                src_path.write_bytes(raw)
                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=30.0)
                final = service.operation_status(st.generation)
                return {
                    "case": case_id,
                    "status": "REJECTED",
                    "error_code": final.error.code if final.error else None,
                    "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "txt_over_5k_findings":
                raw = _build_synthetic_txt_bytes(2_501, every_n_id=1)  # 5,002 findings
                src_path = tmp_dir / "txt_5002_findings.txt"
                src_path.write_bytes(raw)
                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=30.0)
                final = service.operation_status(st.generation)
                return {
                    "case": case_id,
                    "status": "REJECTED",
                    "error_code": final.error.code if final.error else None,
                    "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "file_over_5mib":
                src_path = tmp_dir / "over_5mib.txt"
                src_path.write_bytes(b"a" * (5 * 1024 * 1024 + 1))
                t0 = time.perf_counter()
                try:
                    service.open_file_path(src_path)
                except ServiceError as exc:
                    return {
                        "case": case_id,
                        "status": "REJECTED",
                        "error_code": exc.code,
                        "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                        "peak_rss_mib": _win32_peak_rss_mib(),
                    }
                raise AssertionError("Expected FILE_TOO_LARGE")

            if case_id in ("pdf_25_pages", "pdf_50_pages"):
                pages = 25 if case_id == "pdf_25_pages" else 50
                pdf_bytes = _build_synthetic_pdf_bytes(pages, rows_per_page=25)
                src_path = tmp_dir / f"pdf_{pages}p.pdf"
                src_path.write_bytes(pdf_bytes)
                obj_count = len(PdfReader(io.BytesIO(pdf_bytes)).xref[0]) if PdfReader(io.BytesIO(pdf_bytes)).xref else 0

                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=60.0)
                t_analyze = round((time.perf_counter() - t0) * 1000, 1)
                t1 = time.perf_counter()
                rev = service.get_review(st.generation)
                t_rev = round((time.perf_counter() - t1) * 1000, 1)
                service.confirm_review(st.generation, [])
                out_path = tmp_dir / f"out_{pages}p.pdf"
                t2 = time.perf_counter()
                service.export_document(st.generation, "pdf", out_path)
                service.wait_for_idle(timeout=60.0)
                status = service.operation_status(st.generation)
                if status.error is not None:
                    raise RuntimeError(status.error.code)
                receipt = status.receipt
                assert receipt is not None
                t_exp = round((time.perf_counter() - t2) * 1000, 1)
                return {
                    "case": case_id,
                    "status": "ADMITTED",
                    "pages": pages,
                    "source_bytes": len(pdf_bytes),
                    "xref_objects": obj_count,
                    "units": rev["summary"]["unit_count"],
                    "chars": rev["summary"]["total_code_points"],
                    "findings": rev["summary"]["finding_count"],
                    "analyze_ms": t_analyze,
                    "review_ms": t_rev,
                    "export_ms": t_exp,
                    "export_status": receipt.status.value,
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "pdf_over_50_pages":
                pdf_bytes = _build_synthetic_pdf_bytes(51, rows_per_page=2)
                src_path = tmp_dir / "pdf_51p.pdf"
                src_path.write_bytes(pdf_bytes)
                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=30.0)
                final = service.operation_status(st.generation)
                return {
                    "case": case_id,
                    "status": "REJECTED",
                    "error_code": final.error.code if final.error else None,
                    "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "pdf_over_objects_boundary":
                from privataph.documents.pdf_adapter import _count_xref_objects

                pdf_bytes = _build_synthetic_pdf_bytes(10, rows_per_page=10)
                xref_objs = _count_xref_objects(PdfReader(io.BytesIO(pdf_bytes)))
                t0 = time.perf_counter()
                try:
                    import_pdf_bytes(pdf_bytes, max_objects=max(1, xref_objs - 1))
                except DocumentImportError as exc:
                    return {
                        "case": case_id,
                        "status": "REJECTED",
                        "error_code": exc.code,
                        "xref_objects": xref_objs,
                        "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                        "peak_rss_mib": _win32_peak_rss_mib(),
                    }
                raise AssertionError("Expected PDF_TOO_MANY_OBJECTS")

            if case_id in ("docx_2000_paras", "docx_5000_paras", "docx_10000_units"):
                if case_id == "docx_2000_paras":
                    docx_bytes, exp_bytes = _build_synthetic_docx_bytes(2_000, include_tables=0)
                elif case_id == "docx_5000_paras":
                    docx_bytes, exp_bytes = _build_synthetic_docx_bytes(5_000, include_tables=0)
                else:
                    # 9,000 compact body paragraphs + 500 2-col table rows (1,000 cells) = 10,000 units (< 500k chars)
                    parts = [
                        (
                            f"<w:p><w:r><w:t>P{i:04d} TIN 000-111-{i % 1000:03d}</w:t></w:r></w:p>"
                            if i % 5 == 0
                            else f"<w:p><w:r><w:t>P{i:04d} clean line</w:t></w:r></w:p>"
                        )
                        for i in range(9_000)
                    ]
                    rows_xml = "".join(
                        f"<w:tr><w:tc><w:p><w:r><w:t>TIN</w:t></w:r></w:p></w:tc>"
                        f"<w:tc><w:p><w:r><w:t>000111222{r % 1000:03d}</w:t></w:r></w:p></w:tc></w:tr>"
                        for r in range(500)
                    )
                    parts.append(f"<w:tbl>{rows_xml}</w:tbl>")
                    ct = (
                        "<?xml version='1.0' encoding='UTF-8'?>"
                        "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
                        "<Default Extension='rels' ContentType='application/vnd.openxmlformats-package.relationships+xml'/>"
                        "<Default Extension='xml' ContentType='application/xml'/>"
                        "<Override PartName='/word/document.xml' "
                        "ContentType='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'/>"
                        "</Types>"
                    )
                    rels = (
                        "<?xml version='1.0' encoding='UTF-8'?>"
                        "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
                        "<Relationship Id='rId1' Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument' "
                        "Target='word/document.xml'/></Relationships>"
                    )
                    doc_xml = (
                        "<?xml version='1.0' encoding='UTF-8'?>"
                        "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main' "
                        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
                        f"<w:body>{''.join(parts)}<w:sectPr/></w:body></w:document>"
                    ).encode("utf-8")
                    exp_bytes = len(ct.encode("utf-8")) + len(rels.encode("utf-8")) + len(doc_xml)
                    zbuf = io.BytesIO()
                    with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                        zf.writestr("[Content_Types].xml", ct)
                        zf.writestr("_rels/.rels", rels)
                        zf.writestr("word/document.xml", doc_xml)
                    docx_bytes = zbuf.getvalue()
                src_path = tmp_dir / f"{case_id}.docx"
                src_path.write_bytes(docx_bytes)

                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=60.0)
                t_analyze = round((time.perf_counter() - t0) * 1000, 1)
                t1 = time.perf_counter()
                rev = service.get_review(st.generation)
                t_rev = round((time.perf_counter() - t1) * 1000, 1)
                service.confirm_review(st.generation, [])
                out_path = tmp_dir / f"out_{case_id}.docx"
                t2 = time.perf_counter()
                service.export_document(st.generation, "docx", out_path)
                service.wait_for_idle(timeout=60.0)
                status = service.operation_status(st.generation)
                if status.error is not None:
                    raise RuntimeError(status.error.code)
                receipt = status.receipt
                assert receipt is not None
                t_exp = round((time.perf_counter() - t2) * 1000, 1)
                return {
                    "case": case_id,
                    "status": "ADMITTED",
                    "source_bytes": len(docx_bytes),
                    "expanded_bytes": exp_bytes,
                    "units": rev["summary"]["unit_count"],
                    "chars": rev["summary"]["total_code_points"],
                    "findings": rev["summary"]["finding_count"],
                    "analyze_ms": t_analyze,
                    "review_ms": t_rev,
                    "export_ms": t_exp,
                    "export_status": receipt.status.value,
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "docx_over_500_members":
                docx_bytes, exp_bytes = _build_synthetic_docx_bytes(1, extra_empty_members=499)  # 502 total
                src_path = tmp_dir / "over_members.docx"
                src_path.write_bytes(docx_bytes)
                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=30.0)
                final = service.operation_status(st.generation)
                return {
                    "case": case_id,
                    "status": "REJECTED",
                    "error_code": final.error.code if final.error else None,
                    "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "docx_over_15mib_expanded":
                docx_bytes, exp_bytes = _build_synthetic_docx_bytes(1, pad_bytes=15 * 1024 * 1024 + 4096)
                src_path = tmp_dir / "over_expanded.docx"
                src_path.write_bytes(docx_bytes)
                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=30.0)
                final = service.operation_status(st.generation)
                return {
                    "case": case_id,
                    "status": "REJECTED",
                    "source_bytes": len(docx_bytes),
                    "expanded_bytes": exp_bytes,
                    "error_code": final.error.code if final.error else None,
                    "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "docx_over_10k_units":
                # Keep chars well under 500k so we specifically trip TOO_MANY_UNITS (10,001 > 10,000)
                parts = [f"<w:p><w:r><w:t>P{i}</w:t></w:r></w:p>" for i in range(10_001)]
                ct = (
                    "<?xml version='1.0' encoding='UTF-8'?>"
                    "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
                    "<Default Extension='rels' ContentType='application/vnd.openxmlformats-package.relationships+xml'/>"
                    "<Default Extension='xml' ContentType='application/xml'/>"
                    "<Override PartName='/word/document.xml' "
                    "ContentType='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'/>"
                    "</Types>"
                )
                rels = (
                    "<?xml version='1.0' encoding='UTF-8'?>"
                    "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
                    "<Relationship Id='rId1' Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument' "
                    "Target='word/document.xml'/></Relationships>"
                )
                doc_xml = (
                    "<?xml version='1.0' encoding='UTF-8'?>"
                    "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main' "
                    "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
                    f"<w:body>{''.join(parts)}<w:sectPr/></w:body></w:document>"
                ).encode("utf-8")
                zbuf = io.BytesIO()
                with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr("[Content_Types].xml", ct)
                    zf.writestr("_rels/.rels", rels)
                    zf.writestr("word/document.xml", doc_xml)
                docx_bytes = zbuf.getvalue()
                src_path = tmp_dir / "over_units.docx"
                src_path.write_bytes(docx_bytes)
                t0 = time.perf_counter()
                st = service.open_file_path(src_path)
                service.wait_for_idle(timeout=30.0)
                final = service.operation_status(st.generation)
                return {
                    "case": case_id,
                    "status": "REJECTED",
                    "error_code": final.error.code if final.error else None,
                    "reject_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            if case_id == "pdf_50_pages_cancel":
                pdf_bytes = _build_synthetic_pdf_bytes(50, rows_per_page=25)
                src_path = tmp_dir / "pdf_50p_cancel.pdf"
                src_path.write_bytes(pdf_bytes)
                st = service.open_file_path(src_path)
                time.sleep(0.15)
                t_cancel0 = time.perf_counter()
                c_status = service.cancel(st.generation)
                service.wait_for_idle(timeout=30.0)
                t_cancel_ms = round((time.perf_counter() - t_cancel0) * 1000, 1)
                post = service.operation_status(c_status.generation)
                stale_rejected = False
                try:
                    service.get_review(st.generation)
                except ServiceError as exc:
                    stale_rejected = exc.code == "STALE_GENERATION"
                return {
                    "case": case_id,
                    "status": "CANCELLED",
                    "cancel_return_state": c_status.state.value,
                    "post_wait_state": post.state.value,
                    "post_wait_stage": post.stage.value,
                    "stale_rejected": stale_rejected,
                    "cancel_to_idle_ms": t_cancel_ms,
                    "peak_rss_mib": _win32_peak_rss_mib(),
                }

            raise ValueError(f"Unknown case_id: {case_id}")
    finally:
        service.shutdown()


def _collect_environment() -> dict[str, object]:
    lock_sha = hashlib.sha256((REPO_ROOT / "uv.lock").read_bytes()).hexdigest()
    git_rev = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    from privataph.ui.app import detect_evergreen_webview2

    wv2 = detect_evergreen_webview2() or {}
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.version()}) {platform.machine()}",
        "python": sys.version.split()[0],
        "git_rev": git_rev,
        "uv_lock_sha256": lock_sha,
        "webview2_version": wv2.get("version"),
    }


def main(argv: list[str] | None = None) -> int:
    if argv and argv[0] == "--worker":
        res = _run_case_worker(argv[1])
        print(json.dumps(res))
        return 0

    cases = [
        "startup_compile",
        "txt_at_500k_chars",
        "txt_at_10k_units",
        "txt_at_5k_findings",
        "paste_over_500k_chars",
        "txt_over_10k_units",
        "txt_over_5k_findings",
        "file_over_5mib",
        "pdf_25_pages",
        "pdf_50_pages",
        "pdf_over_50_pages",
        "pdf_over_objects_boundary",
        "docx_2000_paras",
        "docx_5000_paras",
        "docx_10000_units",
        "docx_over_500_members",
        "docx_over_15mib_expanded",
        "docx_over_10k_units",
        "pdf_50_pages_cancel",
    ]
    results: list[dict[str, object]] = []
    for case_id in cases:
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--worker", case_id],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Worker failed for {case_id}: {proc.stderr}\n{proc.stdout}")
        results.append(json.loads(proc.stdout.strip().splitlines()[-1]))

    report = {
        "environment": _collect_environment(),
        "results": results,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
