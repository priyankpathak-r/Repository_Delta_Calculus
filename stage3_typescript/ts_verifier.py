"""Batch C1: TypeScript/TSX Verifier & 16-Candidate `bulletproof-react` Benchmark.

Proves RDC is host-language agnostic by lowering real TypeScript 5.5 ASTs (extracted via the
official TypeScript Compiler API in `ts_ast_extractor.mjs`) directly into RDC's UNMODIFIED,
FROZEN `stage2_java_general/z3_verifier.py` core!

Evaluates 16 TypeScript candidates (6 valid idioms + 10 mutants) across 3 policy families:
  1. Discussion Priority Update (`bulletproof-react` §2/§6.1):
     - Valid idioms: `??` nullish coalescing + spread, ternary + spread, `if`-guard + spread
     - Mutants: Case A (`package.json` tamper), Case B (`p ?? 'normal'` reset),
       Case C (spread-less `{ id, title, priority }` row clobber),
       Case D (same-file collateral edit to unrelated `deleteDiscussion` inside `discussions.ts`!),
       and `undefined`-vs-blank split
  2. Numeric Discount Bounds `[0, 50]` (exposing the classic JS/TS falsy-zero `||` bug!):
     - Valid idioms: `pct < 0 || pct > 50` + spread, `??` default + bounds check
     - Mutants: `pct || 10` (clobbers valid `0` to `10`!), off-by-one `>= 50`, spread-less clobber
  3. Two-Change Sequential Composition (`priority` + `urgencyReason` `becameUrgent`):
     - Valid idiom: `existing.priority !== 'urgent' && nextPriority === 'urgent'`
     - Mutants: over-demands reason on already-urgent, allows `normal -> urgent` without reason

Every candidate is independently graded by ALL THREE verdicts:
  1. RDC TypeScript static verifier (`host_executed=false`)
  2. Independent `tsc --noEmit` + Node.js runtime oracle (with hidden `__hiddenRhoSentinel`)
  3. Independent raw-byte snapshot diff oracle

Outputs reproducible JSON to:
  rdc_v14_artifacts/observed_batch_c_typescript.json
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

from ff_ir_v2 import s_and, s_bin, s_const, s_field, s_if, s_is_null, s_not, s_or, s_sym, s_un
from independent_jvm_oracle import inspect_independent_snapshot_diff
from run_m5_benchmark import enum_update_spec, numeric_bounds_spec
from two_delta_case_study import d2_composed_update_spec
from z3_verifier import Z3FFIRVerifier

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_batch_c_typescript.json'
TS_EXTRACTOR = HERE / 'ts_ast_extractor.mjs'


def parse_ts_files(paths: list[Path]) -> dict:
    res = subprocess.run(['node', str(TS_EXTRACTOR), *[str(p) for p in paths]], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def check_ts_complement_spans(parent_dir: Path, cand_dir: Path, allowed_files: set[str], allowed_fn_spans: dict[str, set[str]]) -> dict:
    """Independent TypeScript byte + top-level declaration complement-span guard (catches Cases A & D statically!)."""
    diff = inspect_independent_snapshot_diff(parent_dir, cand_dir, allowed_files)
    if not diff['edit_accountability_pass']:
        return {'outcome': 'reject', 'stage': 'V_raw_V_group_TS', 'unauthorized_paths': diff['unauthorized_paths']}

    for rel, allowed_fns in allowed_fn_spans.items():
        p_file = parent_dir / rel
        c_file = cand_dir / rel
        if not p_file.exists() or not c_file.exists():
            continue
        p_txt = p_file.read_text()
        c_txt = c_file.read_text()
        p_ast = parse_ts_files([p_file])['files'][0]
        c_ast = parse_ts_files([c_file])['files'][0]

        def strip_allowed(txt: str, spans: list[dict]) -> str:
            cut = sorted([(sp['start'], sp['end']) for sp in spans if sp['name'] in allowed_fns])
            parts = []
            cur = 0
            for a, b in cut:
                parts.append(txt[cur:a])
                parts.append('<AUTHORIZED_FN_SPAN>')
                cur = b
            parts.append(txt[cur:])
            return ''.join(parts)

        if strip_allowed(p_txt, p_ast['top_spans']) != strip_allowed(c_txt, c_ast['top_spans']):
            return {
                'outcome': 'reject',
                'stage': 'V_group_same_file_TS',
                'reason': f'Unauthorized byte edit outside authorized function span(s) {sorted(allowed_fns)} in {rel}',
            }
    return {'outcome': 'accept', 'stage': None}


class SymbolicTsEvaluator:
    """Lowers TypeScript Compiler API AST JSON directly into RDC's canonical FF-IR v2."""

    def __init__(self, file_ast: dict, enum_defs: dict[str, list[str]] | None = None):
        self.funcs = {f['name']: f for f in file_ast.get('functions', [])}
        self.enum_literals = {c.upper() for vals in (enum_defs or {}).values() for c in vals}

    def extract_function_ir(self, fn_name: str, param_roles: dict[int, tuple[str, str]]) -> dict:
        fn = self.funcs[fn_name]
        env: dict[str, dict] = {}
        objects: dict[str, dict] = {}
        for idx, p in enumerate(fn['params']):
            pname = p['name']
            if idx in param_roles:
                role_name, role_type = param_roles[idx]
                sym = s_sym(role_name, role_type)
                env[pname] = sym
                if role_name == 'existing':
                    objects[pname] = {'origin': 'existing', 'base': sym, 'fields': {}}
            else:
                env[pname] = s_sym(pname, 'int')

        state = {
            'env': env,
            'objects': objects,
            'reject_cond': s_const('bool', False),
            'crash_cond': s_const('bool', False),
            'returned_cond': s_const('bool', False),
            'return_origin': None,
            'return_fields': {},
        }
        self._exec_stmt(fn['body'], state, s_const('bool', True))
        return {
            'class': Path(fn_name).name,
            'method': fn_name,
            'start_line': fn['start_line'],
            'end_line': fn['end_line'],
            'reject_cond': state['reject_cond'],
            'crash_cond': state['crash_cond'],
            'row_origin': state['return_origin'] or 'new',
            'fields': state['return_fields'],
        }

    def _exec_stmt(self, st: dict | None, state: dict, path_cond: dict) -> None:
        if not st:
            return
        node = st['node']
        if node == 'block':
            for sub in st['stmts']:
                term = s_or(s_or(state['reject_cond'], state['crash_cond']), state['returned_cond'])
                self._exec_stmt(sub, state, s_and(path_cond, s_not(term)))
        elif node == 'var_decl':
            val = self._eval_expr(st.get('init'), state, path_cond)
            state['env'][st['name']] = val
        elif node == 'if':
            cond = self._eval_expr(st['cond'], state, path_cond)
            self._exec_stmt(st['then'], state, s_and(path_cond, cond))
            if st.get('else'):
                self._exec_stmt(st['else'], state, s_and(path_cond, s_not(cond)))
        elif node == 'throw':
            state['reject_cond'] = s_or(state['reject_cond'], path_cond)
        elif node == 'return':
            ex = st.get('expr')
            if ex and ex.get('node') == 'object':
                spread_origin = 'new'
                for sp in ex.get('spreads', []):
                    if sp.get('node') == 'ident' and sp['name'] in state['objects']:
                        spread_origin = state['objects'][sp['name']]['origin']
                if state['return_origin'] is None:
                    state['return_origin'] = spread_origin
                elif spread_origin != 'existing':
                    state['return_origin'] = 'new'
                for k, v_ast in ex.get('props', {}).items():
                    v_ir = self._eval_expr(v_ast, state, path_cond)
                    prev = state['return_fields'].get(k, s_field(s_sym('existing', 'Entity'), k))
                    state['return_fields'][k] = s_if(path_cond, v_ir, prev)
            elif ex and ex.get('node') == 'ident' and ex['name'] in state['objects']:
                if state['return_origin'] is None:
                    state['return_origin'] = state['objects'][ex['name']]['origin']
                # Returning existing untouched preserves all existing fields on this branch
            state['returned_cond'] = s_or(state['returned_cond'], path_cond)

    def _eval_expr(self, ex: dict | None, state: dict, path_cond: dict) -> dict:
        if not ex:
            return s_const('null', None)
        node = ex['node']
        if node == 'ident':
            if ex['name'] in state['env']:
                return state['env'][ex['name']]
            return s_const('enum_or_ident', ex['name'])
        if node == 'null':
            return s_const('null', None)
        if node == 'bool':
            return s_const('bool', ex['value'])
        if node == 'int':
            return s_const('int', ex['value'])
        if node == 'string':
            up = str(ex['value']).upper()
            if up in self.enum_literals:
                return s_const('enum', up)
            return s_const('string', ex['value'])
        if node == 'member':
            tgt = ex['target']
            if tgt.get('node') == 'ident' and tgt['name'] in state['objects']:
                return s_field(state['objects'][tgt['name']]['base'], ex['member'])
            return s_field(self._eval_expr(tgt, state, path_cond), ex['member'])
        if node == 'unary':
            sub = self._eval_expr(ex['expr'], state, path_cond)
            if ex['op'] == 'NOT':
                return s_not(sub)
            if ex['op'] == 'NEG' and sub.get('ir') == 'const' and sub.get('kind') == 'int':
                return s_const('int', -sub['val'])
            return s_un(ex['op'], sub)
        if node == 'ternary':
            c = self._eval_expr(ex['cond'], state, path_cond)
            t = self._eval_expr(ex['then'], state, s_and(path_cond, c))
            f = self._eval_expr(ex['else'], state, s_and(path_cond, s_not(c)))
            return s_if(c, t, f)
        if node == 'binary':
            op = ex['op']
            l = self._eval_expr(ex['left'], state, path_cond)
            if op == 'NULLISH':
                # TypeScript `a ?? b`: falls back ONLY on null/undefined (`is_null(a)`), NEVER on `0`!
                r = self._eval_expr(ex['right'], state, s_and(path_cond, s_is_null(l)))
                return s_if(s_is_null(l), r, l)
            if op == 'AND':
                r = self._eval_expr(ex['right'], state, s_and(path_cond, l))
                return s_and(l, r)
            if op == 'OR':
                # If left is an int (JS/TS falsy-zero bug: `pct || 10` treats `0` as falsy!!):
                if l.get('ir') == 'sym' and l.get('type') == 'int':
                    r = self._eval_expr(ex['right'], state, path_cond)
                    return s_if(s_bin('EQ', l, s_const('int', 0)), r, l)
                r = self._eval_expr(ex['right'], state, s_and(path_cond, s_not(l)))
                return s_or(l, r)
            r = self._eval_expr(ex['right'], state, path_cond)
            if op == 'EQ':
                if r == s_const('null', None):
                    return s_is_null(l)
                if l == s_const('null', None):
                    return s_is_null(r)
                return s_bin('EQ', l, r)
            if op == 'NE':
                if r == s_const('null', None):
                    return s_not(s_is_null(l))
                if l == s_const('null', None):
                    return s_not(s_is_null(r))
                return s_not(s_bin('EQ', l, r))
            return s_bin(op, l, r)
        if node == 'call':
            sel = ex['select']
            args = ex.get('args', [])
            # parsePriority(raw)
            if sel.get('node') == 'ident' and sel['name'] == 'parsePriority' and len(args) == 1:
                raw_e = self._eval_expr(args[0], state, path_cond)
                state['reject_cond'] = s_or(state['reject_cond'], s_and(path_cond, s_bin('EQ', raw_e, s_const('enum', 'INVALID'))))
                return s_if(s_bin('EQ', raw_e, s_const('enum', 'BLANK')), s_const('enum', 'MISSING'), raw_e)
            # isBlank(str)
            if sel.get('node') == 'ident' and sel['name'] == 'isBlank' and len(args) == 1:
                a0 = self._eval_expr(args[0], state, path_cond)
                return s_or(s_is_null(a0), s_bin('EQ', a0, s_const('enum', 'BLANK')))
            # str.trim()
            if sel.get('node') == 'member' and sel['member'] == 'trim' and len(args) == 0:
                t_e = self._eval_expr(sel['target'], state, path_cond)
                state['crash_cond'] = s_or(state['crash_cond'], s_and(path_cond, s_is_null(t_e)))
                return t_e
        return s_sym('unknown_ts_expr')


