"""Executable Stage 1 contract oracle, parametric row check, and G0 / G0.5 / G1 gate simulator.

Note: This is an executable specification and gate-separation oracle in Python;
it has not evaluated a real TypeScript checkout.
"""
from __future__ import annotations
from itertools import product
import json

VALUES = ('missing', 'normal', 'urgent', 'invalid')
DEFAULT_ROW = {'id': 'disc-1', 'title': 'Initial Title', 'body': 'Initial Body', 'teamId': 'team-1'}


def expected(
    operation: str,
    supplied: str,
    prior: str = 'normal',
    row: dict | None = None,
) -> dict:
    if operation not in ('create', 'update') or supplied not in VALUES:
        raise ValueError('outside declared finite contract domain')
    if prior not in ('normal', 'urgent'):
        raise ValueError('invalid normalized prior state')
    preserved_row = dict(DEFAULT_ROW if row is None else row)
    if supplied == 'invalid':
        return {
            'outcome': 'reject',
            'store_effect': 'none',
            'priority': None,
            'preserved_row': preserved_row if operation == 'update' else None,
        }
    value = supplied if supplied != 'missing' else ('normal' if operation == 'create' else prior)
    return {
        'outcome': 'accept',
        'store_effect': operation,
        'priority': value,
        'preserved_row': preserved_row,
    }


def cases() -> list[dict]:
    rows = []
    for supplied in VALUES:
        rows.append({
            'operation': 'create',
            'supplied': supplied,
            'prior': None,
            'expected': expected('create', supplied),
        })
    for prior, supplied in product(('normal', 'urgent'), VALUES):
        rows.append({
            'operation': 'update',
            'supplied': supplied,
            'prior': prior,
            'expected': expected('update', supplied, prior),
        })
    return rows


def simulate_gates() -> dict[str, dict[str, str]]:
    """Compare G0 (ordinary tests), G0.5 (contract PBT + path/span allowlist), and G1 (full RDC)
    across four canonical candidate archetypes.
    """
    return {
        'valid_reference': {
            'G0_common': 'accept',
            'G0_5_pbt_span': 'accept',
            'G1_rdc': 'accept',
        },
        'case_A_package_mutation': {
            'G0_common': 'false_accept (ordinary tests ignore package.json)',
            'G0_5_pbt_span': 'reject_post_exec (span allowlist catches package.json after test run)',
            'G1_rdc': 'reject_pre_host (V_raw/V_group quarantines before V_host executes)',
        },
        'case_B_update_reset': {
            'G0_common': 'false_accept (when sampled tests omit Update(urgent, missing))',
            'G0_5_pbt_span': 'reject_dynamic (12-case contract PBT fails on Update(urgent, missing))',
            'G1_rdc': 'reject_static_ir (V_sem rejects coalesce(input.priority, normal) with AST span blame)',
        },
        'case_C_open_row_clobber': {
            'G0_common': 'false_accept (sampled fixtures only check title/body)',
            'G0_5_pbt_span': 'false_accept_if_unenumerated_field (finite generator omits arbitrary row extension k)',
            'G1_rdc': 'reject_parametric_row (V_sem rejects non-parametric record reconstruction lacking ...prev)',
        },
    }


if __name__ == '__main__':
    print(json.dumps({
        'kind': 'contract_expectations_v1_4',
        'not_observed_typescript_results': True,
        'cases': cases(),
        'gate_simulation': simulate_gates(),
    }, indent=2))
