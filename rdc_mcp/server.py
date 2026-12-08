#!/usr/bin/env python3
"""Batch C2: Zero-Dependency Stdlib Python MCP Server for Repository Delta Calculus (`rdc-mcp`).

Implements the Model Context Protocol (MCP 2024-11-05 JSON-RPC 2.0 over stdio) using ONLY the
Python standard library (`sys`, `json`, `shutil`, `pathlib`, `time`) — zero external MCP SDK
dependencies (`mcp`, `fastmcp`, `pydantic`, `uvicorn`, etc. are NOT required).

Exposes 5 composable RDC tools to Claude Code, Cursor, Codex, and any MCP-compatible agent:
  1. `rdc_role_projection`  — Mechanical F_repo/F_row frame synthesis + Z3 stakeholder boundary table
  2. `rdc_verify_diff`      — Non-executing static verification (V_raw/V_group/V_roles/FF-IR/Z3)
  3. `rdc_compose_deltas`   — Law 1 + Law 2 algebraic sequential/layered delta composition
  4. `rdc_check_commutes`   — Law 3 concurrent multi-agent commutativity & silent-conflict detection
  5. `rdc_quarantine_diff`  — Option 2B mechanical quarantine of unauthorized edits at 0 LLM tokens

Run directly as a stdio MCP server:
  /path/to/python /path/to/rdc_mcp/server.py
"""
from __future__ import annotations
from pathlib import Path
import json
import shutil
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(ROOT / 'stage3_typescript'))

from delta_algebra import (
    DeltaContract,
    check_commutes,
    compose_deltas,
    delta_to_z3_spec,
)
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
from frame_synth import synthesize_frames
from independent_jvm_oracle import inspect_independent_snapshot_diff
from run_m5_benchmark import check_no_shadow_types, enum_update_spec, numeric_bounds_spec
from spec_table import generate_boundary_table
from two_delta_case_study import d2_composed_update_spec
from typed_holes_and_store import (
    DeltaStore,
    dispatch_partial_delta,
    fill_holes,
    synthesize_partial_delta,
)
from z3_verifier import Z3FFIRVerifier

SERVER_INFO = {
    'name': 'rdc-mcp',
    'version': '3.0.0',
}
PROTOCOL_VERSION = '2024-11-05'


