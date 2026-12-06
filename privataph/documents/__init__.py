"""Immutable NormalizedDocument data contracts and format-specific document importers.

Zero dependency on Python's `re` or `regex` modules, and zero dependency on
automata, engine, UI, or bridge modules.
"""

from privataph.documents.models import (
    AnchorPrecision,
    BoundaryKind,
    DocumentFormat,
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
    "DEFAULT_MAX_SOURCE_BYTES",
    "DEFAULT_MAX_UNITS",
    "DocumentFormat",
    "DocumentImportError",
    "DocumentWarning",
    "NormalizedDocument",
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
    "import_txt_bytes",
    "import_txt_file",
    "normalize_line_endings",
]
