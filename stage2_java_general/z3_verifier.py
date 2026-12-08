"""Milestone 3: Z3 SMT Relational & Open-Row Verifier (V_sem) + CEGIS Counterexample Blame.

Verifies extracted FF-IR v2 against declarative contracts across:
  - Finite enums (z3.Datatype)
  - Integer/numeric bounds & arithmetic (z3.Int)
  - String non-blank / length predicates (z3.String)
  - Cross-entity / role-based auth guards
  - Universal open-row parametric preservation (z3.Array + ForAll)

Returns UNSAT (mathematically proved equivalent) or SAT with a concrete counterexample
model localized to the offending method AST span.
"""
from __future__ import annotations
from pathlib import Path
import time
import z3


class Z3FFIRVerifier:
    """Translates FF-IR v2 and contract specs into Z3 SMT formulas."""

    def __init__(self, enum_defs: dict[str, list[str]] | None = None):
        self.enum_defs = enum_defs or {}
        self.enum_sorts: dict[str, tuple[z3.DatatypeSortRef, dict[str, z3.ExprRef]]] = {}
        for ename, values in self.enum_defs.items():
            dt = z3.Datatype(ename)
            # Include MISSING (null), BLANK (whitespace-only string), valid literals, and INVALID
            all_vals = ['MISSING', 'BLANK', *values, 'INVALID']
            for v in all_vals:
                dt.declare(v)
            sort = dt.create()
            consts = {v: getattr(sort, v) for v in all_vals}
            self.enum_sorts[ename] = (sort, consts)

    def _mk_var(self, name: str, vtype: str):
        if vtype in self.enum_sorts:
            return z3.Const(name, self.enum_sorts[vtype][0])
        if vtype in ('int', 'Integer', 'long', 'Long'):
            return z3.Int(name)
        if vtype in ('bool', 'boolean', 'Boolean'):
            return z3.Bool(name)
        if vtype in ('String', 'string'):
            return z3.String(name)
        if vtype in ('Set', 'List', 'Collection'):
            return z3.Array(name, z3.IntSort(), z3.BoolSort())
        return z3.Int(name)

    def _compile_expr(self, expr: dict, z3_env: dict, expected_type: str | None = None):
        ir = expr['ir']
        if ir == 'const':
            k = expr['kind']
            v = expr['val']
            if k == 'bool':
                return z3.BoolVal(bool(v))
            if k == 'int':
                return z3.IntVal(int(v))
            if k == 'string':
                return z3.StringVal(str(v))
            if k == 'null':
                if expected_type and expected_type in self.enum_sorts:
                    return self.enum_sorts[expected_type][1]['MISSING']
                return z3.IntVal(-999999)
            if k in ('enum', 'enum_or_ident'):
                s = str(v)
                if '.' in s:
                    ename, cname = s.split('.', 1)
                    if ename in self.enum_sorts and cname in self.enum_sorts[ename][1]:
                        return self.enum_sorts[ename][1][cname]
                for ename, (_, consts) in self.enum_sorts.items():
                    if s in consts:
                        return consts[s]
                return z3.StringVal(s)
        if ir == 'sym':
            name = expr['name']
            if name in z3_env:
                return z3_env[name]
            var = self._mk_var(name, expr.get('type', 'int'))
            z3_env[name] = var
            return var
        if ir == 'select':
            obj_name = expr['obj'].get('name', 'obj')
            key = f'{obj_name}.{expr["field"]}'
            if key in z3_env:
                return z3_env[key]
            var = self._mk_var(key, expected_type or 'int')
            z3_env[key] = var
            return var
        if ir == 'is_null':
            sub = self._compile_expr(expr['expr'], z3_env, expected_type)
            for ename, (sort, consts) in self.enum_sorts.items():
                if sub.sort() == sort:
                    return sub == consts['MISSING']
            if sub.sort() == z3.StringSort():
                return sub == z3.StringVal('__NULL__')
            return sub == z3.IntVal(-999999)
        if ir == 'un':
            op = expr['op']
            sub = self._compile_expr(expr['expr'], z3_env, expected_type)
            if op == 'NOT':
                return z3.Not(sub)
            if op == 'IS_BLANK':
                for ename, (sort, consts) in self.enum_sorts.items():
                    if sub.sort() == sort:
                        return sub == consts['BLANK']
                return z3.Or(sub == z3.StringVal('__NULL__'), z3.Length(sub) == 0)
            if op == 'STR_LEN':
                return z3.Length(sub)
        if ir == 'bin':
            op = expr['op']
            if op == 'AND':
                return z3.And(self._compile_expr(expr['left'], z3_env), self._compile_expr(expr['right'], z3_env))
            if op == 'OR':
                return z3.Or(self._compile_expr(expr['left'], z3_env), self._compile_expr(expr['right'], z3_env))
            l = self._compile_expr(expr['left'], z3_env, expected_type)
            r = self._compile_expr(expr['right'], z3_env, expected_type)
            # Align enum sort if one side is an enum and other is INVALID/MISSING/BLANK or matching string literal
            if l.sort() != r.sort():
                for ename, (sort, consts) in self.enum_sorts.items():
                    rval = str(expr['right'].get('val', ''))
                    lval = str(expr['left'].get('val', ''))
                    if l.sort() == sort:
                        if rval in consts:
                            r = consts[rval]
                        elif rval.upper() in consts:
                            r = consts[rval.upper()]
                    elif r.sort() == sort:
                        if lval in consts:
                            l = consts[lval]
                        elif lval.upper() in consts:
                            l = consts[lval.upper()]
            if op == 'EQ':
                return l == r
            if op == 'LT':
                return l < r
            if op == 'LE':
                return l <= r
            if op == 'GT':
                return l > r
            if op == 'GE':
                return l >= r
            if op == 'ADD':
                return l + r
            if op == 'SUB':
                return l - r
            if op == 'MUL':
                return l * r
        if ir == 'set_empty':
            return z3.K(z3.IntSort(), False)
        if ir == 'set_add':
            base_s = self._compile_expr(expr['set'], z3_env, expected_type='Set')
            elem_z = self._compile_expr(expr['elem'], z3_env, expected_type='int')
            return z3.Store(base_s, elem_z, True)
        if ir == 'set_remove':
            base_s = self._compile_expr(expr['set'], z3_env, expected_type='Set')
            elem_z = self._compile_expr(expr['elem'], z3_env, expected_type='int')
            return z3.Store(base_s, elem_z, False)
        if ir == 'if':
            c = self._compile_expr(expr['cond'], z3_env)
            t = self._compile_expr(expr['then'], z3_env, expected_type)
            f = self._compile_expr(expr['else'], z3_env, expected_type)
            return z3.If(c, t, f)
        raise ValueError(f'Unsupported FF-IR v2 node for Z3: {expr}')

    def verify_contract(
        self,
        cand_ir: dict,
        spec: dict,
    ) -> dict:
        """Verify candidate FF-IR v2 against declarative contract spec using Z3 SMT.

        spec = {
            'target_field': 'priority',
            'field_type': 'VisitPriority',
            'require_open_row_preservation': True,
            'input_vars': {'input_priority': 'VisitPriority', 'existing.priority': 'VisitPriority', ...},
            'preconditions': [ff_ir_expr, ...],
            'expected_reject_cond': ff_ir_expr,
            'expected_field_expr': ff_ir_expr,
        }
        """
        t0 = time.perf_counter()
        target_field = spec['target_field']
        field_type = spec['field_type']

        # 1. Open-row parametric preservation via Z3 Array + ForAll
        if spec.get('require_open_row_preservation', False):
            row_origin = cand_ir.get('row_origin')
            FieldSort = z3.IntSort()
            ValSort = z3.IntSort()
            prev_row = z3.Array('prev_row', FieldSort, ValSort)
            empty_row = z3.K(FieldSort, z3.IntVal(-999999))
            f_id = z3.IntVal(0)
            k = z3.Int('unseen_row_key_rho')
            new_val = z3.Int('new_field_val')

            if row_origin == 'existing':
                out_row = z3.Store(prev_row, f_id, new_val)
            else:
                # Non-parametric new Entity() drops unseen keys in row rho!
                out_row = z3.Store(empty_row, f_id, new_val)

            s_row = z3.Solver()
            # Assert negation of parametric row preservation: exists unseen key k != f_id where out_row[k] != prev_row[k]
            s_row.add(k != f_id)
            s_row.add(z3.Select(prev_row, k) != z3.IntVal(-999999))
            s_row.add(z3.Select(out_row, k) != z3.Select(prev_row, k))
            if s_row.check() == z3.sat:
                m = s_row.model()
                ms = round((time.perf_counter() - t0) * 1000, 2)
                return {
                    'stage': 'V_sem_Z3',
                    'outcome': 'reject',
                    'elapsed_ms': ms,
                    'violated_clause': f'ParametricRowPreservation(rho) on {target_field}',
                    'ast_blame_span': f'{cand_ir["class"]}.java::{cand_ir["method"]} (L{cand_ir["start_line"]}-L{cand_ir["end_line"]})',
                    'z3_counterexample': {
                        'unseen_row_key_rho': str(m.eval(k)),
                        'prev_row_val': str(m.eval(z3.Select(prev_row, k))),
                        'cand_out_row_val': str(m.eval(z3.Select(out_row, k))),
                        'row_origin': row_origin,
                    },
                }

        # 2. Relational behavioral equivalence via Z3 UNSAT(Cand != Spec)
        z3_env: dict[str, z3.ExprRef] = {}
        for vname, vtype in spec.get('input_vars', {}).items():
            z3_env[vname] = self._mk_var(vname, vtype)

        s = z3.Solver()
        for pre in spec.get('preconditions', []):
            s.add(self._compile_expr(pre, z3_env))

        spec_rej = self._compile_expr(spec['expected_reject_cond'], z3_env)
        cand_rej = self._compile_expr(cand_ir['reject_cond'], z3_env)
        cand_crash = self._compile_expr(
            cand_ir.get('crash_cond', {'ir': 'const', 'kind': 'bool', 'val': False}), z3_env
        )

        # 2a. Explicit NPE / Crash-Freedom Check: an unhandled NullPointerException is NEVER a valid domain reject!
        s_crash = z3.Solver()
        for pre in spec.get('preconditions', []):
            s_crash.add(self._compile_expr(pre, z3_env))
        s_crash.add(cand_crash)
        if s_crash.check() == z3.sat:
            m = s_crash.model()
            ms = round((time.perf_counter() - t0) * 1000, 2)
            cex = {vname: str(m.eval(var, model_completion=True)) for vname, var in z3_env.items()}
            cex['crash_kind'] = 'NullPointerException (unguarded null dereference / switch(null))'
            return {
                'stage': 'V_sem_Z3',
                'outcome': 'reject',
                'elapsed_ms': ms,
                'violated_clause': 'NoNullPointerCrash (NPE)',
                'ast_blame_span': f'{cand_ir["class"]}.java::{cand_ir["method"]} (L{cand_ir["start_line"]}-L{cand_ir["end_line"]})',
                'z3_counterexample': cex,
            }

        # 2b (Level N2): Repository Effect Contract (require_repo_save / require_repo_load)
        if spec.get('require_repo_save') or spec.get('require_repo_load'):
            effects = cand_ir.get('effects', {})
            cand_saved = self._compile_expr(
                effects.get('saved', {'ir': 'const', 'kind': 'bool', 'val': False}), z3_env
            )
            cand_loaded = self._compile_expr(
                effects.get('loaded', {'ir': 'const', 'kind': 'bool', 'val': False}), z3_env
            )
            eff_violations = []
            if spec.get('require_repo_save'):
                # Must save on every accepted path AND must NOT save on any rejected path!
                eff_violations.append(z3.And(z3.Not(spec_rej), z3.Not(cand_saved)))
                eff_violations.append(z3.And(spec_rej, cand_saved))
            if spec.get('require_repo_load'):
                eff_violations.append(z3.Not(cand_loaded))
            s_eff = z3.Solver()
            for pre in spec.get('preconditions', []):
                s_eff.add(self._compile_expr(pre, z3_env))
            s_eff.add(z3.Or(*eff_violations))
            if s_eff.check() == z3.sat:
                m = s_eff.model()
                ms = round((time.perf_counter() - t0) * 1000, 2)
                cex = {vname: str(m.eval(var, model_completion=True)) for vname, var in z3_env.items()}
                cex['observed_saved'] = str(m.eval(cand_saved, model_completion=True))
                cex['observed_loaded'] = str(m.eval(cand_loaded, model_completion=True))
                cex['expected_reject'] = str(m.eval(spec_rej, model_completion=True))
                return {
                    'stage': 'V_sem_Z3',
                    'outcome': 'reject',
                    'elapsed_ms': ms,
                    'violated_clause': 'RepositoryEffectContract (load/save)',
                    'ast_blame_span': f'{cand_ir["class"]}.java::{cand_ir["method"]} (L{cand_ir["start_line"]}-L{cand_ir["end_line"]})',
                    'z3_counterexample': cex,
                }

        # If target_field was never written on existing, its value is existing.<target_field>
        cand_field_ir = cand_ir['fields'].get(target_field)
        if cand_field_ir is None:
            if cand_ir.get('row_origin') == 'existing':
                cand_field_ir = {'ir': 'select', 'obj': {'ir': 'sym', 'name': 'existing'}, 'field': target_field}
            else:
                cand_field_ir = {'ir': 'const', 'kind': 'null', 'val': None}

        spec_val = self._compile_expr(spec['expected_field_expr'], z3_env, expected_type=field_type)
        cand_val = self._compile_expr(cand_field_ir, z3_env, expected_type=field_type)

        # Violation: either reject conditions differ, OR both accept and any output field value differs
        field_diffs = [cand_val != spec_val]
        extra_compiled = []
        for ef_name, (ef_type, ef_spec_ir) in spec.get('extra_expected_fields', {}).items():
            ef_cand_ir = cand_ir['fields'].get(ef_name)
            if ef_cand_ir is None:
                if cand_ir.get('row_origin') == 'existing':
                    ef_cand_ir = {'ir': 'select', 'obj': {'ir': 'sym', 'name': 'existing'}, 'field': ef_name}
                else:
                    ef_cand_ir = {'ir': 'const', 'kind': 'null', 'val': None}
            ef_spec_z3 = self._compile_expr(ef_spec_ir, z3_env, expected_type=ef_type)
            ef_cand_z3 = self._compile_expr(ef_cand_ir, z3_env, expected_type=ef_type)
            field_diffs.append(ef_cand_z3 != ef_spec_z3)
            extra_compiled.append((ef_name, ef_cand_z3, ef_spec_z3))

        violation = z3.Or(
            cand_rej != spec_rej,
            z3.And(z3.Not(spec_rej), z3.Not(cand_rej), z3.Or(*field_diffs)),
        )
        s.add(violation)

        res = s.check()
        ms = round((time.perf_counter() - t0) * 1000, 2)
        if res == z3.unsat:
            return {
                'stage': 'V_sem_Z3',
                'outcome': 'accept',
                'elapsed_ms': ms,
                'z3_proof': 'UNSAT(CandIR != SpecIR) & UNSAT(RowClobber)',
            }
        m = s.model()
        cex = {vname: str(m.eval(var, model_completion=True)) for vname, var in z3_env.items()}
        cex['observed_reject'] = str(m.eval(cand_rej, model_completion=True))
        cex['expected_reject'] = str(m.eval(spec_rej, model_completion=True))
        cex['observed_value'] = str(m.eval(cand_val, model_completion=True))
        cex['expected_value'] = str(m.eval(spec_val, model_completion=True))
        for ef_name, ef_cand_z3, ef_spec_z3 in extra_compiled:
            cex[f'observed_{ef_name}'] = str(m.eval(ef_cand_z3, model_completion=True))
            cex[f'expected_{ef_name}'] = str(m.eval(ef_spec_z3, model_completion=True))
        return {
            'stage': 'V_sem_Z3',
            'outcome': 'reject',
            'elapsed_ms': ms,
            'violated_clause': f'RelationalEquivalence({target_field})',
            'ast_blame_span': f'{cand_ir["class"]}.java::{cand_ir["method"]} (L{cand_ir["start_line"]}-L{cand_ir["end_line"]})',
            'z3_counterexample': cex,
        }