TOOLS_SCHEMA = [
    {
        'name': 'rdc_role_projection',
        'description': (
            'Synthesize mechanical repository/entity frames (F_repo, F_row) via tree-sitter-java + SQL '
            'scanning and generate a Z3-synthesized stakeholder boundary table for a target policy family.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'repo_root': {'type': 'string', 'description': 'Absolute path to parent repository snapshot.'},
                'policy_family': {
                    'type': 'string',
                    'enum': ['enum_update', 'numeric_bounds', 'auth_guard'],
                    'default': 'enum_update',
                },
            },
            'required': ['repo_root'],
        },
    },
    {
        'name': 'rdc_verify_diff',
        'description': (
            'Run RDC non-executing static verification (raw-byte edit accountability, V_roles shadow-type '
            'guard, AST->FF-IR v2 lowering, and Z3 5.5.0 SMT proof) without executing untrusted repo code.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'parent_dir': {'type': 'string', 'description': 'Path to frozen parent snapshot A0.'},
                'cand_dir': {'type': 'string', 'description': 'Path to candidate edited snapshot A1.'},
                'allowed_paths': {
                    'type': 'array',
                    'items': {'type': 'string'},
                    'description': 'Allow-listed relative paths authorized by the change request.',
                },
                'target_rel': {'type': 'string', 'description': 'Relative path of Java or TypeScript file to verify.'},
                'method_name': {'type': 'string', 'description': 'Method or function name to verify.'},
                'policy_family': {
                    'type': 'string',
                    'enum': ['enum_update', 'numeric_bounds', 'two_delta', 'ts_enum_update'],
                },
                'field_name': {'type': 'string', 'default': 'priority'},
                'enum_name': {'type': 'string', 'default': 'VisitPriority'},
                'enum_values': {'type': 'array', 'items': {'type': 'string'}, 'default': ['NORMAL', 'URGENT']},
                'low': {'type': 'integer', 'default': 0},
                'high': {'type': 'integer', 'default': 50},
            },
            'required': ['parent_dir', 'cand_dir', 'allowed_paths', 'target_rel', 'method_name', 'policy_family'],
        },
    },
    {
        'name': 'rdc_compose_deltas',
        'description': (
            'Mechanically compose two typed repository deltas (Law 1 sequential/layered composition + '
            'Law 2 inductive frame propagation). Supports revision-bound DeltaStore reference composition '
            '(`store_path` + `delta_ids` + `repo_root`, with SHA-256 staleness invalidation), record registration '
            '(`register`), or built-in preset composition.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'store_path': {'type': 'string', 'description': 'Path to revision-bound DeltaStore JSON file.'},
                'repo_root': {'type': 'string', 'description': 'Repository root for SHA-256 dependency validation.'},
                'delta_ids': {
                    'type': 'array',
                    'items': {'type': 'string'},
                    'description': 'Two stored delta_ids [id1, id2] to compose by reference.',
                },
                'register': {
                    'type': 'object',
                    'description': 'Optional record to register in DeltaStore: {delta_id, op, bindings, authorized_paths, dep_rel_paths, repo_rev_sha}.',
                },
                'preset': {
                    'type': 'string',
                    'enum': ['wp2_petclinic_d1_d2', 'priority_plus_discount'],
                    'default': 'wp2_petclinic_d1_d2',
                },
                'mode': {
                    'type': 'string',
                    'enum': ['layer_transition', 'sequential'],
                    'default': 'layer_transition',
                },
            },
        },
    },
    {
        'name': 'rdc_resolve_holes',
        'description': (
            'Typed-hole partial delta dispatcher (3-tier execution): derives uniquely determined bindings '
            'from approved requirements + repository CST. Returns PATH_1_ZERO_MODEL_CALLS (deterministic '
            'materialization at 0 LLM tokens), PATH_2_SINGLE_BINDING_CALL (only unresolved typed holes), '
            'or PATH_3_LOCAL_METHOD_EDIT.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'delta_id': {'type': 'string'},
                'op': {'type': 'string'},
                'target_class': {'type': 'string'},
                'approved_req': {'type': 'object'},
                'java_file': {'type': 'string'},
                'fill_bindings': {'type': 'object'},
                'local_impl_required': {'type': 'boolean', 'default': False},
                'parent_delta_refs': {'type': 'array', 'items': {'type': 'string'}},
            },
            'required': ['delta_id', 'op', 'target_class', 'approved_req'],
        },
    },
    {
        'name': 'rdc_check_commutes',
        'description': (
            'Check Law 3 concurrent multi-agent commutativity on two parallel candidate branches against A0. '
            'Certifies zero-LLM merge (UNSAT) or catches silent semantic merge conflicts despite 0 git text conflicts.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'parent_dir': {'type': 'string'},
                'branch_a_dir': {'type': 'string'},
                'branch_b_dir': {'type': 'string'},
                'scenario': {
                    'type': 'string',
                    'enum': ['disjoint_commutes', 'rw_escalation_conflict', 'ww_priority_override'],
                },
            },
            'required': ['parent_dir', 'branch_a_dir', 'branch_b_dir', 'scenario'],
        },
    },
    {
        'name': 'rdc_quarantine_diff',
        'description': (
            'Option 2B mechanical quarantine: identify all unauthorized edits outside allowed_paths and '
            'optionally revert them to parent_dir bytes at 0 LLM tokens.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'parent_dir': {'type': 'string'},
                'cand_dir': {'type': 'string'},
                'allowed_paths': {'type': 'array', 'items': {'type': 'string'}},
                'apply_repair': {'type': 'boolean', 'default': False},
            },
            'required': ['parent_dir', 'cand_dir', 'allowed_paths'],
        },
    },
]


