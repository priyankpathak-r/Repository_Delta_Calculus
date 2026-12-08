"""Milestone 2: Alpha-Invariant Intra-Procedural Java AST -> FF-IR v2 Extractor.

Consumes real OpenJDK 17 AST JSON emitted by JavaAstExtractor.java, performs:
  1. Alpha-renaming invariance (parameter/local names map to canonical symbolic roles),
  2. Intra-procedural private helper method inlining,
  3. Control-flow normalization (if/else, switch, ternary, Optional, early-throw guards),
  4. Open-row parametric tracking (extend_existing vs. rebuild_new).
"""
from __future__ import annotations
from pathlib import Path
import json
import subprocess

HERE = Path(__file__).resolve().parent


def parse_java_files(paths: list[Path]) -> dict:
    """Invoke OpenJDK 17 JavaAstExtractor on one or more .java files."""
    cmd = ['java', '-cp', str(HERE), 'JavaAstExtractor', *[str(p) for p in paths]]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def s_const(kind: str, val) -> dict:
    return {'ir': 'const', 'kind': kind, 'val': val}


def s_sym(name: str, sym_type: str = 'any') -> dict:
    return {'ir': 'sym', 'name': name, 'type': sym_type}


def s_field(obj: dict, field: str) -> dict:
    return {'ir': 'select', 'obj': obj, 'field': field}


def s_if(cond: dict, then_e: dict, else_e: dict) -> dict:
    if cond == {'ir': 'const', 'kind': 'bool', 'val': True}:
        return then_e
    if cond == {'ir': 'const', 'kind': 'bool', 'val': False}:
        return else_e
    return {'ir': 'if', 'cond': cond, 'then': then_e, 'else': else_e}


def s_bin(op: str, left: dict, right: dict) -> dict:
    return {'ir': 'bin', 'op': op, 'left': left, 'right': right}


def s_un(op: str, expr: dict) -> dict:
    return {'ir': 'un', 'op': op, 'expr': expr}


def s_is_null(expr: dict) -> dict:
    return {'ir': 'is_null', 'expr': expr}


def s_or(a: dict, b: dict) -> dict:
    if a == s_const('bool', False):
        return b
    if b == s_const('bool', False):
        return a
    if a == s_const('bool', True) or b == s_const('bool', True):
        return s_const('bool', True)
    return s_bin('OR', a, b)


def s_and(a: dict, b: dict) -> dict:
    if a == s_const('bool', True):
        return b
    if b == s_const('bool', True):
        return a
    if a == s_const('bool', False) or b == s_const('bool', False):
        return s_const('bool', False)
    return s_bin('AND', a, b)


def s_not(a: dict) -> dict:
    if a.get('ir') == 'const' and a.get('kind') == 'bool':
        return s_const('bool', not a['val'])
    if a.get('ir') == 'un' and a.get('op') == 'NOT':
        return a['expr']
    return s_un('NOT', a)


COLLECTION_CLASSES = {'ArrayList', 'LinkedList', 'HashSet', 'LinkedHashSet', 'TreeSet', 'List', 'Set', 'Collection'}


def _base_class_name(raw_cls: str) -> str:
    s = raw_cls.split('<', 1)[0].strip()
    if '.' in s:
        s = s.rsplit('.', 1)[-1]
    return s


def s_set_empty() -> dict:
    return {'ir': 'set_empty'}


def s_set_add(s_ir: dict, elem: dict) -> dict:
    return {'ir': 'set_add', 'set': s_ir, 'elem': elem}


def s_set_remove(s_ir: dict, elem: dict) -> dict:
    return {'ir': 'set_remove', 'set': s_ir, 'elem': elem}


def getter_to_field(mname: str) -> str | None:
    if mname.startswith('get') and len(mname) > 3 and mname[3].isupper():
        return mname[3].lower() + mname[4:]
    if mname.startswith('is') and len(mname) > 2 and mname[2].isupper():
        return mname[2].lower() + mname[3:]
    return None


