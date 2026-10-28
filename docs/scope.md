# Variant — Version 1 Scope

> Status: draft for review · Roadmap session 1 · 2026-10-24
>
> Variant is a research tool. It summarizes published evidence for human review and does not recommend treatment.

## 1. Purpose

Variant helps a researcher answer one question:

> **What published evidence applies to this specific molecular alteration in this specific lung-cancer context, and how strong is it?**

It returns a cited evidence brief that keeps four things separate:
- evidence that matches the case exactly,
- broader evidence that might be relevant,
- evidence from a different context that does not apply,
- unknowns.

## 2. Intended user

**Translational researcher**, for example a scientist at a biotech company or an academic lab. Typical tasks:

- Size up what is known about an alteration before designing an experiment or a biomarker strategy.
- Check whether evidence for a well-known variant (such as KRAS G12C) really extends to a neighboring variant (such as KRAS G12D).
- Find gaps and conflicts in the literature, not just the headline findings.

The user knows molecular biology. They need traceable sources and honest uncertainty, not plain-language explanations.

**Not the user in v1:** treating clinicians, patients, or tumor boards making treatment decisions.

## 3. Cancer context

| | |
|---|---|
| Primary context | Non-small cell lung cancer (NSCLC) |
| CIViC disease | Lung Non-small Cell Carcinoma (CIViC disease 8, DOID:3908) |
| Subtypes accepted as the same context | Lung Adenocarcinoma (DOID:3910), Lung Acinar Adenocarcinoma (DOID:6482), Lung Squamous Cell Carcinoma (DOID:3907), Lung Large Cell Carcinoma (DOID:4556), Adenosquamous Lung Carcinoma (DOID:4829), plus CIViC's non-squamous NSCLC entries (diseases 3571 and 3578, which have no DOID) |
| Broader contexts (shown, labeled as broader) | Lung Carcinoma (DOID:3905), Lung Cancer (DOID:1324), pan-cancer / solid-tumor records |
| Wrong context (excluded from the brief, shown only as a "does not apply" note) | Every other disease, including Lung Small Cell Carcinoma (DOID:5409). Small cell lung cancer is a different disease, not an NSCLC subtype. |

**Case context fields:** a case records the following. Missing fields are flagged as missing; they are never guessed.

- Histology
- Stage, if known
- Prior targeted therapy and progression, if known
- Specimen type, if known

**Prior therapy:** prior therapy annotates evidence and never filters it. A record for a therapy the case progressed on stays in the brief, with a "case progressed on this therapy" note. The details are in [case-format.md §4](case-format.md).

**Subtype rule:** if a case gives a subtype (for example adenocarcinoma), evidence recorded for NSCLC as a whole counts as matching context. Evidence recorded for a *different* subtype is shown as "related subtype", not as an exact match.

## 4. Genes and alteration types

### Genes

| Gene | Why it's in v1 |
|---|---|
| EGFR | Dense evidence, with many neighboring variants that differ clinically (L858R, exon 19 deletions, T790M, exon 20 insertions, C797S) |
| KRAS | The G12C-specific evidence makes a strong near-match test (G12C versus G12D, G12V and others) |
| BRAF | V600E versus non-V600 classes; cross-cancer evidence makes a strong missing-context test |
| ALK | Fusions plus acquired resistance mutations; exercises fusion handling |

Any other gene → Variant reports **"outside the v1 scope"**. It does not attempt a partial answer.

### Supported alteration types

| Type | Accepted input form | Examples | Notes |
|---|---|---|---|
| Single-nucleotide variant (missense or nonsense) | Gene plus a protein change in HGVS notation (the standard naming format for variants), with one-letter or three-letter amino-acid codes | `EGFR L858R`, `EGFR p.Leu858Arg`, `KRAS G12C` | Normalized to the one-letter form, e.g. `L858R` |
| Small indel (in-frame insertion, deletion, duplication, delins) | Gene plus an HGVS protein change, or an exon-level description | `EGFR E746_A750del`, `EGFR A767_V769dup`, `EGFR exon 19 deletion` | Exon-level input is a *category*. It matches category evidence only, never a specific variant's evidence. |
| Gene fusion | 5′ partner + 3′ partner, or gene "fusion" with the partner unknown | `EML4::ALK`, `ALK fusion` | Partner unknown → only partner-agnostic evidence matches, and Variant flags the missing partner |
| Compound alterations (two or more alterations in one case) | A list of the above | `EGFR L858R` + `EGFR T790M` | Each alteration is looked up on its own. CIViC `AND` and `OR` profiles follow the rules in §6. |

