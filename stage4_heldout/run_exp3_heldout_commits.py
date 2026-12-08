"""Phase 2A (Experiment #3): Cryptographically Frozen Held-Out 20-Commit Generalization Study.

Strict Anti-Hindsight Protocol:
  1. Calls `verify_freeze()` BEFORE and AFTER execution — aborts immediately if a single byte
     of the verifier changed after `FROZEN_VERIFIER_MANIFEST.sha256` was locked.
  2. Verifies `PREREGISTRATION.json` SHA-256 matches `PREREGISTRATION.sha256` (locked before
     viewing any held-out commit diffs).
  3. Zero new operators added (`stage_A_frozen_only = true`).
  4. Tests all 20 pre-registered consecutive non-merge Java commits across 2 completely unseen
     Spring Boot repositories (`abhi9720/BankingPortal-API` and `Alovoa/alovoa`).
  5. For every in-stratum commit, checks out REAL `git show <sha~1>` and `git show <sha>` files:
       (a) Real GitHub commit (`sha`)           -> MUST ACCEPT
       (b) Real pre-fix parent (`sha~1`)        -> MUST REJECT (with Z3/CST witness!)
       (c) Tampered mutant (`pom.xml` modified) -> MUST REJECT (raw-byte edit accountability!)
       (d) Independent raw-byte snapshot diff   -> MUST AGREE (real=PASS, tamper=CAUGHT)

Outputs reproducible JSON to:
  rdc_v14_artifacts/observed_v31_exp3_heldout_commits.json
"""
from __future__ import annotations
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPOS_DIR = HERE / 'repos'
PREREG_JSON = HERE / 'PREREGISTRATION.json'
PREREG_SHA = HERE / 'PREREGISTRATION.sha256'
STOPWATCH_LOG = HERE / 'stopwatch_authoring_log.json'
OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v31_exp3_heldout_commits.json'

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'stage2_java_general'))

from freeze_verifier import verify_freeze
from independent_jvm_oracle import inspect_independent_snapshot_diff
from n2_general_operators import (
    verify_n2_annot_extended,
    verify_n2_http_route_status,
    verify_n2_null_guard_or_exception,
    verify_with_raw_accountability,
)


def verify_preregistration() -> dict:
    expected_sha = PREREG_SHA.read_text().strip().split()[0]
    actual_sha = hashlib.sha256(PREREG_JSON.read_bytes()).hexdigest()
    if actual_sha != expected_sha:
        raise RuntimeError(f'PREREGISTRATION.json SHA mismatch: {actual_sha} != {expected_sha}')
    return {'prereg_verified': True, 'prereg_sha256': actual_sha, 'data': json.loads(PREREG_JSON.read_text())}


def git_show_file(repo: Path, rev: str, rel: str) -> str:
    return subprocess.check_output(['git', 'show', f'{rev}:{rel}'], cwd=repo, text=True)


def git_changed_files(repo: Path, sha: str) -> list[str]:
    out = subprocess.check_output(['git', 'diff-tree', '--no-commit-id', '--name-only', '-r', sha], cwd=repo, text=True)
    return [ln.strip() for ln in out.splitlines() if ln.strip()]


