# PrivataPH Decision Log

This document records accepted project decisions. Proposed options are not recorded as accepted until they are explicitly chosen.


## Reading and supersession

This is the preserved decision history, not a second current specification.
[PRD.md](PRD.md), [PATTERN_CATALOG.md](PATTERN_CATALOG.md), and
[ARCHITECTURE.md](ARCHITECTURE.md) present the current baseline. Later, more
specific accepted decisions control earlier general wording. A contradiction
must be reconciled explicitly; it is not permission to choose a convenient rule.
Existing decision IDs and bodies are retained in this reorganization.

| Earlier wording | Controlling clarification |
| --- | --- |
| 006: implementation stack left open | 008 defines the in-process Python bridge; ARCHITECTURE.md records the later concrete selections. |
| 009, 012, 013: stage serialization and educational scope | 021–022 limit views and persistence to one-way bounded projections, without reloadable stage schemas or caches. |
| 017–019: lifecycle, verification, release hardening | 021–022 preserve privacy and reproducibility while deferring exhaustive lifecycle/PDF inspection and optional manifests/checksums. |
| 002, 004, 010, 011, 014, 015, 018, 020, 022: broader format/provenance, context, or chunking implications | 023 narrows input structures, navigation precision, structured context, and whole-input execution. |
| Earlier proposed LTO family | 024 removes it; the current catalog has six families. |
| 002, 003, 011, 020: context-dependent masking implications | 025 requires masking every selected format-and-boundary match; labels refine classification only. |
| 006, 008, 015, 019, 021, 022: packaging, bundled runtime, and clean-machine delivery implications | 026 targets a prepared demonstration machine; portable distribution and packaging gates are optional. The local desktop architecture and functional milestones remain. |
| 004, 014, 016: TXT/PDF-only output scope and exporter responsibility | 027 accepts newly generated sanitized DOCX alongside TXT and PDF; original-container editing remains excluded. |

## Decision index

