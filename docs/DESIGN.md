---
name: PrivataPH
description: Warm-red accents on white document surfaces.
colors:
  surface: "#FFFFFF"
  canvas: "#FAF8F6"
  text: "#292321"
  text-secondary: "#6C625D"
  accent: "#B84435"
  accent-hover: "#97372C"
  selection: "#FBECE8"
  border: "#DDD5CF"
spacing:
  control-gap: "8px"
  group-gap: "16px"
  section-gap: "24px"
  panel-inset: "24px"
typography:
  heading:
    fontFamily: "Atkinson Hyperlegible Next"
    fontWeight: 700
  body:
    fontFamily: "Atkinson Hyperlegible"
    fontWeight: 400
---

# PrivataPH Visual Design

## Overview

PrivataPH uses white document surfaces, warm neutral backgrounds, charcoal text,
and restrained warm-red highlights. The interface should feel clear and composed,
with color helping users identify actions and selection without competing with
sensitive document content or formal evidence.

Recorded 2026-12-07. The palette is implemented in the shared stylesheet for
Review and Automata. The selected typography is implemented through locally
bundled fonts. User visual verification remains pending for both palette and type.
The hexadecimal colors are screen-color choices, not official Pantone matches.
No specific Pantone swatch has been selected.

## Colors

The frontmatter defines the target color values. Apply them by semantic role:

| Role | Color | Application |
| --- | --- | --- |
| Surface | `#FFFFFF` | Document previews, findings, diagram and reference panels |
| Canvas | `#FAF8F6` | Workspace background and unboxed footer |
| Text | `#292321` | Headings, body text and control labels |
| Secondary text | `#6C625D` | Explanations, supporting text and metadata |
| Accent | `#B84435` | Primary actions, links, active controls and slider fills |
| Accent hover | `#97372C` | Hover state for primary actions |
| Selection | `#FBECE8` | Selected workspace tabs and format options |
| Border | `#DDD5CF` | Subtle panel boundaries and separators |

Supporting control tokens use `#8D807A` outlines, white neutral-button surfaces,
`#F2ECE8` hover/code surfaces, and `#F0EDE9` disabled surfaces with `#D1C7C1`
disabled borders. Disabled labels retain the secondary-text color; controls are
not faded as a whole. Native checkbox, radio and slider accents use the brand red.

Use accent-colored text on the pale selection surface. Primary buttons use white
text on the solid accent. Keep panel headings charcoal. Reserve strong accent
fills for actions and interactive selection rather than decorative panel fills.

Brand red does not replace functional status colors. Blocking warnings and errors
need explicit labels and alert semantics, plus a distinct dark-crimson treatment.
The existing dark-crimson error text (`#82071E`) and existing error surfaces and
borders are retained; this pass does not introduce a replacement status palette.
Preserve existing success, warning, finding-highlight and diagram semantic colors
until a separate, explicitly reviewed change establishes their replacements.

The subtle border color is not sufficient by itself to identify interactive
controls. Inputs, focus indicators and slider boundaries need stronger contrasting
outlines or another clear non-color cue, checked against the actual surface.

Check normal text at a minimum 4.5:1 contrast; large text and required non-text
control indicators at 3:1. Check hover, selected, focused and disabled treatments
in context. Do not reduce the opacity of an entire control as a substitute for
designing its state.

## Typography

The selected interface pairing is Atkinson Hyperlegible Next Bold with
Atkinson Hyperlegible (the original proportional family, not Mono).

| Role | Family | Weight | Application |
| --- | --- | --- | --- |
| Headings | Atkinson Hyperlegible Next | 700 (Bold) | Main introduction, section headings and subheadings |
| Body and controls | Atkinson Hyperlegible | 400 (Regular) | Body text, explanations, buttons, tabs, selectors and labels |

Use the actual bold face for headings rather than synthesizing bold from a
regular font. The bundled Next variable font is selected at weight 700; existing
semantic emphasis (`strong`/`b`) also uses this real bold face. Body and control
labels use the original regular family at weight 400, without synthetic semibold. Keep headings charcoal and supporting copy in the warm secondary
text color. Preserve the agreed heading hierarchy, spacing and responsive layout;
the family choice alone does not authorize changing copy or sizes.

This selection does not choose Atkinson Hyperlegible Mono. Existing monospace
styling for formal expressions, state IDs, offsets and evidence codes remains
until a separate technical-text font decision is made.

Bundle font assets locally with their license notices so runtime rendering does
not depend on an external font service. Before applying the fonts, verify the
actual files cover the application's letters, numerals, accents and formal
symbols, including `0/O`, `1/I/l`, `ñ`, `ε` and `→`, and retain suitable fallbacks.

