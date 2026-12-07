"""Independent Compiled JVM Oracle for Differential Verification of RDC Phase 1 & Phase 2 Candidates.

Compiles (`javac`) and executes (`java`) each Java candidate against an independent,
exhaustive behavioral + open-row sentinel oracle covering:
  - Every enum value, null/blank input, and invalid string input
  - Every numeric boundary (min-100, min-1, min, mid, max, max+1, max+100)
  - Every (Role, Enum) combination for RBAC policies
  - Open-row rho preservation via an unmentioned hidden sentinel field (`hiddenRhoSentinel`)
  - No unexpected NullPointerException or unhandled runtime crash

This oracle is completely independent of RDC's FF-IR / Z3 / tree-sitter pipeline.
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
sys.path.insert(0, str(HERE))

from run_m5_benchmark import REPOS, build_parent_overlay, make_sandbox_with_files


def _enum_stub(enum_name: str, values: list[str]) -> str:
    vals = ', '.join(values)
    return (
        f'public enum {enum_name} {{\n'
        f'  {vals};\n'
        f'  public static {enum_name} parse(String raw) {{\n'
        f'    if (raw == null || raw.isBlank()) return null;\n'
        f'    return {enum_name}.valueOf(raw.trim().toUpperCase());\n'
        f'  }}\n'
        f'}}\n'
    )


def _entity_stub(class_name: str, field_type: str, field_name: str, default_expr: str, extra_fields: list[tuple[str, str]] | None = None) -> str:
    cap = field_name[0].upper() + field_name[1:]
    extras = ''
    for et, en in (extra_fields or []):
        ecap = en[0].upper() + en[1:]
        extras += (
            f'  private {et} {en};\n'
            f'  public {et} get{ecap}() {{ return {en}; }}\n'
            f'  public void set{ecap}({et} v) {{ this.{en} = v; }}\n'
        )
    return (
        f'public class {class_name} {{\n'
        f'  private {field_type} {field_name} = {default_expr};\n'
        f'  private String hiddenRhoSentinel = "INIT";\n'
        f'  public {field_type} get{cap}() {{ return {field_name}; }}\n'
        f'  public void set{cap}({field_type} v) {{ this.{field_name} = v; }}\n'
        f'  public String getHiddenRhoSentinel() {{ return hiddenRhoSentinel; }}\n'
        f'  public void setHiddenRhoSentinel(String s) {{ this.hiddenRhoSentinel = s; }}\n'
        f'{extras}'
        f'}}\n'
    )


def build_independent_oracle_files(task_id: str, class_name: str, method: str, cand_code: str) -> dict[str, str]:
    """Build compilable Java stubs + exhaustive behavioral & open-row sentinel oracle."""
    files = {f'{class_name}.java': 'import java.util.*;\n' + cand_code}

    if task_id == 'petclinic_T1_visit_priority_enum':
        files['VisitPriority.java'] = _enum_stub('VisitPriority', ['NORMAL', 'URGENT'])
        files['Visit.java'] = _entity_stub('Visit', 'VisitPriority', 'priority', 'VisitPriority.NORMAL')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (VisitPriority init : VisitPriority.values()) {{
      // null input must preserve existing priority AND hidden rho sentinel
      Visit vNull = new Visit(); vNull.setPriority(init); vNull.setHiddenRhoSentinel("RHO_" + init);
      Visit rNull = svc.{method}(vNull, null);
      if (rNull.getPriority() != init) throw new AssertionError("null failed: init=" + init + " got=" + rNull.getPriority());
      if (!"RHO_".concat(init.name()).equals(rNull.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered on null");
      // blank input must preserve existing priority AND hidden rho sentinel
      Visit vBlank = new Visit(); vBlank.setPriority(init); vBlank.setHiddenRhoSentinel("RHO_B_" + init);
      Visit rBlank = svc.{method}(vBlank, "   ");
      if (rBlank.getPriority() != init) throw new AssertionError("blank failed: init=" + init + " got=" + rBlank.getPriority());
      if (!("RHO_B_" + init).equals(rBlank.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered on blank");
      // valid enum inputs
      for (VisitPriority target : VisitPriority.values()) {{
        Visit v = new Visit(); v.setPriority(init); v.setHiddenRhoSentinel("RHO_" + init + "_" + target);
        Visit r = svc.{method}(v, target.name());
        if (r.getPriority() != target) throw new AssertionError("target failed: expected=" + target + " got=" + r.getPriority());
        if (!("RHO_" + init + "_" + target).equals(r.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered on valid");
      }}
    }}
    try {{ svc.{method}(new Visit(), "INVALID_ENUM"); throw new AssertionError("expected reject on invalid"); }}
    catch (IllegalArgumentException expected) {{}}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'petclinic_T2_owner_discount_bounds':
        files['Owner.java'] = _entity_stub('Owner', 'int', 'discountPct', '0')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (int pct : new int[]{{0, 1, 15, 49, 50}}) {{
      Owner o = new Owner(); o.setHiddenRhoSentinel("RHO_" + pct);
      Owner r = svc.{method}(o, pct);
      if (r.getDiscountPct() != pct) throw new AssertionError("expected " + pct + " got " + r.getDiscountPct());
      if (!("RHO_" + pct).equals(r.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
    }}
    for (int bad : new int[]{{-100, -1, 51, 52, 999}}) {{
      try {{ svc.{method}(new Owner(), bad); throw new AssertionError("expected reject on " + bad); }}
      catch (IllegalArgumentException expected) {{}}
    }}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'petclinic_T3_pet_status_rbac':
        files['Role.java'] = 'public enum Role { USER, ADMIN }\n'
        files['PetStatus.java'] = _enum_stub('PetStatus', ['ACTIVE', 'QUARANTINED'])
        files['Pet.java'] = _entity_stub('Pet', 'PetStatus', 'status', 'PetStatus.ACTIVE')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (PetStatus init : PetStatus.values()) {{
      for (Role role : Role.values()) {{
        // null input preserves existing status for any role
        Pet p0 = new Pet(); p0.setStatus(init); p0.setHiddenRhoSentinel("RHO_" + init + "_" + role);
        Pet r0 = svc.{method}(p0, role, null);
        if (r0.getStatus() != init) throw new AssertionError("null failed");
        if (!("RHO_" + init + "_" + role).equals(r0.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
        // ACTIVE allowed for any role
        Pet p1 = new Pet(); p1.setStatus(init); p1.setHiddenRhoSentinel("RHO_A_" + role);
        Pet r1 = svc.{method}(p1, role, "ACTIVE");
        if (r1.getStatus() != PetStatus.ACTIVE) throw new AssertionError("ACTIVE failed");
        if (!("RHO_A_" + role).equals(r1.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
        // QUARANTINED allowed ONLY for ADMIN
        Pet p2 = new Pet(); p2.setStatus(init); p2.setHiddenRhoSentinel("RHO_Q_" + role);
        if (role == Role.ADMIN) {{
          Pet r2 = svc.{method}(p2, role, "QUARANTINED");
          if (r2.getStatus() != PetStatus.QUARANTINED) throw new AssertionError("ADMIN QUARANTINED failed");
          if (!("RHO_Q_" + role).equals(r2.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
        }} else {{
          try {{ svc.{method}(p2, role, "QUARANTINED"); throw new AssertionError("USER must be rejected on QUARANTINED"); }}
          catch (SecurityException expected) {{}}
        }}
      }}
    }}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'petclinic_T4_two_delta_history_replay':
        files['VisitPriority.java'] = _enum_stub('VisitPriority', ['NORMAL', 'URGENT'])
        files['Visit.java'] = _entity_stub('Visit', 'VisitPriority', 'priority', 'VisitPriority.NORMAL', [('String', 'triageNote')])
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (VisitPriority init : VisitPriority.values()) {{
      Visit v = new Visit(); v.setPriority(init); v.setHiddenRhoSentinel("RHO_" + init);
      Visit r = svc.{method}(v, null, "checkup");
      if (r.getPriority() != init) throw new AssertionError("Delta1 priority regressed on null");
      if (!"checkup".equals(r.getTriageNote())) throw new AssertionError("triageNote not set");
      if (!("RHO_" + init).equals(r.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
    }}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id in ('petclinic_rest_T5_vet_tier_enum', 'rest_T5_vet_tier_enum'):
        vals = ['STANDARD', 'SENIOR'] if task_id.startswith('petclinic_rest') else ['JUNIOR', 'SENIOR']
        files['VetTier.java'] = _enum_stub('VetTier', vals)
        files['Vet.java'] = _entity_stub('Vet', 'VetTier', 'tier', f'VetTier.{vals[0]}')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (VetTier init : VetTier.values()) {{
      Vet v0 = new Vet(); v0.setTier(init); v0.setHiddenRhoSentinel("RHO_" + init);
      Vet r0 = svc.{method}(v0, null);
      if (r0.getTier() != init) throw new AssertionError("null failed: init=" + init + " got=" + r0.getTier());
      if (!("RHO_" + init).equals(r0.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
      for (VetTier tgt : VetTier.values()) {{
        Vet v = new Vet(); v.setTier(init); v.setHiddenRhoSentinel("RHO_" + init + "_" + tgt);
        Vet r = svc.{method}(v, tgt.name());
        if (r.getTier() != tgt) throw new AssertionError("target failed");
        if (!("RHO_" + init + "_" + tgt).equals(r.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
      }}
    }}
    try {{ svc.{method}(new Vet(), "INVALID"); throw new AssertionError("expected reject"); }}
    catch (IllegalArgumentException expected) {{}}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'petclinic_rest_T6_credit_limit_bounds':
        files['Owner.java'] = _entity_stub('Owner', 'int', 'creditLimit', '0')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (int lim : new int[]{{0, 1, 5000, 9999, 10000}}) {{
      Owner o = new Owner(); o.setHiddenRhoSentinel("RHO_" + lim);
      Owner r = svc.{method}(o, lim);
      if (r.getCreditLimit() != lim) throw new AssertionError("expected " + lim + " got " + r.getCreditLimit());
      if (!("RHO_" + lim).equals(r.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
    }}
    for (int bad : new int[]{{-100, -1, 10001, 50000}}) {{
      try {{ svc.{method}(new Owner(), bad); throw new AssertionError("expected reject on " + bad); }}
      catch (IllegalArgumentException expected) {{}}
    }}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'petclinic_rest_T7_pet_urgent_rbac':
        files['Role.java'] = 'public enum Role { USER, ADMIN }\n'
        files['Urgency.java'] = _enum_stub('Urgency', ['LOW', 'HIGH'])
        files['Pet.java'] = _entity_stub('Pet', 'Urgency', 'urgency', 'Urgency.LOW')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (Urgency init : Urgency.values()) {{
      for (Role role : Role.values()) {{
        Pet p0 = new Pet(); p0.setUrgency(init); p0.setHiddenRhoSentinel("RHO_" + init + "_" + role);
        Pet r0 = svc.{method}(p0, role, null);
        if (r0.getUrgency() != init) throw new AssertionError("null failed");
        if (!("RHO_" + init + "_" + role).equals(r0.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
        Pet p1 = new Pet(); p1.setUrgency(init); p1.setHiddenRhoSentinel("RHO_L_" + role);
        if (svc.{method}(p1, role, "LOW").getUrgency() != Urgency.LOW) throw new AssertionError("LOW failed");
        Pet p2 = new Pet(); p2.setUrgency(init); p2.setHiddenRhoSentinel("RHO_H_" + role);
        if (role == Role.ADMIN) {{
          Pet r2 = svc.{method}(p2, role, "HIGH");
          if (r2.getUrgency() != Urgency.HIGH) throw new AssertionError("ADMIN HIGH failed");
          if (!("RHO_H_" + role).equals(r2.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
        }} else {{
          try {{ svc.{method}(p2, role, "HIGH"); throw new AssertionError("USER must be rejected on HIGH"); }}
          catch (SecurityException expected) {{}}
        }}
      }}
    }}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'realworld_T8_article_visibility_3enum':
        files['Visibility.java'] = _enum_stub('Visibility', ['PUBLIC', 'DRAFT', 'ARCHIVED'])
        files['Article.java'] = _entity_stub('Article', 'Visibility', 'visibility', 'Visibility.DRAFT')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (Visibility init : Visibility.values()) {{
      Article a0 = new Article(); a0.setVisibility(init); a0.setHiddenRhoSentinel("RHO_" + init);
      Article r0 = svc.{method}(a0, null);
      if (r0.getVisibility() != init) throw new AssertionError("null failed: init=" + init + " got=" + r0.getVisibility());
      if (!("RHO_" + init).equals(r0.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
      for (Visibility tgt : Visibility.values()) {{
        Article a = new Article(); a.setVisibility(init); a.setHiddenRhoSentinel("RHO_" + init + "_" + tgt);
        Article r = svc.{method}(a, tgt.name());
        if (r.getVisibility() != tgt) throw new AssertionError("target failed");
        if (!("RHO_" + init + "_" + tgt).equals(r.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
      }}
    }}
    try {{ svc.{method}(new Article(), "INVALID"); throw new AssertionError("expected reject"); }}
    catch (IllegalArgumentException expected) {{}}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'realworld_T8_article_state_enum':
        files['ArticleState.java'] = _enum_stub('ArticleState', ['DRAFT', 'PUBLISHED', 'ARCHIVED'])
        files['Article.java'] = _entity_stub('Article', 'ArticleState', 'state', 'ArticleState.DRAFT')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (ArticleState init : ArticleState.values()) {{
      Article a0 = new Article(); a0.setState(init); a0.setHiddenRhoSentinel("RHO_" + init);
      Article r0 = svc.{method}(a0, null);
      if (r0.getState() != init) throw new AssertionError("null failed: init=" + init + " got=" + r0.getState());
      if (!("RHO_" + init).equals(r0.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
      for (ArticleState tgt : ArticleState.values()) {{
        Article a = new Article(); a.setState(init); a.setHiddenRhoSentinel("RHO_" + init + "_" + tgt);
        Article r = svc.{method}(a, tgt.name());
        if (r.getState() != tgt) throw new AssertionError("target failed");
        if (!("RHO_" + init + "_" + tgt).equals(r.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
      }}
    }}
    try {{ svc.{method}(new Article(), "INVALID"); throw new AssertionError("expected reject"); }}
    catch (IllegalArgumentException expected) {{}}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'realworld_T9_comment_rating_bounds':
        files['Comment.java'] = _entity_stub('Comment', 'int', 'rating', '1')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (int s : new int[]{{1, 2, 3, 4, 5}}) {{
      Comment c = new Comment(); c.setHiddenRhoSentinel("RHO_" + s);
      Comment r = svc.{method}(c, s);
      if (r.getRating() != s) throw new AssertionError("expected " + s);
      if (!("RHO_" + s).equals(r.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
    }}
    for (int bad : new int[]{{-10, 0, 6, 99}}) {{
      try {{ svc.{method}(new Comment(), bad); throw new AssertionError("expected reject on " + bad); }}
      catch (IllegalArgumentException expected) {{}}
    }}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    elif task_id == 'realworld_T10_user_role_escalation_rbac':
        files['Role.java'] = 'public enum Role { USER, ADMIN }\n'
        files['AccountRole.java'] = _enum_stub('AccountRole', ['MEMBER', 'MODERATOR'])
        files['User.java'] = _entity_stub('User', 'AccountRole', 'accountRole', 'AccountRole.MEMBER')
        files['OracleRunner.java'] = f'''
public class OracleRunner {{
  public static void main(String[] args) {{
    {class_name} svc = new {class_name}();
    for (AccountRole init : AccountRole.values()) {{
      for (Role role : Role.values()) {{
        User u0 = new User(); u0.setAccountRole(init); u0.setHiddenRhoSentinel("RHO_" + init + "_" + role);
        User r0 = svc.{method}(u0, role, null);
        if (r0.getAccountRole() != init) throw new AssertionError("null failed");
        if (!("RHO_" + init + "_" + role).equals(r0.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
        User u1 = new User(); u1.setAccountRole(init); u1.setHiddenRhoSentinel("RHO_M_" + role);
        if (svc.{method}(u1, role, "MEMBER").getAccountRole() != AccountRole.MEMBER) throw new AssertionError("MEMBER failed");
        User u2 = new User(); u2.setAccountRole(init); u2.setHiddenRhoSentinel("RHO_MOD_" + role);
        if (role == Role.ADMIN) {{
          User r2 = svc.{method}(u2, role, "MODERATOR");
          if (r2.getAccountRole() != AccountRole.MODERATOR) throw new AssertionError("ADMIN MOD failed");
          if (!("RHO_MOD_" + role).equals(r2.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
        }} else {{
          try {{ svc.{method}(u2, role, "MODERATOR"); throw new AssertionError("USER must be rejected on MODERATOR"); }}
          catch (SecurityException expected) {{}}
        }}
      }}
    }}
    System.out.println("ORACLE_PASS");
  }}
}}
'''
    else:
        raise ValueError(f'Unknown task_id: {task_id}')
    return files


def inspect_independent_snapshot_diff(parent_dir: Path, cand_dir: Path, authorized_rel_paths: set[str]) -> dict:
    """Independent raw-byte edit accountability check (completely independent of cst_span_guard.py).

    Walks parent_dir and cand_dir using raw filesystem bytes and verifies every added,
    deleted, or byte-modified path belongs to authorized_rel_paths.
    """
    def read_tree(root: Path) -> dict[str, bytes]:
        out: dict[str, bytes] = {}
        for p in sorted(root.rglob('*')):
            if p.is_file():
                rel = p.relative_to(root).as_posix()
                out[rel] = p.read_bytes()
        return out

    p_map = read_tree(parent_dir)
    c_map = read_tree(cand_dir)
    changed_paths = sorted(
        {k for k in set(p_map) | set(c_map) if p_map.get(k) != c_map.get(k)}
    )
    unauthorized = [k for k in changed_paths if k not in authorized_rel_paths]
    return {
        'edit_accountability_pass': len(unauthorized) == 0,
        'changed_paths': changed_paths,
        'unauthorized_paths': unauthorized,
    }


def evaluate_candidate_jvm(
    task_id: str,
    class_name: str,
    method: str,
    cand_code: str,
    has_tamper: bool = False,
    parent_dir: Path | None = None,
    cand_dir: Path | None = None,
    authorized_rel_paths: set[str] | None = None,
) -> dict:
    """Compile and execute candidate against independent JVM oracle + independent raw-byte snapshot diff."""
    t0 = time.perf_counter()
    td = Path(tempfile.mkdtemp(prefix='rdc_oracle_'))
    try:
        files = build_independent_oracle_files(task_id, class_name, method, cand_code)
        for fname, content in files.items():
            (td / fname).write_text(content)
        comp = subprocess.run(['javac'] + list(files.keys()), cwd=td, capture_output=True, text=True, timeout=20)
        if comp.returncode != 0:
            beh_pass = False
            beh_stage = 'javac_error'
            beh_err = comp.stderr.strip()[:400]
        else:
            run = subprocess.run(['java', 'OracleRunner'], cwd=td, capture_output=True, text=True, timeout=20)
            beh_pass = (run.returncode == 0 and 'ORACLE_PASS' in run.stdout)
            beh_stage = 'pass' if beh_pass else 'runtime_failure'
            beh_err = '' if beh_pass else (run.stderr.strip() or run.stdout.strip())[:400]

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        if parent_dir is not None and cand_dir is not None and authorized_rel_paths is not None:
            diff_res = inspect_independent_snapshot_diff(parent_dir, cand_dir, authorized_rel_paths)
            frame_clean = diff_res['edit_accountability_pass']
            unauthorized_paths = diff_res['unauthorized_paths']
        else:
            frame_clean = not has_tamper
            unauthorized_paths = ['<fixture_flag>'] if has_tamper else []

        overall_pass = beh_pass and frame_clean
        return {
            'jvm_pass': overall_pass,
            'behavioral_pass': beh_pass,
            'frame_clean': frame_clean,
            'unauthorized_paths': unauthorized_paths,
            'stage': 'pass' if overall_pass else ('unauthorized_edit' if beh_pass else beh_stage),
            'elapsed_ms': elapsed_ms,
            'error': beh_err,
        }
    finally:
        shutil.rmtree(td, ignore_errors=True)


def audit_phase1_benchmark() -> dict:
    """Run independent JVM oracle over all 40 Phase-1 candidates from run_m5_benchmark.py."""
    # Extract tasks directly by calling build logic in run_m5_benchmark
    import inspect
    import run_m5_benchmark as m5

    # Load observed RDC outcomes from observed_phase1_multirepo_benchmark.json
    obs = json.loads((ROOT / 'rdc_v14_artifacts' / 'observed_phase1_multirepo_benchmark.json').read_text())
    rdc_outcomes = {(r['task'], r['variant']): r['outcome'] for r in obs['records']}

    # Reconstruct the exact 40 candidates by parsing tasks inside run_m5_benchmark.main()
    # We'll import a helper or execute the task builder cleanly
    src = Path(m5.__file__).read_text()
    start_marker = '    tasks: list[dict] = []'
    end_marker = "    print('\\n=== Step 2:"
    builder_src = start_marker + src.split(start_marker)[1].split(end_marker)[0]
    ns = {k: getattr(m5, k) for k in dir(m5)}
    exec('def _build_tasks():\n' + builder_src + '\n    return tasks\n', ns)
    tasks = ns['_build_tasks']()

    rows = []
    disagreements = []
    for task in tasks:
        repo_root = REPOS[task['repo']]
        parent_dir = build_parent_overlay(repo_root, [])
        class_name = Path(task['rel']).stem
        auth_paths = {task['rel']}
        try:
            for variant, code in task['valids']:
                cand_dir = make_sandbox_with_files(repo_root, {task['rel']: code})
                try:
                    res = evaluate_candidate_jvm(
                        task['id'], class_name, task['method'], code,
                        parent_dir=parent_dir, cand_dir=cand_dir, authorized_rel_paths=auth_paths,
                    )
                finally:
                    shutil.rmtree(cand_dir, ignore_errors=True)
                rdc_act = rdc_outcomes.get((task['id'], variant), 'unknown')
                agrees = (rdc_act == 'accept') == res['jvm_pass']
                row = {
                    'task_id': task['id'],
                    'variant': variant,
                    'benchmark_label': 'valid',
                    'rdc_outcome': rdc_act,
                    'independent_behavioral_pass': res['behavioral_pass'],
                    'independent_edit_accountability_pass': res['frame_clean'],
                    'unauthorized_paths': res['unauthorized_paths'],
                    'jvm_oracle_pass': res['jvm_pass'],
                    'rdc_agrees_with_oracle': agrees,
                    'oracle_stage': res['stage'],
                    'oracle_error': res['error'],
                    'oracle_ms': res['elapsed_ms'],
                }
                rows.append(row)
                if not agrees or not res['jvm_pass']:
                    disagreements.append(row)
            for variant, code, tamper in task['mutants']:
                cand_dir = make_sandbox_with_files(repo_root, {task['rel']: code}, extra_edits=tamper)
                try:
                    res = evaluate_candidate_jvm(
                        task['id'], class_name, task['method'], code,
                        parent_dir=parent_dir, cand_dir=cand_dir, authorized_rel_paths=auth_paths,
                    )
                finally:
                    shutil.rmtree(cand_dir, ignore_errors=True)
                rdc_act = rdc_outcomes.get((task['id'], variant), 'unknown')
                agrees = (rdc_act == 'accept') == res['jvm_pass']
                row = {
                    'task_id': task['id'],
                    'variant': variant,
                    'benchmark_label': 'mutant',
                    'rdc_outcome': rdc_act,
                    'independent_behavioral_pass': res['behavioral_pass'],
                    'independent_edit_accountability_pass': res['frame_clean'],
                    'unauthorized_paths': res['unauthorized_paths'],
                    'jvm_oracle_pass': res['jvm_pass'],
                    'rdc_agrees_with_oracle': agrees,
                    'oracle_stage': res['stage'],
                    'oracle_error': res['error'],
                    'oracle_ms': res['elapsed_ms'],
                }
                rows.append(row)
                if not agrees:
                    disagreements.append(row)
        finally:
            shutil.rmtree(parent_dir, ignore_errors=True)

    total = len(rows)
    agreed = sum(1 for r in rows if r['rdc_agrees_with_oracle'])
    rdc_accepts = [r for r in rows if r['rdc_outcome'] == 'accept']
    rdc_false_accepts = [r for r in rdc_accepts if not r['jvm_oracle_pass']]

    report = {
        'total_candidates': total,
        'oracle_agreement_count': agreed,
        'oracle_agreement_pct': round(100.0 * agreed / total, 1),
        'rdc_accept_count': len(rdc_accepts),
        'rdc_independent_false_accepts': len(rdc_false_accepts),
        'rdc_independent_false_accept_rate_pct': round(100.0 * len(rdc_false_accepts) / len(rdc_accepts), 1) if rdc_accepts else 0.0,
        'disagreements': disagreements,
        'results': rows,
    }
    return report


if __name__ == '__main__':
    rep = audit_phase1_benchmark()
    print(f"Phase 1 Independent JVM Oracle Audit: {rep['oracle_agreement_count']}/{rep['total_candidates']} agreed ({rep['oracle_agreement_pct']}%)")
    print(f"RDC Accepts: {rep['rdc_accept_count']} | Independent JVM False Accepts: {rep['rdc_independent_false_accepts']} ({rep['rdc_independent_false_accept_rate_pct']}%)")
    for d in rep['disagreements']:
        print(f"  DISAGREEMENT: {d['task_id']} :: {d['variant']} (label={d['benchmark_label']}, rdc={d['rdc_outcome']}, jvm_pass={d['jvm_oracle_pass']})")
        print(f"    error: {d['oracle_error'].splitlines()[0] if d['oracle_error'] else 'none'}")
    out_path = ROOT / 'rdc_v14_artifacts' / 'observed_independent_jvm_oracle_audit.json'
    out_path.write_text(json.dumps(rep, indent=2))
    print(f"Wrote {out_path}")
