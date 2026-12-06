"""Allowlisted post-acceptance identifier normalization helpers.

Applied only after lexical acceptance; never used before scanning to manufacture matches.
Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

from privataph.catalog.models import NormalizerKind, is_ascii_digit


def _ascii_digits_only(value: str) -> str:
    return "".join(ch for ch in value if is_ascii_digit(ch))


def normalize_identifier(kind: NormalizerKind, raw_span: str) -> str:
    """Normalize an already-accepted identifier span per the catalog normalizer kind."""
    digits = _ascii_digits_only(raw_span)

    if kind is NormalizerKind.DIGITS_ONLY_16:
        if len(digits) != 16:
            raise ValueError(f"DIGITS_ONLY_16 requires 16 digits, got {len(digits)}.")
        return digits

    if kind is NormalizerKind.DIGITS_ONLY_10:
        if len(digits) != 10:
            raise ValueError(f"DIGITS_ONLY_10 requires 10 digits, got {len(digits)}.")
        return digits

    if kind is NormalizerKind.DIGITS_ONLY_12:
        if len(digits) != 12:
            raise ValueError(f"DIGITS_ONLY_12 requires 12 digits, got {len(digits)}.")
        return digits

    if kind is NormalizerKind.BIR_TIN_SPLIT:
        if len(digits) == 9:
            return digits
        if len(digits) in (12, 13, 14):
            return f"{digits[:9]}-{digits[9:]}"
        raise ValueError(
            f"BIR_TIN_SPLIT requires 9, 12, 13, or 14 digits, got {len(digits)}."
        )

    if kind is NormalizerKind.PH_MOBILE_E164:
        if len(digits) == 11 and digits.startswith("09"):
            return f"+63{digits[1:]}"
        if len(digits) == 12 and digits.startswith("639"):
            return f"+{digits}"
        raise ValueError(
            f"PH_MOBILE_E164 received unexpected digit sequence of length {len(digits)}."
        )

    raise ValueError(f"Unsupported normalizer kind: {kind!r}")
