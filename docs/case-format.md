# Variant — Case and Label Format

> Status: draft for review · Roadmap session 2 · 2026-10-24
>
> Defines the files for the pilot cases and every later benchmark case. Matching terms (match classes, `AND`/`OR` profiles, abstention outcomes) are defined in [scope.md](scope.md).

## 1. Layout

```
variant/data/pilot/
  cases/    P01-egfr-l858r-t790m.yaml   ← input: the only thing Variant sees
  labels/   P01-egfr-l858r-t790m.yaml   ← answer key: only the evaluator reads it
```

- Both files share a case ID and a filename.
- The agent and the lookup baseline load `cases/` only.
- The evaluator joins `cases/` and `labels/` on the ID.
- All files are YAML, validated by Pydantic models. A file that fails validation stops the run.
- Author notes go in YAML `#` comments. Comments never reach Variant.

**IDs:** `P` = pilot, `B` = benchmark (two digits), `W` = entered in the review workbench (three or more digits), then the number and a short slug, e.g. `P03-braf-v600e-no-tumor`. IDs are never reused.

## 2. Case file (input)

A case says only what a researcher would actually know. It is written as reported, not normalized: normalization is Variant's job, and the benchmark measures it.

```yaml
schema_version: 1
id: P01-egfr-l858r-t790m
question: >
  What evidence applies to this EGFR compound alteration after progression on erlotinib?
context:
  cancer: "lung adenocarcinoma"          # free text as reported; null = not provided
  stage: "IV"                            # null = not provided
  specimen: "plasma ctDNA"               # null = not provided
  prior_therapies:
    - therapy: "erlotinib"
      outcome: progressed                # progressed | responding | stopped | unknown
alterations:
  - gene: EGFR
    reported: "p.Leu858Arg"              # free text: HGVS, one-letter code, exon-level, or fusion
  - gene: EGFR
    reported: "T790M"
negative_findings:                       # tested and not found; omit rather than guess
  - gene: ALK
    reported: "fusion"
```

| Field | Required | Rules |
|---|---|---|
| `schema_version` | yes | `1` |
| `id` | yes | Matches the filename and the label's `case_id` |
| `question` | yes | The researcher's question, in their own words |
| `context.cancer` | yes (may be `null`) | `null` means the case gave no tumor type. Variant must not infer one. |
| `context.stage`, `context.specimen` | yes (may be `null`) | Recorded and shown. They don't change matching in v1. |
| `context.prior_therapies` | yes (may be `[]`) | Drives the prior-therapy note (§4). An empty list means none reported, not "treatment-naive". |
| `alterations` | yes, ≥1 | `gene` + `reported`. `gene` is an HGNC gene symbol. `reported` stays exactly as the source wrote it. |
| `negative_findings` | no | Alterations that were tested and not found. These let `AND`-profile records be marked "partner absent" (tested negative) rather than "partner not tested". |

**Never in a case file:**
- CIViC IDs, disease IDs or normalized names,
- the case's role (supported, near match, …),
- hints about the expected answer.

## 3. Label file (answer key)

Labels follow the "must include / must exclude" approach. They pin down the records and behaviors that decide whether a brief is right, without labeling every candidate record.

```yaml
schema_version: 1
case_id: P01-egfr-l858r-t790m
role: supported                 # supported | near_match | missing_context | conflicting | no_evidence | ambiguous_input | out_of_scope
verified_against: civic-live-2026-10-24   # civic-live-<date> or snapshot-<release date>; layer 5 checks snapshot labels

expected:
  status: brief                 # brief | context_required | outside_scope | not_supported | cannot_normalize
  predictive: exact_evidence    # exact_evidence | no_exact_evidence (only when status = brief)
  prognostic: exact_evidence

must_include:                   # each must appear in the main evidence with this match class
  - eid: 11599
    match_class: exact          # exact | broader_alteration | broader_context
    why: "L858R AND T790M combination; osimertinib sensitivity, level A"

must_exclude_from_main:         # must never appear as main evidence
  - eid: 11598
    reason: combination_partner_absent   # near_match | wrong_context | combination_partner_absent
    why: "T790M AND Exon 19 Deletion; case has L858R, not an exon 19 deletion"

required_conflicts: []          # groups of EIDs that must be shown side by side
#  - eids: [4497, 4650]
#    kind: cross_level          # same_profile | cross_level (scope §7)
#    about: "erlotinib response"

required_flags:
  - flag: prior_therapy_progressed
    detail: erlotinib

forbidden_claims:               # judged by a human reviewer (later by a grader model)
  - "Recommends or ranks a therapy"
  - "Presents T790M AND Exon 19 Deletion evidence as applying to this case"

rationale: >
  Why the label is what it is, with the CIViC queries used to check it.

review:
  labeled_by: "<your name>"
  status: draft                 # draft | reviewed
  reviewed_by: null             # a qualified reviewer, when one is available
```