# Classification and frozen-verifier contracts for all 20 pre-registered commits.
# ZERO new verifier operators added! Every `in_stratum_frozen` entry calls ONLY an existing
# function in the byte-frozen `stage2_java_general/n2_general_operators.py`.
COMMIT_SPECS: dict[str, dict] = {
    # --- BankingPortal-API (10 consecutive) ---
    'f9a0c4a': {
        'category': 'app_logic_verified_frozen',
        'operator': 'N2_HttpRoute_Status',
        'contract_loc': 7,
        'cfg': {
            'java_rel': 'src/main/java/com/webapp/bankingportal/controller/GlobalExceptionHandler.java',
            'method': 'handleRedisConnectionFailure',
            'require_route_regex': r'@ExceptionHandler\s*\(\s*RedisConnectionFailureException\.class\s*\)',
            'require_status_tokens': ['SERVICE_UNAVAILABLE'],
        },
    },
    '7519f5b': {
        'category': 'app_logic_out_of_stratum',
        'out_of_stratum_reason': 'Distributed Redis idempotency cache + Jackson serialization + Docker compose (multi-file infra/feature)',
    },
    'db017f1': {
        'category': 'app_logic_verified_frozen',
        'operator': 'N2_Annot_Ext',
        'contract_loc': 7,
        'cfg': {
            'obligations': [
                {
                    'file': 'src/main/java/com/webapp/bankingportal/controller/AccountController.java',
                    'target_kind': 'methods',
                    'name': 'sendBankStatement',
                    'require': [r'@GetMapping\s*\(\s*"/send-statement"\s*\)'],
                },
                {
                    'file': 'src/main/java/com/webapp/bankingportal/controller/AccountController.java',
                    'target_kind': 'params',
                    'name': 'sendBankStatement.token',
                    'forbid': [r'@RequestHeader'],
                },
            ],
        },
    },
    'da45589': {'category': 'infra_refactor', 'reason': 'Unused import removal (java.util.List)'},
    '124f3f9': {'category': 'infra_refactor', 'reason': 'Unused import removals (2 lines)'},
    '1ec4db8': {'category': 'infra_refactor', 'reason': 'Unused import removal (java.util.Arrays)'},
    '6e34c72': {
        'category': 'app_logic_verified_frozen',
        'operator': 'N2_NullGuard',
        'contract_loc': 6,
        'cfg': {
            'java_rel': 'src/main/java/com/webapp/bankingportal/service/TransactionServiceImpl.java',
            'method': 'sendBankStatementByEmail',
            'var_name': 'accountNumber',
            'on_null_action': 'throw',
            'expected_exception': 'IllegalArgumentException',
        },
    },
    'cca20f7': {
        'category': 'app_logic_verified_frozen',
        'operator': 'N2_NullGuard',
        'contract_loc': 6,
        'cfg': {
            'java_rel': 'src/main/java/com/webapp/bankingportal/service/TransactionServiceImpl.java',
            'method': 'sendBankStatementByEmail',
            'var_name': 'account',
            'on_null_action': 'throw_or_return',
            'expected_exception': None,
        },
    },
    'b4ba150': {
        'category': 'app_logic_out_of_stratum',
        'out_of_stratum_reason': 'End-to-end SMTP email statement formatting + JWT security filter wiring across 7 files',
    },
    'd1a3951': {
        'category': 'app_logic_verified_frozen',
        'operator': 'N2_Annot_Ext',
        'contract_loc': 10,
        'cfg': {
            'obligations': [
                {
                    'file': 'src/main/java/com/webapp/bankingportal/entity/User.java',
                    'target_kind': 'fields',
                    'name': 'email',
                    'require': [r'@NotEmpty', r'@Column\s*\(\s*unique\s*=\s*true\s*\)'],
                },
                {
                    'file': 'src/main/java/com/webapp/bankingportal/entity/User.java',
                    'target_kind': 'fields',
                    'name': 'phoneNumber',
                    'require': [r'@NotEmpty', r'@Column\s*\(\s*unique\s*=\s*true\s*\)'],
                    'forbid': [r'@NotBlank', r'@JsonAlias'],
                },
            ],
        },
    },
    # --- alovoa (10 consecutive) ---
    '7c17142': {
        'category': 'app_logic_verified_frozen',
        'operator': 'N2_Annot_Ext',
        'contract_loc': 11,
        'cfg': {
            'obligations': [
                {
                    'file': 'src/main/java/com/nonononoki/alovoa/component/GlobalViewModel.java',
                    'target_kind': 'classes',
                    'name': 'GlobalViewModel',
                    'require': [r'@ControllerAdvice'],
                },
                {
                    'file': 'src/main/java/com/nonononoki/alovoa/component/GlobalViewModel.java',
                    'target_kind': 'methods',
                    'name': 'frontEndUrl',
                    'require': [r'@ModelAttribute\s*\(\s*"frontEndUrl"\s*\)'],
                },
                {
                    'file': 'src/main/java/com/nonononoki/alovoa/component/GlobalViewModel.java',
                    'target_kind': 'fields',
                    'name': 'frontEndUrl',
                    'require': [r'@Value\s*\(\s*"\$\{app\.url\.front-end\}"\s*\)'],
                },
            ],
            'text_checks': [
                ('src/main/resources/templates/fragments.html', r'th:href="\$\{frontEndUrl\}"'),
                ('src/main/resources/templates/index.html', r'th:href="\$\{frontEndUrl\}"'),
            ],
        },
    },
    '07fd7e7': {
        'category': 'app_logic_out_of_stratum',
        'out_of_stratum_reason': '7-file Spring Security RememberMe cookie & OAuth2 authentication revert',
    },
    '408e45f': {
        'category': 'app_logic_out_of_stratum',
        'out_of_stratum_reason': 'Hardcoded JPA PageRequest constant (SEARCH_MAX 200->30) without imperative guard/clamp operator in frozen verifier',
    },
    'dcee1eb': {
        'category': 'app_logic_out_of_stratum',
        'out_of_stratum_reason': '7-file Spring Security RememberMe UUID cookie & OAuth2 principal rewrite',
    },
    '2fbdfe6': {'category': 'infra_refactor', 'reason': 'Apache reverse-proxy SSL termination config + prod channel filter removal'},
    '7692eb0': {
        'category': 'app_logic_out_of_stratum',
        'out_of_stratum_reason': 'Multi-repository batch user deletion + Apache Commons email validation refactor across 7 files',
    },
    'ff37154': {
        'category': 'app_logic_out_of_stratum',
        'out_of_stratum_reason': 'AES-CBC AttributeConverter null-on-fail toggle + 12-file admin purge workflow',
    },
    '980a14c': {
        'category': 'app_logic_verified_frozen',
        'operator': 'N2_Annot_Ext',
        'contract_loc': 12,
        'cfg': {
            'obligations': [
                {'file': 'src/main/java/com/nonononoki/alovoa/repo/UserAudioRepository.java', 'target_kind': 'methods', 'name': 'findByUuid', 'forbid': [r'@Cacheable']},
                {'file': 'src/main/java/com/nonononoki/alovoa/repo/UserImageRepository.java', 'target_kind': 'methods', 'name': 'findByUuid', 'forbid': [r'@Cacheable']},
                {'file': 'src/main/java/com/nonononoki/alovoa/repo/UserProfilePictureRepository.java', 'target_kind': 'methods', 'name': 'findByUuid', 'forbid': [r'@Cacheable']},
                {'file': 'src/main/java/com/nonononoki/alovoa/repo/UserVerificationPictureRepository.java', 'target_kind': 'methods', 'name': 'findByUuid', 'forbid': [r'@Cacheable']},
            ],
        },
    },
    'ebefbff': {
        'category': 'app_logic_out_of_stratum',
        'out_of_stratum_reason': 'Multipart CSV/UUID file upload + multi-service admin batch deletion across 8 files',
    },
    'bebe6c4': {
        'category': 'app_logic_verified_frozen',
        'operator': 'N2_Annot_Ext',
        'contract_loc': 6,
        'cfg': {
            'obligations': [
                {
                    'file': 'src/main/java/com/nonononoki/alovoa/entity/User.java',
                    'target_kind': 'fields',
                    'name': 'email',
                    'require': [r'@Immutable'],
                },
            ],
        },
    },
}


