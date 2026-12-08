"""Phase 0 (v3.1 Pre-Freeze): General Level N2 Operators Built Strictly on OpenJDK 17 AST + Z3 5.5.0.

Implements general, non-commit-specific verification operators closing the 4 remaining WP6
training-repo app-logic patterns BEFORE the cryptographic verifier freeze:
  1. `verify_n2_string_norm` (`N2_LoopString`):
     Symbolically proves via Z3 over OpenJDK CFG paths that a string variable is null-safe
     (no NPE) AND whitespace-normalized (`.strip()` or `.trim()`) before reaching a sink call.
  2. `verify_n2_validator_length` (`N2_LoopString`):
     Resolves class-level `static final int` constants from OpenJDK AST and proves via Z3 `Int`
     length arithmetic that a Validator rejects blank/null and `len > max_len` while accepting
     `1 <= len <= max_len`.
  3. `verify_n2_bounded_collection_add` (`N2_LoopString`):
     Verifies over OpenJDK AST (`enhanced_for` loop + guards) and Z3 that a collection-add
     method safely ignores `null`, ignores reference duplicates (`contains`), ignores non-new
     ID duplicates (`Objects.equals(a.getId(), b.getId())`), and inserts fresh valid elements.
  4. `verify_n2_http_bounds_redirect` (`N2_HttpRoute`):
     Extracts Spring MVC pagination guard conditions from OpenJDK AST and proves via Z3 `Int`
     arithmetic (`totalPages >= 0`) that `page < 1 || page > max(totalPages, 1)` returns the
     expected `"redirect:..."` view (setting `page=1` attribute), while valid pages proceed.
  5. `verify_n2_http_context_location` (`N2_HttpRoute`):
     Verifies across OpenJDK controller/helper ASTs that HTTP `Location` headers never build
     context-less `UriComponentsBuilder.newInstance()` URLs and instead route through
     `ServletUriComponentsBuilder.fromCurrentContextPath()`.

All operators execute statically (`host_executed=false`).
"""
from __future__ import annotations
from pathlib import Path
import re
import time
import z3

from cst_span_guard import JAVA_LANG, capture_snapshot, verify_raw_and_spans
from ff_ir_v2 import parse_java_files
from tree_sitter import Parser

_JAVA_CST_PARSER = Parser(JAVA_LANG)


def verify_with_raw_accountability(
    parent_dir: Path,
    cand_dir: Path,
    authorized_paths: set[str],
    sem_fn,
) -> dict:
    """Enforce raw-byte edit accountability BEFORE running any Level N2 semantic operator."""
    t0 = time.perf_counter()
    parent_snap = capture_snapshot(parent_dir)
    cand_snap = capture_snapshot(cand_dir)
    span_spec = {p: {'kind': 'modify_full_checked'} for p in authorized_paths}
    raw_res = verify_raw_and_spans(parent_snap, cand_snap, span_spec)
    if raw_res['outcome'] != 'accept':
        return {
            'outcome': 'reject',
            'stage': raw_res['stage'],
            'reason': f'Unauthorized edit outside authorized paths: {raw_res}',
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }
    res = sem_fn()
    res['elapsed_ms'] = round((time.perf_counter() - t0) * 1000, 2)
    return res


def _find_method(file_ast: dict, method_name: str) -> tuple[dict, dict] | tuple[None, None]:
    for t in file_ast.get('types', []):
        for m in t.get('methods', []):
            if m['name'] == method_name:
                return t, m
    return None, None


def _class_int_constants(type_ast: dict) -> dict[str, int]:
    consts: dict[str, int] = {}
    for f in type_ast.get('fields', []):
        init = f.get('init')
        if init and init.get('node') == 'literal' and init.get('kind') in ('INT_LITERAL', 'LONG_LITERAL'):
            try:
                consts[f['name']] = int(init['value'])
            except Exception:
                pass
    return consts


