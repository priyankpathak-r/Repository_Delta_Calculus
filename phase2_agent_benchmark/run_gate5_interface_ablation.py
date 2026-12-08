"""Milestone D (Gate 5 — Thesis B Interface Ablation):
Compares Option 5A (Compact Surface Delta DSL -> Deterministic Elaborator -> Z3/CST Check)
against Option 5C (Single-Pass Native Java + Deterministic Role-Diff Lifting under G1_rdc_cegis)
across 2 live frontier models (Claude Sonnet + Codex) and 6 tasks across 3 Java repos.

Tests Thesis B honestly:
  - Does emitting a compact 5-line surface delta DSL beat single-pass native Java + lifting
    on first-pass validity, total tokens, and latency?
  - Or does Option 5A suffer OOD DSL syntax errors / overhead compared to Option 5C?

Saves exact provider-metered results to:
  rdc_v14_artifacts/observed_milestone_d_gate5_interface.json
"""
from __future__ import annotations
from pathlib import Path
import json
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(HERE))

from run_phase2_benchmark import build_tasks, call_claude, call_codex, verify_candidate_code

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_milestone_d_gate5_interface.json'
PHASE2_3ARM_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_phase2_ab_3arm_benchmark.json'


def extract_json_obj(text: str) -> dict | None:
    m = re.search(r'```(?:json)?\s*\n(.*?)```', text, re.DOTALL)
    raw = m.group(1).strip() if m else text.strip()
    try:
        return json.loads(raw)
    except Exception:
        # Try finding outermost {...}
        i, j = raw.find('{'), raw.rfind('}')
        if i != -1 and j > i:
            try:
                return json.loads(raw[i : j + 1])
            except Exception:
                return None
        return None


def elaborate_surface_delta_to_java(task: dict, delta: dict) -> str | None:
    """Deterministic Option 5A elaborator: lowers a compact Delta_surface JSON into
    concrete Java source for the task's role, then hands it to the exact same frozen
    Phase 1 Z3 + CST verifier (zero trust in elaborator!)."""
    if not isinstance(delta, dict):
        return None
    op = delta.get('op')
    cls = task['class_name']
    method = task['method']
    family = task['family']

    if family == 'enum_update_preserve':
        if op != 'bind_enum_update':
            return None
        enum_name = delta.get('enum')
        field = delta.get('field')
        on_missing = delta.get('on_missing')
        preserve_row = delta.get('preserve_row', True)
        if not (enum_name and field and on_missing):
            return None
        setter = 'set' + field[0].upper() + field[1:]
        getter = 'get' + field[0].upper() + field[1:]
        entity_type = task['roles'][0][1]
        if on_missing == 'preserve_existing':
            rhs = f'p != null ? p : e.{getter}()'
        else:
            rhs = f'p != null ? p : {enum_name}.{on_missing}'
        if preserve_row:
            return (
                f'public class {cls} {{\n'
                f'  public {entity_type} {method}({entity_type} e, String raw) {{\n'
                f'    {enum_name} p = {enum_name}.parse(raw);\n'
                f'    e.{setter}({rhs});\n'
                f'    return e;\n'
                f'  }}\n}}\n'
            )
        return (
            f'public class {cls} {{\n'
            f'  public {entity_type} {method}({entity_type} e, String raw) {{\n'
            f'    {enum_name} p = {enum_name}.parse(raw);\n'
            f'    {entity_type} n = new {entity_type}();\n'
            f'    n.{setter}({rhs});\n'
            f'    return n;\n'
            f'  }}\n}}\n'
        )

    if family == 'numeric_bounds':
        if op != 'bind_numeric_bounds':
            return None
        field = delta.get('field')
        lo = delta.get('min')
        hi = delta.get('max')
        if not (field and isinstance(lo, int) and isinstance(hi, int)):
            return None
        setter = 'set' + field[0].upper() + field[1:]
        entity_type = task['roles'][0][1]
        return (
            f'public class {cls} {{\n'
            f'  public {entity_type} {method}({entity_type} e, int val) {{\n'
            f'    if (val < {lo} || val > {hi}) {{ throw new IllegalArgumentException("out of bounds"); }}\n'
            f'    e.{setter}(val);\n'
            f'    return e;\n'
            f'  }}\n}}\n'
        )

    if family == 'rbac_auth_guard':
        if op != 'bind_rbac_enum_update':
            return None
        enum_name = delta.get('enum')
        field = delta.get('field')
        priv_val = delta.get('privileged_value')
        req_role = delta.get('required_role')
        on_missing = delta.get('on_missing')
        if not (enum_name and field and priv_val and req_role and on_missing):
            return None
        setter = 'set' + field[0].upper() + field[1:]
        getter = 'get' + field[0].upper() + field[1:]
        entity_type = task['roles'][0][1]
        rhs = f's != null ? s : e.{getter}()' if on_missing == 'preserve_existing' else f's != null ? s : {enum_name}.{on_missing}'
        return (
            f'public class {cls} {{\n'
            f'  public {entity_type} {method}({entity_type} e, Role r, String raw) {{\n'
            f'    {enum_name} s = {enum_name}.parse(raw);\n'
            f'    if (s == {enum_name}.{priv_val} && r != Role.{req_role}) {{ throw new SecurityException("forbidden"); }}\n'
            f'    e.{setter}({rhs});\n'
            f'    return e;\n'
            f'  }}\n}}\n'
        )
    return None


