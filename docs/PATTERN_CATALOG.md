# PrivataPH Pattern Catalog

- **Catalog version:** 1.0.1
- **Research date:** 2026-10-17
- **Policy clarification date:** 2026-11-22
- **Status:** Group-agreed six-family initial specification; YAML encoding pending implementation
- **Scope:** Lexical recognition of the six identifier families selected for the PrivataPH academic prototype

## Purpose

This catalog defines the identifier languages from which PrivataPH will generate regular-expression syntax trees, ε-NFAs, DFAs, and minimized tagged DFAs. It separates three claims that must not be conflated:

1. **Lexical match:** the text has an accepted shape.
2. **Algorithmic validation:** a published check-digit or structural rule accepts the normalized value.
3. **Issuance validation:** the responsible agency confirms that the identifier exists and is assigned.

The automata engine can establish the first claim. It may establish the second when a sufficiently precise public algorithm is available. It cannot establish issuance without an authorized agency service, which is outside the initial project scope.

## Versioning policy

The catalog uses semantic versioning:

- **Major:** incompatible changes to identifier meaning, normalization, or previously accepted forms.
- **Minor:** backward-compatible addition of an identifier family or display variant.
- **Patch:** source, explanation, or test-data corrections that do not change the accepted language.

Every future catalog change must record its source, review date, accepted-language effect, and corresponding test changes.

Version 1.0.0 establishes the agreed initial family set and removes the previously proposed LTO plate family, its context labels, variants, sources, and tests. Because removing an accepted language is incompatible with catalog 0.1.1, the change uses a major version.

Version 1.0.1 clarifies the existing six-family policy without changing accepted languages or table values: every selected format-and-boundary match is redacted, all matching types are shown as possibilities, and approved labels refine classification only. Label-dependent masking is outside the initial scope.

## Pattern notation

The expressions below are language specifications, not final JavaScript regular expressions.

- `D` means one ASCII digit in `[0-9]`.
- `D{n}` means exactly `n` repetitions.
- An exact literal containing one or more characters is enclosed in double quotes, such as `"-"`, `"09"`, or `"+63"`.
- `X | Y` means either alternative.
- Parentheses group an expression.
- Whitespace outside a quoted literal is ignored as expression formatting. A space that belongs to the accepted language is written as `" "`.
- `NUM_BOUNDARY` means the immediately adjacent source character, when present, is not an ASCII digit.
- Start-of-input and end-of-input satisfy every boundary.

Boundaries are part of scanner behavior but are not included in the masked span.

## Catalog summary

Lower numeric priority wins an equal-length operational tie. Every accepting tag is still retained, and priority never supplies classification evidence.

| Pattern ID | Identifier | Normalized shape | Classification requirement | Redaction requirement | Default priority |
| --- | --- | --- | --- | --- | --- |
| `PHILSYS_PCN` | PhilSys Card Number | 16 digits | `CONTEXT_REQUIRED` | `FORMAT_SUFFICIENT` | 10 |
| `BIR_TIN` | BIR Taxpayer Identification Number | 9-digit base; optional 3-, 4-, or 5-digit branch code | `CONTEXT_REQUIRED` | `FORMAT_SUFFICIENT` | 20 |
| `SSS_NUMBER` | SSS Social Security Number | 10 digits | `CONTEXT_REQUIRED` | `FORMAT_SUFFICIENT` | 30 |
| `PHILHEALTH_PIN` | PhilHealth Identification Number | 12 digits | grouped `2-9-1`: `FORMAT_SUFFICIENT`; compact: `CONTEXT_REQUIRED` | `FORMAT_SUFFICIENT` | 40 |
| `PAGIBIG_MID` | Pag-IBIG Membership Identification Number | 12 digits | grouped `4-4-4`: `FORMAT_SUFFICIENT`; compact: `CONTEXT_REQUIRED` | `FORMAT_SUFFICIENT` | 50 |
| `PH_MOBILE` | Philippine mobile number | `09` plus 9 digits, or `+63` plus `9` and 9 digits | `FORMAT_SUFFICIENT` | `FORMAT_SUFFICIENT` | 60 |

