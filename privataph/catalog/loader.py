"""Strict YAML pattern catalog loader and validator.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from privataph.automata.errors import ExpressionSyntaxError
from privataph.automata.parser import parse_expression
from privataph.catalog.models import (
    BoundaryPolicy,
    CatalogValidationError,
    ClassificationRequirement,
    MaskPolicy,
    NormalizerKind,
    PatternCatalog,
    PatternSpec,
    RedactionRequirement,
    SourceRef,
    VariantSpec,
    normalize_context_label,
)

SUPPORTED_SCHEMA_VERSIONS: frozenset[str] = frozenset(("1.0.0",))
DEFAULT_CATALOG_PATH: Path = Path(__file__).resolve().parent / "patterns.yaml"

_ROOT_FIELDS = frozenset(("schema_version", "catalog_version", "patterns"))
_PATTERN_FIELDS = frozenset(
    (
        "id",
        "priority",
        "boundary_policy",
        "normalizer",
        "mask_policy",
        "redaction_requirement",
        "context_labels",
        "sources",
        "review_date",
        "variants",
    )
)
_VARIANT_FIELDS = frozenset(
    ("id", "expression", "classification_requirement", "max_display_length")
)
_SOURCE_FIELDS = frozenset(("title", "url"))


class StrictCatalogLoader(yaml.SafeLoader):
    """PyYAML SafeLoader subclass rejecting aliases, anchors, merge keys, and duplicate keys."""

    def compose_node(self, parent: yaml.Node | None, index: Any) -> yaml.Node:
        if self.check_event(yaml.AliasEvent):
            event = self.peek_event()
            raise CatalogValidationError(
                "YAML aliases are forbidden in the pattern catalog",
                hint="Write values explicitly without YAML anchors or aliases.",
                line=event.start_mark.line + 1,
                column=event.start_mark.column + 1,
            )
        event = self.peek_event()
        if getattr(event, "anchor", None) is not None:
            raise CatalogValidationError(
                "YAML anchors are forbidden in the pattern catalog",
                hint="Remove '&anchor' definitions from the YAML file.",
                line=event.start_mark.line + 1,
                column=event.start_mark.column + 1,
            )
        return super().compose_node(parent, index)

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[str, Any]:
        if not isinstance(node, yaml.MappingNode):
            raise CatalogValidationError(
                "Expected a YAML mapping",
                hint="Use key-value mappings for catalog sections.",
                line=node.start_mark.line + 1,
                column=node.start_mark.column + 1,
            )
        seen_keys: set[str] = set()
        for key_node, _value_node in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise CatalogValidationError(
                    "YAML merge keys ('<<') are forbidden in the pattern catalog",
                    hint="Declare every required field explicitly in each mapping.",
                    line=key_node.start_mark.line + 1,
                    column=key_node.start_mark.column + 1,
                )
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise CatalogValidationError(
                    f"Mapping keys must be strings, got {type(key).__name__}",
                    hint="Quote or write string keys only.",
                    line=key_node.start_mark.line + 1,
                    column=key_node.start_mark.column + 1,
                )
            if key == "<<":
                raise CatalogValidationError(
                    "YAML merge keys ('<<') are forbidden in the pattern catalog",
                    hint="Declare every required field explicitly in each mapping.",
                    line=key_node.start_mark.line + 1,
                    column=key_node.start_mark.column + 1,
                )
            if key in seen_keys:
                raise CatalogValidationError(
                    f"Duplicate YAML mapping key {key!r}",
                    hint="Remove or rename the duplicate key.",
                    field=key,
                    line=key_node.start_mark.line + 1,
                    column=key_node.start_mark.column + 1,
                )
            seen_keys.add(key)
        return super().construct_mapping(node, deep=deep)


def _is_ascii_digits(s: str) -> bool:
    return bool(s) and all("0" <= ch <= "9" for ch in s)


def _is_valid_semver(value: str) -> bool:
    parts = value.split(".")
    if len(parts) != 3:
        return False
    for part in parts:
        if not _is_ascii_digits(part):
            return False
        if len(part) > 1 and part.startswith("0"):
            return False
    return True


def _is_valid_iso_date(value: str) -> bool:
    if len(value) != 10 or value[4] != "-" or value[7] != "-":
        return False
    if not (
        _is_ascii_digits(value[0:4])
        and _is_ascii_digits(value[5:7])
        and _is_ascii_digits(value[8:10])
    ):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _is_valid_pattern_id(value: str) -> bool:
    if not value or not ("A" <= value[0] <= "Z"):
        return False
    return all(
        ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch == "_" for ch in value[1:]
    )


def _is_valid_variant_id(value: str) -> bool:
    if not value or not ("a" <= value[0] <= "z"):
        return False
    return all(
        ("a" <= ch <= "z") or ("0" <= ch <= "9") or ch == "_" for ch in value[1:]
    )


def _check_exact_keys(
    mapping: Any,
    expected_keys: frozenset[str],
    *,
    context: str,
    pattern_id: str | None = None,
    variant_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(mapping, dict):
        raise CatalogValidationError(
            f"{context} must be a mapping",
            hint="Provide a YAML object with the required fields.",
            pattern_id=pattern_id,
            variant_id=variant_id,
        )
    actual_keys = frozenset(mapping.keys())
    missing = sorted(expected_keys - actual_keys)
    if missing:
        raise CatalogValidationError(
            f"Missing required field(s) in {context}: {', '.join(missing)}",
            hint="Add all required schema fields.",
            pattern_id=pattern_id,
            variant_id=variant_id,
            field=missing[0],
        )
    unknown = sorted(actual_keys - expected_keys)
    if unknown:
        raise CatalogValidationError(
            f"Unknown field(s) in {context}: {', '.join(unknown)}",
            hint="Remove unrecognized keys from the catalog entry.",
            pattern_id=pattern_id,
            variant_id=variant_id,
            field=unknown[0],
        )
    return mapping


def _require_nonempty_str(
    value: Any,
    *,
    field: str,
    pattern_id: str | None = None,
    variant_id: str | None = None,
) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CatalogValidationError(
            f"Field {field!r} must be a non-empty string",
            hint=f"Provide a valid string value for {field!r}.",
            pattern_id=pattern_id,
            variant_id=variant_id,
            field=field,
        )
    return value


def _require_positive_int(
    value: Any,
    *,
    field: str,
    pattern_id: str | None = None,
    variant_id: str | None = None,
) -> int:
    if type(value) is not int or value <= 0:
        raise CatalogValidationError(
            f"Field {field!r} must be a positive integer",
            hint=f"Set {field!r} to an integer > 0 (not a boolean or string).",
            pattern_id=pattern_id,
            variant_id=variant_id,
            field=field,
        )
    return value


def _parse_enum(
    enum_cls: type[BoundaryPolicy]
    | type[NormalizerKind]
    | type[MaskPolicy]
    | type[ClassificationRequirement]
    | type[RedactionRequirement],
    raw: Any,
    *,
    field: str,
    pattern_id: str | None = None,
    variant_id: str | None = None,
) -> Any:
    if not isinstance(raw, str):
        raise CatalogValidationError(
            f"Field {field!r} must be a string enum value",
            hint=f"Allowed values: {', '.join(member.value for member in enum_cls)}.",
            pattern_id=pattern_id,
            variant_id=variant_id,
            field=field,
        )
    try:
        return enum_cls(raw)
    except ValueError as exc:
        raise CatalogValidationError(
            f"Invalid value {raw!r} for {field!r}",
            hint=f"Allowed values: {', '.join(member.value for member in enum_cls)}.",
            pattern_id=pattern_id,
            variant_id=variant_id,
            field=field,
        ) from exc


def _compute_catalog_hash(
    schema_version: str,
    catalog_version: str,
    patterns: tuple[PatternSpec, ...],
) -> str:
    canonical_payload = {
        "schema_version": schema_version,
        "catalog_version": catalog_version,
        "patterns": [
            {
                "id": p.id,
                "priority": p.priority,
                "boundary_policy": p.boundary_policy.value,
                "normalizer": p.normalizer.value,
                "mask_policy": p.mask_policy.value,
                "redaction_requirement": p.redaction_requirement.value,
                "context_labels": list(p.context_labels),
                "sources": [{"title": s.title, "url": s.url} for s in p.sources],
                "review_date": p.review_date,
                "variants": [
                    {
                        "id": v.id,
                        "expression": v.expression,
                        "classification_requirement": v.classification_requirement.value,
                        "max_display_length": v.max_display_length,
                    }
                    for v in p.variants
                ],
            }
            for p in patterns
        ],
    }
    encoded = json.dumps(
        canonical_payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_catalog_from_str(yaml_text: str) -> PatternCatalog:
    """Parse and strictly validate a pattern catalog YAML string."""
    if not isinstance(yaml_text, str) or not yaml_text.strip():
        raise CatalogValidationError(
            "Catalog YAML input must be a non-empty string",
            hint="Provide valid YAML catalog content.",
        )

    try:
        raw_data = yaml.load(yaml_text, Loader=StrictCatalogLoader)
    except CatalogValidationError:
        raise
    except yaml.YAMLError as exc:
        line = None
        column = None
        mark = getattr(exc, "problem_mark", None)
        if mark is not None:
            line = mark.line + 1
            column = mark.column + 1
        raise CatalogValidationError(
            "Malformed YAML syntax in pattern catalog",
            hint="Fix the YAML syntax error and ensure strict UTF-8 YAML.",
            line=line,
            column=column,
        ) from exc

    root = _check_exact_keys(raw_data, _ROOT_FIELDS, context="catalog root")

    schema_version = _require_nonempty_str(root["schema_version"], field="schema_version")
    if not _is_valid_semver(schema_version) or schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise CatalogValidationError(
            f"Unsupported schema_version {schema_version!r}",
            hint=f"Supported schema_version values: {', '.join(sorted(SUPPORTED_SCHEMA_VERSIONS))}.",
            field="schema_version",
        )

    catalog_version = _require_nonempty_str(
        root["catalog_version"], field="catalog_version"
    )
    if not _is_valid_semver(catalog_version):
        raise CatalogValidationError(
            f"Invalid catalog_version {catalog_version!r}",
            hint="Use semantic versioning MAJOR.MINOR.PATCH (e.g. '1.0.1').",
            field="catalog_version",
        )

    raw_patterns = root["patterns"]
    if not isinstance(raw_patterns, list) or not raw_patterns:
        raise CatalogValidationError(
            "Field 'patterns' must be a non-empty list",
            hint="Include at least one identifier pattern specification.",
            field="patterns",
        )

    seen_pattern_ids: set[str] = set()
    seen_priorities: set[int] = set()
    patterns: list[PatternSpec] = []

    for raw_pattern in raw_patterns:
        if not isinstance(raw_pattern, dict):
            raise CatalogValidationError(
                "Each entry in 'patterns' must be a mapping",
                hint="Represent each pattern as a YAML object.",
                field="patterns",
            )
        pid_preview = raw_pattern.get("id")
        pid_ctx = pid_preview if isinstance(pid_preview, str) else None

        p_map = _check_exact_keys(
            raw_pattern,
            _PATTERN_FIELDS,
            context="pattern entry",
            pattern_id=pid_ctx,
        )
        pattern_id = _require_nonempty_str(
            p_map["id"], field="id", pattern_id=pid_ctx
        )
        if not _is_valid_pattern_id(pattern_id):
            raise CatalogValidationError(
                f"Invalid pattern id {pattern_id!r}",
                hint="Use uppercase ASCII letters, digits, and underscores starting with A-Z.",
                pattern_id=pattern_id,
                field="id",
            )
        if pattern_id in seen_pattern_ids:
            raise CatalogValidationError(
                f"Duplicate pattern id {pattern_id!r}",
                hint="Every pattern id in the catalog must be unique.",
                pattern_id=pattern_id,
                field="id",
            )
        seen_pattern_ids.add(pattern_id)

        priority = _require_positive_int(
            p_map["priority"], field="priority", pattern_id=pattern_id
        )
        if priority in seen_priorities:
            raise CatalogValidationError(
                f"Duplicate pattern priority {priority}",
                hint="Assign a unique positive integer priority to each pattern for deterministic tie-breaking.",
                pattern_id=pattern_id,
                field="priority",
            )
        seen_priorities.add(priority)

        boundary_policy = _parse_enum(
            BoundaryPolicy,
            p_map["boundary_policy"],
            field="boundary_policy",
            pattern_id=pattern_id,
        )
        normalizer = _parse_enum(
            NormalizerKind,
            p_map["normalizer"],
            field="normalizer",
            pattern_id=pattern_id,
        )
        mask_policy = _parse_enum(
            MaskPolicy,
            p_map["mask_policy"],
            field="mask_policy",
            pattern_id=pattern_id,
        )
        redaction_requirement = _parse_enum(
            RedactionRequirement,
            p_map["redaction_requirement"],
            field="redaction_requirement",
            pattern_id=pattern_id,
        )

        raw_labels = p_map["context_labels"]
        if not isinstance(raw_labels, list) or not raw_labels:
            raise CatalogValidationError(
                "Field 'context_labels' must be a non-empty list",
                hint="List the approved context label variants for this pattern.",
                pattern_id=pattern_id,
                field="context_labels",
            )
        labels: list[str] = []
        seen_norm_labels: set[str] = set()
        for raw_label in raw_labels:
            label = _require_nonempty_str(
                raw_label, field="context_labels", pattern_id=pattern_id
            )
            norm_label = normalize_context_label(label)
            if not norm_label:
                raise CatalogValidationError(
                    "Context label normalizes to an empty string",
                    hint="Provide a non-whitespace context label.",
                    pattern_id=pattern_id,
                    field="context_labels",
                )
            if norm_label in seen_norm_labels:
                raise CatalogValidationError(
                    f"Duplicate normalized context label {label!r}",
                    hint="Remove labels that collide after ASCII case-folding and whitespace normalization.",
                    pattern_id=pattern_id,
                    field="context_labels",
                )
            seen_norm_labels.add(norm_label)
            labels.append(label)

        raw_sources = p_map["sources"]
        if not isinstance(raw_sources, list) or not raw_sources:
            raise CatalogValidationError(
                "Field 'sources' must be a non-empty list",
                hint="Cite at least one authoritative source with title and url.",
                pattern_id=pattern_id,
                field="sources",
            )
        sources: list[SourceRef] = []
        for raw_source in raw_sources:
            s_map = _check_exact_keys(
                raw_source,
                _SOURCE_FIELDS,
                context="source entry",
                pattern_id=pattern_id,
            )
            title = _require_nonempty_str(
                s_map["title"], field="title", pattern_id=pattern_id
            )
            url = _require_nonempty_str(
                s_map["url"], field="url", pattern_id=pattern_id
            )
            if not url.startswith("https://"):
                raise CatalogValidationError(
                    f"Source URL {url!r} must begin with 'https://'",
                    hint="Use canonical HTTPS agency or standards URLs.",
                    pattern_id=pattern_id,
                    field="url",
                )
            sources.append(SourceRef(title=title, url=url))

        review_date = _require_nonempty_str(
            p_map["review_date"], field="review_date", pattern_id=pattern_id
        )
        if not _is_valid_iso_date(review_date):
            raise CatalogValidationError(
                f"Invalid review_date {review_date!r}",
                hint="Use an ISO-8601 quoted date 'YYYY-MM-DD'.",
                pattern_id=pattern_id,
                field="review_date",
            )

        raw_variants = p_map["variants"]
        if not isinstance(raw_variants, list) or not raw_variants:
            raise CatalogValidationError(
                "Field 'variants' must be a non-empty list",
                hint="Define at least one lexical variant for each pattern.",
                pattern_id=pattern_id,
                field="variants",
            )
        seen_variant_ids: set[str] = set()
        variants: list[VariantSpec] = []
        for raw_variant in raw_variants:
            if not isinstance(raw_variant, dict):
                raise CatalogValidationError(
                    "Each entry in 'variants' must be a mapping",
                    hint="Represent each variant as a YAML object.",
                    pattern_id=pattern_id,
                    field="variants",
                )
            vid_preview = raw_variant.get("id")
            vid_ctx = vid_preview if isinstance(vid_preview, str) else None
            v_map = _check_exact_keys(
                raw_variant,
                _VARIANT_FIELDS,
                context="variant entry",
                pattern_id=pattern_id,
                variant_id=vid_ctx,
            )
            variant_id = _require_nonempty_str(
                v_map["id"],
                field="id",
                pattern_id=pattern_id,
                variant_id=vid_ctx,
            )
            if not _is_valid_variant_id(variant_id):
                raise CatalogValidationError(
                    f"Invalid variant id {variant_id!r}",
                    hint="Use lowercase ASCII letters, digits, and underscores starting with a-z.",
                    pattern_id=pattern_id,
                    variant_id=variant_id,
                    field="id",
                )
            if variant_id in seen_variant_ids:
                raise CatalogValidationError(
                    f"Duplicate variant id {variant_id!r}",
                    hint="Variant IDs must be unique within a pattern.",
                    pattern_id=pattern_id,
                    variant_id=variant_id,
                    field="id",
                )
            seen_variant_ids.add(variant_id)

            expression = _require_nonempty_str(
                v_map["expression"],
                field="expression",
                pattern_id=pattern_id,
                variant_id=variant_id,
            )
            classification_requirement = _parse_enum(
                ClassificationRequirement,
                v_map["classification_requirement"],
                field="classification_requirement",
                pattern_id=pattern_id,
                variant_id=variant_id,
            )
            max_display_length = _require_positive_int(
                v_map["max_display_length"],
                field="max_display_length",
                pattern_id=pattern_id,
                variant_id=variant_id,
            )

            try:
                parsed = parse_expression(
                    expression, pattern_id=pattern_id, variant_id=variant_id
                )
            except ExpressionSyntaxError as exc:
                raise CatalogValidationError(
                    exc.reason,
                    hint=exc.hint,
                    pattern_id=pattern_id,
                    variant_id=variant_id,
                    field="expression",
                ) from exc

            if parsed.max_length != max_display_length:
                raise CatalogValidationError(
                    f"Declared max_display_length={max_display_length} does not match parsed maximum length {parsed.max_length}",
                    hint=f"Update max_display_length to {parsed.max_length} or correct the variant expression.",
                    pattern_id=pattern_id,
                    variant_id=variant_id,
                    field="max_display_length",
                )

            variants.append(
                VariantSpec(
                    id=variant_id,
                    expression=expression,
                    classification_requirement=classification_requirement,
                    max_display_length=max_display_length,
                    parsed=parsed,
                )
            )

        patterns.append(
            PatternSpec(
                id=pattern_id,
                priority=priority,
                boundary_policy=boundary_policy,
                normalizer=normalizer,
                mask_policy=mask_policy,
                redaction_requirement=redaction_requirement,
                context_labels=tuple(labels),
                sources=tuple(sources),
                review_date=review_date,
                variants=tuple(variants),
            )
        )

    patterns_tuple = tuple(patterns)
    catalog_hash = _compute_catalog_hash(
        schema_version, catalog_version, patterns_tuple
    )
    return PatternCatalog(
        schema_version=schema_version,
        catalog_version=catalog_version,
        patterns=patterns_tuple,
        catalog_hash=catalog_hash,
    )


def load_catalog(path: Path = DEFAULT_CATALOG_PATH) -> PatternCatalog:
    """Load and validate a pattern catalog YAML file strictly as UTF-8."""
    try:
        raw_bytes = path.read_bytes()
        yaml_text = raw_bytes.decode("utf-8", errors="strict")
    except OSError as exc:
        raise CatalogValidationError(
            f"Unable to read pattern catalog file {path.name!r}",
            hint="Verify that the catalog YAML file exists and is readable.",
        ) from exc
    except UnicodeDecodeError as exc:
        raise CatalogValidationError(
            f"Pattern catalog file {path.name!r} is not valid UTF-8",
            hint="Save the catalog YAML file encoded as UTF-8.",
        ) from exc
    return load_catalog_from_str(yaml_text)
