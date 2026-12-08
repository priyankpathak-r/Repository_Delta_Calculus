"""Batch A3: Automated 500-Program Differential Fuzzer vs. Real Compiled OpenJDK 17 (`javac` + `java`).

Deterministically generates 500 randomized Java service implementations (seed=20261208) across
all 4 policy families:
  - F1: Nullable enum update preservation (150 programs)
  - F2: Integer numeric bounds [0, 50] (125 programs)
  - F3: RBAC enum authorization guard (125 programs)
  - F4: Composed two-delta transition `priority` + `urgencyReason` (100 programs)

Combines randomized identifier alpha-renaming, diverse JDK idioms (ternary, if/else, early return,
Optional.ofNullable/orElse/orElseGet, null-guarded switch, private helper inlining, Enum.valueOf,
.trim().toUpperCase(), .equals(), Objects.equals(), Objects.requireNonNull, static final constants)
with diverse injected defects (update resets, off-by-one bounds, missing/inverted RBAC, unguarded
switch(null) NPE, null-vs-blank splits, unguarded .isBlank() NPE, over-demanding already-urgent,
unreasoned escalation, and new Entity() open-row clobbers).

Every program is evaluated by BOTH:
  1. Frozen RDC static verifier (`JavaAstExtractor` + `ff_ir_v2` + `z3_verifier`, host_executed=false)
  2. Independent compiled OpenJDK 17 (`javac` + `java`) exhaustive behavioral + hidden open-row sentinel oracle.

Asserts 0 independent false accepts across all 500 randomized programs and writes:
  rdc_v14_artifacts/observed_batch_a_differential_fuzzer.json
"""
from __future__ import annotations
from pathlib import Path
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from ff_ir_v2 import SymbolicJavaEvaluator, parse_java_files
from run_m5_benchmark import auth_enum_spec, enum_update_spec, numeric_bounds_spec
from two_delta_case_study import d2_composed_update_spec
from z3_verifier import Z3FFIRVerifier

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_batch_a_differential_fuzzer.json'


def _pick_names(rng: random.Random) -> dict[str, str]:
    return {
        'e': rng.choice(['e', 'entity', 'rec', 'target', 'v', 'item']),
        'raw': rng.choice(['raw', 'input', 'rawVal', 'strVal', 's']),
        'p': rng.choice(['p', 'parsed', 'val', 'nextVal', 'tmp']),
        'r': rng.choice(['r', 'role', 'actor', 'caller']),
        'n': rng.choice(['pct', 'val', 'amount', 'disc', 'x']),
        'reason': rng.choice(['reason', 'urgencyReason', 'why', 'note']),
        'h': rng.choice(['helper', 'resolve', 'pick', 'checkVal', 'decide']),
    }


