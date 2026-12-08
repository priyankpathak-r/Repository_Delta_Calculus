"""Option A Live Token-Savings Experiments (Zero API Keys; Local Claude Sonnet + Codex CLIs).

Runs three decisive, independently JVM-graded live experiments:
  1. Experiment A1 — CEGIS Witness Replay (`contract_mismatch` vs. Fixed Exact Z3 Witness):
     Replays 4 concrete buggy Turn-1 Java classes under old generic `'contract_mismatch'` feedback
     vs. our fixed `format_z3_blame()` (exact `z3_counterexample` + `ast_blame_span`), measuring
     exact tokens, repair turns, and independent compiled JVM pass rate.
  2. Experiment A2 — 3-Ticket Sequential Delta Reuse (`Delta_1 -> Delta_2 -> Delta_3`):
     Compares `Native_Sequential_Full` (full-file native edits across T1, T2, T3) against
     `RDC_TypedHoles_DeltaReuse` (T1 single-hole binding + DeltaStore register -> T2 compose-by-ref
     single-hole binding without resending T1 -> T3 Path 1 fully bound at 0 LLM tokens!) across
     BOTH `claude-sonnet-5-5` and `codex` (`gpt-6-astra`), reporting T1 first-use separately from
     T2 & T3 reuse, plus granular token breakdown (uncached_input / cache_create / cache_read /
     output / total / cost_usd) and independent compiled JVM verification on every ticket!
  3. Experiment A3 — Host-Overhead Probe:
     Measures the minimal CLI host-wrapper token overhead for Claude vs. Codex in the same session.

Writes reproducible results to:
  rdc_v14_artifacts/observed_option_a_live_token_experiments.json
"""
from __future__ import annotations
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(HERE))

from ff_ir_v2 import SymbolicJavaEvaluator, parse_java_files
from independent_jvm_oracle import evaluate_candidate_jvm
from run_gate5_interface_ablation import DSL_SYSTEM_PROMPT, extract_json_obj
from run_phase2_benchmark import (
    build_tasks,
    call_claude,
    call_codex,
    extract_java_code,
    format_z3_blame,
    verify_candidate_code,
)
from typed_holes_and_store import (
    DeltaStore,
    dispatch_partial_delta,
    fill_holes,
    synthesize_partial_delta,
)
from z3_verifier import Z3FFIRVerifier

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_option_a_live_token_experiments.json'

BINDING_SYSTEM_PROMPT = (
    'Output ONLY a minimal JSON object inside ```json ... ``` resolving the requested RDC typed hole(s). '
    'No Java code, no prose.'
)