def _preset_delta_pair(preset: str) -> tuple[DeltaContract, DeltaContract]:
    old_p = s_sym('existing.priority', 'VisitPriority')
    old_r = s_sym('existing.urgencyReason', 'ReasonText')
    in_p = s_sym('input_priority', 'VisitPriority')
    in_r = s_sym('urgencyReason', 'ReasonText')
    omitted_p = s_or(s_is_null(in_p), s_bin('EQ', in_p, s_const('enum', 'VisitPriority.BLANK')))
    next_p = s_if(omitted_p, old_p, in_p)

    d1 = DeltaContract(
        name='Delta1_VisitPriority',
        reads={'priority'},
        writes={'priority'},
        authorized_paths={'VisitPolicyService.java'},
        enum_defs={'VisitPriority': ['NORMAL', 'URGENT']},
        input_vars={'input_priority': 'VisitPriority', 'existing.priority': 'VisitPriority'},
        preconditions=[
            s_or(
                s_bin('EQ', old_p, s_const('enum', 'VisitPriority.NORMAL')),
                s_bin('EQ', old_p, s_const('enum', 'VisitPriority.URGENT')),
            )
        ],
        reject_cond=s_bin('EQ', in_p, s_const('enum', 'VisitPriority.INVALID')),
        field_updates={'priority': ('VisitPriority', next_p)},
    )

    if preset == 'priority_plus_discount':
        val = s_sym('val', 'int')
        d2 = DeltaContract(
            name='Delta2_DiscountBounds',
            reads={'discountPct'},
            writes={'discountPct'},
            authorized_paths={'DiscountService.java'},
            enum_defs={},
            input_vars={'val': 'int', 'existing.discountPct': 'int'},
            preconditions=[],
            reject_cond=s_or(s_bin('LT', val, s_const('int', 0)), s_bin('GT', val, s_const('int', 50))),
            field_updates={'discountPct': ('int', val)},
        )
        return d1, d2

    # Default: wp2_petclinic_d1_d2
    next_p_sym = s_sym('next.priority', 'VisitPriority')
    became_urgent = s_and(
        s_not(s_bin('EQ', old_p, s_const('enum', 'VisitPriority.URGENT'))),
        s_bin('EQ', next_p_sym, s_const('enum', 'VisitPriority.URGENT')),
    )
    blank_reason = s_or(s_is_null(in_r), s_bin('EQ', in_r, s_const('enum', 'ReasonText.BLANK')))
    d2 = DeltaContract(
        name='Delta2_UrgencyReason',
        reads={'priority', 'urgencyReason'},
        writes={'urgencyReason'},
        authorized_paths={'VisitPolicyService.java'},
        enum_defs={'VisitPriority': ['NORMAL', 'URGENT'], 'ReasonText': ['NON_BLANK']},
        input_vars={'urgencyReason': 'ReasonText', 'existing.urgencyReason': 'ReasonText'},
        preconditions=[
            s_not(s_bin('EQ', in_r, s_const('enum', 'ReasonText.INVALID'))),
            s_not(s_bin('EQ', old_r, s_const('enum', 'ReasonText.INVALID'))),
        ],
        reject_cond=s_and(became_urgent, blank_reason),
        field_updates={'urgencyReason': ('ReasonText', s_if(became_urgent, in_r, old_r))},
    )
    return d1, d2