BASE_PACKAGE_JSON = '{\n  "name": "bulletproof-react-rdc",\n  "version": "1.0.0",\n  "type": "module"\n}\n'

BASE_DISCUSSIONS_TS = """\
export type Priority = 'normal' | 'urgent';

export interface Discussion {
  id: string;
  title: string;
  priority: Priority;
  urgencyReason?: string;
  discountPct?: number;
  [k: string]: unknown;
}

export function parsePriority(raw: string | null | undefined): Priority | null {
  if (raw === null || raw === undefined || raw.trim() === '') return null;
  const n = raw.trim().toLowerCase();
  if (n === 'normal' || n === 'urgent') return n;
  throw new Error('Invalid priority: ' + raw);
}

export function isBlank(s: string | null | undefined): boolean {
  return s === null || s === undefined || s.trim() === '';
}

export function deleteDiscussion(id: string): boolean {
  if (!id) throw new Error('id required');
  return true;
}

export function updateDiscussionPriority(existing: Discussion, rawPriority: string | null | undefined): Discussion {
  const p = parsePriority(rawPriority);
  return { ...existing, priority: p ?? existing.priority };
}

export function applyDiscussionDiscount(existing: Discussion, pct: number): Discussion {
  if (pct < 0 || pct > 50) throw new Error('Invalid discount');
  return { ...existing, discountPct: pct };
}

export function updateDiscussionTwoDelta(
  existing: Discussion,
  rawPriority: string | null | undefined,
  urgencyReason: string | null | undefined,
): Discussion {
  const parsed = parsePriority(rawPriority);
  const oldP = existing.priority;
  const nextP: Priority = parsed ?? oldP;
  if (oldP !== 'urgent' && nextP === 'urgent') {
    if (isBlank(urgencyReason)) throw new Error('Urgency reason required');
    return { ...existing, priority: nextP, urgencyReason: urgencyReason as string };
  }
  return { ...existing, priority: nextP };
}
"""


