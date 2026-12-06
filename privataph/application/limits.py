"""Configurable admission and educational display limits for PrivataPH.

Note: Numeric processing limits below are conservative provisional development
bounds (`is_measured=False`) until Phase 4–6 hardware benchmarks record measured
supported capacities.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ApplicationLimits:
    """Preflight admission bounds, cooperative budgets, and display caps."""

    is_measured: bool = False
    max_source_bytes: int = 5 * 1024 * 1024
    max_paste_chars: int = 1_000_000
    max_extracted_chars: int = 1_000_000
    max_units: int = 100_000
    max_pdf_pages: int = 100
    max_pdf_objects: int = 50_000
    max_docx_zip_members: int = 500
    max_docx_expanded_bytes: int = 25 * 1024 * 1024
    max_findings: int = 50_000
    max_processing_seconds: float = 30.0
    max_diagram_states: int = 150
    max_diagram_edges: int = 450
    max_table_rows: int = 500
    max_trace_events: int = 1_000
