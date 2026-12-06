# PrivataPH Product Requirements

- **Document version:** 1.2.0
- **Updated:** 2026-12-06
- **Status:** Accepted baseline; Phases 0–6 implemented with recorded verification, demonstration delivery under Decision 026, and regenerated DOCX output accepted under Decision 027.
- **Academic context:** Automata and Language Theory.

This document owns product scope, required behavior, and acceptance criteria.
The [pattern catalog](PATTERN_CATALOG.md) owns exact identifier languages and
classification policies. The [architecture](ARCHITECTURE.md) describes the design;
the [decision log](DECISIONS.md) preserves its rationale and supersession history.
Decision 026 changes delivery and verification expectations without changing
identifier families or document formats.
Decision 027 accepts regenerated sanitized DOCX alongside TXT and PDF output.

## 1. Product definition

PrivataPH is an academic, local-first document-redaction application. It detects selected Philippine personally identifiable information in a character stream, shows the formal automata transformations and runtime transitions involved, replaces accepted spans with masks, and exports a sanitized result.

The project addresses an educational and practical gap: common redaction demonstrations and tools often center on United States identifier formats, while Philippine identifiers have their own lengths, separators, overlaps, and contextual ambiguities.

### Intended users and workflows

- A person preparing an ordinary document locally imports or pastes text,
  analyzes it, reviews findings and coverage warnings, confirms the review,
  and exports sanitized logical content.
- A student or evaluator inspects one selected pattern's formal transformations
  and a bounded runtime trace to understand the automata-based result.

These roles explain the existing workflow; they do not introduce accounts,
collaboration features, batch jobs, or a remote service.

## 2. Supported identifiers

The initial catalog covers:

- Philippine Identification System Card Number (PCN);
- Bureau of Internal Revenue Taxpayer Identification Number (TIN);
- Social Security System number;
- PhilHealth Identification Number (PIN);
- Pag-IBIG Membership Identification Number (MID);
- Philippine mobile numbers in supported local and international forms.

Exact lexical forms, evidence strength, uncertainties, and sources are versioned separately in the [pattern catalog](PATTERN_CATALOG.md). A value matching a format is not proof that the identifier was genuinely issued.

## 3. Requirements and acceptance criteria

The stable IDs below identify obligations. Detailed policies in the following
sections and catalog control the precise cases; summaries do not override them.
Verification methods are defined in [TESTING.md](TESTING.md).

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| REQ-001 | Use the complete generated formal pipeline for recognition. | Pattern expressions produce syntax trees, tagged Thompson epsilon-NFAs, determinized and completed DFAs, and minimized tagged DFAs; recognition does not delegate to a platform regex engine. |
| REQ-002 | Explain the academic construction. | A selected-pattern walkthrough shows its expression, NFA, DFA, minimized DFA, representative transitions, transformation summaries, and a bounded runtime trace; capped views disclose truncation. |
| REQ-003 | Redact deterministically. | Longest accepted prefix and catalog priority choose spans; every selected format-and-boundary match emits `[REDACTED]`; rejected candidates remain literal and suffixes are reconsidered. |
| REQ-004 | Separate masking from classification. | Missing, conflicting, or unsupported labels do not suppress masking; all accepting tags remain visible as possible formats and specific classification follows catalog evidence. |
| REQ-005 | Support only the declared input profile. | Paste, UTF-8 TXT, ordinary machine-readable PDF, and narrowed DOCX follow section 5; unsupported relevant content cannot silently disappear. |
| REQ-006 | Preserve logical boundaries and useful navigation. | Matching uses exact normalized spans; structural boundaries prevent false joins; source navigation labels its precision. |
| REQ-007 | Require informed review before export. | Review is shown and explicitly confirmed; every acknowledgeable warning is acknowledged; blocking warnings prohibit export. |
| REQ-008 | Generate sanitized output safely. | TXT, newly generated PDF, or newly generated DOCX contains redacted logical content, uses no reversal map, and does not copy the source container's hidden structures. |
| REQ-009 | Protect source and destination files. | Source is never an export destination, existing destinations require explicit replacement confirmation, and only verified output is published. |
| REQ-010 | Keep the document workflow local and ephemeral. | No document-processing upload or network dependency; no prohibited content in logs, browser storage, or retained session state after handled closure. |
| REQ-011 | Bound resource use honestly. | One active document; exceeded admission limits reject visibly; cancellation is cooperative; measured limits and view caps are distinguished. |
| REQ-012 | Demonstrate a working local desktop prototype. | On a prepared Windows 11 x64 demonstration machine, the app launches using documented Python dependencies and an installed WebView2 runtime, performs document processing offline, and passes the demonstration smoke checks. Portable packaging and installation-free deployment are not required. |
| REQ-013 | State limitations accurately. | Coverage warnings, classification uncertainty, and the approved privacy description are visible where applicable; no certification, issuance, or universal anonymization claims. |

