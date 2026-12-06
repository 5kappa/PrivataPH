"""Tests for versioned pattern catalog loading, strict YAML validation, and isolation."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
import yaml

from privataph.catalog import (
    BoundaryPolicy,
    CatalogValidationError,
    ClassificationRequirement,
    MaskPolicy,
    NormalizerKind,
    RedactionRequirement,
    load_catalog,
    load_catalog_from_str,
    normalize_context_label,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_YAML_PATH = REPO_ROOT / "privataph" / "catalog" / "patterns.yaml"

FORBIDDEN_IMPORTS = frozenset(
    {
        "re",
        "regex",
        "pdfplumber",
        "pypdf",
        "docx2python",
        "lxml",
        "reportlab",
        "webview",
        "bottle",
    }
)


def test_zero_platform_regex_and_module_isolation() -> None:
    """Formal core modules must never import re/regex or document/UI libraries."""
    for subdir in ("catalog", "automata"):
        pkg_dir = REPO_ROOT / "privataph" / subdir
        py_files = sorted(pkg_dir.glob("*.py"))
        assert py_files, f"Expected python modules in {pkg_dir}"
        for py_file in py_files:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        assert top not in FORBIDDEN_IMPORTS, (
                            f"{py_file.name} imports forbidden module {alias.name!r}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module is not None:
                    top = node.module.split(".")[0]
                    assert top not in FORBIDDEN_IMPORTS, (
                        f"{py_file.name} imports from forbidden module {node.module!r}"
                    )


def test_default_catalog_matches_pattern_catalog_spec() -> None:
    """Default bundled catalog matches docs/PATTERN_CATALOG.md v1.0.1 verbatim."""
    catalog = load_catalog(DEFAULT_YAML_PATH)
    assert catalog.schema_version == "1.0.0"
    assert catalog.catalog_version == "1.0.1"
    assert len(catalog.catalog_hash) == 64

    assert [p.id for p in catalog.patterns] == [
        "PHILSYS_PCN",
        "BIR_TIN",
        "SSS_NUMBER",
        "PHILHEALTH_PIN",
        "PAGIBIG_MID",
        "PH_MOBILE",
    ]
    assert [p.priority for p in catalog.patterns] == [10, 20, 30, 40, 50, 60]

    for p in catalog.patterns:
        assert p.boundary_policy is BoundaryPolicy.NUM_BOUNDARY
        assert p.mask_policy is MaskPolicy.GENERIC_REDACTED
        assert p.mask_policy.mask_text == "[REDACTED]"
        assert p.redaction_requirement is RedactionRequirement.FORMAT_SUFFICIENT
        assert p.review_date == "2026-11-22"
        assert len(p.sources) >= 2

    # Check exact expressions, classification requirements, and max lengths
    pcn = catalog.get_pattern("PHILSYS_PCN")
    assert pcn.normalizer is NormalizerKind.DIGITS_ONLY_16
    assert pcn.context_labels == ("PCN", "PhilSys Card Number", "National ID Card Number")
    assert [(v.id, v.expression, v.classification_requirement, v.max_display_length) for v in pcn.variants] == [
        ("compact_16", "D{16}", ClassificationRequirement.CONTEXT_REQUIRED, 16),
        ("grouped_4_4_4_4", 'D{4}"-"D{4}"-"D{4}"-"D{4}', ClassificationRequirement.CONTEXT_REQUIRED, 19),
    ]

    tin = catalog.get_pattern("BIR_TIN")
    assert tin.normalizer is NormalizerKind.BIR_TIN_SPLIT
    assert tin.context_labels == ("TIN", "Taxpayer Identification Number")
    assert [(v.id, v.expression, v.classification_requirement, v.max_display_length) for v in tin.variants] == [
        ("base_compact", "D{9}", ClassificationRequirement.CONTEXT_REQUIRED, 9),
        ("base_grouped", 'D{3}"-"D{3}"-"D{3}', ClassificationRequirement.CONTEXT_REQUIRED, 11),
        ("branch_compact", "D{12} | D{13} | D{14}", ClassificationRequirement.CONTEXT_REQUIRED, 14),
        ("branch_grouped", 'D{3}"-"D{3}"-"D{3}"-"(D{3} | D{4} | D{5})', ClassificationRequirement.CONTEXT_REQUIRED, 17),
    ]

    sss = catalog.get_pattern("SSS_NUMBER")
    assert sss.normalizer is NormalizerKind.DIGITS_ONLY_10
    assert sss.context_labels == ("SS Number", "SSS Number", "Social Security Number")
    assert [(v.id, v.expression, v.classification_requirement, v.max_display_length) for v in sss.variants] == [
        ("compact_10", "D{10}", ClassificationRequirement.CONTEXT_REQUIRED, 10),
    ]

    philhealth = catalog.get_pattern("PHILHEALTH_PIN")
    assert philhealth.normalizer is NormalizerKind.DIGITS_ONLY_12
    assert philhealth.context_labels == ("PhilHealth PIN", "PhilHealth Identification Number")
    assert [(v.id, v.expression, v.classification_requirement, v.max_display_length) for v in philhealth.variants] == [
        ("compact_12", "D{12}", ClassificationRequirement.CONTEXT_REQUIRED, 12),
        ("grouped_2_9_1", 'D{2}"-"D{9}"-"D', ClassificationRequirement.FORMAT_SUFFICIENT, 14),
    ]

    pagibig = catalog.get_pattern("PAGIBIG_MID")
    assert pagibig.normalizer is NormalizerKind.DIGITS_ONLY_12
    assert pagibig.context_labels == ("Pag-IBIG MID", "Pag-IBIG MID Number")
    assert [(v.id, v.expression, v.classification_requirement, v.max_display_length) for v in pagibig.variants] == [
        ("compact_12", "D{12}", ClassificationRequirement.CONTEXT_REQUIRED, 12),
        ("grouped_4_4_4", 'D{4}"-"D{4}"-"D{4}', ClassificationRequirement.FORMAT_SUFFICIENT, 14),
    ]

    mobile = catalog.get_pattern("PH_MOBILE")
    assert mobile.normalizer is NormalizerKind.PH_MOBILE_E164
    assert mobile.context_labels == ("Mobile Number", "Mobile No.", "Cellphone Number")
    assert [(v.id, v.expression, v.classification_requirement, v.max_display_length) for v in mobile.variants] == [
        ("local_compact", '"09"D{9}', ClassificationRequirement.FORMAT_SUFFICIENT, 11),
        ("local_spaced", '"09"D{2}" "D{3}" "D{4}', ClassificationRequirement.FORMAT_SUFFICIENT, 13),
        ("local_hyphenated", '"09"D{2}"-"D{3}"-"D{4}', ClassificationRequirement.FORMAT_SUFFICIENT, 13),
        ("intl_compact", '"+639"D{9}', ClassificationRequirement.FORMAT_SUFFICIENT, 13),
        ("intl_spaced", '"+63 9"D{2}" "D{3}" "D{4}', ClassificationRequirement.FORMAT_SUFFICIENT, 16),
        ("intl_hyphenated", '"+63-9"D{2}"-"D{3}"-"D{4}', ClassificationRequirement.FORMAT_SUFFICIENT, 16),
    ]


def test_context_label_normalization_rules() -> None:
    assert normalize_context_label("  PhilSys\t  Card   Number ") == "philsys card number"
    assert normalize_context_label("Mobile\tNo.") == "mobile no."
    assert normalize_context_label("Pag-IBIG MID") == "pag-ibig mid"


def _minimal_valid_dict() -> dict:
    return {
        "schema_version": "1.0.0",
        "catalog_version": "1.0.1",
        "patterns": [
            {
                "id": "SYNTHETIC_ID",
                "priority": 10,
                "boundary_policy": "NUM_BOUNDARY",
                "normalizer": "DIGITS_ONLY_10",
                "mask_policy": "GENERIC_REDACTED",
                "redaction_requirement": "FORMAT_SUFFICIENT",
                "context_labels": ["Synthetic Label"],
                "review_date": "2026-11-22",
                "sources": [
                    {"title": "Synthetic Spec", "url": "https://example.org/spec"}
                ],
                "variants": [
                    {
                        "id": "compact_10",
                        "expression": "D{10}",
                        "classification_requirement": "CONTEXT_REQUIRED",
                        "max_display_length": 10,
                    }
                ],
            }
        ],
    }


def test_rejects_duplicate_yaml_keys() -> None:
    yaml_text = """