# ---------------------------------------------------------------------------
# Independent compiled JVM oracle for Ticket 2 (Composed Delta1 ; Delta2)
# ---------------------------------------------------------------------------
def evaluate_t2_composed_jvm(code: str) -> dict:
    """Compile and execute Ticket 2 (`VisitPolicyService.updateVisit`) on OpenJDK 17
    testing all (init, rawPriority, urgencyReason) combinations + hidden open-row sentinel."""
    t0 = time.perf_counter()
    td = Path(tempfile.mkdtemp(prefix='rdc_optA_t2_jvm_'))
    try:
        (td / 'VisitPriority.java').write_text(
            'public enum VisitPriority {\n'
            '  NORMAL, URGENT;\n'
            '  public static VisitPriority parse(String raw) {\n'
            '    if (raw == null || raw.isBlank()) return null;\n'
            '    String n = raw.trim().toUpperCase();\n'
            '    if ("NORMAL".equals(n)) return NORMAL;\n'
            '    if ("URGENT".equals(n)) return URGENT;\n'
            '    throw new IllegalArgumentException("bad");\n'
            '  }\n'
            '}\n'
        )
        (td / 'Visit.java').write_text(
            'public class Visit {\n'
            '  private VisitPriority priority = VisitPriority.NORMAL;\n'
            '  private String urgencyReason;\n'
            '  private String hiddenRhoSentinel = "INIT";\n'
            '  public VisitPriority getPriority() { return priority; }\n'
            '  public void setPriority(VisitPriority p) { this.priority = p; }\n'
            '  public String getUrgencyReason() { return urgencyReason; }\n'
            '  public void setUrgencyReason(String r) { this.urgencyReason = r; }\n'
            '  public String getHiddenRhoSentinel() { return hiddenRhoSentinel; }\n'
            '  public void setHiddenRhoSentinel(String s) { this.hiddenRhoSentinel = s; }\n'
            '}\n'
        )
        (td / 'VisitPolicyService.java').write_text(code)
        (td / 'Runner.java').write_text(
            'public class Runner {\n'
            '  public static void main(String[] args) {\n'
            '    VisitPolicyService svc = new VisitPolicyService();\n'
            '    VisitPriority[] inits = {VisitPriority.NORMAL, VisitPriority.URGENT};\n'
            '    String[] raws = {null, "   ", "NORMAL", "URGENT"};\n'
            '    String[] reasons = {null, "   ", "acute triage"};\n'
            '    for (VisitPriority init : inits) {\n'
            '      for (String raw : raws) {\n'
            '        for (String r : reasons) {\n'
            '          Visit v = new Visit();\n'
            '          v.setPriority(init);\n'
            '          v.setUrgencyReason("PRIOR_R");\n'
            '          v.setHiddenRhoSentinel("RHO_" + init);\n'
            '          VisitPriority nextP = (raw == null || raw.isBlank()) ? init : VisitPriority.valueOf(raw);\n'
            '          boolean became = (init != VisitPriority.URGENT && nextP == VisitPriority.URGENT);\n'
            '          boolean blankR = (r == null || r.isBlank());\n'
            '          if (became && blankR) {\n'
            '            boolean threw = false;\n'
            '            try { svc.updateVisit(v, raw, r); } catch (IllegalArgumentException e) { threw = true; }\n'
            '            if (!threw) throw new AssertionError("Should reject unreasoned escalation");\n'
            '          } else {\n'
            '            Visit out = svc.updateVisit(v, raw, r);\n'
            '            if (out.getPriority() != nextP) throw new AssertionError("Wrong priority");\n'
            '            String expR = became ? r : "PRIOR_R";\n'
            '            if (!expR.equals(out.getUrgencyReason())) throw new AssertionError("Wrong reason");\n'
            '            if (!("RHO_" + init).equals(out.getHiddenRhoSentinel())) throw new AssertionError("Row clobber");\n'
            '          }\n'
            '        }\n'
            '      }\n'
            '    }\n'
            '    boolean threwBad = false;\n'
            '    try { svc.updateVisit(new Visit(), "BOGUS", "ok"); } catch (IllegalArgumentException e) { threwBad = true; }\n'
            '    if (!threwBad) throw new AssertionError("Accepted bogus priority");\n'
            '    System.out.println("T2_JVM_PASS");\n'
            '  }\n'
            '}\n'
        )
        c = subprocess.run(
            ['javac', 'VisitPriority.java', 'Visit.java', 'VisitPolicyService.java', 'Runner.java'],
            cwd=td, capture_output=True, text=True, timeout=20,
        )
        if c.returncode != 0:
            return {'jvm_pass': False, 'stage': 'javac_error', 'error': c.stderr[:250], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1)}
        r = subprocess.run(['java', '-cp', str(td), 'Runner'], cwd=td, capture_output=True, text=True, timeout=20)
        ok = r.returncode == 0 and 'T2_JVM_PASS' in r.stdout
        return {'jvm_pass': ok, 'stage': 'pass' if ok else 'runtime_fail', 'error': '' if ok else (r.stderr + r.stdout)[:250], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1)}
    finally:
        shutil.rmtree(td, ignore_errors=True)


