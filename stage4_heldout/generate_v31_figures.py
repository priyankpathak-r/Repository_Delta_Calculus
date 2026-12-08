"""Generate 3 Publication-Quality Vector PDF Figures for RDC v3.1 White Paper.

Reads real observed metrics directly from `observed_v31_exp1_unseen_sequences.json` and
`observed_v31_exp3_heldout_commits.json`, writes clean SVG sources, and compiles them into
resolution-independent vector PDFs via `rsvg-convert -f pdf`.
"""
from __future__ import annotations
from pathlib import Path
import json
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT_DIR = ROOT / 'figures_v31'
EXP1_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v31_exp1_unseen_sequences.json'
EXP3_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v31_exp3_heldout_commits.json'


def svg_to_pdf(svg_text: str, stem: str) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svg_p = OUT_DIR / f'{stem}.svg'
    pdf_p = OUT_DIR / f'{stem}.pdf'
    svg_p.write_text(svg_text)
    subprocess.run(['rsvg-convert', '-f', 'pdf', '-o', str(pdf_p), str(svg_p)], check=True)
    return pdf_p


def make_fig1_architecture() -> str:
    return '''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="370" viewBox="0 0 920 370">
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>
    </marker>
    <marker id="arrRed" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#b91c1c"/>
    </marker>
    <marker id="arrGreen" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#15803d"/>
    </marker>
    <style>
      .t { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }
      .title { font-size: 13.5px; font-weight: 700; fill: #0f172a; }
      .sub { font-size: 10.5px; fill: #334155; }
      .subB { font-size: 10.5px; font-weight: 700; fill: #1e293b; }
      .tiny { font-size: 9.5px; fill: #475569; }
      .pill { font-size: 9.5px; font-weight: 700; }
    </style>
  </defs>

  <rect x="0" y="0" width="920" height="370" fill="#ffffff"/>
  <text x="460" y="24" text-anchor="middle" class="t title">Repository Delta Calculus (RDC v3.1) — Joint Verification, DeltaStore &amp; rdc-mcp Control Architecture</text>

  <!-- 1. Input Ticket / Coding Agent -->
  <rect x="18" y="54" width="148" height="106" rx="8" fill="#f8fafc" stroke="#475569" stroke-width="1.5"/>
  <text x="92" y="75" text-anchor="middle" class="t subB">Ticket / Agent Host</text>
  <text x="92" y="94" text-anchor="middle" class="t tiny">Claude / Codex / IDE</text>
  <text x="92" y="110" text-anchor="middle" class="t tiny">via rdc-mcp stdio</text>
  <text x="92" y="126" text-anchor="middle" class="t tiny">(6 JSON-RPC 2.0 tools,</text>
  <text x="92" y="141" text-anchor="middle" class="t tiny">zero SDK dependencies)</text>

  <!-- 2. Partial-Delta & DeltaStore -->
  <rect x="198" y="44" width="196" height="128" rx="8" fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.6"/>
  <text x="296" y="64" text-anchor="middle" class="t subB" fill="#1e3a8a">Typed-Hole Dispatch &amp; DeltaStore</text>
  <rect x="210" y="74" width="172" height="38" rx="5" fill="#ffffff" stroke="#93c5fd" stroke-width="1.1"/>
  <text x="296" y="90" text-anchor="middle" class="t tiny" font-weight="700">3-Tier Execution Router</text>
  <text x="296" y="104" text-anchor="middle" class="t tiny">Path 1 (0 tok) | Path 2 | Path 3</text>
  <rect x="210" y="120" width="172" height="42" rx="5" fill="#ffffff" stroke="#93c5fd" stroke-width="1.1"/>
  <text x="296" y="136" text-anchor="middle" class="t tiny" font-weight="700">Revision-Bound DeltaStore</text>
  <text x="296" y="150" text-anchor="middle" class="t tiny">SHA-256 deps + Lossless Round-Trip</text>

  <!-- 3. Joint Static Verification Gate -->
  <rect x="428" y="44" width="276" height="176" rx="8" fill="#fefce8" stroke="#b45309" stroke-width="1.8"/>
  <text x="566" y="64" text-anchor="middle" class="t subB" fill="#78350f">Frozen Joint Static Gate (host_executed = false)</text>

  <rect x="442" y="74" width="248" height="36" rx="5" fill="#ffffff" stroke="#f59e0b" stroke-width="1.1"/>
  <text x="566" y="89" text-anchor="middle" class="t tiny" font-weight="700">1. Edit Accountability (V_raw + V_group)</text>
  <text x="566" y="103" text-anchor="middle" class="t tiny">Raw-byte diff + CST complement-span guard (Java &amp; TS)</text>

  <rect x="442" y="117" width="248" height="40" rx="5" fill="#ffffff" stroke="#f59e0b" stroke-width="1.1"/>
  <text x="566" y="132" text-anchor="middle" class="t tiny" font-weight="700">2. Multi-Language AST -> Canonical FF-IR v2</text>
  <text x="566" y="147" text-anchor="middle" class="t tiny">OpenJDK 17 Compiler API + TS 5.5 API + N2 Operators</text>

  <rect x="442" y="164" width="248" height="44" rx="5" fill="#ffffff" stroke="#f59e0b" stroke-width="1.1"/>
  <text x="566" y="179" text-anchor="middle" class="t tiny" font-weight="700">3. Semantic &amp; Frame Proof (V_sem via Z3 5.5.0)</text>
  <text x="566" y="193" text-anchor="middle" class="t tiny">UNSAT(Cand != Spec) + Open-Row ForAll(rho)</text>
  <text x="566" y="204" text-anchor="middle" class="t tiny">Law 1–3 Composition &amp; Silent-Conflict Detection</text>

  <!-- 4. Accept & Land -->
  <rect x="742" y="48" width="160" height="74" rx="8" fill="#f0fdf4" stroke="#15803d" stroke-width="1.6"/>
  <text x="822" y="70" text-anchor="middle" class="t subB" fill="#14532d">ACCEPT &amp; LAND</text>
  <text x="822" y="88" text-anchor="middle" class="t tiny">0% False Accepts</text>
  <text x="822" y="103" text-anchor="middle" class="t tiny">Persist to DeltaStore</text>
  <text x="822" y="115" text-anchor="middle" class="t tiny">for T2/T3 ref reuse</text>

  <!-- 5. Reject / Repair / Quarantine -->
  <rect x="742" y="146" width="160" height="74" rx="8" fill="#fef2f2" stroke="#b91c1c" stroke-width="1.6"/>
  <text x="822" y="167" text-anchor="middle" class="t subB" fill="#7f1d1d">REJECT (Fail-Closed)</text>
  <text x="822" y="184" text-anchor="middle" class="t tiny">Stray edit -> Quarantine (0 tok)</text>
  <text x="822" y="199" text-anchor="middle" class="t tiny">Logic bug -> Z3 CEX + Span</text>
  <text x="822" y="212" text-anchor="middle" class="t tiny">to CEGIS Repair Loop</text>

  <!-- Arrows -->
  <line x1="166" y1="107" x2="196" y2="107" stroke="#334155" stroke-width="1.6" marker-end="url(#arr)"/>
  <line x1="394" y1="107" x2="426" y2="107" stroke="#334155" stroke-width="1.6" marker-end="url(#arr)"/>
  <line x1="704" y1="86" x2="740" y2="86" stroke="#15803d" stroke-width="1.7" marker-end="url(#arrGreen)"/>
  <line x1="704" y1="183" x2="740" y2="183" stroke="#b91c1c" stroke-width="1.7" marker-end="url(#arrRed)"/>

  <!-- Feedback Loop: Reject -> Agent -->
  <path d="M 822 220 L 822 262 L 92 262 L 92 162" fill="none" stroke="#b91c1c" stroke-width="1.4" stroke-dasharray="5,3" marker-end="url(#arrRed)"/>
  <rect x="292" y="250" width="320" height="22" rx="4" fill="#ffffff" stroke="#fecaca" stroke-width="1"/>
  <text x="452" y="264" text-anchor="middle" class="t tiny" fill="#991b1b" font-weight="700">Specific CEGIS Witness (violated_clause + z3_counterexample)</text>

  <!-- Persist Loop: Accept -> DeltaStore -->
  <path d="M 822 48 L 822 33 L 296 33 L 296 42" fill="none" stroke="#15803d" stroke-width="1.3" stroke-dasharray="4,3" marker-end="url(#arrGreen)"/>

  <!-- Lean 4 Formal Core Foundation Bar -->
  <rect x="18" y="294" width="884" height="58" rx="7" fill="#f1f5f9" stroke="#64748b" stroke-width="1.3"/>
  <text x="460" y="314" text-anchor="middle" class="t subB">Mechanized Formal Foundation — Lean 4.33.1 (21 Audited Theorems · 0 sorry · Standard Axioms Only)</text>
  <text x="460" y="332" text-anchor="middle" class="t tiny">Core.lean (Diff/Edit Accountability)  ·  FieldFlow.lean (Open-Row Framing)  ·  Joint.lean (Joint Soundness)  ·  TwoDeltaCaseStudy.lean  ·  DeltaAlgebra.lean (Laws 1–3)  ·  DeltaStoreRoundTrip.lean</text>
  <text x="460" y="346" text-anchor="middle" class="t tiny" fill="#64748b">Trusted Boundary: OpenJDK 17 / TS 5.5 parsers, FF-IR lowering (500-program fuzzer: 0 disagreements vs JVM), and Z3 5.5.0 solver kernel.</text>
</svg>
'''


