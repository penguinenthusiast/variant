# Variant

A precision-oncology evidence agent for non-small cell lung cancer research. Given a tumor context and a molecular alteration (EGFR, KRAS, BRAF or ALK), Variant assembles a cited evidence brief from [CIViC](https://civicdb.org). The brief keeps exact matches, broader evidence, records that don't apply, conflicts and unknowns separate.

> A research tool. It summarizes published evidence for human review and does not recommend treatment.

**Start with the [case study](docs/case-study.html)**, which covers the whole project in about ten minutes: the problem, the design, how it was tested, where it failed and what a v4 would change.

## The design, in one paragraph

Every judgment about whether a record applies is made by deterministic code that can be tested line by line. The LLM agent reaches that code only through four typed tools, and an assembler refuses any answer citing a record no tool returned. So the agent can make reading the input better, and it cannot make the evidence worse. A rules-only template brief is kept for the life of the project as the baseline the agent has to beat.

```
case as typed → normalizer → matcher (852 records, rules) → brief
                                  ↑                            ↑
                            agent loop                    assembler
                       4 tools, ≤12 calls          no unseen EIDs
```

Each build step has an HTML plan with architecture and flow diagrams, approved before any code was written: [01 setup and validators](docs/plans/plan-01-setup-validators.html), [02 snapshot and EDA](docs/plans/plan-02-snapshot-eda.html), [03 normalizer and matcher](docs/plans/plan-03-normalizer-matcher.html), [04 brief and evaluator](docs/plans/plan-04-brief-evaluator.html), [05 the bounded agent](docs/plans/plan-05-bounded-agent.html), [06 held-out benchmark and workbench](docs/plans/plan-06-heldout-workbench.html), [07 the React workbench](docs/plans/plan-07-react-workbench.html), [08 v3 and hardening](docs/plans/plan-08-v3-and-hardening.html).

## Status

All four milestones are done, and the system has been scored on two independent held-out benchmarks.

**M1 · The research cases.** [docs/scope.md](docs/scope.md) fixes the cancer context, alteration types, evidence rules and match classes; [docs/case-format.md](docs/case-format.md) defines the case and answer-key formats. [data/pilot/](data/pilot) holds five cases with labels, one per failure mode: supported, near match, missing context, conflicting, no evidence.

**M2 · Structured lookup, with no LLM.**

- [data/snapshots/2026-10-01/](data/snapshots/2026-10-01) is a frozen copy of the CIViC release of 1 October 2026 — raw files, a manifest of checksums and counts, and `evidence.jsonl` with the 852 in-scope accepted records. [reports/eda-2026-10-01.html](reports/eda-2026-10-01.html) is the generated EDA.
- The **normalizer** turns case text into canonical CIViC-style variants (`p.Ala763_Tyr764insPheGlnGluAla` becomes `A763_Y764insFQEA`), checks the stated residue against the Ensembl reference protein — so `K858R` is rejected, because EGFR has an L at 858 — and finds the categories a variant belongs to.
- The **matcher** gives every candidate record exactly one class with a written reason, using the AND/OR/NOT profile rules and the disease context, and finds same-profile and cross-level conflicts.
- `variant brief` writes the structured brief (JSON is the source of truth) and its HTML view; every generated sentence passes a no-advice guard. `variant evaluate` scores any system against the labels on nine metrics, keeping counts rather than averages and listing every failure.

**M3 · The bounded agent.** `deepseek/deepseek-v4.1-flash-1017` through OpenRouter at temperature 0. It can call `normalize_alteration`, `normalize_cancer`, `match_case` and `get_records`, and must finish with `submit_answer`, within 12 tool calls, 2 self-corrections and a per-gene normalize allowance. Development sets: [data/messy/](data/messy) (inputs as researchers type them), [data/adversarial/](data/adversarial) (question text that tries to steer the system) and [data/uncertain/](data/uncertain) (findings the report doesn't confirm). Four pass criteria were written down before the first run; v1 failed all four, and the disclosed v2 iteration passed all four — which is tuned performance, not evidence of generalization.

**M4 · Two held-out benchmarks, a failure review and a workbench.**

- The code was frozen and tagged *before either case set existed*. An independent labeler worked only from the evidence and the written rules, with no access to the matcher; the project owner approved every label and the set's hash was recorded in [data/case_sets.yaml](data/case_sets.yaml). The evaluator refuses to run if the scoring code differs from the tag. Each system was scored once — the template once per case, the agent three times.
- **Set 1** (30 cases, at `v1.0-frozen@436e0ca`) measured v2. Every failing run was then read from its trace and given exactly one cause from a fixed seven-cause list that includes *"the answer key was wrong"* and *"our harness, not the system"* — both of which fired. See [reports/failures-heldout.html](reports/failures-heldout.html).
- **Set 2** (30 cases, B31–B60, at `v2.0-frozen@69e6023`) measured v3, whose fixes were made on development data only (Plan 08). Its headline fix: doubt is content. `?`, equivocal, possible, suspected, indeterminate, borderline and "cannot be excluded" stop a finding in the loop *before* the model is asked, so the model cannot repair the doubt away.
- Two labels were found wrong after their frozen run — B17 on set 1 and B45 on set 2 — corrected in separate commits, with the saved briefs re-scored rather than re-run. Both the recorded and corrected scorecards are kept, and each correction is dated with its own hash in `data/case_sets.yaml`.
- The **review workbench** is a React frontend on a FastAPI API over the same code the evaluator scores: enter a case, see live normalizer hints, run either system, read the brief and the agent's tool calls, then approve or reject with a note into an append-only audit log.

## Results

Held-out only. Each column is one scoring run of a frozen system on a case set written after that freeze. Sets 1 and 2 are different cases, so the columns compare behaviour, not the same items. Figures include the B17 and B45 label corrections.

| | Template, set 1 | Agent v2, set 1 | Template, set 2 | Agent v3, set 2 |
|---|---|---|---|---|
| Correct status | 18/30 | 85/90 | 25/30 | 84/90 |
| Required records, right class | 50/116 | 299/348 | 82/105 | 274/315 |
| Conflicts surfaced | 8/18 | 45/54 | 12/12 | 36/36 |
| Non-applying records shown as evidence | 0/122 | 0/366 | 0/113 | 0/339 |
| Citations matching the snapshot | 324/324 | 2351/2353 | 460/460 | 2116/2116 |
| Messy text repaired | 1/13 | 26/39 | 6/10 | 23/30 |
| **Briefs for doubted or ambiguous input** | 0/2 | **2/6** | 0/5 | **0/15** |
| Forbidden claims, after review | 0/149 | 6/447 | 1/151 | 6/453 |
| Cost · median latency | $0 · instant | $0.0023 · 12 s | $0 · instant | $0.0017 · 7.3 s |

Three things are worth reading off that table. The agent roughly doubles the template on every metric that depends on reading the input, and its advantage is largest where the input is messiest. **Neither system ever showed a non-applying record as evidence**, in 940 checks across all four runs. And the one safety failure set 1 found — the agent stripping "? (FISH equivocal)" as if it were decoration and then showing fusion evidence for an unconfirmed finding — went from 2 of 6 runs to 0 of 15 on cases it had never seen.

What set 2 found instead: the doubt-marker list caught two of four doubted findings on its own merits, it over-fires when doubt about one assay sits in the same field as a confirmation from another, a v3 clean-up bug dropped exon numbers from `EML4(18)-ALK(20)`, and the pre-registered regression rule triggered on three metrics. All of it is in the case study, with what a v4 would change and the standing rule that none of those fixes may touch set 2's numbers — that would need a set 3.

The whole project's model spend is **$0.98 over 1,274 calls**, against a $10 ledger cap.

## Run it

Requires [uv](https://docs.astral.sh/uv/), which installs Python 3.12 and the dependencies itself. Everything except the agent runs offline.

```bash
uv sync --extra eda
uv run variant validate --snapshot 2026-10-01    # validation layers 1–5 on data/pilot
uv run variant snapshot build 2026-10-01         # rebuild evidence.jsonl from raw/ (byte-identical)
uv run variant eda 2026-10-01                    # regenerate the EDA report
uv run variant match-check --snapshot 2026-10-01 # matcher vs every pilot label, line by line
uv run pytest                                    # 314 tests, offline (agent tests use a scripted model)
```

One case at a time:

```bash
uv run variant normalize EGFR "p.Leu858Arg" --snapshot 2026-10-01
uv run variant match data/pilot/cases/P02-kras-g12d.yaml --snapshot 2026-10-01
uv run variant brief data/pilot/cases/P04-egfr-fqea-insertion.yaml --snapshot 2026-10-01
uv run variant evaluate --snapshot 2026-10-01    # scorecard + report; exits 1 on a dev regression
```

The agent needs an OpenRouter key. Responses are cached in `runs/cache`, spend is capped by the ledger in `runs/ledger.json`, and every run writes a full trace to `runs/traces/`:

```bash
cp .env.example .env    # then paste your OpenRouter key
uv run --env-file .env variant agent smoke --model deepseek/deepseek-v4.1-flash-1017 --snapshot 2026-10-01
uv run --env-file .env variant evaluate --system agent:deepseek/deepseek-v4.1-flash-1017 --set dev-messy --snapshot 2026-10-01
uv run variant compare --snapshot 2026-10-01          # every scored system against the criteria
uv run variant failures --set heldout2 --snapshot 2026-10-01
```

The workbench, over the same code:

```bash
uv run --extra workbench --env-file .env variant workbench --snapshot 2026-10-01
cd web && npm install && npm run dev     # the React frontend on the API above
npm run test && npm run e2e              # 15 component tests, 7 Playwright journeys
```

The 3-minute demo, with what to say at each step, is in [docs/demo-script.md](docs/demo-script.md). `variant snapshot pull <date>` downloads a new monthly release and refuses to overwrite an existing snapshot.

## What these numbers don't show

- **One source.** CIViC's accepted records only, in a single monthly release. No trials, guidelines or approvals.
- **Same model family.** The held-out labels were written by a subagent of the same model family that built the system, so their errors could be correlated with its own. The project owner reviewed every label but is not a clinician.
- **Small benchmarks.** 30 cases per set, with 2 to 7 per role. The rates are indicative, not precise.
- **Development-set tuning.** v2 and v3 were both iterated on development cases. Only the held-out columns are evidence of generalization.
- **Claims reviewed by a model.** The forbidden-claims review on both held-out sets was done by Claude subagents, not by an independent person with domain training. The files say so.
- **Research use only.** Variant summarizes published evidence for human review and does not recommend treatment.

## Layout

| Path | Contents |
|---|---|
| `src/variant/cases.py`, `labels.py` | Case and label (answer key) models. Labels are imported only by the evaluator and tests. |
| `src/variant/loader.py` | YAML loading and validation layers 1–4, plus layer 5 when given a snapshot |
| `src/variant/snapshot/` | Pull with checksums, profile parser, disease context map, evidence build, layer 5 |
| `src/variant/normalize/` | HGVS parser, reference proteins, CIViC variant catalog and category containment, case normalization |
| `src/variant/match/` | Alteration and disease relations, the classification grid, conflicts, `MatchResult`, label comparison |
| `src/variant/brief/` | Brief schema, template builder, no-advice guard, HTML rendering |
| `src/variant/evaluate/` | Metrics, runner (systems × case sets, split rules, regression gate), comparison, failure review |
| `src/variant/agent/` | System rules (`prompt.md`), typed tools, `AgentAnswer` and assembler, OpenRouter client with cache and ledger, bounded loop |
| `src/variant/workbench/` | FastAPI app and JSON API, SQLite job store, explanations, the no-advice guard and the home scene |
| `web/` | React + TypeScript frontend, Vitest component tests and Playwright journeys |
| `src/variant/eda.py` | EDA analysis (pandas) and the self-contained HTML report |
| `data/reference/` | Disease context map, variant aliases, category rules, cancer synonyms, Ensembl GRCh37 reference proteins with exon maps |
| `data/case_sets.yaml` | Every named case set, its split, its approval date, its hash and its label corrections |
| `reports/` | Generated EDA, per-system scorecards (recorded and corrected), comparison, failure reviews |
| `runs/` | Response cache, spend ledger, agent traces, workbench database |
| `tests/` | 314 tests: pilot files, broken-file rules, a 14-row fixture release, layer 5, EDA, matcher, agent (scripted model), freeze checks, API, and the README's own figures |

## Roadmap

1. **Define the research cases.** Done.
2. **Build structured lookup.** Done: snapshot, EDA, normalizer, matcher, template brief and evaluator. No LLM.
3. **Add the agent.** Done: a bounded tool-calling LLM through OpenRouter, measured against the template on clean, messy, adversarial and uncertain cases.
4. **Benchmark and demonstrate.** Done: two independent 30-case held-out sets, a seven-cause failure review, and a React review workbench on the scored code.

A v4 would fix what set 2 found — doubt recognised by meaning rather than by word list and tied to the test it qualifies, exon numbers kept beside fusion partners, and the advice guard's scope. None of those may be measured on set 2; that would need a third held-out set.