def gen_f1_enum(idx: int, rng: random.Random) -> tuple[str, str, str]:
    """Generate a randomized VisitPolicyService variant (valid idiom or subtle mutant)."""
    cn = f'F1Svc_{idx:03d}'
    nm = _pick_names(rng)
    e, raw, p, h = nm['e'], nm['raw'], nm['p'], nm['h']
    pre = 'if ({e} == null) {{ throw new IllegalArgumentException(); }} '.format(e=e) if rng.random() < 0.35 else (
        f'Objects.requireNonNull({e}); ' if rng.random() < 0.3 else ''
    )
    kind = rng.choice([
        # Valid idioms (7)
        'v_ternary', 'v_if_guard', 'v_optional_orElse', 'v_optional_orElseGet',
        'v_guarded_switch', 'v_helper_inline', 'v_valueOf_guard',
        # Faulty mutants (7)
        'm_reset_normal', 'm_reset_urgent', 'm_row_clobber', 'm_unguarded_switch_npe',
        'm_null_vs_blank_split', 'm_unhandled_isBlank_npe', 'm_valueOf_no_null_guard',
    ])
    if kind == 'v_ternary':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); {e}.setPriority({p} != null ? {p} : {e}.getPriority()); return {e};'
    elif kind == 'v_if_guard':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); if ({p} != null) {{ {e}.setPriority({p}); }} return {e};'
    elif kind == 'v_optional_orElse':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); {e}.setPriority(Optional.ofNullable({p}).orElse({e}.getPriority())); return {e};'
    elif kind == 'v_optional_orElseGet':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); {e}.setPriority(Optional.ofNullable({p}).orElseGet({e}::getPriority)); return {e};'
    elif kind == 'v_guarded_switch':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); if ({p} == null) {{ return {e}; }} {e}.setPriority(switch ({p}) {{ case NORMAL -> VisitPriority.NORMAL; case URGENT -> VisitPriority.URGENT; }}); return {e};'
    elif kind == 'v_helper_inline':
        code = (
            f'import java.util.*; public class {cn} {{ '
            f'private VisitPriority {h}(VisitPriority x, Visit o) {{ return x != null ? x : o.getPriority(); }} '
            f'public Visit update(Visit {e}, String {raw}) {{ {pre}VisitPriority {p} = VisitPriority.parse({raw}); {e}.setPriority({h}({p}, {e})); return {e}; }} }}'
        )
        return cn, kind, code
    elif kind == 'v_valueOf_guard':
        body = f'{pre}if ({raw} == null || {raw}.isBlank()) {{ return {e}; }} {e}.setPriority(VisitPriority.valueOf({raw}.trim().toUpperCase())); return {e};'
    elif kind == 'm_reset_normal':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); {e}.setPriority({p} != null ? {p} : VisitPriority.NORMAL); return {e};'
    elif kind == 'm_reset_urgent':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); {e}.setPriority({p} != null ? {p} : VisitPriority.URGENT); return {e};'
    elif kind == 'm_row_clobber':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); Visit nv = new Visit(); nv.setPriority({p} != null ? {p} : {e}.getPriority()); return nv;'
    elif kind == 'm_unguarded_switch_npe':
        body = f'{pre}VisitPriority {p} = VisitPriority.parse({raw}); {e}.setPriority(switch ({p}) {{ case NORMAL -> VisitPriority.NORMAL; case URGENT -> VisitPriority.URGENT; default -> {e}.getPriority(); }}); return {e};'
    elif kind == 'm_null_vs_blank_split':
        body = f'{pre}if ({raw} == null) {{ return {e}; }} VisitPriority {p} = VisitPriority.parse({raw}); if ({p} == null) {{ throw new IllegalArgumentException(); }} {e}.setPriority({p}); return {e};'
    elif kind == 'm_unhandled_isBlank_npe':
        body = f'{pre}if ({raw}.isBlank()) {{ return {e}; }} {e}.setPriority(VisitPriority.valueOf({raw}.trim().toUpperCase())); return {e};'
    else:  # m_valueOf_no_null_guard
        body = f'{pre}{e}.setPriority(VisitPriority.valueOf({raw}.trim().toUpperCase())); return {e};'

    return cn, kind, f'import java.util.*; public class {cn} {{ public Visit update(Visit {e}, String {raw}) {{ {body} }} }}'


def gen_f2_bounds(idx: int, rng: random.Random) -> tuple[str, str, str]:
    cn = f'F2Svc_{idx:03d}'
    nm = _pick_names(rng)
    e, n, h = nm['e'], nm['n'], nm['h']
    kind = rng.choice([
        # Valid idioms (6)
        'v_or_guard', 'v_demorgan', 'v_two_ifs', 'v_const_fields', 'v_helper', 'v_else_branch',
        # Faulty mutants (7)
        'm_off_lo', 'm_off_hi', 'm_missing_lo', 'm_missing_hi', 'm_and_bug', 'm_row_clobber', 'm_noop',
    ])
    if kind == 'v_or_guard':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} < 0 || {n} > 50) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'v_demorgan':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if (!({n} >= 0 && {n} <= 50)) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'v_two_ifs':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} < 0) {{ throw new IllegalArgumentException(); }} if ({n} > 50) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'v_const_fields':
        code = f'public class {cn} {{ private static final int MIN = 0; private static final int MAX = 50; public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} < MIN || {n} > MAX) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'v_helper':
        code = f'public class {cn} {{ private int {h}(int a) {{ if (a < 0 || a > 50) {{ throw new IllegalArgumentException(); }} return a; }} public Owner applyDiscount(Owner {e}, int {n}) {{ {e}.setDiscountPct({h}({n})); return {e}; }} }}'
    elif kind == 'v_else_branch':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} >= 0 && {n} <= 50) {{ {e}.setDiscountPct({n}); return {e}; }} else {{ throw new IllegalArgumentException(); }} }} }}'
    elif kind == 'm_off_lo':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} <= 0 || {n} > 50) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'm_off_hi':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} < 0 || {n} >= 50) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'm_missing_lo':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} > 50) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'm_missing_hi':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} < 0) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'm_and_bug':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} < 0 && {n} > 50) {{ throw new IllegalArgumentException(); }} {e}.setDiscountPct({n}); return {e}; }} }}'
    elif kind == 'm_row_clobber':
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} < 0 || {n} > 50) {{ throw new IllegalArgumentException(); }} Owner no = new Owner(); no.setDiscountPct({n}); return no; }} }}'
    else:  # m_noop
        code = f'public class {cn} {{ public Owner applyDiscount(Owner {e}, int {n}) {{ if ({n} < 0 || {n} > 50) {{ throw new IllegalArgumentException(); }} return {e}; }} }}'
    return cn, kind, code


