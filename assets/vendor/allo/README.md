# Allo interface font

Allo 1.2.4 by Josh Puckett, downloaded 2026-12-08 from the
[official release archive](https://allo.joshpuckett.me/downloads/Allo-1.2.4.zip).
Redistributed under the bundled [SIL Open Font License 1.1](OFL.txt).

`Allo-ROND0.woff2` is a modified build of the archive's
`fonts/variable/AlloVariable.ttf`: roundness is fixed at `ROND=0`, with all glyphs
and the original weight (100–900) and optical-size (9–32) axes retained.
The UI uses weights 400 and 700, with automatic optical sizing. Fixing roundness
also applies the intended shape to canvas graph labels. The upstream static and
Friendly builds use roundness 50 and do not meet this application's design.

The compact WOFF2 is embedded once as a data URL by `privataph/ui/app.py`.
The full upstream TTF and full-axis WOFF2 exceeded the observed WebView2
NavigateToString limit when embedded in the application. The size regression
check counts UTF-16 bytes, matching the .NET string delivered to WebView2.
No font service, runtime HTTP server, or extra project dependency is required.

Verified character coverage includes `0/O`, `1/I/l`, `ñ`, `Ñ` and `→`.
Epsilon (`ε`) is absent; Segoe UI / Segoe UI Symbol / sans-serif remain fallbacks.
Existing technical monospace styles and Noto Sans document-export fonts remain.

## Provenance

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| Official `Allo-1.2.4.zip` | 5770738 | `8ad61ce18b8b95eafc9f4ed1d062d53f8705600d7cece0fe5fee52907eeb9ad3` |
| Archive `AlloVariable.ttf` | 2458404 | `216d1457416fe16c097c5d803f0e13e623f29d099b137defb2789d0131c93c75` |
| Bundled `Allo-ROND0.woff2` | 299156 | `08cda1fb9f5721d185312fa0a2c4a4e9fbe11576dc4f96c637bf74b3ff76fedd` |
| Bundled `OFL.txt` | 4433 | `abd0d6f604be7d1471efaa0bf89bca030d4a666437bfb507b85974d127902690` |

## Reproducing the bundled font

Use FontTools 4.63.0 and Brotli 1.2.0 as offline asset-authoring tools, outside
the application's locked environment. These versions were already installed
on the development machine; they are not application dependencies. Extract the
verified archive, then run from its directory:

```python
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

source = TTFont("fonts/variable/AlloVariable.ttf", recalcTimestamp=False)
font = instantiateVariableFont(source, {"ROND": 0}, inplace=False)
font.flavor = "woff2"
font.save("Allo-ROND0.woff2")
```

Preserving the original timestamp makes the recorded output reproducible.
Verify the output checksum before replacing the bundled file.
