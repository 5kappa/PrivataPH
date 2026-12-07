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
    fontFamily: "Allo"
    fontWeight: 700
    fontVariationSettings: '"ROND" 0'
  body:
    fontFamily: "Allo"
    fontWeight: 400
    fontVariationSettings: '"ROND" 0'
---

# PrivataPH Visual Design

## Overview

PrivataPH uses white document surfaces, warm neutral backgrounds, charcoal text,
and restrained warm-red highlights. The interface should feel clear and composed,
with color helping users identify actions and selection without competing with
sensitive document content or formal evidence.

Recorded 2026-12-07; typography selection updated 2026-12-08. The palette is
implemented in the shared stylesheet for Review and Automata. Allo is the selected
typography, implemented through a locally bundled variable font. User visual
verification remains pending for the palette and the new typography.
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

The selected interface family is [Allo](https://allo.joshpuckett.me/), using Bold
for headings and Regular for body text and controls. Set its roundness axis
(`ROND`) to `0` in both roles. Implemented as of 2026-12-08.

| Role | Family | Weight | Application |
| --- | --- | --- | --- |
| Headings | Allo | 700 (Bold) | Main introduction, section headings and subheadings |
| Body and controls | Allo | 400 (Regular) | Body text, explanations, buttons, tabs, selectors and labels |

Select weight 700 from Allo's variable font for headings and existing semantic
emphasis (`strong`/`b`), rather than synthesizing bold. Body and control labels
use weight 400, without synthetic semibold. Apply `font-variation-settings:
"ROND" 0` explicitly to both roles so neither inherits a different roundness.
Keep headings charcoal and supporting copy in the warm secondary
text color. Preserve the agreed heading hierarchy, spacing and responsive layout;
the family choice alone does not authorize changing copy or sizes.

Existing monospace styling for formal expressions, state IDs, offsets and
evidence codes remains until a separate technical-text font decision is made.

Bundle font assets locally with their license notices so runtime rendering does
not depend on an external font service. Before applying the fonts, verify the
actual files cover the application's letters, numerals, accents and formal
symbols, including `0/O`, `1/I/l`, `ñ`, `ε` and `→`, and retain suitable fallbacks.

### Current implementation: Allo

[Allo 1.2.4 and its license](../assets/vendor/allo/README.md) are bundled locally.
The modified WOFF2 fixes `ROND` at 0 while retaining variable weight and automatic
optical size. Roundness is also explicit in CSS for both typography roles and
controls. The direct-HTML builder embeds one font face at weights 400–700, with
swap display and a roundness default for canvas rendering. Graph labels use Allo
Regular; existing DOM technical monospace styles and Noto Sans exports remain.

The font covers `0/O`, `1/I/l`, `ñ`, `Ñ` and `→`; epsilon (`ε`) uses the retained
Segoe UI / Segoe UI Symbol / sans-serif fallback stack. State-label fitting
measures at the actual candidate font size because optical-size metrics do not
scale linearly. Existing type sizes, hierarchy and responsive layout are retained.

Current verification is recorded in
[TESTING.md](TESTING.md#allo-interface-typography--2026-12-08).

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
- Runtime trace panel: order scope, playback controls and dimming, then Trace
  steps, then Step details. Keep the event count beside Trace steps, disclosing
  partial counts only when capped. Use shared aligned Step/Input/Action columns,
  one-based step numbers and native row buttons with a selected-step indicator.
  Keep the list header visible and scroll the selection inside the list.
- Step details: use a label/value grid for the DFA transition, symbol class,
  controller transition, buffered-character count, accepting tags and source
  unit/offset. Do not repeat the step number, input or action. Let long values
  wrap and preserve the same vertical order at narrower widths.
- Trace input values: use readable whitespace labels and a dash for steps
  consuming no new input, with an accessible description on the value. No
  explanatory paragraph belongs between the list and Step details. These values
  remain ephemeral UI derivations, not additions to serialized trace metadata.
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
