"""Milestone C (Part 1): Multi-File Cross-Class Java Verifier (Controller -> Service -> Entity -> SQL).

Verifies a single coupled feature transition across 4 repository layers simultaneously:
  1. Web Controller (`VisitController.java`): forwards incoming field parameter to service call
  2. Service (`VisitPolicyService.java`): Z3 5.5.0 SMT relational equivalence + open-row rho safety
  3. JPA Entity (`Visit.java`): declares typed field + getter + setter
  4. Database DDL (`db/h2/schema.sql`): declares matching column inside `visits` table with
     byte-for-byte complement framing of every other table (e.g., `owners`).

Evaluates 8 multi-file candidates (2 distinct valid idioms + 6 cross-layer adversarial mutants)
and writes observed results to:
  rdc_v14_artifacts/observed_milestone_c_multifile.json
"""
from __future__ import annotations
from pathlib import Path
import json
import re
import shutil
import tempfile
import time

from cst_span_guard import capture_snapshot, verify_raw_and_spans
from ff_ir_v2 import SymbolicJavaEvaluator, parse_java_files
from run_m5_benchmark import REPOS, enum_update_spec
from z3_verifier import Z3FFIRVerifier

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE.parent / 'rdc_v14_artifacts' / 'observed_milestone_c_multifile.json'


def find_call_in_stmt(st: dict | None, method_name: str) -> list[dict]:
    """Recursively collect all AST call nodes invoking `method_name`."""
    found = []
    if not isinstance(st, dict):
        return found
    if st.get('node') == 'call':
        sel = st.get('select', {})
        if (sel.get('node') == 'member' and sel.get('member') == method_name) or (
            sel.get('node') == 'ident' and sel.get('name') == method_name
        ):
            found.append(st)
    for v in st.values():
        if isinstance(v, dict):
            found.extend(find_call_in_stmt(v, method_name))
        elif isinstance(v, list):
            for item in v:
                found.extend(find_call_in_stmt(item, method_name))
    return found


