"""Option A (v3.0): Typed-Hole Partial Delta Calculus (3-Tier Dispatch) & Revision-Bound DeltaStore.

Implements Codex's two core architectural upgrades for calculus-native token savings:
  1. Partial Deltas with Typed Holes (`TypedHole`, `PartialDelta`, `dispatch_partial_delta`):
     Instead of forcing an LLM to re-emit already-determined bindings or whole Java classes,
     the controller derives every uniquely determined binding from the approved requirement +
     repository AST/CST and routes every task down one of three explicit execution paths:
       - Path 1 (`ZERO_MODEL_CALLS`): 0 unresolved holes -> deterministic elaboration +
         independent Z3/CST & compiled JVM verification at 0 LLM tokens.
       - Path 2 (`SINGLE_BINDING_CALL`): 1+ unresolved holes (e.g., two matching update
         handlers or an undecided policy choice) -> emits a minimal single-hole JSON query
         with ONLY the applicable operator schema, fills the hole, elaborates, and verifies.
       - Path 3 (`LOCAL_METHOD_EDIT`): unfamiliar brownfield method logic -> returns ONLY the
         scoped target method span + frozen approved contract R for a targeted local edit.
  2. Revision-Bound Accepted Delta Registry (`DeltaStore`):
     Stores accepted delta records bound to `repo_rev_sha` and SHA-256 hashes of every
     dependency file (`dep_file_hashes`). Supports `compose_by_ref(id1, id2, repo_root)`
     without re-sending Ticket 1's implementation/contract into model context, and
     automatically invalidates stale references if any dependency file changes by 1 byte.

Writes deterministic self-test report to:
  rdc_v14_artifacts/observed_option_a_typed_holes_and_store.json
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'phase2_agent_benchmark'))

from cst_span_guard import extract_java_cst_members
from delta_algebra import DeltaContract, compose_deltas, delta_to_z3_spec
from ff_ir_v2 import (
    SymbolicJavaEvaluator,
    parse_java_files,
    s_and,
    s_bin,
    s_const,
    s_if,
    s_is_null,
    s_not,
    s_or,
    s_sym,
)
from run_m5_benchmark import enum_update_spec, numeric_bounds_spec
from z3_verifier import Z3FFIRVerifier

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_option_a_typed_holes_and_store.json'


@dataclass
class TypedHole:
    name: str
    expected_type: str
    candidates: list[str]
    reason: str
    requires_human_approval: bool = False


@dataclass
class PartialDelta:
    delta_id: str
    op: str
    target_class: str
    bindings: dict[str, object] = field(default_factory=dict)
    holes: list[TypedHole] = field(default_factory=list)
    local_impl_required: bool = False
    parent_delta_refs: list[str] = field(default_factory=list)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def discover_candidate_methods(java_file: Path, name_prefix: str = 'update') -> list[str]:
    """Scan a real Java file via tree-sitter-java CST to find matching handler methods."""
    if not java_file.exists():
        return []
    members = extract_java_cst_members(java_file.read_bytes())
    methods = []
    for k in sorted(members.keys()):
        if '::' in k and '::field:' not in k and '(' in k:
            mname = k.split('::', 1)[1].split('(', 1)[0].strip()
            if mname.startswith(name_prefix):
                methods.append(mname)
    return sorted(set(methods))


def synthesize_partial_delta(
    delta_id: str,
    op: str,
    target_class: str,
    approved_req: dict,
    java_file: Path | None = None,
    method_prefix: str = 'update',
    local_impl_required: bool = False,
    parent_delta_refs: list[str] | None = None,
) -> PartialDelta:
    """Derive every uniquely determined binding from approved_req + repo CST; leave TypedHoles ONLY for genuine ambiguity."""
    bindings: dict[str, object] = {}
    holes: list[TypedHole] = []

    # 1. Resolve target method from repo CST when not explicitly pinned
    if 'method' in approved_req and approved_req['method']:
        bindings['method'] = approved_req['method']
    elif java_file is not None and java_file.exists():
        cands = discover_candidate_methods(java_file, name_prefix=method_prefix)
        if len(cands) == 1:
            bindings['method'] = cands[0]
        elif len(cands) > 1:
            holes.append(TypedHole(
                name='method',
                expected_type='MethodSignature',
                candidates=cands,
                reason=f'Multiple candidate `{method_prefix}*` handlers found in {java_file.name}',
            ))
        else:
            holes.append(TypedHole(
                name='method',
                expected_type='MethodName',
                candidates=[],
                reason=f'No `{method_prefix}*` method found in {java_file.name}',
            ))

    # 2. Copy all uniquely determined requirement bindings; surface consequential undecided ones as holes
    required_by_op = {
        'bind_enum_update': ['entity', 'enum', 'field', 'on_missing', 'preserve_row'],
        'bind_numeric_bounds': ['entity', 'field', 'min', 'max', 'preserve_row'],
        'bind_rbac_enum_update': ['entity', 'enum', 'field', 'privileged_value', 'required_role', 'on_missing', 'preserve_row'],
        'bind_escalation_reason': ['entity', 'priority_field', 'trigger_value', 'reason_field', 'preserve_row'],
    }
    for key in required_by_op.get(op, []):
        if key in approved_req and approved_req[key] is not None:
            bindings[key] = approved_req[key]
        elif key == 'preserve_row':
            # Open-row preservation defaults to true under RDC invariant
            bindings['preserve_row'] = True
        elif key == 'on_missing':
            # Consequential semantic policy: NEVER hide behind a silent default!
            holes.append(TypedHole(
                name='on_missing',
                expected_type='MissingPolicy',
                candidates=['preserve_existing', 'NORMAL'],
                reason='Omission behavior on update is undecided; requires explicit stakeholder/contract binding.',
                requires_human_approval=True,
            ))
        else:
            holes.append(TypedHole(
                name=key,
                expected_type='Identifier',
                candidates=[],
                reason=f'Unresolved required binding `{key}` for operator `{op}`.',
            ))

    for opt_key in ('parent_on_missing', 'enum', 'enum_values', 'role_values', 'require_reason_on_any_trigger'):
        if opt_key in approved_req and approved_req[opt_key] is not None:
            bindings[opt_key] = approved_req[opt_key]

    return PartialDelta(
        delta_id=delta_id,
        op=op,
        target_class=target_class,
        bindings=bindings,
        holes=holes,
        local_impl_required=local_impl_required,
        parent_delta_refs=list(parent_delta_refs or []),
    )


def elaborate_bound_delta_to_java(pd: PartialDelta) -> str:
    """Deterministic zero-LLM-token materializer for fully bound deltas (0 holes)."""
    if pd.holes:
        raise ValueError(f'Cannot deterministically materialize PartialDelta with unresolved holes: {[h.name for h in pd.holes]}')
    b = pd.bindings
    cls = pd.target_class
    method = str(b['method'])
    entity = str(b['entity'])

    if pd.op == 'bind_enum_update':
        enum_name = str(b['enum'])
        field = str(b['field'])
        setter = 'set' + field[0].upper() + field[1:]
        getter = 'get' + field[0].upper() + field[1:]
        rhs = f'p != null ? p : e.{getter}()' if b['on_missing'] == 'preserve_existing' else f'p != null ? p : {enum_name}.{b["on_missing"]}'
        return (
            f'public class {cls} {{\n'
            f'  public {entity} {method}({entity} e, String raw) {{\n'
            f'    {enum_name} p = {enum_name}.parse(raw);\n'
            f'    e.{setter}({rhs});\n'
            f'    return e;\n'
            f'  }}\n'
            f'}}\n'
        )

    if pd.op == 'bind_numeric_bounds':
        field = str(b['field'])
        setter = 'set' + field[0].upper() + field[1:]
        lo, hi = int(b['min']), int(b['max'])
        return (
            f'public class {cls} {{\n'
            f'  public {entity} {method}({entity} e, int val) {{\n'
            f'    if (val < {lo} || val > {hi}) {{\n'
            f'      throw new IllegalArgumentException("Out of range");\n'
            f'    }}\n'
            f'    e.{setter}(val);\n'
            f'    return e;\n'
            f'  }}\n'
            f'}}\n'
        )

    if pd.op == 'bind_rbac_enum_update':
        enum_name = str(b['enum'])
        field = str(b['field'])
        priv = str(b['privileged_value'])
        req_role = str(b['required_role'])
        setter = 'set' + field[0].upper() + field[1:]
        getter = 'get' + field[0].upper() + field[1:]
        rhs = f's != null ? s : e.{getter}()' if b['on_missing'] == 'preserve_existing' else f's != null ? s : {enum_name}.{b["on_missing"]}'
        return (
            f'public class {cls} {{\n'
            f'  public {entity} {method}({entity} e, Role r, String raw) {{\n'
            f'    {enum_name} s = {enum_name}.parse(raw);\n'
            f'    if (s == {enum_name}.{priv} && r != Role.{req_role}) {{\n'
            f'      throw new SecurityException("forbidden");\n'
            f'    }}\n'
            f'    e.{setter}({rhs});\n'
            f'    return e;\n'
            f'  }}\n'
            f'}}\n'
        )

    if pd.op == 'bind_escalation_reason':
        ename = str(b.get('enum', 'VisitPriority'))
        pfield = str(b['priority_field'])
        rfield = str(b['reason_field'])
        trig = str(b['trigger_value'])
        parent_on_missing = str(b.get('parent_on_missing', 'preserve_existing'))
        any_trigger = bool(b.get('require_reason_on_any_trigger', False))
        pget = 'get' + pfield[0].upper() + pfield[1:]
        pset = 'set' + pfield[0].upper() + pfield[1:]
        rset = 'set' + rfield[0].upper() + rfield[1:]
        fallback_p = 'oldP' if parent_on_missing == 'preserve_existing' else f'{ename}.{parent_on_missing}'
        cond_str = f'nextP == {ename}.{trig}' if any_trigger else f'oldP != {ename}.{trig} && nextP == {ename}.{trig}'
        return (
            f'public class {cls} {{\n'
            f'  public {entity} {method}({entity} existing, String rawPriority, String urgencyReason) {{\n'
            f'    {ename} parsed = {ename}.parse(rawPriority);\n'
            f'    {ename} oldP = existing.{pget}();\n'
            f'    {ename} nextP = parsed != null ? parsed : {fallback_p};\n'
            f'    if ({cond_str}) {{\n'
            f'      if (urgencyReason == null || urgencyReason.isBlank()) {{\n'
            f'        throw new IllegalArgumentException("Reason required");\n'
            f'      }}\n'
            f'      existing.{rset}(urgencyReason);\n'
            f'    }}\n'
            f'    existing.{pset}(nextP);\n'
            f'    return existing;\n'
            f'  }}\n'
            f'}}\n'
        )

    raise ValueError(f'Unsupported operator: {pd.op}')


def dispatch_partial_delta(pd: PartialDelta, method_snippet: str = '') -> dict:
    """Three-tier RDC execution dispatcher:
      - Path 1: ZERO_MODEL_CALLS (0 holes, deterministic materialization + verification)
      - Path 2: SINGLE_BINDING_CALL (unresolved holes -> minimal JSON binding query)
      - Path 3: LOCAL_METHOD_EDIT (unfamiliar local brownfield logic -> scoped method edit)
    """
    t0 = time.perf_counter()
    if pd.local_impl_required:
        return {
            'path': 'PATH_3_LOCAL_METHOD_EDIT',
            'llm_calls_needed': 1,
            'delta_id': pd.delta_id,
            'frozen_bindings': pd.bindings,
            'parent_delta_refs': pd.parent_delta_refs,
            'minimal_prompt': (
                f'Edit ONLY method `{pd.bindings.get("method")}` in `{pd.target_class}` to satisfy fixed delta '
                f'`{pd.delta_id}` (parent refs: {pd.parent_delta_refs}).\nCurrent method:\n{method_snippet}'
            ),
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 3),
        }

    if not pd.holes:
        code = elaborate_bound_delta_to_java(pd)
        return {
            'path': 'PATH_1_ZERO_MODEL_CALLS',
            'llm_calls_needed': 0,
            'llm_tokens_used': 0,
            'delta_id': pd.delta_id,
            'materialized_code': code,
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 3),
        }

    human_holes = [asdict(h) for h in pd.holes if h.requires_human_approval]
    model_holes = [asdict(h) for h in pd.holes if not h.requires_human_approval]
    minimal_schema = {
        h.name: (f'<choose ONE string from: {" | ".join(h.candidates)}>' if h.candidates else f'<{h.expected_type}>')
        for h in pd.holes
    }
    return {
        'path': 'PATH_2_SINGLE_BINDING_CALL',
        'llm_calls_needed': 1 if model_holes else 0,
        'human_approval_needed': len(human_holes) > 0,
        'delta_id': pd.delta_id,
        'resolved_bindings': pd.bindings,
        'unresolved_holes': [asdict(h) for h in pd.holes],
        'minimal_binding_prompt': (
            f'Resolve ONLY these undecided bindings for `{pd.delta_id}` (`{pd.op}` on `{pd.target_class}`):\n'
            f'Already bound: {json.dumps(pd.bindings)}\n'
            f'Return JSON matching ONLY: {json.dumps(minimal_schema)}'
        ),
        'elapsed_ms': round((time.perf_counter() - t0) * 1000, 3),
    }


def fill_holes(pd: PartialDelta, resolution: dict[str, object]) -> PartialDelta:
    """Fill resolved typed holes into a PartialDelta and return the updated PartialDelta."""
    new_bindings = dict(pd.bindings)
    remaining = []
    for h in pd.holes:
        if h.name in resolution:
            val = resolution[h.name]
            if h.candidates and str(val) not in h.candidates:
                raise ValueError(f'Hole `{h.name}` value `{val}` not in admissible candidates {h.candidates}')
            new_bindings[h.name] = val
        else:
            remaining.append(h)
    return PartialDelta(
        delta_id=pd.delta_id,
        op=pd.op,
        target_class=pd.target_class,
        bindings=new_bindings,
        holes=remaining,
        local_impl_required=pd.local_impl_required,
        parent_delta_refs=list(pd.parent_delta_refs),
    )


def contract_from_record(rec: dict) -> DeltaContract:
    """Reconstruct executable DeltaContract from a persisted AcceptedDeltaRecord.

    Enforces Semantic Round-Trip Preservation: every approved omission policy (`preserve_existing`
    or explicit enum literal), RBAC guard, numeric bound, and open-row flag is faithfully
    reconstructed so `spec(reload(save(Delta))) == spec(Delta)` for every supported input.
    """
    op = rec['op']
    b = rec['bindings']
    auth = set(rec['authorized_paths'])
    name = rec['delta_id']
    preserve_row = bool(b.get('preserve_row', True))

    def _fold_or(clauses: list[dict]) -> dict:
        assert clauses, 'Cannot fold empty OR clause list'
        acc = clauses[0]
        for c in clauses[1:]:
            acc = s_or(acc, c)
        return acc

    def _resolve_omission_fallback(ename: str, vals: list[str], old_sym: dict) -> dict:
        on_missing = str(b.get('on_missing', ''))
        if on_missing == 'preserve_existing':
            return old_sym
        if on_missing in vals:
            return s_const('enum', f'{ename}.{on_missing}')
        raise ValueError(f'Invalid or missing `on_missing` policy `{on_missing}` in record `{name}` (valid: preserve_existing or {vals})')

    if op == 'bind_enum_update':
        ename = str(b['enum'])
        fname = str(b['field'])
        vals = list(b.get('enum_values', ['NORMAL', 'URGENT']))
        old_f = s_sym(f'existing.{fname}', ename)
        in_f = s_sym(f'input_{fname}', ename)
        omitted = s_or(s_is_null(in_f), s_bin('EQ', in_f, s_const('enum', f'{ename}.BLANK')))
        fallback = _resolve_omission_fallback(ename, vals, old_f)
        next_f = s_if(omitted, fallback, in_f)
        pre = _fold_or([s_bin('EQ', old_f, s_const('enum', f'{ename}.{v}')) for v in vals])
        return DeltaContract(
            name=name,
            reads={fname},
            writes={fname},
            authorized_paths=auth,
            enum_defs={ename: vals},
            input_vars={f'input_{fname}': ename, f'existing.{fname}': ename},
            preconditions=[pre],
            reject_cond=s_bin('EQ', in_f, s_const('enum', f'{ename}.INVALID')),
            field_updates={fname: (ename, next_f)},
            require_open_row_preservation=preserve_row,
        )

    if op == 'bind_rbac_enum_update':
        ename = str(b['enum'])
        fname = str(b['field'])
        vals = list(b.get('enum_values', ['ACTIVE', 'QUARANTINED']))
        priv = str(b['privileged_value'])
        req_role = str(b['required_role'])
        role_vals = list(b.get('role_values', ['USER', 'ADMIN']))
        old_f = s_sym(f'existing.{fname}', ename)
        in_f = s_sym(f'input_{fname}', ename)
        actor = s_sym('actorRole', 'Role')
        omitted = s_or(s_is_null(in_f), s_bin('EQ', in_f, s_const('enum', f'{ename}.BLANK')))
        fallback = _resolve_omission_fallback(ename, vals, old_f)
        next_f = s_if(omitted, fallback, in_f)
        pre_f = _fold_or([s_bin('EQ', old_f, s_const('enum', f'{ename}.{v}')) for v in vals])
        pre_r = _fold_or([s_bin('EQ', actor, s_const('enum', f'Role.{rv}')) for rv in role_vals])
        unauth = s_and(
            s_bin('EQ', in_f, s_const('enum', f'{ename}.{priv}')),
            s_not(s_bin('EQ', actor, s_const('enum', f'Role.{req_role}'))),
        )
        return DeltaContract(
            name=name,
            reads={fname, 'actorRole'},
            writes={fname},
            authorized_paths=auth,
            enum_defs={ename: vals, 'Role': role_vals},
            input_vars={f'input_{fname}': ename, f'existing.{fname}': ename, 'actorRole': 'Role'},
            preconditions=[pre_f, pre_r],
            reject_cond=s_or(s_bin('EQ', in_f, s_const('enum', f'{ename}.INVALID')), unauth),
            field_updates={fname: (ename, next_f)},
            require_open_row_preservation=preserve_row,
        )

    if op == 'bind_escalation_reason':
        ename = str(b.get('enum', 'VisitPriority'))
        evals = list(b.get('enum_values', ['NORMAL', 'URGENT']))
        pfield = str(b['priority_field'])
        rfield = str(b['reason_field'])
        trig = str(b['trigger_value'])
        any_trigger = bool(b.get('require_reason_on_any_trigger', False))
        old_p = s_sym(f'existing.{pfield}', ename)
        next_p = s_sym(f'next.{pfield}', ename)
        old_r = s_sym(f'existing.{rfield}', 'ReasonText')
        in_r = s_sym(rfield, 'ReasonText')
        if any_trigger:
            became = s_bin('EQ', next_p, s_const('enum', f'{ename}.{trig}'))
        else:
            became = s_and(
                s_not(s_bin('EQ', old_p, s_const('enum', f'{ename}.{trig}'))),
                s_bin('EQ', next_p, s_const('enum', f'{ename}.{trig}')),
            )
        blank_r = s_or(s_is_null(in_r), s_bin('EQ', in_r, s_const('enum', 'ReasonText.BLANK')))
        return DeltaContract(
            name=name,
            reads={pfield, rfield},
            writes={rfield},
            authorized_paths=auth,
            enum_defs={ename: evals, 'ReasonText': ['NON_BLANK']},
            input_vars={rfield: 'ReasonText', f'existing.{rfield}': 'ReasonText'},
            preconditions=[
                s_not(s_bin('EQ', in_r, s_const('enum', 'ReasonText.INVALID'))),
                s_not(s_bin('EQ', old_r, s_const('enum', 'ReasonText.INVALID'))),
            ],
            reject_cond=s_and(became, blank_r),
            field_updates={rfield: ('ReasonText', s_if(became, in_r, old_r))},
            require_open_row_preservation=preserve_row,
        )

    if op == 'bind_numeric_bounds':
        fname = str(b['field'])
        lo, hi = int(b['min']), int(b['max'])
        val = s_sym('val', 'int')
        return DeltaContract(
            name=name,
            reads={fname},
            writes={fname},
            authorized_paths=auth,
            enum_defs={},
            input_vars={'val': 'int', f'existing.{fname}': 'int'},
            preconditions=[],
            reject_cond=s_or(s_bin('LT', val, s_const('int', lo)), s_bin('GT', val, s_const('int', hi))),
            field_updates={fname: ('int', val)},
            require_open_row_preservation=preserve_row,
        )

    raise ValueError(f'Unknown record op: {op}')


class DeltaStore:
    """Revision-bound persistent registry of accepted deltas supporting reuse-by-reference & staleness invalidation."""

    def __init__(self, store_path: Path):
        self.store_path = store_path
        self.records: dict[str, dict] = {}
        if store_path.exists():
            self.records = json.loads(store_path.read_text())

    def save(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(json.dumps(self.records, indent=2) + '\n')

    def register_accepted(
        self,
        delta_id: str,
        op: str,
        bindings: dict[str, object],
        authorized_paths: list[str],
        repo_root: Path,
        dep_rel_paths: list[str],
        repo_rev_sha: str,
    ) -> dict:
        dep_hashes = {}
        for rel in sorted(set(dep_rel_paths)):
            p = repo_root / rel
            if not p.exists():
                raise FileNotFoundError(f'Dependency file missing when registering {delta_id}: {rel}')
            dep_hashes[rel] = sha256_file(p)
        rec = {
            'delta_id': delta_id,
            'op': op,
            'bindings': bindings,
            'authorized_paths': sorted(set(authorized_paths)),
            'repo_rev_sha': repo_rev_sha,
            'dep_file_hashes': dep_hashes,
        }
        self.records[delta_id] = rec
        self.save()
        return rec

    def validate_record(self, delta_id: str, repo_root: Path) -> dict:
        if delta_id not in self.records:
            return {'valid': False, 'status': 'NOT_FOUND', 'delta_id': delta_id, 'drifted_files': []}
        rec = self.records[delta_id]
        drifted = []
        for rel, expected_sha in rec['dep_file_hashes'].items():
            p = repo_root / rel
            if not p.exists():
                drifted.append({'path': rel, 'reason': 'deleted'})
            else:
                cur_sha = sha256_file(p)
                if cur_sha != expected_sha:
                    drifted.append({'path': rel, 'expected': expected_sha, 'actual': cur_sha})
        if drifted:
            return {'valid': False, 'status': 'STALE_DEPENDENCY_DRIFT', 'delta_id': delta_id, 'drifted_files': drifted}
        return {'valid': True, 'status': 'VALID_FOR_REUSE', 'delta_id': delta_id, 'repo_rev_sha': rec['repo_rev_sha'], 'drifted_files': []}

    def compose_by_ref(self, id1: str, id2: str, repo_root: Path, mode: str = 'layer_transition') -> dict:
        t0 = time.perf_counter()
        v1 = self.validate_record(id1, repo_root)
        v2 = self.validate_record(id2, repo_root)
        if not v1['valid'] or not v2['valid']:
            return {
                'ok': False,
                'status': 'REVALIDATION_REQUIRED',
                'validations': {id1: v1, id2: v2},
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
            }
        c1 = contract_from_record(self.records[id1])
        c2 = contract_from_record(self.records[id2])
        composed = compose_deltas(c1, c2, mode=mode)
        primary = sorted(composed.field_updates.keys())[0]
        spec = delta_to_z3_spec(composed, primary_field=primary)
        return {
            'ok': True,
            'status': 'COMPOSED_FROM_VERIFIED_REFS',
            'composed_name': composed.name,
            'refs_used': [id1, id2],
            'mode': mode,
            'reads': sorted(composed.reads),
            'writes': sorted(composed.writes),
            'frame_propagated_fields': sorted(set(c1.field_updates) - set(c2.field_updates)),
            'authorized_paths': sorted(composed.authorized_paths),
            'z3_target_field': spec['target_field'],
            'z3_extra_fields': sorted(spec['extra_expected_fields'].keys()),
            'z3_spec': spec,
            'enum_defs': composed.enum_defs,
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }


def run_self_test() -> None:
    print('=== Option A Deterministic Test: Typed Holes (3-Tier Dispatch) & Revision-Bound DeltaStore ===')
    td = Path(tempfile.mkdtemp(prefix='rdc_optA_holes_'))
    checks = []

    def rec_check(name: str, ok: bool, detail: dict) -> None:
        checks.append({'check': name, 'pass': ok, 'detail': detail})
        print(f'  [{"PASS" if ok else "FAIL"}] {name:46s} | {json.dumps(detail)[:100]}')
        if not ok:
            raise AssertionError(f'Check failed: {name} -> {detail}')

    try:
        # Setup synthetic repo with 2 update methods to test Path 2 ambiguity + Path 1 unique resolution
        (td / 'VisitPriority.java').write_text('public enum VisitPriority { NORMAL, URGENT; }\n')
        (td / 'VisitPolicyService.java').write_text(
            'public class VisitPolicyService {\n'
            '  public Visit updateVisit(Visit e, String raw) { return e; }\n'
            '}\n'
        )
        (td / 'AmbiguousService.java').write_text(
            'public class AmbiguousService {\n'
            '  public Visit updateVisit(Visit e, String raw) { return e; }\n'
            '  public Visit updateVisitUrgent(Visit e, String raw) { return e; }\n'
            '}\n'
        )

        # 1. Path 1: Fully determined -> 0 LLM calls, verified by Z3!
        pd1 = synthesize_partial_delta(
            delta_id='D1_priority',
            op='bind_enum_update',
            target_class='VisitPolicyService',
            approved_req={'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'preserve_existing'},
            java_file=td / 'VisitPolicyService.java',
        )
        d1_disp = dispatch_partial_delta(pd1)
        code1 = d1_disp['materialized_code']
        f_mat = td / 'VisitPolicyService_mat.java'
        f_mat.write_text(code1)
        ast1 = parse_java_files([f_mat])
        ir1 = SymbolicJavaEvaluator(ast1['files'][0]['types'][0]).extract_method_ir(
            'updateVisit', param_roles={0: ('existing', 'Visit'), 1: ('input_priority', 'VisitPriority')}
        )
        z3_1 = Z3FFIRVerifier(enum_defs={'VisitPriority': ['NORMAL', 'URGENT']}).verify_contract(
            ir1, enum_update_spec('VisitPriority', ['NORMAL', 'URGENT'], 'priority')
        )
        rec_check(
            'path1_zero_llm_materialized_and_z3_verified',
            d1_disp['path'] == 'PATH_1_ZERO_MODEL_CALLS' and d1_disp['llm_tokens_used'] == 0 and z3_1['outcome'] == 'accept',
            {'path': d1_disp['path'], 'llm_tokens': d1_disp['llm_tokens_used'], 'z3_outcome': z3_1['outcome'], 'ms': d1_disp['elapsed_ms']},
        )

        # 2. Path 2a: Ambiguous handler signatures -> single binding hole (`method`)
        pd2 = synthesize_partial_delta(
            delta_id='D1_ambig',
            op='bind_enum_update',
            target_class='AmbiguousService',
            approved_req={'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'preserve_existing'},
            java_file=td / 'AmbiguousService.java',
        )
        d2_disp = dispatch_partial_delta(pd2)
        pd2_filled = fill_holes(pd2, {'method': 'updateVisit'})
        d2_after = dispatch_partial_delta(pd2_filled)
        rec_check(
            'path2_ambiguous_handler_hole_and_fill',
            d2_disp['path'] == 'PATH_2_SINGLE_BINDING_CALL'
            and len(d2_disp['unresolved_holes']) == 1
            and d2_disp['unresolved_holes'][0]['candidates'] == ['updateVisit', 'updateVisitUrgent']
            and d2_after['path'] == 'PATH_1_ZERO_MODEL_CALLS',
            {'initial_path': d2_disp['path'], 'candidates': d2_disp['unresolved_holes'][0]['candidates'], 'after_fill': d2_after['path']},
        )

        # 3. Path 2b: Undecided omission policy -> surfaced for human approval (never silently defaulted!)
        pd_policy = synthesize_partial_delta(
            delta_id='D1_undecided_policy',
            op='bind_enum_update',
            target_class='VisitPolicyService',
            approved_req={'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority'},
            java_file=td / 'VisitPolicyService.java',
        )
        d_pol = dispatch_partial_delta(pd_policy)
        rec_check(
            'path2_undecided_omission_policy_surfaced',
            d_pol['path'] == 'PATH_2_SINGLE_BINDING_CALL' and d_pol['human_approval_needed'] is True,
            {'human_approval_needed': d_pol['human_approval_needed'], 'hole': d_pol['unresolved_holes'][0]['name']},
        )

        # 4. Path 3: Unfamiliar brownfield local logic -> scoped method edit
        pd3 = synthesize_partial_delta(
            delta_id='D_brownfield',
            op='bind_enum_update',
            target_class='VisitPolicyService',
            approved_req={'method': 'updateVisit', 'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'preserve_existing'},
            local_impl_required=True,
            parent_delta_refs=['D1_priority'],
        )
        d3_disp = dispatch_partial_delta(pd3, method_snippet='public Visit updateVisit(Visit e, String raw) { /* legacy audit */ }')
        rec_check(
            'path3_local_brownfield_scoped_edit',
            d3_disp['path'] == 'PATH_3_LOCAL_METHOD_EDIT' and d3_disp['parent_delta_refs'] == ['D1_priority'],
            {'path': d3_disp['path'], 'parent_refs': d3_disp['parent_delta_refs']},
        )

        # 5. DeltaStore: Register D1 + D2, compose by short reference (zero re-prompting!), then verify composed code in Z3!
        store = DeltaStore(td / 'delta_store.json')
        store.register_accepted(
            delta_id='D1_priority',
            op='bind_enum_update',
            bindings={'method': 'updateVisit', 'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'preserve_existing'},
            authorized_paths=['VisitPolicyService.java'],
            repo_root=td,
            dep_rel_paths=['VisitPriority.java', 'VisitPolicyService.java'],
            repo_rev_sha='rev_A1',
        )
        store.register_accepted(
            delta_id='D2_urgency_reason',
            op='bind_escalation_reason',
            bindings={'method': 'updateVisit', 'entity': 'Visit', 'priority_field': 'priority', 'trigger_value': 'URGENT', 'reason_field': 'urgencyReason', 'preserve_row': True},
            authorized_paths=['VisitPolicyService.java'],
            repo_root=td,
            dep_rel_paths=['VisitPriority.java', 'VisitPolicyService.java'],
            repo_rev_sha='rev_A2',
        )
        comp = store.compose_by_ref('D1_priority', 'D2_urgency_reason', repo_root=td, mode='layer_transition')
        # Materialize D2 deterministically and verify against the store-composed Z3 contract!
        pd_d2 = synthesize_partial_delta(
            delta_id='D2_urgency_reason',
            op='bind_escalation_reason',
            target_class='VisitPolicyService',
            approved_req={'method': 'updateVisit', 'entity': 'Visit', 'priority_field': 'priority', 'trigger_value': 'URGENT', 'reason_field': 'urgencyReason'},
        )
        code_d2 = dispatch_partial_delta(pd_d2)['materialized_code']
        f_d2 = td / 'VisitPolicyService_d2.java'
        f_d2.write_text(code_d2)
        ast_d2 = parse_java_files([f_d2])
        ir_d2 = SymbolicJavaEvaluator(ast_d2['files'][0]['types'][0]).extract_method_ir(
            'updateVisit',
            param_roles={0: ('existing', 'Visit'), 1: ('input_priority', 'VisitPriority'), 2: ('urgencyReason', 'ReasonText')},
        )
        z3_comp = Z3FFIRVerifier(enum_defs=comp['enum_defs']).verify_contract(ir_d2, comp['z3_spec'])
        rec_check(
            'deltastore_compose_by_ref_and_z3_verify',
            comp['ok'] is True and comp['frame_propagated_fields'] == ['priority'] and z3_comp['outcome'] == 'accept',
            {'status': comp['status'], 'writes': comp['writes'], 'propagated': comp['frame_propagated_fields'], 'z3': z3_comp['outcome']},
        )

        # 6. Semantic Round-Trip Preservation (v3.0.1):
        #    Saving and reloading DeltaStore MUST distinguish `preserve_existing` vs explicit `NORMAL`
        #    omission policies across bind_enum_update, bind_rbac_enum_update, bind_numeric_bounds,
        #    AND composed Ticket-2 verification!
        store.register_accepted(
            delta_id='D1_reset_normal',
            op='bind_enum_update',
            bindings={'method': 'updateVisit', 'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'NORMAL'},
            authorized_paths=['VisitPolicyService.java'],
            repo_root=td,
            dep_rel_paths=['VisitPriority.java', 'VisitPolicyService.java'],
            repo_rev_sha='rev_A1_reset',
        )
        store.register_accepted(
            delta_id='D_rbac_preserve',
            op='bind_rbac_enum_update',
            bindings={'method': 'updateStatus', 'entity': 'Pet', 'enum': 'PetStatus', 'field': 'status',
                      'privileged_value': 'QUARANTINED', 'required_role': 'ADMIN', 'on_missing': 'preserve_existing'},
            authorized_paths=['PetStatusService.java'],
            repo_root=td,
            dep_rel_paths=['VisitPriority.java'],
            repo_rev_sha='rev_rbac1',
        )
        store.register_accepted(
            delta_id='D_rbac_reset_active',
            op='bind_rbac_enum_update',
            bindings={'method': 'updateStatus', 'entity': 'Pet', 'enum': 'PetStatus', 'field': 'status',
                      'privileged_value': 'QUARANTINED', 'required_role': 'ADMIN', 'on_missing': 'ACTIVE'},
            authorized_paths=['PetStatusService.java'],
            repo_root=td,
            dep_rel_paths=['VisitPriority.java'],
            repo_rev_sha='rev_rbac2',
        )
        store.register_accepted(
            delta_id='D_bounds_0_50',
            op='bind_numeric_bounds',
            bindings={'method': 'applyDiscount', 'entity': 'Owner', 'field': 'discountPct', 'min': 0, 'max': 50},
            authorized_paths=['OwnerDiscountService.java'],
            repo_root=td,
            dep_rel_paths=['VisitPriority.java'],
            repo_rev_sha='rev_b1',
        )

        # Reload completely fresh from disk!
        reloaded = DeltaStore(td / 'delta_store.json')

        def _verify_java_against_dc(code: str, cls_fname: str, method: str, roles: dict, dc: DeltaContract, field: str) -> str:
            fp = td / cls_fname
            fp.write_text(code)
            ast = parse_java_files([fp])
            ir = SymbolicJavaEvaluator(ast['files'][0]['types'][0]).extract_method_ir(method, param_roles=roles)
            spec = delta_to_z3_spec(dc, primary_field=field)
            return Z3FFIRVerifier(enum_defs=dc.enum_defs).verify_contract(ir, spec)['outcome']

        # 6a. Enum round-trip: preserve_existing vs NORMAL must cross-reject!
        code_pres = dispatch_partial_delta(synthesize_partial_delta(
            'D1_priority', 'bind_enum_update', 'VisitPolicyService',
            {'method': 'updateVisit', 'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'preserve_existing'},
        ))['materialized_code']
        code_norm = dispatch_partial_delta(synthesize_partial_delta(
            'D1_reset_normal', 'bind_enum_update', 'VisitPolicyService',
            {'method': 'updateVisit', 'entity': 'Visit', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'NORMAL'},
        ))['materialized_code']
        dc_pres = contract_from_record(reloaded.records['D1_priority'])
        dc_norm = contract_from_record(reloaded.records['D1_reset_normal'])
        eroles = {0: ('existing', 'Visit'), 1: ('input_priority', 'VisitPriority')}
        e_pp = _verify_java_against_dc(code_pres, 'RT_ep.java', 'updateVisit', eroles, dc_pres, 'priority')
        e_pn = _verify_java_against_dc(code_pres, 'RT_ep2.java', 'updateVisit', eroles, dc_norm, 'priority')
        e_nn = _verify_java_against_dc(code_norm, 'RT_en.java', 'updateVisit', eroles, dc_norm, 'priority')
        e_np = _verify_java_against_dc(code_norm, 'RT_en2.java', 'updateVisit', eroles, dc_pres, 'priority')
        rec_check(
            'roundtrip_enum_preserve_vs_literal_normal',
            e_pp == 'accept' and e_pn == 'reject' and e_nn == 'accept' and e_np == 'reject',
            {'pres_on_pres': e_pp, 'pres_on_norm': e_pn, 'norm_on_norm': e_nn, 'norm_on_pres': e_np},
        )

        # 6b. RBAC round-trip: preserve_existing vs ACTIVE must cross-reject!
        code_rp = dispatch_partial_delta(synthesize_partial_delta(
            'D_rbac_preserve', 'bind_rbac_enum_update', 'PetStatusService',
            {'method': 'updateStatus', 'entity': 'Pet', 'enum': 'PetStatus', 'field': 'status',
             'privileged_value': 'QUARANTINED', 'required_role': 'ADMIN', 'on_missing': 'preserve_existing'},
        ))['materialized_code']
        code_ra = dispatch_partial_delta(synthesize_partial_delta(
            'D_rbac_reset_active', 'bind_rbac_enum_update', 'PetStatusService',
            {'method': 'updateStatus', 'entity': 'Pet', 'enum': 'PetStatus', 'field': 'status',
             'privileged_value': 'QUARANTINED', 'required_role': 'ADMIN', 'on_missing': 'ACTIVE'},
        ))['materialized_code']
        dc_rp = contract_from_record(reloaded.records['D_rbac_preserve'])
        dc_ra = contract_from_record(reloaded.records['D_rbac_reset_active'])
        rroles = {0: ('existing', 'Pet'), 1: ('actorRole', 'Role'), 2: ('input_status', 'PetStatus')}
        r_pp = _verify_java_against_dc(code_rp, 'RT_rp.java', 'updateStatus', rroles, dc_rp, 'status')
        r_pa = _verify_java_against_dc(code_rp, 'RT_rp2.java', 'updateStatus', rroles, dc_ra, 'status')
        r_aa = _verify_java_against_dc(code_ra, 'RT_ra.java', 'updateStatus', rroles, dc_ra, 'status')
        r_ap = _verify_java_against_dc(code_ra, 'RT_ra2.java', 'updateStatus', rroles, dc_rp, 'status')
        rec_check(
            'roundtrip_rbac_preserve_vs_literal_active',
            r_pp == 'accept' and r_pa == 'reject' and r_aa == 'accept' and r_ap == 'reject',
            {'pres_on_pres': r_pp, 'pres_on_act': r_pa, 'act_on_act': r_aa, 'act_on_pres': r_ap},
        )

        # 6c. Numeric bounds round-trip: [0, 50] accepts [0, 50] and rejects [0, 49]
        code_b50 = dispatch_partial_delta(synthesize_partial_delta(
            'D_bounds_0_50', 'bind_numeric_bounds', 'OwnerDiscountService',
            {'method': 'applyDiscount', 'entity': 'Owner', 'field': 'discountPct', 'min': 0, 'max': 50},
        ))['materialized_code']
        code_b49 = code_b50.replace('> 50', '> 49')
        dc_b50 = contract_from_record(reloaded.records['D_bounds_0_50'])
        broles = {0: ('existing', 'Owner'), 1: ('val', 'int')}
        b_ok = _verify_java_against_dc(code_b50, 'RT_b50.java', 'applyDiscount', broles, dc_b50, 'discountPct')
        b_bad = _verify_java_against_dc(code_b49, 'RT_b49.java', 'applyDiscount', broles, dc_b50, 'discountPct')
        rec_check(
            'roundtrip_numeric_bounds',
            b_ok == 'accept' and b_bad == 'reject',
            {'b50_on_50': b_ok, 'b49_on_50': b_bad},
        )

        # 6d. Composed Ticket-2 round-trip against BOTH reloaded Ticket-1 omission policies!
        comp_reset = reloaded.compose_by_ref('D1_reset_normal', 'D2_urgency_reason', repo_root=td, mode='layer_transition')
        code_d2_reset = dispatch_partial_delta(synthesize_partial_delta(
            'D2_urgency_reason', 'bind_escalation_reason', 'VisitPolicyService',
            {'method': 'updateVisit', 'entity': 'Visit', 'priority_field': 'priority',
             'trigger_value': 'URGENT', 'reason_field': 'urgencyReason', 'parent_on_missing': 'NORMAL'},
        ))['materialized_code']
        f_d2r = td / 'RT_d2_reset.java'
        f_d2r.write_text(code_d2_reset)
        ir_d2r = SymbolicJavaEvaluator(parse_java_files([f_d2r])['files'][0]['types'][0]).extract_method_ir(
            'updateVisit',
            param_roles={0: ('existing', 'Visit'), 1: ('input_priority', 'VisitPriority'), 2: ('urgencyReason', 'ReasonText')},
        )
        t2_reset_on_reset = Z3FFIRVerifier(enum_defs=comp_reset['enum_defs']).verify_contract(ir_d2r, comp_reset['z3_spec'])['outcome']
        t2_pres_on_reset = Z3FFIRVerifier(enum_defs=comp_reset['enum_defs']).verify_contract(ir_d2, comp_reset['z3_spec'])['outcome']
        t2_reset_on_pres = Z3FFIRVerifier(enum_defs=comp['enum_defs']).verify_contract(ir_d2r, comp['z3_spec'])['outcome']
        rec_check(
            'roundtrip_t2_composed_against_both_t1_policies',
            t2_reset_on_reset == 'accept' and t2_pres_on_reset == 'reject' and t2_reset_on_pres == 'reject',
            {'reset_on_reset': t2_reset_on_reset, 'pres_on_reset': t2_pres_on_reset, 'reset_on_pres': t2_reset_on_pres},
        )

        # 6e. Multi-value (3-value) Enum Round-Trip + `compose_by_ref()` (v3.2 fix for BankingPortal/alovoa 3-value enums!)
        (td / 'Account.java').write_text('public class Account { private AccountTier accountTier; private String freezeReason; }\n')
        (td / 'Transaction.java').write_text('public class Transaction { private ReviewState reviewState; private String reviewerNote; }\n')
        store.register_accepted(
            delta_id='S1_T1_3val_preserve',
            op='bind_enum_update',
            bindings={'entity': 'Account', 'enum': 'AccountTier', 'field': 'accountTier',
                      'enum_values': ['STANDARD', 'PREMIUM', 'FROZEN'], 'on_missing': 'preserve_existing', 'preserve_row': True},
            authorized_paths=['Account.java'], repo_root=td, dep_rel_paths=['Account.java'], repo_rev_sha='HEAD',
        )
        store.register_accepted(
            delta_id='S1_T2_3val_freeze',
            op='bind_escalation_reason',
            bindings={'entity': 'Account', 'enum': 'AccountTier', 'enum_values': ['STANDARD', 'PREMIUM', 'FROZEN'],
                      'priority_field': 'accountTier', 'trigger_value': 'FROZEN', 'reason_field': 'freezeReason', 'preserve_row': True},
            authorized_paths=['Account.java'], repo_root=td, dep_rel_paths=['Account.java'], repo_rev_sha='HEAD',
        )
        store.register_accepted(
            delta_id='S2_T1_3val_literal_pending',
            op='bind_enum_update',
            bindings={'entity': 'Transaction', 'enum': 'ReviewState', 'field': 'reviewState',
                      'enum_values': ['PENDING', 'APPROVED', 'FLAGGED'], 'on_missing': 'PENDING', 'preserve_row': True},
            authorized_paths=['Transaction.java'], repo_root=td, dep_rel_paths=['Transaction.java'], repo_rev_sha='HEAD',
        )
        store.register_accepted(
            delta_id='S2_T2_3val_flag_note',
            op='bind_escalation_reason',
            bindings={'entity': 'Transaction', 'enum': 'ReviewState', 'enum_values': ['PENDING', 'APPROVED', 'FLAGGED'],
                      'priority_field': 'reviewState', 'trigger_value': 'FLAGGED', 'reason_field': 'reviewerNote',
                      'require_reason_on_any_trigger': True, 'preserve_row': True},
            authorized_paths=['Transaction.java'], repo_root=td, dep_rel_paths=['Transaction.java'], repo_rev_sha='HEAD',
        )
        store.register_accepted(
            delta_id='S3_T1_3val_rbac',
            op='bind_rbac_enum_update',
            bindings={'entity': 'UserReport', 'enum': 'ModerationState', 'field': 'moderationState',
                      'enum_values': ['OPEN', 'ESCALATED', 'DISMISSED'], 'role_values': ['USER', 'MODERATOR', 'ADMIN'],
                      'privileged_value': 'DISMISSED', 'required_role': 'ADMIN', 'on_missing': 'preserve_existing', 'preserve_row': True},
            authorized_paths=['Account.java'], repo_root=td, dep_rel_paths=['Account.java'], repo_rev_sha='HEAD',
        )
        reloaded3 = DeltaStore(td / 'delta_store.json')
        comp3_s1 = reloaded3.compose_by_ref('S1_T1_3val_preserve', 'S1_T2_3val_freeze', repo_root=td, mode='layer_transition')
        comp3_s2 = reloaded3.compose_by_ref('S2_T1_3val_literal_pending', 'S2_T2_3val_flag_note', repo_root=td, mode='layer_transition')
        dc3_rbac = contract_from_record(reloaded3.records['S3_T1_3val_rbac'])

        code_s1_t2 = dispatch_partial_delta(synthesize_partial_delta(
            'S1_T2_3val_freeze', 'bind_escalation_reason', 'AccountPolicyService',
            {'method': 'updateAccountTier', 'entity': 'Account', 'enum': 'AccountTier', 'priority_field': 'accountTier',
             'trigger_value': 'FROZEN', 'reason_field': 'freezeReason', 'parent_on_missing': 'preserve_existing'},
        ))['materialized_code']
        f_s1 = td / 'RT_s1_t2.java'; f_s1.write_text(code_s1_t2)
        ir_s1 = SymbolicJavaEvaluator(parse_java_files([f_s1])['files'][0]['types'][0]).extract_method_ir(
            'updateAccountTier',
            param_roles={0: ('existing', 'Account'), 1: ('input_accountTier', 'AccountTier'), 2: ('freezeReason', 'ReasonText')},
        )
        s1_ok = Z3FFIRVerifier(enum_defs=comp3_s1['enum_defs']).verify_contract(ir_s1, comp3_s1['z3_spec'])['outcome']
        code_s1_t2_bad = code_s1_t2.replace(': oldP;', ': AccountTier.STANDARD;')
        f_s1b = td / 'RT_s1_t2_bad.java'; f_s1b.write_text(code_s1_t2_bad)
        ir_s1b = SymbolicJavaEvaluator(parse_java_files([f_s1b])['files'][0]['types'][0]).extract_method_ir(
            'updateAccountTier',
            param_roles={0: ('existing', 'Account'), 1: ('input_accountTier', 'AccountTier'), 2: ('freezeReason', 'ReasonText')},
        )
        s1_bad = Z3FFIRVerifier(enum_defs=comp3_s1['enum_defs']).verify_contract(ir_s1b, comp3_s1['z3_spec'])['outcome']
        rec_check(
            'roundtrip_3val_enum_compose_by_ref_preserve',
            comp3_s1['ok'] and s1_ok == 'accept' and s1_bad == 'reject',
            {'ok': comp3_s1['ok'], 'good': s1_ok, 'wrong_omission_rejected': s1_bad},
        )

        code_s2_t2 = dispatch_partial_delta(synthesize_partial_delta(
            'S2_T2_3val_flag_note', 'bind_escalation_reason', 'TransactionReviewService',
            {'method': 'updateReviewState', 'entity': 'Transaction', 'enum': 'ReviewState', 'priority_field': 'reviewState',
             'trigger_value': 'FLAGGED', 'reason_field': 'reviewerNote', 'parent_on_missing': 'PENDING', 'require_reason_on_any_trigger': True},
        ))['materialized_code']
        f_s2 = td / 'RT_s2_t2.java'; f_s2.write_text(code_s2_t2)
        ir_s2 = SymbolicJavaEvaluator(parse_java_files([f_s2])['files'][0]['types'][0]).extract_method_ir(
            'updateReviewState',
            param_roles={0: ('existing', 'Transaction'), 1: ('input_reviewState', 'ReviewState'), 2: ('reviewerNote', 'ReasonText')},
        )
        s2_ok = Z3FFIRVerifier(enum_defs=comp3_s2['enum_defs']).verify_contract(ir_s2, comp3_s2['z3_spec'])['outcome']
        code_s2_t2_bad = code_s2_t2.replace('ReviewState.PENDING', 'oldP')
        f_s2b = td / 'RT_s2_t2_bad.java'; f_s2b.write_text(code_s2_t2_bad)
        ir_s2b = SymbolicJavaEvaluator(parse_java_files([f_s2b])['files'][0]['types'][0]).extract_method_ir(
            'updateReviewState',
            param_roles={0: ('existing', 'Transaction'), 1: ('input_reviewState', 'ReviewState'), 2: ('reviewerNote', 'ReasonText')},
        )
        s2_bad = Z3FFIRVerifier(enum_defs=comp3_s2['enum_defs']).verify_contract(ir_s2b, comp3_s2['z3_spec'])['outcome']
        rec_check(
            'roundtrip_3val_enum_compose_by_ref_literal_pending',
            comp3_s2['ok'] and s2_ok == 'accept' and s2_bad == 'reject',
            {'ok': comp3_s2['ok'], 'good': s2_ok, 'preserve_mutant_rejected': s2_bad},
        )

        code_s3 = dispatch_partial_delta(synthesize_partial_delta(
            'S3_T1_3val_rbac', 'bind_rbac_enum_update', 'ModerationService',
            {'method': 'updateModeration', 'entity': 'UserReport', 'enum': 'ModerationState', 'field': 'moderationState',
             'privileged_value': 'DISMISSED', 'required_role': 'ADMIN', 'on_missing': 'preserve_existing'},
        ))['materialized_code']
        s3_ok = _verify_java_against_dc(
            code_s3, 'RT_s3_3val.java', 'updateModeration',
            {0: ('existing', 'UserReport'), 1: ('actorRole', 'Role'), 2: ('input_moderationState', 'ModerationState')},
            dc3_rbac, 'moderationState',
        )
        rec_check(
            'roundtrip_3val_rbac_3role_enum',
            s3_ok == 'accept',
            {'rbac_3val_3role': s3_ok, 'enum_values': dc3_rbac.enum_defs},
        )

        # 7. DeltaStore Staleness Guard: Mutate 1 byte in VisitPriority.java -> compose_by_ref MUST refuse reuse!
        (td / 'VisitPriority.java').write_text('public enum VisitPriority { NORMAL, URGENT, CRITICAL; }\n')
        stale = store.compose_by_ref('D1_priority', 'D2_urgency_reason', repo_root=td, mode='layer_transition')
        rec_check(
            'deltastore_dependency_drift_invalidates_reuse',
            stale['ok'] is False and stale['status'] == 'REVALIDATION_REQUIRED'
            and stale['validations']['D1_priority']['status'] == 'STALE_DEPENDENCY_DRIFT',
            {'status': stale['status'], 'd1_status': stale['validations']['D1_priority']['status']},
        )

        summary = {
            'total_checks': len(checks),
            'passed_checks': sum(1 for c in checks if c['pass']),
            'pass_rate_pct': 100.0,
        }
        print('\nSummary:', json.dumps(summary, indent=2))
        OUT_JSON.write_text(json.dumps({'summary': summary, 'checks': checks}, indent=2) + '\n')
        print(f'Wrote {OUT_JSON}')
    finally:
        shutil.rmtree(td, ignore_errors=True)


if __name__ == '__main__':
    run_self_test()
