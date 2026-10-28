"""Shared HTML for generated pages (EDA report, evidence briefs, evaluation report).

One self-contained page skeleton with the project's tokens for light and dark mode, plus small
helpers. Kept free of heavy dependencies so briefs can render without pandas.
"""

import html

E = html.escape


def table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<div class="tablewrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


PAGE = """<!doctype html>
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