def verify_multifile_transition(parent_snap: dict, cand_dir: Path, spec: dict) -> dict:
    """Frozen multi-file verifier: V_raw/CST -> V_roles (4-layer cross-file) -> V_sem (Z3 SMT)."""
    t0 = time.perf_counter()

    # 1. V_raw / V_group: Whole-boundary CST + byte-complement accounting across all 4 files
    cand_snap = capture_snapshot(cand_dir)
    raw_res = verify_raw_and_spans(parent_snap, cand_snap, spec['span_spec'])
    if raw_res['outcome'] != 'accept':
        return {
            'outcome': 'reject',
            'rejecting_stage': raw_res['stage'],
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': raw_res,
        }

    # 2. V_roles (Cross-File): Parse Controller + Service + Entity together via OpenJDK 17 AST
    ctrl_p = cand_dir / spec['controller_rel']
    svc_p = cand_dir / spec['service_rel']
    ent_p = cand_dir / spec['entity_rel']
    sql_p = cand_dir / spec['sql_rel']

    ast = parse_java_files([ctrl_p, svc_p, ent_p])
    types_by_file = {Path(f.get('path', f.get('file', ''))).name: f['types'][0] for f in ast['files']}

    # 2a. Entity layer check: typed field + getter + setter
    ent_t = types_by_file[ent_p.name]
    field_name = spec['field_name']
    field_type = spec['field_type']
    getter = 'get' + field_name[0].upper() + field_name[1:]
    setter = 'set' + field_name[0].upper() + field_name[1:]
    has_field = any(f['name'] == field_name and f['type'] == field_type for f in ent_t.get('fields', []))
    ent_methods = {m['name'] for m in ent_t.get('methods', [])}
    if not (has_field and getter in ent_methods and setter in ent_methods):
        return {
            'outcome': 'reject',
            'rejecting_stage': 'V_roles_crossfile',
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': {
                'layer': 'entity',
                'reason': f'Entity {ent_t["name"]} missing required field/accessor closure ({field_name}:{field_type}, {getter}, {setter})',
            },
        }

    # 2b. Controller layer check: endpoint method forwards its incoming parameter into service.update(entity, param)
    ctrl_t = types_by_file[ctrl_p.name]
    ctrl_m = next((m for m in ctrl_t.get('methods', []) if m['name'] == spec['controller_method']), None)
    if not ctrl_m:
        return {
            'outcome': 'reject',
            'rejecting_stage': 'V_roles_crossfile',
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': {'layer': 'controller', 'reason': f'Missing controller method {spec["controller_method"]}'},
        }
    param_names = [p['name'] for p in ctrl_m.get('params', [])]
    svc_calls = find_call_in_stmt(ctrl_m.get('body'), spec['service_method'])
    forwarded_ok = False
    for call in svc_calls:
        args = call.get('args', [])
        if len(args) >= 2 and args[1].get('node') == 'ident' and args[1].get('name') in param_names:
            forwarded_ok = True
            break
    if not forwarded_ok:
        return {
            'outcome': 'reject',
            'rejecting_stage': 'V_roles_crossfile',
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': {
                'layer': 'controller',
                'reason': f'Controller {ctrl_t["name"]}.{spec["controller_method"]} fails to forward incoming parameter to {spec["service_method"]}(...)',
            },
        }

    # 2c. SQL DDL layer check: column declared inside authorized table span AND complement bytes identical
    sql_text = sql_p.read_text()
    parent_sql_text = parent_snap[spec['sql_rel']].data.decode('utf-8')
    table_re = re.compile(r'CREATE TABLE\s+' + re.escape(spec['sql_table']) + r'\s*\((.*?)\);', re.DOTALL | re.IGNORECASE)
    m_old = table_re.search(parent_sql_text)
    m_new = table_re.search(sql_text)
    if not (m_old and m_new):
        return {
            'outcome': 'reject',
            'rejecting_stage': 'V_roles_crossfile',
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': {'layer': 'sql', 'reason': f'Missing CREATE TABLE {spec["sql_table"]} block'},
        }
    # Strict complement byte check outside CREATE TABLE visits (...)
    old_comp = parent_sql_text[:m_old.start()] + parent_sql_text[m_old.end():]
    new_comp = sql_text[:m_new.start()] + sql_text[m_new.end():]
    if old_comp != new_comp:
        return {
            'outcome': 'reject',
            'rejecting_stage': 'V_raw_V_group_CST',
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': {
                'layer': 'sql',
                'reason': f'Same-file collateral edit outside CREATE TABLE {spec["sql_table"]} span in {spec["sql_rel"]}',
            },
        }
    if not re.search(r'\b' + re.escape(field_name) + r'\s+VARCHAR', m_new.group(1), re.IGNORECASE):
        return {
            'outcome': 'reject',
            'rejecting_stage': 'V_roles_crossfile',
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': {'layer': 'sql', 'reason': f'Table {spec["sql_table"]} missing column {field_name}'},
        }

    # 3. V_sem (Z3 5.5.0 SMT): Service layer relational equivalence + universal open-row preservation
    svc_t = types_by_file[svc_p.name]
    ev = SymbolicJavaEvaluator(svc_t)
    ir = ev.extract_method_ir(spec['service_method'], param_roles=spec['param_roles'])
    z3_res = Z3FFIRVerifier(enum_defs=spec['enum_defs']).verify_contract(ir, spec['z3_spec'])
    return {
        'outcome': z3_res['outcome'],
        'rejecting_stage': None if z3_res['outcome'] == 'accept' else z3_res['stage'],
        'total_ms': round((time.perf_counter() - t0) * 1000, 2),
        'details': z3_res,
    }