# ---------------------------------------------------------------------------
# Experiment A1: Live CEGIS Witness Replay (Old 'contract_mismatch' vs. Fixed Z3 Witness)
# ---------------------------------------------------------------------------
def run_experiment_a1_witness_replay() -> dict:
    print('\n=== Experiment A1: Live CEGIS Witness Replay (`contract_mismatch` vs. Fixed Z3 Witness) ===')
    tasks = {t['id']: t for t in build_tasks()}

    seeds = [
        (
            'S1_caseB_reset_normal',
            tasks['petclinic_T1_visit_priority_enum'],
            'public class VisitPolicyService {\n'
            '  public Visit update(Visit existing, String rawPriority) {\n'
            '    VisitPriority p = VisitPriority.parse(rawPriority);\n'
            '    existing.setPriority(p != null ? p : VisitPriority.NORMAL);\n'
            '    return existing;\n'
            '  }\n'
            '}\n',
        ),
        (
            'S2_caseC_row_clobber',
            tasks['petclinic_T1_visit_priority_enum'],
            'public class VisitPolicyService {\n'
            '  public Visit update(Visit existing, String rawPriority) {\n'
            '    VisitPriority p = VisitPriority.parse(rawPriority);\n'
            '    Visit n = new Visit();\n'
            '    n.setPriority(p != null ? p : existing.getPriority());\n'
            '    return n;\n'
            '  }\n'
            '}\n',
        ),
        (
            'S3_bounds_missing_lower',
            tasks['petclinic_T2_owner_discount_bounds'],
            'public class OwnerDiscountService {\n'
            '  public Owner applyDiscount(Owner existing, int pct) {\n'
            '    if (pct > 50) throw new IllegalArgumentException("too high");\n'
            '    existing.setDiscountPct(pct);\n'
            '    return existing;\n'
            '  }\n'
            '}\n',
        ),
        (
            'S4_rbac_missing_admin_guard',
            tasks['petclinic_T3_pet_status_rbac'],
            'public class PetStatusService {\n'
            '  public Pet updateStatus(Pet existing, Role actorRole, String rawStatus) {\n'
            '    PetStatus s = PetStatus.parse(rawStatus);\n'
            '    existing.setStatus(s != null ? s : existing.getStatus());\n'
            '    return existing;\n'
            '  }\n'
            '}\n',
        ),
    ]

    results = []
    for arm in ('Old_Generic_Mismatch', 'Fixed_Z3_Witness'):
        for sid, task, buggy_code in seeds:
            ver0 = verify_candidate_code(task, buggy_code)
            assert ver0['outcome'] == 'reject', f'Seed {sid} must initially reject!'
            if arm == 'Old_Generic_Mismatch':
                blame_txt = json.dumps({
                    'stage': ver0['rejecting_stage'],
                    'target': f"{task['class_name']}.{task['method']}",
                    'violations': ['contract_mismatch'],
                }, indent=2)
            else:
                blame_txt = format_z3_blame(task, ver0)

            prompt = (
                f'Repair this Java class `{task["class_name"]}` (method `{task["method"]}`) so it passes verification.\n\n'
                f'Current buggy code:\n```java\n{buggy_code}```\n\n'
                f'Verifier rejection:\n```json\n{blame_txt}\n```\n'
                f'Output ONLY the repaired ```java ... ``` class.'
            )
            resp = call_claude(prompt)
            repaired_code = extract_java_code(resp['text'])
            ver1 = verify_candidate_code(task, repaired_code)
            jvm1 = evaluate_candidate_jvm(task['id'], task['class_name'], task['method'], repaired_code, has_tamper=False)
            ok = ver1['outcome'] == 'accept' and bool(jvm1['jvm_pass'])
            rec = {
                'arm': arm,
                'seed_id': sid,
                'task_id': task['id'],
                'rdc_accepted': ver1['outcome'] == 'accept',
                'jvm_pass': bool(jvm1['jvm_pass']),
                'repaired_turn1': ok,
                'uncached_input_tokens': resp['uncached_input_tokens'],
                'cache_creation_tokens': resp['cache_creation_tokens'],
                'cache_read_tokens': resp['cache_read_tokens'],
                'prompt_tokens': resp['prompt_tokens'],
                'output_tokens': resp['output_tokens'],
                'total_tokens': resp['total_tokens'],
                'cost_usd': resp['cost_usd'],
                'wall_ms': resp['wall_ms'],
            }
            results.append(rec)
            print(
                f'  [{arm:20s}] {sid:28s} | repaired={str(ok):5s} | '
                f'tok={rec["total_tokens"]:4d} (in={rec["prompt_tokens"]:4d}, out={rec["output_tokens"]:3d}) | ${rec["cost_usd"]:.5f}'
            )

    summary = {}
    for arm in ('Old_Generic_Mismatch', 'Fixed_Z3_Witness'):
        sub = [r for r in results if r['arm'] == arm]
        rep = sum(1 for r in sub if r['repaired_turn1'])
        tot = sum(r['total_tokens'] for r in sub)
        cost = round(sum(r['cost_usd'] or 0.0 for r in sub), 6)
        summary[arm] = {
            'seeds': len(sub),
            'turn1_repaired_jvm_valid': rep,
            'repair_rate_pct': round(100.0 * rep / len(sub), 1),
            'sum_total_tokens': tot,
            'sum_output_tokens': sum(r['output_tokens'] for r in sub),
            'tokens_per_repaired': round(tot / rep, 1) if rep else None,
            'sum_cost_usd': cost,
        }
    return {'summary': summary, 'runs': results}