## 4. Detection and classification

Lexical recognition, actionable detection, and classification are separate:

- A finalized span is a `LexicalMatch` when at least one supported identifier language accepts it and its boundary rules are satisfied.
- Every selected lexical match in the initial catalog becomes an actionable finding and is replaced with `[REDACTED]`. All six families use `FORMAT_SUFFICIENT` redaction; label-dependent masking is outside the initial scope.
- Missing, ambiguous, or conflicting labels and unresolved classification never suppress redaction of an accepted span.
- The review view lists every matching identifier type as a possible format match and retains every accepting pattern and variant tag, even when context supports one specific classification. A possible format match must not be presented as a confirmed identifier type.
- A specific type is reported only when its catalog classification policy is satisfied by a format that the policy declares sufficient, a documented validation rule, or approved bounded context. Unique shape alone does not override a pattern's `CONTEXT_REQUIRED` classification policy.
- If classification remains unresolved among multiple accepting types after evaluating available evidence, the classification is `OVERLAPPING_FORMATS`; the system must not guess an issuing agency.

An approved label can support a specific classification only among the span's accepted types; it cannot make an invalid shape acceptable or prove issuance. For example, an unlabeled span matching several supported formats is masked and reviewed with all matching types listed. An approved, non-conflicting label may refine its classification without changing the mask or discarding the other lexical matches. A span matching no supported format is not redacted merely because a label is present.

Recognition and context evidence are collected from the original normalized text before replacement. Redaction does not depend on classification certainty; this policy does not require a second scan of already-masked text or a separate physical pass.

Bounded label recognition may use separate context automata. The only initial structured relationship is an explicit adjacent DOCX table label-cell to value-cell association; PDF geometry and form fields do not supply context. Unbounded natural-language inference and probabilistic classification are outside the initial scope.

## 5. Document scope

### Accepted input

- pasted plain text;
- UTF-8 `.txt` files;
- machine-readable, unencrypted `.pdf` files with an ordinary defensible reading order; and
- `.docx` files whose relevant text is in body paragraphs or ordinary non-nested tables.

Format adapters produce normalized logical text, precision-labelled source anchors for navigation, and explicit extraction warnings. Normalized spans remain exact for matching and redaction, while navigation anchors use the best naturally available precision: exact character offsets for paste/TXT, page or bounding-region locations for PDF, and paragraph or table-cell locations for DOCX. The initial DOCX extractor covers body paragraphs and ordinary non-nested tables. It does not promise exact PDF character-box or DOCX run-level reverse mapping.

Import and coverage warnings have two export effects:

- `BLOCKING` means the application cannot construct trustworthy sanitized logical content for the declared in-scope material; export is prohibited.
- `ACKNOWLEDGEABLE` means analysis of extracted logical content remains trustworthy but coverage or navigation is limited; the warning must be shown during review and explicitly acknowledged before export.

A non-empty unsupported or unexamined structure that could contain relevant text is `BLOCKING`, not merely acknowledgeable. Reduced anchor precision may be acknowledgeable when the extracted logical text itself remains trustworthy.

### Generated output

- redacted UTF-8 `.txt`;
- a newly generated sanitized `.pdf`; and
- a newly generated sanitized `.docx`.

Every exporter consumes only validated sanitized logical content and safe structural
information. PDF and DOCX are regenerated artifacts, not edited originals. They
must not reuse the original PDF text layer or copy source metadata, headers,
footers, comments, annotations, revision history, embedded images, or attachments.
Fixed application-generated metadata is permitted. Readability and reliable
removal take priority over exact source formatting or layout preservation.

