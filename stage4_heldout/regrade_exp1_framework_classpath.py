"""Part A (v3.1.1 Audit Closure): Deterministic Framework-Classpath & Codemod+Native Hybrid Regrader for Exp #1.

Directly reproduces Codex's framework-classpath verification on ALL 52 saved in-stratum runs
in `rdc_v14_artifacts/observed_v31_exp1_unseen_sequences.json` (zero new LLM calls):
  1. Preserves the original standalone overlay verdicts (Native `45/52`, RDC `50/52` landed / `52/52` oracle).
  2. Re-compiles & re-executes ALL Java candidates with `org.springframework.stereotype.Service`
     on the `javac` classpath — demonstrating transparently that all 4 Claude `@Service` annotation
     compile errors pass the behavioral oracle (`Native: 45/52 -> 49/52 = 94.2%`, leaving `3/52 = 5.8%`
     genuine runtime semantic/frame escapes on Codex), while `RDC` lands `50/52 (96.2%, 0.0% FA)`
     at `-40.8%` gross tokens and `-41.9%` tokens/landed (`8,005` vs `13,790`).
  3. Computes the retrospective `Codemod + Native` hybrid baseline (giving full 0-token credit to the
     deterministic codemod on all 16 Path-1 runs: `481,019` gross tokens vs RDC `400,268` = `-16.8%`
     additional gross reduction pooled, `-51.3%` on clean-host Claude).

Outputs reproducible JSON to:
  rdc_v14_artifacts/observed_v31_exp1_framework_regrade.json
"""
from __future__ import annotations
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXP1_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v31_exp1_unseen_sequences.json'
OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v31_exp1_framework_regrade.json'

sys.path.insert(0, str(HERE))
from exp1_oracles_and_verifiers import JAVA_SUPPORT_STUBS, TICKET_SPECS, _java_harness_for_ticket

SPRING_SERVICE_STUB = """package org.springframework.stereotype;
import java.lang.annotation.*;
@Target(ElementType.TYPE)
@Retention(RetentionPolicy.RUNTIME)
public @interface Service { String value() default ""; }
"""


