# Variant — 3-minute demo script

> Plan 06, D6 · 29 Oct 2026 · every step below was run in the workbench on that date.
>
> The case study is [case-study.html](case-study.html). The demo uses the review workbench over snapshot 2026-10-01.

## Before you start

```bash
uv run --extra workbench --env-file .env variant workbench --snapshot 2026-10-01 --db runs/workbench-demo.sqlite
```

Open http://127.0.0.1:8000. Steps 1–3 use the template ($0, instant). Step 4 makes one live agent call (about $0.003, about 15 s), so start it while you're still talking through step 3.

For each step, fill in Case intake: question, alterations (one per line, gene first) and cancer type. Then press **Save and run**.

## 0 · The one-line pitch (15 s)

> "Searching CIViC for a gene gives you everything about the gene. The real question is whether a record applies to *this* alteration in *this* tumor. Variant answers that with rules you can test, and uses an LLM only to read messy input and write the brief. I scored it once on 30 cases it had never seen."

## 1 · Near-match trap (40 s)

| Field | Value |
|---|---|
| Question | Does the KRAS G12C inhibitor evidence extend to G12D? |
| Alterations | `KRAS G12D` |
| Cancer | `lung adenocarcinoma` |
| Run with | Template |

**Point at:**
- The predictive headline: exact evidence exists, but it's weak (EIDs 91 and 305, levels C and D).
- "Evidence that does not apply": sotorasib for G12C (EID 9431, level A), with the reason that it's a different alteration from G12D.
- The prognostic section says "no exact evidence", even though broader KRAS records are shown, and each is labeled broader.

**Say:** "The strongest-looking record is the one that doesn't apply. A search result would have led with it."

## 2 · Missing context (25 s)

| Field | Value |
|---|---|
| Question | What evidence applies to this variant? |
| Alterations | `BRAF V600E` |
| Cancer | *(leave blank)* |
| Run with | Template |

**Point at:** status "context required", the message "the case gives no cancer type", and the records waiting for the tumor type. V600E evidence differs between melanoma, colorectal, thyroid and lung, so the system doesn't guess.

## 3 · Insufficient evidence (25 s)

| Field | Value |
|---|---|
| Question | Is there evidence for this ALK variant without a fusion? |
| Alterations | `ALK R1275Q` |
| Cancer | `lung adenocarcinoma` |
| Run with | Template |

**Point at:** "No exact predictive evidence for this case", plus the one broader record (EID 1237), shown with a broader label rather than promoted.

**Say:** "A correct 'we don't know' is the hardest output to get from a language model, so the rules produce it."

## 4 · The agent reads what the rules can't (50 s)

Start with the intake hint: type `EGFR c.2303G>T (p.S768I)` in Alterations. The live hint says the text isn't understood (DNA notation).

| Field | Value |
|---|---|
| Question | What does the published evidence say about EGFR TKIs for this variant? |
| Alterations | `EGFR c.2303G>T (p.S768I)` |
| Cancer | `lung adenocarcinoma` |
| Tested negative | `ALK fusion` |
| Run with | Template first, then **Run the agent on this case** from the brief page |

**Point at:**
1. The template stops: "DNA-level notation; give the protein change".
2. The agent's brief, "EGFR S768I in Lung Adenocarcinoma", shows the erlotinib conflict side by side (EIDs 1394, 2906 and 4273).
3. "How the agent got here": it passed only `S768I` to the normalizer. It removed the DNA notation and added nothing.

**Say:** "The agent can only call the same matcher. If it cites anything the tools didn't return, the answer is rejected."

## 5 · Review and the honest number (25 s)

On the agent's brief, enter a reviewer name and a note, then approve. Show the audit table, and open **Export this brief as JSON** to show the review travels with it. Try approving without a note to show it's refused.

**Close with the held-out result:**

> "On 30 frozen held-out cases, the agent got the outcome right in 94% of runs, against 60% for rules alone. It showed zero non-applying records. Its one safety miss was removing the question mark from 'ALK rearranged?', which turned an equivocal finding into a fusion. That's the first fix for v3."

## If something goes wrong

- **No API key:** the agent option is greyed out. Steps 1–3 and 5 still work. For step 4, show the held-out trace for B07 instead (`runs/traces/…@v2/heldout/B07-egfr-s768i-messy-run0.jsonl`).
- **The agent stops instead of repairing:** say so. It's a nondeterministic model, and one held-out wording ("exon 20 ins FQEA") also failed to repair in a manual workbench run. Use that to explain why scores are reported over 3 runs per case.
