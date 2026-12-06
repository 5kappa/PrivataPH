"""Error types for the PrivataPH automata compiler."""

from __future__ import annotations


class ExpressionSyntaxError(ValueError):
    """Raised when a pattern expression violates the restricted regular-language syntax."""

    def __init__(
        self,
        reason: str,
        *,
        hint: str,
        position: int,
        pattern_id: str | None = None,
        variant_id: str | None = None,
    ) -> None:
        self.reason = reason
        self.hint = hint
        self.position = position
        self.pattern_id = pattern_id
        self.variant_id = variant_id

        location_parts: list[str] = []
        if pattern_id is not None:
            location_parts.append(f"pattern={pattern_id}")
        if variant_id is not None:
            location_parts.append(f"variant={variant_id}")
        location_parts.append(f"position={position}")
        location = ", ".join(location_parts)
        super().__init__(f"Invalid expression ({location}): {reason}. Hint: {hint}")


class AutomatonValidationError(ValueError):
    """Raised when a constructed automaton IR fails structural invariant checks."""