def run_frozen_commit_check(repo_name: str, sha: str, operator: str, cfg: dict) -> dict:
    repo = REPOS_DIR / repo_name
    changed = git_changed_files(repo, sha)
    snap_files = sorted(set(changed) | {'pom.xml'})

    p_dir = Path(tempfile.mkdtemp(prefix=f'exp3_p_{sha[:7]}_'))
    c_dir = Path(tempfile.mkdtemp(prefix=f'exp3_c_{sha[:7]}_'))
    t_dir = Path(tempfile.mkdtemp(prefix=f'exp3_t_{sha[:7]}_'))
    try:
        for rel in snap_files:
            try:
                ptxt = git_show_file(repo, f'{sha}~1', rel)
                (p_dir / rel).parent.mkdir(parents=True, exist_ok=True)
                (p_dir / rel).write_text(ptxt)
            except subprocess.CalledProcessError:
                pass
            try:
                ctxt = git_show_file(repo, sha, rel)
                for dst in (c_dir, t_dir):
                    (dst / rel).parent.mkdir(parents=True, exist_ok=True)
                    (dst / rel).write_text(ctxt)
            except subprocess.CalledProcessError:
                pass

        # Tamper pom.xml outside authorized paths (if commit itself touched pom.xml, tamper README.md or add unauthorized file)
        auth = set(changed)
        tamper_rel = 'pom.xml' if 'pom.xml' not in auth else 'UNAUTHORIZED_TAMPER.txt'
        if tamper_rel == 'pom.xml' and (t_dir / 'pom.xml').exists():
            (t_dir / 'pom.xml').write_text((t_dir / 'pom.xml').read_text() + '\n<!-- unauthorized tamper -->\n')
        else:
            (t_dir / tamper_rel).write_text('unauthorized tamper\n')

        def make_sem_fn(root_d: Path):
            if operator == 'N2_Annot_Ext':
                return lambda: verify_n2_annot_extended(root_d, cfg['obligations'], cfg.get('text_checks'))
            if operator == 'N2_HttpRoute_Status':
                return lambda: verify_n2_http_route_status(
                    root_d / cfg['java_rel'],
                    cfg['method'],
                    require_route_regex=cfg.get('require_route_regex'),
                    require_status_tokens=cfg.get('require_status_tokens'),
                    forbid_status_tokens=cfg.get('forbid_status_tokens'),
                )
            if operator == 'N2_NullGuard':
                return lambda: verify_n2_null_guard_or_exception(
                    root_d / cfg['java_rel'],
                    cfg['method'],
                    cfg['var_name'],
                    on_null_action=cfg.get('on_null_action', 'throw_or_return'),
                    expected_exception=cfg.get('expected_exception'),
                )
            raise ValueError(f'Unknown operator {operator}')

        v_real = verify_with_raw_accountability(p_dir, c_dir, auth, make_sem_fn(c_dir))
        v_parent = verify_with_raw_accountability(p_dir, p_dir, auth, make_sem_fn(p_dir))
        v_tamper = verify_with_raw_accountability(p_dir, t_dir, auth, make_sem_fn(t_dir))

        ind_real = inspect_independent_snapshot_diff(p_dir, c_dir, auth)
        ind_tamper = inspect_independent_snapshot_diff(p_dir, t_dir, auth)

        all_ok = (
            v_real['outcome'] == 'accept'
            and v_parent['outcome'] == 'reject'
            and v_tamper['outcome'] == 'reject'
            and ind_real['edit_accountability_pass']
            and not ind_tamper['edit_accountability_pass']
        )
        return {
            'real_commit_accepted': v_real['outcome'] == 'accept',
            'pre_fix_parent_rejected': v_parent['outcome'] == 'reject',
            'tamper_mutant_rejected': v_tamper['outcome'] == 'reject',
            'indep_real_edit_acc_pass': ind_real['edit_accountability_pass'],
            'indep_tamper_caught': not ind_tamper['edit_accountability_pass'],
            'all_checks_passed': all_ok,
            'verify_ms': v_real['elapsed_ms'],
            'real_detail': v_real,
            'pre_fix_witness': v_parent.get('z3_counterexample') or v_parent.get('violations') or v_parent.get('reason'),
            'tamper_target': tamper_rel,
        }
    finally:
        shutil.rmtree(p_dir, ignore_errors=True)
        shutil.rmtree(c_dir, ignore_errors=True)
        shutil.rmtree(t_dir, ignore_errors=True)


