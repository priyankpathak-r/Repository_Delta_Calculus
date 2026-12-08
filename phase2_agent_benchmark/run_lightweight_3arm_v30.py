"""RDC v3.0 Lightweight-Tier Full 36-Run 3-Arm + Clean Option 5A Benchmark.

Runs the full 36-run 3-arm head-to-head (`G0_raw_files` vs `G0_5_pbt_span` vs `G1_rdc_cegis`)
plus 12-run clean single-schema Option 5A Surface Delta DSL on TWO lightweight/fast models:
  1. `claude-haiku-5-5` (Anthropic lightweight tier)
  2. `gpt-6-luna`       (OpenAI Codex lightweight Haiku-equivalent tier, reasoning_effort=low)

Every single run (all 48 live runs, across all arms including rejected outputs) is:
  - Verified with all v3.0 verifier fixes (`switch(null)` NPE, `V_roles_shadow_type`,
    4-state `MISSING`/`BLANK` enum quotient, `crash_cond` separation, JDK idiom closure,
    and fixed `format_z3_blame` forwarding exact `z3_counterexample`)
  - Graded independently by compiled OpenJDK 17 (`javac` + `java` + hidden open-row sentinel)
  - Saved with `final_code` and granular token accounting (uncached / cache_create / cache_read / output / USD)

Writes to a fresh v3.0 file (preserving historical v2.0 `observed_phase2_lightweight_models.json`):
  rdc_v14_artifacts/observed_phase2_lightweight_v30.json
"""
from __future__ import annotations
from pathlib import Path
import json
import os
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(HERE))

from run_gate5_interface_ablation import run_option_5a
from run_phase2_ab_benchmark import run_arm_g05
from run_phase2_benchmark import (
    SYSTEM_PROMPT,
    build_tasks,
    run_arm_g0,
    run_arm_g1_cegis,
)

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_phase2_lightweight_v30.json'


