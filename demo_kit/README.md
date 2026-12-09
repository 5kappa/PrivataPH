# PrivataPH Synthetic Offline Demo Kit

All files in `demo_kit/` contain **100% synthetic placeholder values** (zero real personal data).

| File | Purpose | Expected Outcome |
| --- | --- | --- |
| `01_paste_and_txt_showcase.txt` | Paste & UTF-8 TXT input covering all 6 identifier families, overlapping 12-digit IDs (unlabeled, inline-labeled, conflicting), non-BMP emoji UTF-16 offset, 17-digit boundary edge case, invalid labeled shape, and untouched free-form name | 10 findings redacted to `[REDACTED]`; TXT & DOCX exports verified (PDF blocked cleanly by Noto font check on `📄`) |
| `02_ordinary_text_document.pdf` | Ordinary 2-page upright single-column PDF with visual line wrap (`[wrapped]`) and page-break digit boundary (`123456` / `7890`) | 5 findings redacted; regenerated PDF & TXT exports verified with zero rescan hits |
| `03_ineligible_scanned_image_only.pdf` | Image-only raster PDF with zero machine-readable text layer | Rejected safely with `PDF_IMAGE_ONLY` (OCR out of scope) |
| `04_ordinary_split_runs_and_table.docx` | Ordinary DOCX with split `<w:r>` runs (`[split-runs]`), `<w:br/>` hard break, and `ADJACENT_TABLE_LABEL` 2-col vs non-adjacent 3-col table cells | 6 findings redacted; regenerated DOCX, PDF & TXT exports verified with zero rescan hits |
| `05_foi_memorandum_sample.pdf` | 3-page synthetic Philippine FOI disclosure memorandum with official header, narrative legal basis, visual line wrap, 3 beneficiary record cards, field notes, and signatory block | 15 findings across all 6 ID families redacted (0 blocking warnings); regenerated PDF, TXT & DOCX exports verified with zero rescan hits |

## Launch Command (Windows PowerShell, Offline)

```powershell
.\.venv\Scripts\python.exe -m privataph
```
