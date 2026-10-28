"""Exploratory data analysis of a built snapshot (Plan 02, EDA flow).

analyze() computes every figure from the snapshot with pandas and returns plain data, so the
numbers are testable. render() turns that data into one self-contained HTML report with inline,
theme-aware SVG charts. The report is regenerated with `variant eda <date>`.

Requires the optional dependency group: `uv sync --extra eda`.
"""

import html
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

from variant.loader import validate_dir
from variant.snapshot.build import V1_GENES, load_aliases, load_dropped, load_evidence, read_tsv
from variant.snapshot.download import read_manifest
from variant.snapshot.records import Direction, EvidenceRecord, Leaf, Op, Significance

GENES = ["EGFR", "KRAS", "BRAF", "ALK"]
CONTEXTS = [
    ("nsclc", "NSCLC"),
    ("nsclc_subtype", "NSCLC subtype"),
    ("broader", "Broader"),
    ("other", "Other cancer"),
]
LEVELS = ["A", "B", "C", "D", "E"]
SHAPES = [
    ("single", "Single variant"),
    ("and", "AND"),
    ("or", "OR"),
    ("nested", "Nested ( )"),
    ("not", "Has NOT"),
]


# --------------------------------------------------------------------------- analysis


def analyze(snapshot: Path, reference: Path, pilot: Path | None = None) -> dict[str, Any]:
    manifest = read_manifest(snapshot)
    evidence = load_evidence(snapshot)
    dropped = load_dropped(snapshot)
    df = pd.DataFrame([_row(r) for r in evidence.values()])
    gene_rows = df.explode("genes").rename(columns={"genes": "gene"})
    nsclc_ctx = df["disease_context"].isin(["nsclc", "nsclc_subtype"])

    pilot_conflicts, pilot_eids = _pilot_conflicts(pilot)
    total = manifest["files"]["ClinicalEvidenceSummaries.tsv"]["rows"]
    funnel = [
        ("All accepted records", total, "every row in the release"),
        (
            "Predictive or prognostic",
            total - sum(d.reason == "evidence_type" for d in dropped.values()),
            "scope §5 evidence types",
        ),
        ("Non-negated EGFR/KRAS/BRAF/ALK", len(df), "fusion partners resolved"),
        (
            "Lung or broader context",
            int((df["disease_context"] != "other").sum()),
            "drops other cancers",
        ),
        ("NSCLC or subtype", int(nsclc_ctx.sum()), "same-context evidence"),
    ]

    gene_ctx = pd.crosstab(gene_rows["gene"], gene_rows["disease_context"])
    gene_ctx = gene_ctx.reindex(index=GENES, columns=[c for c, _ in CONTEXTS], fill_value=0)
    lvl = gene_rows[gene_rows["disease_context"].isin(["nsclc", "nsclc_subtype"])]
    gene_lvl = pd.crosstab(lvl["gene"], lvl["level"]).reindex(
        index=GENES, columns=LEVELS, fill_value=0
    )

    singles = df[df["shape"] == "single"]
    spread_tab = pd.crosstab(singles["profile_name"], singles["disease_context"])
    spread_tab = spread_tab.reindex(columns=[c for c, _ in CONTEXTS], fill_value=0)
    spread_tab["total"] = spread_tab.sum(axis=1)
    spread_tab = spread_tab.sort_values(["total"], ascending=False, kind="stable")
    spread = spread_tab.head(10).reset_index().to_dict("records")

    release = snapshot / "raw"
    variants = read_tsv(release / "VariantSummaries.tsv")
    alk_feature_only = int(df["feature_names"].apply(lambda names: "ALK" in names).sum())
    alk_resolved = int(gene_rows["gene"].eq("ALK").sum())

    conflicts = _conflicts(evidence.values(), pilot_conflicts)
    duplicates = _duplicates(variants, df, load_aliases(reference / "variant_aliases.yaml"))

    profile_eids = df.groupby("profile_name")["eid"].apply(set).to_dict()
    candidates = [
        {
            "profile": row["profile_name"],
            "total": int(row["total"]),
            "nsclc": int(row["nsclc"] + row["nsclc_subtype"]),
            "other": int(row["other"]),
            "in_pilot": bool(profile_eids[row["profile_name"]] & pilot_eids),
        }
        for row in spread_tab.reset_index().to_dict("records")
        if row["total"] >= 10 and row["other"] / row["total"] >= 0.6
    ]

    quality = {
        "flagged": int(df["flagged"].sum()),
        "no_doid": int(df["doid"].isna().sum()),
        "unrated": int(df["rating"].isna().sum()),
        "does_not_support": int((df["direction"] == "DOES_NOT_SUPPORT").sum()),
        "pred_no_therapy": int(
            ((df["evidence_type"] == "PREDICTIVE") & (df["therapy_count"] == 0)).sum()
        ),
    }
    return {
        "release": manifest["release"],
        "release_date": manifest["release_date"],
        "files": manifest["files"],
        "build": manifest.get("build", {}),
        "funnel": funnel,
        "gene_ctx": gene_ctx.astype(int).to_dict("index"),
        "gene_lvl": gene_lvl.astype(int).to_dict("index"),
        "shapes": {k: int((df["shape"] == k).sum()) for k, _ in SHAPES},
        "alk": {"feature_only": alk_feature_only, "resolved": alk_resolved},
        "spread": spread,
        "conflicts": conflicts,
        "duplicates": duplicates,
        "candidates": candidates,
        "quality": quality,
        "negated_only": sorted(
            (
                {"eid": d.eid, "profile": d.detail}
                for d in dropped.values()
                if d.reason == "negated_only"
            ),
            key=lambda d: d["eid"],
        ),
        "pilot_eids_in_snapshot": sorted(e for e in pilot_eids if e in evidence),
        "pilot_eids_total": len(pilot_eids),
        "dropped": manifest.get("build", {}).get("dropped", {}),
        "matcher": _matcher_diagnostics(snapshot, reference, pilot),
        "categories": _category_coverage(snapshot, reference, evidence),
    }


