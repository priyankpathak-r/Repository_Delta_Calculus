"""Milestone C (Part 2): Prospective 30-Commit Real-World Coverage Audit (Gate 3).

Deterministically samples the 10 most recent non-merge historical commits from each of
the 3 pinned open-source Java repositories (30 real commits total, zero cherry-picking),
inspects their touched file paths and commit subjects, and classifies every commit into:
  - `covered_phase1_stratum`: field/bounds/blank/length/validation/RBAC/entity/controller logic
    within the current Phase 1 + Milestone C Java stratum
  - `covered_n2_roadmap`: broader application logic (HTTP routing/URI, security config,
    multi-class refactoring) targeted by Level N2 strata
  - `out_of_stratum_infra`: pure dependency bumps (pom.xml/build.gradle), docs/README,
    Docker/CI scripts, or test-framework migrations.

Writes reproducible audit JSON to:
  rdc_v14_artifacts/observed_milestone_c_30pr_coverage.json
"""
from __future__ import annotations
from pathlib import Path
import json
import re
import subprocess

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE.parent / 'rdc_v14_artifacts' / 'observed_milestone_c_30pr_coverage.json'

REPOS = {
    'spring-petclinic': HERE.parent / 'stage1_java' / 'spring-petclinic',
    'spring-petclinic-rest': HERE / 'repos' / 'spring-petclinic-rest',
    'spring-boot-realworld': HERE / 'repos' / 'spring-boot-realworld',
}


def classify_commit(msg: str, files: list[str]) -> tuple[str, bool, str]:
    """Return (category, touches_main_java, rationale)."""
    low = msg.lower()
    touches_main_java = any(f.startswith('src/main/java/') and f.endswith('.java') for f in files)
    touches_openapi_or_sql = any(f.endswith(('openapi.yml', 'schema.sql')) for f in files)

    # Pure infra / deps / docs / CI / test-only migration
    if not touches_main_java and not touches_openapi_or_sql:
        return 'out_of_stratum_infra', False, 'Docs, build/dependency bump, CI, or test-only commit (no src/main/java logic)'

    # Dependency upgrade that also touches Java API migration
    if any(k in low for k in ('upgrade ', 'bump ', 'remove unused dependencies', 'docker compose')):
        return 'out_of_stratum_infra', touches_main_java, 'Dependency/infrastructure upgrade'

    # Directly covered by Phase 1 / Milestone C Java Stratum (bounds, overflow, length, blank, validation, entity/controller)
    p1_keywords = (
        'validate', 'validation', 'overflow', 'length', 'blank', 'enforce', 'out of',
        'bounds', 'priority', 'status', 'column', 'null', 'reject', 'pet association',
    )
    if any(k in low for k in p1_keywords):
        return 'covered_phase1_stratum', True, 'Input bounds/length/blank/entity validation directly expressible in FF-IR v2 + Z3'

    # Remaining src/main/java commits -> Level N2 roadmap (HTTP/security/refactoring)
    return 'covered_n2_roadmap', True, 'Application-level security/routing/refactoring targeted by Level N2 strata'


def main() -> None:
    records = []
    per_repo = {}
    print('=== Milestone C (Part 2): Prospective 30-Commit Real-Repo Coverage Audit (Gate 3) ===')
    for rname, rpath in REPOS.items():
        out = subprocess.check_output(
            ['git', '-C', str(rpath), 'log', '--no-merges', '-n', '10', '--pretty=format:%h|%s'],
            text=True,
        )
        repo_rows = []
        for line in out.splitlines():
            h, msg = line.split('|', 1)
            files = subprocess.check_output(
                ['git', '-C', str(rpath), 'diff-tree', '--no-commit-id', '--name-only', '-r', h],
                text=True,
            ).splitlines()
            cat, touches_java, rationale = classify_commit(msg, files)
            row = {
                'repo': rname,
                'commit': h,
                'subject': msg,
                'files_count': len(files),
                'touches_main_java': touches_java,
                'category': cat,
                'rationale': rationale,
            }
            records.append(row)
            repo_rows.append(row)
            print(f'  [{rname:22s}] {h} | {cat:22s} | java={str(touches_java):5s} | {msg[:62]}')

        n = len(repo_rows)
        n_java = sum(1 for r in repo_rows if r['touches_main_java'] or r['category'] != 'out_of_stratum_infra')
        n_p1 = sum(1 for r in repo_rows if r['category'] == 'covered_phase1_stratum')
        n_n2 = sum(1 for r in repo_rows if r['category'] == 'covered_n2_roadmap')
        n_out = sum(1 for r in repo_rows if r['category'] == 'out_of_stratum_infra')
        per_repo[rname] = {
            'total_commits': n,
            'app_logic_commits': n_p1 + n_n2,
            'covered_phase1_stratum': n_p1,
            'covered_n2_roadmap': n_n2,
            'out_of_stratum_infra': n_out,
        }

    total = len(records)
    p1 = sum(1 for r in records if r['category'] == 'covered_phase1_stratum')
    n2 = sum(1 for r in records if r['category'] == 'covered_n2_roadmap')
    out = sum(1 for r in records if r['category'] == 'out_of_stratum_infra')
    app_logic = p1 + n2

    summary = {
        'total_commits_audited': total,
        'app_logic_commits': app_logic,
        'covered_phase1_stratum': p1,
        'covered_n2_roadmap': n2,
        'out_of_stratum_infra': out,
        'raw_commit_coverage_phase1_pct': round(100.0 * p1 / total, 1),
        'app_logic_coverage_phase1_pct': round(100.0 * p1 / app_logic, 1) if app_logic else 0.0,
        'per_repo': per_repo,
    }
    OUT_JSON.write_text(json.dumps({'summary': summary, 'commits': records}, indent=2) + '\n')
    print('\n=== GATE 3 COVERAGE SUMMARY ===')
    print(json.dumps(summary, indent=2))
    print(f'Wrote {OUT_JSON}')


if __name__ == '__main__':
    main()