Regenerated DOCX contains paragraphs and ordinary tables in a fresh minimal OOXML
package. Before publication, verify expected package parts and well-formed XML,
compare reopened text with expected sanitized content allowing only Unicode
whitespace differences, and require a zero-hit rescan. Invalid XML characters or
verification failures prohibit that export; TXT fallback remains available after
the same review gates. See [Decision 027](DECISIONS.md#decision-027-regenerated-sanitized-docx-output)
and the [export contract](ARCHITECTURE.md#export).

The application must never silently overwrite an existing destination. It may replace an existing non-source destination only after explicit user confirmation and must always reject an export destination that resolves to the selected source path.

### Initial exclusions

- `.doc` and `.docm`;
- encrypted, password-protected, or corrupt input;
- scanned or image-only PDFs;
- OCR, handwriting, and text within images;
- PDFs whose reading order cannot be justified, including complex multi-column or materially rotated layouts;
- PDF form-field values and geometric label-to-value inference;
- DOCX headers, footers, footnotes, endnotes, nested tables, and unsupported or unusual OOXML containers;
- embedded files and attachments;
- exact source-layout preservation; and
- an edited original PDF or DOCX as output.

The interface must present coverage warnings before export whenever the importer cannot examine potentially relevant content.

## 6. Privacy and compliance position

Use the following description in the proposal and product materials:

> PrivataPH is an academic, local-first redaction tool that uses formally constructed and minimized finite automata to detect and mask selected Philippine identifier formats in extracted document text. It is intended to assist privacy-preserving document preparation. It is not an NPC certification, a legal-compliance determination, or a substitute for human review, a privacy impact assessment, or the organizational, physical, and technical safeguards required of entities that process personal data.

Where appropriate, this supporting sentence may follow:

> The design draws from data-minimization, privacy-by-design/default, and reasonable-security principles under Republic Act No. 10173, its Implementing Rules and Regulations, and relevant National Privacy Commission guidance; use of the tool does not by itself establish compliance.

The project must not advertise itself as `NPC-compliant`, `DPA-compliant`, certified, guaranteed to find every occurrence, or guaranteed to anonymize a document.

## 7. Privacy and safety requirements

- Perform the core document workflow locally without uploading source or document-derived content to a third-party service.
- Keep unredacted content in memory only as long as needed for the active operation.
- Do not place raw identifiers in application logs, analytics, filenames, ordinary error reports, or exported traces.
- Make extraction limitations and ambiguous classifications visible to the user.
- Require the review view to be shown and require explicit human confirmation before export. Acknowledgement of any `ACKNOWLEDGEABLE` warning is an additional precondition; a `BLOCKING` warning cannot be overridden.
- Regenerate sanitized output from redacted logical content instead of layering visual boxes over retained source text.
- Apply the same ephemeral session lifecycle to pasted text as to file input; pasted content is not retained after the session ends.

## 8. Non-goals and operational limits

The initial project is not a general named-entity recognizer, an issuer-verification service, an OCR system, a forensic document sanitizer for every possible file feature, a pixel-perfect document editor, or a legal-compliance certification service.

The prototype handles ordinary, user-selected documents, one at a time. It does
not claim isolation from deliberately adversarial parser inputs, forensic
erasure, or protection from a compromised host. Resource values remain subject
to measurement; see [architecture limits](ARCHITECTURE.md#4-limits-and-responsiveness).
The initial API processes a complete admitted document in memory; resumable
external chunking and chunk-partition guarantees are deferred.

## 9. Demonstration acceptance

All requirements above require evidence under [TESTING.md](TESTING.md).
A passing lock, recorded demonstration environment and launch instructions,
measured admission limits, and fixture-backed PDF geometry rules are required
evidence; recorded results and their limitations are in [TESTING.md](TESTING.md).
Prerequisites may be installed before the
demonstration; document processing itself remains local and offline.
The ordered work and immediate next task are in
[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). Historical verification records
do not replace rehearsal when the demonstration environment changes.