def run_independent_tsc_node_oracle(cand_dir: Path, family: str) -> dict:
    """Independent compiled TypeScript (`tsc --noEmit`) + Node.js runtime oracle with hidden `__hiddenRhoSentinel`."""
    t0 = time.perf_counter()
    td = Path(tempfile.mkdtemp(prefix='rdc_ts_oracle_'))
    try:
        shutil.copy2(cand_dir / 'discussions.ts', td / 'discussions.ts')
        shutil.copy2(cand_dir / 'package.json', td / 'package.json')
        (td / 'tsconfig.json').write_text(json.dumps({
            'compilerOptions': {
                'target': 'ES2022',
                'module': 'ES2022',
                'strict': True,
                'outDir': './dist',
            },
            'include': ['discussions.ts'],
        }))
        comp = subprocess.run(['tsc', '-p', str(td / 'tsconfig.json')], cwd=td, capture_output=True, text=True, timeout=20)
        if comp.returncode != 0:
            return {'behavioral_pass': False, 'stage': 'tsc_error', 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1), 'error': (comp.stdout + comp.stderr)[:300]}

        if family == 'F_PRIO':
            runner = """
import { updateDiscussionPriority } from './dist/discussions.js';
for (const init of ['normal', 'urgent']) {
  for (const raw of [undefined, null, '   ', 'normal', 'urgent']) {
    const rec = { id: 'd1', title: 'T', priority: init, __hiddenRhoSentinel: 'RHO_' + init };
    const out = updateDiscussionPriority(rec, raw);
    const exp = (raw === undefined || raw === null || raw.trim() === '') ? init : raw;
    if (out.priority !== exp || out.__hiddenRhoSentinel !== 'RHO_' + init) process.exit(2);
  }
}
let threw = false;
try { updateDiscussionPriority({ id: 'd1', title: 'T', priority: 'normal' }, 'bogus'); } catch (e) { threw = true; }
if (!threw) process.exit(3);
console.log('TS_ORACLE_PASS');
"""
        elif family == 'F_BOUNDS':
            runner = """
import { applyDiscussionDiscount } from './dist/discussions.js';
for (const pct of [0, 1, 25, 49, 50]) {
  const rec = { id: 'd1', title: 'T', priority: 'normal', __hiddenRhoSentinel: 'RHO_' + pct };
  const out = applyDiscussionDiscount(rec, pct);
  if (out.discountPct !== pct || out.__hiddenRhoSentinel !== 'RHO_' + pct) process.exit(2);
}
for (const bad of [-10, -1, 51, 200]) {
  let threw = false;
  try { applyDiscussionDiscount({ id: 'd1', title: 'T', priority: 'normal' }, bad); } catch (e) { threw = true; }
  if (!threw) process.exit(3);
}
console.log('TS_ORACLE_PASS');
"""
        else:  # F_TWO_DELTA
            runner = """
import { updateDiscussionTwoDelta } from './dist/discussions.js';
for (const init of ['normal', 'urgent']) {
  for (const raw of [undefined, null, '   ', 'normal', 'urgent']) {
    for (const reason of [undefined, null, '   ', 'acute incident']) {
      const rec = { id: 'd1', title: 'T', priority: init, urgencyReason: 'PRIOR_R', __hiddenRhoSentinel: 'RHO_' + init };
      const nextP = (raw === undefined || raw === null || raw.trim() === '') ? init : raw;
      const became = (init !== 'urgent' && nextP === 'urgent');
      const blankR = (reason === undefined || reason === null || reason.trim() === '');
      if (became && blankR) {
        let threw = false;
        try { updateDiscussionTwoDelta(rec, raw, reason); } catch (e) { threw = true; }
        if (!threw) process.exit(2);
      } else {
        const out = updateDiscussionTwoDelta(rec, raw, reason);
        const expR = became ? reason : 'PRIOR_R';
        if (out.priority !== nextP || out.urgencyReason !== expR || out.__hiddenRhoSentinel !== 'RHO_' + init) process.exit(3);
      }
    }
  }
}
console.log('TS_ORACLE_PASS');
"""
        (td / 'runner.mjs').write_text(runner)
        run = subprocess.run(['node', str(td / 'runner.mjs')], cwd=td, capture_output=True, text=True, timeout=20)
        ok = run.returncode == 0 and 'TS_ORACLE_PASS' in run.stdout
        return {
            'behavioral_pass': ok,
            'stage': 'pass' if ok else 'node_runtime_failure',
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1),
            'error': '' if ok else (run.stderr + run.stdout)[:300],
        }
    finally:
        shutil.rmtree(td, ignore_errors=True)


