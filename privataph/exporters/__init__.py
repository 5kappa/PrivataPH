"""Sanitized-only document exporters and verification receipts.

Exporters accept only `SanitizedDocument` and never import `NormalizedDocument`,
source-format adapters, or UI/bridge layers.
"""

from privataph.exporters.docx_exporter import export_docx
from privataph.exporters.pdf_exporter import (
    check_pdf_font_coverage,
    export_pdf,
    strip_unicode_whitespace,
)
from privataph.exporters.txt_exporter import (
    ExportError,
    ExportReceipt,
    ExportStatus,
    export_txt,
    serialize_sanitized_txt,
)

__all__ = [
    "ExportError",
    "ExportReceipt",
    "ExportStatus",
    "check_pdf_font_coverage",
    "export_docx",
    "export_pdf",
    "export_txt",
    "serialize_sanitized_txt",
    "strip_unicode_whitespace",
]