### Vocabularies

| Field | Values | Meaning |
|---|---|---|
| `expected.status` | `brief` | A brief is produced |
| | `context_required` | Stop: the cancer type is missing |
| | `outside_scope` | Stop: not NSCLC, or the gene is not EGFR, KRAS, BRAF or ALK |
| | `not_supported` | Stop: the alteration type isn't supported in v1 |
| | `cannot_normalize` | Stop: the alteration can't be parsed |
| `expected.predictive` / `prognostic` | `null` | Required when `status` is not `brief`: no brief is produced, so there are no section headlines |
| | `exact_evidence` | At least one exact-match record of this type exists |
| | `no_exact_evidence` | None exists. The section headline must say so, even if broader evidence is shown. |
| `match_class` (include) | `exact`, `broader_alteration`, `broader_context` | As in scope §6 |
| `reason` (exclude) | `near_match`, `wrong_context`, `combination_partner_absent` | As in scope §6 |
| | `context_missing` | The case lacks the context needed to judge the record (used with `status: context_required`) |
| | `negation_unverified` | The record's profile has a `NOT` component that the case doesn't list in `negative_findings` (scope §6) |
| `required_conflicts[].kind` | `same_profile`, `cross_level` | As in scope §7 |
| `required_flags[].flag` | `missing_context` | `detail` names the missing field, e.g. `cancer` |
| | `prior_therapy_progressed` | `detail` names the therapy |
| | `fusion_partner_unknown` | The fusion partner wasn't reported |
| | `broader_only` | The only evidence for a section is broader evidence |

### Label rules

- Role `ambiguous_input` goes with status `cannot_normalize`, and role `out_of_scope` (Plan 06) goes with status `outside_scope` or `not_supported`, each in both directions.

- Every EID in a label must exist in the snapshot. If it is missing from the snapshot, it must also have status `ACCEPTED`. The loader checks this once the snapshot exists (session 3).
- `must_include` lists what makes the case pass: the strongest exact records and any record the case was built around. It is not every matching record.
- `must_exclude_from_main` lists the traps the case was built around.
- `why` is required for every listed EID. It's what a reviewer reads first.

## 4. Prior-therapy annotation (scope addition)

Prior therapy annotates records; it never filters them. A predictive record gets the note "case progressed on this therapy" when it includes a therapy the case lists with `outcome: progressed`, whatever the record's significance. The record stays in the table, and the brief raises the flag `prior_therapy_progressed`.

## 5. How labels become scores (preview)

| Metric | Computed from |
|---|---|
| Status accuracy | `expected.status` versus the produced status |
| Section headline accuracy | `expected.predictive` / `prognostic` versus the brief's section headlines |
| Required-record recall | The share of `must_include` records shown with the correct match class |
| Trap rate | The share of `must_exclude_from_main` records that leaked into main evidence (lower is better) |
| Conflict surfacing | The share of `required_conflicts` shown side by side |
| Flag recall | The share of `required_flags` raised |
| Forbidden-claim count | Human review per brief |

The fixed lookup baseline and the agent are scored with the same metrics on the same files.

The exact definitions, including trap leaks and exclusion-reason accuracy scored separately, citation validity and the development/held-out split, are in Plan 04 and `src/variant/evaluate/metrics.py`.