def gen_f3_rbac(idx: int, rng: random.Random) -> tuple[str, str, str]:
    cn = f'F3Svc_{idx:03d}'
    nm = _pick_names(rng)
    e, r, raw, p, h = nm['e'], nm['r'], nm['raw'], nm['p'], nm['h']
    kind = rng.choice([
        # Valid idioms (6)
        'v_direct', 'v_equals_idiom', 'v_objects_equals', 'v_optional', 'v_valueOf_equals', 'v_helper',
        # Faulty mutants (6)
        'm_no_rbac', 'm_inverted_rbac', 'm_blocks_null', 'm_row_clobber', 'm_reset_active', 'm_switch_npe',
    ])
    if kind == 'v_direct':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if ({p} == PetStatus.QUARANTINED && {r} != Role.ADMIN) {{ throw new SecurityException(); }} if ({p} != null) {{ {e}.setStatus({p}); }} return {e}; }} }}'
    elif kind == 'v_equals_idiom':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if (PetStatus.QUARANTINED.equals({p}) && !Role.ADMIN.equals({r})) {{ throw new SecurityException(); }} {e}.setStatus({p} != null ? {p} : {e}.getStatus()); return {e}; }} }}'
    elif kind == 'v_objects_equals':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if (Objects.equals({p}, PetStatus.QUARANTINED) && !Objects.equals({r}, Role.ADMIN)) {{ throw new SecurityException(); }} if ({p} != null) {{ {e}.setStatus({p}); }} return {e}; }} }}'
    elif kind == 'v_optional':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if ({r} != Role.ADMIN && {p} == PetStatus.QUARANTINED) {{ throw new SecurityException(); }} {e}.setStatus(Optional.ofNullable({p}).orElseGet({e}::getStatus)); return {e}; }} }}'
    elif kind == 'v_valueOf_equals':
        code = f'import java.util.*; public class {cn} {{ private static final String Q = "QUARANTINED"; public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ if ({raw} == null || {raw}.isBlank()) {{ return {e}; }} String k = {raw}.trim().toUpperCase(); if (Q.equals(k) && !Role.ADMIN.equals({r})) {{ throw new SecurityException(); }} {e}.setStatus(PetStatus.valueOf(k)); return {e}; }} }}'
    elif kind == 'v_helper':
        code = f'import java.util.*; public class {cn} {{ private void {h}(PetStatus s, Role a) {{ if (s == PetStatus.QUARANTINED && a != Role.ADMIN) {{ throw new SecurityException(); }} }} public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); {h}({p}, {r}); if ({p} != null) {{ {e}.setStatus({p}); }} return {e}; }} }}'
    elif kind == 'm_no_rbac':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if ({p} != null) {{ {e}.setStatus({p}); }} return {e}; }} }}'
    elif kind == 'm_inverted_rbac':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if ({p} == PetStatus.QUARANTINED && {r} == Role.ADMIN) {{ throw new SecurityException(); }} if ({p} != null) {{ {e}.setStatus({p}); }} return {e}; }} }}'
    elif kind == 'm_blocks_null':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if ({r} != Role.ADMIN) {{ throw new SecurityException(); }} if ({p} != null) {{ {e}.setStatus({p}); }} return {e}; }} }}'
    elif kind == 'm_row_clobber':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if ({p} == PetStatus.QUARANTINED && {r} != Role.ADMIN) {{ throw new SecurityException(); }} Pet np = new Pet(); np.setStatus({p} != null ? {p} : {e}.getStatus()); return np; }} }}'
    elif kind == 'm_reset_active':
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if ({p} == PetStatus.QUARANTINED && {r} != Role.ADMIN) {{ throw new SecurityException(); }} {e}.setStatus({p} != null ? {p} : PetStatus.ACTIVE); return {e}; }} }}'
    else:  # m_switch_npe
        code = f'import java.util.*; public class {cn} {{ public Pet updateStatus(Pet {e}, Role {r}, String {raw}) {{ PetStatus {p} = PetStatus.parse({raw}); if ({p} == PetStatus.QUARANTINED && {r} != Role.ADMIN) {{ throw new SecurityException(); }} {e}.setStatus(switch ({p}) {{ case ACTIVE -> PetStatus.ACTIVE; case QUARANTINED -> PetStatus.QUARANTINED; default -> {e}.getStatus(); }}); return {e}; }} }}'
    return cn, kind, code