- [001: Unified automata compiler pipeline](#decision-001-unified-automata-compiler-pipeline)
- [002: Whole-input bounded delayed-output transducer](#decision-002-whole-input-bounded-delayed-output-transducer)
- [003: Detection-first, conservative classification](#decision-003-detection-first-conservative-classification)
- [004: Multi-format ingestion with safe regenerated output](#decision-004-multi-format-ingestion-with-safe-regenerated-output)
- [005: Privacy-supporting, not compliance-certified](#decision-005-privacy-supporting-not-compliance-certified)
- [006: Packaged local-first desktop deployment](#decision-006-packaged-local-first-desktop-deployment)
- [007: Trusted-input academic threat model](#decision-007-trusted-input-academic-threat-model)
- [008: Python core with an in-process desktop bridge](#decision-008-python-core-with-an-in-process-desktop-bridge)
- [009: Versioned YAML catalog with a restricted regular-language syntax](#decision-009-versioned-yaml-catalog-with-a-restricted-regular-language-syntax)
- [010: Character-stream scanning with logical structural boundaries](#decision-010-character-stream-scanning-with-logical-structural-boundaries)
- [011: Strict bounded context with one explicit table relationship](#decision-011-strict-bounded-context-with-one-explicit-table-relationship)
- [012: Typed immutable automata IRs with tagged observable equivalence](#decision-012-typed-immutable-automata-irs-with-tagged-observable-equivalence)
- [013: Layered modular monolith with explicit contracts](#decision-013-layered-modular-monolith-with-explicit-contracts)
- [014: Logical text units with precision-labelled source anchors](#decision-014-logical-text-units-with-precision-labelled-source-anchors)
- [015: Adapter-specific open-source document library stack](#decision-015-adapter-specific-open-source-document-library-stack)
- [016: Verified irreversible regenerated output](#decision-016-verified-irreversible-regenerated-output)
- [017: Ephemeral memory-first privacy lifecycle](#decision-017-ephemeral-memory-first-privacy-lifecycle)
- [018: Lean layered verification architecture](#decision-018-lean-layered-verification-architecture)
- [019: Locked portable Windows build](#decision-019-locked-portable-windows-build)
- [020: Architecture consistency reconciliation](#decision-020-architecture-consistency-reconciliation)
- [021: Academic-prototype scope reductions](#decision-021-academic-prototype-scope-reductions)
- [022: Lean representations and phased vertical delivery](#decision-022-lean-representations-and-phased-vertical-delivery)
- [023: Narrow document adapters and whole-input execution](#decision-023-narrow-document-adapters-and-whole-input-execution)
- [024: Remove LTO plate recognition](#decision-024-remove-lto-plate-recognition)
- [025: Format-based masking with evidence-based classification](#decision-025-format-based-masking-with-evidence-based-classification)
- [026: Demonstration-first delivery](#decision-026-demonstration-first-delivery)
- [027: Regenerated sanitized DOCX output](#decision-027-regenerated-sanitized-docx-output)

## Decision 001: Unified automata compiler pipeline

- **Status:** Accepted
- **Decision:** Use a single compiler-style pipeline for all supported identifier patterns.

### Pipeline

```text
Pattern specifications
        ↓
Regular-expression syntax trees
        ↓ Thompson construction
Tagged ε-NFA
        ↓ subset construction
Tagged DFA
        ↓ completion with a dead state
Minimized tagged DFA
        ↓ redaction actions
Buffered output transducer
```

### Details

- Construct an ε-NFA for each identifier pattern.
- Combine the pattern automata through a new global start state with ε-transitions.
- Preserve identifier tags on accepting states.
- Apply subset construction to produce one deterministic recognizer.
- Resolve simultaneous acceptances using explicit longest-match and priority rules.
- Make the DFA transition function total by adding a dead state.
- Minimize the tagged DFA using table filling. Accepting states with different observable classifications or outputs remain distinguishable.
- Use the generated automata for recognition rather than delegating recognition to a platform regex engine.
- Provide a compact selected-pattern educational walkthrough and a bounded combined-engine summary under Decisions 021 and 022.

### Rationale

This pipeline directly demonstrates regular expressions, ε-NFAs, subset construction, deterministic automata, table-filling minimization, and finite-state transduction. It also gives the production redactor one deterministic transition trace and a formal way to resolve overlapping patterns.

## Decision 002: Whole-input bounded delayed-output transducer

- **Status:** Accepted
- **Decision:** Perform redaction in one whole-input call using a deterministic subsequential transducer with bounded output delay, implemented as a compact Mealy-style controller over the minimized tagged DFA. A resumable external chunked-input API is deferred.

### Runtime state

The runtime retains:

- the current DFA state;
- a bounded candidate buffer;
- the complete accepting pattern and variant tag set at the most recent acceptance;
- the position of the most recent acceptance; and
- the absolute input position needed for trace events.

### Output actions

Transitions produce semantic actions such as:

- `HOLD` — delay candidate output while a match remains possible;
- `REMEMBER_ACCEPT` — record the latest accepting prefix and identifier tags;
- `FLUSH_LITERAL` — emit buffered characters unchanged after rejection;
- `EMIT_MASK` — replace the selected longest format-and-boundary match with `[REDACTED]`, independently of classification certainty or label presence; and
- `REPROCESS_SUFFIX` — process unmatched buffered characters as possible subsequent input.

### Semantics

- The longest accepted prefix wins.
- Equal-length matches are resolved by an explicit pattern-priority policy.
- A boundary or explicit end-of-input symbol finalizes a candidate.
- A candidate with no accepted span satisfying the boundary rules is emitted unchanged. Missing classification context never causes an accepted span to be emitted unchanged.
- The initial controller receives the complete normalized document in memory, advances deterministically from its start state, and finalizes remaining buffered input at the explicit end of that call.
- Supported identifier patterns must have bounded maximum lengths; unrestricted repetition is not allowed in candidate patterns.
- Raw buffered values must not be written to application logs.

### Rationale

Immediate character output can leak the beginning of an identifier before the machine knows that the full identifier is valid. Immediate masking can corrupt ordinary text when a candidate later fails. Bounded delayed output avoids both problems while keeping the recognition DFA understandable. The finite buffer could theoretically be encoded into a much larger strict Mealy machine, but the compact operational representation is substantially more practical and remains formally finite-state for bounded patterns.

### Verification obligations

- The ε-NFA and determinized DFA must recognize equivalent languages.
- The original and minimized tagged DFAs must preserve language and observable accepting labels.
- Compare the whole-input controller with a deliberately simple two-pass reference redactor over compact synthetic cases. The reference remains a test oracle rather than the production transduction model.
- Defer arbitrary chunk-partition equivalence tests until a resumable chunked-input API is actually introduced.

## Decision 003: Detection-first, conservative classification

- **Status:** Accepted
- **Decision:** Treat detection and classification as separate deterministic decisions. Redaction is controlled by detection; a specific identifier type is reported only when the available evidence supports it.

### Lexical recognition and actionable detection

- A span becomes a `LexicalMatch` when at least one supported identifier language accepts it.
- The tagged DFA preserves the complete set of accepting pattern identifiers.
- Every selected lexical match satisfying its boundary rules becomes an actionable finding in the initial catalog. All six families use `FORMAT_SUFFICIENT` redaction; label-dependent masking is outside the initial scope under Decision 025.
- Every actionable finding is masked regardless of missing labels, conflicting labels, or classification ambiguity. Context refines the reported classification rather than authorizing redaction.

### Classification evidence

Subject to each accepting pattern's classification requirement, the deterministic resolver applies the following evidence hierarchy:

1. `UNIQUE_FORMAT` — only one identifier language accepts the span and its classification policy declares format alone sufficient.
2. `VALIDATED_FORMAT` — a documented structural or check-digit rule eliminates the other candidates.
3. `EXPLICIT_FIELD_LABEL` — an approved, bounded nearby label identifies the field and its value has an accepted format.
4. `OVERLAPPING_FORMATS` — more than one candidate remains, so the result is reported as an ambiguous identifier rather than guessed.

Priority may resolve competing lexical matches for scanner operation, but priority alone must never be presented as evidence that a value was issued by a particular agency.

When a unique lexical language declares `CONTEXT_REQUIRED` for classification, absence of context yields `CONTEXT_REQUIRED`, not `UNIQUE_FORMAT`. Classification and redaction requirements are evaluated independently.

### Result semantics

Each actionable finding retains:

- its source range;
- every accepting pattern identifier;
- its resolved classification or an explicit ambiguous classification;
- the deterministic evidence used by the resolver;
- the applied mask; and
- its transition trace.

The review view lists every accepting identifier type as a possible format match, separately from any specific classification supported by policy and evidence. Context-supported classification does not discard the other accepting tags or claim that the identifier was genuinely issued.

Raw matched values must not appear in ordinary logs or exported audit metadata.

### Context handling

Explicit labels such as `TIN`, `SS Number`, or `PhilHealth PIN` may be recognized by separate, bounded context automata. The core identifier DFA remains responsible for identifier shape, while a deterministic resolver combines format and context evidence to report classification. Evidence is collected from the original normalized text before replacement; a specific classification is not a precondition for masking. Structured context is supplied by the already-normalized document model. Unbounded natural-language inference and probabilistic classification are outside the initial scope.

### Rationale

Several Philippine identifiers share the same or overlapping numeric shapes. A DFA can prove that a span belongs to one or more regular languages, but it cannot infer an issuing agency when the input contains no distinguishing evidence. Preserving all accepting tags makes the system useful for privacy protection while avoiding fabricated certainty.

## Decision 004: Multi-format ingestion with safe regenerated output

- **Status:** Accepted
- **Decision:** Support pasted text, UTF-8 `.txt`, machine-readable unencrypted `.pdf`, and `.docx` input. Redaction operates on one normalized logical-text representation, and the system exports either redacted `.txt` or a newly generated sanitized `.pdf`.

### Processing boundary

```text
Paste / TXT / PDF / DOCX
          ↓ format-specific extraction
Normalized text + source anchors + extraction warnings
          ↓ finite-state redaction engine
Redacted logical text + trace + findings
          ↓ safe output generation
Redacted TXT / newly generated sanitized PDF
```

- Pasted text and UTF-8 `.txt` are first-class inputs.
- PDF support is limited to machine-readable documents whose ordinary linear reading order can be justified without OCR. Page boundaries and page- or region-level source positions are retained for preview and trace navigation when naturally available.
- DOCX extraction covers body paragraphs and ordinary non-nested tables. Headers, footers, footnotes, endnotes, nested tables, and unusual OOXML containers are outside the initial extraction contract.
- PDF form-field values, geometric label inference, materially rotated text, and complex or uncertain multi-column reading order are outside the initial extraction contract.
- The importer must detect unsupported structures where practical and must never silently claim complete coverage. A non-empty unsupported or unexamined structure that could contain relevant text produces a `BLOCKING` warning; reduced navigation precision may be `ACKNOWLEDGEABLE` when logical text coverage remains trustworthy.
- Redaction is applied only after extraction, so all formats use the same automata and transduction semantics.
- The exported PDF is rebuilt from redacted logical content. It must not copy the original hidden text layer, annotations, revision history, embedded attachments, or unnecessary source metadata.
- The system prioritizes reliable removal and readable output over exact preservation of the source layout.

### Explicit exclusions for the initial project

- legacy `.doc` and macro-enabled `.docm` files;
- password-protected, encrypted, or corrupt documents;
- scanned or image-only PDFs;
- OCR, handwriting recognition, and text embedded in images;
- PDF form-field values and layouts whose reading order cannot be justified;
- DOCX content outside body paragraphs and ordinary non-nested tables;
- embedded files and attachments;
- pixel-perfect or editable-layout preservation; and
- modifying and returning the original PDF or DOCX container.

### Rationale

This scope is useful to ordinary users without turning the academic project into a full document-reconstruction or OCR system. A shared normalized representation keeps the formal automata engine independent of file formats, while regeneration avoids leaving the original sensitive text in hidden document structures.

## Decision 005: Privacy-supporting, not compliance-certified

- **Status:** Accepted
- **Decision:** Describe PrivataPH as a privacy-supporting academic redaction tool. Do not call it `NPC-compliant`, `DPA-compliant`, certified, or guaranteed to anonymize a document.

### Approved description

> PrivataPH is an academic, local-first redaction tool that uses formally constructed and minimized finite automata to detect and mask selected Philippine identifier formats in extracted document text. It is intended to assist privacy-preserving document preparation. It is not an NPC certification, a legal-compliance determination, or a substitute for human review, a privacy impact assessment, or the organizational, physical, and technical safeguards required of entities that process personal data.

An optional supporting sentence may be used when more context is appropriate:

> The design draws from data-minimization, privacy-by-design/default, and reasonable-security principles under Republic Act No. 10173, its Implementing Rules and Regulations, and relevant National Privacy Commission guidance; use of the tool does not by itself establish compliance.

### Rationale

Whether an organization complies with Philippine data-protection law depends on its complete processing activity, governance, safeguards, risk assessment, and operating practices—not on a redaction feature alone. The limited wording accurately states what the project does without implying certification or a legal conclusion.

## Decision 006: Packaged local-first desktop deployment

- **Status:** Accepted
- **Decision:** Deliver PrivataPH as one packaged, local-first desktop application with an embedded web-based user interface and a local processing core.

### Deployment and trust boundary

- The interface assets are bundled with the application and rendered inside the desktop application; they are not a separately hosted website.
- Document extraction, automata construction, recognition, redaction, tracing, and sanitized output generation run locally.
- The core document workflow does not require a remote backend, third-party document upload, or network access.
- Unredacted source bytes, normalized text, candidate buffers, findings, and previews remain on the user's device and within application-managed local processes.
- The application may use an internal worker process to inspect PDF and DOCX input reliably, but that worker ships and operates as part of the same installed product.
- The application does not expose an unauthenticated localhost service as part of the normal workflow.
- Users explicitly select input files and export destinations. Only redacted logical content is provided to the sanitized-output generator.

The specific desktop shell, programming languages, user-interface framework, process boundary, supported operating systems, and packaging tools remain technology-stack decisions rather than parts of this deployment decision.

### Rationale

This deployment shape gives the document adapters access to capable local PDF and DOCX libraries while maintaining a clear local-first privacy boundary. An embedded web interface can support interactive automata diagrams, transition tables, runtime traces, and document previews without creating and maintaining a separate web product. Packaging the interface and processing core as one application also avoids the additional authentication, origin, lifecycle, and port-exposure concerns of a browser plus localhost-server architecture.

## Decision 007: Trusted-input academic threat model

- **Status:** Accepted
- **Decision:** Scope PrivataPH as an academic prototype for ordinary, user-selected documents rather than as a production system designed to process deliberately adversarial files.

### Operational profile

- Process one document at a time; batch processing and concurrent jobs are outside the initial scope.
- Apply conservative limits to input size, expanded document content, page or structural-object count, extracted text, processing time, memory use, and retained trace events.
- Choose exact numeric limits only after measuring representative TXT, PDF, and DOCX fixtures with the selected runtime and document libraries.
- Reject exceeded limits visibly. Do not silently truncate a document and then claim complete extraction coverage.
- Allow cancellation where processing might be perceptibly long, and clean up operation-owned temporary state after completion, cancellation, or failure.

### Threats and safeguards in scope

- Assume input consists of ordinary, non-malicious documents, while still handling malformed, corrupt, encrypted, oversized, or unsupported input with controlled errors and visible warnings.
- Keep unredacted source bytes, normalized text, candidate buffers, findings, and previews on the user's device.
- Exclude raw document content and matched identifiers from ordinary logs, analytics, filenames, and exported traces.
- Avoid temporary source copies where practical and define explicit cleanup for any temporary storage required by a selected library.
- Regenerate sanitized PDF output from redacted logical content and inspect it according to the accepted verification obligations.

### Explicit security non-goals

The initial prototype does not claim protection against deliberately crafted parser exploits, decompression bombs designed to evade ordinary resource limits, compromised dependencies, malware or administrator-level access on the host, memory or disk forensics, physical observation, screen capture, or unknown vulnerabilities in its runtime and libraries. Production-grade sandboxing, antivirus or content-disarm integration, forensic deletion guarantees, signed-update infrastructure, and equivalent high-assurance controls are outside the initial scope.

### Rationale

This scope retains baseline privacy protections and predictable failure behavior without allowing production security engineering to displace the project's automata and language-theory objectives. The explicit non-goals prevent the academic prototype from implying a hostile-document security posture it has not implemented or verified.

## Decision 008: Python core with an in-process desktop bridge

- **Status:** Accepted
- **Decision:** Implement the formal automata engine, document adapters, whole-input bounded transducer, classification resolver, tracing, and sanitized exporters in Python. Run the initial core in the same packaged desktop application process and expose it to the bundled web interface only through a narrow in-process application-service bridge.

### Runtime boundary

- Keep the formal core in UI-independent Python modules that can be tested without launching the desktop interface.
- Place an application-service layer between the JavaScript interface and the core; do not expose arbitrary Python objects or filesystem operations to JavaScript.
- Let Python own input selection, file reading, document parsing, output-path selection, and file writing.
- Do not send source-document bytes to the JavaScript layer. Send only the normalized content and structured results required for preview, review, educational views, and navigation.
- Represent bridge data using explicit, serializable records for operations, warnings, normalized documents, findings, bounded automata views, and bounded trace views.
- Do not implement a general bridge-pagination protocol in the initial prototype. Apply conservative display limits, return explicit truncation metadata, and never imply that a truncated view is complete. Prefer a complete selected-pattern pipeline view when it fits; otherwise show a bounded summary or transition-table slice. Scope a runtime trace to a selected finding or run and cap its events.
- Run perceptibly long imports, compilation, tracing, and exports away from the user-interface event loop, while retaining the accepted one-document-at-a-time operational model.
- Do not introduce a localhost HTTP API, a separately packaged Python sidecar, or a native foreign-function boundary in the initial prototype.
- Preserve the application-service contract so the core could later move to a managed worker process if measurement reveals a genuine responsiveness or isolation need.

Decisions 015 and 019 select the document-library, dependency-management, and packaging stack. The exact supported Python minor version is pinned during release preparation. The desktop shell, embedded web engine, interface framework, and concrete bridge library are implementation selections rather than new architecture boundaries; any selection must preserve this in-process allowlisted contract and pass packaged Windows tests.

### Rationale

Python keeps the project's central formal algorithms concise and inspectable, supports strong property-based testing, and offers multiple paths for PDF, DOCX, and regenerated-PDF handling. An in-process bridge is the smallest runtime boundary consistent with the accepted packaged desktop architecture and trusted-input academic threat model. It avoids the protocol, process supervision, authentication, port exposure, and packaging complexity of a localhost service or separate core process while preserving a clean module boundary for later change if evidence requires it.

## Decision 009: Versioned YAML catalog with a restricted regular-language syntax

- **Status:** Accepted
- **Decision:** Maintain the human-authored pattern catalog as strictly validated YAML. Store each lexical variant in a small PrivataPH regular-language syntax that is parsed into a regex syntax tree by the application's own compiler rather than interpreted by Python's regular-expression engine.

### Pattern specification

- Give the catalog and its schema independent explicit versions.
- Keep identifier metadata outside the expression: stable pattern and variant IDs, priority, boundary policy, normalizer, mask policy, classification requirements, maximum display length, review metadata, and sources.
- Support ASCII digit symbol `D`, double-quoted exact literals containing one or more characters, concatenation, alternation, grouping, exact repetition, and explicitly bounded repetition. Ignore whitespace outside literals so a literal space must be written as `" "`.
- Reject unrestricted repetition, backreferences, lookaround, embedded Python, engine-specific flags, empty-string patterns, and every construct whose accepted maximum length is not finite.
- Represent source boundaries as named metadata rather than regex lookaround, and represent normalization as a named allowlisted operation rather than executable catalog code.
- Parse YAML with a safe loader and strict schema rules, including rejection of duplicate keys, unknown required-contract fields, duplicate IDs, and invalid references.

### Compilation contract

- Compile the complete bundled catalog deterministically in memory when the application starts and through the same entry point used by tests.
- Fail the complete compilation on any catalog or expression error; do not silently omit a pattern or produce a partially functional recognizer.
- Parse each expression into a source-mapped syntax tree, compute and verify its finite maximum display length, construct its tagged Thompson ε-NFA, combine pattern automata, apply subset construction, complete the DFA with a dead state, minimize it with observable tags preserved, and produce the metadata required by the bounded redaction controller.
- Produce inspectable, canonically ordered in-memory representations for every compilation stage. Generate bounded deterministic educational view records on demand for the selected pattern or operation rather than maintaining a permanent serialized file format for every IR.
- Include catalog and compiler identity in educational view metadata where useful. A reloadable compiled-artifact cache, universal IR schema versions, deserializers, and schema migrations are deferred unless startup measurements later justify them.
- Give compilation errors a pattern ID, variant ID, source position, plain-language reason, and correction hint without including document content.
- Require identical valid input and compiler versions to produce identical state numbering, transition ordering, accepting-tag sets, minimized automata, and bounded educational view records for the same request.

### Rationale

YAML keeps pattern metadata readable and independently versioned, while the deliberately small expression language maps directly to the required regex syntax trees and finite-automata construction. Owning the parser prevents unsupported platform-regex features from entering the catalog and makes boundedness, provenance, deterministic compilation, and educational visualization enforceable parts of the build rather than informal conventions.

## Decision 010: Character-stream scanning with logical structural boundaries

- **Status:** Accepted
- **Decision:** Scan normalized logical text as a character stream using the explicit ASCII boundary policy declared by each catalog pattern. Preserve genuine document-structure boundaries as hard scanner events, while reconstructing visual line wrapping as logical continuation where the adapter can justify it.

### Lexical boundaries

- `NUM_BOUNDARY` succeeds at start or end of input, at a hard structural boundary, or when the immediately adjacent normalized source character is not an ASCII digit in `[0-9]`.
- Boundary characters and structural events are observed by the scanner but are not included in the accepted or masked span.
- Do not replace the catalog rules with tokenization, a platform word-boundary operator, locale-sensitive character categories, or a generic Unicode word-boundary policy.
- Retain the accepted longest-prefix, equal-length priority, remembered-acceptance, suffix-reprocessing, and end-of-input behavior from Decision 002.

### Soft layout continuation

- An automatic visual line wrap inside one logical text unit does not terminate a candidate merely because the renderer displayed the continuation on another line.
- DOCX automatic wrapping within a paragraph should remain continuous because it is a layout effect rather than an authored break.
- PDF adapters must distinguish, as reliably as the selected extraction library permits, between visual line wrapping within a logical block and a genuine logical or structural separation.
- When a visual wrap is reconstructed, preserve the best naturally available page or region anchor and label its precision; exact character-box provenance across every contributing visual fragment is not required.

### Hard structural breaks

Treat explicit source line or paragraph breaks, page boundaries, and table-cell and row boundaries as hard boundaries unless a source-backed adapter rule defines a narrower logical continuation. A candidate cannot consume characters across a hard boundary. The adjacent DOCX table relationship under Decision 011 may connect label and value cells for context but does not merge them into one identifier span. Unsupported document stories and form fields are not normalized as ordinary input and are handled through coverage warnings under Decision 004.

### Verification obligations

- Test the scanner independently using already-normalized character streams and structural events.
- Test every adapter independently to verify that it produces the intended normalized characters, soft continuations, hard boundaries, and source anchors.
- Include compact and grouped identifiers split by visual wrapping, explicit authored newlines, paragraph and page boundaries, adjacent table cells, punctuation, surrounding ASCII letters and digits, Unicode lookalikes, end-of-input, rejected prefixes, and overlapping patterns.
- Diagnose adapter reconstruction failures separately from automata-recognition failures.
- Do not claim that visual-wrap reconstruction is complete when a source format or extraction library cannot provide sufficient evidence; emit an extraction warning instead.

### Rationale

Character-stream scanning preserves the formal transition trace and the catalog's exact languages, while explicit structural events prevent unrelated document regions from being concatenated accidentally. Separating visual layout from logical structure allows identifiers wrapped only for display to remain detectable without permitting candidates to cross genuine document boundaries. Layered fixtures make the effectiveness and limitations of both normalization and scanning demonstrable rather than assumed.

## Decision 011: Strict bounded context with one explicit table relationship

- **Status:** Accepted
- **Decision:** Recognize approved identifier labels with separate bounded finite automata. Accept context either from a strict inline label window or from one initial structured relationship: an explicitly adjacent DOCX table label cell associated with its value cell. Context may refine only an already accepted lexical shape; it cannot make an invalid value acceptable.

### Inline context

- The approved label must precede the candidate in the same logical text unit.
- The label must end no more than 16 normalized character positions before the candidate begins.
- The intervening gap may contain only horizontal whitespace and an allowlisted set of field separators: `:`, `-`, `=`, and `#`.
- Approved label variants and their case and whitespace normalization are versioned catalog data and are recognized by separate context automata.
- Labels following a value and unbounded natural-language proximity are outside the initial scope.
- A soft visual continuation reconstructed under Decision 010 does not by itself break inline context; a hard structural boundary does.

### Structured context

- The DOCX adapter may emit `ADJACENT_TABLE_LABEL` only when an approved label occupies a directly adjacent cell in the same ordinary table row as the value cell.
- Mere visual closeness, shared page location, reconstructed PDF geometry, or appearance in the same broad container is not sufficient.
- The normalized-document model retains the two cell identities and relationship type used as evidence; exact run-level anchors are unnecessary.
- Additional relationship types, including PDF form fields or inferred geometric labels, are deferred.

### Effect on detection and classification

- Lexical acceptance remains a prerequisite. A recognized label never overrides the identifier automaton or supplies missing identifier characters.
- For every initial catalog family, lexical detection with valid boundaries controls masking while context supplies evidence for a specific classification when that pattern's classification policy requires it.
- Keep classification requirements separate from the fixed `FORMAT_SUFFICIENT` redaction requirement. `CONTEXT_REQUIRED` applies only to classification in the initial implementation.
- Report `CONTEXT_REQUIRED` when format-sufficient redaction permits masking but the catalog forbids a specific classification without approved context.
- Do not implement label-dependent masking or an unlabeled non-actionable-match path for the initial catalog. Any future change to this policy requires a separate accepted scope decision.
- Reserve `OVERLAPPING_FORMATS` for spans with more than one unresolved accepting identifier language.
- When labels conflict, do not choose by proximity alone. Preserve and display all matching types, report unresolved or conflicting context, and still mask the accepted span.

### Verification obligations

Test approved and unapproved labels, case and whitespace variants, gaps at and beyond the 16-character limit, allowed and rejected separators, labels after values, soft and hard boundaries, valid and invalid adjacent DOCX table relationships, conflicting labels, labels paired with invalid shapes, and unlabeled context-required classifications.

### Rationale

The strict inline window is finite, deterministic, traceable, and resistant to unrelated prose being treated as evidence. One explicit adjacent-cell relationship covers a common structured case without creating a general forms or layout-inference subsystem. Keeping lexical acceptance, classification evidence, and redaction eligibility separate preserves conservative reporting for the remaining overlapping numeric formats.

## Decision 012: Typed immutable automata IRs with tagged observable equivalence

- **Status:** Accepted
- **Decision:** Represent each automata-compilation stage with a distinct immutable intermediate representation. Minimize the completed tagged DFA using equivalence over the complete observable acceptance signature, then derive the bounded redaction controller separately rather than minimizing buffering and output actions into the recognizer.

### Intermediate representations

- The source-mapped expression tree represents the validated catalog expression and its finite-length analysis.
- The tagged Thompson ε-NFA represents states, epsilon and symbol transitions, accepting pattern and variant tags, and source provenance.
- The tagged DFA represents each determinized state together with its canonically ordered originating NFA-state subset and complete accepting-tag set.
- The completed tagged DFA contains an explicit dead state and a total transition function over the compiler's finite, canonically ordered input-symbol classes.
- The minimized tagged DFA represents equivalence classes, their complete accepting-tag sets, and a mapping from every completed-DFA state to its minimized state.
- The bounded scanner controller is a separate derived representation over the minimized tagged DFA. It owns candidate buffering, remembered acceptance, longest-prefix handling, equal-length priority, suffix reprocessing, and output actions.
- Identifier and context automata use the same IR types and construction algorithms but remain separate compiled machines whose results are combined by the deterministic resolver.

All stage values are immutable after construction. Each stage has an explicit validator and deterministic ordering rules. A one-way projection produces bounded serializable records for tests and educational views; the internal IRs do not initially promise persistent, independently reloadable schemas. State identifiers are assigned by canonical traversal rather than object identity or unordered-container iteration.

### Observable equivalence

The observable acceptance signature of a DFA state is the canonically ordered complete set of accepting pattern and variant tags. Those tags resolve through the compiled catalog to detection, classification, redaction, boundary, priority, and mask policies.

Two completed-DFA states are equivalent only when every possible remaining sequence of compiled input-symbol classes leads to the same observable acceptance signature from both states. In particular:

- accepting and non-accepting states are distinguishable;
- states with different accepting-tag sets are distinguishable even if a priority rule would currently select the same winner;
- states accepting different variants of one identifier family remain distinguishable when their variant tags differ; and
- provenance, original state numbers, layout coordinates, and display labels do not independently prevent a semantic merge, but their source relationships are retained as combined explanatory metadata on the minimized state.

Context evidence is not folded into identifier-DFA state equivalence. Separate context automata emit their own tags, and the resolver combines those tags with lexical acceptance after scanning.

### Verification obligations

- Compare each tagged ε-NFA with its determinized DFA for language and complete accepting-tag equivalence.
- Compare the completed and minimized tagged DFAs for complete observable-signature equivalence, not merely boolean acceptance.
- Verify that canonical compilation gives identical state numbering, transitions, tag ordering, equivalence classes, provenance mappings, and selected bounded view records for identical versioned inputs.
- Include fixtures in which identical lexical shapes carry different identifier or variant tags, ensuring that minimization does not erase ambiguity or classification evidence.
- Verify the bounded whole-input scanner controller independently against a simpler two-pass oracle. Add chunk-partition verification only if a resumable chunked-input API is later introduced.

### Rationale

Distinct immutable IRs make each required academic construction explicit and prevent NFA-only, DFA-only, and minimized-state concepts from being mixed accidentally. Tagged observable equivalence permits genuine minimization without discarding the complete match information required for conservative classification, deterministic redaction, and educational explanation. Keeping controller actions outside DFA minimization preserves a comprehensible formal pipeline and avoids expanding the bounded candidate buffer into an unnecessarily large transducer state space.

## Decision 013: Layered modular monolith with explicit contracts

- **Status:** Accepted
- **Decision:** Build the initial application as one in-process Python modular monolith whose dependencies point inward toward a UI-independent formal core. Separate catalog handling, automata compilation, detection and redaction, document adaptation, sanitized export, application orchestration, and the desktop bridge behind explicit typed contracts.

### Module responsibilities

- `catalog` owns safe YAML loading, schema validation, pattern and policy records, catalog versioning, and canonical catalog hashing.
- `automata` owns the restricted expression parser, finite-length analysis, immutable IRs, Thompson construction, combination, determinization, completion, tagged minimization, canonical serialization, and equivalence checks.
- `engine` owns character-stream scanning, bounded label recognition, context resolution, classification, masking, safe trace events, and construction of findings and redacted logical content.
- `documents` owns the normalized-document contract, precision-labelled source anchors, structural events, the adjacent DOCX table relationship, coverage warnings, adapter protocols, and concrete paste, TXT, ordinary-PDF, and narrowed-DOCX importers.
- `exporters` own TXT and regenerated-PDF output and accept sanitized content rather than original document containers.
- `application` owns complete use cases, background-operation coordination, cancellation boundaries, conversion of internal failures to user-safe results, and the sequencing of compilation, import, analysis, review, and export.
- `bridge` exposes an allowlisted, serializable application-service API to the bundled web interface. It does not expose arbitrary Python objects, filesystem operations, or document-library objects.

These names describe logical Python package boundaries; exact source-directory names may be refined when the initial project skeleton is created.

### Dependency and data-flow rules

- The catalog and automata modules do not import document libraries, UI frameworks, bridge code, or filesystem-facing application services.
- Concrete document adapters may depend on their parsing libraries and the normalized-document contract, but they do not call the scanner or contain identifier-specific recognition rules.
- The engine consumes normalized characters, structural events, relationships, compiled automata, and catalog policies rather than PDF, DOCX, or UI objects.
- The application layer coordinates modules through their public contracts; modules do not reach across the application layer to control unrelated components.
- External-library exceptions stop at their adapter boundary and are translated into typed failures or coverage warnings before reaching the application service.
- The interface receives only explicit request, progress, result, warning, bounded automata-view, and bounded trace-view records. Oversized educational views use explicit limits and truncation metadata rather than a general pagination API.
- Avoid a global miscellaneous model or utility package. Each module owns its domain records and exports only the stable records required by another module.

### Principal contracts

The architecture must support contracts equivalent to:

```text
load_catalog(source) -> Catalog | CatalogErrors
compile_catalog(Catalog) -> CompiledBundle | CompilationErrors
import_document(input) -> NormalizedDocument | ImportReport
scan(NormalizedDocument, CompiledBundle) -> LexicalMatches
resolve(LexicalMatches, ContextEvidence, Catalog) -> Findings
redact(NormalizedDocument, Findings) -> SanitizedDocument
export(SanitizedDocument, destination) -> ExportReceipt
```

Contract records are immutable after construction, validated at module boundaries, and explicit about warnings and partial source-format coverage. Ordinary errors, progress records, traces, and export receipts must not contain raw identifier values.

The application may execute scanning, context recognition, resolution, and output control incrementally candidate by candidate. The logical contracts remain separate so lexical acceptance, classification resolution, and masking can be inspected and tested independently. Collect available context evidence from the original normalized text before replacement; `EMIT_MASK` depends on the finalized format-and-boundary match, not on finding a label or resolving classification.

### Privacy-enforcing boundaries

- Keep original document bytes and third-party parser objects inside the concrete import adapter and the shortest practical application scope.
- Distinguish `NormalizedDocument` from `SanitizedDocument` so an exporter cannot accidentally be given an original document container or unsanitized logical content.
- Give preview and trace consumers source positions, finding identifiers, tags, and safe excerpts only according to an explicit application policy; do not let lower layers log raw candidates.
- The exporter constructs a new output from sanitized logical content and never reopens or copies the original container as part of export.

### Verification obligations

- Unit-test the catalog, automata, and engine modules without launching the desktop interface or importing PDF and DOCX libraries.
- Run shared adapter-contract tests against every supported importer and shared exporter-contract tests against every exporter.
- Add dependency checks that prevent the formal core from importing document libraries, UI frameworks, or bridge modules.
- Test application-service operations through fake adapters and exporters, then test each concrete external boundary with format fixtures.
- Verify that only serializable, size-bounded records cross the desktop bridge and that user-visible failures preserve useful diagnostics without raw identifier disclosure.

### Rationale

A layered modular monolith preserves the deployment simplicity of the accepted in-process desktop architecture while keeping the formal automata work independently understandable and testable. Narrow typed contracts isolate uncertain PDF and DOCX tooling, make privacy restrictions enforceable at data boundaries, and leave room to replace an adapter or move a workload behind a process boundary later without redesigning the formal core.

## Decision 014: Logical text units with precision-labelled source anchors

- **Status:** Accepted
- **Decision:** Normalize every supported input into an immutable document composed of ordered logical text units, exact normalized ranges, explicit structural boundaries, precision-labelled navigation anchors, the single accepted DOCX table relationship, and visible coverage warnings. Do not require exact reverse mapping to every PDF character box or DOCX run.

### Normalized document structure

The normalized model contains:

- document-format and adapter-version metadata;
- ordered logical text units with stable unit identifiers and structural kinds;
- normalized text and optional navigation anchors within each unit;
- soft-join records for reconstructed visual continuations;
- typed hard boundaries separating units or structural regions;
- optional `ADJACENT_TABLE_LABEL` relationships between ordinary DOCX cells; and
- extraction, unsupported-content, anchor-precision, and coverage warnings.

A logical text unit is a maximal region in which lexical candidates may continue. Automatic visual wrapping may contribute multiple source regions to one unit. Paragraph, page, table-cell, and table-row transitions produce hard boundaries according to Decision 010. The accepted adjacent-cell relationship may connect units for context but does not merge their lexical text.

### Positions and source navigation

- Use zero-based, half-open normalized ranges `[start, end)` within a stable logical unit.
- Keep matching and redaction ranges exact within normalized logical text; these ranges do not depend on source-navigation precision.
- Associate a unit or finding with the best naturally available source anchor rather than requiring provenance for every emitted character.
- A finding contains one exact normalized span and zero or more navigation anchors. One match reconstructed across visual PDF lines remains one finding, but page- or region-level navigation is sufficient.
- Soft joins are retained as zero-width explanatory metadata rather than identifier characters. Hard boundaries are explicit typed events observed by the scanner.

### Source-anchor variants

- Paste and TXT anchors identify exact Unicode character ranges in the submitted logical text.
- PDF anchors identify a zero-based page and, when directly available, an optional page-space bounding region. Exact extraction-item and character-box round trips are not required.
- DOCX anchors identify a body paragraph or ordinary table cell. Exact run- or character-level reverse mapping is not required.
- Adjacent DOCX table relationships retain their two cell identities so context does not depend on visual proximity.
- Anchors are serializable data records, never references to live third-party parser objects.

Each anchor declares `EXACT`, `REGION`, or `CONTAINER` precision. Missing geometry does not become fabricated geometry. When text extraction is trustworthy but positioning is coarse, analysis may continue with an `ACKNOWLEDGEABLE` navigation warning. Missing potentially relevant text coverage remains `BLOCKING`.

### Privacy and lifecycle

- Source anchors contain positions and structural identifiers rather than duplicate copies of matched sensitive values.
- The normalized document and its text remain in memory for the active one-document operation and are not written to ordinary logs, analytics, exported traces, or temporary diagnostic files.
- Findings, traces, and bridge records refer to stable document, unit, span, and optional anchor identifiers; disclosure of preview text is controlled separately by the application service.
- Redaction produces a distinct sanitized-document value while retaining only the safe positional relationships needed for review and regenerated output.

### Verification obligations

- Run shared contract tests for every importer, covering unit order, normalized half-open range validity, boundary placement, declared anchor precision, relationship integrity, and deterministic identifiers.
- Include ordinary wrapped PDF text, page boundaries, DOCX body paragraphs, ordinary tables, formatting-split paragraph text, empty supported containers, Unicode text, and representative unsupported structures.
- Verify that an anchor navigates to the correct page, paragraph, or table cell at its declared precision; exact reconstruction of every contributing parser fragment is not required.
- Test adapters separately from the scanner so extraction or anchoring faults can be distinguished from automata-recognition faults.
- Surface unsupported containers and imprecise anchors as explicit warnings rather than silently treating the document as completely examined.

### Rationale

This model keeps the normalized spans needed for correct recognition and redaction while preserving enough source structure for honest page-, paragraph-, or cell-level review. Precision labels make navigation limitations explicit without expanding the prototype into a character-level PDF or OOXML provenance system.

## Decision 015: Adapter-specific open-source document library stack

- **Status:** Accepted
- **Decision:** Use a small, permissively licensed Python library stack selected by adapter responsibility rather than requiring one document library to handle ingestion, coarse navigation anchors, unsupported-structure detection, and sanitized output.

### Selected libraries

- Use `pdfplumber` as the primary machine-readable PDF text extractor. Translate ordinary linear text plus naturally available page or bounding-region locations into the normalized-document model without exposing library objects beyond the PDF adapter.
- Use `pypdf` alongside `pdfplumber` for PDF eligibility, encryption and structure checks, and detection of unsupported features such as AcroForms or attachments. It does not import form-field values and is not the primary positional-text extractor.
- Use `docx2python` as the primary DOCX reader for body paragraphs and ordinary non-nested tables.
- Permit narrowly scoped `lxml` inspection inside the DOCX adapter only to detect unsupported OOXML containers needed for honest coverage warnings. Custom OOXML content extraction is deferred and must not spread into the engine.
- Use the Python standard library for pasted text and UTF-8 TXT ingestion.
- Use ReportLab's Platypus layer to generate a new sanitized PDF from sanitized logical content. Register a bundled Unicode-capable font rather than relying only on the limited standard PDF fonts.

Exact compatible versions are pinned in the project's dependency lock after the first adapter fixture run. Package upgrades are deliberate, run through the same fixture and packaging tests, and do not change the public normalized-document or sanitized-output contracts without a separate decision.

### Initial non-selections

- Do not initially require PyMuPDF because its AGPL-or-commercial licensing choice is unnecessary for the accepted academic scope when permissively licensed alternatives meet the adapter contract.
- Do not initially add `python-docx` alongside the already selected reader; it would duplicate the narrowed body-paragraph and ordinary-table responsibility. It remains a possible later substitute behind the same adapter contract.
- Do not use `python-docx-footnotes` because footnote ingestion is outside the initial contract and the package is not a complete reader for existing footnotes and endnotes.
- Do not use Mammoth as the production DOCX adapter because its HTML conversion would add an unnecessary intermediate representation for the narrowed contract. It may serve as a development comparison.
- Do not initially depend on either proprietary Aspose.Words or the newer beta Aspose.Words FOSS package. Reconsider them only if fixture evidence reveals a required coverage gap that the accepted adapter stack cannot reasonably address.

### Feasibility and replacement contract

The selected stack is considered feasible for ordinary machine-readable PDFs and DOCX body paragraphs or non-nested tables, subject to compact fixtures for reading order, visual wrapping, coarse anchors, adjacent table labels, unsupported-structure detection, and Windows packaging. No library is treated as proof of complete coverage: the adapter blocks export whenever potentially relevant text is unexamined and reports reduced navigation precision separately.

A future library replacement is local to its concrete adapter and dependency configuration. It must produce the same validated `NormalizedDocument` or consume the same `SanitizedDocument`, pass the shared adapter contract tests, preserve warning behavior, and avoid changes to the automata compiler, scanner, resolver, and UI-facing records.

### Verification obligations

- Maintain a compact synthetic PDF fixture corpus covering ordinary linear text, visual wraps, page boundaries, Unicode, and representative rejected or unsupported inputs such as encrypted, scanned, form-bearing, rotated, or uncertain multi-column documents.
- Maintain a compact synthetic DOCX fixture corpus covering formatting-split body paragraphs, ordinary tables, adjacent label/value cells, Unicode, and representative documents containing unsupported non-empty headers, footers, footnotes, endnotes, nested tables, or unusual containers.
- Verify navigation at each anchor's declared precision and verify that potentially relevant unsupported content produces a `BLOCKING` warning.
- Run packaged-Windows smoke tests for imports and ReportLab font registration.
- Reopen representative generated PDFs, compare their extractable content with the expected sanitized content, and rescan it under Decision 022.

### Rationale

`pdfplumber`, `pypdf`, `docx2python`, narrowly scoped `lxml`, and ReportLab align with the normalized-document and regenerated-output boundaries while keeping the stack local, inspectable, and permissively licensed. Keeping each library behind an adapter makes the choice reversible if measured fixture results later justify a replacement.

## Decision 016: Verified irreversible regenerated output

- **Status:** Accepted
- **Decision:** Export only from a `SanitizedDocument`, generate a new TXT or PDF artifact, verify the generated artifact before publication, and return a privacy-safe receipt. Do not preserve a reversal map or reuse any original document container or hidden structure.

### Sanitization and mask contract

- Every actionable finding is replaced before export with the fixed generic marker `[REDACTED]` unless a later explicit policy decision selects another non-reversible mask.
- The exported marker does not encode the original value, length, punctuation, identifier type, pattern variant, or classification confidence.
- Type-specific classifications remain available in the local review interface and safe aggregate results, not in the default document marker.
- Do not create or persist an encrypted, encoded, or plaintext replacement map capable of reconstructing a masked value.
- A `SanitizedDocument` is a distinct validated type containing sanitized logical content and only the safe structural information required for regenerated output.

### Output formats

- TXT output is deterministic UTF-8 sanitized logical content with an explicit newline policy and no embedded source anchors, trace data, findings, or original metadata.
- PDF output is built exclusively from sanitized logical content through ReportLab using a bundled Unicode-capable font and readable flowing layout.
- PDF generation does not reuse original pages or copy the original text layer, annotations, attachments, form fields, scripts, revisions, embedded files, or source metadata.
- Output is written to a destination explicitly chosen by the user and must not overwrite the selected source file.
- If the destination already exists and is not the source, publication requires explicit overwrite confirmation; the application never silently replaces it.

### Publication and verification

The application must first show the review view and obtain explicit human confirmation. A `BLOCKING` import or coverage warning prohibits export; every `ACKNOWLEDGEABLE` warning must be shown and explicitly acknowledged. After those preconditions, generate the candidate artifact at an operation-owned temporary path in the destination directory. Before making it the final artifact:

- reopen it successfully and verify TXT decoding or basic PDF structural readability;
- compare its extractable logical content with the expected sanitized content under a documented export-normalization policy;
- rerun detection over the extractable output text and require that no unmasked actionable identifier remains; and
- require a non-empty, structurally valid result.

The exporter enforces the remaining structural privacy rule by construction: it accepts only a `SanitizedDocument` and creates a new PDF without access to the source container. Exhaustively enumerating every possible PDF object type after every export is outside the initial prototype.

Publish the verified temporary artifact to the requested destination with an atomic replacement operation where the platform supports it. If generation, verification, or publication fails, report failure and leave no final artifact that claims success; clean up operation-owned temporary files.

### Status and warning semantics

- `VERIFIED` means generation and output verification passed without material source-coverage warnings.
- `EXPORTED_WITH_WARNINGS` means output verification passed, but the user explicitly acknowledged `ACKNOWLEDGEABLE` extraction, coverage, or anchor-precision warnings.
- `FAILED` means no final artifact was published by the operation.
- `BLOCKING` covers corrupt, encrypted, unreadable, or structurally invalid input and any condition that prevents trustworthy construction of sanitized logical content for the declared in-scope material. It blocks export and cannot be overridden.
- `ACKNOWLEDGEABLE` covers a disclosed coverage or navigation limitation for which the extracted in-scope logical content remains trustworthy. It permits export only after review and explicit acknowledgement.

These statuses describe satisfaction of the technical output contract. They do not certify legal compliance, complete anonymization, or absence of unsupported sensitive information.

### Privacy-safe receipt

The in-application `ExportReceipt` may contain the output format and destination, output size, applied-redaction count, warning codes, verification status, relevant component versions, and canonical catalog hash. It must not contain raw identifiers, source excerpts, source document bytes, reversal material, or unredacted transition traces. A detailed audit bundle is outside the initial scope.

### Verification obligations

- Test exact TXT output, newline normalization, Unicode content, and destination collision behavior.
- Test regenerated PDF extraction, bundled-font coverage, representative pagination, and representative structured content without attempting every possible PDF object type.
- Exercise representative generation or verification failure and final-publication failure paths to prove that partial artifacts are not reported as successful.
- Verify that ambiguous and specifically classified findings use the same generic exported marker.
- Use focused contract tests to confirm that ordinary state, logs, receipts, traces, and temporary-path names contain no prohibited reversal material or raw matched values.

### Rationale

Regeneration plus proportional post-generation inspection makes successful export a verifiable property of the artifact without turning the prototype into a general PDF-forensics tool. A fixed generic marker and the absence of a replacement map make redaction intentionally irreversible within the application. The type boundary preventing source-container reuse carries most of the hidden-structure guarantee; reopening, text comparison, rescanning, atomic publication, and explicit warning states check the observable workflow.

## Decision 017: Ephemeral memory-first privacy lifecycle

- **Status:** Accepted
- **Decision:** Process one user-selected document or pasted-text submission in an ephemeral, application-managed session. Persist no document-derived session state, history, recovery snapshot, or reversal material. Only deliberate sanitized exports and non-sensitive application or catalog data may persist.

### Lifecycle contract

- A source file remains user-owned. The application opens it read-only and does not modify or delete it. Pasted text is copied only into the same session-scoped normalized representation and is not added to application-managed clipboard or paste history.
- While a document is active, source bytes when required, the `NormalizedDocument`, candidate buffers, findings, previews, traces, anchors, and export receipts exist only as session-scoped state.
- The application handles one active document at a time. A single monotonically changing session generation identifies the active session. Selecting another document, closing the document, cancelling, failing, or exiting invalidates that generation, releases document references, clears document-derived UI state and caches, and cleans application-owned temporary files on handled terminal paths. Bridge records from an older generation are rejected without maintaining a separate graph of derived handles.
- The application provides no autosave or crash recovery for document sessions. After a restart, the user reselects the source file or re-enters pasted text and processes it again.
- Document content and document-derived data are not sent over the network or included in telemetry.

### Permitted persistence

- A sanitized output file deliberately exported by the user under Decision 016.
- Application preferences that exclude document names, paths, content, and history.
- Catalogs, catalog schemas, compiler artifacts, and automata caches derived only from catalog definitions.
- Dependency and application version information needed for reproducibility.
- Synthetic test fixtures, minimized synthetic counterexamples, and test results that contain no real document content.

### Prohibited persistence

- Copies of source documents, normalized text, raw matched values, candidate buffers, findings, previews, source anchors, document traces, export receipts, reversal maps, or session snapshots.
- Recent-file lists, source or output paths, and filenames maintained by the application.
- Document-derived browser storage, including `localStorage`, IndexedDB, caches, and service-worker storage.

### Temporary files and cleanup

- Avoid temporary files where practical. When a document library requires them, use a randomly named, application-owned operation directory whose name contains no source filename or document data.
- Temporary data lives only for the operation that requires it and is cleaned on success, cancellation, and handled failure. Automatic startup sweeping of stale directories left by abnormal process termination is deferred for the academic prototype; such leftovers are a documented limitation and may be removed manually.
- Any temporary export artifact contains sanitized content only.
- Cleanup is best effort; the application does not claim secure deletion or forensic erasure from memory, storage media, operating-system swap, hibernation data, or crash dumps.

### Safe diagnostics

- The default application keeps no persistent activity log.
- User-visible errors may include a safe error code, component and application version, processing stage, counts, and timing, but not document text, identifiers, filenames, paths, anchors, or previews.
- Development diagnostics that need detailed content use synthetic fixtures only.

### Required verification

- Representative lifecycle tests cover normal replacement or closure plus at least one handled cancellation or failure, and confirm that records from the prior session generation become unusable.
- Tests confirm that document-derived browser storage is unused, handled-path temporary cleanup works, and the source file remains unchanged.
- Focused state and diagnostic-contract tests reject prohibited document-derived fields.
- The core workflow remains network-free by construction. A packaged offline smoke test or equivalent representative boundary check is sufficient initially; a dedicated exhaustive network-test harness is deferred.

### Consequences and limitation

- The design minimizes retained sensitive data and avoids the complexity of encrypted session persistence and recovery.
- A crash or restart intentionally loses the active workflow; the user must reselect and reprocess the original document.
- Irreversible sanitization applies to the exported artifact. It does not erase or alter the user-owned original document.

## Decision 018: Lean layered verification architecture

- **Status:** Accepted
- **Decision:** Use a compact, layered verification suite centered on exact automata equivalence, selected generative properties, a small synthetic document-fixture corpus, and a few end-to-end privacy workflows. Do not attempt production-scale format coverage or formal verification for the academic prototype.

### Automata verification

- Unit-test representative cases in parsing, Thompson construction, subset construction, DFA completion, and minimization.
- Compare each tagged ε-NFA with its determinized tagged DFA exactly by traversing reachable pairs of the ε-closed NFA-state set and DFA state, comparing complete accepting-tag sets and corresponding symbol transitions.
- Verify the original completed tagged DFA and minimized tagged DFA by traversing their reachable product state space and comparing acceptance and observable tag sets.
- When equivalence fails, return a shortest synthetic counterexample when practical rather than only a Boolean failure.
- Keep deterministic compilation and selected bounded view projections covered by repeatability tests.

### Scanner properties

- Use a limited property-based sample over synthetic patterns and complete input strings to supplement the exact automata checks.
- Cover longest-match behavior, priority, suffix and end-of-input handling, context windows, and structural boundaries with focused examples. Chunk-partition properties are deferred with the resumable chunked-input API.
- Preserve minimized synthetic failures as regression cases. Do not store failures derived from real documents.

### Document and workflow fixtures

- Maintain a deliberately small synthetic fixture set for pasted text, TXT, ordinary PDF, and ordinary DOCX, with expected normalized text, boundaries, the adjacent DOCX table relationship, precision-labelled anchors, findings, warnings, and sanitized output.
- Include representative supported cases such as visual line wrapping, ordinary tables, and formatting-split DOCX body text, plus a few unsupported structures that must produce `BLOCKING` warnings.
- Exercise a small set of complete workflows: successful detection and verified export, rejected or unreadable input, failed export, and session replacement or closure.
- Reopen and rescan generated artifacts under Decision 016, and verify that ending a session invalidates its state and rejects records from the prior session generation under Decisions 017 and 021.

### Independent references and scope limits

- Use a deliberately simple two-pass reference implementation that does not reuse the critical controller logic as the whole-input scanner oracle.
- Do not build a second complete product implementation or introduce a formal proof assistant for the initial prototype.
- Do not exhaustively enumerate large input alphabets, stream partitions, document features beyond the explicitly supported and prohibited contract, or a production-scale end-to-end fault-injection matrix. Focused unit or contract tests cover the principal export prohibitions and representative lifecycle transitions selected by Decisions 021 and 022.
- Keep graphical-interface automation small; verify the formal core and adapters primarily below the UI boundary.

### Rationale

This architecture gives the project credible, reproducible evidence for its central automata claims and its principal privacy workflow without allowing testing breadth to displace implementation of the academic prototype. Exact finite-state equivalence remains worthwhile because it directly validates minimization and is bounded by the generated automata, while document and application coverage remains representative rather than exhaustive.

## Decision 019: Locked portable Windows build

- **Status:** Accepted
- **Decision:** Distribute the academic prototype as a portable, one-folder Windows x64 application packaged as a ZIP. Make the repository, locked dependencies, and scripted clean build the reproducibility contract rather than requiring an installer, a single-file executable, or byte-for-byte identical binaries.

### Build inputs and dependency locking

- Use `pyproject.toml` as the canonical Python project and dependency declaration.
- Commit the generated `uv.lock` file and require locked or frozen synchronization for tests and release builds so that a build cannot silently update dependencies.
- Pin the supported Python minor version and the versions of build and packaging tools used for a release.
- If building the bundled web interface requires a JavaScript toolchain, commit its package-manager lockfile, use its frozen-install mode, and package generated static assets rather than requiring that toolchain on the evaluator's machine.
- Treat the pattern catalog, catalog schema, bundled Unicode font, interface assets, application metadata, and required license notices as versioned build inputs.

### Packaging contract

- Use PyInstaller in one-folder mode for the initial Windows x64 artifact.
- Build the Windows artifact on Windows; cross-platform packages are outside the initial scope.
- The packaged application includes its Python runtime, application modules, document libraries, bundled interface, catalogs, schemas, fonts, and other required runtime resources. The evaluator does not need to install Python or project dependencies.
- The primary deliverable is a versioned ZIP such as `PrivataPH-0.1.0-windows-x64.zip` containing the complete application directory.
- Do not use PyInstaller one-file mode initially because its runtime extraction adds startup, temporary-directory, cleanup, and diagnostic complexity without improving the academic requirements.
- A conventional Windows installer may be added later if an explicit submission or deployment requirement justifies it; it is not required by the initial architecture.

### Reproducibility and provenance

- Provide one documented PowerShell build entry point that starts from a clean output directory, installs only locked dependencies, runs the accepted verification suite, builds interface assets when applicable, and invokes the checked-in PyInstaller specification.
- Put the release version, target operating system, and architecture in the ZIP name and release notes. The committed source revision, dependency lockfiles, pinned Python version, checked-in catalog, and build script provide the remaining initial provenance.
- A generated `BUILD-MANIFEST.json` and published `SHA256SUMS.txt` are optional release-hardening additions, not requirements for the first academic prototype.
- Reproducibility means that the same committed source, locked dependencies, catalog, toolchain, and documented Windows environment produce a functionally equivalent application that passes the same tests. The prototype does not claim byte-for-byte reproducible native binaries.
- Build metadata must not include developer-specific absolute paths, usernames, source-document information, or other machine-local sensitive data.

### Release verification

- Test the packaged directory rather than relying only on the development environment.
- On a clean supported Windows environment, unpack the ZIP, launch the application without installing Python, keep the core workflow offline, and run pasted-text plus representative TXT, ordinary-PDF, and narrowed-DOCX fixtures through detection and verified export.
- Confirm that bundled catalogs, schemas, fonts, interface assets, and document-library resources load from the packaged layout.
- Confirm that temporary state and exported artifacts still obey Decisions 016 and 017.
- A failed packaged-build smoke test blocks release of that artifact.

### Initial non-goals

- Do not initially provide automatic updates, code signing, Microsoft Store or MSIX distribution, macOS or Linux packages, or a production installer and uninstaller.
- Do not require the evaluator to install build tools unless they choose to reproduce the build from source.

### Rationale

A portable one-folder artifact is simple for an evaluator to unzip and run, while retaining visible files and straightforward diagnostics during prototype development. Locked dependencies, scripted builds, versioned source inputs, and a clean-machine smoke test provide credible academic reproducibility without the additional work of formal release manifests, published checksums, installer lifecycle management, single-file extraction behavior, cross-platform releases, or bit-for-bit build reproducibility.

## Decision 020: Architecture consistency reconciliation

- **Status:** Accepted
- **Decision:** Reconcile the accepted architecture using the more specific policy contracts below. These clarifications preserve the chosen deployment, formal pipeline, libraries, privacy posture, lean verification scope, and packaging shape; they do not add a new product feature.

### Recognition, policy, and redaction terminology

- `LexicalMatch` means that one or more identifier automata accepted a finalized span with valid boundaries. It preserves every accepting pattern and variant tag without asserting a confirmed identifier type.
- The deterministic resolver applies each accepting pattern's `classification_requirement` using the format, any active validator, bounded inline context, and the optional adjacent-DOCX-table relationship selected by Decision 023. The initial `redaction_requirement` is fixed to `FORMAT_SUFFICIENT` under Decision 025.
- Every selected lexical match becomes an `ActionableFinding` supplied to redaction and ordinary review results; missing classification context does not filter it out.
- A classification may be specific, `OVERLAPPING_FORMATS`, `CONTEXT_REQUIRED`, or another explicit unresolved status without changing masking. The review view lists all matching types as possibilities alongside the classification and its evidence.
- Scanner priority is deterministic operational tie-breaking only. It never removes accepting tags or supplies classification evidence.

### Pattern-language notation

- The restricted catalog language uses double-quoted exact literals. Whitespace outside literals is ignored; an accepted space is written as `" "`.
- The Markdown research catalog and the future YAML catalog use the same notation so displayed expressions can be parsed without an undocumented translation.

### Verification tiers

- Exact finite-state checks cover tagged ε-NFA-to-DFA equivalence and completed-to-minimized tagged-DFA observable equivalence.
- A limited property-based sample over complete synthetic input strings supplements exact checks. Chunk independence is deferred with the resumable chunked-input API under Decision 023.
- Compact format fixtures collectively cover the explicitly supported and prohibited adapter and exporter contracts without attempting every feature of PDF or DOCX.
- Direct unit and contract tests cover the stated privacy prohibitions and representative lifecycle transitions selected by Decision 021; only a few representative workflows run through the complete packaged application.

### Workflow safety details

- File input and pasted text share the same ephemeral session lifecycle.
- The review view and explicit human confirmation are mandatory before export.
- `BLOCKING` warnings prevent export; `ACKNOWLEDGEABLE` warnings permit export only after explicit acknowledgement and produce `EXPORTED_WITH_WARNINGS` when verification succeeds.
- Export never silently overwrites a destination, and the selected source path can never be an export destination.

### Decision precedence and remaining implementation selections

- When older general wording conflicts with this decision or a more specific later decision, the specific policy controls and the older wording is interpreted accordingly.
- The desktop shell, embedded browser engine, interface framework, and concrete bridge library remain implementation selections constrained by the accepted in-process allowlisted bridge contract. Selecting them does not change the architecture.
- Numeric operational limits, the supported Python minor version, and exact compatible dependency versions remain measured release parameters as already specified; they are not unresolved architectural choices.

### Rationale

The reconciliation makes the automata's formal claim precise: they recognize regular languages, every selected format-and-boundary match is masked, and deterministic catalog policy refines classification. It preserves conservative classification for overlapping numeric shapes, exact verification for the project's academic core, representative document testing for feasibility, and explicit human and export safeguards without expanding the prototype into a production-security project.

## Decision 021: Academic-prototype scope reductions

- **Status:** Accepted
- **Decision:** Preserve the architecture's core formal, privacy, and packaging boundaries while simplifying bridge presentation, lifecycle hardening, and release provenance for the first academic prototype.

### Bounded educational views

- Keep bridge records explicit and bounded, but do not build a reusable pagination subsystem for automata diagrams or traces.
- Prefer a complete view of one selected pattern's compilation pipeline when it fits within the configured display limit.
- Represent the larger combined automaton as a bounded summary or transition-table slice, and limit runtime traces to a selected finding or run.
- Every limited result states that it is truncated and reports `shown_count` and, when cheaply available, `total_count`; truncation is never silent.

### Proportionate lifecycle hardening

- Retain memory-first sessions, one active document, no document-derived persistence or browser storage, source-file immutability, and cleanup on success, cancellation, and handled failure.
- Use one session-generation token to reject stale interface records instead of tracking a graph of bridge handles.
- Defer automatic startup cleanup after an abnormal process termination, exhaustive testing of every lifecycle permutation, and a dedicated network-test harness. The application still performs no document-processing network calls, and the limitation around abnormal-process leftovers is documented.

### Minimal release provenance

- Retain locked dependencies, a pinned Python/toolchain version, a checked-in PyInstaller specification, one clean build script, a versioned Windows x64 ZIP, and a clean-machine packaged smoke test.
- Treat the source revision, lockfiles, catalog, build script, and release notes as sufficient initial provenance.
- Defer a generated build manifest and published checksum file until a course, evaluator, or actual distribution channel requires them.

### Rationale

These reductions remove reusable infrastructure and production-style assurance work that does not strengthen the prototype's central academic claim. Explicit truncation preserves honest educational output; the simpler session token preserves the no-persistence trust boundary for handled workflows; and locked, scripted builds remain reproducible enough for evaluation without establishing a formal software-supply-chain release process.

## Decision 022: Lean representations and phased vertical delivery

- **Status:** Accepted
- **Decision:** Keep the formal automata pipeline complete and deterministic while limiting serialization, educational presentation, export inspection, and format implementation to what directly supports the academic prototype.

### Serialization boundary

- Keep distinct immutable and validated in-memory IRs for every required compiler stage.
- Project those IRs one way into deterministic, bounded interface records and a small number of synthetic test snapshots.
- Do not initially provide durable serialized schemas, deserializers, migrations, or disk caches for every compiler stage. Recompile the versioned catalog at startup; add a final compiled-bundle cache only if measurement shows a meaningful startup problem.

### Educational interface

- The initial walkthrough focuses on one selected pattern and shows its expression, Thompson ε-NFA, determinized DFA, minimized DFA, representative transitions, transformation summaries, and a bounded runtime trace.
- Full combined-catalog graphs, complete subset inventories, full table-filling matrices, and interactive provenance overlays remain available as future enhancements rather than first-release requirements.
- The compiler and tests still construct and validate every accepted stage; reducing interface breadth does not remove a formal transformation from the executable pipeline.

### Export inspection

- Preserve irreversible regeneration, the `SanitizedDocument` type boundary, human review, warning acknowledgement, destination safety, temporary output, and publish-only-after-verification behavior.
- For the initial prototype, reopen the generated artifact, check basic structure, compare extractable text with expected sanitized content, and rescan that content.
- Rely on the exporter having no access to the source container to prevent copied annotations, attachments, metadata, form fields, scripts, and hidden source layers. Exhaustive post-generation enumeration of every possible PDF object class is deferred.

### Delivery milestones

1. Run small PDF and DOCX feasibility spikes early to validate the chosen libraries and packaged environment.
2. Complete the automata compiler, scanner, resolver, review flow, bounded educational views, paste/TXT ingestion, and TXT export as the first vertical milestone.
3. Add ordinary machine-readable PDF ingestion, page-level navigation, warnings, and regenerated PDF output as the second milestone.
4. Add the narrowed DOCX body-paragraph and ordinary-table contract through the same normalized-document boundary as the third milestone.
5. Finish with a small packaged end-to-end fixture for every accepted format.

These milestones order the work; they do not remove PDF or DOCX as accepted final formats. Decision 023 separately narrows the supported structures within those formats.

### Rationale

Deterministic in-memory IRs and bounded view projections preserve the project's formal evidence without creating a family of public storage formats. A selected-pattern walkthrough teaches the construction more clearly than an overwhelming combined-catalog display. Regeneration by construction plus proportional output checks provides credible privacy evidence without building a PDF-forensics subsystem. Finally, vertical milestones isolate automata defects from adapter defects while early feasibility spikes expose library or packaging problems before they become late surprises.

## Decision 023: Narrow document adapters and whole-input execution

- **Status:** Accepted
- **Decision:** Narrow the initial PDF and DOCX contracts, use precision-labelled coarse navigation anchors, limit structured context to one DOCX relationship, and implement the bounded DFA controller as a whole-input operation before considering a resumable chunked-input API.

### Supported document subset

- Accept ordinary machine-readable, unencrypted PDFs only when the adapter can justify a linear reading order. Preserve page boundaries and optional directly available bounding regions.
- Accept DOCX body paragraphs and ordinary non-nested tables. Formatting-split runs within a supported paragraph remain one logical text sequence.
- Defer PDF form values, geometric label inference, materially rotated or uncertain multi-column text, and DOCX headers, footers, footnotes, endnotes, nested tables, and unusual OOXML containers.
- Detect unsupported structures where practical. If a non-empty unsupported or unexamined structure could contain relevant text, issue `BLOCKING` and prohibit export. Use `ACKNOWLEDGEABLE` only when logical text coverage is trustworthy and the limitation concerns navigation precision or another non-material review aid.

### Source anchors

- Preserve exact zero-based half-open spans in normalized logical text for scanning, findings, and redaction.
- Use the best naturally available navigation anchor: exact offsets for paste/TXT, page or optional region for PDF, and body paragraph or ordinary table cell for DOCX.
- Label anchors as `EXACT`, `REGION`, or `CONTAINER`. Do not require a normalized span to round-trip through every parser fragment, PDF character box, or DOCX run.

### Context relationships

- Retain the strict bounded inline context rules for every format.
- Initially support only `ADJACENT_TABLE_LABEL`, connecting an approved label cell to a directly adjacent value cell in the same ordinary DOCX table row.
- Defer PDF form-field context, geometry-based relationships, and a general relationship-inference framework.

### Whole-input controller

- Supply one complete, size-limited `NormalizedDocument` to the scanner in memory. Process it deterministically from start to explicit end-of-input using the minimized tagged DFA and bounded candidate buffer.
- Preserve longest accepted prefix, complete accepting tags, equal-length priority, suffix reprocessing, structural boundaries, context resolution, masking, and trace semantics.
- Defer a public `feed`/`finish` API, resumable state across external chunks, and chunk-partition equivalence testing. The controller remains a finite-state construction that consumes a finite input, halts, and returns findings plus sanitized logical content.

### Precedence and rationale

This decision narrows Decisions 002, 004, 010, 011, 014, 015, 018, 020, and 022 wherever their older wording implies broader format coverage, exact source-fragment provenance, multiple structured relationship types, or mandatory chunked execution. It preserves the generated formal automata pipeline and exact automata-equivalence checks while removing document-engineering and streaming infrastructure that is not required to demonstrate the academic result.

## Decision 024: Remove LTO plate recognition

- **Status:** Accepted
- **Decision:** Remove the LTO plate family completely from the initial project because it is not part of the identifier list agreed by the project group.

This removal includes:

- the `LTO_PLATE` pattern and all of its variants;
- plate-specific approved context labels;
- plate-specific normalization and `ALNUM_BOUNDARY` use;
- LTO sources, validation notes, overlap notes, tests, priorities, and user-interface metadata; and
- the special policy case in which both classification and redaction required plate context.

The initial catalog now contains six families: PhilSys PCN, BIR TIN, SSS number, PhilHealth PIN, Pag-IBIG MID, and Philippine mobile numbers. Context handling remains useful for conservative classification of overlapping numeric formats, but no active family currently requires context for redaction. The catalog advances to version 1.0.0 because removing a previously specified accepted language is an incompatible catalog change.

## Decision 025: Format-based masking with evidence-based classification

- **Status:** Accepted
- **Date:** 2026-11-22
- **Decision:** Mask every selected span satisfying a supported identifier format and its boundary rules. Display all matching types as possible format matches, and use approved context only to refine classification among those types.

### Initial behavior

- All six families retain `FORMAT_SUFFICIENT` redaction. Missing, ambiguous, conflicting, or format-incompatible labels never suppress masking of an accepted span.
- Every finding retains all accepting pattern and variant tags. The review view distinguishes possible format matches from a specific classification supported by evidence.
- An approved, non-conflicting label may support a specific classification only when that type already accepts the span. Labels cannot repair an invalid format or establish issuance validity.
- A span with no accepted format-and-boundary match is not masked merely because a label exists.
- Collect lexical tags and context evidence from the original normalized text before replacement. This separates masking eligibility from classification certainty without requiring a second scan of masked text or a separate physical pass.
- Export the same generic `[REDACTED]` marker for every actionable finding. Detailed classifications remain in the local review interface.

### Verification and precedence

For the same accepted span, compare cases with no label, an approved label, conflicting labels, and a label for a type that does not accept the span. Masking and the complete accepting-tag set must remain unchanged; classification may change only when the evidence supports it. Also test that a label paired with an invalid shape does not create a finding.

This clarification supersedes earlier wording in Decisions 002, 003, 011, and 020 that permits context-dependent redaction or withholding an accepted span from ordinary findings because no label exists. Label-dependent masking is outside the initial scope and requires a separate accepted decision before implementation. Catalog version 1.0.1 records this clarification; accepted languages and the existing policy table values are unchanged.

## Decision 026: Demonstration-first delivery

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decision:** Deliver a working academic demonstration on a prepared Windows 11 x64 machine. Installation-free deployment and portable packaging are not acceptance requirements.

### Setup and runtime

- Run the desktop app from a documented Python environment using a project declaration, a tested dependency lock, and recorded Python/tool versions.
- Retain pywebview, its explicit `edgechromium` renderer, the in-process allowlisted bridge, and local interface assets. Use installed Evergreen WebView2 rather than a bundled Fixed Version runtime.
- Python, dependencies, and WebView2 may be installed before the demonstration. Document processing remains local and offline; this decision does not authorize document uploads or remote interface dependencies.
- Record the actual machine configuration and installed runtime version for the rehearsal. Missing prerequisites produce an explicit setup error, not fallback to an older renderer.

### Development and verification

- Replace packaged-shell feasibility with a small direct-HTML window, representative synthetic graph/trace, and one Python bridge call. Run it in the prepared environment without building an executable distribution.
- Preserve early adapter feasibility checks and the formal-core, paste/TXT, PDF, and narrowed-DOCX milestones. Packaging is not a prerequisite to those milestones or to accepting the passing dependency lock.
- Verify the complete demonstration on the actual prepared machine with synthetic fixtures, review/export gates, offline operation, source/destination safety, and representative cancellation/failure/replacement flows.
- Keep exact automata checks, catalog behavior, privacy boundaries, measured limits for the supported profile, local asset licenses, and reproducible setup instructions.
- A PyInstaller build, packaging specification/script, portable ZIP, bundled browser runtime, and clean-machine launch without Python are optional future distribution work. Add them only when an actual deliverable requires them.

### Precedence and rationale

This decision supersedes packaging and installation-free delivery expectations in Decisions 006, 008, 015, 019, 021, and 022 wherever they require packaged validation, an executable artifact, or a clean-machine release. It also supersedes the Fixed Version runtime and packaging gates in the prior implementation selections. Other constraints in those decisions remain in effect.

The project's goal is to demonstrate a working app and its formal automata behavior. Preparing a known machine is acceptable, so distribution work does not justify delaying functional development. REQ-012, the architecture, implementation plan, and testing strategy now express demonstration readiness rather than future user deployment convenience.

## Decision 027: Regenerated sanitized DOCX output

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decision:** Accept newly generated sanitized `.docx` as an output format alongside redacted UTF-8 TXT and newly generated sanitized PDF. This records the explicitly accepted scope of the existing DOCX exporter; it does not add a new implementation or broaden input coverage.

### Output contract

- Accept only a validated `SanitizedDocument`, containing sanitized logical text and safe structural information. Generate a fresh minimal OOXML package with readable paragraphs and ordinary tables.
- Do not edit or return the original DOCX container. Do not copy source metadata, headers, footers, comments, revisions, annotations, embedded images, attachments, or other hidden source structures. Fixed application-generated metadata is permitted.
- Preserve the generic `[REDACTED]` marker and the prohibition on reversal maps. Exact source formatting and layout preservation remain outside scope.
- Reopen the temporary candidate, require the expected package parts and well-formed XML, extract text with `docx2python`, and compare its non-whitespace code-point sequence with expected sanitized logical content. Normalize line endings and remove Unicode whitespace only; do not discard punctuation, digits, or arbitrary controls. Require zero actionable matches on rescan.
- Whitespace-insensitive comparison checks text sequence, not layout fidelity. Use synthetic paragraph/table fixtures and roundtrip tests for the supported structure. Fail safely for invalid XML characters or verification errors; TXT fallback remains available after the same review gates.
- Retain explicit review confirmation, acknowledgement of acknowledgeable warnings, non-overridable blocking warnings, source-path protection, explicit overwrite confirmation, single-worker coordination, generation/cancellation checks before publication, atomic publication, and temporary-output cleanup.

### Verification and precedence

`tests/test_phase5_docx_pipeline.py` checks regenerated DOCX output, every output
ZIP member for synthetic identifier leakage, roundtrip recognition, cross-format
export, invalid XML characters, and the sanitized-only boundary.
`tests/test_export_worker.py` covers coordination and cancellation for all three
output formats; `tests/test_phase6_hardening_and_demo.py` covers demonstration flows.

This decision supersedes only the TXT/PDF-only output wording in Decisions 004,
014, and 016 and their earlier summaries. Their bodies remain historical records; the
other privacy, verification, ingestion, and publication constraints remain in
effect. DOCX input support and its narrowed coverage policy are unchanged.