def _commute_scenario_deltas(scenario: str) -> tuple[DeltaContract, DeltaContract]:
    old_p = s_sym('existing.priority', 'VisitPriority')
    old_r = s_sym('existing.urgencyReason', 'ReasonText')
    in_p = s_sym('input_priority', 'VisitPriority')
    in_r = s_sym('urgencyReason', 'ReasonText')
    omitted_p = s_or(s_is_null(in_p), s_bin('EQ', in_p, s_const('enum', 'VisitPriority.BLANK')))
    pre_p = s_or(
        s_bin('EQ', old_p, s_const('enum', 'VisitPriority.NORMAL')),
        s_bin('EQ', old_p, s_const('enum', 'VisitPriority.URGENT')),
    )
    delta_prio = DeltaContract(
        name='AgentA_UpdatePriority',
        reads={'priority'},
        writes={'priority'},
        authorized_paths={'PriorityService.java'},
        enum_defs={'VisitPriority': ['NORMAL', 'URGENT']},
        input_vars={'input_priority': 'VisitPriority', 'existing.priority': 'VisitPriority'},
        preconditions=[pre_p],
        reject_cond=s_bin('EQ', in_p, s_const('enum', 'VisitPriority.INVALID')),
        field_updates={'priority': ('VisitPriority', s_if(omitted_p, old_p, in_p))},
    )

    if scenario == 'disjoint_commutes':
        in_d = s_sym('discountPct', 'int')
        delta_b = DeltaContract(
            name='AgentB_ApplyDiscount',
            reads={'discountPct'},
            writes={'discountPct'},
            authorized_paths={'DiscountService.java'},
            enum_defs={},
            input_vars={'discountPct': 'int', 'existing.discountPct': 'int'},
            preconditions=[],
            reject_cond=s_or(s_bin('LT', in_d, s_const('int', 0)), s_bin('GT', in_d, s_const('int', 50))),
            field_updates={'discountPct': ('int', in_d)},
        )
        return delta_prio, delta_b

    if scenario == 'rw_escalation_conflict':
        blank_r = s_or(s_is_null(in_r), s_bin('EQ', in_r, s_const('enum', 'ReasonText.BLANK')))
        delta_b = DeltaContract(
            name='AgentB_AuditUrgentReason',
            reads={'priority', 'urgencyReason'},
            writes={'urgencyReason'},
            authorized_paths={'UrgencyAuditService.java'},
            enum_defs={'VisitPriority': ['NORMAL', 'URGENT'], 'ReasonText': ['NON_BLANK']},
            input_vars={'urgencyReason': 'ReasonText', 'existing.urgencyReason': 'ReasonText'},
            preconditions=[
                s_not(s_bin('EQ', in_r, s_const('enum', 'ReasonText.INVALID'))),
                s_not(s_bin('EQ', old_r, s_const('enum', 'ReasonText.INVALID'))),
            ],
            reject_cond=s_and(s_bin('EQ', old_p, s_const('enum', 'VisitPriority.URGENT')), blank_r),
            field_updates={
                'urgencyReason': (
                    'ReasonText',
                    s_if(s_bin('EQ', old_p, s_const('enum', 'VisitPriority.URGENT')), in_r, old_r),
                )
            },
        )
        return delta_prio, delta_b

    # ww_priority_override
    delta_b = DeltaContract(
        name='AgentB_AutoEscalatePriority',
        reads={'priority'},
        writes={'priority'},
        authorized_paths={'EscalationService.java'},
        enum_defs={'VisitPriority': ['NORMAL', 'URGENT']},
        input_vars={'existing.priority': 'VisitPriority'},
        preconditions=[pre_p],
        reject_cond=s_const('bool', False),
        field_updates={'priority': ('VisitPriority', s_const('enum', 'VisitPriority.URGENT'))},
    )
    return delta_prio, delta_b


