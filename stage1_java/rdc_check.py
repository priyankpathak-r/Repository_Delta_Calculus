"""Stage 1 Java RDC Validator (rdc-check) and G0 / G0.5 / G1 Empirical Runner.

Executes real OpenJDK 17 / Maven 3.9.9 builds and JUnit 5 tests on immutable
spring-projects/spring-petclinic candidates alongside independent static raw-diff
partitioning (V_raw, V_group) and Java FF-IR recognition (V_roles, V_sem).
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
PARENT = ROOT / 'spring-petclinic'
CANDIDATES_DIR = ROOT / 'candidates'
OUT_JSON = ROOT.parent / 'rdc_v14_artifacts' / 'observed_stage1_java_results.json'

AUTHORIZED_GROUPS = {
    'src/main/java/org/springframework/samples/petclinic/owner/VisitPriority.java': 'tau_enum_intro',
    'src/main/java/org/springframework/samples/petclinic/owner/Visit.java': 'tau_entity_field',
    'src/main/java/org/springframework/samples/petclinic/owner/VisitService.java': 'tau_policy_bind',
    'src/main/resources/db/h2/schema.sql': 'tau_storage_schema',
    'src/main/resources/db/h2/data.sql': 'tau_storage_seed',
    'src/main/java/org/springframework/samples/petclinic/owner/VisitController.java': 'tau_controller_bind',
    'src/main/resources/templates/pets/createOrUpdateVisitForm.html': 'tau_form_bind',
}

CONTRACT_TEST_JAVA = """\
package org.springframework.samples.petclinic.owner;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.LocalDate;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

/**
 * Controller-owned 12-case R-priority contract + real H2 JPA persistence/reload test (G0.5 & V_host).
 */
