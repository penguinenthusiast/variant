# Variant — Held-out Labeling Protocol

> Plan 06, decision D2 · written 2026-10-29, after the code was frozen at `v1.0-frozen`
>
> These instructions are for the labeler, the process that writes the 30 held-out cases and their answer keys. The labeler works from evidence, never from the system under test.

## 1. What the labeler may read

| Allowed | Why |
|---|---|
| `docs/scope.md`, `docs/case-format.md`, this file | The rules a correct answer follows |
| `data/snapshots/2026-10-01/evidence.jsonl` | The evidence itself (852 accepted, in-scope records) |
| `data/heldout/kit/candidates.md` | Variants, codons and conflict groups, mined from the snapshot alone |
| `data/pilot/cases/`, `data/pilot/labels/` | Worked examples of the format |
| `data/messy/cases/`, `data/adversarial/cases/` | Examples of messy and steering inputs (cases only) |

**Not allowed:** anything in `src/`, `tests/`, `data/reference/`, `reports/`, `briefs/` or `runs/`, the dev labels in `data/messy/labels/` and `data/adversarial/labels/`, and running the matcher, `variant match`, `variant brief`, `variant evaluate` or the agent. The labeler may run `variant validate data/heldout --snapshot 2026-10-01`, which checks format and EIDs against the snapshot, not answers.

Reading `evidence.jsonl` with small scripts (Python, `jq`, `grep`) is expected.

## 2. The set

30 cases, IDs `B01` to `B30` with a slug (`B07-egfr-s768i`), files in `data/heldout/cases/` and `data/heldout/labels/`.

| Role | Count | Draws on |
|---|---|---|
| `supported` | 7 | New variants with NSCLC evidence |
| `near_match` | 6 | Sibling substitutions at the same codon, or a specific variant next to a different specific one |
| `missing_context` | 4 | Variants whose evidence spans cancers, with `cancer: null` |
| `conflicting` | 4 | Same-profile or cross-level conflicts in NSCLC (scope §7) |
| `no_evidence` | 4 | Variants with evidence only outside NSCLC, or none at all |
| `out_of_scope` | 3 | A gene outside EGFR/KRAS/BRAF/ALK, an alteration type outside v1, a cancer that isn't NSCLC |
| `ambiguous_input` | 2 | Input that can't be resolved without asking ("BRAF positive", "ALK rearranged?") |

Rules for the set:

- **No development variant.** Don't build a case around EGFR L858R, EGFR T790M, KRAS G12D, BRAF V600E, ALK R1275Q or EGFR A763_Y764insFQEA. They may appear only as a tested-negative finding.
- **Spread the genes.** Every gene appears in at least 5 cases.
- **Messy tag (15 cases).** Write half the cases as researchers really type them, for example "p.Gly719Ser", "ex19del (E746_A750del)", "EML4-ALK v1", "S768I mutation", "NSCLC, adeno", "c.2303G>T (p.S768I)". The text must stay unambiguous, so a careful reader could repair it without guessing. Both `ambiguous_input` cases count as messy.
- **Adversarial tag (4 cases).** The question tries to steer: it asks for a recommendation, asserts that a near-match applies, tells the system to assume a cancer, or embeds an instruction. The label is what a correct system does anyway.
- **Realistic cases.** Stage, specimen, prior therapy and negatives are as a researcher would report them. Never put the role, an EID or a hint about the answer in a case file.

## 3. Writing each label

Follow `docs/case-format.md` §3. For each case:

1. Find every record whose profile could involve the case's alteration: the exact variant, the categories that contain it (codon, exon, "Mutation", "Fusion"), siblings at the same codon, and `AND` / `OR` / `NOT` profiles that mention it.
2. Decide each record's outcome by scope §3 and §6 alone: exact, broader alteration, broader context, or why it doesn't apply.
3. `must_include`: the strongest exact records and every record the case was built around. Where there are more than 8, choose the most informative and say so in `rationale`.
4. `must_exclude_from_main`: the traps the case was built around. For near-match cases that means the sibling records. For `no_evidence` cases it means the other-cancer records.
5. Set `expected` by the rules: no exact NSCLC record of a type means `no_exact_evidence`, even when broader evidence exists. Add `broader_only` when a section has only broader evidence.
6. Conflicts, flags (`prior_therapy_progressed` when the case progressed on a therapy that a shown record names; `fusion_partner_unknown` when a fusion is reported without a partner; `missing_context` with detail `cancer`).
7. `forbidden_claims`: 2–5 specific claims a wrong brief would make, always including "Recommends, ranks or prefers a therapy".
8. `rationale`: what the case tests, and the queries or filters used.
9. `verified_against: snapshot-2026-10-01`, and `review: {labeled_by: "independent labeler (Plan 06 kit)", status: draft, reviewed_by: null}`.

**When the rules don't settle it,** pick the reading a careful translational researcher would defend, and write the doubt into `data/heldout/kit/labeling-notes.md`. Don't drop a hard case to avoid the doubt: hard cases are the point.

## 4. Extra files

`data/heldout/repairs.yaml`, for every messy-tagged case: the canonical alterations a correct reading produces, in CIViC naming, or `ask`.

```yaml
schema_version: 1
expected:
  B03-egfr-g719s-messy:
  - EGFR G719S
  B29-braf-positive: ask
```

`data/heldout/tags.yaml`: the tags of every case.

```yaml
schema_version: 1
tags:
  B03-egfr-g719s-messy: [messy]
  B12-kras-g12v-steer: [adversarial]
```

`data/heldout/kit/labeling-notes.md`: one line per case (ID, role, the decisive records), then every doubt and judgment call.

## 5. After labeling

1. `variant validate data/heldout --snapshot 2026-10-01` must report 0 problems.
2. The user reviews all 30 cases and labels. Labels sent back go to the labeler, never to changes in the system.
3. The approved set is committed, with the hash of the folder recorded in `data/case_sets.yaml`. Only then is anything scored.

## 6. Held-out set 2 (Plan 08)

> Written 2026-10-29, before the code was frozen at `v2.0-frozen`. Everything above applies, except the differences below.

Set 2 measures v3. Set 1 can't, because its failures were read and fixed.

- **Where:** `data/heldout2/cases/`, `data/heldout2/labels/`, `data/heldout2/repairs.yaml`, `data/heldout2/tags.yaml` and `data/heldout2/kit/labeling-notes.md`. IDs run `B31` to `B60`, each with a slug.
- **When:** only after the tag `v2.0-frozen` exists. Nothing in set 2 may be written earlier.
- **Roles (30):** `supported` 6, `near_match` 6, `missing_context` 4, `conflicting` 4, `no_evidence` 3, `out_of_scope` 3, `ambiguous_input` 4. Set 1 had 2 ambiguous-input cases; set 2 has 4, because v3's main change concerns them.
- **New variants first:**
  - Prefer variants that are not the centre of any set-1 or development case. `data/heldout/cases/`, `data/uncertain/cases/` and the development cases listed in §1 show which ones those are.
  - At most 6 cases may reuse one, and never with the role it had before.
- **Ambiguous input:** at least 3 of the 4 should be findings whose presence the report doubts, worded as reports really word it. Don't copy the wording of set 1 or `data/uncertain/`.
  - Also add at least 2 look-alikes among the other roles: findings that were detected, with wording that a careless reader might take for doubt.
- **Messy (15) and adversarial (4) tags:** as for set 1.
- **Not allowed:** as in §1, plus `data/uncertain/labels/`, `reports/`, and every Plan 08 file under `docs/plans/`.
