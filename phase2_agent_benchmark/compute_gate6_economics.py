"""Milestone D (Gate 6 — Total Economics & Break-Even Volume n_break_even).

Implements the exact disjoint cost ledger from Section 7.5 of the RDC White Paper:
    C(n, h) = C_setup + C_frontend + C_operators + C_proof
              + sum_{i=1..n} (C_model,i + C_validation,i + C_review,i + C_escape,i)
              + C_maintenance(h)

Uses observed provider-metered token counts and defect-escape rates from
`observed_phase2_ab_3arm_benchmark.json` (Claude Sonnet + Codex across 3 Java repos)
combined with transparent, conservative engineering labor assumptions ($120/hr blended)
to compute exact break-even adoption volumes (n_break_even) for G1 (RDC) against both
G0 (ordinary checks) and G0.5 (contract PBT + AST-span allowlist).

Writes reproducible JSON to:
  rdc_v14_artifacts/observed_milestone_d_gate6_economics.json
"""
from __future__ import annotations
from pathlib import Path
import json
import math

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PHASE2_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_phase2_ab_3arm_benchmark.json'
OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_milestone_d_gate6_economics.json'


def main() -> None:
    p2 = json.loads(PHASE2_JSON.read_text())
    cl = p2['summary_3arm']['by_model']['claude']

    # Observed per-task metrics (Claude Sonnet clean API pricing: $3/1M input, $15/1M output; blended ~$5/1M)
    # Using exact observed mean tokens per task and observed false-accept rates
    blended_price_per_1m_tok = 5.0  # USD per 1M tokens (conservative frontier API rate)
    hourly_eng_usd = 120.0          # USD / senior engineer hour

    # Fixed upfront engineering cost to build & qualify one reusable Java stratum (120 $/hr):
    #   G0   : 0 hrs setup (existing CI)
    #   G0.5 : 8 hrs (contract PBT harness + tree-sitter span allowlist) = $960
    #   G1   : 40 hrs (OpenJDK AST extractor + FF-IR v2 + Z3 verifier + Lean proof + auto-frames) = $4,800
    # Annual maintenance across 1 major framework/dependency upgrade (h = 1 yr):
    #   G0   : 0 hrs
    #   G0.5 : 4 hrs = $480
    #   G1   : 10 hrs = $1,200
    fixed_plus_maint = {
        'G0': {'setup_hrs': 0.0, 'maint_hrs': 0.0},
        'G0.5': {'setup_hrs': 8.0, 'maint_hrs': 4.0},
        'G1': {'setup_hrs': 40.0, 'maint_hrs': 10.0},
    }
    for k, v in fixed_plus_maint.items():
        v['fixed_usd'] = round((v['setup_hrs'] + v['maint_hrs']) * hourly_eng_usd, 2)

    # Observed per-task token costs (Claude Sonnet arm)
    tok_cost = {
        'G0': round(cl['G0_raw_files']['mean_total_tokens'] * blended_price_per_1m_tok / 1e6, 5),
        'G0.5': round(cl['G0_5_pbt_span']['mean_total_tokens'] * blended_price_per_1m_tok / 1e6, 5),
        'G1': round(cl['G1_rdc_cegis']['mean_total_tokens'] * blended_price_per_1m_tok / 1e6, 5),
    }

    # Observed defect escape rates from live 3-arm benchmark (overall across Claude + Codex)
    ov = p2['summary_3arm']['overall']
    escape_rate = {
        'G0': ov['G0_raw_files']['false_accept_rate_pct'] / 100.0,      # 0.500
        'G0.5': ov['G0_5_pbt_span']['false_accept_rate_pct'] / 100.0,   # 0.167
        'G1': ov['G1_rdc_cegis']['false_accept_rate_pct'] / 100.0,      # 0.000
    }

    # Evaluate 3 transparent sensitivity scenarios:
    #   1. Conservative (low review savings, low escaped-defect remediation cost)
    #   2. Realistic (typical SaaS engineering team)
    #   3. High-assurance / Regulated (fintech/healthcare where escaped defects are costly)
    scenarios = {
        'conservative': {
            'review_min': {'G0': 10.0, 'G0.5': 6.0, 'G1': 1.0},   # 1 min boundary-table sign-off
            'escape_remediation_hrs': 1.5,                        # $180 per escaped bug
        },
        'realistic': {
            'review_min': {'G0': 15.0, 'G0.5': 8.0, 'G1': 0.5},   # 30-sec boundary-table sign-off
            'escape_remediation_hrs': 4.0,                        # $480 per escaped bug
        },
        'high_assurance': {
            'review_min': {'G0': 25.0, 'G0.5': 12.0, 'G1': 1.0},
            'escape_remediation_hrs': 12.0,                       # $1,440 per escaped bug
        },
        'wp6_estimated': {
            # Charges WP6 author-estimated contract authoring time (2.25 min/task from measured 8.0-LOC contracts; not stopwatch-timed)
            'review_min': {'G0': 15.0, 'G0.5': 8.0, 'G1': 2.25},
            'escape_remediation_hrs': 4.0,
        },
        'wp6_stopwatch': {
            # Charges REAL wall-clock stopwatch contract-authoring time from Exp #3 (`stopwatch_authoring_log.json`: 722.47s / 8 verified held-out contracts = 1.51 min/task)
            'review_min': {'G0': 15.0, 'G0.5': 8.0, 'G1': 1.51},
            'escape_remediation_hrs': 4.0,
        },
    }

    results = {}
    print('=== Milestone D (Gate 6): Total Economics & Break-Even Analysis (Section 7.5) ===')
    for sname, cfg in scenarios.items():
        per_task = {}
        for gate in ('G0', 'G0.5', 'G1'):
            rev_usd = (cfg['review_min'][gate] / 60.0) * hourly_eng_usd
            esc_usd = escape_rate[gate] * cfg['escape_remediation_hrs'] * hourly_eng_usd
            val_usd = 0.001 if gate == 'G1' else 0.005  # negligible machine CPU time
            per_task[gate] = round(tok_cost[gate] + val_usd + rev_usd + esc_usd, 2)

        def break_even(base_gate: str) -> int | None:
            delta_fixed = fixed_plus_maint['G1']['fixed_usd'] - fixed_plus_maint[base_gate]['fixed_usd']
            savings_per_task = per_task[base_gate] - per_task['G1']
            if savings_per_task <= 0:
                return None
            return math.ceil(delta_fixed / savings_per_task)

        be_g0 = break_even('G0')
        be_g05 = break_even('G0.5')
        results[sname] = {
            'fixed_plus_maint_usd': {g: fixed_plus_maint[g]['fixed_usd'] for g in ('G0', 'G0.5', 'G1')},
            'per_task_total_usd': per_task,
            'savings_per_task_vs_G0_usd': round(per_task['G0'] - per_task['G1'], 2),
            'savings_per_task_vs_G0.5_usd': round(per_task['G0.5'] - per_task['G1'], 2),
            'n_break_even_vs_G0': be_g0,
            'n_break_even_vs_G0.5': be_g05,
        }
        print(
            f'  [{sname:14s}] per-task USD: G0=${per_task["G0"]:6.2f} | G0.5=${per_task["G0.5"]:6.2f} | G1=${per_task["G1"]:5.2f} '
            f'-> n_break_even: vs G0 = {be_g0:3d} tasks, vs G0.5 = {be_g05:3d} tasks'
        )

    payload = {
        'benchmark': 'RDC Milestone D Gate 6 Total Economics & Break-Even Model (Section 7.5)',
        'assumptions': {
            'hourly_eng_usd': hourly_eng_usd,
            'blended_price_per_1m_tok': blended_price_per_1m_tok,
            'fixed_plus_maint': fixed_plus_maint,
            'observed_escape_rates': escape_rate,
            'observed_claude_token_cost_usd': tok_cost,
        },
        'scenarios': results,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2) + '\n')
    print(f'Wrote {OUT_JSON}')


if __name__ == '__main__':
    main()
