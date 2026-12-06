"""PrivataPH formal redaction engine, bounded context recognizer, and resolver.

Zero dependency on Python's `re` or `regex` modules.
"""

from privataph.engine.context import (
    INLINE_GAP_CHARS,
    INLINE_WINDOW_MAX_CHARS,
    CompiledContextAutomaton,
    LabelOccurrence,
    collect_context_evidence,
    compile_context_automaton,
    find_label_occurrences,
)
from privataph.engine.controller import (
    DEFAULT_MAX_FINDINGS,
    DEFAULT_MAX_TRACE_EVENTS,
    EngineCancelledError,
    EngineLimitExceededError,
    RedactionEngine,
)
from privataph.engine.models import (
    CLASSIFICATION_CONTEXT_REQUIRED,
    CLASSIFICATION_OVERLAPPING_FORMATS,
    AnalysisResult,
    ContextEvidence,
    ControllerAction,
    ControllerState,
    Finding,
    LexicalMatch,
    SanitizedDocument,
    SanitizedUnit,
    TraceEvent,
    TraceView,
    codepoint_to_utf16_offset,
)
from privataph.engine.normalizer import normalize_identifier
from privataph.engine.resolver import resolve_finding

__all__ = [
    "AnalysisResult",
    "CLASSIFICATION_CONTEXT_REQUIRED",
    "CLASSIFICATION_OVERLAPPING_FORMATS",
    "CompiledContextAutomaton",
    "ContextEvidence",
    "ControllerAction",
    "ControllerState",
    "DEFAULT_MAX_FINDINGS",
    "DEFAULT_MAX_TRACE_EVENTS",
    "EngineCancelledError",
    "EngineLimitExceededError",
    "Finding",
    "INLINE_GAP_CHARS",
    "INLINE_WINDOW_MAX_CHARS",
    "LabelOccurrence",
    "LexicalMatch",
    "RedactionEngine",
    "SanitizedDocument",
    "SanitizedUnit",
    "TraceEvent",
    "TraceView",
    "codepoint_to_utf16_offset",
    "collect_context_evidence",
    "compile_context_automaton",
    "find_label_occurrences",
    "normalize_identifier",
    "resolve_finding",
]