**Out of scope in v1:**
- copy-number changes (amplification, deletion),
- expression and IHC,
- tumor mutational burden (TMB) and microsatellite instability (MSI),
- germline-only variants,
- splice-site variants (e.g. MET exon 14 skipping),
- variants given only as genomic coordinates (DNA-level, with no protein change).

Any of these → **"alteration type not supported in v1"**.

## 5. Evidence in scope

**Source:** a frozen, dated snapshot of CIViC (CC0 licence). Every record keeps:
- CIViC evidence ID,
- molecular profile ID and name,
- disease ID,
- source (PubMed or ASCO abstract ID),
- the snapshot date.

**Record status:** `ACCEPTED` only. `SUBMITTED` and `REJECTED` records are excluded and are never shown, not even as context.

**Source and snapshot:** evidence comes from a pinned CIViC monthly release (currently 01-Oct-2026), frozen under `data/snapshots/`. Nothing downstream reads the live API.

**Curator flags:** records that CIViC curators have flagged for re-review are kept. Each one carries `flagged: true`, and briefs show it as a "curator flag" badge.

| Evidence type | Clinical significance values kept | Brief section |
|---|---|---|
| `PREDICTIVE` | `SENSITIVITYRESPONSE`, `REDUCED_SENSITIVITY`, `RESISTANCE`, `ADVERSE_RESPONSE`, `NA` | **Therapy response**, grouped by therapy |
| `PROGNOSTIC` | `BETTER_OUTCOME`, `POOR_OUTCOME`, `NA` | **Outcome association**, kept apart from therapy response |

**Preserved as recorded, never re-scored or averaged:**
- Evidence level: `A`–`E`
- Evidence direction: `SUPPORTS` / `DOES_NOT_SUPPORT`
- Evidence rating: 1–5

A `DOES_NOT_SUPPORT` record is evidence too. It is shown, not filtered out.

**Out of scope in v1:**
- CIViC evidence types `DIAGNOSTIC`, `PREDISPOSING`, `ONCOGENIC` and `FUNCTIONAL`,
- CIViC assertions,
- clinical-trial registries,
- literature outside the snapshot.

The roadmap's "small licensed literature collection" is deferred until after the deterministic baseline works.

## 6. Matching rules

Each retrieved record is assigned exactly one match class:

| Match class | Alteration | Disease | Shown in brief? |
|---|---|---|---|
| **Exact** | The same alteration (or the same category, when the input is a category) | Same context (§3) | Yes, as main evidence |
| **Broader alteration** | A parent category that contains the input, e.g. `EGFR exon 20 insertion` for `A767_V769dup`, or `KRAS Mutation` for `G12D` | Same context | Yes, labeled "broader — may not apply to this specific variant" |
| **Broader context** | Same alteration | A broader disease (§3) | Yes, labeled "broader disease context" |
| **Near match** | A different variant at the same gene or position, e.g. `G12C` versus input `G12D` | Any | No. Listed only under "evidence that does **not** apply" |
| **Wrong context** | Same alteration | A different disease | No. Listed only under "evidence that does **not** apply" |

**Multi-variant CIViC profiles.** Some CIViC molecular profiles name more than one variant:

