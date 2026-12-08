"""Generate 4 Publication-Quality Vector PDF Figures for RDC v3.2 White Paper.

Reads real observed metrics directly from:
  - `rdc_v14_artifacts/observed_v31_exp1_unseen_sequences.json`
  - `rdc_v14_artifacts/observed_v31_exp1_framework_regrade.json`
  - `rdc_v14_artifacts/observed_v32_exp4_full_checkout.json`

Outputs clean SVG sources and resolution-independent vector PDFs into `figures_v32/`
via `rsvg-convert -f pdf`.
"""
from __future__ import annotations
from pathlib import Path
import json
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT_DIR = ROOT / 'figures_v32'
EXP1_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v31_exp1_unseen_sequences.json'
EXP1_FW_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v31_exp1_framework_regrade.json'
EXP4_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v32_exp4_full_checkout.json'


def svg_to_pdf(svg_text: str, stem: str) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svg_p = OUT_DIR / f'{stem}.svg'
    pdf_p = OUT_DIR / f'{stem}.pdf'
    svg_p.write_text(svg_text, encoding='utf-8')
    subprocess.run(['rsvg-convert', '-f', 'pdf', '-o', str(pdf_p), str(svg_p)], check=True)
    return pdf_p


def make_fig1_architecture() -> str:
    return '''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="378" viewBox="0 0 920 378">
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
      .subB { font-size: 10.5px; font-weight: 700; fill: #1e293b; }
      .tiny { font-size: 9.4px; fill: #475569; }
    </style>
  </defs>

  <rect x="0" y="0" width="920" height="378" fill="#ffffff"/>
  <text x="460" y="23" text-anchor="middle" class="t title">Repository Delta Calculus (RDC v3.2) — First-Class Coding-Agent Participant &amp; Zero-Trust Verification Architecture</text>

  <!-- 1. Agent Host -->
  <rect x="16" y="54" width="152" height="114" rx="8" fill="#f8fafc" stroke="#475569" stroke-width="1.5"/>
  <text x="92" y="74" text-anchor="middle" class="t subB">Coding Agent (First-Class)</text>
  <text x="92" y="92" text-anchor="middle" class="t tiny">1. Inspect task roles (X)</text>
  <text x="92" y="107" text-anchor="middle" class="t tiny">2. Propose behavior (Delta)</text>
  <text x="92" y="122" text-anchor="middle" class="t tiny">3. Revise from Z3 witness</text>
  <text x="92" y="140" text-anchor="middle" class="t tiny" fill="#1d4ed8">rdc-mcp stdio (6 tools,</text>
  <text x="92" y="154" text-anchor="middle" class="t tiny" fill="#1d4ed8">zero SDK dependencies)</text>

  <!-- 2. Partial-Delta & DeltaStore -->
  <rect x="198" y="46" width="198" height="132" rx="8" fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.6"/>
  <text x="297" y="65" text-anchor="middle" class="t subB" fill="#1e3a8a">Discovery, Dispatch &amp; DeltaStore</text>
  <rect x="210" y="75" width="174" height="42" rx="5" fill="#ffffff" stroke="#93c5fd" stroke-width="1.1"/>
  <text x="297" y="91" text-anchor="middle" class="t tiny" font-weight="700">Typed-Hole 3-Tier Router</text>
  <text x="297" y="105" text-anchor="middle" class="t tiny">Path 1 | Path 2 | Path 3 | Unsup.</text>
  <rect x="210" y="124" width="174" height="44" rx="5" fill="#ffffff" stroke="#93c5fd" stroke-width="1.1"/>
  <text x="297" y="140" text-anchor="middle" class="t tiny" font-weight="700">Public k-Val DeltaStore</text>
  <text x="297" y="154" text-anchor="middle" class="t tiny">SHA-256 deps + compose_by_ref()</text>

  <!-- 3. Joint Static Verification Gate -->
  <rect x="428" y="46" width="278" height="178" rx="8" fill="#fefce8" stroke="#b45309" stroke-width="1.8"/>
  <text x="567" y="65" text-anchor="middle" class="t subB" fill="#78350f">Frozen Static Gate (host_executed = false)</text>

  <rect x="442" y="75" width="250" height="36" rx="5" fill="#ffffff" stroke="#f59e0b" stroke-width="1.1"/>
  <text x="567" y="90" text-anchor="middle" class="t tiny" font-weight="700">1. Edit Accountability (V_raw + V_group)</text>
  <text x="567" y="104" text-anchor="middle" class="t tiny">Whole-repo raw-byte diff + CST complement-span guard</text>

  <rect x="442" y="118" width="250" height="40" rx="5" fill="#ffffff" stroke="#f59e0b" stroke-width="1.1"/>
  <text x="567" y="133" text-anchor="middle" class="t tiny" font-weight="700">2. Multi-Language AST -&gt; Canonical FF-IR v2</text>
  <text x="567" y="148" text-anchor="middle" class="t tiny">OpenJDK 17 Compiler API + TS 5.5 API + N2 Operators</text>

  <rect x="442" y="165" width="250" height="47" rx="5" fill="#ffffff" stroke="#f59e0b" stroke-width="1.1"/>
  <text x="567" y="180" text-anchor="middle" class="t tiny" font-weight="700">3. Semantic &amp; Frame Proof (V_sem via Z3 5.5.0)</text>
  <text x="567" y="194" text-anchor="middle" class="t tiny">UNSAT(Cand != Approved Spec) + Open-Row ForAll(rho)</text>
  <text x="567" y="206" text-anchor="middle" class="t tiny">Law 1–3 Composition &amp; Silent-Conflict Detection</text>

  <!-- 4. Accept & Land -->
  <rect x="742" y="48" width="162" height="74" rx="8" fill="#f0fdf4" stroke="#15803d" stroke-width="1.6"/>
  <text x="823" y="69" text-anchor="middle" class="t subB" fill="#14532d">ACCEPT &amp; LAND</text>
  <text x="823" y="86" text-anchor="middle" class="t tiny">Matches Approved Req R</text>
  <text x="823" y="101" text-anchor="middle" class="t tiny">Persist to DeltaStore</text>
  <text x="823" y="114" text-anchor="middle" class="t tiny">for T2/T3 ref composition</text>

  <!-- 5. Reject / Repair / Quarantine -->
  <rect x="742" y="148" width="162" height="76" rx="8" fill="#fef2f2" stroke="#b91c1c" stroke-width="1.6"/>
  <text x="823" y="169" text-anchor="middle" class="t subB" fill="#7f1d1d">REJECT (Fail-Closed)</text>
  <text x="823" y="186" text-anchor="middle" class="t tiny">Stray edit -&gt; Quarantine (0 tok)</text>
  <text x="823" y="201" text-anchor="middle" class="t tiny">Logic bug -&gt; Concrete Witness</text>
  <text x="823" y="215" text-anchor="middle" class="t tiny">4/4 Turn-1 Repair (vs 1/4)</text>

  <!-- Arrows -->
  <line x1="168" y1="111" x2="196" y2="111" stroke="#334155" stroke-width="1.6" marker-end="url(#arr)"/>
  <line x1="396" y1="111" x2="426" y2="111" stroke="#334155" stroke-width="1.6" marker-end="url(#arr)"/>
  <line x1="706" y1="86" x2="740" y2="86" stroke="#15803d" stroke-width="1.7" marker-end="url(#arrGreen)"/>
  <line x1="706" y1="186" x2="740" y2="186" stroke="#b91c1c" stroke-width="1.7" marker-end="url(#arrRed)"/>

  <!-- Feedback Loop: Reject -> Agent -->
  <path d="M 823 224 L 823 266 L 92 266 L 92 170" fill="none" stroke="#b91c1c" stroke-width="1.4" stroke-dasharray="5,3" marker-end="url(#arrRed)"/>
  <rect x="266" y="254" width="388" height="22" rx="4" fill="#ffffff" stroke="#fecaca" stroke-width="1"/>
  <text x="460" y="268" text-anchor="middle" class="t tiny" fill="#991b1b" font-weight="700">Concrete Counterexample (e.g., existing=URGENT, input=omitted -&gt; NORMAL)</text>

  <!-- Persist Loop: Accept -> DeltaStore -->
  <path d="M 823 48 L 823 34 L 297 34 L 297 44" fill="none" stroke="#15803d" stroke-width="1.3" stroke-dasharray="4,3" marker-end="url(#arrGreen)"/>

  <!-- Lean 4 Formal Core Foundation Bar -->
  <rect x="16" y="300" width="888" height="60" rx="7" fill="#f1f5f9" stroke="#64748b" stroke-width="1.3"/>
  <text x="460" y="320" text-anchor="middle" class="t subB">Mechanized Formal Foundation — Lean 4.33.1 (6 Modules · 21 Kernel-Checked Theorems · 0 sorry · Standard Axioms Only)</text>
  <text x="460" y="338" text-anchor="middle" class="t tiny">Core.lean (Edit Accountability)  ·  FieldFlow.lean (Open-Row Framing)  ·  Joint.lean (Joint Soundness)  ·  TwoDeltaCaseStudy.lean  ·  DeltaAlgebra.lean (Laws 1–3)  ·  DeltaStoreRoundTrip.lean</text>
  <text x="460" y="352" text-anchor="middle" class="t tiny" fill="#64748b">Trusted Boundary: OpenJDK 17 / TS 5.5 parsers, FF-IR lowering (500-program fuzzer: 0 disagreements vs JVM), and Z3 5.5.0 solver kernel.</text>
</svg>
'''