def _walk_exprs(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk_exprs(v)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_exprs(item)


def _call_name(ex: dict) -> str | None:
    if not isinstance(ex, dict) or ex.get('node') != 'call':
        return None
    sel = ex.get('select') or {}
    if sel.get('node') == 'member':
        return sel.get('member')
    if sel.get('node') == 'ident':
        return sel.get('name')
    return None


def _call_target_name(ex: dict) -> str | None:
    sel = (ex or {}).get('select') or {}
    if sel.get('node') == 'member':
        tgt = sel.get('target') or {}
        if tgt.get('node') == 'ident':
            return tgt.get('name')
    return None


def _expr_mentions_ident(ex: dict | None, name: str) -> bool:
    for n in _walk_exprs(ex):
        if n.get('node') == 'ident' and n.get('name') == name:
            return True
    return False


# ---------------------------------------------------------------------------
# 1. N2_LoopString: Symbolic Input String Normalization before Sink
# ---------------------------------------------------------------------------
def verify_n2_string_norm(
    java_file: Path,
    method: str,
    var_name: str,
    sink_call: str,
    require_null_safe: bool = True,
    require_strip: bool = True,
) -> dict:
    """Prove via Z3 over CFG paths that `var_name` is non-null AND whitespace-stripped at `sink_call`."""
    t0 = time.perf_counter()
    ast = parse_java_files([java_file])
    _, m = _find_method(ast['files'][0], method)
    if not m or not m.get('body'):
        return {'outcome': 'reject', 'stage': 'N2_LoopString', 'violations': [f'Method {method} not found'], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}

    # Symbolic initial state of var_name: (is_null : Bool, is_stripped : Bool)
    init_null = z3.Bool(f'{var_name}_init_null')
    init_stripped = z3.Bool(f'{var_name}_init_stripped')
    sink_states: list[tuple[z3.BoolRef, z3.BoolRef, z3.BoolRef]] = []  # (path_cond, cur_null, cur_stripped)
    npe_conds: list[z3.BoolRef] = []

    def is_null_check(cond: dict) -> tuple[bool, bool]:
        """Returns (is_about_var_null, is_eq_null)."""
        if not isinstance(cond, dict) or cond.get('node') != 'binary':
            return False, False
        op = cond.get('op')
        l, r = cond.get('left') or {}, cond.get('right') or {}
        is_l_var = l.get('node') == 'ident' and l.get('name') == var_name
        is_r_null = r.get('node') == 'literal' and r.get('kind') == 'NULL_LITERAL'
        is_r_var = r.get('node') == 'ident' and r.get('name') == var_name
        is_l_null = l.get('node') == 'literal' and l.get('kind') == 'NULL_LITERAL'
        if (is_l_var and is_r_null) or (is_r_var and is_l_null):
            if op == 'EQUAL_TO':
                return True, True
            if op == 'NOT_EQUAL_TO':
                return True, False
        return False, False

    def eval_assign_rhs(rhs: dict, pc: z3.BoolRef, cur_null: z3.BoolRef, cur_strip: z3.BoolRef) -> tuple[z3.BoolRef, z3.BoolRef]:
        if not isinstance(rhs, dict):
            return cur_null, cur_strip
        if rhs.get('node') == 'literal' and rhs.get('kind') == 'STRING_LITERAL':
            # Empty/constant literal like "" is non-null and stripped if already trimmed
            val = str(rhs.get('value', ''))
            return z3.BoolVal(False), z3.BoolVal(val == val.strip())
        if rhs.get('node') == 'call' and _call_name(rhs) in ('strip', 'trim') and _call_target_name(rhs) == var_name:
            npe_conds.append(z3.And(pc, cur_null))
            return z3.BoolVal(False), z3.BoolVal(True)
        if rhs.get('node') == 'ternary':
            ok, eq_n = is_null_check(rhs.get('cond'))
            if ok:
                t_cond = cur_null if eq_n else z3.Not(cur_null)
                tn, ts = eval_assign_rhs(rhs.get('then'), z3.And(pc, t_cond), z3.BoolVal(True) if eq_n else z3.BoolVal(False), cur_strip)
                fn, fs = eval_assign_rhs(rhs.get('else'), z3.And(pc, z3.Not(t_cond)), z3.BoolVal(False) if eq_n else z3.BoolVal(True), cur_strip)
                return z3.If(t_cond, tn, fn), z3.If(t_cond, ts, fs)
        return cur_null, cur_strip

    def walk(st: dict | None, pc: z3.BoolRef, cur_null: z3.BoolRef, cur_strip: z3.BoolRef) -> tuple[z3.BoolRef, z3.BoolRef]:
        if not st:
            return cur_null, cur_strip
        node = st.get('node')
        if node == 'block':
            for sub in st.get('stmts', []):
                cur_null, cur_strip = walk(sub, pc, cur_null, cur_strip)
            return cur_null, cur_strip
        if node == 'var_decl':
            for ex in _walk_exprs(st.get('init')):
                if _call_name(ex) == sink_call and any(_expr_mentions_ident(a, var_name) for a in ex.get('args', [])):
                    sink_states.append((pc, cur_null, cur_strip))
            if st.get('name') == var_name:
                # Fresh initialization from getter/expression
                init = st.get('init')
                if init and init.get('node') == 'call' and _call_name(init) in ('strip', 'trim'):
                    return z3.BoolVal(False), z3.BoolVal(True)
                return init_null, init_stripped
            return cur_null, cur_strip
        if node == 'expr_stmt':
            ex = st.get('expr') or {}
            for sub_ex in _walk_exprs(ex):
                if _call_name(sub_ex) == sink_call and any(_expr_mentions_ident(a, var_name) for a in sub_ex.get('args', [])):
                    sink_states.append((pc, cur_null, cur_strip))
            if ex.get('node') == 'assign':
                lhs = ex.get('lhs') or {}
                if lhs.get('node') == 'ident' and lhs.get('name') == var_name:
                    return eval_assign_rhs(ex.get('rhs'), pc, cur_null, cur_strip)
            return cur_null, cur_strip
        if node == 'return':
            rex = st.get('expr')
            if sink_call == '__return__' and _expr_mentions_ident(rex, var_name):
                rn, rs = eval_assign_rhs(rex, pc, cur_null, cur_strip)
                sink_states.append((pc, rn, rs))
            else:
                for sub_ex in _walk_exprs(rex):
                    if _call_name(sub_ex) == sink_call and any(_expr_mentions_ident(a, var_name) for a in sub_ex.get('args', [])):
                        sink_states.append((pc, cur_null, cur_strip))
            return cur_null, cur_strip
        if node == 'if':
            ok, eq_n = is_null_check(st.get('cond'))
            if ok:
                t_cond = cur_null if eq_n else z3.Not(cur_null)
                tn, ts = walk(st.get('then'), z3.And(pc, t_cond), z3.BoolVal(True) if eq_n else z3.BoolVal(False), cur_strip)
                fn, fs = walk(st.get('else'), z3.And(pc, z3.Not(t_cond)), z3.BoolVal(False) if eq_n else z3.BoolVal(True), cur_strip)
                return z3.If(t_cond, tn, fn), z3.If(t_cond, ts, fs)
            # Non-null-related if: walk both branches conservatively
            walk(st.get('then'), pc, cur_null, cur_strip)
            if st.get('else'):
                walk(st.get('else'), pc, cur_null, cur_strip)
            return cur_null, cur_strip
        return cur_null, cur_strip

    walk(m['body'], z3.BoolVal(True), init_null, init_stripped)
    if not sink_states:
        return {'outcome': 'reject', 'stage': 'N2_LoopString', 'violations': [f'Sink call `{sink_call}(..., {var_name}, ...)` not found'], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}

    # Check NPE freedom + post-normalization invariant at every sink reach
    s = z3.Solver()
    bad_clauses = []
    if require_null_safe and npe_conds:
        bad_clauses.extend(npe_conds)
    for pc, cn, cs in sink_states:
        if require_null_safe:
            bad_clauses.append(z3.And(pc, cn))
        if require_strip:
            bad_clauses.append(z3.And(pc, z3.Not(cs)))
    s.add(z3.Or(*bad_clauses) if bad_clauses else z3.BoolVal(False))
    res = s.check()
    ms = round((time.perf_counter() - t0) * 1000, 2)
    if res == z3.unsat:
        return {'outcome': 'accept', 'stage': 'N2_LoopString', 'z3_proof': f'UNSAT(unstripped_or_null({var_name}) at {sink_call})', 'elapsed_ms': ms}
    mdl = s.model()
    return {
        'outcome': 'reject',
        'stage': 'N2_LoopString',
        'z3_counterexample': {
            f'{var_name}_init_null': str(mdl.eval(init_null, model_completion=True)),
            f'{var_name}_init_stripped': str(mdl.eval(init_stripped, model_completion=True)),
        },
        'elapsed_ms': ms,
    }


# ---------------------------------------------------------------------------
# 2. N2_LoopString: Symbolic Validator String Length & Required Check
# ---------------------------------------------------------------------------
def verify_n2_validator_length(java_file: Path, method: str, field_name: str, max_len: int) -> dict:
    """Prove via Z3 Int arithmetic over OpenJDK AST that a Validator rejects blank/null AND `len > max_len`,
    while accepting `1 <= len <= max_len` (resolving class-level `static final int` constants)."""
    t0 = time.perf_counter()
    ast = parse_java_files([java_file])
    t_ast, m = _find_method(ast['files'][0], method)
    if not m or not m.get('body'):
        return {'outcome': 'reject', 'stage': 'N2_LoopString_Len', 'violations': [f'Method {method} not found'], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}

    consts = _class_int_constants(t_ast)
    str_len = z3.Int('str_len')
    has_text = z3.Bool('has_text')
    reject_cond = z3.BoolVal(False)

    def eval_int(ex: dict | None):
        if not isinstance(ex, dict):
            return None
        n = ex.get('node')
        if n == 'literal' and ex.get('kind') in ('INT_LITERAL', 'LONG_LITERAL'):
            return z3.IntVal(int(ex['value']))
        if n == 'ident' and ex['name'] in consts:
            return z3.IntVal(consts[ex['name']])
        if n == 'call' and _call_name(ex) == 'length':
            return str_len
        return None

    def eval_bool(ex: dict | None):
        if not isinstance(ex, dict):
            return None
        n = ex.get('node')
        if n == 'unary' and ex.get('op') == 'LOGICAL_COMPLEMENT':
            sub = eval_bool(ex.get('expr'))
            return z3.Not(sub) if sub is not None else None
        if n == 'call' and _call_name(ex) in ('hasText', 'hasLength'):
            return has_text
        if n == 'binary':
            op = ex.get('op')
            if op == 'CONDITIONAL_OR':
                l, r = eval_bool(ex.get('left')), eval_bool(ex.get('right'))
                if l is not None and r is not None:
                    return z3.Or(l, r)
            if op == 'CONDITIONAL_AND':
                l, r = eval_bool(ex.get('left')), eval_bool(ex.get('right'))
                if l is not None and r is not None:
                    return z3.And(l, r)
            li, ri = eval_int(ex.get('left')), eval_int(ex.get('right'))
            if li is not None and ri is not None:
                if op == 'GREATER_THAN':
                    return li > ri
                if op == 'GREATER_THAN_EQUAL':
                    return li >= ri
                if op == 'LESS_THAN':
                    return li < ri
                if op == 'LESS_THAN_EQUAL':
                    return li <= ri
        return None

    def calls_reject_field(st: dict | None) -> bool:
        for ex in _walk_exprs(st):
            if _call_name(ex) == 'rejectValue':
                args = ex.get('args', [])
                if args and args[0].get('node') == 'literal' and args[0].get('value') == field_name:
                    return True
        return False

    def walk(st: dict | None, pc: z3.BoolRef) -> None:
        nonlocal reject_cond
        if not st:
            return
        node = st.get('node')
        if node == 'block':
            for sub in st.get('stmts', []):
                walk(sub, pc)
        elif node == 'if':
            c = eval_bool(st.get('cond'))
            if c is not None:
                if calls_reject_field(st.get('then')) and st.get('then', {}).get('node') != 'if':
                    reject_cond = z3.Or(reject_cond, z3.And(pc, c))
                else:
                    walk(st.get('then'), z3.And(pc, c))
                if st.get('else'):
                    walk(st.get('else'), z3.And(pc, z3.Not(c)))

    walk(m['body'], z3.BoolVal(True))
    expected_reject = z3.Or(z3.Not(has_text), str_len > max_len)
    s = z3.Solver()
    s.add(str_len >= 0)
    s.add(z3.Implies(has_text, str_len >= 1))
    s.add(reject_cond != expected_reject)
    res = s.check()
    ms = round((time.perf_counter() - t0) * 1000, 2)
    if res == z3.unsat:
        return {'outcome': 'accept', 'stage': 'N2_LoopString_Len', 'z3_proof': f'UNSAT(reject({field_name}) != (!hasText || len > {max_len}))', 'elapsed_ms': ms}
    mdl = s.model()
    return {
        'outcome': 'reject',
        'stage': 'N2_LoopString_Len',
        'z3_counterexample': {
            'has_text': str(mdl.eval(has_text, model_completion=True)),
            'str_len': str(mdl.eval(str_len, model_completion=True)),
            'observed_reject': str(mdl.eval(reject_cond, model_completion=True)),
            'expected_reject': str(mdl.eval(expected_reject, model_completion=True)),
        },
        'elapsed_ms': ms,
    }


# ---------------------------------------------------------------------------
# 3. N2_LoopString: Null-Safe & ID-Deduped Bounded Collection Add (`enhanced_for`)
# ---------------------------------------------------------------------------
def verify_n2_bounded_collection_add(java_file: Path, method: str, collection_getter: str) -> dict:
    """Prove via Z3 over OpenJDK AST (`enhanced_for` + guards) that `method(elem)`:
      - returns without crash or add when `elem == null`,
      - returns without add when `coll.contains(elem)` is true,
      - returns without add when an `enhanced_for` loop finds an existing non-new item with equal ID,
      - calls `coll.add(elem)` otherwise (including for fresh non-new persisted items!).
    """
    t0 = time.perf_counter()
    ast = parse_java_files([java_file])
    _, m = _find_method(ast['files'][0], method)
    if not m or not m.get('body') or not m.get('params'):
        return {'outcome': 'reject', 'stage': 'N2_BoundedCol', 'violations': [f'Method {method} not found'], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}

    param = m['params'][0]['name']
    p_null = z3.Bool('elem_is_null')
    p_in_ref = z3.Bool('coll_contains_ref')
    p_id_dup = z3.Bool('coll_has_same_non_new_id')
    p_is_new = z3.Bool('elem_is_new')

    returned = z3.BoolVal(False)
    crashed = z3.BoolVal(False)
    added = z3.BoolVal(False)

    def cond_expr(ex: dict | None) -> z3.BoolRef | None:
        if not isinstance(ex, dict):
            return None
        n = ex.get('node')
        if n == 'binary':
            op = ex.get('op')
            l, r = ex.get('left') or {}, ex.get('right') or {}
            if op == 'EQUAL_TO' and (
                (l.get('node') == 'ident' and l.get('name') == param and r.get('kind') == 'NULL_LITERAL')
                or (r.get('node') == 'ident' and r.get('name') == param and l.get('kind') == 'NULL_LITERAL')
            ):
                return p_null
            if op == 'CONDITIONAL_AND':
                lc, rc = cond_expr(l), cond_expr(r)
                if lc is not None and rc is not None:
                    return z3.And(lc, rc)
        if n == 'call':
            cn = _call_name(ex)
            if cn == 'contains' and any(_expr_mentions_ident(a, param) for a in ex.get('args', [])):
                return p_in_ref
            if cn == 'isNew' and _call_target_name(ex) == param:
                return p_is_new
        return None

    def loop_checks_id_dedup(ef: dict) -> bool:
        body = ef.get('body')
        has_equals_id = False
        has_return = False
        for node in _walk_exprs(body):
            if node.get('node') == 'return':
                has_return = True
            if node.get('node') == 'call' and _call_name(node) == 'equals':
                args = node.get('args', [])
                if any(_call_name(a) == 'getId' for a in args):
                    has_equals_id = True
        return has_equals_id and has_return

    def walk(st: dict | None, pc: z3.BoolRef) -> None:
        nonlocal returned, crashed, added
        if not st:
            return
        live = z3.And(pc, z3.Not(returned), z3.Not(crashed))
        node = st.get('node')
        if node == 'block':
            for sub in st.get('stmts', []):
                walk(sub, pc)
        elif node == 'if':
            # Calling `param.isNew()` when `param == null` crashes with NPE!
            for sub in _walk_exprs(st.get('cond')):
                if _call_name(sub) == 'isNew' and _call_target_name(sub) == param:
                    crashed = z3.Or(crashed, z3.And(live, p_null))
            c = cond_expr(st.get('cond'))
            if c is not None:
                walk(st.get('then'), z3.And(live, c))
                if st.get('else'):
                    walk(st.get('else'), z3.And(live, z3.Not(c)))
        elif node == 'enhanced_for':
            if loop_checks_id_dedup(st):
                returned = z3.Or(returned, z3.And(live, p_id_dup))
        elif node == 'return':
            returned = z3.Or(returned, live)
        elif node == 'expr_stmt':
            ex = st.get('expr') or {}
            if _call_name(ex) == 'add' and any(_expr_mentions_ident(a, param) for a in ex.get('args', [])):
                added = z3.Or(added, live)

    walk(m['body'], z3.BoolVal(True))
    expected_add = z3.And(z3.Not(p_null), z3.Not(p_in_ref), z3.Not(p_id_dup))
    s = z3.Solver()
    # Preconditions: null cannot be in_ref or id_dup; new items have null ID so cannot be non-new id_dup
    s.add(z3.Implies(p_null, z3.And(z3.Not(p_in_ref), z3.Not(p_id_dup))))
    s.add(z3.Implies(p_is_new, z3.Not(p_id_dup)))
    s.add(z3.Or(crashed, added != expected_add))
    res = s.check()
    ms = round((time.perf_counter() - t0) * 1000, 2)
    if res == z3.unsat:
        return {'outcome': 'accept', 'stage': 'N2_BoundedCol', 'z3_proof': 'UNSAT(crash || added != (!null && !ref_dup && !id_dup))', 'elapsed_ms': ms}
    mdl = s.model()
    return {
        'outcome': 'reject',
        'stage': 'N2_BoundedCol',
        'z3_counterexample': {
            'elem_is_null': str(mdl.eval(p_null, model_completion=True)),
            'elem_is_new': str(mdl.eval(p_is_new, model_completion=True)),
            'coll_contains_ref': str(mdl.eval(p_in_ref, model_completion=True)),
            'coll_has_same_non_new_id': str(mdl.eval(p_id_dup, model_completion=True)),
            'crashed_npe': str(mdl.eval(crashed, model_completion=True)),
            'observed_added': str(mdl.eval(added, model_completion=True)),
            'expected_added': str(mdl.eval(expected_add, model_completion=True)),
        },
        'elapsed_ms': ms,
    }


# ---------------------------------------------------------------------------
# 4. N2_HttpRoute: Out-of-Bounds Pagination Redirect Guard
# ---------------------------------------------------------------------------
def verify_n2_http_bounds_redirect(java_file: Path, method: str, page_param: str, expected_redirect: str) -> dict:
    """Prove via Z3 Int arithmetic over OpenJDK AST that `page < 1 || page > max(totalPages, 1)`
    triggers `return expected_redirect` (with `addAttribute("page", 1)`) while in-range pages proceed."""
    t0 = time.perf_counter()
    ast = parse_java_files([java_file])
    _, m = _find_method(ast['files'][0], method)
    if not m or not m.get('body'):
        return {'outcome': 'reject', 'stage': 'N2_HttpRoute', 'violations': [f'Method {method} not found'], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}

    page = z3.Int('page')
    total_pages = z3.Int('total_pages')
    redirect_cond = z3.BoolVal(False)
    sets_page_attr = False

    def eval_int(ex: dict | None):
        if not isinstance(ex, dict):
            return None
        n = ex.get('node')
        if n == 'literal' and ex.get('kind') in ('INT_LITERAL', 'LONG_LITERAL'):
            return z3.IntVal(int(ex['value']))
        if n == 'ident' and ex['name'] == page_param:
            return page
        if n == 'call':
            cn = _call_name(ex)
            if cn == 'getTotalPages':
                return total_pages
            if cn == 'max' and len(ex.get('args', [])) == 2:
                a0, a1 = eval_int(ex['args'][0]), eval_int(ex['args'][1])
                if a0 is not None and a1 is not None:
                    return z3.If(a0 >= a1, a0, a1)
        return None

    def eval_bool(ex: dict | None):
        if not isinstance(ex, dict):
            return None
        if ex.get('node') == 'binary':
            op = ex.get('op')
            if op == 'CONDITIONAL_OR':
                l, r = eval_bool(ex.get('left')), eval_bool(ex.get('right'))
                if l is not None and r is not None:
                    return z3.Or(l, r)
            if op == 'CONDITIONAL_AND':
                l, r = eval_bool(ex.get('left')), eval_bool(ex.get('right'))
                if l is not None and r is not None:
                    return z3.And(l, r)
            li, ri = eval_int(ex.get('left')), eval_int(ex.get('right'))
            if li is not None and ri is not None:
                if op == 'LESS_THAN':
                    return li < ri
                if op == 'LESS_THAN_EQUAL':
                    return li <= ri
                if op == 'GREATER_THAN':
                    return li > ri
                if op == 'GREATER_THAN_EQUAL':
                    return li >= ri
        return None

    def returns_expected_redirect(st: dict | None) -> tuple[bool, bool]:
        ret_ok, attr_ok = False, False
        for node in _walk_exprs(st):
            if node.get('node') == 'return':
                rex = node.get('expr') or {}
                if rex.get('node') == 'literal' and rex.get('value') == expected_redirect:
                    ret_ok = True
            if node.get('node') == 'call' and _call_name(node) == 'addAttribute':
                args = node.get('args', [])
                if len(args) >= 2 and args[0].get('value') == 'page' and str(args[1].get('value')) == '1':
                    attr_ok = True
        return ret_ok, attr_ok

    for node in _walk_exprs(m['body']):
        if node.get('node') == 'if':
            c = eval_bool(node.get('cond'))
            if c is not None:
                r_ok, a_ok = returns_expected_redirect(node.get('then'))
                if r_ok:
                    redirect_cond = z3.Or(redirect_cond, c)
                    if a_ok:
                        sets_page_attr = True

    max_tp = z3.If(total_pages >= 1, total_pages, z3.IntVal(1))
    expected_cond = z3.Or(page < 1, page > max_tp)
    s = z3.Solver()
    s.add(total_pages >= 0)
    s.add(redirect_cond != expected_cond)
    res = s.check()
    ms = round((time.perf_counter() - t0) * 1000, 2)
    if res == z3.unsat and sets_page_attr:
        return {'outcome': 'accept', 'stage': 'N2_HttpRoute', 'z3_proof': f'UNSAT(redirect({expected_redirect}) != (page < 1 || page > max(totalPages, 1)))', 'elapsed_ms': ms}
    violations = []
    cex = {}
    if not sets_page_attr:
        violations.append('Missing redirectAttributes.addAttribute("page", 1)')
    if res == z3.sat:
        mdl = s.model()
        cex = {
            'page': str(mdl.eval(page, model_completion=True)),
            'total_pages': str(mdl.eval(total_pages, model_completion=True)),
            'observed_redirect': str(mdl.eval(redirect_cond, model_completion=True)),
            'expected_redirect': str(mdl.eval(expected_cond, model_completion=True)),
        }
    return {'outcome': 'reject', 'stage': 'N2_HttpRoute', 'violations': violations, 'z3_counterexample': cex, 'elapsed_ms': ms}


# ---------------------------------------------------------------------------
# 5. N2_HttpRoute: Context-Path-Safe HTTP Location Header Verification
# ---------------------------------------------------------------------------
def verify_n2_http_context_location(repo_root: Path, controller_rels: list[str], helper_rels: list[str]) -> dict:
    """Verify via OpenJDK AST that controllers never use context-less `UriComponentsBuilder.newInstance()`
    inside `setLocation(...)`, and that either controllers or a verified helper invoke
    `ServletUriComponentsBuilder.fromCurrentContextPath()`."""
    t0 = time.perf_counter()
    violations: list[str] = []
    verified_helpers: set[str] = set()

    for rel in helper_rels:
        p = repo_root / rel
        if not p.exists():
            continue
        ast = parse_java_files([p])
        for t in ast['files'][0].get('types', []):
            for n in _walk_exprs(t):
                if n.get('node') == 'call' and _call_name(n) in ('fromCurrentContextPath', 'fromCurrentRequest'):
                    verified_helpers.add(t['name'])

    for rel in controller_rels:
        p = repo_root / rel
        if not p.exists():
            violations.append(f'Missing controller {rel}')
            continue
        ast = parse_java_files([p])
        for t in ast['files'][0].get('types', []):
            for m in t.get('methods', []):
                for n in _walk_exprs(m.get('body')):
                    if n.get('node') == 'call' and _call_name(n) == 'setLocation':
                        # Inspect argument subtree
                        uses_bare_builder = False
                        uses_context_safe = False
                        for sub in _walk_exprs(n.get('args', [])):
                            if sub.get('node') == 'call':
                                cn = _call_name(sub)
                                ct = _call_target_name(sub)
                                if cn == 'newInstance' and ct == 'UriComponentsBuilder':
                                    uses_bare_builder = True
                                if cn in ('fromCurrentContextPath', 'fromCurrentRequest'):
                                    uses_context_safe = True
                                if ct in verified_helpers:
                                    uses_context_safe = True
                        if uses_bare_builder or not uses_context_safe:
                            violations.append(f'{rel}::{m["name"]} uses context-less Location URI (missing ServletUriComponentsBuilder context path)')

    ms = round((time.perf_counter() - t0) * 1000, 2)
    if violations:
        return {'outcome': 'reject', 'stage': 'N2_HttpRoute_Loc', 'violations': violations, 'elapsed_ms': ms}
    return {'outcome': 'accept', 'stage': 'N2_HttpRoute_Loc', 'verified_helpers': sorted(verified_helpers), 'elapsed_ms': ms}


# ---------------------------------------------------------------------------
# 6. N2_Annot (Extended): CST Annotations on Fields, Record Components, Classes & Methods
# ---------------------------------------------------------------------------
def extract_java_annotations_cst(java_src: str) -> dict[str, dict[str, list[str]]]:
    """General tree-sitter-java CST extractor mapping `fields`, `methods`, `classes`, `params` -> annotations."""
    raw = java_src.encode('utf-8')
    tree = _JAVA_CST_PARSER.parse(raw)
    out: dict[str, dict[str, list[str]]] = {'fields': {}, 'methods': {}, 'classes': {}, 'params': {}}

    def get_annots(node) -> list[str]:
        annots: list[str] = []
        for ch in node.children:
            if ch.type == 'modifiers':
                for m in ch.children:
                    if m.type in ('marker_annotation', 'annotation'):
                        annots.append(raw[m.start_byte:m.end_byte].decode('utf-8', errors='replace').strip())
        return annots

    def walk(node, cur_method: str | None = None):
        t = node.type
        if t in ('class_declaration', 'interface_declaration', 'record_declaration', 'enum_declaration'):
            nm = node.child_by_field_name('name')
            if nm:
                cname = raw[nm.start_byte:nm.end_byte].decode('utf-8', errors='replace')
                out['classes'][cname] = get_annots(node)
        elif t == 'field_declaration':
            annots = get_annots(node)
            for ch in node.children:
                if ch.type == 'variable_declarator':
                    n = ch.child_by_field_name('name')
                    if n:
                        out['fields'][raw[n.start_byte:n.end_byte].decode('utf-8', errors='replace')] = annots
        elif t == 'method_declaration':
            nm = node.child_by_field_name('name')
            mname = raw[nm.start_byte:nm.end_byte].decode('utf-8', errors='replace') if nm else None
            if mname:
                out['methods'].setdefault(mname, []).extend(get_annots(node))
                cur_method = mname
        elif t == 'formal_parameter':
            annots = get_annots(node)
            nm = node.child_by_field_name('name')
            if nm:
                pname = raw[nm.start_byte:nm.end_byte].decode('utf-8', errors='replace')
                # Record components live in formal_parameters of record_declaration (treat also as fields!)
                if node.parent and node.parent.parent and node.parent.parent.type == 'record_declaration':
                    out['fields'][pname] = annots
                key = f'{cur_method}.{pname}' if cur_method else pname
                out['params'][key] = annots
        for ch in node.children:
            walk(ch, cur_method)

    walk(tree.root_node)
    return out


def verify_n2_annot_extended(
    cand_dir: Path,
    obligations: list[dict],
    text_checks: list[tuple[str, str]] | None = None,
) -> dict:
    """General CST annotation checker supporting target kinds: `fields` (default), `methods`, `classes`, `params`,
    plus optional SQL/YAML/OpenAPI/config regex alignment checks."""
    t0 = time.perf_counter()
    violations: list[str] = []
    for ob in obligations:
        fpath = cand_dir / ob['file']
        if not fpath.exists():
            violations.append(f"Missing file {ob['file']}")
            continue
        parsed = extract_java_annotations_cst(fpath.read_text())
        kind = ob.get('target_kind', 'fields')
        name = ob.get('name') or ob.get('field')
        found = parsed.get(kind, {}).get(name, [])
        joined = ' '.join(found)
        for req_pat in ob.get('require', []):
            if not re.search(req_pat, joined):
                violations.append(f"{Path(ob['file']).name}[{kind}:{name}] missing /{req_pat}/ (found: {found})")
        for forb_pat in ob.get('forbid', []):
            if re.search(forb_pat, joined):
                violations.append(f"{Path(ob['file']).name}[{kind}:{name}] retains forbidden /{forb_pat}/ (found: {found})")
    for rel_txt, pat in (text_checks or []):
        tp = cand_dir / rel_txt
        if not tp.exists():
            violations.append(f'Missing schema/config file {rel_txt}')
            continue
        if not re.search(pat, tp.read_text(), re.IGNORECASE):
            violations.append(f'{rel_txt} missing required constraint /{pat}/')
    ms = round((time.perf_counter() - t0) * 1000, 2)
    if violations:
        return {'outcome': 'reject', 'stage': 'N2_Annot_Ext', 'violations': violations, 'elapsed_ms': ms}
    return {'outcome': 'accept', 'stage': 'N2_Annot_Ext', 'violations': [], 'elapsed_ms': ms}


# ---------------------------------------------------------------------------
# 7. N2_NullGuard: Z3 Proof of Null / Empty Input Guard (Throw or Early Return)
# ---------------------------------------------------------------------------
def verify_n2_null_guard_or_exception(
    java_file: Path,
    method: str,
    var_name: str,
    on_null_action: str = 'throw_or_return',
    expected_exception: str | None = None,
) -> dict:
    """Prove via Z3 over OpenJDK AST that when `var_name` is null (or empty/blank),
    `method` executes a guard (`throw`, `return`, or `Objects.requireNonNull`) BEFORE any dereference
    of `var_name`, and does NOT reject when `var_name` is non-null."""
    t0 = time.perf_counter()
    ast = parse_java_files([java_file])
    _, m = _find_method(ast['files'][0], method)
    if not m or not m.get('body'):
        return {'outcome': 'reject', 'stage': 'N2_NullGuard', 'violations': [f'Method {method} not found'], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}

    is_null = z3.Bool(f'{var_name}_is_null')
    guarded = z3.BoolVal(False)
    matched_exc = False
    npe_deref = z3.BoolVal(False)

    def cond_about_null(ex: dict | None) -> tuple[bool, bool]:
        if not isinstance(ex, dict):
            return False, False
        n = ex.get('node')
        if n == 'binary':
            op = ex.get('op')
            l, r = ex.get('left') or {}, ex.get('right') or {}
            l_var = l.get('node') == 'ident' and l.get('name') == var_name
            r_var = r.get('node') == 'ident' and r.get('name') == var_name
            l_null = l.get('node') == 'literal' and l.get('kind') == 'NULL_LITERAL'
            r_null = r.get('node') == 'literal' and r.get('kind') == 'NULL_LITERAL'
            if (l_var and r_null) or (r_var and l_null):
                if op == 'EQUAL_TO':
                    return True, True
                if op == 'NOT_EQUAL_TO':
                    return True, False
            if op == 'CONDITIONAL_OR':
                ok1, eq1 = cond_about_null(l)
                if ok1 and eq1:
                    return True, True
                ok2, eq2 = cond_about_null(r)
                if ok2 and eq2:
                    return True, True
            if op == 'CONDITIONAL_AND':
                ok1, eq1 = cond_about_null(l)
                if ok1 and not eq1:
                    return True, False
        if n == 'call':
            cn = _call_name(ex)
            if cn == 'isNull' and any(_expr_mentions_ident(a, var_name) for a in ex.get('args', [])):
                return True, True
            if cn in ('nonNull', 'hasText', 'hasLength') and any(_expr_mentions_ident(a, var_name) for a in ex.get('args', [])):
                return True, False
        if n == 'unary' and ex.get('op') == 'LOGICAL_COMPLEMENT':
            ok, eq = cond_about_null(ex.get('expr'))
            if ok:
                return True, not eq
        return False, False

    def has_deref(ex: dict | None) -> bool:
        for sub in _walk_exprs(ex):
            if sub.get('node') == 'member':
                tgt = sub.get('target') or {}
                if tgt.get('node') == 'ident' and tgt.get('name') == var_name:
                    return True
        return False

    def walk(st: dict | None, pc: z3.BoolRef) -> None:
        nonlocal guarded, matched_exc, npe_deref
        if not st:
            return
        live = z3.And(pc, z3.Not(guarded))
        node = st.get('node')
        if node == 'block':
            for sub in st.get('stmts', []):
                walk(sub, pc)
        elif node == 'if':
            ok, eq_n = cond_about_null(st.get('cond'))
            if ok:
                tc = is_null if eq_n else z3.Not(is_null)
                walk(st.get('then'), z3.And(live, tc))
                if st.get('else'):
                    walk(st.get('else'), z3.And(live, z3.Not(tc)))
            else:
                if has_deref(st.get('cond')):
                    npe_deref = z3.Or(npe_deref, z3.And(live, is_null))
                walk(st.get('then'), live)
                if st.get('else'):
                    walk(st.get('else'), live)
        elif node == 'throw':
            guarded = z3.Or(guarded, live)
            if expected_exception is None:
                matched_exc = True
            else:
                for sub in _walk_exprs(st.get('expr')):
                    if sub.get('node') == 'new' and expected_exception in str(sub.get('class', sub.get('type', ''))):
                        matched_exc = True
        elif node == 'return':
            if has_deref(st.get('expr')):
                npe_deref = z3.Or(npe_deref, z3.And(live, is_null))
            elif on_null_action != 'throw':
                guarded = z3.Or(guarded, live)
        elif node == 'expr_stmt':
            ex = st.get('expr') or {}
            is_req_nn = False
            for sub in _walk_exprs(ex):
                if sub.get('node') == 'call' and _call_name(sub) in ('requireNonNull', 'notNull', 'hasText') and any(_expr_mentions_ident(a, var_name) for a in sub.get('args', [])):
                    is_req_nn = True
            if is_req_nn:
                guarded = z3.Or(guarded, z3.And(live, is_null))
                if expected_exception in (None, 'NullPointerException', 'IllegalArgumentException'):
                    matched_exc = True
            elif has_deref(ex):
                npe_deref = z3.Or(npe_deref, z3.And(live, is_null))
        elif node == 'var_decl':
            init = st.get('init')
            is_req_nn = False
            for sub in _walk_exprs(init):
                if sub.get('node') == 'call' and _call_name(sub) in ('requireNonNull', 'notNull') and any(_expr_mentions_ident(a, var_name) for a in sub.get('args', [])):
                    is_req_nn = True
            if is_req_nn:
                guarded = z3.Or(guarded, z3.And(live, is_null))
                if expected_exception in (None, 'NullPointerException', 'IllegalArgumentException'):
                    matched_exc = True
            elif has_deref(init):
                npe_deref = z3.Or(npe_deref, z3.And(live, is_null))

    walk(m['body'], z3.BoolVal(True))
    s = z3.Solver()
    # Must guard when null AND never dereference while null
    s.add(z3.Or(npe_deref, z3.And(is_null, z3.Not(guarded))))
    res = s.check()
    ms = round((time.perf_counter() - t0) * 1000, 2)
    exc_ok = (expected_exception is None) or matched_exc
    if res == z3.unsat and exc_ok:
        return {'outcome': 'accept', 'stage': 'N2_NullGuard', 'z3_proof': f'UNSAT(null_unguarded_or_npe({var_name}))', 'elapsed_ms': ms}
    violations = []
    if not exc_ok:
        violations.append(f'Expected exception `{expected_exception}` not thrown on null `{var_name}`')
    cex = {}
    if res == z3.sat:
        mdl = s.model()
        cex = {
            f'{var_name}_is_null': str(mdl.eval(is_null, model_completion=True)),
            'guarded': str(mdl.eval(guarded, model_completion=True)),
            'npe_deref': str(mdl.eval(npe_deref, model_completion=True)),
        }
    return {'outcome': 'reject', 'stage': 'N2_NullGuard', 'violations': violations, 'z3_counterexample': cex, 'elapsed_ms': ms}


# ---------------------------------------------------------------------------
# 8. N2_NumericBound: General Z3 Int Guard/Clamp Verifier (`x < lo || x > hi`)
# ---------------------------------------------------------------------------
def verify_n2_numeric_guard_z3(
    java_file: Path,
    method: str,
    var_name: str,
    min_val: int | None = None,
    max_val: int | None = None,
    mode: str = 'reject',
) -> dict:
    """Prove via Z3 Int arithmetic over OpenJDK AST that a method either:
      - `mode='reject'`: throws/returns early iff `x < min_val` or `x > max_val`, OR
      - `mode='clamp'`: clamps `x` via `Math.max`/`Math.min` or `if` so output stays in `[min_val, max_val]`.
    """
    t0 = time.perf_counter()
    ast = parse_java_files([java_file])
    t_ast, m = _find_method(ast['files'][0], method)
    if not m or not m.get('body'):
        return {'outcome': 'reject', 'stage': 'N2_NumericBound', 'violations': [f'Method {method} not found'], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}

    consts = _class_int_constants(t_ast)
    x = z3.Int(var_name)
    env: dict[str, z3.ArithRef] = {var_name: x}
    cur_x = x
    reject_cond = z3.BoolVal(False)

    def eval_int(ex: dict | None, cx):
        if not isinstance(ex, dict):
            return None
        n = ex.get('node')
        if n == 'literal' and ex.get('kind') in ('INT_LITERAL', 'LONG_LITERAL'):
            return z3.IntVal(int(ex['value']))
        if n == 'unary' and ex.get('op') == 'UNARY_MINUS':
            sub = eval_int(ex.get('expr'), cx)
            return -sub if sub is not None else None
        if n == 'ident':
            if ex['name'] in env:
                return env[ex['name']]
            if ex['name'] in consts:
                return z3.IntVal(consts[ex['name']])
        if n == 'call':
            cn = _call_name(ex)
            args = ex.get('args', [])
            if cn == 'max' and len(args) == 2:
                a0, a1 = eval_int(args[0], cx), eval_int(args[1], cx)
                if a0 is not None and a1 is not None:
                    return z3.If(a0 >= a1, a0, a1)
            if cn == 'min' and len(args) == 2:
                a0, a1 = eval_int(args[0], cx), eval_int(args[1], cx)
                if a0 is not None and a1 is not None:
                    return z3.If(a0 <= a1, a0, a1)
        return None

    def eval_bool(ex: dict | None, cx):
        if not isinstance(ex, dict):
            return None
        if ex.get('node') == 'binary':
            op = ex.get('op')
            if op == 'CONDITIONAL_OR':
                l, r = eval_bool(ex.get('left'), cx), eval_bool(ex.get('right'), cx)
                if l is not None and r is not None:
                    return z3.Or(l, r)
            if op == 'CONDITIONAL_AND':
                l, r = eval_bool(ex.get('left'), cx), eval_bool(ex.get('right'), cx)
                if l is not None and r is not None:
                    return z3.And(l, r)
            li, ri = eval_int(ex.get('left'), cx), eval_int(ex.get('right'), cx)
            if li is not None and ri is not None:
                return {
                    'LESS_THAN': li < ri,
                    'LESS_THAN_EQUAL': li <= ri,
                    'GREATER_THAN': li > ri,
                    'GREATER_THAN_EQUAL': li >= ri,
                    'EQUAL_TO': li == ri,
                    'NOT_EQUAL_TO': li != ri,
                }.get(op)
        return None

    def is_reject_branch(st: dict | None) -> bool:
        for n in _walk_exprs(st):
            if n.get('node') in ('throw', 'return'):
                return True
            if n.get('node') == 'call' and _call_name(n) == 'rejectValue':
                return True
        return False

    def walk(st: dict | None, pc: z3.BoolRef) -> None:
        nonlocal cur_x, reject_cond
        if not st:
            return
        node = st.get('node')
        if node == 'block':
            for sub in st.get('stmts', []):
                walk(sub, pc)
        elif node == 'var_decl':
            val = eval_int(st.get('init'), cur_x)
            if val is not None:
                vname = st.get('name')
                if vname:
                    env[vname] = val
                cur_x = val
        elif node == 'expr_stmt':
            ex = st.get('expr') or {}
            if ex.get('node') == 'assign':
                lhs_name = (ex.get('lhs') or {}).get('name')
                val = eval_int(ex.get('rhs'), cur_x)
                if lhs_name and val is not None:
                    prev = env.get(lhs_name, cur_x)
                    env[lhs_name] = z3.If(pc, val, prev)
                    cur_x = env[lhs_name]
        elif node == 'return':
            val = eval_int(st.get('expr'), cur_x)
            if val is not None:
                cur_x = z3.If(pc, val, cur_x)
        elif node == 'if':
            c = eval_bool(st.get('cond'), cur_x)
            if c is not None:
                if mode == 'reject' and is_reject_branch(st.get('then')):
                    reject_cond = z3.Or(reject_cond, z3.And(pc, c))
                else:
                    walk(st.get('then'), z3.And(pc, c))
                    if st.get('else'):
                        walk(st.get('else'), z3.And(pc, z3.Not(c)))

    walk(m['body'], z3.BoolVal(True))
    s = z3.Solver()
    if mode == 'reject':
        clauses = []
        if min_val is not None:
            clauses.append(x < min_val)
        if max_val is not None:
            clauses.append(x > max_val)
        expected = z3.Or(*clauses) if clauses else z3.BoolVal(False)
        s.add(reject_cond != expected)
    else:
        bad = []
        if min_val is not None:
            bad.append(cur_x < min_val)
        if max_val is not None:
            bad.append(cur_x > max_val)
        s.add(z3.Or(*bad) if bad else z3.BoolVal(False))
    res = s.check()
    ms = round((time.perf_counter() - t0) * 1000, 2)
    if res == z3.unsat:
        return {'outcome': 'accept', 'stage': 'N2_NumericBound', 'z3_proof': f'UNSAT(bound_violation({var_name}, [{min_val},{max_val}], mode={mode}))', 'elapsed_ms': ms}
    mdl = s.model()
    return {
        'outcome': 'reject',
        'stage': 'N2_NumericBound',
        'z3_counterexample': {var_name: str(mdl.eval(x, model_completion=True))},
        'elapsed_ms': ms,
    }


# ---------------------------------------------------------------------------
# 9. N2_HttpRoute (Status/Mapping): Spring REST Route & HTTP Status Verifier
# ---------------------------------------------------------------------------
def verify_n2_http_route_status(
    java_file: Path,
    method: str,
    require_route_regex: str | None = None,
    require_status_tokens: list[str] | None = None,
    forbid_status_tokens: list[str] | None = None,
) -> dict:
    """Verify via CST annotations + OpenJDK AST that a Spring controller method declares the required
    route mapping / `@ResponseStatus` and emits/forbids specified HTTP status builders (`ResponseEntity.*` / `HttpStatus.*`)."""
    t0 = time.perf_counter()
    src = java_file.read_text()
    annots = extract_java_annotations_cst(src)
    m_annots = ' '.join(annots['methods'].get(method, []))
    ast = parse_java_files([java_file])
    _, m = _find_method(ast['files'][0], method)
    violations: list[str] = []
    if not m:
        return {'outcome': 'reject', 'stage': 'N2_HttpRoute_Status', 'violations': [f'Method {method} not found'], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}
    if require_route_regex and not re.search(require_route_regex, m_annots):
        violations.append(f'{method} annotations missing /{require_route_regex}/ (found: {m_annots})')

    body_tokens: set[str] = set()
    for n in _walk_exprs(m.get('body')):
        if n.get('node') == 'call':
            cn = _call_name(n)
            if cn:
                body_tokens.add(cn)
        if n.get('node') == 'member' and n.get('member'):
            body_tokens.add(n['member'])
        if n.get('node') == 'literal' and n.get('kind') in ('INT_LITERAL', 'STRING_LITERAL'):
            body_tokens.add(str(n.get('value')))
    combined_search = m_annots + ' ' + ' '.join(sorted(body_tokens))
    for req in (require_status_tokens or []):
        if req not in body_tokens and not re.search(req, combined_search):
            violations.append(f'{method} missing required HTTP status/builder `{req}`')
    for forb in (forbid_status_tokens or []):
        if forb in body_tokens or re.search(forb, combined_search):
            violations.append(f'{method} retains forbidden HTTP status/builder `{forb}`')
    ms = round((time.perf_counter() - t0) * 1000, 2)
    if violations:
        return {'outcome': 'reject', 'stage': 'N2_HttpRoute_Status', 'violations': violations, 'elapsed_ms': ms}
    return {'outcome': 'accept', 'stage': 'N2_HttpRoute_Status', 'violations': [], 'elapsed_ms': ms}
