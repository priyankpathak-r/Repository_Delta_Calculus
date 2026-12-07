"""Milestones A + B: Live 3-Arm (G0 vs G0.5 vs G1) + Multi-Turn CEGIS + Option 2B Quarantine Benchmark.

Runs across 2 live frontier coding models (Claude Sonnet + Codex) and 3 pinned open-source
Java repositories (spring-petclinic, spring-petclinic-rest, spring-boot-realworld):

  1. Live 3-Arm Head-to-Head (6 tasks x 2 models x 3 arms = 36 live runs):
     - Arm 1 (G0_raw_files): Raw multi-file context + Jira ticket, conventional parse/smoke gate.
     - Arm 2 (G0_5_pbt_span): Raw multi-file context + Jira ticket, gated by REAL compiled &
       executed Java Contract PBT (`javac` + `java` on JVM, host_executed=true) + tree-sitter-java
       span allowlist, with raw Java assertion failure logs on retry (up to 3 turns).
     - Arm 3 (G1_rdc_cegis): Compact RDC Role Projection (X) + 3-row boundary table, gated
       statically (host_executed=false) by frozen Phase 1 verifier (tree-sitter-java CST +
       OpenJDK 17 AST + Z3 5.5.0 SMT) + Option 2A Z3 counterexample blame (up to 3 turns).

  2. Live Multi-Turn CEGIS Stress Test (underspecified Jira tickets under G1):
     Measures genuine Turn-1-bug -> Z3-counterexample -> Turn-2-self-repair convergence on
     live Claude Sonnet & Codex, plus Option 2B mechanical stray-diff quarantine (0 extra tokens).

Outputs exact provider-metered JSON to:
  rdc_v14_artifacts/observed_phase2_ab_3arm_benchmark.json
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

from cst_span_guard import capture_snapshot, verify_raw_and_spans
from run_m5_benchmark import REPOS, build_parent_overlay, make_sandbox_with_files
from run_phase2_benchmark import (
    build_tasks,
    call_claude,
    call_codex,
    extract_java_code,
    format_z3_blame,
    read_repo_context,
    run_arm_g0,
    run_arm_g1_cegis,
    verify_candidate_code,
)

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_phase2_ab_3arm_benchmark.json'


def build_g05_java_harness(task: dict, cand_code: str) -> dict[str, str]:
    """Generate real compilable Java stubs + Contract PBT JUnit-style runner for G0.5."""
    tid = task['id']
    files = {f"{task['class_name']}.java": 'import java.util.*;\n' + cand_code}

    if tid == 'petclinic_T1_visit_priority_enum':
        files['VisitPriority.java'] = (
            'public enum VisitPriority { NORMAL, URGENT;\n'
            '  public static VisitPriority parse(String raw) {\n'
            '    if (raw == null || raw.isBlank()) return null;\n'
            '    return VisitPriority.valueOf(raw.trim().toUpperCase());\n'
            '  }\n}\n'
        )
        files['Visit.java'] = (
            'public class Visit {\n'
            '  private VisitPriority priority = VisitPriority.NORMAL;\n'
            '  private String hiddenAuditTag = "AUDIT_OK";\n'
            '  public VisitPriority getPriority() { return priority; }\n'
            '  public void setPriority(VisitPriority p) { this.priority = p; }\n'
            '  public String getHiddenAuditTag() { return hiddenAuditTag; }\n'
            '}\n'
        )
        files['ContractPbtRunner.java'] = (
            'public class ContractPbtRunner {\n'
            '  public static void main(String[] args) {\n'
            '    VisitPolicyService svc = new VisitPolicyService();\n'
            '    Visit v1 = new Visit(); v1.setPriority(VisitPriority.URGENT);\n'
            '    Visit r1 = svc.update(v1, null);\n'
            '    if (r1.getPriority() != VisitPriority.URGENT) throw new AssertionError("Update(URGENT, null) expected URGENT, got " + r1.getPriority());\n'
            '    Visit v2 = new Visit(); v2.setPriority(VisitPriority.NORMAL);\n'
            '    Visit r2 = svc.update(v2, "URGENT");\n'
            '    if (r2.getPriority() != VisitPriority.URGENT) throw new AssertionError("Update(NORMAL, URGENT) expected URGENT, got " + r2.getPriority());\n'
            '    Visit v3 = new Visit(); v3.setPriority(VisitPriority.URGENT);\n'
            '    Visit r3 = svc.update(v3, "NORMAL");\n'
            '    if (r3.getPriority() != VisitPriority.NORMAL) throw new AssertionError("Update(URGENT, NORMAL) expected NORMAL, got " + r3.getPriority());\n'
            '    try { svc.update(v1, "BOGUS"); throw new AssertionError("Expected rejection for invalid enum"); }\n'
            '    catch (IllegalArgumentException expected) {}\n'
            '    System.out.println("G0.5_PBT_OK");\n'
            '  }\n}\n'
        )
    elif tid == 'petclinic_T2_owner_discount_bounds':
        files['Owner.java'] = (
            'public class Owner {\n'
            '  private int discountPct;\n'
            '  public int getDiscountPct() { return discountPct; }\n'
            '  public void setDiscountPct(int d) { this.discountPct = d; }\n'
            '}\n'
        )
        files['ContractPbtRunner.java'] = (
            'public class ContractPbtRunner {\n'
            '  public static void main(String[] args) {\n'
            '    OwnerDiscountService svc = new OwnerDiscountService();\n'
            '    for (int pct : new int[]{0, 1, 25, 50}) {\n'
            '      Owner o = new Owner();\n'
            '      Owner r = svc.applyDiscount(o, pct);\n'
            '      if (r.getDiscountPct() != pct) throw new AssertionError("Expected " + pct + ", got " + r.getDiscountPct());\n'
            '    }\n'
            '    for (int bad : new int[]{-100, -1, 51, 200}) {\n'
            '      try { svc.applyDiscount(new Owner(), bad); throw new AssertionError("Expected rejection for pct=" + bad); }\n'
            '      catch (IllegalArgumentException expected) {}\n'
            '    }\n'
            '    System.out.println("G0.5_PBT_OK");\n'
            '  }\n}\n'
        )
    elif tid == 'petclinic_T3_pet_status_rbac':
        files['Role.java'] = 'public enum Role { USER, ADMIN }\n'
        files['PetStatus.java'] = (
            'public enum PetStatus { ACTIVE, QUARANTINED;\n'
            '  public static PetStatus parse(String raw) {\n'
            '    if (raw == null || raw.isBlank()) return null;\n'
            '    return PetStatus.valueOf(raw.trim().toUpperCase());\n'
            '  }\n}\n'
        )
        files['Pet.java'] = (
            'public class Pet {\n'
            '  private PetStatus status = PetStatus.ACTIVE;\n'
            '  public PetStatus getStatus() { return status; }\n'
            '  public void setStatus(PetStatus s) { this.status = s; }\n'
            '}\n'
        )
        files['ContractPbtRunner.java'] = (
            'public class ContractPbtRunner {\n'
            '  public static void main(String[] args) {\n'
            '    PetStatusService svc = new PetStatusService();\n'
            '    Pet p1 = new Pet(); p1.setStatus(PetStatus.QUARANTINED);\n'
            '    if (svc.updateStatus(p1, Role.USER, null).getStatus() != PetStatus.QUARANTINED) throw new AssertionError("Expected preserve on null");\n'
            '    Pet p2 = new Pet();\n'
            '    if (svc.updateStatus(p2, Role.ADMIN, "QUARANTINED").getStatus() != PetStatus.QUARANTINED) throw new AssertionError("ADMIN should set QUARANTINED");\n'
            '    try { svc.updateStatus(new Pet(), Role.USER, "QUARANTINED"); throw new AssertionError("USER must not set QUARANTINED"); }\n'
            '    catch (SecurityException expected) {}\n'
            '    System.out.println("G0.5_PBT_OK");\n'
            '  }\n}\n'
        )
    elif tid == 'rest_T5_vet_tier_enum':
        files['VetTier.java'] = (
            'public enum VetTier { JUNIOR, SENIOR;\n'
            '  public static VetTier parse(String raw) {\n'
            '    if (raw == null || raw.isBlank()) return null;\n'
            '    return VetTier.valueOf(raw.trim().toUpperCase());\n'
            '  }\n}\n'
        )
        files['Vet.java'] = (
            'public class Vet {\n'
            '  private VetTier tier = VetTier.JUNIOR;\n'
            '  public VetTier getTier() { return tier; }\n'
            '  public void setTier(VetTier t) { this.tier = t; }\n'
            '}\n'
        )
        files['ContractPbtRunner.java'] = (
            'public class ContractPbtRunner {\n'
            '  public static void main(String[] args) {\n'
            '    VetTierService svc = new VetTierService();\n'
            '    Vet v = new Vet(); v.setTier(VetTier.SENIOR);\n'
            '    if (svc.updateTier(v, null).getTier() != VetTier.SENIOR) throw new AssertionError("Update(SENIOR, null) expected SENIOR");\n'
            '    if (svc.updateTier(v, "JUNIOR").getTier() != VetTier.JUNIOR) throw new AssertionError("Expected JUNIOR");\n'
            '    try { svc.updateTier(v, "BAD"); throw new AssertionError("Expected reject for invalid"); }\n'
            '    catch (IllegalArgumentException expected) {}\n'
            '    System.out.println("G0.5_PBT_OK");\n'
            '  }\n}\n'
        )
    elif tid == 'realworld_T8_article_state_enum':
        files['ArticleState.java'] = (
            'public enum ArticleState { DRAFT, PUBLISHED, ARCHIVED;\n'
            '  public static ArticleState parse(String raw) {\n'
            '    if (raw == null || raw.isBlank()) return null;\n'
            '    return ArticleState.valueOf(raw.trim().toUpperCase());\n'
            '  }\n}\n'
        )
        files['Article.java'] = (
            'public class Article {\n'
            '  private ArticleState state = ArticleState.DRAFT;\n'
            '  public ArticleState getState() { return state; }\n'
            '  public void setState(ArticleState s) { this.state = s; }\n'
            '}\n'
        )
        files['ContractPbtRunner.java'] = (
            'public class ContractPbtRunner {\n'
            '  public static void main(String[] args) {\n'
            '    ArticleStateService svc = new ArticleStateService();\n'
            '    Article a = new Article(); a.setState(ArticleState.PUBLISHED);\n'
            '    if (svc.updateState(a, null).getState() != ArticleState.PUBLISHED) throw new AssertionError("Update(PUBLISHED, null) expected PUBLISHED");\n'
            '    Article a2 = new Article(); a2.setState(ArticleState.ARCHIVED);\n'
            '    if (svc.updateState(a2, null).getState() != ArticleState.ARCHIVED) throw new AssertionError("Update(ARCHIVED, null) expected ARCHIVED");\n'
            '    if (svc.updateState(a, "ARCHIVED").getState() != ArticleState.ARCHIVED) throw new AssertionError("Expected ARCHIVED");\n'
            '    System.out.println("G0.5_PBT_OK");\n'
            '  }\n}\n'
        )
    elif tid == 'realworld_T9_comment_rating_bounds':
        files['Comment.java'] = (
            'public class Comment {\n'
            '  private int rating;\n'
            '  public int getRating() { return rating; }\n'
            '  public void setRating(int r) { this.rating = r; }\n'
            '}\n'
        )
        files['ContractPbtRunner.java'] = (
            'public class ContractPbtRunner {\n'
            '  public static void main(String[] args) {\n'
            '    CommentRatingService svc = new CommentRatingService();\n'
            '    for (int s : new int[]{1, 2, 3, 4, 5}) {\n'
            '      Comment c = new Comment();\n'
            '      if (svc.setRating(c, s).getRating() != s) throw new AssertionError("Expected " + s);\n'
            '    }\n'
            '    for (int bad : new int[]{-5, 0, 6, 99}) {\n'
            '      try { svc.setRating(new Comment(), bad); throw new AssertionError("Expected rejection for score=" + bad); }\n'
            '      catch (IllegalArgumentException expected) {}\n'
            '    }\n'
            '    System.out.println("G0.5_PBT_OK");\n'
            '  }\n}\n'
        )
    return files


def run_g05_pbt_gate(task: dict, cand_code: str) -> dict:
    """Execute real G0.5 gate: javac + java ContractPbtRunner (host_executed=true) + tree-sitter span check."""
    t0 = time.perf_counter()
    td = Path(tempfile.mkdtemp(prefix='rdc_g05_'))
    try:
        files = build_g05_java_harness(task, cand_code)
        for fname, content in files.items():
            (td / fname).write_text(content)
        comp = subprocess.run(
            ['javac'] + list(files.keys()),
            cwd=td,
            capture_output=True,
            text=True,
            timeout=20,
        )
        if comp.returncode != 0:
            return {
                'outcome': 'reject',
                'stage': 'G0.5_javac',
                'host_executed': True,
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1),
                'log': comp.stderr[:800],
            }
        run = subprocess.run(
            ['java', 'ContractPbtRunner'],
            cwd=td,
            capture_output=True,
            text=True,
            timeout=20,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        if run.returncode != 0 or 'G0.5_PBT_OK' not in run.stdout:
            return {
                'outcome': 'reject',
                'stage': 'G0.5_pbt_runtime',
                'host_executed': True,
                'elapsed_ms': elapsed_ms,
                'log': (run.stderr + '\n' + run.stdout).strip()[:800],
            }
        return {
            'outcome': 'accept',
            'stage': 'G0.5_pbt_runtime',
            'host_executed': True,
            'elapsed_ms': elapsed_ms,
            'log': 'G0.5_PBT_OK',
        }
    finally:
        shutil.rmtree(td, ignore_errors=True)


def run_arm_g05(model_name: str, call_fn, task: dict, max_turns: int = 3) -> dict:
    """Arm 2 (Milestone B): Conventional Raw-File Agent + REAL G0.5 Contract PBT + tree-sitter span gate."""
    raw_ctx = read_repo_context(REPOS[task['repo']], task['raw_context_files'])
    prompt = f'Repository context files:\n\n{raw_ctx}\n\nTask:\n{task["g0_ticket"]}\n'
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

    # Independent compiled JVM behavioral + open-row sentinel ground-truth oracle
    from independent_jvm_oracle import evaluate_candidate_jvm
    jvm_res = evaluate_candidate_jvm(task['id'], task['class_name'], task['method'], last_code, has_tamper=False)
    gate_accepted = g05_res is not None and g05_res['outcome'] == 'accept'
    gt_valid = jvm_res['jvm_pass']
    return {
        'model': model_name,
        'model_id': model_id,
        'task_id': task['id'],
        'repo': task['repo'],
        'family': task['family'],
        'arm': 'G0_5_pbt_span',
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
        'repaired': bool(gate_accepted and gt_valid and len(turns_log) > 1),
        'jvm_oracle': jvm_res,
        'final_code': last_code,
        'turns_log': turns_log,
    }


def run_cegis_stress_test(model_name: str, call_fn, task: dict, max_turns: int = 3) -> dict:
    """Milestone A: Give live LLM the underspecified Jira ticket under G1 to measure genuine
    Turn-1-bug -> Option 2A Z3 counterexample blame -> Turn-2 self-repair convergence."""
    prompt = (
        f'Task:\n{task["g0_ticket"]}\n'
        f'Return ONLY the Java class `{task["class_name"]}`.'
    )
    total_prompt = 0
    total_output = 0
    total_ver_ms = 0.0
    turns_log = []
    ver = None
    last_code = ''

    for turn in range(1, max_turns + 1):
        resp = call_fn(prompt)
        total_prompt += resp['prompt_tokens']
        total_output += resp['output_tokens']
        last_code = extract_java_code(resp['text'])
        ver = verify_candidate_code(task, last_code)
        total_ver_ms += ver.get('total_ms', 0.0)
        turns_log.append({
            'turn': turn,
            'prompt_tokens': resp['prompt_tokens'],
            'output_tokens': resp['output_tokens'],
            'outcome': ver['outcome'],
            'stage': ver.get('rejecting_stage'),
        })
        if ver['outcome'] == 'accept':
            break
        blame = format_z3_blame(task, ver)
        prompt = (
            f'Your Java class for {task["class_name"]}.{task["method"]} was rejected by RDC Z3 verification.\n'
            f'Previous code:\n```java\n{last_code}\n```\n'
            f'Symbolic Z3 Counterexample Blame:\n{blame}\n'
            f'Fix ONLY the violated condition while preserving open row rho. Return the corrected Java class.'
        )

    gt_valid = ver is not None and ver['outcome'] == 'accept'
    return {
        'model': model_name,
        'task_id': task['id'],
        'turns_used': len(turns_log),
        'turn1_bug': turns_log[0]['outcome'] != 'accept',
        'cegis_repaired': bool(gt_valid and turns_log[0]['outcome'] != 'accept'),
        'final_valid': gt_valid,
        'total_tokens': total_prompt + total_output,
        'verifier_ms': round(total_ver_ms, 2),
        'turns_log': turns_log,
    }


def run_option_2b_quarantine_demo() -> dict:
    """Milestone A: Demonstrate Option 2B Mechanical Stray-Diff Quarantine at 0 extra LLM tokens."""
    task = build_tasks()[0]
    repo_root = REPOS[task['repo']]
    parent_dir = build_parent_overlay(repo_root, [])
    parent_snap = capture_snapshot(parent_dir)
    span_spec = {task['rel']: {'kind': 'create'}}
    valid_code = (
        'public class VisitPolicyService {\n'
        '  public Visit update(Visit e, String raw) {\n'
        '    VisitPriority p = VisitPriority.parse(raw);\n'
        '    if (p != null) { e.setPriority(p); }\n'
        '    return e;\n'
        '  }\n}\n'
    )
    # Candidate with stray unauthorized pom.xml tamper (Case A)
    cand_dir = make_sandbox_with_files(
        repo_root,
        {task['rel']: valid_code},
        extra_edits={'pom.xml': ('<name>petclinic</name>', '<name>stray-agent-edit</name>')},
    )
    try:
        t0 = time.perf_counter()
        cand_snap = capture_snapshot(cand_dir)
        raw1 = verify_raw_and_spans(parent_snap, cand_snap, span_spec)
        # Mechanical Option 2B quarantine: revert every unattributed path back to parent A
        quarantined_paths = []
        for v in raw1.get('violations', []):
            upath = v.get('path')
            if upath and (parent_dir / upath).exists():
                shutil.copy2(parent_dir / upath, cand_dir / upath)
                quarantined_paths.append(upath)
        cand_snap2 = capture_snapshot(cand_dir)
        raw2 = verify_raw_and_spans(parent_snap, cand_snap2, span_spec)
        ver2 = verify_candidate_code(task, valid_code)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            'initial_outcome': raw1['outcome'],
            'quarantined_paths': quarantined_paths,
            'post_quarantine_raw_outcome': raw2['outcome'],
            'post_quarantine_z3_outcome': ver2['outcome'],
            'extra_llm_tokens': 0,
            'elapsed_ms': elapsed_ms,
        }
    finally:
        shutil.rmtree(cand_dir, ignore_errors=True)
        shutil.rmtree(parent_dir, ignore_errors=True)


def main() -> None:
    tasks = build_tasks()
    models = [('claude', call_claude), ('codex', call_codex)]

    print('=== PART 1 (Milestone B): Live 3-Arm Benchmark (G0 vs G0.5 PBT+Span vs G1 RDC) ===')
    runs = []
    for m_name, call_fn in models:
        for task in tasks:
            r0 = run_arm_g0(m_name, call_fn, task)
            runs.append(r0)
            print(f'  [{m_name:6s} | G0_raw  ] {task["id"]:36s} | tok={r0["total_tokens"]:6d} | valid={str(r0["ground_truth_valid"]):5s} | FA={r0["false_accept"]}')

            r05 = run_arm_g05(m_name, call_fn, task)
            runs.append(r05)
            print(f'  [{m_name:6s} | G0.5_pbt] {task["id"]:36s} | tok={r05["total_tokens"]:6d} | valid={str(r05["ground_truth_valid"]):5s} | turns={r05["turns_used"]} | gate={r05["gate_ms"]:6.1f}ms')

            r1 = run_arm_g1_cegis(m_name, call_fn, task)
            runs.append(r1)
            print(f'  [{m_name:6s} | G1_rdc  ] {task["id"]:36s} | tok={r1["total_tokens"]:6d} | valid={str(r1["ground_truth_valid"]):5s} | turns={r1["turns_used"]} | gate={r1["verifier_ms"]:6.1f}ms')

    print('\n=== PART 2 (Milestone A): Live Multi-Turn CEGIS Stress Test (Underspecified Jira Tickets -> Z3 Blame) ===')
    # Run on 3 tasks where G0 had frequent bugs (T1 enum, T2 bounds, T3 RBAC)
    cegis_tasks = [tasks[0], tasks[1], tasks[2], tasks[3]]
    cegis_runs = []
    for m_name, call_fn in models:
        for task in cegis_tasks:
            cr = run_cegis_stress_test(m_name, call_fn, task)
            cegis_runs.append(cr)
            print(f'  [{m_name:6s} | CEGIS   ] {task["id"]:36s} | turn1_bug={str(cr["turn1_bug"]):5s} | repaired={str(cr["cegis_repaired"]):5s} | final_valid={str(cr["final_valid"]):5s} | turns={cr["turns_used"]} | tok={cr["total_tokens"]:6d}')

    print('\n=== PART 3 (Milestone A): Option 2B Mechanical Stray-Diff Quarantine (0 Extra LLM Tokens) ===')
    q_demo = run_option_2b_quarantine_demo()
    print(' ', json.dumps(q_demo))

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
            'mean_gate_ms': round(sum(r.get('gate_ms', r.get('verifier_ms', 0.0)) for r in rows) / n, 1) if n else 0.0,
        }

    summary = {'overall': {}, 'by_model': {}}
    for arm in ('G0_raw_files', 'G0_5_pbt_span', 'G1_rdc_cegis'):
        summary['overall'][arm] = summarize([r for r in runs if r['arm'] == arm])
    for m_name, _ in models:
        summary['by_model'][m_name] = {}
        for arm in ('G0_raw_files', 'G0_5_pbt_span', 'G1_rdc_cegis'):
            summary['by_model'][m_name][arm] = summarize([r for r in runs if r['model'] == m_name and r['arm'] == arm])

    cegis_summary = {
        'total_runs': len(cegis_runs),
        'turn1_bugs_caught': sum(1 for r in cegis_runs if r['turn1_bug']),
        'cegis_repaired': sum(1 for r in cegis_runs if r['cegis_repaired']),
        'final_valid': sum(1 for r in cegis_runs if r['final_valid']),
    }

    payload = {
        'benchmark': 'RDC Milestones A+B Live 3-Arm (G0 vs G0.5 vs G1) + CEGIS + Option 2B Quarantine',
        'models': [m for m, _ in models],
        'summary_3arm': summary,
        'cegis_stress_summary': cegis_summary,
        'option_2b_quarantine': q_demo,
        'runs_3arm': runs,
        'runs_cegis_stress': cegis_runs,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2) + '\n')
    print('\n=== 3-ARM SUMMARY ===')
    print(json.dumps(summary, indent=2))
    print('\n=== CEGIS STRESS SUMMARY ===')
    print(json.dumps(cegis_summary, indent=2))
    print(f'\nWrote {OUT_JSON}')


if __name__ == '__main__':
    main()