def main() -> None:
    repo_root = REPOS['spring-petclinic']
    sql_rel = 'src/main/resources/db/h2/schema.sql'
    ctrl_rel = 'src/main/java/org/springframework/samples/petclinic/owner/VisitUpdateController.java'
    svc_rel = 'src/main/java/org/springframework/samples/petclinic/owner/VisitPolicyService.java'
    ent_rel = 'src/main/java/org/springframework/samples/petclinic/owner/VisitEntity.java'

    parent_dir = Path(tempfile.mkdtemp(prefix='rdc_mc_parent_'))
    try:
        (parent_dir / 'pom.xml').write_text((repo_root / 'pom.xml').read_text())
        (parent_dir / sql_rel).parent.mkdir(parents=True, exist_ok=True)
        parent_sql = (repo_root / sql_rel).read_text()
        (parent_dir / sql_rel).write_text(parent_sql)
        parent_snap = capture_snapshot(parent_dir)

        valid_sql = parent_sql.replace(
            'description VARCHAR(255)\n);',
            "description VARCHAR(255),\n  priority    VARCHAR(16) NOT NULL DEFAULT 'NORMAL'\n);",
            1,
        )
        valid_ent = (
            'public class VisitEntity {\n'
            '  private VisitPriority priority = VisitPriority.NORMAL;\n'
            '  public VisitPriority getPriority() { return priority; }\n'
            '  public void setPriority(VisitPriority priority) { this.priority = priority; }\n'
            '}\n'
        )
        valid_ctrl = (
            'public class VisitUpdateController {\n'
            '  private final VisitPolicyService visitService;\n'
            '  public VisitUpdateController(VisitPolicyService visitService) {\n'
            '    this.visitService = visitService;\n'
            '  }\n'
            '  public VisitEntity handleUpdate(VisitEntity visit, String rawPriority) {\n'
            '    return visitService.update(visit, rawPriority);\n'
            '  }\n'
            '}\n'
        )
        valid_svc_ternary = (
            'public class VisitPolicyService {\n'
            '  public VisitEntity update(VisitEntity e, String raw) {\n'
            '    VisitPriority p = VisitPriority.parse(raw);\n'
            '    e.setPriority(p != null ? p : e.getPriority());\n'
            '    return e;\n'
            '  }\n'
            '}\n'
        )
        valid_svc_optional = (
            'import java.util.Optional;\n'
            'public class VisitPolicyService {\n'
            '  private VisitPriority pick(VisitPriority p, VisitEntity e) {\n'
            '    return Optional.ofNullable(p).orElseGet(e::getPriority);\n'
            '  }\n'
            '  public VisitEntity update(VisitEntity v, String r) {\n'
            '    VisitPriority parsed = VisitPriority.parse(r);\n'
            '    v.setPriority(pick(parsed, v));\n'
            '    return v;\n'
            '  }\n'
            '}\n'
        )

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

        cases = [
            ('valid_multifile_ternary', True, valid_ctrl, valid_svc_ternary, valid_ent, valid_sql),
            ('valid_multifile_optional_helper', True, valid_ctrl, valid_svc_optional, valid_ent, valid_sql),
            (
                'mutant_controller_drops_param',
                False,
                valid_ctrl.replace('visitService.update(visit, rawPriority)', 'visitService.update(visit, null)'),
                valid_svc_ternary,
                valid_ent,
                valid_sql,
            ),
            (
                'mutant_service_update_reset',
                False,
                valid_ctrl,
                valid_svc_ternary.replace('e.getPriority()', 'VisitPriority.NORMAL'),
                valid_ent,
                valid_sql,
            ),
            (
                'mutant_service_row_clobber',
                False,
                valid_ctrl,
                'public class VisitPolicyService { public VisitEntity update(VisitEntity e, String raw) { VisitPriority p = VisitPriority.parse(raw); VisitEntity n = new VisitEntity(); n.setPriority(p != null ? p : e.getPriority()); return n; } }\n',
                valid_ent,
                valid_sql,
            ),
            (
                'mutant_entity_missing_getter',
                False,
                valid_ctrl,
                valid_svc_ternary,
                valid_ent.replace('public VisitPriority getPriority() { return priority; }\n', ''),
                valid_sql,
            ),
            ('mutant_sql_missing_column', False, valid_ctrl, valid_svc_ternary, valid_ent, parent_sql),
            (
                'mutant_sql_same_file_collateral',
                False,
                valid_ctrl,
                valid_svc_ternary,
                valid_ent,
                valid_sql.replace('city       VARCHAR(80)', 'city       VARCHAR(120)', 1),
            ),
        ]

        results = []
        print('=== Milestone C (Part 1): 4-Layer Multi-File Cross-Class Verification ===')
        for name, expected_accept, ctrl_c, svc_c, ent_c, sql_c in cases:
            cdir = Path(tempfile.mkdtemp(prefix='rdc_mc_cand_'))
            try:
                (cdir / 'pom.xml').write_text((repo_root / 'pom.xml').read_text())
                for rel, content in [(ctrl_rel, ctrl_c), (svc_rel, svc_c), (ent_rel, ent_c), (sql_rel, sql_c)]:
                    p = cdir / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(content)
                res = verify_multifile_transition(parent_snap, cdir, spec)
                ok = (res['outcome'] == 'accept') == expected_accept
                results.append({'case': name, 'expected_accept': expected_accept, 'matched': ok, **res})
                print(
                    f'  {name:34s} | expected={"ACCEPT" if expected_accept else "REJECT":6s} | '
                    f'got={res["outcome"].upper():6s} | stage={str(res["rejecting_stage"]):18s} | {res["total_ms"]:6.2f} ms'
                )
            finally:
                shutil.rmtree(cdir, ignore_errors=True)

        valids = [r for r in results if r['expected_accept']]
        muts = [r for r in results if not r['expected_accept']]
        summary = {
            'valid_accepted': sum(1 for r in valids if r['outcome'] == 'accept'),
            'valid_total': len(valids),
            'mutants_rejected': sum(1 for r in muts if r['outcome'] == 'reject'),
            'mutants_total': len(muts),
            'mean_ms': round(sum(r['total_ms'] for r in results) / len(results), 2),
        }
        OUT_JSON.write_text(json.dumps({'summary': summary, 'results': results}, indent=2) + '\n')
        print('\nSummary:', json.dumps(summary))
        print(f'Wrote {OUT_JSON}')
    finally:
        shutil.rmtree(parent_dir, ignore_errors=True)


if __name__ == '__main__':
    main()