Implemented 2026-12-07. Both fonts and their SIL Open Font License notices are
bundled under [assets/vendor/atkinson](../assets/vendor/atkinson/README.md), with
pinned source revisions and SHA-256 checksums. The direct-HTML builder embeds the
font bytes as data URLs; no runtime HTTP server or external font request is needed.
Font display uses swap, and the existing type sizes, spacing and layout are retained.

The selected font files cover the Latin character checks (`0/O`, `1/I/l`, `ñ`, `Ñ`)
but omit `ε` and `→`. Retain Segoe UI, Segoe UI Symbol and generic sans-serif in
the fallback stacks. Segoe UI coverage for those two symbols was verified on the
development Windows installation. Existing technical monospace text and the Noto
Sans document-export fonts are unchanged.

Screenshot-free WebView2 checks confirm both embedded font faces load, headings
resolve to Next at weight 700, body/buttons resolve to the original family at 400,
and technical code retains Consolas. User visual and screen-reader verification
remain pending.

## Layout

Preserve the layout agreed through user screenshot review: shared workspace
navigation, centered Review introduction, compact findings table, responsive
review/export columns and Automata explorer with expandable references.
Keep the existing page gutters and 24px panel padding. Footer notices remain
unboxed, use the available width, and retain the centered repository link.

Spacing/alignment refinement implemented 2026-12-08:

- Use 8px within control groups, 16px between related groups/panels, and 24px
  between workspace sections. Avoid combining per-card bottom margins with grid
  gaps. Active workspaces use vertical gaps; hidden workspaces remain hidden.
- Align Review's unboxed confirmation/export content with preview-panel content
  insets. Match export-action height to its format selector. Preserve the centered
  input region and the existing responsive stacking order.
- Match Automata selector widths and bottom-align their controls. Keep diagram
  and trace aligned at the top; let the trace panel use its content height rather
  than stretching it to the diagram height.
- Let Appearance sliders share a responsive grid with aligned numeric outputs.
  Preserve all controls, values, graph height, viewport behavior and trace identity.
- Keep a 32px minimum button height, with 44px for the Export action. Allow labels
  and control groups to wrap rather than changing DOM/keyboard order.

Screenshot-free geometry checks at 1120x740 and 880x600 verify spacing, selector
widths, panel insets and Review action alignment. User visual acceptance remains
pending.

## Elevation & Depth

Keep the current flat presentation: white panels separated from the warm canvas
by restrained borders. Do not introduce decorative gradients, colored shadows,
or additional card containers as part of applying this palette.

## Shapes

Preserve the existing panel and control shapes and radii. A later control-styling
pass may refine them explicitly; palette application alone should not change them.

## Components

- Primary buttons: warm-red fill, white text, deep-brick hover.
- Secondary buttons: neutral surfaces, charcoal labels and clear outlines.
- Tabs and format selectors: pale-blush selection with warm-red text; retain
  selected-state semantics and keyboard behavior.
- Sliders: warm-red thumb and active track; a neutral remaining track with adequate
  contrast. Preserve numeric outputs, labels and disabled behavior.
- Links and focus: use the accent where contrast permits; retain underlines or
  other identifiable link cues and a clearly visible keyboard focus indicator.
- Alerts: communicate warning/error severity through text and structure as well
  as color. A normal red primary button must not be mistaken for an error.
- Findings: keep the compact table; show the exact extracted matched text above
  its location in the same column, without adding a new table column.
- Live trace rows: keep the step summary and a right-hand Consumed column.
  Use readable whitespace labels and a dash for steps consuming no new input;
  reprocessed input may appear again. These values are ephemeral UI derivations,
  not additions to serialized trace metadata.
- Automata: preserve the existing incoming/outgoing/self-loop colors and patterns,
  amber trace priority, state identities, selection rules and visibility controls.
  The general UI accent is not a replacement graph-category color.

## Do's and Don'ts

- Apply colors through shared semantic tokens rather than scattered literals.
- Preserve all findings, accepting tags, classification evidence and trace
  correspondence; presentation must not change recognition or masking.
- Preserve mandatory review, warning and export gates, source safety and session
  cleanup. The [PRD](PRD.md) and [architecture](ARCHITECTURE.md) remain authoritative.
- Keep the currently agreed layout while applying the palette.
- Use synthetic inputs and screenshot-free automated checks. The user provides
  screenshots and performs visual verification; do not autonomously inspect the
  running application visually or capture screenshots.
- Record implementation and acceptance evidence in the existing
  [fix list](FIX_LIST.md); this document is not evidence that styling has shipped.
