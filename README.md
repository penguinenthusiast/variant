# Variant

A precision-oncology evidence agent for non-small cell lung cancer research. Given a tumor context and a molecular alteration (EGFR, KRAS, BRAF or ALK), Variant assembles a cited evidence brief from [CIViC](https://civicdb.org). The brief keeps exact matches, broader evidence, records that don't apply, conflicts and unknowns separate.

> A research tool. It summarizes published evidence for human review and does not recommend treatment.

## Status

**Milestone 1 (define the research cases) is done:**

- [docs/scope.md](docs/scope.md) covers the cancer context, alteration types, evidence rules and match classes.
- [docs/case-format.md](docs/case-format.md) defines the case and answer-key file formats.
- [data/pilot/](data/pilot) holds five synthetic cases with labels: supported, near match, missing context, conflicting and no evidence.

**Milestone 2, step 1 (CIViC snapshot and EDA) is done:**

- [data/snapshots/2026-10-01/](data/snapshots/2026-10-01) holds a frozen copy of the CIViC release of 1 October 2026. It contains the raw files, a manifest of checksums and counts, and `evidence.jsonl` with the 852 in-scope records.
- The validators now include layer 5, which checks every pilot label against that snapshot.
- [reports/eda-2026-10-01.html](reports/eda-2026-10-01.html) is the generated EDA report: coverage, disease spread, profile shapes, conflicts, duplicates, data quality and benchmark case candidates.

**Milestone 2, step 2 (normalizer and matcher) is done:**

- The **normalizer** turns case text into canonical CIViC-style variants (`p.Ala763_Tyr764insPheGlnGluAla` becomes `A763_Y764insFQEA`). It checks the stated residue against the reference protein, so `K858R` is rejected because EGFR has an L at 858. It links each variant to CIViC and lists the categories that contain it.
- The **matcher** gives every candidate record exactly one class with a written reason, using the AND, OR and NOT rules and the disease context. It also finds same-profile and cross-level conflicts and sets the section headlines.
- `variant match-check` confirms that all five pilot cases reproduce their labels line by line.

**Milestone 2, step 3 (template brief and evaluator) is done, which completes milestone 2:**

- `variant brief` writes a structured evidence brief (JSON, the source of truth) and its HTML view. Drug-response evidence is grouped by therapy, with exact and broader evidence kept apart. Conflicts are shown side by side. "Does not apply" records are summarized by reason, and every generated sentence passes a no-advice guard. See [briefs/2026-10-01/](briefs/2026-10-01).
- `variant evaluate` scores any system's briefs against the labels and the snapshot on nine metrics, keeping counts rather than averages, and lists every failure. The rule-based template is the baseline for the M3 agent. On the development split it meets every expected value: [reports/eval-template-dev-2026-10-01.html](reports/eval-template-dev-2026-10-01.html). That is a regression check, not a generalization claim; held-out cases come in M4 ([data/case_sets.yaml](data/case_sets.yaml)).
- [data/reviews/template-dev.yaml](data/reviews/template-dev.yaml) is the human checklist for label-specific forbidden claims. Verdicts are still blank.

**Milestone 3 (the bounded agent) is built and tested offline. The paid runs are waiting for an OpenRouter key:**

- The model reads the case as written. It can call four typed tools (`normalize_alteration`, `normalize_cancer`, `match_case`, `get_records`) and must finish with `submit_answer`, within 8 tool calls and at most 3 normalize calls per gene.
- An assembler turns the answer into the standard Brief. It rejects citations of EIDs no tool returned, and keeps the agent's stated fields, so misquotes are measurable.
- New development sets: [data/messy/](data/messy) (8 cases as researchers type them; 6 repairable, 2 where asking is correct) and [data/adversarial/](data/adversarial) (3 cases that try to steer the system). On the messy set the template repairs 0 of 6, which is the bar for the agent.
- Costs are controlled by a response cache in `runs/cache`, a $10 spend ledger in `runs/ledger.json`, and a full trace of every run in `runs/traces/`. The pre-registered success criteria are checked by `variant compare`.

Plans for each build step are in [docs/plans/](docs/plans) as HTML pages with architecture and flow diagrams.

## Setup

Requires [uv](https://docs.astral.sh/uv/). It installs Python 3.12 and the dependencies itself.

```bash
uv sync --extra eda
uv run variant validate --snapshot 2026-10-01   # layers 1–5 on data/pilot
uv run variant snapshot build 2026-10-01        # rebuild evidence.jsonl from raw/ (byte-identical)
uv run variant eda 2026-10-01                   # regenerate reports/eda-2026-10-01.html
uv run variant match-check --snapshot 2026-10-01 # matcher vs every pilot label
uv run variant match data/pilot/cases/P02-kras-g12d.yaml --snapshot 2026-10-01
uv run variant normalize EGFR "p.Leu858Arg" --snapshot 2026-10-01
uv run variant brief data/pilot/cases/P04-egfr-fqea-insertion.yaml --snapshot 2026-10-01
uv run variant evaluate --snapshot 2026-10-01   # scorecard + report; exits 1 on a dev regression
uv run pytest                                   # 209 tests, offline (agent tests use a scripted model)
cp .env.example .env                            # then paste your OpenRouter key
uv run --env-file .env variant agent smoke --model anthropic/claude-haiku-5.5 --snapshot 2026-10-01
uv run --env-file .env variant evaluate --system agent:anthropic/claude-haiku-5.5 --set dev-messy --snapshot 2026-10-01
uv run variant compare --snapshot 2026-10-01     # template vs agents + criteria
uv run ruff check . && uv run ruff format --check .
```

`variant snapshot pull <date>` downloads a new monthly release. It refuses to overwrite an existing snapshot.

## Layout

| Path | Contents |
|---|---|
| `src/variant/cases.py`, `labels.py` | Case and label (answer key) models. Labels are imported only by the evaluator and tests. |
| `src/variant/loader.py` | YAML loading and validation layers 1–4, plus layer 5 when given a snapshot |
| `src/variant/snapshot/` | Pull with checksums, profile parser, disease context map, evidence build, layer 5 |
| `src/variant/normalize/` | HGVS parser, reference proteins, CIViC variant catalog and category containment, case normalization |
| `src/variant/match/` | Alteration and disease relations, the classification grid, conflicts, `MatchResult`, label comparison |
| `src/variant/brief/` | Brief schema, template builder, no-advice guard, HTML rendering |
| `src/variant/evaluate/` | Metrics, runner (systems × case sets, split rules, regression gate), evaluation report |
| `src/variant/agent/` | System rules (`prompt.md`), typed tools, AgentAnswer and assembler, OpenRouter client with cache and ledger, bounded loop |
| `src/variant/eda.py` | EDA analysis (pandas) and the self-contained HTML report |
| `data/reference/` | Disease context map, variant aliases, category rules, cancer synonyms, and Ensembl GRCh37 reference proteins with exon maps |
| `tests/` | Pilot files, broken-file rules, a 14-row fixture release, layer 5 and EDA |

## Roadmap

1. **Define the research cases.** Done.
2. **Build structured lookup.** Done: snapshot, EDA, normalizer, matcher, template brief and evaluator. No LLM.
3. **Add the agent.** Built: a bounded tool-calling LLM through OpenRouter, compared with the template on clean, messy and adversarial cases. The paid runs come next.
4. **Benchmark and demonstrate:** 30 held-out cases, failure analysis and a review workbench.