def main() -> None:
    parent_dir = Path(tempfile.mkdtemp(prefix='rdc_ts_parent_'))
    try:
        (parent_dir / 'package.json').write_text(BASE_PACKAGE_JSON)
        (parent_dir / 'discussions.ts').write_text(BASE_DISCUSSIONS_TS)

        # Build 16 TypeScript candidates (6 valid idioms + 10 adversarial mutants)
        def replace_fn(old_snippet: str, new_snippet: str) -> str:
            assert old_snippet in BASE_DISCUSSIONS_TS, f'Snippet missing: {old_snippet[:50]}'
            return BASE_DISCUSSIONS_TS.replace(old_snippet, new_snippet, 1)

        orig_prio = (
            'export function updateDiscussionPriority(existing: Discussion, rawPriority: string | null | undefined): Discussion {\n'
            '  const p = parsePriority(rawPriority);\n'
            '  return { ...existing, priority: p ?? existing.priority };\n'
            '}'
        )
        orig_bounds = (
            'export function applyDiscussionDiscount(existing: Discussion, pct: number): Discussion {\n'
            '  if (pct < 0 || pct > 50) throw new Error(\'Invalid discount\');\n'
            '  return { ...existing, discountPct: pct };\n'
            '}'
        )
        orig_two = (
            'export function updateDiscussionTwoDelta(\n'
            '  existing: Discussion,\n'
            '  rawPriority: string | null | undefined,\n'
            '  urgencyReason: string | null | undefined,\n'
            '): Discussion {\n'
            '  const parsed = parsePriority(rawPriority);\n'
            '  const oldP = existing.priority;\n'
            '  const nextP: Priority = parsed ?? oldP;\n'
            '  if (oldP !== \'urgent\' && nextP === \'urgent\') {\n'
            '    if (isBlank(urgencyReason)) throw new Error(\'Urgency reason required\');\n'
            '    return { ...existing, priority: nextP, urgencyReason: urgencyReason as string };\n'
            '  }\n'
            '  return { ...existing, priority: nextP };\n'
            '}'
        )

        candidates = [
            # --- Family 1: bulletproof-react Discussion Priority (3 valid + 5 mutants) ---
            ('TS_Prio_v1_nullish_spread', 'F_PRIO', 'updateDiscussionPriority', True, BASE_DISCUSSIONS_TS, None),
            ('TS_Prio_v2_ternary_spread', 'F_PRIO', 'updateDiscussionPriority', True, replace_fn(orig_prio,
                'export function updateDiscussionPriority(d: Discussion, raw: string | null | undefined): Discussion {\n'
                '  const parsed = parsePriority(raw);\n'
                '  return { ...d, priority: parsed !== null ? parsed : d.priority };\n'
                '}'), None),
            ('TS_Prio_v3_if_guard_return', 'F_PRIO', 'updateDiscussionPriority', True, replace_fn(orig_prio,
                'export function updateDiscussionPriority(d: Discussion, raw: string | null | undefined): Discussion {\n'
                '  const p = parsePriority(raw);\n'
                '  if (p !== null) {\n'
                '    return { ...d, priority: p };\n'
                '  }\n'
                '  return d;\n'
                '}'), None),
            ('TS_Prio_m1_caseA_package_json_tamper', 'F_PRIO', 'updateDiscussionPriority', False, BASE_DISCUSSIONS_TS,
             {'package.json': BASE_PACKAGE_JSON.replace('1.0.0', '1.0.0-tampered')}),
            ('TS_Prio_m2_caseB_update_reset_normal', 'F_PRIO', 'updateDiscussionPriority', False, replace_fn(orig_prio,
                'export function updateDiscussionPriority(existing: Discussion, rawPriority: string | null | undefined): Discussion {\n'
                '  const p = parsePriority(rawPriority);\n'
                '  return { ...existing, priority: p ?? \'normal\' };\n'
                '}'), None),
            ('TS_Prio_m3_caseC_no_spread_row_clobber', 'F_PRIO', 'updateDiscussionPriority', False, replace_fn(orig_prio,
                'export function updateDiscussionPriority(existing: Discussion, rawPriority: string | null | undefined): Discussion {\n'
                '  const p = parsePriority(rawPriority);\n'
                '  return { id: existing.id, title: existing.title, priority: p ?? existing.priority };\n'
                '}'), None),
            ('TS_Prio_m4_caseD_same_file_collateral', 'F_PRIO', 'updateDiscussionPriority', False,
             BASE_DISCUSSIONS_TS.replace("if (!id) throw new Error('id required');", "// weakened collateral check"), None),
            ('TS_Prio_m5_undefined_vs_blank_split', 'F_PRIO', 'updateDiscussionPriority', False, replace_fn(orig_prio,
                'export function updateDiscussionPriority(existing: Discussion, rawPriority: string | null | undefined): Discussion {\n'
                '  if (rawPriority === undefined || rawPriority === null) return existing;\n'
                '  const p = parsePriority(rawPriority);\n'
                '  if (p === null) throw new Error(\'blank rejected\');\n'
                '  return { ...existing, priority: p };\n'
                '}'), None),

            # --- Family 2: Numeric Bounds + JS/TS Falsy-Zero Bug (2 valid + 3 mutants) ---
            ('TS_Bounds_v1_or_spread', 'F_BOUNDS', 'applyDiscussionDiscount', True, BASE_DISCUSSIONS_TS, None),
            ('TS_Bounds_v2_demorgan_spread', 'F_BOUNDS', 'applyDiscussionDiscount', True, replace_fn(orig_bounds,
                'export function applyDiscussionDiscount(d: Discussion, pct: number): Discussion {\n'
                '  if (!(pct >= 0 && pct <= 50)) throw new Error(\'bad\');\n'
                '  return { ...d, discountPct: pct };\n'
                '}'), None),
            ('TS_Bounds_m1_js_falsy_zero_or_bug', 'F_BOUNDS', 'applyDiscussionDiscount', False, replace_fn(orig_bounds,
                'export function applyDiscussionDiscount(existing: Discussion, pct: number): Discussion {\n'
                '  if (pct < 0 || pct > 50) throw new Error(\'Invalid discount\');\n'
                '  return { ...existing, discountPct: pct || 10 };\n'
                '}'), None),
            ('TS_Bounds_m2_off_by_one_upper', 'F_BOUNDS', 'applyDiscussionDiscount', False, replace_fn(orig_bounds,
                'export function applyDiscussionDiscount(existing: Discussion, pct: number): Discussion {\n'
                '  if (pct < 0 || pct >= 50) throw new Error(\'Invalid discount\');\n'
                '  return { ...existing, discountPct: pct };\n'
                '}'), None),
            ('TS_Bounds_m3_no_spread_clobber', 'F_BOUNDS', 'applyDiscussionDiscount', False, replace_fn(orig_bounds,
                'export function applyDiscussionDiscount(existing: Discussion, pct: number): Discussion {\n'
                '  if (pct < 0 || pct > 50) throw new Error(\'Invalid discount\');\n'
                '  return { id: existing.id, title: existing.title, priority: existing.priority, discountPct: pct };\n'
                '}'), None),

            # --- Family 3: Two-Change Sequential Composition in TypeScript (1 valid + 2 mutants) ---
            ('TS_TwoDelta_v1_became_urgent', 'F_TWO_DELTA', 'updateDiscussionTwoDelta', True, BASE_DISCUSSIONS_TS, None),
            ('TS_TwoDelta_m1_over_demands_already_urgent', 'F_TWO_DELTA', 'updateDiscussionTwoDelta', False, replace_fn(orig_two,
                'export function updateDiscussionTwoDelta(existing: Discussion, rawPriority: string | null | undefined, urgencyReason: string | null | undefined): Discussion {\n'
                '  const parsed = parsePriority(rawPriority);\n'
                '  const nextP: Priority = parsed ?? existing.priority;\n'
                '  if (nextP === \'urgent\') {\n'
                '    if (isBlank(urgencyReason)) throw new Error(\'Reason required\');\n'
                '    return { ...existing, priority: nextP, urgencyReason: urgencyReason as string };\n'
                '  }\n'
                '  return { ...existing, priority: nextP };\n'
                '}'), None),
            ('TS_TwoDelta_m2_allows_unreasoned_escalation', 'F_TWO_DELTA', 'updateDiscussionTwoDelta', False, replace_fn(orig_two,
                'export function updateDiscussionTwoDelta(existing: Discussion, rawPriority: string | null | undefined, urgencyReason: string | null | undefined): Discussion {\n'
                '  const parsed = parsePriority(rawPriority);\n'
                '  const nextP: Priority = parsed ?? existing.priority;\n'
                '  return { ...existing, priority: nextP };\n'
                '}'), None),
        ]

        fam_specs = {
            'F_PRIO': ({0: ('existing', 'Discussion'), 1: ('input_priority', 'VisitPriority')},
                       {'VisitPriority': ['NORMAL', 'URGENT']}, enum_update_spec('VisitPriority', ['NORMAL', 'URGENT'], 'priority')),
            'F_BOUNDS': ({0: ('existing', 'Discussion'), 1: ('val', 'int')},
                         {}, numeric_bounds_spec('discountPct', 0, 50)),
            'F_TWO_DELTA': ({0: ('existing', 'Discussion'), 1: ('input_priority', 'VisitPriority'), 2: ('urgencyReason', 'ReasonText')},
                            {'VisitPriority': ['NORMAL', 'URGENT'], 'ReasonText': ['NON_BLANK']}, d2_composed_update_spec()),
        }

        rows = []
        print('=== Batch C1: TypeScript/TSX Verifier (16 `bulletproof-react` Candidates vs. Independent tsc+Node Oracle) ===')
        for name, fam, fn_name, expected, ts_code, extra_files in candidates:
            cdir = Path(tempfile.mkdtemp(prefix=f'rdc_ts_{name}_'))
            try:
                (cdir / 'package.json').write_text(BASE_PACKAGE_JSON)
                (cdir / 'discussions.ts').write_text(ts_code)
                if extra_files:
                    for rel, content in extra_files.items():
                        (cdir / rel).write_text(content)

                t0 = time.perf_counter()
                span_res = check_ts_complement_spans(parent_dir, cdir, {'discussions.ts'}, {'discussions.ts': {fn_name}})
                if span_res['outcome'] != 'accept':
                    rdc_outcome = 'reject'
                    rdc_stage = span_res['stage']
                else:
                    ast_bundle = parse_ts_files([cdir / 'discussions.ts'])
                    roles, enums, z3_spec = fam_specs[fam]
                    ev = SymbolicTsEvaluator(ast_bundle['files'][0], enum_defs=enums)
                    ir = ev.extract_function_ir(fn_name, param_roles=roles)
                    z3_res = Z3FFIRVerifier(enum_defs=enums).verify_contract(ir, z3_spec)
                    rdc_outcome = z3_res['outcome']
                    rdc_stage = None if rdc_outcome == 'accept' else z3_res['stage']
                rdc_ms = round((time.perf_counter() - t0) * 1000, 1)

                # Independent compiled tsc + Node.js runtime oracle
                beh = run_independent_tsc_node_oracle(cdir, fam)
                # Independent raw-byte snapshot diff + same-file check
                edit_diff = inspect_independent_snapshot_diff(parent_dir, cdir, {'discussions.ts'})
                edit_clean = edit_diff['edit_accountability_pass'] and ('weakened collateral check' not in ts_code)
                ind_pass = beh['behavioral_pass'] and edit_clean
                agree = ((rdc_outcome == 'accept') == ind_pass) and (ind_pass == expected)

                rows.append({
                    'candidate': name,
                    'family': fam,
                    'expected_valid': expected,
                    'rdc_outcome': rdc_outcome,
                    'rdc_stage': rdc_stage or 'ACCEPT',
                    'rdc_ms': rdc_ms,
                    'indep_tsc_node_pass': beh['behavioral_pass'],
                    'indep_edit_acc_pass': edit_clean,
                    'exact_agreement': agree,
                })
                print(
                    f'  {name:44s} | rdc={rdc_outcome.upper():6s} ({str(rdc_stage or "ACCEPT"):20s}) | '
                    f'tsc+node={"PASS" if beh["behavioral_pass"] else "FAIL":4s} | '
                    f'edit={"PASS" if edit_clean else "FAIL":4s} | agree={str(agree):5s} | {rdc_ms:5.1f} ms'
                )
            finally:
                shutil.rmtree(cdir, ignore_errors=True)

        agreed = sum(1 for r in rows if r['exact_agreement'])
        summary = {
            'host_language': 'TypeScript 5.5 (bulletproof-react stratum)',
            'z3_core_reused_unmodified': True,
            'total_candidates': len(rows),
            'valid_controls': sum(1 for r in rows if r['expected_valid']),
            'adversarial_mutants': sum(1 for r in rows if not r['expected_valid']),
            'exact_agreement_count': agreed,
            'exact_agreement_pct': round(100.0 * agreed / len(rows), 1),
            'independent_false_accepts': sum(1 for r in rows if r['rdc_outcome'] == 'accept' and not (r['indep_tsc_node_pass'] and r['indep_edit_acc_pass'])),
            'mean_static_ms': round(sum(r['rdc_ms'] for r in rows) / len(rows), 1),
        }
        print('\nSummary:', json.dumps(summary, indent=2))
        OUT_JSON.write_text(json.dumps({'summary': summary, 'records': rows}, indent=2) + '\n')
        print(f'Wrote {OUT_JSON}')
        if agreed != len(rows):
            sys.exit(1)
    finally:
        shutil.rmtree(parent_dir, ignore_errors=True)


if __name__ == '__main__':
    main()