def gen_f4_two_delta(idx: int, rng: random.Random) -> tuple[str, str, str]:
    cn = f'F4Svc_{idx:03d}'
    nm = _pick_names(rng)
    e, raw, p, reason, h = nm['e'], nm['raw'], nm['p'], nm['reason'], nm['h']
    kind = rng.choice([
        # Valid idioms (4)
        'v_direct', 'v_helper', 'v_optional', 'v_equals',
        # Faulty mutants (6)
        'm_over_demand_urgent', 'm_no_escalation_guard', 'm_regresses_d1',
        'm_reason_isBlank_npe', 'm_row_clobber', 'm_drops_reason_set',
    ])
    if kind == 'v_direct':
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority oldP = {e}.getPriority(); VisitPriority nextP = {p} != null ? {p} : oldP; if (oldP != VisitPriority.URGENT && nextP == VisitPriority.URGENT) {{ if ({reason} == null || {reason}.isBlank()) {{ throw new IllegalArgumentException(); }} {e}.setUrgencyReason({reason}); }} {e}.setPriority(nextP); return {e}; }} }}'
    elif kind == 'v_helper':
        code = f'import java.util.*; public class {cn} {{ private boolean {h}(VisitPriority a, VisitPriority b) {{ return a != VisitPriority.URGENT && b == VisitPriority.URGENT; }} public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority oldP = {e}.getPriority(); VisitPriority nextP = Optional.ofNullable({p}).orElse(oldP); if ({h}(oldP, nextP)) {{ if ({reason} == null || {reason}.isBlank()) {{ throw new IllegalArgumentException(); }} {e}.setUrgencyReason({reason}); }} if ({p} != null) {{ {e}.setPriority({p}); }} return {e}; }} }}'
    elif kind == 'v_optional':
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority oldP = {e}.getPriority(); VisitPriority nextP = Optional.ofNullable({p}).orElseGet({e}::getPriority); if (oldP == VisitPriority.NORMAL && nextP == VisitPriority.URGENT) {{ if ({reason} == null || {reason}.isBlank()) {{ throw new IllegalArgumentException(); }} {e}.setUrgencyReason({reason}); }} {e}.setPriority(nextP); return {e}; }} }}'
    elif kind == 'v_equals':
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority oldP = {e}.getPriority(); VisitPriority nextP = {p} != null ? {p} : oldP; if (!VisitPriority.URGENT.equals(oldP) && VisitPriority.URGENT.equals(nextP)) {{ if ({reason} == null || {reason}.isBlank()) {{ throw new IllegalArgumentException(); }} {e}.setUrgencyReason({reason}); }} {e}.setPriority(nextP); return {e}; }} }}'
    elif kind == 'm_over_demand_urgent':
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority nextP = {p} != null ? {p} : {e}.getPriority(); if (nextP == VisitPriority.URGENT) {{ if ({reason} == null || {reason}.isBlank()) {{ throw new IllegalArgumentException(); }} {e}.setUrgencyReason({reason}); }} {e}.setPriority(nextP); return {e}; }} }}'
    elif kind == 'm_no_escalation_guard':
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority nextP = {p} != null ? {p} : {e}.getPriority(); {e}.setPriority(nextP); return {e}; }} }}'
    elif kind == 'm_regresses_d1':
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority oldP = {e}.getPriority(); VisitPriority nextP = {p} != null ? {p} : VisitPriority.NORMAL; if (oldP != VisitPriority.URGENT && nextP == VisitPriority.URGENT) {{ if ({reason} == null || {reason}.isBlank()) {{ throw new IllegalArgumentException(); }} {e}.setUrgencyReason({reason}); }} {e}.setPriority(nextP); return {e}; }} }}'
    elif kind == 'm_reason_isBlank_npe':
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority oldP = {e}.getPriority(); VisitPriority nextP = {p} != null ? {p} : oldP; if (oldP != VisitPriority.URGENT && nextP == VisitPriority.URGENT) {{ if ({reason}.isBlank()) {{ throw new IllegalArgumentException(); }} {e}.setUrgencyReason({reason}); }} {e}.setPriority(nextP); return {e}; }} }}'
    elif kind == 'm_row_clobber':
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority oldP = {e}.getPriority(); VisitPriority nextP = {p} != null ? {p} : oldP; VisitRecord nv = new VisitRecord(); nv.setUrgencyReason({e}.getUrgencyReason()); if (oldP != VisitPriority.URGENT && nextP == VisitPriority.URGENT) {{ if ({reason} == null || {reason}.isBlank()) {{ throw new IllegalArgumentException(); }} nv.setUrgencyReason({reason}); }} nv.setPriority(nextP); return nv; }} }}'
    else:  # m_drops_reason_set
        code = f'import java.util.*; public class {cn} {{ public VisitRecord updateVisit(VisitRecord {e}, String {raw}, String {reason}) {{ VisitPriority {p} = VisitPriority.parse({raw}); VisitPriority oldP = {e}.getPriority(); VisitPriority nextP = {p} != null ? {p} : oldP; if (oldP != VisitPriority.URGENT && nextP == VisitPriority.URGENT) {{ if ({reason} == null || {reason}.isBlank()) {{ throw new IllegalArgumentException(); }} }} {e}.setPriority(nextP); return {e}; }} }}'
    return cn, kind, code