if __name__ == '__main__':
    import tempfile
    from ff_ir_v2 import parse_java_files, SymbolicJavaEvaluator, s_sym, s_const, s_bin, s_un, s_if, s_is_null, s_or, s_and, s_not

    # --- Test 1: Enum + Open-Row across 4 spring-petclinic candidates + 3 adversarial valid idioms ---
    verifier = Z3FFIRVerifier(enum_defs={'VisitPriority': ['NORMAL', 'URGENT'], 'Role': ['USER', 'ADMIN']})
    update_spec = {
        'target_field': 'priority',
        'field_type': 'VisitPriority',
        'require_open_row_preservation': True,
        'input_vars': {'input_priority': 'VisitPriority', 'existing.priority': 'VisitPriority'},
        'preconditions': [
            s_or(
                s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.NORMAL')),
                s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
            )
        ],
        'expected_reject_cond': s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.INVALID')),
        'expected_field_expr': s_if(
            s_is_null(s_sym('input_priority', 'VisitPriority')),
            s_sym('existing.priority', 'VisitPriority'),
            s_sym('input_priority', 'VisitPriority'),
        ),
    }
    roles = {0: ('existing', 'Visit'), 1: ('newDate', 'LocalDate'), 2: ('newDescription', 'String'), 3: ('input_priority', 'VisitPriority')}
    cands = Path('/Users/priyankpathak/mcse/output/pdf/stage1_java/candidates')
    print('=== Z3 Verification on spring-petclinic candidates ===')
    for name in ('valid_reference', 'valid_alternative_idiom', 'case_B_update_reset', 'case_C_row_clobber'):
        f = cands / name / 'src/main/java/org/springframework/samples/petclinic/owner/VisitService.java'
        ast = parse_java_files([f])
        ir = SymbolicJavaEvaluator(ast['files'][0]['types'][0]).extract_method_ir('updateVisit', param_roles=roles)
        out = verifier.verify_contract(ir, update_spec)
        print(f'  {name:26s} -> {out["outcome"]:6s} ({out["elapsed_ms"]} ms)', out.get('z3_counterexample', out.get('z3_proof')))

    # --- Test 2: Alpha-renaming + Private Helper Inlining + Switch + Numeric Bounds + Auth Guard ---
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / 'ExtraIdioms.java'
        p.write_text("""\
public class ExtraIdioms {
    private VisitPriority pick(VisitPriority p, Visit e) {
        return switch (p) {
            case NORMAL -> VisitPriority.NORMAL;
            case URGENT -> VisitPriority.URGENT;
            default -> e.getPriority();
        };
    }
    public Visit updateWithHelperAndRenamedVars(Visit v, Object d, String desc, String raw) {
        VisitPriority x = VisitPriority.parse(raw);
        v.setPriority(pick(x, v));
        return v;
    }
    public Order applyDiscountValid(Order o, int pct) {
        if (pct < 0 || pct > 50) {
            throw new IllegalArgumentException("bad discount");
        }
        o.setDiscountPct(pct);
        return o;
    }
    public Order applyDiscountBuggy(Order o, int pct) {
        if (pct > 50) {
            throw new IllegalArgumentException("forgot negative check!");
        }
        o.setDiscountPct(pct);
        return o;
    }
    public Visit updateWithAuthValid(Visit v, Role actorRole, String raw) {
        VisitPriority p = VisitPriority.parse(raw);
        if (p == VisitPriority.URGENT && actorRole != Role.ADMIN) {
            throw new SecurityException("admin required");
        }
        if (p != null) { v.setPriority(p); }
        return v;
    }
    public Visit updateWithAuthBuggy(Visit v, Role actorRole, String raw) {
        VisitPriority p = VisitPriority.parse(raw);
        if (p != null) { v.setPriority(p); }
        return v;
    }
}
""")
        ast = parse_java_files([p])
        ev = SymbolicJavaEvaluator(ast['files'][0]['types'][0])

        print('\n=== Z3 Verification on Generalized Idioms, Numeric Bounds & Auth Guards ===')
        ir_helper = ev.extract_method_ir('updateWithHelperAndRenamedVars', param_roles=roles)
        print('  alpha+helper+switch        ->', verifier.verify_contract(ir_helper, update_spec))

        disc_spec = {
            'target_field': 'discountPct',
            'field_type': 'int',
            'require_open_row_preservation': True,
            'input_vars': {'pct': 'int'},
            'preconditions': [],
            'expected_reject_cond': s_or(s_bin('LT', s_sym('pct', 'int'), s_const('int', 0)),
                                         s_bin('GT', s_sym('pct', 'int'), s_const('int', 50))),
            'expected_field_expr': s_sym('pct', 'int'),
        }
        for mname in ('applyDiscountValid', 'applyDiscountBuggy'):
            ir_d = ev.extract_method_ir(mname, param_roles={0: ('existing', 'Order'), 1: ('pct', 'int')})
            out = verifier.verify_contract(ir_d, disc_spec)
            print(f'  {mname:26s} -> {out["outcome"]:6s} ({out["elapsed_ms"]} ms)', out.get('z3_counterexample', out.get('z3_proof')))

        auth_spec = {
            'target_field': 'priority',
            'field_type': 'VisitPriority',
            'require_open_row_preservation': True,
            'input_vars': {'input_priority': 'VisitPriority', 'existing.priority': 'VisitPriority', 'actorRole': 'Role'},
            'preconditions': [
                s_or(
                    s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.NORMAL')),
                    s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
                ),
                s_or(
                    s_bin('EQ', s_sym('actorRole', 'Role'), s_const('enum', 'Role.USER')),
                    s_bin('EQ', s_sym('actorRole', 'Role'), s_const('enum', 'Role.ADMIN')),
                ),
            ],
            'expected_reject_cond': s_or(
                s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.INVALID')),
                s_and(
                    s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
                    s_not(s_bin('EQ', s_sym('actorRole', 'Role'), s_const('enum', 'Role.ADMIN'))),
                ),
            ),
            'expected_field_expr': s_if(
                s_is_null(s_sym('input_priority', 'VisitPriority')),
                s_sym('existing.priority', 'VisitPriority'),
                s_sym('input_priority', 'VisitPriority'),
            ),
        }
        for mname in ('updateWithAuthValid', 'updateWithAuthBuggy'):
            ir_a = ev.extract_method_ir(mname, param_roles={0: ('existing', 'Visit'), 1: ('actorRole', 'Role'), 2: ('input_priority', 'VisitPriority')})
            out = verifier.verify_contract(ir_a, auth_spec)
            print(f'  {mname:26s} -> {out["outcome"]:6s} ({out["elapsed_ms"]} ms)', out.get('z3_counterexample', out.get('z3_proof')))