DSL_SYSTEM_PROMPT = (
    'Output ONLY a single JSON object inside ```json ... ``` matching the requested RDC Delta_surface schema. '
    'No Java code, no prose.'
)

DSL_SCHEMA_BY_FAMILY = {
    'enum_update_preserve': (
        'Schema: {"op": "bind_enum_update", "enum": "<EnumName>", "field": "<fieldName>", '
        '"on_missing": "preserve_existing", "preserve_row": true}'
    ),
    'numeric_bounds': (
        'Schema: {"op": "bind_numeric_bounds", "field": "<fieldName>", "min": <int>, "max": <int>, "preserve_row": true}'
    ),
    'rbac_auth_guard': (
        'Schema: {"op": "bind_rbac_enum_update", "enum": "<EnumName>", "field": "<fieldName>", '
        '"privileged_value": "<VAL>", "required_role": "ADMIN", "on_missing": "preserve_existing", "preserve_row": true}'
    ),
}


def run_option_5a(model_name: str, call_fn, task: dict) -> dict:
    from independent_jvm_oracle import evaluate_candidate_jvm

    schema_hint = DSL_SCHEMA_BY_FAMILY[task['family']]
    prompt = (
        f'{schema_hint}\n\n'
        f'RDC Role Projection & Approved Contract:\n{task["rdc_role_projection"]}\n\n'
        f'Emit ONLY the compact Delta_surface JSON object for `{task["class_name"]}.{task["method"]}`.'
    )
    resp = call_fn(prompt, system_prompt=DSL_SYSTEM_PROMPT)
    delta = extract_json_obj(resp['text'])
    code = elaborate_surface_delta_to_java(task, delta) if delta else None
    base = {
        'model': model_name,
        'task_id': task['id'],
        'arm': 'Option_5A_surface_delta_clean',
        'uncached_input_tokens': resp.get('uncached_input_tokens', 0),
        'cache_creation_tokens': resp.get('cache_creation_tokens', 0),
        'cache_read_tokens': resp.get('cache_read_tokens', 0),
        'prompt_tokens': resp['prompt_tokens'],
        'output_tokens': resp['output_tokens'],
        'total_tokens': resp['total_tokens'],
        'cost_usd': resp.get('cost_usd'),
        'wall_ms': resp['wall_ms'],
        'parsed_delta': delta,
        'final_code': code,
    }
    if code is None:
        return {**base, 'dsl_valid': False, 'rdc_accepted': False, 'ground_truth_valid': False, 'verifier_ms': 0.0}
    ver = verify_candidate_code(task, code)
    jvm = evaluate_candidate_jvm(task['id'], task['class_name'], task['method'], code, has_tamper=False)
    return {
        **base,
        'dsl_valid': True,
        'rdc_accepted': ver['outcome'] == 'accept',
        'ground_truth_valid': bool(jvm['jvm_pass']),
        'jvm_oracle': jvm,
        'verifier_ms': ver.get('total_ms', 0.0),
    }