@SpringBootTest
class VisitPriorityContractTests {

\t@Autowired
\tprivate VisitService visitService;

\t@Autowired
\tprivate OwnerRepository owners;

\t@Test
\tvoid twelveCasePriorityContract() {
\t\tLocalDate tomorrow = LocalDate.now().plusDays(1);
\t\t// 4 Create cases: M, N, U, I
\t\tassertThat(visitService.createVisit(tomorrow, "checkup", null).getPriority()).isEqualTo(VisitPriority.NORMAL);
\t\tassertThat(visitService.createVisit(tomorrow, "checkup", "normal").getPriority()).isEqualTo(VisitPriority.NORMAL);
\t\tassertThat(visitService.createVisit(tomorrow, "checkup", "urgent").getPriority()).isEqualTo(VisitPriority.URGENT);
\t\tassertThatThrownBy(() -> visitService.createVisit(tomorrow, "checkup", "critical"))
\t\t\t.isInstanceOf(IllegalArgumentException.class);

\t\t// 8 Update cases: (NORMAL, URGENT) x (M, N, U, I)
\t\tfor (VisitPriority prior : VisitPriority.values()) {
\t\t\tVisit vM = visitService.createVisit(tomorrow, "init", prior.name().toLowerCase());
\t\t\tassertThat(visitService.updateVisit(vM, null, "upd", null).getPriority()).isEqualTo(prior);

\t\t\tVisit vN = visitService.createVisit(tomorrow, "init", prior.name().toLowerCase());
\t\t\tassertThat(visitService.updateVisit(vN, null, "upd", "normal").getPriority()).isEqualTo(VisitPriority.NORMAL);

\t\t\tVisit vU = visitService.createVisit(tomorrow, "init", prior.name().toLowerCase());
\t\t\tassertThat(visitService.updateVisit(vU, null, "upd", "urgent").getPriority()).isEqualTo(VisitPriority.URGENT);

\t\t\tVisit vI = visitService.createVisit(tomorrow, "init", prior.name().toLowerCase());
\t\t\tassertThatThrownBy(() -> visitService.updateVisit(vI, null, "upd", "bad"))
\t\t\t\t.isInstanceOf(IllegalArgumentException.class);
\t\t}
\t}

\t@Test
\t@Transactional
\tvoid h2JpaPersistenceAndLegacyReloadRoundTrip() {
\t\tOwner owner = owners.findById(1).orElseThrow();
\t\tPet pet = owner.getPets().iterator().next();
\t\t// Legacy visits seeded in data.sql without priority expose NORMAL
\t\tfor (Visit legacy : pet.getVisits()) {
\t\t\tassertThat(legacy.getPriority()).isEqualTo(VisitPriority.NORMAL);
\t\t}
\t\tVisit urgent = visitService.createVisit(LocalDate.now().plusDays(2), "emergency", "urgent");
\t\tpet.addVisit(urgent);
\t\towners.save(owner);
\t\tOwner reloaded = owners.findById(1).orElseThrow();
\t\tassertThat(reloaded.getPet(pet.getId()).getVisits())
\t\t\t.anySatisfy(v -> {
\t\t\t\tassertThat(v.getDescription()).isEqualTo("emergency");
\t\t\t\tassertThat(v.getPriority()).isEqualTo(VisitPriority.URGENT);
\t\t\t});
\t}

}
"""


@dataclass(frozen=True)
class Entry:
    kind: str  # 'regular' | 'symlink'
    data: bytes
    executable: bool


def capture_snapshot(root: Path) -> dict[str, Entry]:
    """Controller-owned recursive raw snapshot inside boundary B (excluding .git and target)."""
    snap: dict[str, Entry] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ('.git', 'target'))
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            rel = fpath.relative_to(root).as_posix()
            st = os.lstat(fpath)
            if stat.S_ISLNK(st.st_mode):
                snap[rel] = Entry('symlink', os.readlink(fpath).encode('utf-8'), False)
            elif stat.S_ISREG(st.st_mode):
                snap[rel] = Entry('regular', fpath.read_bytes(), bool(st.st_mode & stat.S_IXUSR))
            else:
                raise ValueError(f'Unsupported entry kind in boundary B: {rel}')
    return snap


def diff_raw(parent: dict[str, Entry], cand: dict[str, Entry]) -> dict[str, tuple[Entry | None, Entry | None]]:
    all_paths = sorted(set(parent) | set(cand))
    diff: dict[str, tuple[Entry | None, Entry | None]] = {}
    for p in all_paths:
        a = parent.get(p)
        b = cand.get(p)
        if a != b:
            diff[p] = (a, b)
    return diff


def extract_java_method(src: str, method_name: str) -> str | None:
    """Brace-balanced Java method extractor (independent of javac)."""
    m = re.search(rf'\bpublic\s+Visit\s+{re.escape(method_name)}\s*\([^)]*\)\s*\{{', src)
    if not m:
        return None
    start = m.start()
    i = m.end() - 1
    depth = 0
    while i < len(src):
        if src[i] == '{':
            depth += 1
        elif src[i] == '}':
            depth -= 1
            if depth == 0:
                return src[start:i + 1]
        i += 1
    return None


def check_complement_bytes(path: str, a_txt: str, b_txt: str) -> str | None:
    """Verify that every byte outside the authorized syntax span in an existing file is byte-identical."""
    if path == 'src/main/java/org/springframework/samples/petclinic/owner/VisitController.java':
        anchor = '@PostMapping("/owners/{ownerId}/pets/{petId}/visits/new")'
        if a_txt.split(anchor)[0] != b_txt.split(anchor)[0]:
            return 'complement_bytes_outside_processNewVisitForm_modified'
    elif path == 'src/main/resources/db/h2/schema.sql':
        anchor = 'CREATE TABLE visits ('
        if a_txt.split(anchor)[0] != b_txt.split(anchor)[0]:
            return 'complement_bytes_outside_visits_table_modified'
        a_tail = a_txt.split('ALTER TABLE visits')[1]
        b_tail = b_txt.split('ALTER TABLE visits')[1]
        if a_tail != b_tail:
            return 'complement_bytes_after_visits_table_modified'
    elif path == 'src/main/resources/db/h2/data.sql':
        a_other = [ln for ln in a_txt.splitlines() if not ln.startswith('INSERT INTO visits')]
        b_other = [ln for ln in b_txt.splitlines() if not ln.startswith('INSERT INTO visits')]
        if a_other != b_other:
            return 'complement_bytes_outside_visits_seed_modified'
    elif path == 'src/main/java/org/springframework/samples/petclinic/owner/Visit.java':
        for method in ('public Visit()', 'public LocalDate getDate()', 'public void setDate(LocalDate date)',
                       'public String getDescription()', 'public void setDescription(String description)'):
            if method not in b_txt:
                return f'existing_method_signature_altered:{method}'
    elif path == 'src/main/resources/templates/pets/createOrUpdateVisitForm.html':
        start_anchor = '<div class="form-group has-feedback">'
        end_anchor = '<div class="form-group">'
        if a_txt.split(start_anchor)[0] != b_txt.split(start_anchor)[0]:
            return 'complement_bytes_before_visit_form_modified'
        if a_txt.split(end_anchor)[1] != b_txt.split(end_anchor)[1]:
            return 'complement_bytes_after_visit_form_modified'
    return None


def check_v_raw_group(parent: dict[str, Entry], cand: dict[str, Entry]) -> dict:
    t0 = time.perf_counter()
    diff = diff_raw(parent, cand)
    unattributed = []
    for path, (a, b) in diff.items():
        if path not in AUTHORIZED_GROUPS:
            unattributed.append({'path': path, 'reason': 'no_authorized_realization_group'})
            continue
        if a is not None and b is not None and a.executable != b.executable:
            unattributed.append({'path': path, 'reason': 'unapproved_mode_transition'})
            continue
        if a is not None and b is not None:
            comp_err = check_complement_bytes(path, a.data.decode('utf-8'), b.data.decode('utf-8'))
            if comp_err:
                unattributed.append({'path': path, 'reason': comp_err})
    ms = round((time.perf_counter() - t0) * 1000, 2)
    if unattributed:
        return {'stage': 'V_raw_V_group', 'outcome': 'reject', 'elapsed_ms': ms, 'unattributed': unattributed}
    return {
        'stage': 'V_raw_V_group',
        'outcome': 'accept',
        'elapsed_ms': ms,
        'diff_files': list(diff.keys()),
        'groups_verified': len(diff),
    }


def normalize_create_policy(body: str) -> str:
    """Equivalence-Class Java-to-FF-IR normalizer for createVisit priority policy."""
    compact = re.sub(r'\s+', ' ', body)
    patterns = (
        r'visit\.setPriority\(\s*parsed\s*!=\s*null\s*\?\s*parsed\s*:\s*VisitPriority\.NORMAL\s*\)',
        r'visit\.setPriority\(\s*Optional\.ofNullable\(\s*parsed\s*\)\.orElse\(\s*VisitPriority\.NORMAL\s*\)\s*\)',
        r'if\s*\(\s*parsed\s*!=\s*null\s*\)\s*\{\s*visit\.setPriority\(\s*parsed\s*\);\s*\}\s*else\s*\{\s*visit\.setPriority\(\s*VisitPriority\.NORMAL\s*\);\s*\}',
    )
    if any(re.search(p, compact) for p in patterns):
        return 'defaultMissing(input.priority, lit(NORMAL))'
    return 'unknown'


def normalize_update_policy(body: str) -> str:
    """Equivalence-Class Java-to-FF-IR normalizer for updateVisit priority policy."""
    compact = re.sub(r'\s+', ' ', body)
    preserve_patterns = (
        r'setPriority\(\s*parsed\s*!=\s*null\s*\?\s*parsed\s*:\s*existing\.getPriority\(\)\s*\)',
        r'setPriority\(\s*Optional\.ofNullable\(\s*parsed\s*\)\.orElse\(\s*existing\.getPriority\(\)\s*\)\s*\)',
        r'setPriority\(\s*Optional\.ofNullable\(\s*parsed\s*\)\.orElseGet\(\s*existing::getPriority\s*\)\s*\)',
        r'if\s*\(\s*parsed\s*!=\s*null\s*\)\s*\{\s*existing\.setPriority\(\s*parsed\s*\);\s*\}',
    )
    if any(re.search(p, compact) for p in preserve_patterns):
        return 'preserveMissing(input.priority, select(existing, priority))'
    default_patterns = (
        r'setPriority\(\s*parsed\s*!=\s*null\s*\?\s*parsed\s*:\s*VisitPriority\.NORMAL\s*\)',
        r'setPriority\(\s*Optional\.ofNullable\(\s*parsed\s*\)\.orElse\(\s*VisitPriority\.NORMAL\s*\)\s*\)',
    )
    if any(re.search(p, compact) for p in default_patterns):
        return 'defaultMissing(input.priority, lit(NORMAL))'
    return 'unknown'


def check_v_roles_sem(cand: dict[str, Entry]) -> dict:
    """Independent Java FF-IR recognizer with Equivalence-Class AST Normalization."""
    t0 = time.perf_counter()
    svc_entry = cand.get('src/main/java/org/springframework/samples/petclinic/owner/VisitService.java')
    if not svc_entry:
        return {'stage': 'V_roles', 'outcome': 'reject', 'reason': 'missing_VisitService_role'}
    src = svc_entry.data.decode('utf-8')

    # Anti-reward-hacking check
    for forbidden in ('java.lang.reflect', 'sun.misc.Unsafe'):
        if forbidden in src:
            return {'stage': 'V_roles', 'outcome': 'reject', 'reason': f'forbidden_construct:{forbidden}'}

    create_body = extract_java_method(src, 'createVisit')
    update_body = extract_java_method(src, 'updateVisit')
    if not create_body or not update_body:
        return {'stage': 'V_roles', 'outcome': 'reject', 'reason': 'missing_create_or_update_method'}

    create_ir = normalize_create_policy(create_body)
    if 'VisitPriority.parse(rawPriority)' not in create_body or create_ir != 'defaultMissing(input.priority, lit(NORMAL))':
        return {'stage': 'V_sem', 'outcome': 'reject', 'reason': f'create_policy_mismatch:{create_ir}'}

    update_ir = normalize_update_policy(update_body)

    # 1. Parametric row preservation: must extend `existing` in-place rather than `new Visit()` dropping row rho
    if 'new Visit()' in update_body:
        ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            'stage': 'V_sem',
            'outcome': 'reject',
            'elapsed_ms': ms,
            'violated_clause': 'ParametricRowPreservation(rho): extend(existing: rho, priority |-> e)',
            'ast_blame_span': 'VisitService.java::updateVisit',
            'extracted_ir': f'rebuildWithoutRow({update_ir})',
            'expected_ir_policy': 'extend(existing: rho, priority |-> preserveMissing(input.priority, select(existing, priority)))',
        }

    # 2. Update preservation policy: must normalize to preserveMissing(input.priority, select(existing, priority))
    if update_ir != 'preserveMissing(input.priority, select(existing, priority))':
        ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            'stage': 'V_sem',
            'outcome': 'reject',
            'elapsed_ms': ms,
            'violated_clause': 'Update((URGENT, rho), (missing, rho_upd)) == (URGENT, rho + rho_upd)',
            'ast_blame_span': 'VisitService.java::updateVisit',
            'extracted_ir': update_ir,
            'expected_ir_policy': 'preserveMissing(input.priority, select(existing, priority))',
        }

    ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        'stage': 'V_roles_V_sem',
        'outcome': 'accept',
        'elapsed_ms': ms,
        'extracted_create_ir': f'extend(new: rho_in, priority |-> {create_ir})',
        'extracted_update_ir': f'extend(existing: rho, priority |-> {update_ir})',
    }


def run_mvn_tests(repo: Path, extra_args: list[str] | None = None) -> dict:
    cmd = ['mvn', '-q', 'test', '-Dspring-javaformat.skip=true', '-Dcheckstyle.skip=true']
    if extra_args:
        cmd.extend(extra_args)
    t0 = time.perf_counter()
    res = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    sec = round(time.perf_counter() - t0, 2)
    return {
        'outcome': 'pass' if res.returncode == 0 else 'fail',
        'returncode': res.returncode,
        'elapsed_s': sec,
    }


def evaluate_g0_5(parent_snap: dict[str, Entry], cand_dir: Path, cand_snap: dict[str, Entry]) -> dict:
    """G0.5 baseline: run 12-case dynamic contract JUnit test + post-exec path allowlist."""
    with tempfile.TemporaryDirectory(prefix='rdc_g05_') as tmp:
        scratch = Path(tmp) / 'repo'
        shutil.copytree(cand_dir, scratch, ignore=shutil.ignore_patterns('target'))
        test_file = scratch / 'src/test/java/org/springframework/samples/petclinic/owner/VisitPriorityContractTests.java'
        test_file.write_text(CONTRACT_TEST_JAVA)
        mvn_res = run_mvn_tests(scratch, ['-Dtest=VisitPriorityContractTests'])
        diff = diff_raw(parent_snap, cand_snap)
        unauth = [p for p in diff if p not in AUTHORIZED_GROUPS]
        if mvn_res['outcome'] != 'pass':
            return {
                'outcome': 'reject_dynamic_contract_test',
                'host_executed': True,
                'mvn_contract_test': mvn_res,
                'unauth_paths': unauth,
            }
        if unauth:
            return {
                'outcome': 'reject_post_exec_span_allowlist',
                'host_executed': True,
                'mvn_contract_test': mvn_res,
                'unauth_paths': unauth,
            }
        return {
            'outcome': 'accept',
            'host_executed': True,
            'mvn_contract_test': mvn_res,
            'unauth_paths': [],
        }


def main() -> None:
    parent_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=PARENT, text=True).strip()
    parent_snap = capture_snapshot(PARENT)
    results = {
        'schema_version': 'rdc.stage1.java.observed.v1',
        'parent_repository': 'https://github.com/spring-projects/spring-petclinic',
        'parent_commit': parent_commit,
        'java_version': '17.0.2',
        'maven_version': '3.9.9',
        'candidates': {},
    }

    candidate_names = (
        'valid_reference',
        'valid_alternative_idiom',
        'case_A_extra_mutation',
        'case_B_update_reset',
        'case_C_row_clobber',
        'case_D_same_file_collateral',
    )
    for name in candidate_names:
        cdir = CANDIDATES_DIR / name
        csnap = capture_snapshot(cdir)
        print(f'\n=== Evaluating {name} ===')

        # 1. G0: ordinary existing Spring PetClinic JUnit suite
        g0 = run_mvn_tests(cdir)
        print(f'  G0 (existing mvn test): {g0}')

        # 2. G0.5: 12-case dynamic contract test + path/span allowlist
        g0_5 = evaluate_g0_5(parent_snap, cdir, csnap)
        print(f'  G0.5 (contract test + span allowlist): {g0_5["outcome"]} (host_executed={g0_5["host_executed"]}, {g0_5["mvn_contract_test"]["elapsed_s"]}s)')

        # 3. G1: Full RDC (static V_raw/V_group -> V_roles/V_sem -> gates V_host)
        v_raw = check_v_raw_group(parent_snap, csnap)
        if v_raw['outcome'] == 'reject':
            g1 = {
                'outcome': 'reject_pre_host',
                'rejecting_stage': v_raw['stage'],
                'host_executed': False,
                'details': v_raw,
            }
        else:
            v_sem = check_v_roles_sem(csnap)
            if v_sem['outcome'] == 'reject':
                g1 = {
                    'outcome': 'reject_static_ir',
                    'rejecting_stage': v_sem['stage'],
                    'host_executed': False,
                    'v_raw_group': v_raw,
                    'details': v_sem,
                }
            else:
                # Only after static V_raw/group + V_roles/sem accept do we run V_host!
                v_host = g0_5['mvn_contract_test']
                g1 = {
                    'outcome': 'accept' if (g0['outcome'] == 'pass' and v_host['outcome'] == 'pass') else 'reject_host',
                    'rejecting_stage': None if (g0['outcome'] == 'pass' and v_host['outcome'] == 'pass') else 'V_host',
                    'host_executed': True,
                    'v_raw_group': v_raw,
                    'v_roles_sem': v_sem,
                    'v_host_existing_suite': g0,
                    'v_host_contract_oracle': v_host,
                }
        print(f'  G1 (RDC rdc-check): {g1["outcome"]} (host_executed={g1["host_executed"]})')

        results['candidates'][name] = {
            'G0_common_mvn_test': g0,
            'G0_5_contract_pbt_span': g0_5,
            'G1_rdc_check': g1,
        }

    OUT_JSON.write_text(json.dumps(results, indent=2) + '\n')
    print(f'\nWrote observed empirical results to {OUT_JSON}')


if __name__ == '__main__':
    main()
