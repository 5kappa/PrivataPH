# Repository instructions

## Read context as needed

Start with the user's request and the files it directly concerns. Read only the
documentation sections needed to understand or verify that task; the map below
is a lookup guide, not a required reading list. Expand to related contracts or
decisions when the task crosses boundaries or leaves a question unresolved.
Use README.md for onboarding and IMPLEMENTATION_PLAN.md when choosing or planning
development work. Reuse context already read unless it has changed.

The prototype now has source, synthetic fixtures, `pyproject.toml`, and a tested
`uv.lock`. See README.md for verified setup, launch, and test commands; do not
assume additional build or packaging scripts exist.

## Authority and scope

- Product behavior and acceptance: [PRD.md](docs/PRD.md).
- Identifier languages and policies: [PATTERN_CATALOG.md](docs/PATTERN_CATALOG.md).
- Current design and contracts: [ARCHITECTURE.md](docs/ARCHITECTURE.md).
- Verification methods: [TESTING.md](docs/TESTING.md).
- Decision history and supersession: [DECISIONS.md](docs/DECISIONS.md).
- Delivery order and immediate next task: [IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md).

Consult the owning section when its rules affect the task. Resolve
conflicts explicitly. Archive files and generated graphs are historical or derived
context, not active requirements. Use `pyproject.toml` and the tested `uv.lock`;
historical candidate pins are not a replacement for that lock.

## Working conventions

- Make the smallest complete change for the current task; avoid speculative
  infrastructure, broad refactors, and unrelated dependency changes.
- Preserve the UI-independent formal core and inward dependency direction.
  Keep adapters, orchestration, bridge, and sanitized-only exporters separate.
- Keep decision IDs stable. New proposals are not accepted decisions until chosen.
- Use synthetic fixtures and safe diagnostics. Never introduce real PII, secrets,
  participant documents, raw-value logs, or document-derived persistent state.
- Explain the purpose of meaningful work and report changes and verification.
  Personal teaching preferences belong to the individual session unless the team
  explicitly adopts them; follow the current user's instructions.
- Do not stage, commit, publish, or delete historical sources unless requested.

## Commands and verification

Verified setup, run, and test commands are recorded in README.md, with evidence
and limitations in docs/TESTING.md. Use the project declaration and lock for
dependencies; do not install historical candidates independently. Portable build
and packaging work remains optional under Decision 026.

For documentation changes, check affected links, anchors, and cross-references;
verify catalog content, decision IDs, or status claims when the edit touches them.
For code, consult the relevant verification guidance in TESTING.md and run the
applicable checks once implemented; report unrun checks
honestly. Measurements must record inputs, versions, configuration, and limitations.

## File policy

Root `graphify-out/`, the entire root `archive/`, local input/output data,
environments, caches, and build outputs are excluded by .gitignore. Do not
blanket-ignore PDF/DOCX files: future synthetic fixtures may need to be tracked.
Do not use an old generated graph after a documentation migration without a rebuild.