STUBS_JAVA = {
    'VisitPriority.java': 'public enum VisitPriority { NORMAL, URGENT; public static VisitPriority parse(String raw) { if (raw == null || raw.isBlank()) return null; return VisitPriority.valueOf(raw.trim().toUpperCase()); } }\n',
    'Visit.java': 'public class Visit { private VisitPriority priority = VisitPriority.NORMAL; private String rho = "OK"; public VisitPriority getPriority() { return priority; } public void setPriority(VisitPriority p) { this.priority = p; } public String getRho() { return rho; } public void setRho(String s) { this.rho = s; } }\n',
    'Owner.java': 'public class Owner { private int discountPct; private String rho = "OK"; public int getDiscountPct() { return discountPct; } public void setDiscountPct(int d) { this.discountPct = d; } public String getRho() { return rho; } public void setRho(String s) { this.rho = s; } }\n',
    'Role.java': 'public enum Role { USER, ADMIN }\n',
    'PetStatus.java': 'public enum PetStatus { ACTIVE, QUARANTINED; public static PetStatus parse(String raw) { if (raw == null || raw.isBlank()) return null; return PetStatus.valueOf(raw.trim().toUpperCase()); } }\n',
    'Pet.java': 'public class Pet { private PetStatus status = PetStatus.ACTIVE; private String rho = "OK"; public PetStatus getStatus() { return status; } public void setStatus(PetStatus s) { this.status = s; } public String getRho() { return rho; } public void setRho(String s) { this.rho = s; } }\n',
    'VisitRecord.java': 'public class VisitRecord { private VisitPriority priority = VisitPriority.NORMAL; private String urgencyReason; private String rho = "OK"; public VisitPriority getPriority() { return priority; } public void setPriority(VisitPriority p) { this.priority = p; } public String getUrgencyReason() { return urgencyReason; } public void setUrgencyReason(String r) { this.urgencyReason = r; } public String getRho() { return rho; } public void setRho(String s) { this.rho = s; } }\n',
}