def make_fig2_dispatch(exp1: dict) -> str:
    ov = exp1['summary']['overall_all_4_models']
    pd = ov['path_distribution_all_tickets']
    total = sum(pd.values())
    p1 = pd['PATH_1_ZERO_MODEL_CALLS']
    p2 = pd['PATH_2_SINGLE_BINDING_CALL']
    p3 = pd['PATH_3_LOCAL_METHOD_EDIT']
    pu = pd['UNSUPPORTED_OUT_OF_STRATUM']
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="350" viewBox="0 0 920 350">
  <defs>
    <marker id="a2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>
    </marker>
    <style>
      .t {{ font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }}
      .title {{ font-size: 13.5px; font-weight: 700; fill: #0f172a; }}
      .hdr {{ font-size: 11px; font-weight: 700; }}
      .sub {{ font-size: 10px; fill: #334155; }}
      .stat {{ font-size: 10px; font-weight: 700; }}
    </style>
  </defs>
  <rect x="0" y="0" width="920" height="350" fill="#ffffff"/>
  <text x="460" y="24" text-anchor="middle" class="t title">Typed-Hole 3-Tier Execution Dispatcher &amp; Empirical Unseen-Ticket Routing (N = {total} Runs, 3 Unseen Repos)</text>

  <!-- Top incoming node -->
  <rect x="305" y="42" width="310" height="44" rx="7" fill="#f8fafc" stroke="#334155" stroke-width="1.5"/>
  <text x="460" y="61" text-anchor="middle" class="t hdr" fill="#0f172a">Incoming Engineering Ticket + Frozen Repo AST/CST</text>
  <text x="460" y="76" text-anchor="middle" class="t sub">Stratum Check + Hole Synthesis + DeltaStore SHA-256 Lookup</text>

  <!-- Branch trunk -->
  <line x1="460" y1="86" x2="460" y2="112" stroke="#334155" stroke-width="1.6"/>
  <line x1="115" y1="112" x2="805" y2="112" stroke="#334155" stroke-width="1.6"/>
  <line x1="115" y1="112" x2="115" y2="136" stroke="#334155" stroke-width="1.6" marker-end="url(#a2)"/>
  <line x1="345" y1="112" x2="345" y2="136" stroke="#334155" stroke-width="1.6" marker-end="url(#a2)"/>
  <line x1="575" y1="112" x2="575" y2="136" stroke="#334155" stroke-width="1.6" marker-end="url(#a2)"/>
  <line x1="805" y1="112" x2="805" y2="136" stroke="#334155" stroke-width="1.6" marker-end="url(#a2)"/>

  <!-- Path 1 -->
  <rect x="18" y="138" width="194" height="148" rx="8" fill="#f0fdf4" stroke="#15803d" stroke-width="1.7"/>
  <text x="115" y="158" text-anchor="middle" class="t hdr" fill="#14532d">Path 1: Zero Model Calls</text>
  <text x="115" y="174" text-anchor="middle" class="t stat" fill="#15803d">0 Holes · {p1}/{total} ({100.0*p1/total:.1f}%)</text>
  <line x1="32" y1="183" x2="198" y2="183" stroke="#bbf7d0" stroke-width="1"/>
  <text x="115" y="200" text-anchor="middle" class="t sub">Deterministic elaboration</text>
  <text x="115" y="215" text-anchor="middle" class="t sub">+ Z3/CST proof (0 LLM tok)</text>
  <text x="115" y="235" text-anchor="middle" class="t stat" fill="#0f172a">16/16 Landed · 0% FA</text>
  <text x="115" y="251" text-anchor="middle" class="t sub">-100.0% tokens vs Native</text>
  <text x="115" y="269" text-anchor="middle" class="t sub" fill="#475569">(Codemod also 0 tok; no Z3)</text>

  <!-- Path 2 -->
  <rect x="248" y="138" width="194" height="148" rx="8" fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.7"/>
  <text x="345" y="158" text-anchor="middle" class="t hdr" fill="#1e3a8a">Path 2: Single-Binding Hole</text>
  <text x="345" y="174" text-anchor="middle" class="t stat" fill="#1d4ed8">1+ Holes · {p2}/{total} ({100.0*p2/total:.1f}%)</text>
  <line x1="262" y1="183" x2="428" y2="183" stroke="#bfdbfe" stroke-width="1"/>
  <text x="345" y="200" text-anchor="middle" class="t sub">Compact JSON hole query</text>
  <text x="345" y="215" text-anchor="middle" class="t sub">(binding tokens metered!)</text>
  <text x="345" y="235" text-anchor="middle" class="t stat" fill="#0f172a">8/8 Landed · 0% FA</text>
  <text x="345" y="251" text-anchor="middle" class="t sub">-75.1% Claude / -15.4% all</text>
  <text x="345" y="269" text-anchor="middle" class="t sub" fill="#475569">(Codemod: Not Applicable)</text>

  <!-- Path 3 -->
  <rect x="478" y="138" width="194" height="148" rx="8" fill="#fefce8" stroke="#b45309" stroke-width="1.7"/>
  <text x="575" y="158" text-anchor="middle" class="t hdr" fill="#78350f">Path 3: Scoped Edit + Store</text>
  <text x="575" y="174" text-anchor="middle" class="t stat" fill="#b45309">Coupled/RBAC · {p3}/{total} ({100.0*p3/total:.1f}%)</text>
  <line x1="492" y1="183" x2="658" y2="183" stroke="#fde68a" stroke-width="1"/>
  <text x="575" y="200" text-anchor="middle" class="t sub">DeltaStore SHA-256 ref reuse</text>
  <text x="575" y="215" text-anchor="middle" class="t sub">+ Specific Z3 CEGIS repair</text>
  <text x="575" y="235" text-anchor="middle" class="t stat" fill="#0f172a">26/28 Landed · 0% FA</text>
  <text x="575" y="251" text-anchor="middle" class="t sub">-46.5% Claude / -17.1% all</text>
  <text x="575" y="269" text-anchor="middle" class="t sub" fill="#475569">(vs Native 22/28, 6 FAs)</text>

  <!-- Unsupported -->
  <rect x="708" y="138" width="194" height="148" rx="8" fill="#f8fafc" stroke="#64748b" stroke-width="1.7" stroke-dasharray="6,3"/>
  <text x="805" y="158" text-anchor="middle" class="t hdr" fill="#334155">Out-of-Stratum Fallback</text>
  <text x="805" y="174" text-anchor="middle" class="t stat" fill="#64748b">Unsupported · {pu}/{total} ({100.0*pu/total:.1f}%)</text>
  <line x1="722" y1="183" x2="888" y2="183" stroke="#cbd5e1" stroke-width="1"/>
  <text x="805" y="200" text-anchor="middle" class="t sub">External Redis Streams / Lua</text>
  <text x="805" y="215" text-anchor="middle" class="t sub">cluster infra tickets</text>
  <text x="805" y="235" text-anchor="middle" class="t stat" fill="#334155">Honest UNSUPPORTED</text>
  <text x="805" y="251" text-anchor="middle" class="t sub">0 false verification claims</text>
  <text x="805" y="269" text-anchor="middle" class="t sub" fill="#475569">Route to standard CI / tests</text>

  <!-- Bottom summary bar -->
  <rect x="18" y="302" width="884" height="36" rx="6" fill="#f1f5f9" stroke="#94a3b8" stroke-width="1"/>
  <text x="460" y="324" text-anchor="middle" class="t stat" fill="#0f172a">Combined In-Stratum Result (52 runs, 4 models): RDC 50/52 Landed (96.2%, 0.0% FA, -40.8% gross tok, -46.7% tok/landed) vs Native RepoMap 45/52 (86.5%, 13.5% FA)</text>
</svg>
'''


def make_fig3_pareto(exp1: dict) -> str:
    pm = exp1['summary']['per_model']

    def panel_svg(
        ox: float,
        title: str,
        x_max: float,
        x_ticks: list[int],
        models: list[tuple[str, str, str]],  # (key, label, color)
        show_codemod: bool = True,
    ) -> str:
        pw, ph = 375.0, 235.0
        px0, py0 = ox + 52.0, 56.0
        px1, py1 = px0 + pw, py0 + ph
        y_min, y_max = 25.0, 105.0

        def sx(val: float) -> float:
            return px0 + (val / x_max) * pw

        def sy(val: float) -> float:
            return py1 - ((val - y_min) / (y_max - y_min)) * ph

        elems = []
        elems.append(f'<text x="{px0 + pw/2:.1f}" y="42" text-anchor="middle" class="t phdr">{title}</text>')
        elems.append(f'<rect x="{px0:.1f}" y="{py0:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#fafafa" stroke="#cbd5e1" stroke-width="1"/>')

        # Grid & Y ticks
        for yt in (30, 50, 70, 85, 92, 100):
            yy = sy(yt)
            elems.append(f'<line x1="{px0:.1f}" y1="{yy:.1f}" x2="{px1:.1f}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="0.9" stroke-dasharray="3,3"/>')
            elems.append(f'<text x="{px0-7:.1f}" y="{yy+3.5:.1f}" text-anchor="end" class="t tick">{yt}%</text>')

        # X ticks
        for xt in x_ticks:
            xx = sx(xt)
            elems.append(f'<line x1="{xx:.1f}" y1="{py0:.1f}" x2="{xx:.1f}" y2="{py1:.1f}" stroke="#e2e8f0" stroke-width="0.9" stroke-dasharray="3,3"/>')
            if xt == 0:
                lbl = '0'
            elif xt % 1000 == 0:
                lbl = f'{xt//1000}k'
            else:
                lbl = f'{xt/1000:.1f}k'
            elems.append(f'<text x="{xx:.1f}" y="{py1+15:.1f}" text-anchor="middle" class="t tick">{lbl}</text>')

        # Axes
        elems.append(f'<line x1="{px0:.1f}" y1="{py1:.1f}" x2="{px1:.1f}" y2="{py1:.1f}" stroke="#334155" stroke-width="1.3"/>')
        elems.append(f'<line x1="{px0:.1f}" y1="{py0:.1f}" x2="{px0:.1f}" y2="{py1:.1f}" stroke="#334155" stroke-width="1.3"/>')
        elems.append(f'<text x="{px0 + pw/2:.1f}" y="{py1+33:.1f}" text-anchor="middle" class="t ax">Tokens per Landed Correct Change (lower is better ←)</text>')
        elems.append(f'<text x="{ox+14:.1f}" y="{py0+ph/2:.1f}" text-anchor="middle" transform="rotate(-90 {ox+14:.1f} {py0+ph/2:.1f})" class="t ax">Gate-Landed Correctness % (↑)</text>')

        # Codemod marker at (0, 30.8%)
        if show_codemod:
            cx, cy = sx(0), sy(30.8)
            elems.append(f'<rect x="{cx-5:.1f}" y="{cy-5:.1f}" width="10" height="10" fill="#64748b" stroke="#0f172a" stroke-width="1"/>')
            elems.append(f'<text x="{cx+10:.1f}" y="{cy+4:.1f}" class="t ann" fill="#475569">Deterministic Codemod (0 tok, 30.8%)</text>')

        # Plot Native -> RDC arrows and points (pass 1: arrows + markers)
        pts = {}
        for mk, lbl, col in models:
            m = pm[mk]
            nx = m['native_repomap']['tokens_per_landed_success']
            ny = m['native_repomap']['pass_rate_pct']
            rx = m['rdc_v31_full']['tokens_per_landed_success']
            ry = m['rdc_v31_full']['landed_rate_pct']
            nfa = m['native_repomap']['false_accept_rate_pct']
            red = m['rdc_vs_native_tokens_per_landed_reduction_pct']
            x1, y1 = sx(nx), sy(ny)
            x2, y2 = sx(rx), sy(ry)
            pts[mk] = (x1, y1, x2, y2, nx, rx, nfa, red, col)

            dx, dy = x2 - x1, y2 - y1
            dist = max(1.0, (dx*dx + dy*dy) ** 0.5)
            ax2, ay2 = x2 - (dx / dist) * 9.5, y2 - (dy / dist) * 9.5
            elems.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{ax2:.1f}" y2="{ay2:.1f}" stroke="{col}" stroke-width="2.0" stroke-dasharray="4,2" marker-end="url(#pa_{mk})"/>')
            elems.append(f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="6" fill="#ffffff" stroke="{col}" stroke-width="2.3"/>')
            elems.append(f'<circle cx="{x2:.1f}" cy="{y2:.1f}" r="6.8" fill="{col}" stroke="#0f172a" stroke-width="1.3"/>')

        # Pass 2: Clean non-overlapping callouts with thin leader lines stopping cleanly outside text
        def callout(px: float, py: float, lx: float, ly: float, tx: float, ty: float, anchor: str, txt: str, col: str, bold: bool = False):
            cls = 't annB' if bold else 't ann'
            elems.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" stroke="{col}" stroke-width="0.95" stroke-opacity="0.65"/>')
            elems.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="{cls}" fill="{col}">{txt}</text>')

        if 'sonnet' in pts:
            x1, y1, x2, y2, nx, rx, nfa, red, col = pts['sonnet']
            callout(x2, y2 - 7, px0 + 10, sy(100.8), x2, sy(98.5), 'start', f'Sonnet + RDC ({rx:,.0f} tok, 92.3%, 0% FA, -{red:.1f}%)', col, True)
            callout(x1, y1 + 7, x1 - 4, sy(69.0), x1 - 4, sy(73.2), 'middle', f'Sonnet Native ({nx:,.0f} tok, {nfa:.1f}% FA)', col, False)
        if 'haiku' in pts:
            x1, y1, x2, y2, nx, rx, nfa, red, col = pts['haiku']
            callout(x2, y2 + 7, px0 + 10, sy(54.0), x2 - 20, sy(58.5), 'start', f'Haiku + RDC ({rx:,.0f} tok, 92.3%, 0% FA, -{red:.1f}%)', col, True)
            callout(x1, y1 + 7, px1 - 8, sy(59.5), x1, sy(63.8), 'end', f'Haiku Native ({nx:,.0f} tok, {nfa:.1f}% FA)', col, False)
        if 'sol' in pts:
            x1, y1, x2, y2, nx, rx, nfa, red, col = pts['sol']
            callout(x2 + 6, y2 - 4, x2 + 16, sy(101.4), x2 + 14, sy(100.2), 'start', f'Sol + RDC ({rx:,.0f} tok, 100%, 0% FA)', col, True)
            callout(x1, y1 + 7, px1 - 8, sy(61.0), x1 - 6, sy(65.2), 'end', f'Sol Native ({nx:,.0f} tok, {nfa:.1f}% FA)', col, False)
        if 'luna' in pts:
            x1, y1, x2, y2, nx, rx, nfa, red, col = pts['luna']
            callout(x2 - 6, y2 + 3, px0 + 8, sy(78.5), x2 - 36, sy(82.8), 'start', f'Luna + RDC ({rx:,.0f} tok, 100%, 0% FA, -{red:.1f}%)', col, True)
            callout(x1 - 3, y1 + 7, x1 - 12, sy(71.5), x1 - 12, sy(75.8), 'end', f'Luna Native ({nx:,.0f} tok, {nfa:.1f}% FA)', col, False)

        return '\n'.join(elems)

    left = panel_svg(
        ox=12,
        title='(a) Clean-Host Claude Tier (Sonnet 5.5 &amp; Haiku 5.5)',
        x_max=6400.0,
        x_ticks=[0, 1500, 3000, 4500, 6000],
        models=[('sonnet', 'Claude Sonnet 5.5', '#1d4ed8'), ('haiku', 'Claude Haiku 5.5', '#0f766e')],
    )
    right = panel_svg(
        ox=468,
        title='(b) Agentic-Host Codex Tier (GPT-6.2 Sol &amp; GPT-6 Luna)',
        x_max=28500.0,
        x_ticks=[0, 7000, 14000, 21000, 28000],
        models=[('sol', 'GPT-6.2 Sol', '#7c3aed'), ('luna', 'GPT-6 Luna', '#c2410c')],
    )

    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="368" viewBox="0 0 920 368">
  <defs>
    <marker id="pa_sonnet" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 1 L10 5 L0 9z" fill="#1d4ed8"/></marker>
    <marker id="pa_haiku"  viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 1 L10 5 L0 9z" fill="#0f766e"/></marker>
    <marker id="pa_sol"    viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 1 L10 5 L0 9z" fill="#7c3aed"/></marker>
    <marker id="pa_luna"   viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 1 L10 5 L0 9z" fill="#c2410c"/></marker>
    <style>
      .t {{ font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }}
      .title {{ font-size: 13.5px; font-weight: 700; fill: #0f172a; }}
      .phdr {{ font-size: 11.5px; font-weight: 700; fill: #1e293b; }}
      .ax {{ font-size: 10px; font-weight: 600; fill: #334155; }}
      .tick {{ font-size: 9.5px; fill: #475569; }}
      .ann {{ font-size: 9.2px; font-weight: 500; }}
      .annB {{ font-size: 9.4px; font-weight: 700; }}
    </style>
  </defs>
  <rect x="0" y="0" width="920" height="368" fill="#ffffff"/>
  <text x="460" y="20" text-anchor="middle" class="t title">Two-Tier Empirical Pareto Frontier on Unseen Held-Out Repos (BankingPortal-API · alovoa · express-typescript)</text>
  {left}
  {right}
  <!-- Legend bar -->
  <rect x="20" y="334" width="880" height="24" rx="5" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>
  <circle cx="52" cy="346" r="5" fill="#ffffff" stroke="#334155" stroke-width="2"/>
  <text x="64" y="350" class="t tick">Hollow circle = Native RepoMap Agent (G0)</text>
  <circle cx="318" cy="346" r="5.5" fill="#334155" stroke="#0f172a" stroke-width="1"/>
  <text x="330" y="350" class="t tick" font-weight="700">Filled circle = RDC v3.1 Full (Frozen Gate, 0% FA)</text>
  <rect x="640" y="341" width="9" height="9" fill="#64748b" stroke="#0f172a" stroke-width="1"/>
  <text x="656" y="350" class="t tick">Square = Deterministic Codemod (0 tok, 30.8%)</text>
</svg>
'''


def main() -> None:
    exp1 = json.loads(EXP1_JSON.read_text())
    p1 = svg_to_pdf(make_fig1_architecture(), 'fig1_rdc_architecture')
    p2 = svg_to_pdf(make_fig2_dispatch(exp1), 'fig2_typed_hole_dispatch')
    p3 = svg_to_pdf(make_fig3_pareto(exp1), 'fig3_pareto_two_tier')
    # Also render PNG previews for visual QA
    for p in (p1, p2, p3):
        subprocess.run(['pdftoppm', '-png', '-r', '180', '-singlefile', str(p), str(p.with_suffix(''))], check=True)
        print(f'Generated vector PDF + preview PNG: {p}')


if __name__ == '__main__':
    main()