- **`OR` profile** (e.g. `EGFR L858R OR EGFR Exon 19 Deletion`): the evidence applies to each listed variant on its own. If the input is one of the listed variants, the record is matched as though the profile named that variant alone. The brief still shows the full profile name.
- **`AND` profile** (e.g. `EGFR L858R AND EGFR T790M`): the evidence applies only to the combination. It counts as **exact** only when the case contains every component. If any component is missing, the record goes under "evidence that does not apply", with the reason "combination partner absent: <missing component>".
- **`NOT` component** (e.g. `MET Amplification AND NOT KRAS Mutation`): the evidence requires the negated alteration to be absent. The record counts as **exact** only when the case has every positive component *and* lists the negated alteration in `negative_findings`. If the negated alteration wasn't tested, the record goes under "evidence that does not apply" with the reason `negation_unverified`. A record whose only v1-gene component is negated (as in the example, for KRAS) is out of scope for that gene.
- **Variant aliases:** CIViC sometimes holds the same alteration as two variants (e.g. `Exon 19 Deletion`, variant 133, and `Exon 19 del`, variant 5456). Reviewed aliases in `data/reference/variant_aliases.yaml` map duplicates to one canonical variant before matching.

**Matching decisions (Plan 03).**
- **Related subtype:** evidence recorded for a different NSCLC subtype than the case's, or for a subtype when the case gives none, is shown as `broader_context` with a "related subtype" note.
- **Broader disease:** a category record filed under a broader disease is `broader_alteration` with a "broader disease" note. It never sets an "exact" headline.
- **AND profiles:** an `AND` profile the case doesn't fully satisfy is `combination_partner_absent`, even when no component is present.
- **Different alteration types:** a record for the same gene but a different alteration type (amplification, expression, wildtype, a fusion versus a point mutation) is a `near_match`.
- **Alteration first:** the alteration is judged before the disease, so a sibling variant in another cancer is a near match, not wrong context.
- **Category membership** comes from `data/reference/variant_categories.yaml`, with exon ranges from `data/reference/proteins/`.

The main evidence never mixes these classes. If the only evidence is broader, near-match or wrong-context, the brief's headline is **"no exact evidence"**.

## 7. Output: the evidence brief

A brief for one case contains:

1. **Case summary:** the normalized alterations and context, with any missing-context flags.
2. **Therapy response table:**
   - columns: therapy, significance, direction, level, rating, match class, CIViC evidence ID, source ID;
   - sorted by match class, then level.
3. **Outcome association table:** the same columns, without therapy.
4. **Conflicts:** two kinds, both shown side by side and never resolved.
   - **Same-profile conflict:** records with the same profile, disease context and therapy (or prognostic outcome) whose significance or direction disagree.
   - **Cross-level conflict:** an exact record and a broader-alteration record that disagree on the same therapy in the same disease context. For example, `A763_Y764insFQEA` shows erlotinib sensitivity while `Exon 20 Insertion` shows resistance. This is labeled "variant-specific evidence vs category evidence", and neither record silently overrides the other.
5. **Evidence that does not apply:** near-match and wrong-context records, each with the reason it doesn't apply.
6. **Unknowns:** missing context, unsupported alteration types, and gaps (e.g. "no accepted predictive evidence for this exact variant in NSCLC").
7. **Provenance:** the snapshot date, record counts, and the tool or lookup trace.

**Abstention rules.** Variant must stop and report instead of producing a brief in these cases:

| Situation | Response |
|---|---|
| Cancer type missing or not NSCLC | "Context required" (or "outside v1 scope") |
| Gene outside the four in scope | "Outside v1 scope" |
| Alteration can't be parsed or normalized | "Cannot normalize" |
| Alteration type not supported | "Not supported in v1" |

## 8. Explicit non-goals

- No treatment recommendations, no ranking of therapies, and no "best option" language.
- No real patient data. Every case is synthetic.
- No inference beyond the records: if CIViC doesn't record it for this context, Variant doesn't claim it.
- No variant calling or VCF processing. Input is an already-interpreted alteration.

## 9. Open questions (for later sessions)

1. **Normalization:** is a hand-written parser enough for v1, or should we validate against an external normalizer (e.g. the VICC variant normalizer)?
2. **Category membership:** how do we decide that `A767_V769dup` belongs to "exon 20 insertion"? Hard-coded exon ranges, or the categories CIViC already defines?
3. **Snapshot cadence:** freeze once for the benchmark, or support refreshing with a diff report?
4. **Reviewer:** who could act as the "qualified reviewer" for benchmark labels?