def call_claude_haiku(prompt: str, system_prompt: str | None = None) -> dict:
    """Invoke live claude-haiku-5-5 with minimal overhead and granular provider token breakdown."""
    env = os.environ.copy()
    env.pop('ANTHROPIC_API_KEY', None)
    sys_p = SYSTEM_PROMPT if system_prompt is None else system_prompt
    t0 = time.perf_counter()
    res = subprocess.run(
        [
            'claude', '-p', prompt,
            '--model', 'haiku',
            '--output-format', 'json',
            '--max-turns', '1',
            '--tools', '',
            '--strict-mcp-config',
            '--no-session-persistence',
            '--system-prompt', sys_p,
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    if res.returncode != 0:
        raise RuntimeError(f'claude haiku failed ({res.returncode}): {res.stderr[:300]}')
    data = json.loads(res.stdout)
    if data.get('is_error'):
        raise RuntimeError(f'claude haiku api error: {data.get("result")}')
    u = data.get('usage', {})
    uncached_in = int(u.get('input_tokens', 0))
    cache_create = int(u.get('cache_creation_input_tokens', 0))
    cache_read = int(u.get('cache_read_input_tokens', 0))
    prompt_tokens = uncached_in + cache_create + cache_read
    output_tokens = int(u.get('output_tokens', 0))
    model_names = list(data.get('modelUsage', {}).keys())
    return {
        'model_id': model_names[0] if model_names else 'claude-haiku-5-5',
        'text': data.get('result', ''),
        'uncached_input_tokens': uncached_in,
        'cache_creation_tokens': cache_create,
        'cache_read_tokens': cache_read,
        'prompt_tokens': prompt_tokens,
        'output_tokens': output_tokens,
        'total_tokens': prompt_tokens + output_tokens,
        'cost_usd': float(data.get('total_cost_usd', 0.0)),
        'wall_ms': wall_ms,
        'raw_usage': u,
    }


def call_codex_luna(prompt: str, system_prompt: str | None = None) -> dict:
    """Invoke live gpt-6-luna (Haiku-equivalent Codex tier, reasoning_effort=low) with retry guard."""
    sys_p = SYSTEM_PROMPT if system_prompt is None else system_prompt
    full_prompt = f'{sys_p}\n\n{prompt}' if sys_p else prompt
    t0 = time.perf_counter()
    res = None
    for attempt in range(2):
        try:
            res = subprocess.run(
                [
                    'codex', 'exec', '--skip-git-repo-check',
                    '-m', 'gpt-6-luna',
                    '-c', 'model_reasoning_effort="low"',
                    '--json', full_prompt,
                ],
                capture_output=True,
                text=True,
                timeout=150,
            )
            break
        except subprocess.TimeoutExpired:
            if attempt == 1:
                raise
    assert res is not None
    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    if res.returncode != 0:
        raise RuntimeError(f'codex luna failed ({res.returncode}): {res.stderr[:300]}')
    text_parts = []
    usage = {}
    for line in res.stdout.splitlines():
        line = line.strip()
        if not line.startswith('{'):
            continue
        ev = json.loads(line)
        if ev.get('type') == 'item.completed':
            item = ev.get('item', {})
            if item.get('type') == 'agent_message' and item.get('text'):
                text_parts.append(item['text'])
        elif ev.get('type') == 'turn.completed':
            usage = ev.get('usage', {})
    prompt_tokens = int(usage.get('input_tokens', 0))
    cache_read = int(usage.get('cached_input_tokens', 0))
    uncached_in = max(0, prompt_tokens - cache_read)
    output_tokens = int(usage.get('output_tokens', 0))
    return {
        'model_id': 'gpt-6-luna',
        'text': '\n'.join(text_parts),
        'uncached_input_tokens': uncached_in,
        'cache_creation_tokens': 0,
        'cache_read_tokens': cache_read,
        'prompt_tokens': prompt_tokens,
        'output_tokens': output_tokens,
        'total_tokens': prompt_tokens + output_tokens,
        'cost_usd': None,
        'wall_ms': wall_ms,
        'raw_usage': usage,
    }


def main() -> None:
    tasks = build_tasks()
    models = [
        ('claude-haiku-5-5', call_claude_haiku),
        ('gpt-6-luna', call_codex_luna),
    ]

    print('=== RDC v3.0 Lightweight-Tier Full 36-Run 3-Arm Benchmark (Haiku 5.5 + GPT-6 Luna) ===')
    runs_3arm = []
    for m_name, call_fn in models:
        for task in tasks:
            r0 = run_arm_g0(m_name, call_fn, task)
            runs_3arm.append(r0)
            print(
                f'  [{m_name:16s} | G0_raw  ] {task["id"]:36s} | tok={r0["total_tokens"]:6d} | '
                f'jvm={str(r0["ground_truth_valid"]):5s} | FA={str(r0["false_accept"]):5s}'
            )

            r05 = run_arm_g05(m_name, call_fn, task)
            runs_3arm.append(r05)
            print(
                f'  [{m_name:16s} | G0.5_pbt] {task["id"]:36s} | tok={r05["total_tokens"]:6d} | '
                f'jvm={str(r05["ground_truth_valid"]):5s} | FA={str(r05["false_accept"]):5s} | '
                f'turns={r05["turns_used"]} | gate={r05["gate_ms"]:5.1f}ms'
            )

            r1 = run_arm_g1_cegis(m_name, call_fn, task)
            runs_3arm.append(r1)
            print(
                f'  [{m_name:16s} | G1_rdc  ] {task["id"]:36s} | tok={r1["total_tokens"]:6d} | '
                f'jvm={str(r1["ground_truth_valid"]):5s} | FA={str(r1["false_accept"]):5s} | '
                f'turns={r1["turns_used"]} | gate={r1["verifier_ms"]:5.1f}ms'
            )

    print('\n=== RDC v3.0 Lightweight-Tier Clean Option 5A Surface Delta DSL (12 Runs) ===')
    runs_5a = []
    for m_name, call_fn in models:
        for task in tasks:
            r5 = run_option_5a(m_name, call_fn, task)
            runs_5a.append(r5)
            print(
                f'  [{m_name:16s} | Opt5A_v3] {task["id"]:36s} | tok={r5["total_tokens"]:6d} '
                f'(out={r5["output_tokens"]:3d}) | dsl_ok={str(r5["dsl_valid"]):5s} | jvm={str(r5["ground_truth_valid"]):5s}'
            )

    def summarize(rows: list[dict]) -> dict:
        n = len(rows)
        valid = sum(1 for r in rows if r['ground_truth_valid'])
        fa = sum(1 for r in rows if r.get('false_accept', False))
        fr = sum(1 for r in rows if not r.get('gate_accepted', r.get('rdc_accepted', True)) and r['ground_truth_valid'])
        sum_tok = sum(r['total_tokens'] for r in rows)
        sum_out = sum(r.get('output_tokens', 0) for r in rows)
        costs = [r['cost_usd'] for r in rows if r.get('cost_usd') is not None]
        return {
            'runs': n,
            'gate_accepted': sum(1 for r in rows if r.get('gate_accepted', r.get('rdc_accepted', False))),
            'ground_truth_valid': valid,
            'valid_rate_pct': round(100.0 * valid / n, 1) if n else 0.0,
            'false_accepts': fa,
            'false_accept_rate_pct': round(100.0 * fa / n, 1) if n else 0.0,
            'false_rejects': fr,
            'cegis_repairs': sum(1 for r in rows if r.get('cegis_repaired', False)),
            'sum_total_tokens': sum_tok,
            'sum_output_tokens': sum_out,
            'mean_output_tokens': round(sum_out / n, 1) if n else 0.0,
            'tokens_per_valid': round(sum_tok / valid, 1) if valid else None,
            'sum_cost_usd': round(sum(costs), 6) if costs else None,
            'mean_gate_ms': round(sum(r.get('gate_ms', r.get('verifier_ms', 0.0)) for r in rows) / n, 1) if n else 0.0,
        }

    summary_3arm = {'overall': {}, 'by_model': {}}
    for arm in ('G0_raw_files', 'G0_5_pbt_span', 'G1_rdc_cegis'):
        summary_3arm['overall'][arm] = summarize([r for r in runs_3arm if r['arm'] == arm])
    for m_name, _ in models:
        summary_3arm['by_model'][m_name] = {}
        for arm in ('G0_raw_files', 'G0_5_pbt_span', 'G1_rdc_cegis'):
            summary_3arm['by_model'][m_name][arm] = summarize([r for r in runs_3arm if r['model'] == m_name and r['arm'] == arm])

    summary_5a = {
        'overall': summarize(runs_5a),
        'by_model': {m_name: summarize([r for r in runs_5a if r['model'] == m_name]) for m_name, _ in models},
    }

    payload = {
        'benchmark': 'RDC v3.0 Lightweight-Tier Full 36-Run 3-Arm + Clean Option 5A (Independently JVM-Graded)',
        'models': [m for m, _ in models],
        'total_live_runs': len(runs_3arm) + len(runs_5a),
        'summary_3arm': summary_3arm,
        'summary_option_5a_clean': summary_5a,
        'runs_3arm': runs_3arm,
        'runs_option_5a': runs_5a,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2) + '\n')
    print('\n=== LIGHTWEIGHT v3.0 3-ARM SUMMARY (INDEPENDENTLY JVM-GRADED) ===')
    print(json.dumps(summary_3arm, indent=2))
    print('\n=== LIGHTWEIGHT v3.0 CLEAN OPTION 5A SUMMARY ===')
    print(json.dumps(summary_5a, indent=2))
    print(f'\nWrote {OUT_JSON}')


if __name__ == '__main__':
    main()