# Matcher outcomes grouped from most to least applicable, drawn with the ordinal context colours.
OUTCOME_GROUPS = [
    ("exact", "Exact", ["exact"]),
    ("broader", "Broader (shown, labeled)", ["broader_alteration", "broader_context"]),
    (
        "not_applicable",
        "Does not apply: alteration",
        ["near_match", "combination_partner_absent", "negation_unverified"],
    ),
    (
        "elsewhere",
        "Does not apply: disease or missing context",
        ["wrong_context", "context_missing"],
    ),
]
OUTCOME_CLASSES = {
    "exact": "nsclc",
    "broader": "nsclc_subtype",
    "not_applicable": "broader",
    "elsewhere": "other",
}


def _matcher_diagnostics(
    snapshot: Path, reference: Path, pilot: Path | None
) -> list[dict[str, Any]]:
    if pilot is None:
        return []
    from variant.match.matcher import Matcher, compare

    matcher, report = Matcher.load(snapshot, reference), validate_dir(pilot)
    rows = []
    for case_id in sorted(report.cases):
        result = matcher.match(report.cases[case_id])
        counts: dict[str, int] = {}
        for record in result.records:
            counts[str(record.outcome)] = counts.get(str(record.outcome), 0) + 1
        row = {
            "profile_name": case_id,
            "status": result.status.value,
            "counts": counts,
            "total": len(result.records),
            "conforms": not compare(result, report.labels[case_id]),
        }
        for key, _, members in OUTCOME_GROUPS:
            row[key] = sum(counts.get(m, 0) for m in members)
        rows.append(row)
    return rows


def _category_coverage(
    snapshot: Path, reference: Path, evidence: dict[int, EvidenceRecord]
) -> list[dict[str, Any]]:
    from variant.normalize.catalog import load_catalog
    from variant.normalize.proteins import load_proteins

    catalog = load_catalog(snapshot, reference, load_proteins(reference / "proteins"))
    used: dict[int, int] = {}
    for record in evidence.values():
        for vid in record.variant_ids:
            used[vid] = used.get(vid, 0) + 1
    rows = []
    for vid, allele in catalog.alleles.items():
        if (
            vid not in used
            or allele.form not in ("category", "never")
            or not allele.genes & set(GENES)
        ):
            continue
        rule = allele.rule
        if rule is None:
            summary = "contains no sequence variant"
        elif len(rule.codons) > 4000:
            summary = "any sequence change in the gene" + (
                f", except {', '.join(rule.exclude)}" if rule.exclude else ""
            )
        else:
            lo, hi = min(rule.codons), max(rule.codons)
            span = (
                f"codon {lo}"
                if lo == hi
                else f"codons {lo}–{hi}"
                if len(rule.codons) == hi - lo + 1
                else f"codons {', '.join(map(str, sorted(rule.codons)))}"
            )
            summary = f"{', '.join(sorted(k.value for k in rule.kinds))} at {span}"
            if rule.exclude:
                summary += f", except {', '.join(rule.exclude)}"
        rows.append({"name": allele.name, "records": used[vid], "rule": summary})
    return sorted(rows, key=lambda r: (-r["records"], r["name"]))