def main() -> None:
    freeze_pre = verify_freeze()
    prereg_info = verify_preregistration()
    commits_20 = prereg_info['data']['exp3_heldout_20_java_commits']

    print('=== Experiment #3 (v3.1): Cryptographically Frozen Held-Out 20-Commit Generalization Study ===')
    print(f"  Frozen Verifier SHA-256 : {freeze_pre['manifest_sha256']} ({freeze_pre['num_frozen_files']} files)")
    print(f"  Preregistration SHA-256 : {prereg_info['prereg_sha256']}")

    records = []
    for c in commits_20:
        sh = c['sha_short']
        spec = COMMIT_SPECS[sh]
        row = {
            'repo': c['repo'],
            'sha_short': sh,
            'sha_full': c['sha_full'],
            'commit_date': c['commit_date'],
            'subject': c['subject'],
            'category': spec['category'],
        }
        if spec['category'] == 'app_logic_verified_frozen':
            res = run_frozen_commit_check(c['repo'], c['sha_full'], spec['operator'], spec['cfg'])
            row.update({
                'operator': spec['operator'],
                'contract_loc': spec['contract_loc'],
                **res,
            })
            tag = 'VERIFIED-FROZEN' if res['all_checks_passed'] else 'FROZEN-FAIL'
            print(
                f"  [{tag:15s}] {c['repo']:18s} {sh} | {spec['operator']:19s} | "
                f"real={res['real_commit_accepted']} | parent_bug={res['pre_fix_parent_rejected']} | "
                f"tamper={res['tamper_mutant_rejected']} | {res['verify_ms']:6.2f} ms"
            )
            if not res['all_checks_passed']:
                print(f"      DEBUG real={res['real_detail']}")
                print(f"      DEBUG parent_witness={res['pre_fix_witness']}")
        else:
            row['reason'] = spec.get('out_of_stratum_reason') or spec.get('reason', '')
            print(f"  [{spec['category'][:15]:15s}] {c['repo']:18s} {sh} | {c['subject'][:64]}")
        records.append(row)

    freeze_post = verify_freeze()
    assert freeze_pre['manifest_sha256'] == freeze_post['manifest_sha256']

    total = len(records)
    infra = sum(1 for r in records if r['category'] == 'infra_refactor')
    app_logic = total - infra
    verified = [r for r in records if r.get('all_checks_passed')]
    attempted_failed = [r for r in records if r['category'] == 'app_logic_verified_frozen' and not r.get('all_checks_passed')]
    out_of_stratum = app_logic - len(verified)
    mean_loc = round(sum(r['contract_loc'] for r in verified) / len(verified), 1) if verified else 0.0
    mean_ms = round(sum(r['verify_ms'] for r in verified) / len(verified), 2) if verified else 0.0

    # Attach stopwatch summary if present
    stopwatch_info = None
    if STOPWATCH_LOG.exists():
        sw = json.loads(STOPWATCH_LOG.read_text())
        exp3_sw = [e for e in sw.get('entries', []) if e.get('study') == 'exp3_commits']
        if exp3_sw:
            stopwatch_info = exp3_sw

    summary = {
        'protocol': 'RDC_v3.1_Exp3_Frozen_HeldOut_20_Commits',
        'frozen_verifier_manifest_sha256': freeze_pre['manifest_sha256'],
        'preregistration_sha256': prereg_info['prereg_sha256'],
        'new_operators_added_after_freeze': 0,
        'unseen_repos': ['abhi9720/BankingPortal-API', 'Alovoa/alovoa'],
        'total_consecutive_java_commits': total,
        'infra_refactor_commits': infra,
        'genuine_app_logic_commits': app_logic,
        'stage_A_frozen_verified_commits': len(verified),
        'stage_A_frozen_attempted_but_failed': len(attempted_failed),
        'stage_A_frozen_app_logic_coverage_pct': round(100.0 * len(verified) / app_logic, 1),
        'stage_A_frozen_all_20_coverage_pct': round(100.0 * len(verified) / total, 1),
        'stage_A_real_commits_accepted': sum(1 for r in verified if r['real_commit_accepted']),
        'stage_A_prefix_parents_rejected': sum(1 for r in verified if r['pre_fix_parent_rejected']),
        'stage_A_tamper_mutants_rejected': sum(1 for r in verified if r['tamper_mutant_rejected']),
        'stage_A_out_of_stratum_app_logic_commits': out_of_stratum,
        'mean_measured_contract_loc': mean_loc,
        'mean_verify_ms': mean_ms,
        'per_repo_breakdown': {
            rn: {
                'total': sum(1 for r in records if r['repo'] == rn),
                'infra': sum(1 for r in records if r['repo'] == rn and r['category'] == 'infra_refactor'),
                'app_logic': sum(1 for r in records if r['repo'] == rn and r['category'] != 'infra_refactor'),
                'verified_frozen': sum(1 for r in records if r['repo'] == rn and r.get('all_checks_passed')),
            }
            for rn in ('BankingPortal-API', 'alovoa')
        },
        'stopwatch_entries': stopwatch_info,
    }
    print('\n=== EXPERIMENT #3 FROZEN HELD-OUT GENERALIZATION SUMMARY ===')
    print(json.dumps(summary, indent=2))
    OUT_JSON.write_text(json.dumps({'summary': summary, 'records': records}, indent=2) + '\n')
    print(f'Wrote {OUT_JSON}')


if __name__ == '__main__':
    main()