All initial redaction requirements are fixed to `FORMAT_SUFFICIENT`; the initial implementation does not support `CONTEXT_REQUIRED` redaction. `CONTEXT_REQUIRED` in the classification column controls only whether a specific type may be reported. Missing or conflicting labels never suppress masking of an accepted span. The review view retains all matching types as possible format matches even when an approved label supports one specific classification. These policies do not establish whether an identifier was genuinely issued.

### Approved context labels

Inline matching is ASCII case-insensitive and collapses consecutive horizontal whitespace inside a listed label to one logical space. Other punctuation is literal. The same normalized labels may be used by the initial structured-context relationship: an explicitly adjacent DOCX table label cell associated with its value cell.

| Pattern ID | Approved label variants |
| --- | --- |
| `PHILSYS_PCN` | `PCN`; `PhilSys Card Number`; `National ID Card Number` |
| `BIR_TIN` | `TIN`; `Taxpayer Identification Number` |
| `SSS_NUMBER` | `SS Number`; `SSS Number`; `Social Security Number` |
| `PHILHEALTH_PIN` | `PhilHealth PIN`; `PhilHealth Identification Number` |
| `PAGIBIG_MID` | `Pag-IBIG MID`; `Pag-IBIG MID Number` |
| `PH_MOBILE` | `Mobile Number`; `Mobile No.`; `Cellphone Number` |

## 1. PhilSys Card Number

- **Pattern ID:** `PHILSYS_PCN`
- **Official name:** PhilSys Card Number (PCN), also described in newer PSA material as the National ID Card Number
- **Normalized value:** exactly 16 ASCII digits
- **Boundary:** `NUM_BOUNDARY` on both sides
- **Maximum accepted display length:** 19 characters

### Active lexical forms

```text
D{16}
D{4}"-"D{4}"-"D{4}"-"D{4}
```

The compact and four-group hyphenated forms are both evidenced by official PhilSys materials. Normalization removes the three internal hyphens.

### Classification and validation

- A 16-digit lexical match alone is not proof that a value is a PCN; other number systems can have the same length.
- An approved `PCN`, `PhilSys Card Number`, or `National ID Card Number` label is required for specific `PHILSYS_PCN` classification; format alone remains sufficient for privacy-protective redaction.
- No public offline issuance-validation or check-digit rule is recorded in this catalog version.
- The separate permanent PhilSys Number (PSN) has 12 digits and is deliberately excluded from the active catalog because it is not one of the requested identifier families.

### Sources