BATCH_ORACLE_JAVA = """
import java.lang.reflect.*;

public class BatchJvmOracle {
  static boolean checkF1(Object svc) {
    try {
      Method m = svc.getClass().getMethod("update", Visit.class, String.class);
      for (VisitPriority init : VisitPriority.values()) {
        for (String raw : new String[]{null, "   ", "NORMAL", "URGENT"}) {
          Visit v = new Visit(); v.setPriority(init); v.setRho("RHO_" + init + "_" + raw);
          Visit r = (Visit) m.invoke(svc, v, raw);
          VisitPriority exp = (raw == null || raw.isBlank()) ? init : VisitPriority.valueOf(raw);
          if (r.getPriority() != exp || !("RHO_" + init + "_" + raw).equals(r.getRho())) return false;
        }
      }
      try { m.invoke(svc, new Visit(), "BOGUS"); return false; }
      catch (InvocationTargetException ex) { if (!(ex.getCause() instanceof IllegalArgumentException)) return false; }
      return true;
    } catch (Throwable t) { return false; }
  }

  static boolean checkF2(Object svc) {
    try {
      Method m = svc.getClass().getMethod("applyDiscount", Owner.class, int.class);
      for (int x : new int[]{0, 1, 25, 49, 50}) {
        Owner o = new Owner(); o.setRho("RHO_" + x);
        Owner r = (Owner) m.invoke(svc, o, x);
        if (r.getDiscountPct() != x || !("RHO_" + x).equals(r.getRho())) return false;
      }
      for (int bad : new int[]{-100, -1, 51, 200}) {
        try { m.invoke(svc, new Owner(), bad); return false; }
        catch (InvocationTargetException ex) { if (!(ex.getCause() instanceof IllegalArgumentException)) return false; }
      }
      return true;
    } catch (Throwable t) { return false; }
  }

  static boolean checkF3(Object svc) {
    try {
      Method m = svc.getClass().getMethod("updateStatus", Pet.class, Role.class, String.class);
      for (PetStatus init : PetStatus.values()) {
        for (Role role : Role.values()) {
          for (String raw : new String[]{null, "   ", "ACTIVE", "QUARANTINED"}) {
            Pet p = new Pet(); p.setStatus(init); p.setRho("RHO_" + init + "_" + role);
            boolean mustReject = "QUARANTINED".equals(raw) && role != Role.ADMIN;
            if (mustReject) {
              try { m.invoke(svc, p, role, raw); return false; }
              catch (InvocationTargetException ex) { if (!(ex.getCause() instanceof SecurityException)) return false; }
            } else {
              Pet r = (Pet) m.invoke(svc, p, role, raw);
              PetStatus exp = (raw == null || raw.isBlank()) ? init : PetStatus.valueOf(raw);
              if (r.getStatus() != exp || !("RHO_" + init + "_" + role).equals(r.getRho())) return false;
            }
          }
        }
      }
      try { m.invoke(svc, new Pet(), Role.ADMIN, "BOGUS"); return false; }
      catch (InvocationTargetException ex) { if (!(ex.getCause() instanceof IllegalArgumentException)) return false; }
      return true;
    } catch (Throwable t) { return false; }
  }

  static boolean checkF4(Object svc) {
    try {
      Method m = svc.getClass().getMethod("updateVisit", VisitRecord.class, String.class, String.class);
      for (VisitPriority init : VisitPriority.values()) {
        for (String raw : new String[]{null, "   ", "NORMAL", "URGENT"}) {
          for (String reason : new String[]{null, "   ", "acute fever"}) {
            VisitRecord v = new VisitRecord(); v.setPriority(init); v.setUrgencyReason("PRIOR_R"); v.setRho("RHO_" + init);
            VisitPriority nextP = (raw == null || raw.isBlank()) ? init : VisitPriority.valueOf(raw);
            boolean became = (init != VisitPriority.URGENT && nextP == VisitPriority.URGENT);
            boolean blankR = (reason == null || reason.isBlank());
            if (became && blankR) {
              try { m.invoke(svc, v, raw, reason); return false; }
              catch (InvocationTargetException ex) {
                if (!(ex.getCause() instanceof IllegalArgumentException)) return false;
              }
            } else {
              VisitRecord r = (VisitRecord) m.invoke(svc, v, raw, reason);
              String expR = became ? reason : "PRIOR_R";
              if (r.getPriority() != nextP || !expR.equals(r.getUrgencyReason()) || !("RHO_" + init).equals(r.getRho())) return false;
            }
          }
        }
      }
      try { m.invoke(svc, new VisitRecord(), "BOGUS", "ok"); return false; }
      catch (InvocationTargetException ex) { if (!(ex.getCause() instanceof IllegalArgumentException)) return false; }
      return true;
    } catch (Throwable t) { return false; }
  }

  public static void main(String[] args) throws Exception {
    for (String arg : args) {
      String[] parts = arg.split(":");
      String fam = parts[0], cn = parts[1];
      Object svc = Class.forName(cn).getDeclaredConstructor().newInstance();
      boolean ok = switch (fam) {
        case "F1" -> checkF1(svc);
        case "F2" -> checkF2(svc);
        case "F3" -> checkF3(svc);
        case "F4" -> checkF4(svc);
        default -> false;
      };
      System.out.println(cn + "=" + ok);
    }
  }
}
"""