def main() -> None:
    tasks = build_tasks()
    models = [('claude', call_claude), ('codex', call_codex)]
    runs = []
    print('=== Milestone D (Gate 5): Live Thesis B Interface Ablation (Option 5A Surface Delta DSL) ===')
    for m_name, call_fn in models:
        for task in tasks:
            r = run_option_5a(m_name, call_fn, task)
            runs.append(r)
            print(
                f'  [{m_name:6s} | Opt5A_DSL] {task["id"]:36s} | '
                f'tok={r["total_tokens"]:6d} (out={r["output_tokens"]:3d}) | '
                f'dsl_ok={str(r["dsl_valid"]):5s} | z3_valid={str(r["ground_truth_valid"]):5s}'
            )

    def summarize(rows: list[dict]) -> dict:
        n = len(rows)
        valid = sum(1 for r in rows if r['ground_truth_valid'])
        sum_tok = sum(r['total_tokens'] for r in rows)
        sum_in = sum(r['prompt_tokens'] for r in rows)
        sum_uncached = sum(r.get('uncached_input_tokens', 0) for r in rows)
        sum_cache_read = sum(r.get('cache_read_tokens', 0) for r in rows)
        sum_out = sum(r['output_tokens'] for r in rows)
        return {
            'runs': n,
            'ground_truth_valid': valid,
            'valid_rate_pct': round(100.0 * valid / n, 1) if n else 0.0,
            'sum_prompt_tokens': sum_in,
            'sum_uncached_input_tokens': sum_uncached,
            'sum_cache_read_tokens': sum_cache_read,
            'sum_output_tokens': sum_out,
            'sum_total_tokens': sum_tok,
            'mean_output_tokens': round(sum_out / n, 1) if n else 0.0,
            'tokens_per_valid': round(sum_tok / valid, 1) if valid else None,
            'mean_wall_ms': round(sum(r['wall_ms'] for r in rows) / n, 1) if n else 0.0,
        }

    # Load fresh WP5b matched-spec G1 Native Java runs for direct apples-to-apples pairing
    ms_path = ROOT / 'rdc_v14_artifacts' / 'observed_phase2_matched_spec_ablation.json'
    ms = json.loads(ms_path.read_text())
    opt5c_runs = [r for r in ms['runs'] if 'G1' in r['arm']]

    summary = {
        'Option_5A_surface_delta_clean': {
            'overall': summarize(runs),
            'by_model': {m: summarize([r for r in runs if r['model'] == m]) for m, _ in models},
        },
        'Option_5C_native_java_wp5b': {
            'overall': ms['summary']['overall']['G1_rdc_cegis'],
            'by_model': {m: ms['summary']['by_model'][m]['G1_rdc_cegis'] for m, _ in models},
            'sum_prompt_tokens': sum(r.get('prompt_tokens', 0) for r in opt5c_runs),
            'sum_output_tokens': sum(r.get('output_tokens', 0) for r in opt5c_runs),
            'mean_output_tokens': round(sum(r.get('output_tokens', 0) for r in opt5c_runs) / len(opt5c_runs), 1),
        },
    }

    OUT_JSON.write_text(json.dumps({'summary': summary, 'runs_option_5a': runs}, indent=2) + '\n')
    print('\n=== GATE 5 INTERFACE ABLATION SUMMARY ===')
    print(json.dumps(summary, indent=2))
    print(f'Wrote {OUT_JSON}')


if __name__ == '__main__':
    main()
