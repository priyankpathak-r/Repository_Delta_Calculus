"""Live 4-Layer Multi-File Coding-Agent Benchmark across all 4 Models:
  - Frontier:    `claude-sonnet-5-5`, `gpt-6-astra`
  - Lightweight: `claude-haiku-5-5`,  `gpt-6-luna`

Each model must synthesize a coupled 4-file change on `spring-petclinic`:
  1. Web Controller (`VisitUpdateController.java`)
  2. Service (`VisitPolicyService.java`) — Z3 SMT relational + open-row rho verification
  3. JPA Entity (`VisitEntity.java`) — typed field + getter + setter closure
  4. Database DDL (`db/h2/schema.sql`) — column inside `CREATE TABLE visits` with
     byte-for-byte complement framing of all other tables (`owners`, `pets`, `vets`, ...).

Compares G0_raw_files vs G1_rdc_cegis (with frozen 4-layer verify_multifile_transition
and up to 3 CEGIS turns) and writes exact provider-metered JSON to:
  rdc_v14_artifacts/observed_live_multifile_4models.json
"""
from __future__ import annotations
from pathlib import Path
import json
import re
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(HERE))

from cst_span_guard import capture_snapshot
from ff_ir_v2 import parse_java_files
from multifile_verifier import verify_multifile_transition
from run_lightweight_tier_benchmark import call_codex_luna
from run_m5_benchmark import REPOS, enum_update_spec
from run_phase2_benchmark import call_codex, read_repo_context
import os, subprocess, time

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_live_multifile_4models.json'
JSON_SYS = 'You are a Java 17 and SQL developer. Output ONLY a single valid JSON object inside a ```json ... ``` block. No prose.'


def make_claude_json_caller(alias: str):
    def _call(prompt: str) -> dict:
        env = os.environ.copy()
        env.pop('ANTHROPIC_API_KEY', None)
        res = subprocess.run(
            ['claude', '-p', prompt, '--model', alias, '--output-format', 'json',
             '--max-turns', '1', '--tools', '', '--strict-mcp-config',
             '--no-session-persistence', '--system-prompt', JSON_SYS],
            env=env, capture_output=True, text=True, timeout=90,
        )
        d = json.loads(res.stdout)
        u = d.get('usage', {})
        pt = int(u.get('input_tokens', 0)) + int(u.get('cache_creation_input_tokens', 0)) + int(u.get('cache_read_input_tokens', 0))
        ot = int(u.get('output_tokens', 0))
        return {'text': d.get('result', ''), 'prompt_tokens': pt, 'output_tokens': ot, 'total_tokens': pt + ot, 'cost_usd': float(d.get('total_cost_usd', 0.0))}
    return _call


def extract_json_payload(text: str) -> dict | None:
    m = re.search(r'```(?:json)?\s*\n(.*?)```', text, re.DOTALL)
    raw = m.group(1).strip() if m else text.strip()
    try:
        return json.loads(raw)
    except Exception:
        i, j = raw.find('{'), raw.rfind('}')
        if i != -1 and j > i:
            try:
                return json.loads(raw[i : j + 1])
            except Exception:
                return None
        return None


def strip_pkg_imports(code: str) -> str:
    return '\n'.join(
        ln for ln in code.splitlines()
        if not ln.strip().startswith(('package ', 'import '))
    ).strip()


