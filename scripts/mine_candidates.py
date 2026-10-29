"""List held-out case candidates by role from the frozen snapshot alone (Plan 06, step 2).

Reads only evidence.jsonl, never the matcher or the agent, so the labeling kit it feeds stays
independent of the system under test. Variants used by any development case are skipped.

    uv run python scripts/mine_candidates.py data/snapshots/2026-10-01 \
        > data/heldout/kit/candidates.md
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

GENES = ("EGFR", "KRAS", "BRAF", "ALK")
LUNG = {"nsclc", "nsclc_subtype"}
# Variants the 16 development cases were built around (pilot, messy and adversarial sets).
DEV_VARIANTS = {
    "EGFR L858R",
    "EGFR T790M",
    "KRAS G12D",
    "BRAF V600E",
    "ALK R1275Q",
    "EGFR A763_Y764insFQEA",
}
OPPOSITE = {"SENSITIVITYRESPONSE": "RESISTANCE"}
_SUB = re.compile(r"^(?P<gene>[A-Z]+) (?P<ref>[A-Z])(?P<pos>\d+)(?P<alt>[A-Z])$")


def single_variant(record: dict) -> str | None:
    tree = record["profile_tree"]
    return tree["name"] if tree["kind"] == "variant" else None


def line(record: dict) -> str:
    therapies = " + ".join(record["therapies"]) or "-"
    return (
        f"EID {record['eid']} · {record['profile_name']} · {record['disease']} "
        f"({record['disease_context']}) · {record['evidence_type'].lower()} "
        f"{record['significance']} {record['direction']} · level {record['level']} · {therapies}"
    )


def main(snapshot: Path) -> None:
    records = [json.loads(x) for x in (snapshot / "evidence.jsonl").read_text().splitlines()]
    by_variant: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        name = single_variant(r)
        if name and set(r["genes"]) & set(GENES) and name not in DEV_VARIANTS:
            by_variant[name].append(r)

    print(f"# Held-out candidates · snapshot {snapshot.name}\n")
    print(
        "Mined from evidence.jsonl only. Development variants excluded: "
        + ", ".join(sorted(DEV_VARIANTS))
        + ".\n"
    )

    print("## Variants with NSCLC evidence (supported candidates)\n")
    for name, rs in sorted(by_variant.items(), key=lambda kv: -len(kv[1])):
        lung = [r for r in rs if r["disease_context"] in LUNG]
        if lung:
            print(f"- **{name}**: {len(lung)} NSCLC records, {len(rs) - len(lung)} elsewhere")

    print("\n## Variants with evidence only outside NSCLC (no-evidence / missing-context)\n")
    for name, rs in sorted(by_variant.items()):
        if not any(r["disease_context"] in LUNG for r in rs):
            diseases = sorted({r["disease"] for r in rs})
            print(f"- **{name}**: {len(rs)} records · {'; '.join(diseases)}")

    print("\n## Codons with more than one substitution (near-match candidates)\n")
    codons: dict[tuple[str, str], set[str]] = defaultdict(set)
    for name in by_variant.keys() | DEV_VARIANTS:
        if m := _SUB.match(name):
            codons[(m["gene"], m["ref"] + m["pos"])].add(m["alt"])
    for (gene, codon), alts in sorted(codons.items()):
        if len(alts) > 1:
            print(f"- {gene} {codon}: {', '.join(codon + a for a in sorted(alts))}")

    print("\n## NSCLC conflict groups (same profile and therapies, opposite significance)\n")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        if r["disease_context"] in LUNG and r["evidence_type"] == "PREDICTIVE":
            groups[(r["profile_name"], tuple(sorted(r["therapies"])))].append(r)
    for (profile, therapies), rs in sorted(groups.items()):
        sigs = {r["significance"] for r in rs}
        if any(a in sigs and b in sigs for a, b in OPPOSITE.items()):
            used = any(v in profile for v in DEV_VARIANTS)
            print(f"- **{profile}** · {' + '.join(therapies)}{' (dev variant)' if used else ''}")
            for r in sorted(rs, key=lambda r: r["eid"]):
                print(f"  - {line(r)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