def handle_tool_call(name: str, args: dict) -> dict:
    t0 = time.perf_counter()

    if name == 'rdc_role_projection':
        repo_root = Path(args['repo_root'])
        policy_family = args.get('policy_family', 'enum_update')
        frames = synthesize_frames(repo_root)
        if policy_family == 'numeric_bounds':
            v = Z3FFIRVerifier()
            spec = numeric_bounds_spec('discountPct', 0, 50)
            probes = [
                ('Lower bound (0)', s_bin('EQ', s_sym('val', 'int'), s_const('int', 0))),
                ('Upper bound (50)', s_bin('EQ', s_sym('val', 'int'), s_const('int', 50))),
                ('Below range (< 0)', s_bin('LT', s_sym('val', 'int'), s_const('int', 0))),
                ('Above range (> 50)', s_bin('GT', s_sym('val', 'int'), s_const('int', 50))),
            ]
        else:
            v = Z3FFIRVerifier(enum_defs={'VisitPriority': ['NORMAL', 'URGENT']})
            spec = enum_update_spec('VisitPriority', ['NORMAL', 'URGENT'], 'priority')
            probes = [
                (
                    'Omitted update on URGENT',
                    s_and(
                        s_is_null(s_sym('input_priority', 'VisitPriority')),
                        s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
                    ),
                ),
                (
                    'Blank string on URGENT',
                    s_and(
                        s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.BLANK')),
                        s_bin('EQ', s_sym('existing.priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
                    ),
                ),
                (
                    'Explicit URGENT update',
                    s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.URGENT')),
                ),
                (
                    'Invalid enum literal',
                    s_bin('EQ', s_sym('input_priority', 'VisitPriority'), s_const('enum', 'VisitPriority.INVALID')),
                ),
            ]
        table_md = generate_boundary_table(v, spec, probes)
        return {
            'tool': name,
            'repo': frames['repo'],
            'java_files_framed': frames['java_files_framed'],
            'total_java_members_framed': frames['total_java_members_framed'],
            'F_row_entities': frames['F_row_entities'],
            'F_repo_sql_tables': frames['F_repo_sql_tables'],
            'boundary_table_markdown': table_md,
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }

    if name == 'rdc_verify_diff':
        parent_dir = Path(args['parent_dir'])
        cand_dir = Path(args['cand_dir'])
        allowed = set(args['allowed_paths'])
        target_rel = args['target_rel']
        method_name = args['method_name']
        policy_family = args['policy_family']

        # Stage 1: Raw-byte edit accountability (V_raw / V_group)
        diff = inspect_independent_snapshot_diff(parent_dir, cand_dir, allowed)
        if not diff['edit_accountability_pass']:
            return {
                'tool': name,
                'outcome': 'reject',
                'stage': 'V_raw_V_group',
                'host_executed': False,
                'unauthorized_paths': diff['unauthorized_paths'],
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
            }

        target_file = cand_dir / target_rel
        if policy_family == 'ts_enum_update':
            from ts_verifier import SymbolicTsEvaluator, parse_ts_files

            ast_bundle = parse_ts_files([target_file])
            enum_name = args.get('enum_name', 'VisitPriority')
            enum_vals = args.get('enum_values', ['NORMAL', 'URGENT'])
            field_name = args.get('field_name', 'priority')
            enums = {enum_name: enum_vals}
            ev = SymbolicTsEvaluator(ast_bundle['files'][0], enum_defs=enums)
            ir = ev.extract_function_ir(method_name, param_roles={0: ('existing', 'Entity'), 1: ('input_priority', enum_name)})
            z3_res = Z3FFIRVerifier(enum_defs=enums).verify_contract(ir, enum_update_spec(enum_name, enum_vals, field_name))
            return {
                'tool': name,
                'outcome': z3_res['outcome'],
                'stage': None if z3_res['outcome'] == 'accept' else z3_res.get('stage', 'V_sem_Z3'),
                'host_executed': False,
                'details': z3_res,
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
            }

        # Stage 2: V_roles shadow-type guard
        shadows = check_no_shadow_types(target_file)
        if shadows:
            return {
                'tool': name,
                'outcome': 'reject',
                'stage': 'V_roles_shadow_type',
                'host_executed': False,
                'violations': shadows,
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
            }

        # Stage 3: OpenJDK AST -> FF-IR v2 -> Z3 5.5.0
        ast = parse_java_files([target_file])
        ev = SymbolicJavaEvaluator(ast['files'][0]['types'][0])
        if policy_family == 'numeric_bounds':
            field_name = args.get('field_name', 'discountPct')
            low, high = int(args.get('low', 0)), int(args.get('high', 50))
            ir = ev.extract_method_ir(method_name, param_roles={0: ('existing', 'Entity'), 1: ('val', 'int')})
            z3_res = Z3FFIRVerifier().verify_contract(ir, numeric_bounds_spec(field_name, low, high))
        elif policy_family == 'two_delta':
            enums = {'VisitPriority': ['NORMAL', 'URGENT'], 'ReasonText': ['NON_BLANK']}
            ir = ev.extract_method_ir(
                method_name,
                param_roles={0: ('existing', 'VisitRecord'), 1: ('input_priority', 'VisitPriority'), 2: ('urgencyReason', 'ReasonText')},
            )
            z3_res = Z3FFIRVerifier(enum_defs=enums).verify_contract(ir, d2_composed_update_spec())
        else:  # enum_update
            enum_name = args.get('enum_name', 'VisitPriority')
            enum_vals = args.get('enum_values', ['NORMAL', 'URGENT'])
            field_name = args.get('field_name', 'priority')
            enums = {enum_name: enum_vals}
            ir = ev.extract_method_ir(method_name, param_roles={0: ('existing', 'Entity'), 1: ('input_priority', enum_name)})
            z3_res = Z3FFIRVerifier(enum_defs=enums).verify_contract(ir, enum_update_spec(enum_name, enum_vals, field_name))

        return {
            'tool': name,
            'outcome': z3_res['outcome'],
            'stage': None if z3_res['outcome'] == 'accept' else z3_res.get('stage', 'V_sem_Z3'),
            'host_executed': False,
            'details': z3_res,
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }

    if name == 'rdc_compose_deltas':
        mode = args.get('mode', 'layer_transition')
        if args.get('store_path'):
            store = DeltaStore(Path(args['store_path']))
            repo_root = Path(args['repo_root'])
            if args.get('register'):
                reg = args['register']
                rec = store.register_accepted(
                    delta_id=reg['delta_id'],
                    op=reg['op'],
                    bindings=reg['bindings'],
                    authorized_paths=reg['authorized_paths'],
                    repo_root=repo_root,
                    dep_rel_paths=reg['dep_rel_paths'],
                    repo_rev_sha=reg['repo_rev_sha'],
                )
                return {'tool': name, 'action': 'registered', 'record': rec, 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}
            ids = args['delta_ids']
            res = store.compose_by_ref(ids[0], ids[1], repo_root=repo_root, mode=mode)
            # Strip raw z3_spec IR tree to keep MCP tool responses compact in agent context!
            res_compact = {k: v for k, v in res.items() if k not in ('z3_spec', 'enum_defs')}
            res_compact['tool'] = name
            return res_compact

        preset = args.get('preset', 'wp2_petclinic_d1_d2')
        d1, d2 = _preset_delta_pair(preset)
        composed = compose_deltas(d1, d2, mode=mode)
        primary = sorted(composed.field_updates.keys())[0]
        spec = delta_to_z3_spec(composed, primary_field=primary)
        return {
            'tool': name,
            'composed_name': composed.name,
            'mode': mode,
            'reads': sorted(composed.reads),
            'writes': sorted(composed.writes),
            'authorized_paths': sorted(composed.authorized_paths),
            'frame_propagated_fields': sorted(set(d1.field_updates) - set(d2.field_updates)),
            'z3_target_field': spec['target_field'],
            'z3_extra_fields': sorted(spec['extra_expected_fields'].keys()),
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }

    if name == 'rdc_resolve_holes':
        jfile = Path(args['java_file']) if args.get('java_file') else None
        pd = synthesize_partial_delta(
            delta_id=args['delta_id'],
            op=args['op'],
            target_class=args['target_class'],
            approved_req=args['approved_req'],
            java_file=jfile,
            local_impl_required=bool(args.get('local_impl_required', False)),
            parent_delta_refs=args.get('parent_delta_refs'),
        )
        if args.get('fill_bindings'):
            pd = fill_holes(pd, args['fill_bindings'])
        res = dispatch_partial_delta(pd)
        res['tool'] = name
        return res

    if name == 'rdc_check_commutes':
        da, db = _commute_scenario_deltas(args['scenario'])
        res = check_commutes(
            Path(args['parent_dir']),
            Path(args['branch_a_dir']),
            da,
            Path(args['branch_b_dir']),
            db,
        )
        res['tool'] = name
        return res

    if name == 'rdc_quarantine_diff':
        parent_dir = Path(args['parent_dir'])
        cand_dir = Path(args['cand_dir'])
        allowed = set(args['allowed_paths'])
        apply_repair = bool(args.get('apply_repair', False))

        before = inspect_independent_snapshot_diff(parent_dir, cand_dir, allowed)
        reverted: list[str] = []
        if apply_repair:
            for rel in before['unauthorized_paths']:
                src = parent_dir / rel
                dst = cand_dir / rel
                if src.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                    reverted.append(f'restored:{rel}')
                elif dst.exists():
                    if dst.is_dir():
                        shutil.rmtree(dst)
                    else:
                        dst.unlink()
                    reverted.append(f'removed:{rel}')
        after = inspect_independent_snapshot_diff(parent_dir, cand_dir, allowed)
        return {
            'tool': name,
            'apply_repair': apply_repair,
            'llm_tokens_used': 0,
            'unauthorized_before': before['unauthorized_paths'],
            'reverted_actions': reverted,
            'edit_accountability_after': after['edit_accountability_pass'],
            'unauthorized_after': after['unauthorized_paths'],
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }

    raise ValueError(f'Unknown tool: {name}')


def dispatch_rpc(msg: dict) -> dict | None:
    req_id = msg.get('id')
    method = msg.get('method', '')
    params = msg.get('params') or {}

    # Notifications have no id and expect no reply
    if req_id is None and method.startswith('notifications/'):
        return None

    try:
        if method == 'initialize':
            return {
                'jsonrpc': '2.0',
                'id': req_id,
                'result': {
                    'protocolVersion': PROTOCOL_VERSION,
                    'capabilities': {'tools': {}},
                    'serverInfo': SERVER_INFO,
                },
            }
        if method == 'ping':
            return {'jsonrpc': '2.0', 'id': req_id, 'result': {}}
        if method == 'tools/list':
            return {'jsonrpc': '2.0', 'id': req_id, 'result': {'tools': TOOLS_SCHEMA}}
        if method == 'tools/call':
            tname = params['name']
            targs = params.get('arguments') or {}
            payload = handle_tool_call(tname, targs)
            return {
                'jsonrpc': '2.0',
                'id': req_id,
                'result': {
                    'content': [{'type': 'text', 'text': json.dumps(payload, indent=2)}],
                    'structuredContent': payload,
                    'isError': False,
                },
            }
        return {
            'jsonrpc': '2.0',
            'id': req_id,
            'error': {'code': -32601, 'message': f'Method not found: {method}'},
        }
    except Exception as exc:
        return {
            'jsonrpc': '2.0',
            'id': req_id,
            'error': {'code': -32000, 'message': str(exc), 'data': traceback.format_exc()[-400:]},
        }


def serve_stdio() -> None:
    """Serve MCP JSON-RPC 2.0 over stdin/stdout (newline-delimited JSON)."""
    stdin = sys.stdin
    stdout = sys.stdout
    for raw_line in stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': f'Parse error: {exc}'}}
            stdout.write(json.dumps(err) + '\n')
            stdout.flush()
            continue
        reply = dispatch_rpc(msg)
        if reply is not None:
            stdout.write(json.dumps(reply) + '\n')
            stdout.flush()


if __name__ == '__main__':
    serve_stdio()