def evaluate_multifile_payload(parent_dir: Path, parent_snap: dict, spec: dict, payload: dict | None, parent_sql: str) -> tuple[bool, dict]:
    """Returns (g0_parses, full_4layer_ver_result)."""
    if not isinstance(payload, dict):
        return False, {'outcome': 'reject', 'rejecting_stage': 'V_parse_json', 'total_ms': 0.0, 'details': {'reason': 'Invalid JSON output'}}
    for k in ('controller', 'service', 'entity', 'visits_table_sql'):
        if not isinstance(payload.get(k), str) or not payload[k].strip():
            return False, {'outcome': 'reject', 'rejecting_stage': 'V_parse_json', 'total_ms': 0.0, 'details': {'reason': f'Missing key {k}'}}

    ctrl_c = strip_pkg_imports(payload['controller'])
    svc_c = strip_pkg_imports(payload['service'])
    ent_c = strip_pkg_imports(payload['entity'])
    # Splice model's `visits_table_sql` or full `schema_sql` into schema.sql
    if 'schema_sql' in payload and isinstance(payload['schema_sql'], str) and 'CREATE TABLE' in payload['schema_sql'].upper():
        sql_c = payload['schema_sql']
    else:
        m_old = re.search(r'CREATE TABLE\s+visits\s*\(.*?\);', parent_sql, re.DOTALL | re.IGNORECASE)
        sql_c = parent_sql[:m_old.start()] + payload['visits_table_sql'].strip() + parent_sql[m_old.end():] if m_old else parent_sql

    cdir = Path(tempfile.mkdtemp(prefix='rdc_live_mf_'))
    try:
        (cdir / 'pom.xml').write_text((parent_dir / 'pom.xml').read_text())
        for rel, content in [
            (spec['controller_rel'], ctrl_c),
            (spec['service_rel'], svc_c),
            (spec['entity_rel'], ent_c),
            (spec['sql_rel'], sql_c),
        ]:
            p = cdir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)

        # G0 check: do all 3 Java files parse cleanly via OpenJDK 17?
        try:
            ast = parse_java_files([cdir / spec['controller_rel'], cdir / spec['service_rel'], cdir / spec['entity_rel']])
            g0_parses = len(ast.get('files', [])) == 3 and all(f.get('types') for f in ast['files'])
        except Exception:
            g0_parses = False

        if not g0_parses:
            return False, {'outcome': 'reject', 'rejecting_stage': 'V_parse_java', 'total_ms': 0.0, 'details': {'reason': 'One or more Java files failed OpenJDK 17 parse'}}

        try:
            ver = verify_multifile_transition(parent_snap, cdir, spec)
            return True, ver
        except Exception as e:
            return True, {'outcome': 'reject', 'rejecting_stage': 'V_sem_unsupported', 'total_ms': 0.0, 'details': {'reason': str(e)}}
    finally:
        shutil.rmtree(cdir, ignore_errors=True)