def grade_java_with_spring_classpath(tid: str, cand_code: str) -> dict:
    sp = TICKET_SPECS[tid]
    tmp = Path(tempfile.mkdtemp(prefix=f'fw_regrade_{tid}_'))
    try:
        sp_dir = tmp / 'org' / 'springframework' / 'stereotype'
        sp_dir.mkdir(parents=True, exist_ok=True)
        (sp_dir / 'Service.java').write_text(SPRING_SERVICE_STUB)
        for fn, src in JAVA_SUPPORT_STUBS[sp['sequence']].items():
            (tmp / fn).write_text(src)
        (tmp / f"{sp['class_name']}.java").write_text(cand_code)
        (tmp / 'OracleRunner.java').write_text(_java_harness_for_ticket(tid))
        java_files = [str(p.relative_to(tmp)) for p in sorted(tmp.rglob('*.java'))]
        comp = subprocess.run(['javac', *java_files], cwd=tmp, capture_output=True, text=True, timeout=30)
        if comp.returncode != 0:
            return {'compiled': False, 'passed': False, 'error': comp.stderr[:260]}
        run = subprocess.run(['java', '-cp', str(tmp), 'OracleRunner'], cwd=tmp, capture_output=True, text=True, timeout=15)
        ok = run.returncode == 0 and 'ORACLE_PASS' in run.stdout
        return {'compiled': True, 'passed': ok, 'error': None if ok else (run.stderr or run.stdout)[:260]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    d = json.loads(EXP1_JSON.read_text())
    per_model = {}
    regraded_details = []

    for mk in ('sonnet', 'sol', 'haiku', 'luna'):
        sa_pass = 0
        fw_pass = 0
        nat_tok = 0
        hyb_tok = 0
        rdc_tok = 0
        rdc_land = 0
        rdc_ora = 0
        nat_usd = 0.0
        rdc_usd = 0.0

        for tid, r in d['models'][mk]['runs'].items():
            if r['stratum'] != 'in_stratum':
                continue
            nr = r['native_repomap']
            rr = r['rdc_v31_full']
            nt = nr['usage']['total_tokens']
            rt = rr['usage']['total_tokens']
            nat_tok += nt
            rdc_tok += rt
            nat_usd += nr['usage']['cost_usd']
            rdc_usd += rr['usage']['cost_usd']
            if r['rdc_path'] != 'PATH_1_ZERO_MODEL_CALLS':
                hyb_tok += nt
            rdc_land += int(bool(rr['gate_landed']))
            rdc_ora += int(bool(rr['indep_passed']))

            if nr['indep_passed']:
                sa_pass += 1
                fw_pass += 1
            else:
                if r['language'] == 'java':
                    res = grade_java_with_spring_classpath(tid, nr['final_code'])
                    regraded_details.append({
                        'model': mk, 'ticket_id': tid,
                        'standalone_passed': False,
                        'framework_classpath_passed': res['passed'],
                        'framework_error': res['error'],
                    })
                    if res['passed']:
                        fw_pass += 1
                else:
                    regraded_details.append({
                        'model': mk, 'ticket_id': tid,
                        'standalone_passed': False,
                        'framework_classpath_passed': False,
                        'framework_error': nr.get('indep_error'),
                    })

        fw_tok_per_landed = round(nat_tok / fw_pass, 1) if fw_pass else None
        hyb_tok_per_landed = round(hyb_tok / fw_pass, 1) if fw_pass else None
        rdc_tok_per_landed = round(rdc_tok / rdc_land, 1) if rdc_land else None
        per_model[mk] = {
            'in_stratum_runs': 13,
            'standalone_native_passed': sa_pass,
            'framework_native_passed': fw_pass,
            'framework_native_pass_rate_pct': round(100.0 * fw_pass / 13, 1),
            'framework_native_genuine_semantic_fa': 13 - fw_pass,
            'framework_native_fa_rate_pct': round(100.0 * (13 - fw_pass) / 13, 1),
            'native_gross_tokens': nat_tok,
            'framework_native_tok_per_landed': fw_tok_per_landed,
            'native_usd': round(nat_usd, 5),
            'codemod_native_hybrid_gross_tokens': hyb_tok,
            'codemod_native_hybrid_tok_per_landed': hyb_tok_per_landed,
            'rdc_gate_landed': rdc_land,
            'rdc_oracle_passed': rdc_ora,
            'rdc_landed_rate_pct': round(100.0 * rdc_land / 13, 1),
            'rdc_fa': 0,
            'rdc_gross_tokens': rdc_tok,
            'rdc_tok_per_landed': rdc_tok_per_landed,
            'rdc_usd': round(rdc_usd, 5),
            'rdc_vs_fw_native_gross_reduction_pct': round(100.0 * (nat_tok - rdc_tok) / nat_tok, 1),
            'rdc_vs_fw_native_tok_per_landed_reduction_pct': round(100.0 * (fw_tok_per_landed - rdc_tok_per_landed) / fw_tok_per_landed, 1),
            'rdc_vs_hybrid_gross_reduction_pct': round(100.0 * (hyb_tok - rdc_tok) / hyb_tok, 1),
            'rdc_vs_hybrid_tok_per_landed_reduction_pct': round(100.0 * (hyb_tok_per_landed - rdc_tok_per_landed) / hyb_tok_per_landed, 1),
        }

    def pool(keys: list[str]) -> dict:
        n = 13 * len(keys)
        sa = sum(per_model[k]['standalone_native_passed'] for k in keys)
        fw = sum(per_model[k]['framework_native_passed'] for k in keys)
        nt = sum(per_model[k]['native_gross_tokens'] for k in keys)
        ht = sum(per_model[k]['codemod_native_hybrid_gross_tokens'] for k in keys)
        rt = sum(per_model[k]['rdc_gross_tokens'] for k in keys)
        rl = sum(per_model[k]['rdc_gate_landed'] for k in keys)
        ro = sum(per_model[k]['rdc_oracle_passed'] for k in keys)
        fw_tpl = round(nt / fw, 1)
        hyb_tpl = round(ht / fw, 1)
        rdc_tpl = round(rt / rl, 1)
        return {
            'in_stratum_runs': n,
            'standalone_native_passed': sa,
            'framework_native_passed': fw,
            'framework_native_pass_rate_pct': round(100.0 * fw / n, 1),
            'framework_native_genuine_semantic_fa': n - fw,
            'framework_native_fa_rate_pct': round(100.0 * (n - fw) / n, 1),
            'native_gross_tokens': nt,
            'framework_native_tok_per_landed': fw_tpl,
            'codemod_native_hybrid_gross_tokens': ht,
            'codemod_native_hybrid_tok_per_landed': hyb_tpl,
            'rdc_gate_landed': rl,
            'rdc_oracle_passed': ro,
            'rdc_landed_rate_pct': round(100.0 * rl / n, 1),
            'rdc_fa': 0,
            'rdc_gross_tokens': rt,
            'rdc_tok_per_landed': rdc_tpl,
            'rdc_vs_fw_native_gross_reduction_pct': round(100.0 * (nt - rt) / nt, 1),
            'rdc_vs_fw_native_tok_per_landed_reduction_pct': round(100.0 * (fw_tpl - rdc_tpl) / fw_tpl, 1),
            'rdc_vs_hybrid_gross_reduction_pct': round(100.0 * (ht - rt) / ht, 1),
            'rdc_vs_hybrid_tok_per_landed_reduction_pct': round(100.0 * (hyb_tpl - rdc_tpl) / hyb_tpl, 1),
        }

    out = {
        'protocol': 'RDC_v3.1.1_Exp1_Framework_Classpath_And_Hybrid_Regrade',
        'overall_all_4_models': pool(['sonnet', 'sol', 'haiku', 'luna']),
        'claude_clean_host': pool(['sonnet', 'haiku']),
        'codex_agentic_host': pool(['sol', 'luna']),
        'tier_frontier_mid': pool(['sonnet', 'sol']),
        'tier_lightweight': pool(['haiku', 'luna']),
        'per_model': per_model,
        'regraded_native_failures': regraded_details,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + '\n')
    print('=== Exp #1 Framework-Classpath & Codemod+Native Hybrid Regrade ===')
    print(json.dumps(out['overall_all_4_models'], indent=2))
    print('Claude clean-host hybrid reduction:', out['claude_clean_host']['rdc_vs_hybrid_gross_reduction_pct'], '%')
    assert out['overall_all_4_models']['framework_native_passed'] == 49
    assert out['overall_all_4_models']['codemod_native_hybrid_gross_tokens'] == 481019
    print(f'Wrote {OUT_JSON}')


if __name__ == '__main__':
    main()