# ---------------------------------------------------------------------------
# Experiment A2: Live 3-Ticket Sequential Delta Reuse (T1 -> T2 -> T3)
# ---------------------------------------------------------------------------
def run_experiment_a2_sequential_reuse() -> dict:
    print('\n=== Experiment A2: Live 3-Ticket Sequential Delta Reuse (Delta_1 -> Delta_2 -> Delta_3) ===')
    tasks = {t['id']: t for t in build_tasks()}
    t1_task = tasks['petclinic_T1_visit_priority_enum']
    t3_task = tasks['petclinic_T2_owner_discount_bounds']

    td = Path(tempfile.mkdtemp(prefix='rdc_optA_seq_'))
    try:
        (td / 'VisitPriority.java').write_text('public enum VisitPriority { NORMAL, URGENT; }\n')
        (td / 'VisitPolicyService.java').write_text(
            'public class VisitPolicyService {\n'
            '  // Primary update entrypoint used by web/API controllers\n'
            '  public Visit update(Visit existing, String rawPriority) { return existing; }\n'
            '  // Legacy batch import helper (do not use for interactive priority updates)\n'
            '  public Visit updateBatchImport(Visit existing, String rawPriority) { return existing; }\n'
            '}\n'
        )
        (td / 'OwnerDiscountService.java').write_text(
            'public class OwnerDiscountService {\n'
            '  public Owner applyDiscount(Owner existing, int pct) { return existing; }\n'
            '}\n'
        )
        raw_t1_context = (
            '=== VisitPriority.java ===\n'
            'public enum VisitPriority {\n'
            '  NORMAL, URGENT;\n'
            '  public static VisitPriority parse(String raw); // null/blank -> null; NORMAL/URGENT -> enum; else throws IllegalArgumentException\n'
            '}\n'
            '=== Visit.java ===\n'
            'public class Visit {\n'
            '  public VisitPriority getPriority();\n'
            '  public void setPriority(VisitPriority p);\n'
            '  public String getUrgencyReason();\n'
            '  public void setUrgencyReason(String r);\n'
            '  // plus unenumerated open-row fields (must be preserved by mutating existing in place)\n'
            '}\n'
            '=== VisitPolicyService.java ===\n' + (td / 'VisitPolicyService.java').read_text()
        )
        raw_t3_context = (
            '=== Owner.java ===\n'
            'public class Owner {\n'
            '  public int getDiscountPct();\n'
            '  public void setDiscountPct(int pct);\n'
            '  // plus unenumerated open-row fields (must be preserved by mutating existing in place)\n'
            '}\n'
            '=== OwnerDiscountService.java ===\n' + (td / 'OwnerDiscountService.java').read_text()
        )

        runs = []
        for model_name, call_fn in [('claude', call_claude), ('codex', call_codex)]:
            # ---------------- ARM 1: Native Sequential Full-Context ----------------
            # Ticket 1: Priority Update
            p_nat_t1 = (
                f'Repository context (do NOT redefine Visit or VisitPriority; reference them directly):\n{raw_t1_context}\n\n'
                'Ticket 1: Implement `VisitPolicyService.update(Visit existing, String rawPriority)` using '
                '`VisitPriority.parse(rawPriority)`. Omitted/blank keeps `existing.getPriority()`, invalid throws '
                '`IllegalArgumentException`, and existing row fields must be preserved (mutate `existing` in place).'
            )
            r1 = call_fn(p_nat_t1)
            c1 = extract_java_code(r1['text'])
            j1 = evaluate_candidate_jvm(t1_task['id'], t1_task['class_name'], t1_task['method'], c1, has_tamper=False)
            runs.append({
                'model': model_name, 'arm': 'Native_Sequential_Full', 'ticket': 'T1_priority_first_use',
                'path': 'NATIVE_FULL_CLASS', 'llm_calls': 1, 'jvm_pass': bool(j1['jvm_pass']),
                'uncached_input_tokens': r1['uncached_input_tokens'], 'cache_creation_tokens': r1['cache_creation_tokens'],
                'cache_read_tokens': r1['cache_read_tokens'], 'prompt_tokens': r1['prompt_tokens'],
                'output_tokens': r1['output_tokens'], 'total_tokens': r1['total_tokens'], 'cost_usd': r1['cost_usd'],
            })
            print(f'  [{model_name:6s} | Native] T1 valid={j1["jvm_pass"]} tok={r1["total_tokens"]:5d} (out={r1["output_tokens"]:3d})')

            # Ticket 2: Composed Urgency Reason on Escalation (must carry forward T1!)
            p_nat_t2 = (
                f'Repository context (after Ticket 1; do NOT redefine Visit or VisitPriority):\n```java\n{c1}\n```\n\n'
                'Ticket 2: Extend `VisitPolicyService` with `public Visit updateVisit(Visit existing, String rawPriority, String urgencyReason)` '
                'so Ticket 1 priority rules still hold (omitted/blank keeps old priority), AND require non-blank `urgencyReason` '
                '(throw `IllegalArgumentException`) ONLY when an existing visit strictly transitions from non-URGENT to URGENT '
                '(already-URGENT visits with omitted priority must NOT demand a reason and must keep existing urgencyReason). '
                'Preserve all other fields on `existing`.'
            )
            r2 = call_fn(p_nat_t2)
            c2 = extract_java_code(r2['text'])
            j2 = evaluate_t2_composed_jvm(c2)
            runs.append({
                'model': model_name, 'arm': 'Native_Sequential_Full', 'ticket': 'T2_urgency_reason_composed',
                'path': 'NATIVE_FULL_CLASS', 'llm_calls': 1, 'jvm_pass': bool(j2['jvm_pass']),
                'uncached_input_tokens': r2['uncached_input_tokens'], 'cache_creation_tokens': r2['cache_creation_tokens'],
                'cache_read_tokens': r2['cache_read_tokens'], 'prompt_tokens': r2['prompt_tokens'],
                'output_tokens': r2['output_tokens'], 'total_tokens': r2['total_tokens'], 'cost_usd': r2['cost_usd'],
            })
            print(f'  [{model_name:6s} | Native] T2 valid={j2["jvm_pass"]} tok={r2["total_tokens"]:5d} (out={r2["output_tokens"]:3d})')

            # Ticket 3: Numeric Bounds [0, 50]
            p_nat_t3 = (
                f'Repository context:\n{raw_t3_context}\n\n'
                'Ticket 3: Implement `OwnerDiscountService.applyDiscount(Owner existing, int pct)` accepting `0 <= pct <= 50`, '
                'throwing `IllegalArgumentException` otherwise, mutating `existing.setDiscountPct(pct)` in place.'
            )
            r3 = call_fn(p_nat_t3)
            c3 = extract_java_code(r3['text'])
            j3 = evaluate_candidate_jvm(t3_task['id'], t3_task['class_name'], t3_task['method'], c3, has_tamper=False)
            runs.append({
                'model': model_name, 'arm': 'Native_Sequential_Full', 'ticket': 'T3_discount_fully_bound',
                'path': 'NATIVE_FULL_CLASS', 'llm_calls': 1, 'jvm_pass': bool(j3['jvm_pass']),
                'uncached_input_tokens': r3['uncached_input_tokens'], 'cache_creation_tokens': r3['cache_creation_tokens'],
                'cache_read_tokens': r3['cache_read_tokens'], 'prompt_tokens': r3['prompt_tokens'],
                'output_tokens': r3['output_tokens'], 'total_tokens': r3['total_tokens'], 'cost_usd': r3['cost_usd'],
            })
            print(f'  [{model_name:6s} | Native] T3 valid={j3["jvm_pass"]} tok={r3["total_tokens"]:5d} (out={r3["output_tokens"]:3d})')

            # ---------------- ARM 2: RDC Typed Holes + DeltaStore Reuse ----------------
            store = DeltaStore(td / f'store_{model_name}.json')

            # Ticket 1 (First-use): Two candidate update* methods -> 1 typed hole (`method`) -> Path 2 minimal binding call!
            pd1 = synthesize_partial_delta(
                delta_id='D1_priority',
                op='bind_enum_update',
                target_class='VisitPolicyService',
                approved_req={'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'preserve_existing'},
                java_file=td / 'VisitPolicyService.java',
            )
            disp1 = dispatch_partial_delta(pd1)
            assert disp1['path'] == 'PATH_2_SINGLE_BINDING_CALL'
            prompt_h1 = (
                f'{disp1["minimal_binding_prompt"]}\n'
                'Candidate signatures in VisitPolicyService:\n'
                '- update: primary interactive web/API update handler\n'
                '- updateBatchImport: legacy batch import helper'
            )
            rb1 = call_fn(prompt_h1, system_prompt=BINDING_SYSTEM_PROMPT)
            ans1 = extract_json_obj(rb1['text']) or {}
            pd1_bound = fill_holes(pd1, ans1)
            mat1 = dispatch_partial_delta(pd1_bound)
            code1 = mat1['materialized_code']
            v1 = verify_candidate_code(t1_task, code1)
            jvm_r1 = evaluate_candidate_jvm(t1_task['id'], t1_task['class_name'], t1_task['method'], code1, has_tamper=False)
            # Register accepted D1_priority in revision-bound DeltaStore!
            store.register_accepted(
                delta_id='D1_priority', op='bind_enum_update', bindings=pd1_bound.bindings,
                authorized_paths=['VisitPolicyService.java'], repo_root=td,
                dep_rel_paths=['VisitPriority.java', 'VisitPolicyService.java'], repo_rev_sha='rev_A1',
            )
            runs.append({
                'model': model_name, 'arm': 'RDC_TypedHoles_DeltaReuse', 'ticket': 'T1_priority_first_use',
                'path': 'PATH_2_SINGLE_BINDING_CALL', 'llm_calls': 1,
                'rdc_accepted': v1['outcome'] == 'accept', 'jvm_pass': bool(jvm_r1['jvm_pass']),
                'uncached_input_tokens': rb1['uncached_input_tokens'], 'cache_creation_tokens': rb1['cache_creation_tokens'],
                'cache_read_tokens': rb1['cache_read_tokens'], 'prompt_tokens': rb1['prompt_tokens'],
                'output_tokens': rb1['output_tokens'], 'total_tokens': rb1['total_tokens'], 'cost_usd': rb1['cost_usd'],
            })
            print(f'  [{model_name:6s} | RDC-TH] T1 (Path 2 hole) valid={jvm_r1["jvm_pass"]} tok={rb1["total_tokens"]:5d} (out={rb1["output_tokens"]:3d})')

            # Ticket 2 (Reuse D1 by reference!): Controller looks up D1_priority from DeltaStore (0 code resent!),
            # asks model ONLY for T2's undecided `trigger_value` hole!
            pd2 = synthesize_partial_delta(
                delta_id='D2_urgency_reason',
                op='bind_escalation_reason',
                target_class='VisitPolicyService',
                approved_req={'method': 'updateVisit', 'entity': 'Visit', 'priority_field': 'priority', 'reason_field': 'urgencyReason'},
                parent_delta_refs=['D1_priority'],
            )
            # Restrict trigger_value candidates from D1's enum domain stored in DeltaStore
            for h in pd2.holes:
                if h.name == 'trigger_value':
                    h.candidates = ['NORMAL', 'URGENT']
            disp2 = dispatch_partial_delta(pd2)
            assert disp2['path'] == 'PATH_2_SINGLE_BINDING_CALL'
            prompt_h2 = (
                f'Layering on accepted delta ref `D1_priority` (controller carries forward priority omission rule automatically).\n'
                f'Ticket 2: Require non-blank `urgencyReason` only when a visit escalates to URGENT (not NORMAL).\n'
                f'{disp2["minimal_binding_prompt"]}'
            )
            rb2 = call_fn(prompt_h2, system_prompt=BINDING_SYSTEM_PROMPT)
            ans2 = extract_json_obj(rb2['text']) or {}
            pd2_bound = fill_holes(pd2, ans2)
            mat2 = dispatch_partial_delta(pd2_bound)
            code2 = mat2['materialized_code']
            store.register_accepted(
                delta_id='D2_urgency_reason', op='bind_escalation_reason', bindings=pd2_bound.bindings,
                authorized_paths=['VisitPolicyService.java'], repo_root=td,
                dep_rel_paths=['VisitPriority.java', 'VisitPolicyService.java'], repo_rev_sha='rev_A2',
            )
            composed = store.compose_by_ref('D1_priority', 'D2_urgency_reason', repo_root=td, mode='layer_transition')
            f2 = td / f'VisitPolicyService_t2_{model_name}.java'
            f2.write_text(code2)
            ast2 = parse_java_files([f2])
            ir2 = SymbolicJavaEvaluator(ast2['files'][0]['types'][0]).extract_method_ir(
                'updateVisit',
                param_roles={0: ('existing', 'Visit'), 1: ('input_priority', 'VisitPriority'), 2: ('urgencyReason', 'ReasonText')},
            )
            z3_2 = Z3FFIRVerifier(enum_defs=composed['enum_defs']).verify_contract(ir2, composed['z3_spec'])
            jvm_r2 = evaluate_t2_composed_jvm(code2)
            runs.append({
                'model': model_name, 'arm': 'RDC_TypedHoles_DeltaReuse', 'ticket': 'T2_urgency_reason_composed',
                'path': 'PATH_2_REF_REUSE_HOLE', 'llm_calls': 1,
                'rdc_accepted': z3_2['outcome'] == 'accept', 'jvm_pass': bool(jvm_r2['jvm_pass']),
                'uncached_input_tokens': rb2['uncached_input_tokens'], 'cache_creation_tokens': rb2['cache_creation_tokens'],
                'cache_read_tokens': rb2['cache_read_tokens'], 'prompt_tokens': rb2['prompt_tokens'],
                'output_tokens': rb2['output_tokens'], 'total_tokens': rb2['total_tokens'], 'cost_usd': rb2['cost_usd'],
            })
            print(f'  [{model_name:6s} | RDC-TH] T2 (Ref reuse)   valid={jvm_r2["jvm_pass"]} tok={rb2["total_tokens"]:5d} (out={rb2["output_tokens"]:3d})')

            # Ticket 3 (Fully bound -> Path 1 ZERO MODEL CALLS = 0 LLM tokens!)
            pd3 = synthesize_partial_delta(
                delta_id='D3_discount_bounds',
                op='bind_numeric_bounds',
                target_class='OwnerDiscountService',
                approved_req={'entity': 'Owner', 'field': 'discountPct', 'min': 0, 'max': 50},
                java_file=td / 'OwnerDiscountService.java',
                method_prefix='apply',
            )
            mat3 = dispatch_partial_delta(pd3)
            assert mat3['path'] == 'PATH_1_ZERO_MODEL_CALLS' and mat3['llm_tokens_used'] == 0
            code3 = mat3['materialized_code']
            v3 = verify_candidate_code(t3_task, code3)
            jvm_r3 = evaluate_candidate_jvm(t3_task['id'], t3_task['class_name'], t3_task['method'], code3, has_tamper=False)
            runs.append({
                'model': model_name, 'arm': 'RDC_TypedHoles_DeltaReuse', 'ticket': 'T3_discount_fully_bound',
                'path': 'PATH_1_ZERO_MODEL_CALLS', 'llm_calls': 0,
                'rdc_accepted': v3['outcome'] == 'accept', 'jvm_pass': bool(jvm_r3['jvm_pass']),
                'uncached_input_tokens': 0, 'cache_creation_tokens': 0, 'cache_read_tokens': 0,
                'prompt_tokens': 0, 'output_tokens': 0, 'total_tokens': 0, 'cost_usd': 0.0,
            })
            print(f'  [{model_name:6s} | RDC-TH] T3 (Path 1 0-LLM) valid={jvm_r3["jvm_pass"]} tok=    0 (out=  0)')

        # Summarize cleanly (overall, by model, AND T1 first-use vs T2+T3 reuse!)
        summary: dict = {'by_arm_and_model': {}, 'first_use_vs_reuse': {}}
        for arm in ('Native_Sequential_Full', 'RDC_TypedHoles_DeltaReuse'):
            for m in ('claude', 'codex'):
                sub = [r for r in runs if r['arm'] == arm and r['model'] == m]
                val = sum(1 for r in sub if r['jvm_pass'])
                tot = sum(r['total_tokens'] for r in sub)
                summary['by_arm_and_model'][f'{m}_{arm}'] = {
                    'tickets': len(sub),
                    'jvm_valid': val,
                    'llm_calls': sum(r['llm_calls'] for r in sub),
                    'sum_uncached_input': sum(r['uncached_input_tokens'] for r in sub),
                    'sum_cache_read': sum(r['cache_read_tokens'] for r in sub),
                    'sum_prompt_tokens': sum(r['prompt_tokens'] for r in sub),
                    'sum_output_tokens': sum(r['output_tokens'] for r in sub),
                    'sum_total_tokens': tot,
                    'tokens_per_valid': round(tot / val, 1) if val else None,
                    'sum_cost_usd': round(sum(r['cost_usd'] or 0.0 for r in sub), 6) if m == 'claude' else None,
                }
            t1_sub = [r for r in runs if r['arm'] == arm and r['ticket'] == 'T1_priority_first_use']
            t23_sub = [r for r in runs if r['arm'] == arm and r['ticket'] != 'T1_priority_first_use']
            summary['first_use_vs_reuse'][arm] = {
                'T1_first_use_total_tokens': sum(r['total_tokens'] for r in t1_sub),
                'T1_first_use_output_tokens': sum(r['output_tokens'] for r in t1_sub),
                'T2_T3_reuse_total_tokens': sum(r['total_tokens'] for r in t23_sub),
                'T2_T3_reuse_output_tokens': sum(r['output_tokens'] for r in t23_sub),
                'T2_T3_llm_calls': sum(r['llm_calls'] for r in t23_sub),
                'all_3_tickets_jvm_valid': sum(1 for r in runs if r['arm'] == arm and r['jvm_pass']),
                'all_3_tickets_total_tokens': sum(r['total_tokens'] for r in runs if r['arm'] == arm),
            }
        return {'summary': summary, 'runs': runs}
    finally:
        shutil.rmtree(td, ignore_errors=True)


# ---------------------------------------------------------------------------
# Experiment A3: Host-Overhead Minimal Probe
# ---------------------------------------------------------------------------
def run_experiment_a3_host_overhead() -> dict:
    print('\n=== Experiment A3: Minimal Host-Overhead Probe ===')
    out = {}
    for m, fn in [('claude', call_claude), ('codex', call_codex)]:
        r = fn('Reply OK', system_prompt='Reply OK.')
        out[m] = {
            'uncached_input_tokens': r['uncached_input_tokens'],
            'cache_creation_tokens': r['cache_creation_tokens'],
            'cache_read_tokens': r['cache_read_tokens'],
            'prompt_tokens': r['prompt_tokens'],
            'output_tokens': r['output_tokens'],
            'total_tokens': r['total_tokens'],
            'cost_usd': r['cost_usd'],
            'wall_ms': r['wall_ms'],
        }
        print(f'  [{m:6s} host floor] prompt={r["prompt_tokens"]:6d} (uncached={r["uncached_input_tokens"]}, cache_read={r["cache_read_tokens"]}) out={r["output_tokens"]}')
    return out


def main() -> None:
    a3 = run_experiment_a3_host_overhead()
    a1 = run_experiment_a1_witness_replay()
    a2 = run_experiment_a2_sequential_reuse()
    payload = {
        'benchmark': 'RDC v3.0 Option A Live Token-Savings & Witness-Repair Experiments',
        'experiment_a3_host_overhead': a3,
        'experiment_a1_witness_replay': a1,
        'experiment_a2_sequential_reuse': a2,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2) + '\n')
    print(f'\nWrote {OUT_JSON}')
    print('\n=== EXP A1 SUMMARY (Witness Replay) ===')
    print(json.dumps(a1['summary'], indent=2))
    print('\n=== EXP A2 SUMMARY (3-Ticket Sequential Reuse) ===')
    print(json.dumps(a2['summary'], indent=2))


if __name__ == '__main__':
    main()