def _row(r: EvidenceRecord) -> dict[str, Any]:
    return {
        "eid": r.eid,
        "genes": r.genes,
        "disease_context": r.disease_context.value,
        "level": r.level.value,
        "profile_name": r.profile_name,
        "shape": _shape(r.profile_tree),
        "flagged": r.flagged,
        "doid": r.doid,
        "rating": r.rating,
        "direction": r.direction.value,
        "evidence_type": r.evidence_type.value,
        "therapy_count": len(r.therapies),
        "feature_names": _feature_names(r.profile_tree),
    }


def _shape(tree: Leaf | Op) -> str:
    if isinstance(tree, Leaf):
        return "single"
    if _has(tree, "not"):
        return "not"
    if any(isinstance(arg, Op) for arg in tree.args):
        return "nested"
    return tree.kind


def _has(tree: Leaf | Op, kind: str) -> bool:
    return isinstance(tree, Op) and (tree.kind == kind or any(_has(a, kind) for a in tree.args))


def _feature_names(tree: Leaf | Op) -> list[str]:
    """First word of each leaf name, which is the CIViC feature (gene or fusion) it belongs to."""
    if isinstance(tree, Leaf):
        return [tree.name.split()[0]]
    return [n for arg in tree.args for n in _feature_names(arg)]


def _pilot_conflicts(pilot: Path | None) -> tuple[dict[frozenset[int], str], set[int]]:
    if pilot is None:
        return {}, set()
    report = validate_dir(pilot)
    conflicts, eids = {}, set()
    for case_id, label in report.labels.items():
        for item in label.must_include:
            eids.add(item.eid)
        for item in label.must_exclude_from_main:
            eids.add(item.eid)
        for conflict in label.required_conflicts:
            conflicts[frozenset(conflict.eids)] = case_id.split("-")[0]
            eids.update(conflict.eids)
    return conflicts, eids


def _conflicts(records: Any, pilot: dict[frozenset[int], str]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str], dict[str, list[EvidenceRecord]]] = defaultdict(
        lambda: defaultdict(list)
    )
    contexts: dict[tuple[str, str, str], str] = {}
    for r in records:
        if r.evidence_type.value != "PREDICTIVE" or not r.therapies:
            continue
        if r.significance is Significance.SENSITIVITYRESPONSE:
            side = "for" if r.direction is Direction.SUPPORTS else "against"
        elif r.significance in (Significance.RESISTANCE, Significance.REDUCED_SENSITIVITY) and (
            r.direction is Direction.SUPPORTS
        ):
            side = "against"
        else:
            continue
        key = (r.profile_name, r.disease, ", ".join(sorted(r.therapies)))
        groups[key][side].append(r)
        contexts[key] = r.disease_context.value
    out = []
    for key, sides in groups.items():
        if sides["for"] and sides["against"]:
            eids = {r.eid for r in sides["for"] + sides["against"]}
            used = next((case for ids, case in pilot.items() if ids <= eids), "")
            out.append(
                {
                    "profile": key[0],
                    "disease": key[1],
                    "therapy": key[2],
                    "context": contexts[key],
                    "for": [
                        (r.eid, r.level.value) for r in sorted(sides["for"], key=lambda r: r.eid)
                    ],
                    "against": [
                        (r.eid, r.level.value)
                        for r in sorted(sides["against"], key=lambda r: r.eid)
                    ],
                    "pilot": used,
                }
            )
    nsclc_first = {"nsclc": 0, "nsclc_subtype": 0, "broader": 1, "other": 2}
    return sorted(out, key=lambda c: (nsclc_first[c["context"]], c["profile"], c["therapy"]))


def _normalized(name: str) -> str:
    name = (
        name.lower()
        .replace("deletion", "del")
        .replace("insertion", "ins")
        .replace("duplication", "dup")
    )
    return re.sub(r"[^a-z0-9]", "", name)


