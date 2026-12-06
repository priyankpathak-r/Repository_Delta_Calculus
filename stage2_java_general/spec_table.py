"""Milestone 4 (Option 1A): Z3-Driven Differential Boundary Table Generator.

Given any FF-IR v2 contract spec, uses Z3 to synthesize a compact 3-5 row behavioral
boundary table (accepting cases, rejection boundaries, and preservation cases) so a
human stakeholder can verify and approve R in < 30 seconds without reading raw JSON.
"""
from __future__ import annotations
import z3
from z3_verifier import Z3FFIRVerifier


def generate_boundary_table(verifier: Z3FFIRVerifier, spec: dict, probe_constraints: list[tuple[str, dict]]) -> str:
    """Query Z3 for concrete witness rows matching each distinguishing boundary probe."""
    z3_env = {vname: verifier._mk_var(vname, vtype) for vname, vtype in spec.get('input_vars', {}).items()}
    spec_rej = verifier._compile_expr(spec['expected_reject_cond'], z3_env)
    spec_val = verifier._compile_expr(spec['expected_field_expr'], z3_env, expected_type=spec['field_type'])
    pres = [verifier._compile_expr(p, z3_env) for p in spec.get('preconditions', [])]

    cols = list(z3_env.keys())
    header = '| Boundary Case | ' + ' | '.join(cols) + ' | Expected Outcome |'
    sep = '|---|' + '|'.join(['---'] * len(cols)) + '|---|'
    rows = [header, sep]

    for label, probe_ir in probe_constraints:
        s = z3.Solver()
        for p in pres:
            s.add(p)
        s.add(verifier._compile_expr(probe_ir, z3_env))
        if s.check() == z3.sat:
            m = s.model()
            vals = [str(m.eval(z3_env[c], model_completion=True)) for c in cols]
            is_rej = z3.is_true(m.eval(spec_rej, model_completion=True))
            out_str = '**REJECT** (no write)' if is_rej else f'**ACCEPT** -> `{spec["target_field"]} = {m.eval(spec_val, model_completion=True)}`'
            rows.append(f'| {label} | ' + ' | '.join(vals) + f' | {out_str} |')
    return '\n'.join(rows)


if __name__ == '__main__':
    from ff_ir_v2 import s_sym, s_const, s_bin, s_if, s_is_null, s_or, s_and, s_not

    v = Z3FFIRVerifier(enum_defs={'VisitPriority': ['NORMAL', 'URGENT'], 'Role': ['USER', 'ADMIN']})
    auth_spec = {
        'target_field': 'priority',
        'field_type': 'VisitPriority',
        'input_vars': {'input_priority': 'VisitPriority', 'existing.priority': 'VisitPriority', 'actorRole': 'Role'},
        'preconditions': [
            s_or(s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.NORMAL')),
                 s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT'))),
            s_or(s_bin('EQ', s_sym('actorRole', 'Role'), s_const('enum', 'Role.USER')),
                 s_bin('EQ', s_sym('actorRole', 'Role'), s_const('enum', 'Role.ADMIN'))),
        ],
        'expected_reject_cond': s_or(
            s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.INVALID')),
            s_and(s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
                  s_not(s_bin('EQ', s_sym('actorRole', 'Role'), s_const('enum', 'Role.ADMIN')))),
        ),
        'expected_field_expr': s_if(s_is_null(s_sym('input_priority', 'VisitPriority')),
                                    s_sym('existing.priority', 'VisitPriority'),
                                    s_sym('input_priority', 'VisitPriority')),
    }
    probes = [
        ('Omitted update on URGENT', s_and(s_is_null(s_sym('input_priority', 'VisitPriority')),
                                           s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')))),
        ('USER sets URGENT (blocked)', s_and(s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
                                             s_bin('EQ', s_sym('actorRole', 'Role'), s_const('enum', 'Role.USER')))),
        ('ADMIN sets URGENT (allowed)', s_and(s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
                                              s_bin('EQ', s_sym('actorRole', 'Role'), s_const('enum', 'Role.ADMIN')))),
        ('Invalid enum input', s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.INVALID'))),
    ]
    print('=== Stakeholder Approval Boundary Table (Z3-Synthesized) ===')
    print(generate_boundary_table(v, auth_spec, probes))
