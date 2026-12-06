"""Independent expected-output checks for the v1.4 specification oracle and gate simulator."""
from reference_model import expected, cases, simulate_gates

assert expected('create', 'missing')['priority'] == 'normal'
assert expected('create', 'urgent')['priority'] == 'urgent'
assert expected('update', 'missing', 'urgent')['priority'] == 'urgent'
assert expected('update', 'normal', 'urgent')['priority'] == 'normal'
assert expected('update', 'urgent', 'normal')['priority'] == 'urgent'

# Parametric row preservation check on arbitrary unseen row keys
custom_row = {'id': 'd-99', 'title': 'T', 'body': 'B', 'arbitrary_unseen_field': 42}
res = expected('update', 'missing', 'urgent', row=custom_row)
assert res['priority'] == 'urgent'
assert res['preserved_row'] == custom_row

for op in ('create', 'update'):
    assert expected(op, 'invalid')['outcome'] == 'reject'
    assert expected(op, 'invalid')['store_effect'] == 'none'

assert len(cases()) == 12

gates = simulate_gates()
assert gates['valid_reference']['G1_rdc'] == 'accept'
assert 'reject_pre_host' in gates['case_A_package_mutation']['G1_rdc']
assert 'reject_static_ir' in gates['case_B_update_reset']['G1_rdc']
assert 'reject_parametric_row' in gates['case_C_open_row_clobber']['G1_rdc']

print('v1.4 reference-oracle and gate-separation sanity checks passed; no TypeScript candidate was evaluated.')