schema_version: "1.0.0"
catalog_version: "1.0.1"
catalog_version: "1.0.2"
patterns: []
"""
    with pytest.raises(CatalogValidationError, match="Duplicate YAML mapping key"):
        load_catalog_from_str(yaml_text)


def test_rejects_yaml_anchors_and_aliases() -> None:
    yaml_text = """
schema_version: "1.0.0"
catalog_version: "1.0.1"
patterns:
  - id: SYNTHETIC_A
    priority: 10
    boundary_policy: NUM_BOUNDARY
    normalizer: DIGITS_ONLY_10
    mask_policy: GENERIC_REDACTED
    redaction_requirement: FORMAT_SUFFICIENT
    context_labels: &lbls ["Label A"]
    review_date: "2026-11-22"
    sources:
      - title: "Spec"
        url: "https://example.org"
    variants:
      - id: v1
        expression: "D{10}"
        classification_requirement: CONTEXT_REQUIRED
        max_display_length: 10
"""
    with pytest.raises(CatalogValidationError, match="YAML anchors"):
        load_catalog_from_str(yaml_text)


def test_rejects_yaml_merge_keys() -> None:
    yaml_text = """
schema_version: "1.0.0"
catalog_version: "1.0.1"
patterns:
  - <<: {id: SYNTHETIC_A}