def _duplicates(
    variants: list[dict[str, str]], df: pd.DataFrame, aliases: dict[int, int]
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for v in variants:
        if v["feature_type"] == "Gene" and v["feature_name"] in V1_GENES:
            groups[(v["feature_name"], _normalized(v["variant"]))].append(v)
    out = []
    for (gene, _), members in sorted(groups.items()):
        if len(members) < 2:
            continue
        ids = [int(m["variant_id"]) for m in members]
        out.append(
            {
                "gene": gene,
                "variants": [{"id": int(m["variant_id"]), "name": m["variant"]} for m in members],
                "aliased": all(i in aliases or i in aliases.values() for i in ids),
            }
        )
    return out


# --------------------------------------------------------------------------- rendering

E = html.escape


def _fmt(n: int) -> str:
    return f"{n:,}"


def _funnel_svg(steps: list[tuple[str, int, str]]) -> str:
    width, label_w, bar_x, bar_w, row_h = 760, 230, 240, 430, 40
    top = steps[0][1]
    parts = [
        f'<svg viewBox="0 0 {width} {len(steps) * row_h + 16}" role="img" aria-label="Scope funnel">'
    ]
    for i, (label, n, note) in enumerate(steps):
        y = 8 + i * row_h
        w = max(4, bar_w * n / top)
        parts.append(
            f'<g class="hit"><title>{E(label)}: {_fmt(n)} records ({n / top:.0%} of all) · {E(note)}</title>'
            f'<rect x="0" y="{y}" width="{width}" height="{row_h - 6}" fill="transparent"/>'
            f'<text class="v-lab" x="{label_w}" y="{y + 15}" text-anchor="end">{E(label)}</text>'
            f'<text class="v-sub" x="{label_w}" y="{y + 29}" text-anchor="end">{E(note)}</text>'
            f'<rect class="bar" x="{bar_x}" y="{y + 4}" width="{w:.1f}" height="24" rx="4"/>'
            f'<text class="v-num" x="{bar_x + w + 8:.1f}" y="{y + 21}">{_fmt(n)}</text></g>'
        )
    return "".join(parts) + "</svg>"


def _step(n: int, top: int) -> int:
    return 0 if n == 0 else min(6, 1 + int(5 * (n / top) ** 0.5))  # square-root scale


def _heatmap_svg(
    table: dict[str, dict[str, int]], columns: list[tuple[str, str]], label: str, col_w: int
) -> str:
    label_w, cell_h = 70, 38
    rows = list(table)
    top = max([table[r][c] for r in rows for c, _ in columns] + [1])
    width, height = label_w + col_w * len(columns) + 4, 30 + cell_h * len(rows) + 4
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{E(label)}">']
    for j, (_, title) in enumerate(columns):
        x = label_w + col_w * j + col_w / 2
        parts.append(f'<text class="v-sub" x="{x}" y="18" text-anchor="middle">{E(title)}</text>')
    for i, row in enumerate(rows):
        y = 28 + i * cell_h
        parts.append(
            f'<text class="v-lab" x="{label_w - 10}" y="{y + cell_h / 2 + 4}" text-anchor="end">{row}</text>'
        )
        for j, (key, title) in enumerate(columns):
            n, x = table[row][key], label_w + col_w * j
            k = _step(n, top)
            parts.append(
                f'<g class="hit"><title>{row} · {E(title)}: {n} record{"s" if n != 1 else ""}</title>'
                f'<rect class="s{k}" x="{x + 1}" y="{y + 1}" width="{col_w - 2}" height="{cell_h - 2}" rx="4"/>'
                f'<text class="t{k}" x="{x + col_w / 2}" y="{y + cell_h / 2 + 5}" text-anchor="middle">{n}</text></g>'
            )
    return "".join(parts) + "</svg>"


def _bars_svg(items: list[tuple[str, int, str]], label: str, scale_to: int | None = None) -> str:
    width, label_w, bar_w = 460, 130, 250
    top = scale_to or max([n for _, n, _ in items] + [1])
    parts = [
        f'<svg viewBox="0 0 {width} {len(items) * 34 + 8}" role="img" aria-label="{E(label)}">'
    ]
    for i, (name, n, cls) in enumerate(items):
        y = 6 + i * 34
        w = max(4, bar_w * n / top) if n else 0
        parts.append(
            f'<g class="hit"><title>{E(name)}: {n}</title><rect x="0" y="{y}" width="{width}" height="30" fill="transparent"/>'
            f'<text class="v-lab" x="{label_w - 10}" y="{y + 19}" text-anchor="end">{E(name)}</text>'
        )
        if n:
            parts.append(
                f'<rect class="{cls}" x="{label_w}" y="{y + 5}" width="{w:.1f}" height="20" rx="4"/>'
            )
        parts.append(f'<text class="v-num" x="{label_w + w + 8:.1f}" y="{y + 20}">{n}</text></g>')
    return "".join(parts) + "</svg>"


def _spread_svg(
    rows: list[dict[str, Any]],
    keys: list[tuple[str, str]] = CONTEXTS,
    classes: dict[str, str] | None = None,
) -> str:
    width, label_w, bar_w, row_h = 800, 200, 510, 32
    parts = [
        f'<svg viewBox="0 0 {width} {len(rows) * row_h + 10}" role="img" aria-label="Disease context split per profile">'
    ]
    for i, row in enumerate(rows):
        y, x, total = 4 + i * row_h, label_w, row["total"]
        parts.append(
            f'<text class="v-lab" x="{label_w - 10}" y="{y + 19}" text-anchor="end">{E(row["profile_name"])}</text>'
        )
        segments = [(k, title, row[k]) for k, title in keys if row[k]]
        for j, (key, title, n) in enumerate(segments):
            w = bar_w * n / total
            gap = 2 if j < len(segments) - 1 else 0
            parts.append(
                f'<g class="hit"><title>{E(row["profile_name"])} · {title}: {n} of {total} ({n / total:.0%})</title>'
                f'<rect class="c-{(classes or {}).get(key, key)}" x="{x:.1f}" y="{y + 5}" width="{max(1, w - gap):.1f}" height="20" rx="3"/></g>'
            )
            x += w
        parts.append(
            f'<text class="v-num" x="{label_w + bar_w + 10}" y="{y + 20}">n = {total}</text>'
        )
    return "".join(parts) + "</svg>"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<div class="tablewrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def render(data: dict[str, Any]) -> str:
    ctx_name = dict(CONTEXTS)
    f, q, alk = data["funnel"], data["quality"], data["alk"]
    conflicts = data["conflicts"]
    nsclc_conflicts = [c for c in conflicts if c["context"] in ("nsclc", "nsclc_subtype")]
    ramp = "".join(f'<b style="background: var(--seq-{i})"></b>' for i in range(1, 7))
    ctx_legend = "".join(f'<span><i class="c-{k}"></i>{t}</span>' for k, t in CONTEXTS)

    files = _table(
        ["File", "Rows", "SHA-256"],
        [
            [f"<code>{E(name)}</code>", _fmt(meta["rows"]), f"<code>{meta['sha256'][:16]}…</code>"]
            for name, meta in sorted(data["files"].items())
        ],
    )
    conflict_rows = [
        [
            f"<code>{E(c['profile'])}</code>",
            f"{E(c['disease'])}<br><span class='chip'>{ctx_name[c['context']]}</span>",
            E(c["therapy"]),
            ", ".join(f"{e} ({lv})" for e, lv in c["for"]),
            ", ".join(f"{e} ({lv})" for e, lv in c["against"]),
            c["pilot"] or "—",
        ]
        for c in conflicts
    ]
    dup_rows = [
        [
            d["gene"],
            " · ".join(
                f"{E(v['name'])} <span class='muted'>#{v['id']}</span>" for v in d["variants"]
            ),
            "aliased" if d["aliased"] else "<b>proposal: review for variant_aliases.yaml</b>",
        ]
        for d in data["duplicates"]
    ]
    cand_conflicts = [c for c in nsclc_conflicts if not c["pilot"]]
    cand_rows = [
        [
            f"<code>{E(c['profile'])}</code>",
            E(c["therapy"]),
            "conflicting",
            f"{len(c['for'])} for · {len(c['against'])} against",
        ]
        for c in cand_conflicts
    ]
    cand_rows += [
        [
            f"<code>{E(c['profile'])}</code>",
            "—",
            "missing context / wrong context",
            f"{c['other']} of {c['total']} records in other cancers, {c['nsclc']} in NSCLC"
            + (" · already used in the pilot" if c["in_pilot"] else ""),
        ]
        for c in data["candidates"]
    ]
    spread_rows = [
        [f"<code>{E(r['profile_name'])}</code>", *[str(r[k]) for k, _ in CONTEXTS], str(r["total"])]
        for r in data["spread"]
    ]
    negated = "".join(
        f"<li>EID {d['eid']}: <code>{E(d['profile'])}</code></li>" for d in data["negated_only"]
    )
    dropped = ", ".join(f"{k}: {_fmt(v)}" for k, v in data["dropped"].items())

    body = f"""
<header class="top">
  <div class="eyebrow">Variant · exploratory data analysis</div>
  <h1>CIViC snapshot {data["release_date"]}</h1>
  <p class="lede">Generated by <code>variant eda {data["release_date"]}</code> from the frozen release {data["release"]}. Every number below is computed from <code>evidence.jsonl</code> and <code>dropped.jsonl</code>. Hover over any bar or cell for its exact value.</p>
  <p class="note">Pilot labels: {len(data["pilot_eids_in_snapshot"])} of {data["pilot_eids_total"]} labeled EIDs are in the in-scope table. Dropped records: {dropped}.</p>
</header>

<section><h2>Provenance</h2>{files}</section>

<section class="viz"><h2>1 · From release to usable evidence</h2>
  <div class="chart w-wide">{_funnel_svg(f)}</div>
  <p class="takeaway">{f[4][1]} records ({f[4][1] / f[0][1]:.0%} of the release) are same-context NSCLC evidence for the four genes. {f[3][1] - f[4][1]} more are lung or broader context and appear only with a "broader" label.</p>
</section>

<div class="grid2">
  <section class="viz"><h2>2 · Gene × disease context</h2>
    <div class="chart w-mid">{_heatmap_svg(data["gene_ctx"], CONTEXTS, "Records per gene by disease context", 104)}</div>
    <div class="legend"><span><span class="ramp">{ramp}</span>fewer → more records (square-root scale)</span></div>
  </section>
  <section class="viz"><h2>3 · NSCLC-context records by level</h2>
    <div class="chart w-mid">{_heatmap_svg(data["gene_lvl"], [(lv, f"Level {lv}") for lv in LEVELS], "NSCLC-context records per gene by evidence level", 78)}</div>
    <div class="legend"><span><span class="ramp">{ramp}</span>fewer → more records</span></div>
  </section>
</div>

<section class="viz"><h2>4 · Disease spread of the ten most-cited single-variant profiles</h2>
  <div class="chart w-wide">{_spread_svg(data["spread"])}</div>
  <div class="legend">{ctx_legend}</div>
  <details><summary>Show as a table</summary>{_table(["Profile", *[t for _, t in CONTEXTS], "Total"], spread_rows)}</details>
</section>

<div class="grid2">
  <section class="viz"><h2>5 · Profile shapes</h2>
    <div class="chart w-mid">{_bars_svg([(t, data["shapes"][k], "bar") for k, t in SHAPES], "Profile shapes")}</div>
  </section>
  <section class="viz"><h2>6 · Fusion resolution for ALK</h2>
    <div class="chart w-mid">{_bars_svg([("Feature = ALK", alk["feature_only"], "bar muted"), ("Partners resolved", alk["resolved"], "bar")], "ALK records", alk["resolved"])}</div>
    <p class="takeaway">Resolving fusion partners finds {alk["resolved"] - alk["feature_only"]} ALK records that a "feature = ALK" filter would miss.</p>
  </section>
</div>

<section class="viz"><h2>7 · Conflicts: same profile, disease and therapy</h2>
  <p class="takeaway">{len(conflicts)} groups in scope, {len(nsclc_conflicts)} in NSCLC context. "Pilot" names the case that already tests a group.</p>
  {_table(["Profile", "Disease", "Therapy", "Supports response (EID, level)", "Resistance or no response", "Pilot"], conflict_rows)}
</section>

<div class="grid2">
  <section class="viz"><h2>8 · Duplicate variants</h2>
    {_table(["Gene", "Variants", "Status"], dup_rows) if dup_rows else '<p class="note">None found.</p>'}
  </section>
  <section class="viz"><h2>9 · Data quality</h2>
    <div class="tiles">
      <div class="tile"><b>{q["flagged"]}</b><span>flagged by curators</span></div>
      <div class="tile"><b>{q["no_doid"]}</b><span>no disease ID</span></div>
      <div class="tile"><b>{q["unrated"]}</b><span>no rating</span></div>
      <div class="tile"><b>{q["does_not_support"]}</b><span>"does not support" records</span></div>
      <div class="tile"><b>{q["pred_no_therapy"]}</b><span>predictive, no therapy</span></div>
    </div>
  </section>
</div>

<section class="viz"><h2>Benchmark case candidates</h2>
  <p class="takeaway">Proposals only. None becomes a benchmark case until it's reviewed.</p>
  {_table(["Profile", "Therapy", "Role", "Why"], cand_rows)}
</section>

<section class="viz"><h2>10 · Matcher diagnostics: pilot case pools by outcome</h2>
  <div class="chart w-wide">{_spread_svg(data["matcher"], [(k, t) for k, t, _ in OUTCOME_GROUPS], OUTCOME_CLASSES) if data["matcher"] else ""}</div>
  <div class="legend">{"".join(f'<span><i class="c-{OUTCOME_CLASSES[k]}"></i>{t}</span>' for k, t, _ in OUTCOME_GROUPS)}</div>
  <p class="takeaway">Every record that shares a gene with a pilot case gets exactly one outcome. {sum(r["conforms"] for r in data["matcher"])} of {len(data["matcher"])} pilot cases conform to their labels (<code>variant match-check</code>).</p>
  {_table(["Case", "Status", "Outcomes"], [[f"<code>{E(r['profile_name'])}</code>", r["status"], ", ".join(f"{k} {v}" for k, v in sorted(r["counts"].items()))] for r in data["matcher"]])}
</section>

<section class="viz"><h2>11 · Category rules in use</h2>
  <p class="takeaway">What each in-scope CIViC category contains, from <code>data/reference/variant_categories.yaml</code>.</p>
  {_table(["Category", "Records", "Rule"], [[f"<code>{E(c['name'])}</code>", str(c["records"]), E(c["rule"])] for c in data["categories"]])}
</section>

<section class="viz"><h2>Records dropped as negated-only</h2>
  <p class="takeaway">Their only v1-gene component sits under NOT (scope §6), so they're out of scope for that gene.</p>
  <ul>{negated}</ul>
</section>
"""
    return _PAGE.replace("{{TITLE}}", f"Variant EDA {data['release_date']}").replace(
        "{{BODY}}", body
    )


def write_report(snapshot: Path, reference: Path, pilot: Path | None, out: Path) -> dict[str, Any]:
    data = analyze(snapshot, reference, pilot)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data), encoding="utf-8")
    return data


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{{TITLE}}</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,600&display=swap">
<style>
:root {
  --bg: #f6f8fa; --surface: #ffffff; --fg: #1d2a33; --muted: #5a6b78; --line: #cfd8e0; --accent: #3f6585;
  --code-bg: #eef2f6;
  --ctx-nsclc: #184f95; --ctx-nsclc_subtype: #3987e5; --ctx-broader: #86b6ef; --ctx-other: #c5ccd3;
  --seq-0: #f1f4f7; --seq-1: #cde2fb; --seq-2: #9ec5f4; --seq-3: #6da7ec; --seq-4: #3987e5; --seq-5: #256abf; --seq-6: #184f95;
  --seq-ink-lo: #1d2a33; --seq-ink-hi: #ffffff;
  --serif: "Source Serif 4", Georgia, serif; --sans: "IBM Plex Sans", system-ui, -apple-system, Arial, sans-serif;
  --mono: "IBM Plex Mono", ui-monospace, Menlo, monospace; color-scheme: light;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #12181d; --surface: #1a2229; --fg: #e3e9ee; --muted: #9aabb8; --line: #33414c; --accent: #8fb4d4; --code-bg: #1f2931;
  --ctx-nsclc: #9ec5f4; --ctx-nsclc_subtype: #5598e7; --ctx-broader: #256abf; --ctx-other: #3d4954;
  --seq-0: #1f2931; --seq-1: #1c3d63; --seq-2: #1c5cab; --seq-3: #2a78d6; --seq-4: #5598e7; --seq-5: #86b6ef; --seq-6: #b7d3f6;
  --seq-ink-lo: #e3e9ee; --seq-ink-hi: #12181d; color-scheme: dark; } }
:root[data-theme="dark"] {
  --bg: #12181d; --surface: #1a2229; --fg: #e3e9ee; --muted: #9aabb8; --line: #33414c; --accent: #8fb4d4; --code-bg: #1f2931;
  --ctx-nsclc: #9ec5f4; --ctx-nsclc_subtype: #5598e7; --ctx-broader: #256abf; --ctx-other: #3d4954;
  --seq-0: #1f2931; --seq-1: #1c3d63; --seq-2: #1c5cab; --seq-3: #2a78d6; --seq-4: #5598e7; --seq-5: #86b6ef; --seq-6: #b7d3f6;
  --seq-ink-lo: #e3e9ee; --seq-ink-hi: #12181d; color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 400 15px/1.6 var(--sans);
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); padding-block: 32px 64px; }
main { max-width: 1100px; margin: 0 auto; display: grid; gap: 40px; }
h1, h2 { font-family: var(--serif); font-weight: 600; margin: 0; line-height: 1.2; text-wrap: balance; }
h1 { font-size: 2.2rem; } h2 { font-size: 1.25rem; }
p { margin: 0; } section { display: grid; gap: 12px; min-width: 0; }
.eyebrow { font: 500 0.75rem/1.2 var(--mono); letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
.top { display: grid; gap: 12px; border-bottom: 1px solid var(--line); padding-bottom: 24px; }
.lede { font-size: 1.05rem; color: var(--muted); max-width: 75ch; }
.note, .takeaway { color: var(--muted); font-size: 0.9rem; max-width: 80ch; }
code { font-family: var(--mono); font-size: 0.86em; background: var(--code-bg); padding: 0.1em 0.3em; border-radius: 4px; }
.grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 24px; }
@media (max-width: 900px) { .grid2 { grid-template-columns: 1fr; } }
.chart { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px; overflow-x: auto; }
.chart svg { display: block; width: 100%; height: auto; }
.chart.w-wide svg { min-width: 680px; max-width: 900px; } .chart.w-mid svg { min-width: 440px; max-width: 540px; }
svg text { fill: var(--fg); font-family: var(--sans); font-size: 13px; }
svg .v-lab { font-weight: 500; } svg .v-sub { fill: var(--muted); font-size: 11.5px; }
svg .v-num { font-family: var(--mono); font-size: 12px; }
svg .bar { fill: var(--accent); } svg .bar.muted { fill: var(--line); }
svg .hit:hover rect[class] { opacity: 0.85; }
svg .c-nsclc { fill: var(--ctx-nsclc); } svg .c-nsclc_subtype { fill: var(--ctx-nsclc_subtype); }
svg .c-broader { fill: var(--ctx-broader); } svg .c-other { fill: var(--ctx-other); }
svg .s0 { fill: var(--seq-0); } svg .s1 { fill: var(--seq-1); } svg .s2 { fill: var(--seq-2); } svg .s3 { fill: var(--seq-3); }
svg .s4 { fill: var(--seq-4); } svg .s5 { fill: var(--seq-5); } svg .s6 { fill: var(--seq-6); }
svg .t0 { fill: var(--muted); } svg .t1, svg .t2, svg .t3 { fill: var(--seq-ink-lo); } svg .t4, svg .t5, svg .t6 { fill: var(--seq-ink-hi); }
svg [class^="t"] { font-family: var(--mono); font-weight: 500; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 0.85rem; color: var(--muted); }
.legend i { display: inline-block; width: 14px; height: 14px; border-radius: 3px; vertical-align: -2px; margin-right: 6px; }
.legend i.c-nsclc { background: var(--ctx-nsclc); } .legend i.c-nsclc_subtype { background: var(--ctx-nsclc_subtype); }
.legend i.c-broader { background: var(--ctx-broader); } .legend i.c-other { background: var(--ctx-other); }
.legend .ramp { display: inline-flex; gap: 2px; vertical-align: -2px; margin-right: 6px; }
.legend .ramp b { width: 14px; height: 14px; border-radius: 3px; display: inline-block; }
.tablewrap { overflow-x: auto; border: 1px solid var(--line); border-radius: 10px; background: var(--surface); }
table { border-collapse: collapse; width: 100%; min-width: 600px; font-size: 0.9rem; }
th, td { text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font: 500 0.72rem/1.3 var(--mono); letter-spacing: 0.05em; text-transform: uppercase; color: var(--muted); background: var(--code-bg); }
tr:last-child td { border-bottom: none; }
.chip { display: inline-block; margin-top: 4px; font: 500 0.7rem/1 var(--mono); padding: 3px 6px; border-radius: 4px; border: 1px solid var(--line); color: var(--muted); }
.muted { color: var(--muted); }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 12px; }
.tile { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 14px; display: grid; gap: 4px; }
.tile b { font: 600 1.6rem/1 var(--serif); font-variant-numeric: tabular-nums; } .tile span { font-size: 0.85rem; color: var(--muted); }
details summary { cursor: pointer; color: var(--accent); font-size: 0.9rem; } details .tablewrap { margin-top: 10px; }
ul { margin: 0; padding-left: 1.2em; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
</style></head>
<body><main>{{BODY}}</main></body></html>
"""
