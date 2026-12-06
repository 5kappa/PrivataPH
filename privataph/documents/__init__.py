"""Immutable NormalizedDocument data contracts and format-specific document importers.

Zero dependency on Python's `re` or `regex` modules, and zero dependency on
automata, engine, UI, or bridge modules.
"""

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
from privataph.documents.pdf_adapter import (
    DEFAULT_MAX_PDF_OBJECTS,
    DEFAULT_MAX_PDF_PAGES,
    DEFAULT_PDF_GEOMETRY,
    PDF_ADAPTER_NAME,
    PDF_ADAPTER_VERSION,
    PdfGeometryConfig,
    import_pdf_bytes,
    import_pdf_file,
)
from privataph.documents.text_adapter import (
    DEFAULT_MAX_PASTE_CHARS,
    DEFAULT_MAX_SOURCE_BYTES,
    DEFAULT_MAX_UNITS,
    TEXT_ADAPTER_VERSION,
    import_paste_text,
    import_txt_bytes,
    import_txt_file,
    normalize_line_endings,
)

__all__ = [
    "AnchorPrecision",
    "BoundaryKind",
    "DEFAULT_MAX_PASTE_CHARS",
    "DEFAULT_MAX_PDF_OBJECTS",
    "DEFAULT_MAX_PDF_PAGES",
    "DEFAULT_MAX_SOURCE_BYTES",
    "DEFAULT_MAX_UNITS",
    "DEFAULT_PDF_GEOMETRY",
    "DocumentFormat",
    "DocumentImportCancelledError",
    "DocumentImportError",
    "DocumentWarning",
    "NormalizedDocument",
    "PDF_ADAPTER_NAME",
    "PDF_ADAPTER_VERSION",
    "PdfGeometryConfig",
    "RelationshipKind",
    "SoftJoin",
    "SourceAnchor",
    "StructuralBoundary",
    "TEXT_ADAPTER_VERSION",
    "TextUnit",
    "UnitKind",
    "UnitRelationship",
    "WarningSeverity",
    "import_paste_text",
    "import_pdf_bytes",
    "import_pdf_file",
    "import_txt_bytes",
    "import_txt_file",
    "normalize_line_endings",
]