"""
    with pytest.raises(CatalogValidationError, match="merge keys"):
        load_catalog_from_str(yaml_text)


@pytest.mark.parametrize(
    ("mutator", "expected_substr"),
    [
        (lambda d: d.update({"extra": 1}), "Unknown field"),
        (lambda d: d.pop("catalog_version"), "Missing required field"),
        (lambda d: d.update({"schema_version": "2.0.0"}), "Unsupported schema_version"),
        (lambda d: d.update({"catalog_version": "1.0"}), "Invalid catalog_version"),
        (lambda d: d["patterns"][0].update({"extra_p": True}), "Unknown field"),
        (
            lambda d: d["patterns"][0].update({"boundary_policy": "ALNUM_BOUNDARY"}),
            "Invalid value",
        ),
        (
            lambda d: d["patterns"][0].update({"redaction_requirement": "CONTEXT_REQUIRED"}),
            "Invalid value",
        ),
        (
            lambda d: d["patterns"][0].update({"priority": True}),
            "positive integer",
        ),
        (
            lambda d: d["patterns"][0].update({"review_date": "2026-13-40"}),
            "Invalid review_date",
        ),
        (
            lambda d: d["patterns"][0].update({"context_labels": ["TIN", "  tin "]}),
            "Duplicate normalized context label",
        ),
        (
            lambda d: d["patterns"][0]["sources"][0].update({"url": "http://example.org"}),
            "https://",
        ),
        (
            lambda d: d["patterns"][0]["variants"][0].update({"max_display_length": 9}),
            "does not match parsed maximum length",
        ),
        (
            lambda d: d["patterns"][0]["variants"][0].update({"expression": "D+"}),
            "Unsupported quantifier",
        ),
    ],
)
def test_strict_schema_rejections(mutator, expected_substr: str) -> None:
    data = _minimal_valid_dict()
    mutator(data)
    yaml_text = yaml.safe_dump(data, sort_keys=False)
    with pytest.raises(CatalogValidationError, match=expected_substr):
        load_catalog_from_str(yaml_text)


def test_rejects_duplicate_pattern_ids_priorities_and_variants() -> None:
    # Duplicate pattern ID
    data = _minimal_valid_dict()
    second = _minimal_valid_dict()["patterns"][0]
    second["priority"] = 20
    data["patterns"].append(second)
    with pytest.raises(CatalogValidationError, match="Duplicate pattern id"):
        load_catalog_from_str(yaml.safe_dump(data, sort_keys=False))

    # Duplicate priority
    data = _minimal_valid_dict()
    second = _minimal_valid_dict()["patterns"][0]
    second["id"] = "SYNTHETIC_B"
    data["patterns"].append(second)
    with pytest.raises(CatalogValidationError, match="Duplicate pattern priority"):
        load_catalog_from_str(yaml.safe_dump(data, sort_keys=False))

    # Duplicate variant ID
    data = _minimal_valid_dict()
    v2 = dict(data["patterns"][0]["variants"][0])
    data["patterns"][0]["variants"].append(v2)
    with pytest.raises(CatalogValidationError, match="Duplicate variant id"):
        load_catalog_from_str(yaml.safe_dump(data, sort_keys=False))
