"""Matched-Spec Ablation: Give G0.5 (Compiled JVM Contract PBT + tree-sitter span guard)
the EXACT SAME compact Role Projection (X) + 3-row Differential Boundary Table as G1_rdc_cegis.

Cleanly isolates:
  - Option 1A spec-clarity / Role-Projection token savings (comparing G0.5_raw vs G0.5_matched_spec)
  - G1 static Z3/CST verifier advantages (comparing G0.5_matched_spec vs G1_rdc_cegis on
    pre-execution safety, open-row rho soundness, subtle RBAC escapes, and gate latency).

Saves exact provider-metered results to:
  rdc_v14_artifacts/observed_phase2_matched_spec_ablation.json
"""
from __future__ import annotations
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(HERE))

from run_phase2_ab_benchmark import run_g05_pbt_gate
from run_phase2_benchmark import (
    build_tasks,
    call_claude,
    call_codex,
    extract_java_code,
    verify_candidate_code,
)

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_phase2_matched_spec_ablation.json'


def run_arm_g05_matched_spec(model_name: str, call_fn, task: dict, max_turns: int = 3) -> dict:
    """G0.5 arm given the EXACT same compact RDC Role Projection + 3-row boundary table as G1."""
    prompt = (
        f'RDC Role Projection & Approved Contract:\n\n{task["rdc_role_projection"]}\n\n'
        f'Important: Do not allocate a new entity (mutate and return the existing entity parameter to preserve open row rho).'
    )
    total_prompt = 0
    total_output = 0
    total_wall_ms = 0.0
    total_gate_ms = 0.0
    model_id = model_name
    turns_log = []
    last_code = ''
    g05_res = None

    for turn in range(1, max_turns + 1):
        resp = call_fn(prompt)
        model_id = resp['model_id']
        total_prompt += resp['prompt_tokens']
        total_output += resp['output_tokens']
        total_wall_ms += resp['wall_ms']
        last_code = extract_java_code(resp['text'])
        g05_res = run_g05_pbt_gate(task, last_code)
        total_gate_ms += g05_res['elapsed_ms']
        turns_log.append({
            'turn': turn,
            'prompt_tokens': resp['prompt_tokens'],
            'output_tokens': resp['output_tokens'],
            'g05_outcome': g05_res['outcome'],
            'g05_ms': g05_res['elapsed_ms'],
        })
        if g05_res['outcome'] == 'accept':
            break
        prompt = (
            f'Your previous Java class for {task["class_name"]}.{task["method"]} failed G0.5 Contract PBT:\n'
            f'Previous code:\n```java\n{last_code}\n```\n'
            f'JVM Test Failure Log:\n{g05_res["log"]}\n'
            f'Fix the failure and return the corrected Java class.'
        )

    gt_ver = verify_candidate_code(task, last_code)
    gate_accepted = g05_res is not None and g05_res['outcome'] == 'accept'
    gt_valid = gt_ver['outcome'] == 'accept'
    return {
        'model': model_name,
        'model_id': model_id,
        'task_id': task['id'],
        'repo': task['repo'],
        'arm': 'G0_5_matched_spec',
        'turns_used': len(turns_log),
        'prompt_tokens': total_prompt,
        'output_tokens': total_output,
        'total_tokens': total_prompt + total_output,
        'agent_wall_ms': round(total_wall_ms, 1),
        'gate_ms': round(total_gate_ms, 1),
        'host_executed': True,
        'gate_accepted': gate_accepted,
        'ground_truth_valid': gt_valid,
        'false_accept': bool(gate_accepted and not gt_valid),
        'turns_log': turns_log,
    }


def main() -> None:
    tasks = build_tasks()
    models = [('claude', call_claude), ('codex', call_codex)]
    runs = []
    print('=== Matched-Spec Ablation: G0.5 (JVM PBT + Span) with IDENTICAL RDC Role Projection + 3-Row Table ===')
    for m_name, call_fn in models:
        for task in tasks:
            r = run_arm_g05_matched_spec(m_name, call_fn, task)
            runs.append(r)
            print(
                f'  [{m_name:6s} | G0.5_match] {task["id"]:36s} | '
                f'tok={r["total_tokens"]:6d} | valid={str(r["ground_truth_valid"]):5s} | '
                f'FA={str(r["false_accept"]):5s} | turns={r["turns_used"]} | gate={r["gate_ms"]:5.1f}ms'
            )

    def summarize(rows: list[dict]) -> dict:
        n = len(rows)
        valid = sum(1 for r in rows if r['ground_truth_valid'])
        sum_tok = sum(r['total_tokens'] for r in rows)
        return {
            'runs': n,
            'gate_accepted': sum(1 for r in rows if r['gate_accepted']),
            'ground_truth_valid': valid,
            'valid_rate_pct': round(100.0 * valid / n, 1) if n else 0.0,
            'false_accepts': sum(1 for r in rows if r['false_accept']),
            'false_accept_rate_pct': round(100.0 * sum(1 for r in rows if r['false_accept']) / n, 1) if n else 0.0,
            'sum_total_tokens': sum_tok,
            'mean_total_tokens': round(sum_tok / n, 1) if n else 0.0,
            'tokens_per_valid': round(sum_tok / valid, 1) if valid else None,
            'mean_gate_ms': round(sum(r['gate_ms'] for r in rows) / n, 1) if n else 0.0,
            'host_executed': True,
        }

    summary = {
        'overall': summarize(runs),
        'by_model': {m: summarize([r for r in runs if r['model'] == m]) for m, _ in models},
    }
    payload = {
        'benchmark': 'RDC Phase 2 Matched-Spec Ablation (G0.5 given identical Role Projection + 3-row table)',
        'summary': summary,
        'runs': runs,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2) + '\n')
    print('\n=== MATCHED-SPEC ABLATION SUMMARY ===')
    print(json.dumps(summary, indent=2))
    print(f'Wrote {OUT_JSON}')


if __name__ == '__main__':
    main()
