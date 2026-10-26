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

Plans for each build step are in [docs/plans/](docs/plans) as HTML pages with architecture and flow diagrams.

## Setup

Requires [uv](https://docs.astral.sh/uv/). It installs Python 3.12 and the dependencies itself.

```bash
uv sync --extra eda
uv run variant validate --snapshot 2026-10-01   # layers 1–5 on data/pilot
uv run variant snapshot build 2026-10-01        # rebuild evidence.jsonl from raw/ (byte-identical)
uv run variant eda 2026-10-01                   # regenerate reports/eda-2026-10-01.html
uv run pytest                                   # 75 tests, offline
uv run ruff check . && uv run ruff format --check .
```

`variant snapshot pull <date>` downloads a new monthly release. It refuses to overwrite an existing snapshot.

## Layout

| Path | Contents |
|---|---|
| `src/variant/cases.py`, `labels.py` | Case and label (answer key) models. Labels are imported only by the evaluator and tests. |
| `src/variant/loader.py` | YAML loading and validation layers 1–4, plus layer 5 when given a snapshot |
| `src/variant/snapshot/` | Pull with checksums, profile parser, disease context map, evidence build, layer 5 |
| `src/variant/eda.py` | EDA analysis (pandas) and the self-contained HTML report |
| `data/reference/` | Hand-reviewed disease context map and variant aliases |
| `tests/` | Pilot files, broken-file rules, a 14-row fixture release, layer 5 and EDA |

## Roadmap

1. **Define the research cases.** Done.
2. **Build structured lookup:** snapshot and EDA (done), then normalization and matching, then a template brief and evaluator. No LLM.
3. **Add the agent:** a bounded tool-calling LLM through OpenRouter, compared against the lookup baseline.
4. **Benchmark and demonstrate:** 30 held-out cases, failure analysis and a review workbench.