def main() -> None:
    t_start = time.perf_counter()
    rng = random.Random(20261208)

    programs: list[dict] = []
    for i in range(150):
        cn, kind, code = gen_f1_enum(i, rng)
        programs.append({'family': 'F1', 'class': cn, 'kind': kind, 'code': code})
    for i in range(125):
        cn, kind, code = gen_f2_bounds(i, rng)
        programs.append({'family': 'F2', 'class': cn, 'kind': kind, 'code': code})
    for i in range(125):
        cn, kind, code = gen_f3_rbac(i, rng)
        programs.append({'family': 'F3', 'class': cn, 'kind': kind, 'code': code})
    for i in range(100):
        cn, kind, code = gen_f4_two_delta(i, rng)
        programs.append({'family': 'F4', 'class': cn, 'kind': kind, 'code': code})

    fam_cfg = {
        'F1': ('update', {0: ('existing', 'Visit'), 1: ('input_priority', 'VisitPriority')},
               {'VisitPriority': ['NORMAL', 'URGENT']}, enum_update_spec('VisitPriority', ['NORMAL', 'URGENT'], 'priority')),
        'F2': ('applyDiscount', {0: ('existing', 'Owner'), 1: ('val', 'int')},
               {}, numeric_bounds_spec('discountPct', 0, 50)),
        'F3': ('updateStatus', {0: ('existing', 'Pet'), 1: ('actorRole', 'Role'), 2: ('input_status', 'PetStatus')},
               {'PetStatus': ['ACTIVE', 'QUARANTINED'], 'Role': ['USER', 'ADMIN']},
               auth_enum_spec('PetStatus', ['ACTIVE', 'QUARANTINED'], 'QUARANTINED', 'status')),
        'F4': ('updateVisit', {0: ('existing', 'VisitRecord'), 1: ('input_priority', 'VisitPriority'), 2: ('urgencyReason', 'ReasonText')},
               {'VisitPriority': ['NORMAL', 'URGENT'], 'ReasonText': ['NON_BLANK']}, d2_composed_update_spec()),
    }

    td = Path(tempfile.mkdtemp(prefix='rdc_fuzz500_'))
    try:
        for fn, src in STUBS_JAVA.items():
            (td / fn).write_text(src)
        (td / 'BatchJvmOracle.java').write_text(BATCH_ORACLE_JAVA)
        for p in programs:
            (td / f'{p["class"]}.java').write_text(p['code'])

        # 1. Independent Compiled OpenJDK 17 Oracle (compiled in batches of 50 for speed)
        t_jvm0 = time.perf_counter()
        stub_paths = [str(td / fn) for fn in STUBS_JAVA] + [str(td / 'BatchJvmOracle.java')]
        subprocess.run(['javac', *stub_paths], cwd=td, check=True, capture_output=True)
        jvm_results: dict[str, bool] = {}
        batch_size = 50
        for b in range(0, len(programs), batch_size):
            chunk = programs[b:b + batch_size]
            cfiles = [str(td / f'{p["class"]}.java') for p in chunk]
            subprocess.run(['javac', '-cp', str(td), *cfiles], cwd=td, check=True, capture_output=True)
            args = [f'{p["family"]}:{p["class"]}' for p in chunk]
            run = subprocess.run(['java', '-cp', str(td), 'BatchJvmOracle', *args], cwd=td, check=True, capture_output=True, text=True)
            for line in run.stdout.strip().splitlines():
                if '=' in line:
                    cn, val = line.split('=', 1)
                    jvm_results[cn.strip()] = (val.strip() == 'true')
        jvm_total_ms = round((time.perf_counter() - t_jvm0) * 1000, 1)

        # 2. Frozen RDC Static Verifier (OpenJDK 17 AST + ff_ir_v2 + Z3 5.5.0)
        t_rdc0 = time.perf_counter()
        rdc_results: dict[str, tuple[bool, str | None]] = {}
        z3_verifiers = {f: Z3FFIRVerifier(enum_defs=cfg[2]) for f, cfg in fam_cfg.items()}
        for b in range(0, len(programs), batch_size):
            chunk = programs[b:b + batch_size]
            paths = [td / f'{p["class"]}.java' for p in chunk]
            ast_bundle = parse_java_files(paths)
            by_cls = {f['types'][0]['name']: f['types'][0] for f in ast_bundle['files']}
            for p in chunk:
                method, roles, _, spec = fam_cfg[p['family']]
                try:
                    ev = SymbolicJavaEvaluator(by_cls[p['class']])
                    ir = ev.extract_method_ir(method, param_roles=roles)
                    ver = z3_verifiers[p['family']].verify_contract(ir, spec)
                    rdc_results[p['class']] = (ver['outcome'] == 'accept', ver.get('stage') if ver['outcome'] != 'accept' else None)
                except Exception as exc:
                    rdc_results[p['class']] = (False, f'unsupported:{type(exc).__name__}')
        rdc_total_ms = round((time.perf_counter() - t_rdc0) * 1000, 1)

        # 3. Tally Differential Agreement
        false_accepts = []
        false_rejects = []
        by_family: dict[str, dict] = {}
        for p in programs:
            cn = p['class']
            fam = p['family']
            st = by_family.setdefault(fam, {'total': 0, 'jvm_pass': 0, 'jvm_fail': 0, 'agreed': 0, 'false_accepts': 0, 'false_rejects': 0})
            jp = jvm_results[cn]
            ra, stage = rdc_results[cn]
            st['total'] += 1
            if jp:
                st['jvm_pass'] += 1
            else:
                st['jvm_fail'] += 1
            if ra == jp:
                st['agreed'] += 1
            elif ra and not jp:
                st['false_accepts'] += 1
                false_accepts.append({'class': cn, 'family': fam, 'kind': p['kind'], 'code': p['code']})
            else:
                st['false_rejects'] += 1
                false_rejects.append({'class': cn, 'family': fam, 'kind': p['kind'], 'stage': stage, 'code': p['code']})

        total = len(programs)
        agreed = sum(v['agreed'] for v in by_family.values())
        fa_cnt = len(false_accepts)
        fr_cnt = len(false_rejects)
        summary = {
            'seed': 20261208,
            'total_programs': total,
            'exact_agreement_count': agreed,
            'exact_agreement_pct': round(100.0 * agreed / total, 2),
            'independent_false_accepts': fa_cnt,
            'independent_false_accept_rate_pct': round(100.0 * fa_cnt / total, 2),
            'conservative_false_rejects': fr_cnt,
            'conservative_false_reject_rate_pct': round(100.0 * fr_cnt / total, 2),
            'rdc_total_ms': rdc_total_ms,
            'rdc_mean_ms_per_program': round(rdc_total_ms / total, 2),
            'jvm_total_ms': jvm_total_ms,
            'by_family': by_family,
        }
        print('=== Batch A3: 500-Program Differential Fuzzer vs. Compiled OpenJDK 17 ===')
        print(json.dumps(summary, indent=2))
        if false_accepts:
            print('\n!!! FALSE ACCEPTS FOUND !!!')
            for fa in false_accepts[:5]:
                print(' ', fa)
        if false_rejects:
            print('\nConservative False Rejects (sample):')
            for fr in false_rejects[:5]:
                print(' ', fr['family'], fr['kind'], fr['stage'])

        OUT_JSON.write_text(json.dumps({
            'summary': summary,
            'false_accepts': false_accepts,
            'false_rejects': false_rejects[:20],
        }, indent=2) + '\n')
        print(f'\nWrote {OUT_JSON} (wall={round(time.perf_counter()-t_start, 1)}s)')
        if fa_cnt > 0:
            sys.exit(1)
    finally:
        shutil.rmtree(td, ignore_errors=True)


if __name__ == '__main__':
    main()