def setter_to_field(mname: str) -> str | None:
    if mname.startswith('set') and len(mname) > 3 and mname[3].isupper():
        return mname[3].lower() + mname[4:]
    return None


class SymbolicJavaEvaluator:
    """Alpha-invariant intra-procedural symbolic evaluator for Java method ASTs."""

    def __init__(self, class_ast: dict):
        self.class_ast = class_ast
        self.methods = {m['name']: m for m in class_ast.get('methods', [])}

    def extract_method_ir(self, method_name: str, param_roles: dict[int, tuple[str, str]] | None = None) -> dict:
        """Symbolically evaluate method_name into canonical FF-IR v2.

        param_roles maps parameter index -> (canonical_role_name, type_hint).
        If omitted, parameters are named canonically by index (arg0, arg1, ...).
        """
        m = self.methods.get(method_name)
        if not m or not m.get('body'):
            raise ValueError(f'Method {method_name} not found in {self.class_ast["name"]}')

        env: dict[str, dict] = {}
        objects: dict[str, dict] = {}  # var_name -> {'origin': 'existing'|'new', 'fields': {f: expr}}

        for idx, p in enumerate(m['params']):
            pname = p['name']
            ptype = p['type']
            if param_roles and idx in param_roles:
                role_name, role_type = param_roles[idx]
            else:
                role_name, role_type = f'arg{idx}', ptype
            sym = s_sym(role_name, role_type)
            env[pname] = sym
            if role_name == 'existing':
                objects[pname] = {'origin': 'existing', 'base': sym, 'fields': {}}

        state = {
            'env': env,
            'objects': objects,
            'reject_cond': s_const('bool', False),
            'returned_cond': s_const('bool', False),
            'crash_cond': s_const('bool', False),
            'effects': {
                'loaded': s_const('bool', False),
                'saved': s_const('bool', False),
            },
            'set_aliases': {},
            'saved_obj': None,
            'return_expr': None,
            'return_obj': None,
        }
        # Seed class-level constant fields (e.g., private static final int MAX_DISCOUNT = 50)
        for fld in self.class_ast.get('fields', []):
            fname = fld.get('name')
            finit = fld.get('init')
            if fname and finit is not None and fname not in env:
                try:
                    env[fname] = self._eval_expr(finit, state, s_const('bool', True), inline_depth=0)
                except Exception:
                    pass
        self._exec_stmt(m['body'], state, path_cond=s_const('bool', True), inline_depth=0)

        ret_obj = state['return_obj'] or state['saved_obj']
        if ret_obj is None and state['return_expr'] and state['return_expr'].get('ir') == 'sym':
            # Returned a parameter or local directly
            for vname, sym in state['env'].items():
                if sym == state['return_expr'] and vname in state['objects']:
                    ret_obj = state['objects'][vname]
                    break

        return {
            'class': self.class_ast['name'],
            'method': method_name,
            'start_line': m['start_line'],
            'end_line': m['end_line'],
            'reject_cond': state['reject_cond'],
            'crash_cond': state['crash_cond'],
            'effects': state['effects'],
            'row_origin': ret_obj['origin'] if ret_obj else 'scalar',
            'fields': ret_obj['fields'] if ret_obj else {},
            'return_expr': state['return_expr'],
        }

    def _exec_stmt(self, st: dict | None, state: dict, path_cond: dict, inline_depth: int) -> None:
        if st is None:
            return
        node = st['node']
        if node == 'block':
            for sub in st['stmts']:
                term = s_or(s_or(state['reject_cond'], state['crash_cond']), state.get('returned_cond', s_const('bool', False)))
                live = s_and(path_cond, s_not(term))
                self._exec_stmt(sub, state, live, inline_depth)
        elif node == 'var_decl':
            vname = st['name']
            init = st.get('init')
            if init and init.get('node') == 'new':
                bcls = _base_class_name(init['class'])
                if bcls in COLLECTION_CLASSES:
                    cargs = init.get('args', [])
                    if len(cargs) == 1:
                        src_set = self._eval_expr(cargs[0], state, path_cond, inline_depth)
                        state['env'][vname] = src_set
                    else:
                        state['env'][vname] = s_set_empty()
                    state['set_aliases'][vname] = None
                else:
                    obj_sym = s_sym(f'new_{init["class"]}', init['class'])
                    state['env'][vname] = obj_sym
                    state['objects'][vname] = {'origin': 'new', 'base': obj_sym, 'fields': {}}
            else:
                val = self._eval_expr(init, state, path_cond, inline_depth)
                if val.get('ir') == 'loaded_existing':
                    obj_sym = s_sym('existing', 'Entity')
                    state['env'][vname] = obj_sym
                    state['objects'][vname] = {'origin': 'existing', 'base': obj_sym, 'fields': {}}
                else:
                    state['env'][vname] = val
                    # Alias tracking if local aliases an existing object
                    if init and init.get('node') == 'ident' and init['name'] in state['objects']:
                        state['objects'][vname] = state['objects'][init['name']]
                    # Collection getter alias: e.g., Set<Integer> tags = existing.getTags();
                    if init and init.get('node') == 'call':
                        isel = init.get('select', {})
                        if isel.get('node') == 'member' and len(init.get('args', [])) == 0:
                            gf = getter_to_field(isel['member'])
                            tgt = isel.get('target', {})
                            if gf and tgt.get('node') == 'ident' and tgt['name'] in state['objects']:
                                state['set_aliases'][vname] = (tgt['name'], gf)
        elif node == 'expr_stmt':
            self._eval_expr(st['expr'], state, path_cond, inline_depth)
        elif node == 'if':
            cond = self._eval_expr(st['cond'], state, path_cond, inline_depth)
            self._exec_stmt(st['then'], state, s_and(path_cond, cond), inline_depth)
            if st.get('else'):
                self._exec_stmt(st['else'], state, s_and(path_cond, s_not(cond)), inline_depth)
        elif node == 'switch':
            sw_val = self._eval_expr(st['expr'], state, path_cond, inline_depth)
            # Java 17 JLS §14.11.3: switching on a null reference/enum throws NullPointerException
            # before matching default:. Guard non-primitive switch selectors accordingly.
            sw_is_primitive = (
                (sw_val.get('ir') == 'const' and sw_val.get('kind') in ('int', 'real', 'bool'))
                or (sw_val.get('ir') == 'sym' and sw_val.get('type') in ('int', 'long', 'short', 'byte', 'char', 'boolean'))
            )
            if not sw_is_primitive:
                npe_cond = s_and(path_cond, {'ir': 'is_null', 'expr': sw_val})
                state['crash_cond'] = s_or(state['crash_cond'], npe_cond)
                sw_path = s_and(path_cond, s_not({'ir': 'is_null', 'expr': sw_val}))
            else:
                sw_path = path_cond
            seen_cond = s_const('bool', False)
            for c in st['cases']:
                labels = c.get('labels', [])
                if not labels:
                    # default branch
                    c_cond = s_not(seen_cond)
                else:
                    c_cond = s_const('bool', False)
                    for lbl in labels:
                        lbl_e = self._eval_expr(lbl, state, sw_path, inline_depth)
                        c_cond = s_or(c_cond, s_bin('EQ', sw_val, lbl_e))
                    seen_cond = s_or(seen_cond, c_cond)
                for sub in c.get('stmts', []):
                    if sub.get('node') == 'other_stmt' and sub.get('kind') == 'BREAK':
                        break
                    self._exec_stmt(sub, state, s_and(sw_path, c_cond), inline_depth)
        elif node == 'throw':
            state['reject_cond'] = s_or(state['reject_cond'], path_cond)
        elif node == 'return':
            ex = st.get('expr')
            val = self._eval_expr(ex, state, path_cond, inline_depth)
            if state['return_expr'] is None:
                state['return_expr'] = val
            else:
                state['return_expr'] = s_if(path_cond, val, state['return_expr'])
            if ex and ex.get('node') == 'ident' and ex['name'] in state['objects']:
                state['return_obj'] = state['objects'][ex['name']]
            elif ex and ex.get('node') == 'call' and state.get('saved_obj') is not None:
                # Handles `return repo.save(entity);`
                csel = ex.get('select', {})
                if csel.get('node') == 'member' and csel.get('member') == 'save':
                    state['return_obj'] = state['saved_obj']
            state['returned_cond'] = s_or(state.get('returned_cond', s_const('bool', False)), path_cond)

    def _eval_expr(self, ex: dict | None, state: dict, path_cond: dict, inline_depth: int) -> dict:
        if ex is None:
            return s_const('null', None)
        node = ex['node']
        if node == 'ident':
            name = ex['name']
            if name in state['env']:
                return state['env'][name]
            return s_const('enum_or_ident', name)
        if node == 'literal':
            kind = ex['kind']
            val = ex['value']
            if kind == 'NULL_LITERAL':
                return s_const('null', None)
            if kind == 'INT_LITERAL':
                return s_const('int', int(val))
            if kind == 'DOUBLE_LITERAL':
                return s_const('real', float(val))
            if kind == 'BOOLEAN_LITERAL':
                return s_const('bool', val == 'true')
            return s_const('string', val)
        if node == 'member':
            # Enum constant like VisitPriority.NORMAL or Role.ADMIN
            target = ex['target']
            member = ex['member']
            if target.get('node') == 'ident' and target['name'] not in state['env']:
                return s_const('enum', f'{target["name"]}.{member}')
            return s_field(self._eval_expr(target, state, path_cond, inline_depth), member)
        if node == 'ternary':
            c = self._eval_expr(ex['cond'], state, path_cond, inline_depth)
            t = self._eval_expr(ex['then'], state, s_and(path_cond, c), inline_depth)
            f = self._eval_expr(ex['else'], state, s_and(path_cond, s_not(c)), inline_depth)
            return s_if(c, t, f)
        if node == 'binary':
            op = ex['op']
            l = self._eval_expr(ex['left'], state, path_cond, inline_depth)
            if op == 'CONDITIONAL_AND':
                r = self._eval_expr(ex['right'], state, s_and(path_cond, l), inline_depth)
                return s_and(l, r)
            if op == 'CONDITIONAL_OR':
                r = self._eval_expr(ex['right'], state, s_and(path_cond, s_not(l)), inline_depth)
                return s_or(l, r)
            r = self._eval_expr(ex['right'], state, path_cond, inline_depth)
            if op == 'NOT_EQUAL_TO':
                if r == s_const('null', None):
                    if l.get('ir') == 'sym' and l.get('name') == 'existing':
                        return s_const('bool', True)
                    return s_not(s_is_null(l))
                if l == s_const('null', None):
                    if r.get('ir') == 'sym' and r.get('name') == 'existing':
                        return s_const('bool', True)
                    return s_not(s_is_null(r))
                return s_not(s_bin('EQ', l, r))
            if op == 'EQUAL_TO':
                if r == s_const('null', None):
                    if l.get('ir') == 'sym' and l.get('name') == 'existing':
                        return s_const('bool', False)
                    return s_is_null(l)
                if l == s_const('null', None):
                    if r.get('ir') == 'sym' and r.get('name') == 'existing':
                        return s_const('bool', False)
                    return s_is_null(r)
                return s_bin('EQ', l, r)
            op_map = {
                'CONDITIONAL_AND': 'AND',
                'CONDITIONAL_OR': 'OR',
                'LESS_THAN': 'LT',
                'LESS_THAN_EQUAL': 'LE',
                'GREATER_THAN': 'GT',
                'GREATER_THAN_EQUAL': 'GE',
                'PLUS': 'ADD',
                'MINUS': 'SUB',
                'MULTIPLY': 'MUL',
            }
            return s_bin(op_map.get(op, op), l, r)
        if node == 'unary':
            op = ex['op']
            sub = self._eval_expr(ex['expr'], state, path_cond, inline_depth)
            if op == 'LOGICAL_COMPLEMENT':
                return s_not(sub)
            if op == 'UNARY_MINUS' and sub.get('ir') == 'const' and sub.get('kind') in ('int', 'real'):
                return s_const(sub['kind'], -sub['val'])
            return s_un(op, sub)
        if node == 'assign':
            lhs = ex['lhs']
            rhs = self._eval_expr(ex['rhs'], state, path_cond, inline_depth)
            if lhs.get('node') == 'ident':
                vname = lhs['name']
                prev = state['env'].get(vname, s_const('null', None))
                state['env'][vname] = s_if(path_cond, rhs, prev)
            return rhs
        if node == 'switch_expr':
            sw_val = self._eval_expr(ex['expr'], state, path_cond, inline_depth)
            # Java 17 JLS §15.28.2: switch expression on a null reference/enum throws
            # NullPointerException before reaching default:.
            sw_is_primitive = (
                (sw_val.get('ir') == 'const' and sw_val.get('kind') in ('int', 'real', 'bool'))
                or (sw_val.get('ir') == 'sym' and sw_val.get('type') in ('int', 'long', 'short', 'byte', 'char', 'boolean'))
            )
            if not sw_is_primitive:
                npe_cond = s_and(path_cond, {'ir': 'is_null', 'expr': sw_val})
                state['crash_cond'] = s_or(state['crash_cond'], npe_cond)
                sw_path = s_and(path_cond, s_not({'ir': 'is_null', 'expr': sw_val}))
            else:
                sw_path = path_cond
            # Fold cases from bottom up (default first)
            default_val = s_const('null', None)
            pairs = []
            for c in ex['cases']:
                body_e = self._eval_expr(c['body'], state, sw_path, inline_depth)
                labels = c.get('labels', [])
                if not labels:
                    default_val = body_e
                else:
                    c_cond = s_const('bool', False)
                    for lbl in labels:
                        lbl_e = self._eval_expr(lbl, state, sw_path, inline_depth)
                        c_cond = s_or(c_cond, s_bin('EQ', sw_val, lbl_e))
                    pairs.append((c_cond, body_e))
            acc = default_val
            for c_cond, body_e in reversed(pairs):
                acc = s_if(c_cond, body_e, acc)
            return acc
        if node == 'call':
            return self._eval_call(ex, state, path_cond, inline_depth)
        if node == 'new':
            bcls = _base_class_name(ex['class'])
            if bcls in COLLECTION_CLASSES:
                cargs = ex.get('args', [])
                if len(cargs) == 1:
                    return self._eval_expr(cargs[0], state, path_cond, inline_depth)
                return s_set_empty()
            return s_sym(f'new_{ex["class"]}', ex['class'])
        return s_sym('unknown_expr')

    def _eval_call(self, ex: dict, state: dict, path_cond: dict, inline_depth: int) -> dict:
        sel = ex['select']
        args = ex.get('args', [])

        # Case 1: Unqualified local/private helper call: resolvePriority(a, b)
        if sel.get('node') == 'ident':
            mname = sel['name']
            if mname in self.methods and inline_depth < 3:
                return self._inline_helper(mname, args, state, path_cond, inline_depth + 1)

        if sel.get('node') == 'member':
            mname = sel['member']
            target = sel['target']

            # Case 2: this.helper(...)
            if target.get('node') == 'ident' and target['name'] == 'this' and mname in self.methods and inline_depth < 3:
                return self._inline_helper(mname, args, state, path_cond, inline_depth + 1)

            # Case 3: Optional.ofNullable(x).orElse(y) / .orElseGet(obj::getF)
            if mname in ('orElse', 'orElseGet') and target.get('node') == 'call':
                inner_sel = target.get('select', {})
                if inner_sel.get('node') == 'member' and inner_sel.get('member') == 'ofNullable':
                    inner_arg = self._eval_expr(target['args'][0], state, path_cond, inline_depth)
                    if mname == 'orElse':
                        fallback = self._eval_expr(args[0], state, path_cond, inline_depth)
                    else:
                        # orElseGet(existing::getPriority)
                        fn_arg = args[0]
                        if fn_arg.get('node') == 'method_ref':
                            f = getter_to_field(fn_arg['name'])
                            t_eval = self._eval_expr(fn_arg['target'], state, path_cond, inline_depth)
                            fallback = s_field(t_eval, f) if f else s_sym('unknown_ref')
                        else:
                            fallback = self._eval_expr(fn_arg, state, path_cond, inline_depth)
                    return s_if(s_is_null(inner_arg), fallback, inner_arg)

            # Case 3b: Objects.requireNonNull(x [, msg]) & Objects.equals(a, b)
            if mname == 'requireNonNull' and len(args) >= 1:
                a0 = self._eval_expr(args[0], state, path_cond, inline_depth)
                if not (a0.get('ir') == 'sym' and a0.get('name') in ('existing', 'actorRole')):
                    state['reject_cond'] = s_or(state['reject_cond'], s_and(path_cond, s_is_null(a0)))
                return a0
            if mname == 'equals' and target.get('node') == 'ident' and target['name'] == 'Objects' and len(args) == 2:
                a0 = self._eval_expr(args[0], state, path_cond, inline_depth)
                a1 = self._eval_expr(args[1], state, path_cond, inline_depth)
                return s_bin('EQ', a0, a1)

            # Case 4: Enum parser call like VisitPriority.parse(raw) or Enum.valueOf(raw)
            if mname == 'parse' and len(args) == 1:
                raw_e = self._eval_expr(args[0], state, path_cond, inline_depth)
                # Parsing rejects on INVALID, and collapses BLANK -> MISSING (null) while preserving MISSING
                state['reject_cond'] = s_or(state['reject_cond'], s_and(path_cond, s_bin('EQ', raw_e, s_const('enum', 'INVALID'))))
                return s_if(s_bin('EQ', raw_e, s_const('enum', 'BLANK')), s_const('enum', 'MISSING'), raw_e)
            if mname == 'valueOf' and len(args) == 1:
                raw_e = self._eval_expr(args[0], state, path_cond, inline_depth)
                # Enum.valueOf(s) throws NPE on null (crash_cond) and IAE on BLANK or INVALID (reject_cond)
                state['crash_cond'] = s_or(state['crash_cond'], s_and(path_cond, s_is_null(raw_e)))
                iae = s_or(
                    s_bin('EQ', raw_e, s_const('enum', 'BLANK')),
                    s_bin('EQ', raw_e, s_const('enum', 'INVALID')),
                )
                state['reject_cond'] = s_or(state['reject_cond'], s_and(path_cond, iae))
                return raw_e

            # Case 4b: Instance .equals(arg) / .equalsIgnoreCase(arg)
            if mname in ('equals', 'equalsIgnoreCase') and len(args) == 1:
                t_e = self._eval_expr(target, state, path_cond, inline_depth)
                a0 = self._eval_expr(args[0], state, path_cond, inline_depth)
                # Calling .equals() on a non-constant nullable receiver throws NPE when null
                is_known_nonnull = (
                    (t_e.get('ir') == 'const' and t_e.get('kind') in ('enum', 'string', 'int', 'bool'))
                    or (t_e.get('ir') == 'sym' and t_e.get('name') in ('existing', 'actorRole'))
                )
                if not is_known_nonnull:
                    state['crash_cond'] = s_or(state['crash_cond'], s_and(path_cond, s_is_null(t_e)))
                return s_bin('EQ', t_e, a0)

            # Case 5: String.isBlank() / .isEmpty() / .trim() / .toUpperCase() / .toLowerCase() / .length()
            if mname in ('isBlank', 'isEmpty') and len(args) == 0:
                t_e = self._eval_expr(target, state, path_cond, inline_depth)
                # Calling .isBlank()/.isEmpty() on a null reference throws NullPointerException (crash_cond!)
                state['crash_cond'] = s_or(state['crash_cond'], s_and(path_cond, s_is_null(t_e)))
                return s_un('IS_BLANK', t_e)
            if mname in ('trim', 'toUpperCase', 'toLowerCase') and len(args) <= 1:
                t_e = self._eval_expr(target, state, path_cond, inline_depth)
                state['crash_cond'] = s_or(state['crash_cond'], s_and(path_cond, s_is_null(t_e)))
                return t_e
            if mname == 'length' and len(args) == 0:
                t_e = self._eval_expr(target, state, path_cond, inline_depth)
                return s_un('STR_LEN', t_e)

            # Case 5b (Level N2): Spring Repository Effect Summaries
            # - repo.findById(id).orElseThrow(...) -> loads existing entity; rejects iff !entity_exists
            if mname == 'orElseThrow' and target.get('node') == 'call':
                inner_sel = target.get('select', {})
                if inner_sel.get('node') == 'member' and inner_sel.get('member') == 'findById':
                    state['effects']['loaded'] = s_or(state['effects']['loaded'], path_cond)
                    state['reject_cond'] = s_or(
                        state['reject_cond'],
                        s_and(path_cond, s_not(s_sym('entity_exists', 'bool'))),
                    )
                    return {'ir': 'loaded_existing'}
            # - repo.save(entity) -> Java call-by-value: evaluate argument first, then record persisted effect!
            if mname == 'save' and len(args) == 1:
                a0 = args[0]
                arg_val = self._eval_expr(a0, state, path_cond, inline_depth)
                live_after_arg = s_and(path_cond, s_not(s_or(state['reject_cond'], state['crash_cond'])))
                state['effects']['saved'] = s_or(state['effects']['saved'], live_after_arg)
                if a0.get('node') == 'ident' and a0['name'] in state['objects']:
                    state['saved_obj'] = state['objects'][a0['name']]
                return arg_val

            # Case 5c (Level N2): Collection Frame Operations (.add / .remove / .clear / .addAll)
            if mname in ('add', 'remove', 'clear'):
                def _apply_set_op(prev_ir: dict) -> dict:
                    if mname == 'add' and len(args) == 1:
                        el = self._eval_expr(args[0], state, path_cond, inline_depth)
                        return s_if(path_cond, s_set_add(prev_ir, el), prev_ir)
                    if mname == 'remove' and len(args) == 1:
                        el = self._eval_expr(args[0], state, path_cond, inline_depth)
                        return s_if(path_cond, s_set_remove(prev_ir, el), prev_ir)
                    if mname == 'clear' and len(args) == 0:
                        return s_if(path_cond, s_set_empty(), prev_ir)
                    return prev_ir

                # Subcase i: chained `existing.getTags().add(item)`
                if target.get('node') == 'call':
                    tsel = target.get('select', {})
                    if tsel.get('node') == 'member' and len(target.get('args', [])) == 0:
                        gf_t = getter_to_field(tsel['member'])
                        tobj_ast = tsel.get('target', {})
                        if gf_t and tobj_ast.get('node') == 'ident' and tobj_ast['name'] in state['objects']:
                            obj = state['objects'][tobj_ast['name']]
                            prev_s = obj['fields'].get(
                                gf_t,
                                s_field(obj['base'], gf_t) if obj['origin'] == 'existing' else s_set_empty(),
                            )
                            obj['fields'][gf_t] = _apply_set_op(prev_s)
                            return s_const('bool', True)

                # Subcase ii: local variable (`tags.add(item)` — either entity-field alias or standalone copy)
                if target.get('node') == 'ident' and target['name'] in state.get('set_aliases', {}):
                    vname = target['name']
                    alias = state['set_aliases'][vname]
                    if alias is not None:
                        obj_name, gf_t = alias
                        obj = state['objects'][obj_name]
                        prev_s = obj['fields'].get(
                            gf_t,
                            s_field(obj['base'], gf_t) if obj['origin'] == 'existing' else s_set_empty(),
                        )
                        new_s = _apply_set_op(prev_s)
                        obj['fields'][gf_t] = new_s
                        state['env'][vname] = new_s
                    else:
                        prev_s = state['env'].get(vname, s_set_empty())
                        state['env'][vname] = _apply_set_op(prev_s)
                    return s_const('bool', True)

            # Case 6: Entity setter: existing.setPriority(val)
            sf = setter_to_field(mname)
            if sf and len(args) == 1 and target.get('node') == 'ident' and target['name'] in state['objects']:
                obj = state['objects'][target['name']]
                new_val = self._eval_expr(args[0], state, path_cond, inline_depth)
                prev_val = obj['fields'].get(sf, s_field(obj['base'], sf) if obj['origin'] == 'existing' else s_const('null', None))
                obj['fields'][sf] = s_if(path_cond, new_val, prev_val)
                return s_const('null', None)

            # Case 7: Entity getter: existing.getPriority()
            gf = getter_to_field(mname)
            if gf and len(args) == 0:
                if target.get('node') == 'ident' and target['name'] in state['objects']:
                    obj = state['objects'][target['name']]
                    if gf in obj['fields']:
                        return obj['fields'][gf]
                    return s_field(obj['base'], gf) if obj['origin'] == 'existing' else s_const('null', None)
                return s_field(self._eval_expr(target, state, path_cond, inline_depth), gf)

        return s_sym(f'call_{sel}')

    def _inline_helper(self, mname: str, arg_asts: list[dict], caller_state: dict, path_cond: dict, depth: int) -> dict:
        helper = self.methods[mname]
        h_env: dict[str, dict] = {}
        h_objs: dict[str, dict] = {}
        for p, a_ast in zip(helper['params'], arg_asts):
            val = self._eval_expr(a_ast, caller_state, path_cond, depth)
            h_env[p['name']] = val
            if a_ast.get('node') == 'ident' and a_ast['name'] in caller_state['objects']:
                h_objs[p['name']] = caller_state['objects'][a_ast['name']]
        h_state = {
            'env': h_env,
            'objects': h_objs,
            'reject_cond': s_const('bool', False),
            'crash_cond': s_const('bool', False),
            'effects': {'loaded': s_const('bool', False), 'saved': s_const('bool', False)},
            'set_aliases': {},
            'saved_obj': None,
            'returned_cond': s_const('bool', False),
            'return_expr': None,
            'return_obj': None,
        }
        self._exec_stmt(helper['body'], h_state, path_cond=s_const('bool', True), inline_depth=depth)
        caller_state['reject_cond'] = s_or(caller_state['reject_cond'], s_and(path_cond, h_state['reject_cond']))
        caller_state['crash_cond'] = s_or(caller_state['crash_cond'], s_and(path_cond, h_state['crash_cond']))
        caller_state['effects']['loaded'] = s_or(caller_state['effects']['loaded'], s_and(path_cond, h_state['effects']['loaded']))
        caller_state['effects']['saved'] = s_or(caller_state['effects']['saved'], s_and(path_cond, h_state['effects']['saved']))
        if h_state['saved_obj'] is not None:
            caller_state['saved_obj'] = h_state['saved_obj']
        return h_state['return_expr'] if h_state['return_expr'] is not None else s_const('null', None)


if __name__ == '__main__':
    # Quick M2 sanity check across valid_reference, valid_alternative_idiom, Case B, Case C
    cands = Path('/Users/priyankpathak/mcse/output/pdf/stage1_java/candidates')
    roles = {0: ('existing', 'Visit'), 1: ('newDate', 'LocalDate'), 2: ('newDescription', 'String'), 3: ('input_priority', 'VisitPriority')}
    for name in ('valid_reference', 'valid_alternative_idiom', 'case_B_update_reset', 'case_C_row_clobber'):
        f = cands / name / 'src/main/java/org/springframework/samples/petclinic/owner/VisitService.java'
        ast = parse_java_files([f])
        ev = SymbolicJavaEvaluator(ast['files'][0]['types'][0])
        ir = ev.extract_method_ir('updateVisit', param_roles=roles)
        print(f'{name:25s} -> row={ir["row_origin"]:8s} priority={json.dumps(ir["fields"].get("priority"))}')