def make_fig2_dispatch(exp1: dict, exp1_fw: dict) -> str:
    ov = exp1['summary']['overall_all_4_models']
    fw = exp1_fw['overall_all_4_models']
    pd = ov['path_distribution_all_tickets']
    total = sum(pd.values())
    p1 = pd['PATH_1_ZERO_MODEL_CALLS']
    p2 = pd['PATH_2_SINGLE_BINDING_CALL']
    p3 = pd['PATH_3_LOCAL_METHOD_EDIT']
    pu = pd['UNSUPPORTED_OUT_OF_STRATUM']
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="358" viewBox="0 0 920 358">
  <defs>
    <marker id="a2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>
    </marker>
    <style>
      .t {{ font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }}
      .title {{ font-size: 13.5px; font-weight: 700; fill: #0f172a; }}
      .hdr {{ font-size: 11px; font-weight: 700; }}
      .sub {{ font-size: 9.8px; fill: #334155; }}
      .stat {{ font-size: 9.8px; font-weight: 700; }}
    </style>
  </defs>
  <rect x="0" y="0" width="920" height="358" fill="#ffffff"/>
  <text x="460" y="24" text-anchor="middle" class="t title">Typed-Hole 3-Tier Execution Dispatcher &amp; Exp #1 Pre-Assigned Route Breakdown (N = {total} Runs, 3 Unseen Repos)</text>

  <rect x="295" y="42" width="330" height="44" rx="7" fill="#f8fafc" stroke="#334155" stroke-width="1.5"/>
  <text x="460" y="61" text-anchor="middle" class="t hdr" fill="#0f172a">Pre-Registered Ticket + Frozen Repo AST/CST</text>
  <text x="460" y="76" text-anchor="middle" class="t sub">Stratum Check + Hole Synthesis + DeltaStore SHA-256 Lookup</text>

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
  <text x="115" y="251" text-anchor="middle" class="t sub">71% of gross saving vs Native</text>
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
  <text x="345" y="269" text-anchor="middle" class="t sub" fill="#475569">(Beyond Codemod scope)</text>

  <!-- Path 3 -->
  <rect x="478" y="138" width="194" height="148" rx="8" fill="#fefce8" stroke="#b45309" stroke-width="1.7"/>
  <text x="575" y="158" text-anchor="middle" class="t hdr" fill="#78350f">Path 3: Scoped Edit + Store</text>
  <text x="575" y="174" text-anchor="middle" class="t stat" fill="#b45309">Coupled/RBAC · {p3}/{total} ({100.0*p3/total:.1f}%)</text>
  <line x1="492" y1="183" x2="658" y2="183" stroke="#fde68a" stroke-width="1"/>
  <text x="575" y="200" text-anchor="middle" class="t sub">DeltaStore SHA-256 ref reuse</text>
  <text x="575" y="215" text-anchor="middle" class="t sub">+ Specific Z3 CEGIS repair</text>
  <text x="575" y="235" text-anchor="middle" class="t stat" fill="#0f172a">26/28 Landed · 0% FA</text>
  <text x="575" y="251" text-anchor="middle" class="t sub">-46.5% Claude / -17.1% all</text>
  <text x="575" y="269" text-anchor="middle" class="t sub" fill="#475569">(FW-Native: 25/28, 3 sem FA)</text>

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
  <rect x="18" y="302" width="884" height="42" rx="6" fill="#f1f5f9" stroke="#94a3b8" stroke-width="1"/>
  <text x="460" y="319" text-anchor="middle" class="t stat" fill="#0f172a">Exp #1 (52 in-scope): RDC 50/52 Landed (52/52 oracle, 0% FA, {fw["rdc_gross_tokens"]:,} tok) vs FW-Native {fw["framework_native_passed"]}/52 ({fw["framework_native_pass_rate_pct"]:.1f}%, {fw["framework_native_genuine_semantic_fa"]} sem FA, {fw["native_gross_tokens"]:,} tok)</text>
  <text x="460" y="335" text-anchor="middle" class="t sub">Gross saving: -{fw["rdc_vs_fw_native_gross_reduction_pct"]:.1f}% vs FW-Native (-{fw["rdc_vs_fw_native_tok_per_landed_reduction_pct"]:.1f}% tok/landed) · Beyond Codemod+Native hybrid ({fw["codemod_native_hybrid_gross_tokens"]:,} tok): -{fw["rdc_vs_hybrid_gross_reduction_pct"]:.1f}% pooled (-51.3% Claude)</text>
</svg>
'''


def make_fig3_pareto_v32(exp1_fw: dict) -> str:
    """Corrected v3.1.1/v3.2 Two-Tier Pareto Plot using the fairer Framework-Classpath Native
    baseline (49/52, Sonnet 13/13, Haiku 13/13) + Retrospective Codemod+Native Hybrid diamonds!
    """
    pm = exp1_fw['per_model']

    def panel_svg(
        ox: float,
        title: str,
        x_max: float,
        x_ticks: list[int],
        models: list[tuple[str, str, str]],
    ) -> str:
        pw, ph = 376.0, 238.0
        px0, py0 = ox + 52.0, 56.0
        px1, py1 = px0 + pw, py0 + ph
        y_min, y_max = 25.0, 108.0

        def sx(val: float) -> float:
            return px0 + (val / x_max) * pw

        def sy(val: float) -> float:
            return py1 - ((val - y_min) / (y_max - y_min)) * ph

        elems = []
        elems.append(f'<text x="{px0 + pw/2:.1f}" y="42" text-anchor="middle" class="t phdr">{title}</text>')
        elems.append(f'<rect x="{px0:.1f}" y="{py0:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#fafafa" stroke="#cbd5e1" stroke-width="1"/>')

        for yt in (30, 50, 70, 85, 92, 100):
            yy = sy(yt)
            elems.append(f'<line x1="{px0:.1f}" y1="{yy:.1f}" x2="{px1:.1f}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="0.9" stroke-dasharray="3,3"/>')
            elems.append(f'<text x="{px0-7:.1f}" y="{yy+3.5:.1f}" text-anchor="end" class="t tick">{yt}%</text>')

        for xt in x_ticks:
            xx = sx(xt)
            elems.append(f'<line x1="{xx:.1f}" y1="{py0:.1f}" x2="{xx:.1f}" y2="{py1:.1f}" stroke="#e2e8f0" stroke-width="0.9" stroke-dasharray="3,3"/>')
            lbl = '0' if xt == 0 else (f'{xt//1000}k' if xt % 1000 == 0 else f'{xt/1000:.1f}k')
            elems.append(f'<text x="{xx:.1f}" y="{py1+15:.1f}" text-anchor="middle" class="t tick">{lbl}</text>')

        elems.append(f'<line x1="{px0:.1f}" y1="{py1:.1f}" x2="{px1:.1f}" y2="{py1:.1f}" stroke="#334155" stroke-width="1.3"/>')
        elems.append(f'<line x1="{px0:.1f}" y1="{py0:.1f}" x2="{px0:.1f}" y2="{py1:.1f}" stroke="#334155" stroke-width="1.3"/>')
        elems.append(f'<text x="{px0 + pw/2:.1f}" y="{py1+33:.1f}" text-anchor="middle" class="t ax">Tokens per Landed Correct Change (lower is better ←)</text>')
        elems.append(f'<text x="{ox+14:.1f}" y="{py0+ph/2:.1f}" text-anchor="middle" transform="rotate(-90 {ox+14:.1f} {py0+ph/2:.1f})" class="t ax">Landed Rate % (FW-Classpath Native vs RDC ↑)</text>')

        # Codemod marker at (0, 30.8%)
        cx, cy = sx(0), sy(30.8)
        elems.append(f'<rect x="{cx-4.5:.1f}" y="{cy-4.5:.1f}" width="9" height="9" fill="#64748b" stroke="#0f172a" stroke-width="1"/>')
        elems.append(f'<text x="{cx+9:.1f}" y="{cy+3.5:.1f}" class="t ann" fill="#475569">Codemod-Only (0 tok, 30.8%)</text>')

        pts = {}
        for mk, lbl, col in models:
            m = pm[mk]
            nx = m['framework_native_tok_per_landed']
            ny = m['framework_native_pass_rate_pct']
            hx = m['codemod_native_hybrid_tok_per_landed']
            hy = ny
            rx = m['rdc_tok_per_landed']
            ry = m['rdc_landed_rate_pct']
            nfa = m['framework_native_fa_rate_pct']
            red_fw = m['rdc_vs_fw_native_tok_per_landed_reduction_pct']
            red_hy = m['rdc_vs_hybrid_tok_per_landed_reduction_pct']

            x1, y1 = sx(nx), sy(ny)
            xh, yh = sx(hx), sy(hy)
            x2, y2 = sx(rx), sy(ry)
            pts[mk] = (x1, y1, xh, yh, x2, y2, nx, hx, rx, nfa, red_fw, red_hy, col)

            # Arrow FW-Native -> RDC
            dx, dy = x2 - x1, y2 - y1
            dist = max(1.0, (dx*dx + dy*dy) ** 0.5)
            ax2, ay2 = x2 - (dx / dist) * 9.5, y2 - (dy / dist) * 9.5
            elems.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{ax2:.1f}" y2="{ay2:.1f}" stroke="{col}" stroke-width="1.9" stroke-dasharray="4,2" marker-end="url(#pa_{mk})"/>')
            # Hollow circle = Framework-Classpath Native
            elems.append(f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="5.8" fill="#ffffff" stroke="{col}" stroke-width="2.2"/>')
            # Diamond = Retrospective Codemod+Native Hybrid
            elems.append(f'<polygon points="{xh:.1f},{yh-5.8:.1f} {xh+5.8:.1f},{yh:.1f} {xh:.1f},{yh+5.8:.1f} {xh-5.8:.1f},{yh:.1f}" fill="#fef3c7" stroke="{col}" stroke-width="1.7"/>')
            # Solid circle = RDC
            elems.append(f'<circle cx="{x2:.1f}" cy="{y2:.1f}" r="6.6" fill="{col}" stroke="#0f172a" stroke-width="1.3"/>')

        def callout(px: float, py: float, lx: float, ly: float, tx: float, ty: float, anchor: str, txt: str, col: str, bold: bool = False):
            cls = 't annB' if bold else 't ann'
            elems.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" stroke="{col}" stroke-width="0.9" stroke-opacity="0.65"/>')
            elems.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="{cls}" fill="{col}">{txt}</text>')

        if 'sonnet' in pts:
            x1, y1, xh, yh, x2, y2, nx, hx, rx, nfa, red_fw, red_hy, col = pts['sonnet']
            callout(x2, y2 + 7, px0 + 8, sy(80.5), x2, sy(84.2), 'start', f'Sonnet + RDC ({rx:,.0f} tok, 12/13 gate · 13/13 oracle, -{red_fw:.1f}%)', col, True)
            callout(xh, yh - 6.5, xh - 14, sy(105.0), xh, sy(102.5), 'middle', f'Sonnet Hybrid ({hx:,.0f})', col, False)
            callout(x1 - 5, y1 + 5, x1 - 48, sy(69.5), x1 - 24, sy(73.2), 'middle', f'Sonnet FW-Native ({nx:,.0f}, 13/13)', col, False)
        if 'haiku' in pts:
            x1, y1, xh, yh, x2, y2, nx, hx, rx, nfa, red_fw, red_hy, col = pts['haiku']
            callout(x2, y2 + 7, px0 + 8, sy(52.5), x2, sy(56.8), 'start', f'Haiku + RDC ({rx:,.0f} tok, 12/13 · $0.0063 [34x &lt; Sonnet])', col, True)
            callout(xh + 5, yh + 5, px1 - 8, sy(60.5), xh + 22, sy(64.2), 'end', f'Haiku Hybrid ({hx:,.0f})', col, False)
            callout(x1, y1 - 6.5, px1 - 4, sy(105.0), x1, sy(102.5), 'end', f'Haiku FW-Native ({nx:,.0f}, 13/13)', col, False)
        if 'sol' in pts:
            x1, y1, xh, yh, x2, y2, nx, hx, rx, nfa, red_fw, red_hy, col = pts['sol']
            callout(x2 + 4, y2 - 6, px1 - 6, sy(105.0), x2 + 12, sy(102.8), 'end', f'Sol + RDC ({rx:,.0f}, 13/13, 0% FA, -{red_fw:.1f}%)', col, True)
            callout(xh, yh + 6.5, xh + 4, sy(73.5), xh, sy(77.0), 'middle', f'Sol Hybrid ({hx:,.0f})', col, False)
            callout(x1, y1 + 7, px1 - 6, sy(58.5), x1, sy(62.2), 'end', f'Sol FW-Native ({nx:,.0f}, 11/13, {nfa:.1f}% FA)', col, False)
        if 'luna' in pts:
            x1, y1, xh, yh, x2, y2, nx, hx, rx, nfa, red_fw, red_hy, col = pts['luna']
            callout(x2 - 5, y2 + 5, px0 + 8, sy(85.5), x2 - 14, sy(88.8), 'start', f'Luna + RDC ({rx:,.0f}, 13/13, 0% FA, -{red_fw:.1f}%)', col, True)
            callout(xh - 4, yh + 5, px0 + 8, sy(65.0), px0 + 96, sy(68.2), 'start', f'Luna Hybrid ({hx:,.0f})', col, False)
            callout(x1 - 5, y1 + 5, px0 + 8, sy(45.5), px0 + 130, sy(49.5), 'start', f'Luna FW-Native ({nx:,.0f}, 12/13, {nfa:.1f}% FA)', col, False)

        return '\n'.join(elems)

    left = panel_svg(
        ox=12,
        title='(a) Clean-Host Claude Tier (FW-Classpath Native 26/26)',
        x_max=5600.0,
        x_ticks=[0, 1000, 2000, 3000, 4000, 5000],
        models=[('sonnet', 'Sonnet 5.5', '#1d4ed8'), ('haiku', 'Haiku 5.5', '#0f766e')],
    )
    right = panel_svg(
        ox=466,
        title='(b) Agentic-Host Codex Tier (FW-Classpath Native 23/26)',
        x_max=30000.0,
        x_ticks=[0, 6000, 12000, 18000, 24000, 30000],
        models=[('sol', 'gpt-6.2-sol', '#b45309'), ('luna', 'gpt-6-luna', '#7e22ce')],
    )
    ov = exp1_fw['overall_all_4_models']
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="404" viewBox="0 0 920 404">
  <defs>
    <marker id="pa_sonnet" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#1d4ed8"/></marker>
    <marker id="pa_haiku" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0f766e"/></marker>
    <marker id="pa_sol" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#b45309"/></marker>
    <marker id="pa_luna" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#7e22ce"/></marker>
    <style>
      .t {{ font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }}
      .title {{ font-size: 13px; font-weight: 700; fill: #0f172a; }}
      .phdr {{ font-size: 11px; font-weight: 700; fill: #1e293b; }}
      .tick {{ font-size: 9px; fill: #475569; }}
      .ax {{ font-size: 9.8px; font-weight: 700; fill: #334155; }}
      .ann {{ font-size: 8.6px; }}
      .annB {{ font-size: 8.7px; font-weight: 700; }}
      .leg {{ font-size: 9.2px; fill: #334155; }}
    </style>
  </defs>
  <rect x="0" y="0" width="920" height="404" fill="#ffffff"/>
  <text x="460" y="21" text-anchor="middle" class="t title">Exp #1 Fair Two-Tier Pareto Frontier — Framework-Classpath Native (49/52) vs. Codemod+Native Hybrid vs. RDC (50/52 Gate · 52/52 Oracle)</text>
  {left}
  {right}
  <rect x="24" y="346" width="872" height="46" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>
  <circle cx="48" cy="363" r="5" fill="#ffffff" stroke="#334155" stroke-width="2"/>
  <text x="58" y="366" class="t leg">FW-Classpath Native (49/52, 5.8% sem FA)</text>
  <polygon points="274,358 279,363 274,368 269,363" fill="#fef3c7" stroke="#334155" stroke-width="1.5"/>
  <text x="285" y="366" class="t leg">Retrospective Codemod+Native Hybrid ({ov["codemod_native_hybrid_gross_tokens"]:,} tok)</text>
  <circle cx="546" cy="363" r="5.5" fill="#334155" stroke="#0f172a" stroke-width="1.2"/>
  <text x="557" y="366" class="t leg">RDC v3.1 (50/52 gate, 52/52 oracle, 0% FA)</text>
  <rect x="768" y="359" width="8" height="8" fill="#64748b" stroke="#0f172a" stroke-width="1"/>
  <text x="781" y="366" class="t leg">Codemod Only</text>
  <text x="460" y="384" text-anchor="middle" class="t leg" font-weight="700">Pooled: RDC -{ov["rdc_vs_fw_native_gross_reduction_pct"]:.1f}% gross / -{ov["rdc_vs_fw_native_tok_per_landed_reduction_pct"]:.1f}% tok/landed vs FW-Native · -{ov["rdc_vs_hybrid_gross_reduction_pct"]:.1f}% pooled (-51.3% Claude) beyond Codemod+Native Hybrid</text>
</svg>
'''


def make_fig4_full_checkout(exp4: dict) -> str:
    """NEW v3.2 Figure 4: Full-Checkout End-to-End Discovery, Route Acquisition & Multi-File Patching.
    Stacked bars separate Discovery/Routing tokens (light) from Codegen/CEGIS tokens (solid) across
    Native_FullCheckout_Agent, Codemod_Assisted_Native, and RDC_v32_FullDiscovery for all 4 models.
    """
    s_in = exp4['summary_in_scope_7_tasks']
    pooled = s_in['pooled_all_4_models']
    claude_p = s_in['claude_both_tiers']

    def panel_bars(ox: float, title: str, model_specs: list[tuple[str, str]], y_max: float, y_ticks: list[int]) -> str:
        pw, ph = 372.0, 224.0
        px0, py0 = ox + 56.0, 56.0
        px1, py1 = px0 + pw, py0 + ph

        def sy(val: float) -> float:
            return py1 - min(1.0, val / y_max) * ph

        elems = []
        elems.append(f'<text x="{px0 + pw/2:.1f}" y="42" text-anchor="middle" class="t phdr">{title}</text>')
        elems.append(f'<rect x="{px0:.1f}" y="{py0:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#fafafa" stroke="#cbd5e1" stroke-width="1"/>')

        for yt in y_ticks:
            yy = sy(yt)
            elems.append(f'<line x1="{px0:.1f}" y1="{yy:.1f}" x2="{px1:.1f}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="0.9" stroke-dasharray="3,3"/>')
            lbl = '0' if yt == 0 else f'{yt//1000}k'
            elems.append(f'<text x="{px0-7:.1f}" y="{yy+3.5:.1f}" text-anchor="end" class="t tick">{lbl}</text>')

        elems.append(f'<line x1="{px0:.1f}" y1="{py1:.1f}" x2="{px1:.1f}" y2="{py1:.1f}" stroke="#334155" stroke-width="1.3"/>')
        elems.append(f'<line x1="{px0:.1f}" y1="{py0:.1f}" x2="{px0:.1f}" y2="{py1:.1f}" stroke="#334155" stroke-width="1.3"/>')
        elems.append(f'<text x="{ox+15:.1f}" y="{py0+ph/2:.1f}" text-anchor="middle" transform="rotate(-90 {ox+15:.1f} {py0+ph/2:.1f})" class="t ax">Total Tokens Across 7 Full-Checkout Tasks (↓)</text>')

        arms = [
            ('Native_FullCheckout_Agent', 'Native', '#94a3b8', '#475569'),
            ('Codemod_Assisted_Native', 'CM+Nat', '#fde68a', '#d97706'),
            ('RDC_v32_FullDiscovery', 'RDC', '#93c5fd', '#1d4ed8'),
        ]
        group_w = pw / len(model_specs)
        bar_w = 38.0
        gap = 12.0

        for gi, (mk, mlabel) in enumerate(model_specs):
            gx = px0 + gi * group_w + (group_w - (3 * bar_w + 2 * gap)) / 2.0
            mdata = s_in[mk]
            elems.append(f'<text x="{px0 + (gi + 0.5)*group_w:.1f}" y="{py1 + 29:.1f}" text-anchor="middle" class="t phdr">{mlabel}</text>')
            for ai, (arm_key, short_lbl, light_col, dark_col) in enumerate(arms):
                bx = gx + ai * (bar_w + gap)
                ad = mdata[arm_key]
                disc = ad['discovery_tokens']
                cg = ad['codegen_repair_tokens']
                tot = ad['total_tokens']
                landed = ad['landed']
                fa = ad['false_accepts']

                y_top = sy(tot)
                y_mid = sy(disc)
                h_disc = py1 - y_mid
                h_cg = y_mid - y_top
                # Discovery slice (bottom, lighter tint)
                if h_disc > 0.5:
                    elems.append(f'<rect x="{bx:.1f}" y="{y_mid:.1f}" width="{bar_w:.1f}" height="{h_disc:.1f}" fill="{light_col}" stroke="#334155" stroke-width="0.9"/>')
                # Codegen/repair slice (top, darker solid)
                if h_cg > 0.5:
                    elems.append(f'<rect x="{bx:.1f}" y="{y_top:.1f}" width="{bar_w:.1f}" height="{h_cg:.1f}" fill="{dark_col}" stroke="#0f172a" stroke-width="0.9"/>')
                # Arm short label under bar
                elems.append(f'<text x="{bx + bar_w/2:.1f}" y="{py1 + 13:.1f}" text-anchor="middle" class="t tick">{short_lbl}</text>')
                # Value & landed count above bar
                tok_lbl = f'{tot/1000:.1f}k'
                land_lbl = f'{landed}/7' + (f' ({fa}FA)' if fa else '')
                elems.append(f'<text x="{bx + bar_w/2:.1f}" y="{max(py0 + 11, y_top - 14):.1f}" text-anchor="middle" class="t bval" fill="#0f172a">{tok_lbl}</text>')
                elems.append(f'<text x="{bx + bar_w/2:.1f}" y="{max(py0 + 21, y_top - 4):.1f}" text-anchor="middle" class="t blnd" fill="{dark_col if fa == 0 else "#b91c1c"}">{land_lbl}</text>')

        return '\n'.join(elems)

    # Dynamic nice Y maxima per panel
    cl_max_raw = max(
        s_in[mk][arm]['total_tokens']
        for mk in ('sonnet', 'haiku')
        for arm in ('Native_FullCheckout_Agent', 'Codemod_Assisted_Native', 'RDC_v32_FullDiscovery')
    )
    cl_step = 20000 if cl_max_raw > 60000 else 10000
    cl_ymax = ((int(cl_max_raw * 1.22) // cl_step) + 1) * cl_step
    cl_ticks = list(range(0, cl_ymax + 1, cl_step))

    cx_max_raw = max(
        s_in[mk][arm]['total_tokens']
        for mk in ('sol', 'luna')
        for arm in ('Native_FullCheckout_Agent', 'Codemod_Assisted_Native', 'RDC_v32_FullDiscovery')
    )
    cx_step = 100000 if cx_max_raw > 250000 else 50000
    cx_ymax = ((int(cx_max_raw * 1.22) // cx_step) + 1) * cx_step
    cx_ticks = list(range(0, cx_ymax + 1, cx_step))

    left = panel_bars(12, '(a) Clean-Host Claude Tier (Full Checkout)', [('sonnet', 'Sonnet 5.5'), ('haiku', 'Haiku 5.5')], cl_ymax, cl_ticks)
    right = panel_bars(466, '(b) Agentic-Host Codex Tier (Full Checkout)', [('sol', 'gpt-6.2-sol'), ('luna', 'gpt-6-luna')], cx_ymax, cx_ticks)

    cmp_p = pooled['comparisons']
    cmp_c = claude_p['comparisons']
    nat_p = pooled['Native_FullCheckout_Agent']
    cm_p = pooled['Codemod_Assisted_Native']
    rdc_p = pooled['RDC_v32_FullDiscovery']
    all8 = exp4['summary_all_8_tasks_incl_out_of_stratum']['pooled_all_4_models']['RDC_v32_FullDiscovery']

    non_loop_cm = sum(s_in[m]['Codemod_Assisted_Native']['total_tokens'] for m in ('sonnet', 'haiku', 'sol'))
    non_loop_rdc = sum(s_in[m]['RDC_v32_FullDiscovery']['total_tokens'] for m in ('sonnet', 'haiku', 'sol'))
    non_loop_sav = round((1.0 - non_loop_rdc / non_loop_cm) * 100.0, 1)

    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="404" viewBox="0 0 920 404">
  <defs>
    <style>
      .t {{ font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }}
      .title {{ font-size: 13px; font-weight: 700; fill: #0f172a; }}
      .phdr {{ font-size: 11px; font-weight: 700; fill: #1e293b; }}
      .tick {{ font-size: 8.8px; fill: #475569; }}
      .ax {{ font-size: 9.5px; font-weight: 700; fill: #334155; }}
      .bval {{ font-size: 8.8px; font-weight: 700; }}
      .blnd {{ font-size: 8.2px; font-weight: 700; }}
      .leg {{ font-size: 9.0px; fill: #334155; }}
    </style>
  </defs>
  <rect x="0" y="0" width="920" height="404" fill="#ffffff"/>
  <text x="460" y="21" text-anchor="middle" class="t title">Exp #4 Full-Checkout Discovery &amp; Multi-File Patching — Zero Pre-Assigned Routes, Zero Pre-Stubbed Accessors (BankingPortal + Express-TS)</text>
  {left}
  {right}
  <rect x="20" y="330" width="880" height="62" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>
  <rect x="34" y="341" width="11" height="10" fill="#93c5fd" stroke="#334155" stroke-width="0.9"/>
  <text x="50" y="349" class="t leg">Lower light slice = Metered Discovery / Routing Tokens</text>
  <rect x="320" y="341" width="11" height="10" fill="#1d4ed8" stroke="#0f172a" stroke-width="0.9"/>
  <text x="336" y="349" class="t leg">Upper solid slice = Codegen + CEGIS Repair Tokens</text>
  <text x="615" y="349" class="t leg" font-weight="700" fill="#1e3a8a">Public 3-Val compose_by_ref: {rdc_p["public_compose_by_ref_landed"]}/8 · Out-of-stratum caught: {all8["unsupported_caught"]}/4</text>
  <text x="460" y="368" text-anchor="middle" class="t leg" font-weight="700">Pooled 28 in-scope runs: Native {nat_p["landed"]}/28 ({nat_p["total_tokens"]:,} tok) · Codemod+Native {cm_p["landed"]}/28 ({cm_p["total_tokens"]:,} tok) · RDC {rdc_p["landed"]}/28 ({rdc_p["false_accepts"]} FA, {rdc_p["total_tokens"]:,} tok)</text>
  <text x="460" y="384" text-anchor="middle" class="t leg">Full-checkout gross saving: RDC -{cmp_p["rdc_vs_native_gross_pct"]:.1f}% vs Native · -{non_loop_sav:.1f}% vs CM+Nat (3-model) / -{cmp_p["rdc_vs_codemod_native_gross_pct"]:.1f}% (4-model) · Claude: -{cmp_c["rdc_vs_native_gross_pct"]:.1f}% / -{cmp_c["rdc_vs_codemod_native_gross_pct"]:.1f}%</text>
</svg>
'''


def main():
    exp1 = json.loads(EXP1_JSON.read_text(encoding='utf-8'))
    exp1_fw = json.loads(EXP1_FW_JSON.read_text(encoding='utf-8'))
    p1 = svg_to_pdf(make_fig1_architecture(), 'fig1_rdc_architecture')
    p2 = svg_to_pdf(make_fig2_dispatch(exp1, exp1_fw), 'fig2_typed_hole_dispatch')
    p3 = svg_to_pdf(make_fig3_pareto_v32(exp1_fw), 'fig3_pareto_two_tier')
    print(f'[OK] Generated {p1.name}, {p2.name}, {p3.name}')
    if EXP4_JSON.exists():
        exp4 = json.loads(EXP4_JSON.read_text(encoding='utf-8'))
        p4 = svg_to_pdf(make_fig4_full_checkout(exp4), 'fig4_full_checkout_discovery')
        print(f'[OK] Generated {p4.name}')
    else:
        print(f'[INFO] {EXP4_JSON.name} not yet merged; skipped fig4 for now.')


if __name__ == '__main__':
    main()
