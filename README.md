# Variant

A precision-oncology evidence agent for non-small cell lung cancer research. Given a tumor context and a molecular alteration (EGFR, KRAS, BRAF or ALK), Variant assembles a cited evidence brief from [CIViC](https://civicdb.org). The brief keeps exact matches, broader evidence, records that don't apply, conflicts and unknowns separate.

> A research tool. It summarizes published evidence for human review and does not recommend treatment.

## Status

Milestone 1 (define the research cases) is done:

- [docs/scope.md](docs/scope.md) covers the cancer context, alteration types, evidence rules and the five match classes.
- [docs/case-format.md](docs/case-format.md) defines the case and answer-key file formats.
- [data/pilot/](data/pilot) holds five synthetic cases with labels: supported, near match, missing context, conflicting and no evidence. Every label was checked against live CIViC.
- Validators and tests guard both file types.

Plans for each build step are in [docs/plans/](docs/plans) as HTML pages with architecture and flow diagrams.

## Setup

Requires [uv](https://docs.astral.sh/uv/). It installs Python 3.12 and the dependencies itself.

```bash
uv sync
uv run variant validate          # check data/pilot; exits 1 and lists every problem if any
uv run pytest                    # 27 tests, including deliberately broken files
uv run ruff check . && uv run ruff format --check .
```

## Layout

| Path | Contents |
|---|---|
| `src/variant/cases.py` | Case file model, the input the system sees |
| `src/variant/labels.py` | Label (answer key) model, imported only by the evaluator and tests |
| `src/variant/loader.py` | YAML loading and the four validation layers |
| `src/variant/cli.py` | `variant validate` |
| `tests/` | Pilot files pass; one broken-file test per rule |

## Roadmap

1. **Define the research cases.** Done.
2. **Build structured lookup:** a frozen CIViC snapshot, EDA, normalization, matching rules and a template brief, with no LLM.
3. **Add the agent:** a bounded tool-calling LLM through OpenRouter, compared against the lookup baseline.
4. **Benchmark and demonstrate:** 30 held-out cases, failure analysis and a review workbench.