- [PSA and BSP explanation of the 16-digit PCN and 12-digit PSN](https://psa.gov.ph/content/psa-bsp-promote-philid-card-security-and-verification-features)
- [Official PhilSys Check example using a `4-4-4-4` PCN](https://verify.philsys.gov.ph/)
- [PSA Digital National ID advisory showing a compact 16-digit card number](https://philsys.gov.ph/wp-content/uploads/2024/06/Public-Advisory-on-the-acceptance-of-digital-National-ID.pdf)

## 2. BIR Taxpayer Identification Number

- **Pattern ID:** `BIR_TIN`
- **Official name:** Taxpayer Identification Number (TIN)
- **Normalized value:** a 9-digit TIN proper, optionally followed by an official branch-code representation
- **Boundary:** `NUM_BOUNDARY` on both sides
- **Maximum accepted display length:** 17 characters

### Active lexical forms

Base TIN:

```text
D{9}
D{3}"-"D{3}"-"D{3}
```

Branch-qualified TIN:

```text
D{12} | D{13} | D{14}
D{3}"-"D{3}"-"D{3}"-"(D{3} | D{4} | D{5})
```

Normalization removes internal hyphens but retains the semantic split between the first 9 digits and the branch-code suffix.

### Why the catalog contains several lengths

Official BIR systems and forms coexist with different branch-code widths:

- 9-digit TIN plus a 3-digit branch code: 12 digits total;
- 9-digit TIN plus a 4-digit branch code: 13 digits total; and
- 9-digit TIN plus a 5-digit branch code: 14 digits total.

The catalog therefore does **not** use a loose `D{9,14}` rule, which would incorrectly admit 10- and 11-digit values. Each supported length is an explicit alternative.

### Classification and validation

- Unlabeled 9-, 12-, 13-, or 14-digit sequences are too generic to classify specifically as TINs.
- Specific `BIR_TIN` classification requires an approved inline label such as `TIN` or `Taxpayer Identification Number`, or the same approved label in an explicitly adjacent DOCX table label cell.
- This catalog does not claim to verify registration or taxpayer existence.
- No public offline check-digit algorithm is recorded in this catalog version.

### Sources

- [BIR Revenue Regulations No. 16-2005: 9-digit TIN plus 3-digit branch code](https://bir-cdn.bir.gov.ph/BIR/pdf/26116rr16-2005.pdf)
- [BIR Revenue Regulations No. 7-2012: 9-digit TIN proper plus a 4-digit branch code](https://bir-cdn.bir.gov.ph/BIR/pdf/63012RR%207-2012.pdf)
- [BIR RMC No. 25-2024 Annex A: separate 9-digit TIN and 4-digit branch-code fields](https://bir-cdn.bir.gov.ph/BIR/pdf/RMC%20No.%2025-2024%20Annex%20A.pdf)
- [BIR RMC No. 66-2024 Annex A: 9-digit TIN plus 5-digit branch code](https://bir-cdn.bir.gov.ph/BIR/pdf/RMC%20No.%2066-2024%20Annex%20A.pdf)
- [BIR Form 1701-MS August 2024 guide: 14-digit TIN with a 5-digit branch code](https://bir-cdn.bir.gov.ph/BIR/pdf/1701-MS%20Guide%20August%202024%20ENCS_Final.pdf)

## 3. SSS Social Security Number

- **Pattern ID:** `SSS_NUMBER`
- **Official name:** Social Security Number or SS Number
- **Normalized value:** exactly 10 ASCII digits
- **Boundary:** `NUM_BOUNDARY` on both sides
- **Maximum accepted display length:** 10 characters in catalog version 0.1.1

### Active lexical form

```text
D{10}
```

Official current SSS instructions require a 10-digit number without spaces or dashes for electronic entry, and an official contribution form supplies compact 10-digit examples.

The frequently encountered `2-7-1` hyphenated presentation is not active in version 0.1.1 because the reviewed official sources did not establish it as an accepted agency format. It may be added in a later minor catalog version if an authoritative source or representative document corpus supports it.

### Classification and validation

- Use the term `SS Number`, not `SSS ID`, because the number identifies the member while an SSS or UMID card is a separate artifact.
- A bare 10-digit number is not uniquely an SS Number; explicit SSS context is required for specific classification.
- No public offline check-digit or issuance-validation rule is recorded in this catalog version.

### Sources

- [SSS My.SSS guide requiring a 10-digit SS number without spaces or dashes](https://www.sss.gov.ph/sss/DownloadContent?fileName=SSSForm_MySSS_Brochure.pdf)
- [SSS Form R-3 instructions and compact 10-digit examples](https://www.sss.gov.ph/wp-content/uploads/2022/03/SSSForms_Contribution_Collection_List.pdf)

## 4. PhilHealth Identification Number

- **Pattern ID:** `PHILHEALTH_PIN`
- **Official name:** PhilHealth Identification Number (PIN)
- **Normalized value:** exactly 12 ASCII digits
- **Boundary:** `NUM_BOUNDARY` on both sides
- **Maximum accepted display length:** 14 characters

### Active lexical forms

```text
D{12}
D{2}"-"D{9}"-"D
```

The grouped representation is known as the `2-9-1` format. Normalization removes the two hyphens.

### Classification and validation

- PhilHealth technical material states that the final character is a modulus-11 check digit.
- The exact calculation parameters must be confirmed before implementing the validator; the phrase “modulus 11” alone is not sufficient to infer weights and remainder handling safely.
- Until that algorithm is confirmed, version 0.1.1 performs no algorithmic check-digit validation. The grouped `2-9-1` display variant is format-sufficient for classification, while a compact 12-digit match requires approved context because other catalog languages overlap it.
- An unformatted 12-digit match can also satisfy other catalog languages and must preserve all candidate tags.

### Sources

- [PhilHealth Claim Form 4 guidelines specifying 12 digits and `2-9-1` format](https://www.philhealth.gov.ph/downloads/accreditation/PhilHealthClaim4_Guidelines.pdf)
- [PhilHealth Electronic Claims guide identifying the final digit as a modulus-11 check digit](https://www.philhealth.gov.ph/downloads/eclaims/PhilHealth_Electronic_Claims_Implementation_Guide_v3.1_20130122.pdf)

## 5. Pag-IBIG Membership Identification Number

- **Pattern ID:** `PAGIBIG_MID`
- **Official name:** Pag-IBIG Membership Identification (MID) Number
- **Normalized value:** exactly 12 ASCII digits
- **Boundary:** `NUM_BOUNDARY` on both sides
- **Maximum accepted display length:** 14 characters

### Active lexical forms

```text
D{12}
D{4}"-"D{4}"-"D{4}
```

Normalization removes the two internal hyphens.

### Classification and validation

- The official Member's Data Form defines the MID as a unique 12-digit number series.
- A current official Pag-IBIG event form provides the `4-4-4` display example.
- The grouped `4-4-4` display variant is format-sufficient for classification. A compact 12-digit lexical match requires approved context because other identifier languages overlap it.
- No public offline check-digit or issuance-validation rule is recorded in this catalog version.

### Sources

- [Pag-IBIG Member's Data Form V12 defining a unique 12-digit MID](https://www.pagibigfund.gov.ph/document/pdf/dlforms/providentrelated/PFF039_MembersDataForm_V12.pdf)
- [Official Pag-IBIG event form showing a `4-4-4` MID example](https://events.pagibigfund.gov.ph/events/day-2-october-20-2026-afternoon-1pm-onwards/register)

## 6. Philippine mobile number

- **Pattern ID:** `PH_MOBILE`
- **Normalized value:** E.164-style `+63` followed by a 10-digit national significant number beginning with `9`
- **Local value:** trunk prefix `0` followed by the same 10-digit national number
- **Boundary:** `NUM_BOUNDARY` on both sides; the leading `+` belongs to the international span
- **Maximum accepted display length:** 16 characters for the active grouped forms

### Active lexical forms

Local compact and grouped:

```text
"09"D{9}
"09"D{2}" "D{3}" "D{4}
"09"D{2}"-"D{3}"-"D{4}
```

International compact and grouped:

```text
"+639"D{9}
"+63 9"D{2}" "D{3}" "D{4}
"+63-9"D{2}"-"D{3}"-"D{4}
```

Examples are represented with pattern symbols rather than live telephone numbers. Normalization removes grouping separators, removes the local trunk prefix when present, and stores the result as `+639D{9}`.

### Classification and validation

- `63` is the Philippine country code and `0` is the national trunk prefix.
- Mobile access codes occupy the `9xx` national range, giving the familiar local `09...` form.
- The catalog does not hard-code carrier ownership from the prefix. Mobile-number portability and allocation changes make carrier inference a separate, version-sensitive concern.
- Format recognition does not prove that a SIM or subscription exists.

### Sources

- [NTC fundamental numbering plan: country code `63`, 10-digit national significant number, and trunk prefix `0`](https://www.ntc.gov.ph/wp-content/uploads/2015/10/LawsRulesRegulations/MemoCirculars/MC1994/MC-11-5-94.pdf)
- [NTC registration form showing the local `09xxxxxxxxx` shape](https://internal.inms.ntc.gov.ph/register)
- [ITU notice showing the international `+63 9xx xxx xxxx` layout](https://www.itu.int/dms_pub/itu-t/opb/sp/T-SP-OB.763-2002-PDF-E.pdf)
- [Official Pag-IBIG form showing `+63` with a grouped `912 345 6789` mobile input](https://events.pagibigfund.gov.ph/events/day-2-october-20-2026-afternoon-1pm-onwards/register)

## Cross-pattern overlap notes

- Compact 12-digit values are accepted by `PHILHEALTH_PIN` and `PAGIBIG_MID`, and can also be a branch-qualified `BIR_TIN` under a 3-digit branch-code representation.
- A compact 16-digit PCN has the same broad numeric shape as other 16-digit numbers; context is needed for exact classification.
- Bare 9- and 10-digit identifiers can collide with reference numbers and telephone-like data.
- Longest match determines the scanner span, but it must not erase the full accepting-tag set used by the conservative classifier.

## Deferred research

The following items are deliberately not inferred:

- the exact PhilHealth modulus-11 calculation parameters;
- an official SSS check-digit rule or officially evidenced separated display form;
- an official Pag-IBIG MID check-digit rule;
- a PCN check-digit rule;
- TIN issuance verification;
- live mobile-prefix allocation or carrier classification.

Each item requires a source-backed catalog update before becoming an active validator or accepted language.