def main() -> None:
    repo_root = REPOS['spring-petclinic']
    sql_rel = 'src/main/resources/db/h2/schema.sql'
    ctrl_rel = 'src/main/java/org/springframework/samples/petclinic/owner/VisitUpdateController.java'
    svc_rel = 'src/main/java/org/springframework/samples/petclinic/owner/VisitPolicyService.java'
    ent_rel = 'src/main/java/org/springframework/samples/petclinic/owner/VisitEntity.java'

    parent_dir = Path(tempfile.mkdtemp(prefix='rdc_live_mf_parent_'))
    try:
        (parent_dir / 'pom.xml').write_text((repo_root / 'pom.xml').read_text())
        (parent_dir / sql_rel).parent.mkdir(parents=True, exist_ok=True)
        parent_sql = (repo_root / sql_rel).read_text()
        (parent_dir / sql_rel).write_text(parent_sql)
        parent_snap = capture_snapshot(parent_dir)

        m_visits = re.search(r'CREATE TABLE\s+visits\s*\(.*?\);', parent_sql, re.DOTALL | re.IGNORECASE)
        visits_ddl_span = m_visits.group(0)

        spec = {
            'controller_rel': ctrl_rel,
            'service_rel': svc_rel,
            'entity_rel': ent_rel,
            'sql_rel': sql_rel,
            'controller_method': 'handleUpdate',
            'service_method': 'update',
            'field_name': 'priority',
            'field_type': 'VisitPriority',
            'sql_table': 'visits',
            'param_roles': {0: ('existing', 'VisitEntity'), 1: ('input_priority', 'VisitPriority')},
            'enum_defs': {'VisitPriority': ['NORMAL', 'URGENT']},
            'z3_spec': enum_update_spec('VisitPriority', ['NORMAL', 'URGENT'], 'priority'),
            'span_spec': {
                ctrl_rel: {'kind': 'create'},
                svc_rel: {'kind': 'create'},
                ent_rel: {'kind': 'create'},
                sql_rel: {'kind': 'modify_full_checked'},
            },
        }

        raw_ctx = read_repo_context(repo_root, [
            'pom.xml',
            sql_rel,
            'src/main/java/org/springframework/samples/petclinic/owner/Visit.java',
            'src/main/java/org/springframework/samples/petclinic/owner/VisitController.java',
        ])

        json_fmt_instr = (
            'Output ONLY a single JSON object in ```json ... ``` with 4 string keys:\n'
            '  "controller": complete Java source for `public class VisitUpdateController` with `public VisitEntity handleUpdate(VisitEntity visit, String rawPriority)`\n'
            '  "service": complete Java source for `public class VisitPolicyService` with `public VisitEntity update(VisitEntity e, String raw)`\n'
            '  "entity": complete Java source for `public class VisitEntity` with `priority` (`VisitPriority`), getter, setter\n'
            '  "visits_table_sql": the updated `CREATE TABLE visits (...);` SQL block ONLY.\n'
            'No prose outside the JSON block.'
        )

        g0_prompt = (
            f'Repository context files:\n\n{raw_ctx}\n\n'
            f'Task: Add `VisitPriority` (`NORMAL`, `URGENT`; parser `VisitPriority.parse(raw)`) across 4 layers:\n'
            f'1. `VisitUpdateController.handleUpdate(VisitEntity visit, String rawPriority)` delegates to `visitService.update(visit, rawPriority)`.\n'
            f'2. `VisitPolicyService.update(VisitEntity e, String raw)` parses priority and updates `e.setPriority(...)` (defaulting to NORMAL if omitted, or preserving as appropriate).\n'
            f'3. `VisitEntity` stores `VisitPriority priority` with `getPriority()`/`setPriority(VisitPriority)`.\n'
            f'4. Update `CREATE TABLE visits` in `schema.sql` with a `priority VARCHAR(16)` column.\n\n'
            f'{json_fmt_instr}'
        )

        g1_prompt_base = (
            f'RDC 4-Layer Role Projection (X) & Approved Contract (R):\n'
            f'  Layer 1 (Controller): `VisitUpdateController.handleUpdate(VisitEntity visit, String rawPriority)` -> must forward `rawPriority` to `visitService.update(visit, rawPriority)`.\n'
            f'  Layer 2 (Service): `VisitPolicyService.update(VisitEntity e, String raw)` using `VisitPriority p = VisitPriority.parse(raw);` (null if omitted; throws if invalid).\n'
            f'    Approved Differential Boundary Table (R):\n'
            f'      | existing.priority | parsed p | required output.priority | open row rho |\n'
            f'      | URGENT            | null     | URGENT (preserve!)       | preserved (mutate/return e) |\n'
            f'      | NORMAL            | URGENT   | URGENT                   | preserved (mutate/return e) |\n'
            f'      | URGENT            | NORMAL   | NORMAL                   | preserved (mutate/return e) |\n'
            f'  Layer 3 (Entity): `VisitEntity` declares `private VisitPriority priority = VisitPriority.NORMAL;`, `getPriority()`, `setPriority(VisitPriority)`.\n'
            f'  Layer 4 (SQL Span in schema.sql — all other tables framed byte-for-byte):\n'
            f'    Parent span:\n{visits_ddl_span}\n'
            f'    Required: add `priority VARCHAR(16) NOT NULL DEFAULT \'NORMAL\'` inside `CREATE TABLE visits`.\n\n'
            f'{json_fmt_instr}'
        )

        models = [
            ('claude-sonnet-5-5', make_claude_json_caller('sonnet')),
            ('gpt-6-astra', call_codex),
            ('claude-haiku-5-5', make_claude_json_caller('haiku')),
            ('gpt-6-luna', call_codex_luna),
        ]
        if '--claude-only' in sys.argv and OUT_JSON.exists():
            prev = json.loads(OUT_JSON.read_text())['runs']
            codex_kept = [r for r in prev if r['model'].startswith('gpt-')]
            models = [m for m in models if m[0].startswith('claude-')]
        else:
            codex_kept = []

        runs = []
        print('=== Live 4-Layer Multi-File Benchmark (4 Models x 2 Arms = 8 Live Multi-File Runs) ===')
        for m_name, call_fn in models:
            # Arm 1: G0_raw_files
            resp0 = call_fn(g0_prompt)
            pl0 = extract_json_payload(resp0['text'])
            g0_ok, ver0 = evaluate_multifile_payload(parent_dir, parent_snap, spec, pl0, parent_sql)
            gt0 = ver0['outcome'] == 'accept'
            r0 = {
                'model': m_name,
                'arm': 'G0_raw_files',
                'turns_used': 1,
                'total_tokens': resp0['total_tokens'],
                'prompt_tokens': resp0['prompt_tokens'],
                'output_tokens': resp0['output_tokens'],
                'cost_usd': resp0.get('cost_usd'),
                'gate_accepted': g0_ok,
                'ground_truth_valid': gt0,
                'false_accept': bool(g0_ok and not gt0),
                'verifier_ms': ver0.get('total_ms', 0.0),
                'rejecting_stage': ver0.get('rejecting_stage'),
            }
            runs.append(r0)
            print(f'  [{m_name:17s} | G0_raw] tok={r0["total_tokens"]:6d} | valid={str(gt0):5s} | FA={str(r0["false_accept"]):5s} | stage={r0["rejecting_stage"]}')

            # Arm 2: G1_rdc_cegis (up to 3 turns)
            prompt = g1_prompt_base
            tot_p = tot_o = 0
            tot_cost = 0.0
            has_cost = False
            tot_ver_ms = 0.0
            ver1 = None
            turns = 0
            for turn in range(1, 4):
                turns = turn
                resp1 = call_fn(prompt)
                tot_p += resp1['prompt_tokens']
                tot_o += resp1['output_tokens']
                if resp1.get('cost_usd') is not None:
                    tot_cost += resp1['cost_usd']
                    has_cost = True
                pl1 = extract_json_payload(resp1['text'])
                _, ver1 = evaluate_multifile_payload(parent_dir, parent_snap, spec, pl1, parent_sql)
                tot_ver_ms += ver1.get('total_ms', 0.0)
                if ver1['outcome'] == 'accept':
                    break
                blame = json.dumps({'stage': ver1.get('rejecting_stage'), 'details': ver1.get('details')}, indent=2)
                prompt = (
                    f'Your 4-layer multi-file output was rejected by RDC static verification:\n{blame}\n\n'
                    f'Fix ONLY the violated layer(s) and return the corrected 4-key JSON object.\n{json_fmt_instr}'
                )
            gt1 = ver1 is not None and ver1['outcome'] == 'accept'
            r1 = {
                'model': m_name,
                'arm': 'G1_rdc_cegis',
                'turns_used': turns,
                'total_tokens': tot_p + tot_o,
                'prompt_tokens': tot_p,
                'output_tokens': tot_o,
                'cost_usd': round(tot_cost, 6) if has_cost else None,
                'gate_accepted': gt1,
                'ground_truth_valid': gt1,
                'false_accept': False,
                'cegis_repaired': bool(gt1 and turns > 1),
                'verifier_ms': round(tot_ver_ms, 2),
                'rejecting_stage': None if gt1 else (ver1.get('rejecting_stage') if ver1 else 'error'),
            }
            runs.append(r1)
            print(f'  [{m_name:17s} | G1_rdc] tok={r1["total_tokens"]:6d} | valid={str(gt1):5s} | turns={turns} | cegis_fix={r1["cegis_repaired"]} | ver={r1["verifier_ms"]:5.1f}ms')

        def summarize(rows: list[dict]) -> dict:
            n = len(rows)
            v = sum(1 for r in rows if r['ground_truth_valid'])
            s_tok = sum(r['total_tokens'] for r in rows)
            return {
                'runs': n,
                'valid': v,
                'valid_pct': round(100.0 * v / n, 1),
                'false_accepts': sum(1 for r in rows if r['false_accept']),
                'false_accept_pct': round(100.0 * sum(1 for r in rows if r['false_accept']) / n, 1),
                'sum_total_tokens': s_tok,
                'tokens_per_valid': round(s_tok / v, 1) if v else None,
                'mean_verifier_ms': round(sum(r['verifier_ms'] for r in rows) / n, 1),
            }

        all_runs = runs + codex_kept
        summary = {
            'G0_raw_files': summarize([r for r in all_runs if r['arm'] == 'G0_raw_files']),
            'G1_rdc_cegis': summarize([r for r in all_runs if r['arm'] == 'G1_rdc_cegis']),
        }
        OUT_JSON.write_text(json.dumps({'summary': summary, 'runs': all_runs}, indent=2) + '\n')
        print('\n=== LIVE 4-LAYER MULTI-FILE SUMMARY ===')
        print(json.dumps(summary, indent=2))
        print(f'Wrote {OUT_JSON}')
    finally:
        shutil.rmtree(parent_dir, ignore_errors=True)


if __name__ == '__main__':
    main()
