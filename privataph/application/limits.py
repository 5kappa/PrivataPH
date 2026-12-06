"""Configurable admission and educational display limits for PrivataPH.

Numeric processing limits below reflect measured Windows 11 x64 (`CPython 3.13.18`)
admission bounds recorded in `docs/TESTING.md`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ApplicationLimits:
    """Preflight admission bounds, cooperative budgets, and display caps."""

    is_measured: bool = True
    max_source_bytes: int = 5 * 1024 * 1024
    max_paste_chars: int = 500_000
    max_extracted_chars: int = 500_000
    max_units: int = 10_000
    max_pdf_pages: int = 50
    max_pdf_objects: int = 25_000
    max_docx_zip_members: int = 500
    max_docx_expanded_bytes: int = 15 * 1024 * 1024
    max_findings: int = 5_000
    max_processing_seconds: float = 30.0
    max_diagram_states: int = 150
    max_diagram_edges: int = 450
    max_table_rows: int = 500
    max_trace_events: int = 1_000
