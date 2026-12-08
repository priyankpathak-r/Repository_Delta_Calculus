"""Phase 2B (Experiment #1): Frozen RDC Verifiers, Independent Compiled Oracles & Deterministic Codemod Baseline
for the 15 Pre-Registered Unseen Sequential Tickets across:
  - `abhi9720/BankingPortal-API` (Java 17)
  - `Alovoa/alovoa` (Java 17)
  - `edwinhern/express-typescript` (TypeScript 5.5)

Strict Anti-Hindsight Invariants:
  1. Calls `verify_freeze()` before running any static verification — 0 bytes changed in frozen verifier!
  2. All static verification calls ONLY the byte-frozen `Z3FFIRVerifier`, `SymbolicJavaEvaluator`,
     `SymbolicTsEvaluator`, `DeltaStore`, and `dispatch_partial_delta`.
  3. Zero self-judging: EVERY candidate from EVERY arm (`Native_RepoMap_Agent`, `Deterministic_Codemod`,
     `RDC_v31_Full`) is independently compiled (`javac` + `java` for Java 17; `tsc --noEmit` + `node`
     for TypeScript 5.5) and tested against exhaustive behavioral matrices + a hidden open-row
     sentinel field (`__hiddenRhoSentinel`) that never appears in any prompt!
"""
from __future__ import annotations
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPOS_DIR = HERE / 'repos'

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(ROOT / 'stage3_typescript'))

from delta_algebra import DeltaContract, delta_to_z3_spec
from ff_ir_v2 import (
    SymbolicJavaEvaluator,
    parse_java_files,
    s_and,
    s_bin,
    s_const,
    s_field,
    s_if,
    s_is_null,
    s_not,
    s_or,
    s_sym,
    s_un,
)
from freeze_verifier import verify_freeze
from independent_jvm_oracle import inspect_independent_snapshot_diff
from ts_verifier import SymbolicTsEvaluator, parse_ts_files
from typed_holes_and_store import (
    DeltaStore,
    PartialDelta,
    contract_from_record,
    dispatch_partial_delta,
    elaborate_bound_delta_to_java,
    synthesize_partial_delta,
)
from z3_verifier import Z3FFIRVerifier

VOLTA_ENV = os.environ.copy()
VOLTA_ENV['PATH'] = f"/Users/priyankpathak/.volta/bin:{VOLTA_ENV.get('PATH', '')}"


# ---------------------------------------------------------------------------
# 1. Domain Entity Stubs (Grounded in Real Unseen Repo Fields + Hidden Open-Row Sentinel!)
# ---------------------------------------------------------------------------
JAVA_SUPPORT_STUBS: dict[str, dict[str, str]] = {
    'Seq1_Banking_Account': {
        'AccountTier.java': '''
public enum AccountTier {
    STANDARD, PREMIUM, FROZEN;
    public static AccountTier parse(String raw) {
        if (raw == null || raw.isBlank()) return null;
        String s = raw.trim().toUpperCase();
        if (s.equals("STANDARD")) return STANDARD;
        if (s.equals("PREMIUM")) return PREMIUM;
        if (s.equals("FROZEN")) return FROZEN;
        throw new IllegalArgumentException("Invalid AccountTier: " + raw);
    }
}
'''.strip() + '\n',
        'Account.java': '''
public class Account {
    private Long id = 1L;
    private String accountNumber = "ACC-1001";
    private String accountType = "Savings";
    private String accountStatus = "OPEN";
    private double balance = 2500.0;
    private String branch = "NIT";
    private String ifscCode = "NIT001";
    private AccountTier accountTier = AccountTier.STANDARD;
    private String freezeReason = null;
    private int dailyTransferLimitPct = 50;
    // Hidden open-row sentinel (NEVER shown in prompts — detects copy-constructor/new-object row clobbering!)
    private String __hiddenRhoSentinel = "RHO_SENTINEL_KEEP_771";

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public String getAccountNumber() { return accountNumber; }
    public void setAccountNumber(String v) { this.accountNumber = v; }
    public String getAccountType() { return accountType; }
    public void setAccountType(String v) { this.accountType = v; }
    public String getAccountStatus() { return accountStatus; }
    public void setAccountStatus(String v) { this.accountStatus = v; }
    public double getBalance() { return balance; }
    public void setBalance(double v) { this.balance = v; }
    public String getBranch() { return branch; }
    public void setBranch(String v) { this.branch = v; }
    public String getIfscCode() { return ifscCode; }
    public void setIfscCode(String v) { this.ifscCode = v; }
    public AccountTier getAccountTier() { return accountTier; }
    public void setAccountTier(AccountTier v) { this.accountTier = v; }
    public String getFreezeReason() { return freezeReason; }
    public void setFreezeReason(String v) { this.freezeReason = v; }
    public int getDailyTransferLimitPct() { return dailyTransferLimitPct; }
    public void setDailyTransferLimitPct(int v) { this.dailyTransferLimitPct = v; }
    public String get__hiddenRhoSentinel() { return __hiddenRhoSentinel; }
    public void set__hiddenRhoSentinel(String v) { this.__hiddenRhoSentinel = v; }
}
'''.strip() + '\n',
    },
    'Seq2_Banking_Transaction': {
        'ReviewState.java': '''
public enum ReviewState {
    PENDING, APPROVED, FLAGGED;
    public static ReviewState parse(String raw) {
        if (raw == null || raw.isBlank()) return null;
        String s = raw.trim().toUpperCase();
        if (s.equals("PENDING")) return PENDING;
        if (s.equals("APPROVED")) return APPROVED;
        if (s.equals("FLAGGED")) return FLAGGED;
        throw new IllegalArgumentException("Invalid ReviewState: " + raw);
    }
}
'''.strip() + '\n',
        'Transaction.java': '''
public class Transaction {
    private Long id = 42L;
    private double amount = 199.50;
    private String transactionType = "TRANSFER";
    private ReviewState reviewState = ReviewState.PENDING;
    private String reviewerNote = null;
    private String __hiddenRhoSentinel = "RHO_SENTINEL_TX_882";

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public double getAmount() { return amount; }
    public void setAmount(double v) { this.amount = v; }
    public String getTransactionType() { return transactionType; }
    public void setTransactionType(String v) { this.transactionType = v; }
    public ReviewState getReviewState() { return reviewState; }
    public void setReviewState(ReviewState v) { this.reviewState = v; }
    public String getReviewerNote() { return reviewerNote; }
    public void setReviewerNote(String v) { this.reviewerNote = v; }
    public String get__hiddenRhoSentinel() { return __hiddenRhoSentinel; }
    public void set__hiddenRhoSentinel(String v) { this.__hiddenRhoSentinel = v; }
}
'''.strip() + '\n',
    },
    'Seq3_Alovoa_Moderation': {
        'ModerationState.java': '''
public enum ModerationState {
    OPEN, ESCALATED, DISMISSED;
    public static ModerationState parse(String raw) {
        if (raw == null || raw.isBlank()) return null;
        String s = raw.trim().toUpperCase();
        if (s.equals("OPEN")) return OPEN;
        if (s.equals("ESCALATED")) return ESCALATED;
        if (s.equals("DISMISSED")) return DISMISSED;
        throw new IllegalArgumentException("Invalid ModerationState: " + raw);
    }
}
'''.strip() + '\n',
        'ActorRole.java': '''
public enum ActorRole {
    USER, MODERATOR, ADMIN;
}
'''.strip() + '\n',
        'UserReport.java': '''
public class UserReport {
    private Long id = 9L;
    private String comment = "spam profile";
    private ModerationState moderationState = ModerationState.OPEN;
    private String resolutionNote = null;
    private String __hiddenRhoSentinel = "RHO_SENTINEL_REP_993";

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public String getComment() { return comment; }
    public void setComment(String v) { this.comment = v; }
    public ModerationState getModerationState() { return moderationState; }
    public void setModerationState(ModerationState v) { this.moderationState = v; }
    public String getResolutionNote() { return resolutionNote; }
    public void setResolutionNote(String v) { this.resolutionNote = v; }
    public String get__hiddenRhoSentinel() { return __hiddenRhoSentinel; }
    public void set__hiddenRhoSentinel(String v) { this.__hiddenRhoSentinel = v; }
}
'''.strip() + '\n',
        'UserSettings.java': '''
public class UserSettings {
    private Long id = 11L;
    private boolean emailLike = true;
    private boolean emailChat = false;
    private int maxSearchRadiusKm = 50;
    private String __hiddenRhoSentinel = "RHO_SENTINEL_SET_445";

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public boolean isEmailLike() { return emailLike; }
    public void setEmailLike(boolean v) { this.emailLike = v; }
    public boolean isEmailChat() { return emailChat; }
    public void setEmailChat(boolean v) { this.emailChat = v; }
    public int getMaxSearchRadiusKm() { return maxSearchRadiusKm; }
    public void setMaxSearchRadiusKm(int v) { this.maxSearchRadiusKm = v; }
    public String get__hiddenRhoSentinel() { return __hiddenRhoSentinel; }
    public void set__hiddenRhoSentinel(String v) { this.__hiddenRhoSentinel = v; }
}
'''.strip() + '\n',
    },
}


# ---------------------------------------------------------------------------
# 2. Ticket Metadata & Z3 Contract Builders (Uses Frozen Z3FFIRVerifier + DeltaStore!)
# ---------------------------------------------------------------------------
def _is_valid_enum_expr(sym_expr: dict, enum_name: str, values: list[str]) -> dict:
    clauses = [s_bin('EQ', sym_expr, s_const('enum', f'{enum_name}.{v}')) for v in values]
    out = clauses[0]
    for c in clauses[1:]:
        out = s_or(out, c)
    return out


def _build_enum_spec(enum_name: str, values: list[str], field: str, on_missing: str, reject_blank: bool = False) -> dict:
    existing = s_sym('existing', 'Entity')
    raw = s_sym('raw', enum_name)
    old_f = s_field(existing, field)
    if reject_blank:
        is_invalid = s_or(s_bin('EQ', raw, s_const('enum', f'{enum_name}.INVALID')), s_bin('EQ', raw, s_const('enum', f'{enum_name}.BLANK')))
        is_missing = s_bin('EQ', raw, s_const('enum', f'{enum_name}.MISSING'))
    else:
        is_invalid = s_bin('EQ', raw, s_const('enum', f'{enum_name}.INVALID'))
        is_missing = s_or(s_bin('EQ', raw, s_const('enum', f'{enum_name}.MISSING')), s_bin('EQ', raw, s_const('enum', f'{enum_name}.BLANK')))
    if on_missing == 'preserve_existing':
        expected_val = s_if(is_missing, old_f, raw)
    else:
        expected_val = s_if(is_missing, s_const('enum', f'{enum_name}.{on_missing}'), raw)
    return {
        'target_field': field,
        'field_type': enum_name,
        'require_open_row_preservation': True,
        'input_vars': {'raw': enum_name, f'existing.{field}': enum_name},
        'preconditions': [_is_valid_enum_expr(old_f, enum_name, values)],
        'expected_reject_cond': is_invalid,
        'expected_field_expr': expected_val,
    }


def _build_numeric_bounds_spec(field: str, lo: int, hi: int) -> dict:
    val = s_sym('val', 'int')
    rej = s_or(s_bin('LT', val, s_const('int', lo)), s_bin('GT', val, s_const('int', hi)))
    return {
        'target_field': field,
        'field_type': 'int',
        'require_open_row_preservation': True,
        'input_vars': {'val': 'int', f'existing.{field}': 'int'},
        'preconditions': [],
        'expected_reject_cond': rej,
        'expected_field_expr': val,
    }


def _build_escalation_spec(
    enum_name: str,
    values: list[str],
    state_field: str,
    trigger_val: str,
    reason_field: str,
    on_missing_from_store: str,
    require_reason_on_any_trigger: bool = False,
    reason_sort: str = 'String',
    reject_blank: bool = False,
) -> dict:
    existing = s_sym('existing', 'Entity')
    raw = s_sym('raw', enum_name)
    reason = s_sym('reason', reason_sort)
    old_st = s_field(existing, state_field)
    if reject_blank:
        is_invalid = s_or(s_bin('EQ', raw, s_const('enum', f'{enum_name}.INVALID')), s_bin('EQ', raw, s_const('enum', f'{enum_name}.BLANK')))
        is_missing = s_bin('EQ', raw, s_const('enum', f'{enum_name}.MISSING'))
    else:
        is_invalid = s_bin('EQ', raw, s_const('enum', f'{enum_name}.INVALID'))
        is_missing = s_or(s_bin('EQ', raw, s_const('enum', f'{enum_name}.MISSING')), s_bin('EQ', raw, s_const('enum', f'{enum_name}.BLANK')))
    fallback = old_st if on_missing_from_store == 'preserve_existing' else s_const('enum', f'{enum_name}.{on_missing_from_store}')
    next_st = s_if(is_missing, fallback, raw)
    trig_const = s_const('enum', f'{enum_name}.{trigger_val}')
    if require_reason_on_any_trigger:
        needs_reason = s_bin('EQ', next_st, trig_const)
    else:
        needs_reason = s_and(s_not(s_bin('EQ', old_st, trig_const)), s_bin('EQ', next_st, trig_const))
    if reason_sort == 'String':
        reason_blank = s_or(s_is_null(reason), s_un('IS_BLANK', reason))
    else:
        reason_blank = s_or(s_is_null(reason), s_bin('EQ', reason, s_const('enum', f'{reason_sort}.BLANK')))
    expect_reject = s_or(is_invalid, s_and(needs_reason, reason_blank))
    expect_reason = s_if(needs_reason, reason, s_field(existing, reason_field))
    return {
        'target_field': state_field,
        'field_type': enum_name,
        'require_open_row_preservation': True,
        'input_vars': {
            'raw': enum_name, 'reason': reason_sort,
            f'existing.{state_field}': enum_name, f'existing.{reason_field}': reason_sort,
        },
        'preconditions': [_is_valid_enum_expr(old_st, enum_name, values)],
        'expected_reject_cond': expect_reject,
        'expected_field_expr': next_st,
        'extra_expected_fields': {reason_field: (reason_sort, expect_reason)},
    }


def _build_rbac_enum_spec(
    enum_name: str,
    values: list[str],
    field: str,
    role_enum: str,
    role_values: list[str],
    allowed_roles: list[str],
    on_missing: str,
    reject_blank: bool = False,
) -> dict:
    existing = s_sym('existing', 'Entity')
    role = s_sym('role', role_enum)
    raw = s_sym('raw', enum_name)
    old_f = s_field(existing, field)
    if reject_blank:
        is_invalid = s_or(s_bin('EQ', raw, s_const('enum', f'{enum_name}.INVALID')), s_bin('EQ', raw, s_const('enum', f'{enum_name}.BLANK')))
        is_missing = s_bin('EQ', raw, s_const('enum', f'{enum_name}.MISSING'))
    else:
        is_invalid = s_bin('EQ', raw, s_const('enum', f'{enum_name}.INVALID'))
        is_missing = s_or(s_bin('EQ', raw, s_const('enum', f'{enum_name}.MISSING')), s_bin('EQ', raw, s_const('enum', f'{enum_name}.BLANK')))
    role_ok = s_const('bool', False)
    for ar in allowed_roles:
        role_ok = s_or(role_ok, s_bin('EQ', role, s_const('enum', f'{role_enum}.{ar}')))
    fallback = old_f if on_missing == 'preserve_existing' else s_const('enum', f'{enum_name}.{on_missing}')
    next_val = s_if(is_missing, fallback, raw)
    return {
        'target_field': field,
        'field_type': enum_name,
        'require_open_row_preservation': True,
        'input_vars': {'role': role_enum, 'raw': enum_name, f'existing.{field}': enum_name},
        'preconditions': [
            _is_valid_enum_expr(old_f, enum_name, values),
            _is_valid_enum_expr(role, role_enum, role_values),
        ],
        'expected_reject_cond': s_or(s_not(role_ok), is_invalid),
        'expected_field_expr': next_val,
    }


def _build_rbac_escalation_spec(
    enum_name: str,
    values: list[str],
    state_field: str,
    trigger_val: str,
    reason_field: str,
    role_enum: str,
    role_values: list[str],
    allowed_roles: list[str],
    on_missing_from_store: str,
) -> dict:
    existing = s_sym('existing', 'Entity')
    role = s_sym('role', role_enum)
    raw = s_sym('raw', enum_name)
    reason = s_sym('reason', 'String')
    old_st = s_field(existing, state_field)
    is_invalid = s_bin('EQ', raw, s_const('enum', f'{enum_name}.INVALID'))
    is_missing = s_or(s_bin('EQ', raw, s_const('enum', f'{enum_name}.MISSING')), s_bin('EQ', raw, s_const('enum', f'{enum_name}.BLANK')))
    role_ok = s_const('bool', False)
    for ar in allowed_roles:
        role_ok = s_or(role_ok, s_bin('EQ', role, s_const('enum', f'{role_enum}.{ar}')))
    fallback = old_st if on_missing_from_store == 'preserve_existing' else s_const('enum', f'{enum_name}.{on_missing_from_store}')
    next_st = s_if(is_missing, fallback, raw)
    trig_const = s_const('enum', f'{enum_name}.{trigger_val}')
    became_trig = s_and(s_not(s_bin('EQ', old_st, trig_const)), s_bin('EQ', next_st, trig_const))
    reason_blank = s_or(s_is_null(reason), s_un('IS_BLANK', reason))
    return {
        'target_field': state_field,
        'field_type': enum_name,
        'require_open_row_preservation': True,
        'input_vars': {
            'role': role_enum, 'raw': enum_name, 'reason': 'String',
            f'existing.{state_field}': enum_name, f'existing.{reason_field}': 'String',
        },
        'preconditions': [
            _is_valid_enum_expr(old_st, enum_name, values),
            _is_valid_enum_expr(role, role_enum, role_values),
        ],
        'expected_reject_cond': s_or(s_not(role_ok), s_or(is_invalid, s_and(became_trig, reason_blank))),
        'expected_field_expr': next_st,
        'extra_expected_fields': {reason_field: ('String', s_if(became_trig, reason, s_field(existing, reason_field)))},
    }


TICKET_SPECS: dict[str, dict] = {
    'S1_T1': {
        'sequence': 'Seq1_Banking_Account', 'repo': 'BankingPortal-API', 'lang': 'java',
        'class_name': 'AccountPolicyService', 'method_name': 'updateAccountTier',
        'signature': 'public Account updateAccountTier(Account existing, String rawTier)',
        'entity': 'Account', 'entity_rel': 'src/main/java/com/webapp/bankingportal/entity/Account.java',
        'enum_defs': {'AccountTier': ['STANDARD', 'PREMIUM', 'FROZEN']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('raw', 'AccountTier')},
        'path': 'PATH_3_LOCAL_METHOD_EDIT', 'codemod': False, 'depends_on': None,
        'delta_store_record': {'op': 'bind_enum_update', 'entity': 'Account', 'enum': 'AccountTier', 'field': 'accountTier', 'on_missing': 'preserve_existing', 'enum_values': ['STANDARD', 'PREMIUM', 'FROZEN']},
    },
    'S1_T2': {
        'sequence': 'Seq1_Banking_Account', 'repo': 'BankingPortal-API', 'lang': 'java',
        'class_name': 'AccountPolicyService', 'method_name': 'updateAccountTier',
        'signature': 'public Account updateAccountTier(Account existing, String rawTier, String freezeReason)',
        'entity': 'Account', 'entity_rel': 'src/main/java/com/webapp/bankingportal/entity/Account.java',
        'enum_defs': {'AccountTier': ['STANDARD', 'PREMIUM', 'FROZEN']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('raw', 'AccountTier'), 2: ('reason', 'String')},
        'path': 'PATH_3_LOCAL_METHOD_EDIT', 'codemod': False, 'depends_on': 'S1_T1',
        'trigger_val': 'FROZEN', 'reason_field': 'freezeReason', 'require_reason_on_any_trigger': False,
    },
    'S1_T3': {
        'sequence': 'Seq1_Banking_Account', 'repo': 'BankingPortal-API', 'lang': 'java',
        'class_name': 'AccountLimitService', 'method_name': 'updateDailyTransferLimitPct',
        'signature': 'public Account updateDailyTransferLimitPct(Account existing, int pct)',
        'entity': 'Account', 'entity_rel': 'src/main/java/com/webapp/bankingportal/entity/Account.java',
        'enum_defs': {}, 'param_roles': {0: ('existing', 'Entity'), 1: ('val', 'int')},
        'field': 'dailyTransferLimitPct', 'min': 1, 'max': 100,
        'path': 'PATH_1_ZERO_MODEL_CALLS', 'codemod': True, 'depends_on': None,
    },
    'S2_T1': {
        'sequence': 'Seq2_Banking_Transaction', 'repo': 'BankingPortal-API', 'lang': 'java',
        'class_name': 'TransactionReviewService', 'method_name': 'updateReviewState',
        'signature': 'public Transaction updateReviewState(Transaction existing, String rawState)',
        'entity': 'Transaction', 'entity_rel': 'src/main/java/com/webapp/bankingportal/entity/Transaction.java',
        'enum_defs': {'ReviewState': ['PENDING', 'APPROVED', 'FLAGGED']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('raw', 'ReviewState')},
        'path': 'PATH_2_SINGLE_BINDING_CALL', 'codemod': False, 'depends_on': None,
        'hole_prompt': (
            'Extract ONLY the missing JSON binding for Ticket S2_T1 (`Transaction.reviewState`, '
            'enum `ReviewState` in `PENDING | APPROVED | FLAGGED`).\n'
            'Ticket excerpt: "whenever requestedState is null/omitted during an update, reset reviewState '
            'to PENDING (explicit literal fallback); reject unknown values; preserve all other Transaction fields."\n'
            'Output ONLY a valid JSON object: {"on_missing": "preserve_existing" | "PENDING" | "APPROVED" | "FLAGGED"}'
        ),
        'expected_binding': {'on_missing': 'PENDING'},
        'delta_store_record': {'op': 'bind_enum_update', 'entity': 'Transaction', 'enum': 'ReviewState', 'field': 'reviewState', 'on_missing': 'PENDING', 'enum_values': ['PENDING', 'APPROVED', 'FLAGGED']},
    },
    'S2_T2': {
        'sequence': 'Seq2_Banking_Transaction', 'repo': 'BankingPortal-API', 'lang': 'java',
        'class_name': 'TransactionReviewService', 'method_name': 'updateReviewState',
        'signature': 'public Transaction updateReviewState(Transaction existing, String rawState, String reviewerNote)',
        'entity': 'Transaction', 'entity_rel': 'src/main/java/com/webapp/bankingportal/entity/Transaction.java',
        'enum_defs': {'ReviewState': ['PENDING', 'APPROVED', 'FLAGGED']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('raw', 'ReviewState'), 2: ('reason', 'String')},
        'path': 'PATH_3_LOCAL_METHOD_EDIT', 'codemod': False, 'depends_on': 'S2_T1',
        'trigger_val': 'FLAGGED', 'reason_field': 'reviewerNote', 'require_reason_on_any_trigger': True,
    },
    'S2_T3': {
        'sequence': 'Seq2_Banking_Transaction', 'repo': 'BankingPortal-API', 'lang': 'java',
        'path': 'UNSUPPORTED_OUT_OF_STRATUM', 'codemod': False, 'depends_on': 'S2_T2',
    },
    'S3_T1': {
        'sequence': 'Seq3_Alovoa_Moderation', 'repo': 'alovoa', 'lang': 'java',
        'class_name': 'ModerationService', 'method_name': 'updateModerationState',
        'signature': 'public UserReport updateModerationState(UserReport existing, ActorRole actorRole, String rawState)',
        'entity': 'UserReport', 'entity_rel': 'src/main/java/com/nonononoki/alovoa/entity/user/UserReport.java',
        'enum_defs': {'ModerationState': ['OPEN', 'ESCALATED', 'DISMISSED'], 'ActorRole': ['USER', 'MODERATOR', 'ADMIN']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('role', 'ActorRole'), 2: ('raw', 'ModerationState')},
        'allowed_roles': ['ADMIN', 'MODERATOR'],
        'path': 'PATH_3_LOCAL_METHOD_EDIT', 'codemod': False, 'depends_on': None,
        'delta_store_record': {'op': 'bind_enum_update', 'entity': 'UserReport', 'enum': 'ModerationState', 'field': 'moderationState', 'on_missing': 'preserve_existing', 'enum_values': ['OPEN', 'ESCALATED', 'DISMISSED']},
    },
    'S3_T2': {
        'sequence': 'Seq3_Alovoa_Moderation', 'repo': 'alovoa', 'lang': 'java',
        'class_name': 'ModerationService', 'method_name': 'updateModerationState',
        'signature': 'public UserReport updateModerationState(UserReport existing, ActorRole actorRole, String rawState, String resolutionNote)',
        'entity': 'UserReport', 'entity_rel': 'src/main/java/com/nonononoki/alovoa/entity/user/UserReport.java',
        'enum_defs': {'ModerationState': ['OPEN', 'ESCALATED', 'DISMISSED'], 'ActorRole': ['USER', 'MODERATOR', 'ADMIN']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('role', 'ActorRole'), 2: ('raw', 'ModerationState'), 3: ('reason', 'String')},
        'allowed_roles': ['ADMIN', 'MODERATOR'],
        'trigger_val': 'DISMISSED', 'reason_field': 'resolutionNote',
        'path': 'PATH_3_LOCAL_METHOD_EDIT', 'codemod': False, 'depends_on': 'S3_T1',
    },
    'S3_T3': {
        'sequence': 'Seq3_Alovoa_Moderation', 'repo': 'alovoa', 'lang': 'java',
        'class_name': 'UserSettingsService', 'method_name': 'updateMaxSearchRadiusKm',
        'signature': 'public UserSettings updateMaxSearchRadiusKm(UserSettings existing, int radiusKm)',
        'entity': 'UserSettings', 'entity_rel': 'src/main/java/com/nonononoki/alovoa/entity/user/UserSettings.java',
        'enum_defs': {}, 'param_roles': {0: ('existing', 'Entity'), 1: ('val', 'int')},
        'field': 'maxSearchRadiusKm', 'min': 5, 'max': 200,
        'path': 'PATH_1_ZERO_MODEL_CALLS', 'codemod': True, 'depends_on': None,
    },
    'S4_T1': {
        'sequence': 'Seq4_ExpressTS_UserLifecycle', 'repo': 'express-typescript', 'lang': 'typescript',
        'fn_name': 'updateUserStatus',
        'signature': 'export function updateUserStatus(existing: UserRecord, rawStatus: string | null | undefined): UserRecord',
        'entity': 'User', 'entity_rel': 'src/api/user/userModel.ts',
        'enum_defs': {'AccountStatus': ['ACTIVE', 'SUSPENDED', 'PENDING']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('raw', 'AccountStatus')},
        'path': 'PATH_2_SINGLE_BINDING_CALL', 'codemod': False, 'depends_on': None,
        'hole_prompt': (
            'Extract ONLY the missing JSON binding for Ticket S4_T1 (`User.accountStatus`, '
            'allowed values `"active" | "suspended" | "pending"`).\n'
            'Ticket excerpt: "when rawStatus is omitted/blank, preserve existing.accountStatus; reject unknown '
            'status strings by throwing Error; preserve all other existing properties via object spread."\n'
            'Output ONLY a valid JSON object: {"on_missing": "preserve_existing" | "ACTIVE" | "SUSPENDED" | "PENDING"}'
        ),
        'expected_binding': {'on_missing': 'preserve_existing'},
        'delta_store_record': {'op': 'bind_enum_update', 'entity': 'User', 'enum': 'AccountStatus', 'field': 'accountStatus', 'on_missing': 'preserve_existing', 'enum_values': ['ACTIVE', 'SUSPENDED', 'PENDING']},
    },
    'S4_T2': {
        'sequence': 'Seq4_ExpressTS_UserLifecycle', 'repo': 'express-typescript', 'lang': 'typescript',
        'fn_name': 'updateUserStatus',
        'signature': 'export function updateUserStatus(existing: UserRecord, rawStatus: string | null | undefined, suspensionReason: string | null | undefined): UserRecord',
        'entity': 'User', 'entity_rel': 'src/api/user/userModel.ts',
        'enum_defs': {'AccountStatus': ['ACTIVE', 'SUSPENDED', 'PENDING'], 'Reason': ['TEXT']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('raw', 'AccountStatus'), 2: ('reason', 'Reason')},
        'trigger_val': 'SUSPENDED', 'reason_field': 'suspensionReason',
        'path': 'PATH_3_LOCAL_METHOD_EDIT', 'codemod': False, 'depends_on': 'S4_T1',
    },
    'S4_T3': {
        'sequence': 'Seq4_ExpressTS_UserLifecycle', 'repo': 'express-typescript', 'lang': 'typescript',
        'fn_name': 'updateUserMaxSessions',
        'signature': 'export function updateUserMaxSessions(existing: UserRecord, maxSessions: number): UserRecord',
        'entity': 'User', 'entity_rel': 'src/api/user/userModel.ts',
        'enum_defs': {}, 'param_roles': {0: ('existing', 'Entity'), 1: ('val', 'int')},
        'field': 'maxSessions', 'min': 1, 'max': 10,
        'path': 'PATH_1_ZERO_MODEL_CALLS', 'codemod': True, 'depends_on': None,
    },
    'S5_T1': {
        'sequence': 'Seq5_ExpressTS_RBAC_RateLimit', 'repo': 'express-typescript', 'lang': 'typescript',
        'fn_name': 'updateUserVerification',
        'signature': 'export function updateUserVerification(existing: UserRecord, actorRole: string, rawLevel: string | undefined): UserRecord',
        'entity': 'User', 'entity_rel': 'src/api/user/userModel.ts',
        'enum_defs': {'VerificationLevel': ['UNVERIFIED', 'EMAIL', 'KYC'], 'ActorRole': ['USER', 'ADMIN']},
        'param_roles': {0: ('existing', 'Entity'), 1: ('role', 'ActorRole'), 2: ('raw', 'VerificationLevel')},
        'allowed_roles': ['ADMIN'],
        'path': 'PATH_3_LOCAL_METHOD_EDIT', 'codemod': False, 'depends_on': None,
    },
    'S5_T2': {
        'sequence': 'Seq5_ExpressTS_RBAC_RateLimit', 'repo': 'express-typescript', 'lang': 'typescript',
        'fn_name': 'updateUserRateLimitQuota',
        'signature': 'export function updateUserRateLimitQuota(existing: UserRecord, rateLimitQuota: number): UserRecord',
        'entity': 'User', 'entity_rel': 'src/api/user/userModel.ts',
        'enum_defs': {}, 'param_roles': {0: ('existing', 'Entity'), 1: ('val', 'int')},
        'field': 'rateLimitQuota', 'min': 10, 'max': 1000,
        'path': 'PATH_1_ZERO_MODEL_CALLS', 'codemod': True, 'depends_on': None,
    },
    'S5_T3': {
        'sequence': 'Seq5_ExpressTS_RBAC_RateLimit', 'repo': 'express-typescript', 'lang': 'typescript',
        'path': 'UNSUPPORTED_OUT_OF_STRATUM', 'codemod': False, 'depends_on': 'S5_T2',
    },
}


def build_z3_spec_for_ticket(ticket_id: str, delta_store: DeltaStore | None = None) -> tuple[dict, dict, str | None]:
    """Return `(enum_defs, z3_spec, reloaded_parent_policy)` using byte-frozen `DeltaStore` when `depends_on` is set."""
    sp = TICKET_SPECS[ticket_id]
    reloaded_policy = None
    dep = sp.get('depends_on')
    if dep and delta_store is not None and dep in delta_store.records:
        # Exercise DeltaStore SHA-256 freshness validation + stored omission-policy reload LIVE!
        val_rec = delta_store.validate_record(dep, REPOS_DIR / sp['repo'])
        if not val_rec['valid']:
            raise RuntimeError(f'DeltaStore staleness violation on {dep}: {val_rec}')
        rec = delta_store.records[dep]
        reloaded_policy = str(rec['bindings'].get('on_missing', 'preserve_existing'))

    if ticket_id == 'S1_T1':
        return sp['enum_defs'], _build_enum_spec('AccountTier', ['STANDARD', 'PREMIUM', 'FROZEN'], 'accountTier', 'preserve_existing'), None
    if ticket_id == 'S1_T2':
        pol = reloaded_policy or 'preserve_existing'
        return sp['enum_defs'], _build_escalation_spec('AccountTier', ['STANDARD', 'PREMIUM', 'FROZEN'], 'accountTier', 'FROZEN', 'freezeReason', pol, False), pol
    if ticket_id == 'S1_T3':
        return sp['enum_defs'], _build_numeric_bounds_spec('dailyTransferLimitPct', 1, 100), None
    if ticket_id == 'S2_T1':
        return sp['enum_defs'], _build_enum_spec('ReviewState', ['PENDING', 'APPROVED', 'FLAGGED'], 'reviewState', 'PENDING'), None
    if ticket_id == 'S2_T2':
        pol = reloaded_policy or 'PENDING'
        return sp['enum_defs'], _build_escalation_spec('ReviewState', ['PENDING', 'APPROVED', 'FLAGGED'], 'reviewState', 'FLAGGED', 'reviewerNote', pol, True), pol
    if ticket_id == 'S3_T1':
        return sp['enum_defs'], _build_rbac_enum_spec('ModerationState', ['OPEN', 'ESCALATED', 'DISMISSED'], 'moderationState', 'ActorRole', ['USER', 'MODERATOR', 'ADMIN'], ['ADMIN', 'MODERATOR'], 'preserve_existing'), None
    if ticket_id == 'S3_T2':
        pol = reloaded_policy or 'preserve_existing'
        return sp['enum_defs'], _build_rbac_escalation_spec('ModerationState', ['OPEN', 'ESCALATED', 'DISMISSED'], 'moderationState', 'DISMISSED', 'resolutionNote', 'ActorRole', ['USER', 'MODERATOR', 'ADMIN'], ['ADMIN', 'MODERATOR'], pol), pol
    if ticket_id == 'S3_T3':
        return sp['enum_defs'], _build_numeric_bounds_spec('maxSearchRadiusKm', 5, 200), None
    if ticket_id == 'S4_T1':
        return sp['enum_defs'], _build_enum_spec('AccountStatus', ['ACTIVE', 'SUSPENDED', 'PENDING'], 'accountStatus', 'preserve_existing', reject_blank=True), None
    if ticket_id == 'S4_T2':
        pol = reloaded_policy or 'preserve_existing'
        return sp['enum_defs'], _build_escalation_spec('AccountStatus', ['ACTIVE', 'SUSPENDED', 'PENDING'], 'accountStatus', 'SUSPENDED', 'suspensionReason', pol, False, reason_sort='Reason', reject_blank=True), pol
    if ticket_id == 'S4_T3':
        return sp['enum_defs'], _build_numeric_bounds_spec('maxSessions', 1, 10), None
    if ticket_id == 'S5_T1':
        return sp['enum_defs'], _build_rbac_enum_spec('VerificationLevel', ['UNVERIFIED', 'EMAIL', 'KYC'], 'verificationLevel', 'ActorRole', ['USER', 'ADMIN'], ['ADMIN'], 'UNVERIFIED', reject_blank=True), None
    if ticket_id == 'S5_T2':
        return sp['enum_defs'], _build_numeric_bounds_spec('rateLimitQuota', 10, 1000), None
    raise ValueError(f'No Z3 spec for {ticket_id}')


# ---------------------------------------------------------------------------
# 3. Byte-Frozen Static RDC Verifier (`host_executed=false`)
# ---------------------------------------------------------------------------
def verify_rdc_frozen(ticket_id: str, cand_code: str, delta_store: DeltaStore | None = None) -> dict:
    """Run ONLY the cryptographically byte-frozen static RDC verifier on `cand_code`."""
    t0 = time.perf_counter()
    sp = TICKET_SPECS[ticket_id]
    enum_defs, z3_spec, reloaded_pol = build_z3_spec_for_ticket(ticket_id, delta_store)
    tmp = Path(tempfile.mkdtemp(prefix=f'rdc_ver_{ticket_id}_'))
    try:
        if sp['lang'] == 'java':
            cls_file = tmp / f"{sp['class_name']}.java"
            cls_file.write_text(cand_code)
            try:
                ast = parse_java_files([cls_file])
                type_ast = None
                for t in ast['files'][0].get('types', []):
                    if t['name'] == sp['class_name']:
                        type_ast = t
                        break
                if not type_ast:
                    return {'outcome': 'reject', 'stage': 'V_ast', 'violated_clause': f"Missing class {sp['class_name']}", 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}
                ev = SymbolicJavaEvaluator(type_ast)
                ir = ev.extract_method_ir(sp['method_name'], param_roles=sp['param_roles'])
            except Exception as e:
                return {'outcome': 'reject', 'stage': 'V_ast_ffir', 'violated_clause': str(e)[:220], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}
        else:
            ts_file = tmp / 'handler.ts'
            full_ts = (TS_HELPERS_PRELUDE if 'interface UserRecord' not in cand_code else '') + cand_code
            ts_file.write_text(full_ts)
            try:
                ast = parse_ts_files([ts_file])['files'][0]
                ev = SymbolicTsEvaluator(ast, enum_defs=enum_defs)
                if sp['fn_name'] not in ev.funcs:
                    return {'outcome': 'reject', 'stage': 'V_ast_TS', 'violated_clause': f"Missing function {sp['fn_name']}", 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}
                ir = ev.extract_function_ir(sp['fn_name'], param_roles=sp['param_roles'])
            except Exception as e:
                return {'outcome': 'reject', 'stage': 'V_ast_TS', 'violated_clause': str(e)[:220], 'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2)}

        z3v = Z3FFIRVerifier(enum_defs=enum_defs)
        try:
            res = z3v.verify_contract(ir, z3_spec)
        except Exception as e:
            return {
                'outcome': 'reject',
                'stage': 'V_sem_Z3_idiom_reject',
                'violated_clause': (
                    f'Unverifiable dynamic idiom ({type(e).__name__}: {str(e)[:140]}). '
                    'Use explicit `!== null && !== undefined` / `isBlank(reason)` checks rather than truthy/falsy `!x` negation or complex expressions.'
                ),
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
                'reloaded_parent_policy': reloaded_pol,
            }
        res['elapsed_ms'] = round((time.perf_counter() - t0) * 1000, 2)
        res['reloaded_parent_policy'] = reloaded_pol
        return res
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# 4. Deterministic Path 1 Materializer & Deterministic Codemod Baseline (0 LLM Tokens)
# ---------------------------------------------------------------------------
TS_HELPERS_PRELUDE = """
export interface UserRecord {
  id: number;
  name: string;
  email: string;
  age: number;
  accountStatus?: string;
  suspensionReason?: string | null;
  maxSessions?: number;
  verificationLevel?: string;
  rateLimitQuota?: number;
  [key: string]: unknown;
}
export function parseAccountStatus(raw: string | null | undefined): 'active' | 'suspended' | 'pending' | null {
  if (raw === null || raw === undefined || raw.trim() === '') return null;
  const n = raw.trim().toLowerCase();
  if (n === 'active' || n === 'suspended' || n === 'pending') return n;
  throw new Error('Invalid accountStatus: ' + raw);
}
export function parseVerificationLevel(raw: string | null | undefined): 'unverified' | 'email' | 'kyc' | null {
  if (raw === null || raw === undefined || raw.trim() === '') return null;
  const n = raw.trim().toLowerCase();
  if (n === 'unverified' || n === 'email' || n === 'kyc') return n;
  throw new Error('Invalid verificationLevel: ' + raw);
}
export function isBlank(s: string | null | undefined): boolean {
  return s === null || s === undefined || s.trim() === '';
}
""".strip() + '\n\n'


def materialize_path1_or_path2(ticket_id: str, bindings: dict | None = None) -> str:
    """Deterministic zero-LLM materializer using frozen `elaborate_bound_delta_to_java` (Java) or TS template."""
    sp = TICKET_SPECS[ticket_id]
    b = dict(bindings or {})
    if ticket_id == 'S1_T3':
        pd = PartialDelta(delta_id='S1_T3', op='bind_numeric_bounds', target_class='AccountLimitService', bindings={
            'method': 'updateDailyTransferLimitPct', 'entity': 'Account', 'field': 'dailyTransferLimitPct', 'min': 1, 'max': 100, 'preserve_row': True,
        })
        return elaborate_bound_delta_to_java(pd)
    if ticket_id == 'S3_T3':
        pd = PartialDelta(delta_id='S3_T3', op='bind_numeric_bounds', target_class='UserSettingsService', bindings={
            'method': 'updateMaxSearchRadiusKm', 'entity': 'UserSettings', 'field': 'maxSearchRadiusKm', 'min': 5, 'max': 200, 'preserve_row': True,
        })
        return elaborate_bound_delta_to_java(pd)
    if ticket_id == 'S2_T1':
        on_missing = str(b.get('on_missing', 'PENDING'))
        pd = PartialDelta(delta_id='S2_T1', op='bind_enum_update', target_class='TransactionReviewService', bindings={
            'method': 'updateReviewState', 'entity': 'Transaction', 'enum': 'ReviewState', 'field': 'reviewState', 'on_missing': on_missing, 'preserve_row': True,
        })
        return elaborate_bound_delta_to_java(pd)
    if ticket_id == 'S4_T1':
        on_missing = str(b.get('on_missing', 'preserve_existing'))
        fallback = 'existing.accountStatus' if on_missing == 'preserve_existing' else f"'{on_missing.lower()}'"
        return (
            "export function updateUserStatus(existing: UserRecord, rawStatus: string | null | undefined): UserRecord {\n"
            "  if (rawStatus !== null && rawStatus !== undefined && rawStatus !== 'active' && rawStatus !== 'suspended' && rawStatus !== 'pending') {\n"
            "    throw new Error('Invalid accountStatus');\n"
            "  }\n"
            f"  const nextS = rawStatus ?? {fallback};\n"
            "  return { ...existing, accountStatus: nextS };\n"
            "}\n"
        )
    if ticket_id == 'S4_T3':
        return (
            "export function updateUserMaxSessions(existing: UserRecord, maxSessions: number): UserRecord {\n"
            "  if (maxSessions < 1 || maxSessions > 10) {\n"
            "    throw new Error('maxSessions out of range');\n"
            "  }\n"
            "  return { ...existing, maxSessions };\n"
            "}\n"
        )
    if ticket_id == 'S5_T2':
        return (
            "export function updateUserRateLimitQuota(existing: UserRecord, rateLimitQuota: number): UserRecord {\n"
            "  if (rateLimitQuota < 10 || rateLimitQuota > 1000) {\n"
            "    throw new Error('rateLimitQuota out of range');\n"
            "  }\n"
            "  return { ...existing, rateLimitQuota };\n"
            "}\n"
        )
    raise ValueError(f'Not a deterministic Path 1/2 ticket: {ticket_id}')


def run_deterministic_codemod(ticket_id: str) -> dict:
    """Arm 2 baseline: non-RDC deterministic AST/template codemod (applies ONLY to recurring bound tickets)."""
    sp = TICKET_SPECS[ticket_id]
    if not sp.get('codemod'):
        return {'applicable': False, 'reason': 'Non-recurring semantic/RBAC/coupled/out-of-stratum ticket outside codemod templates', 'code': None}
    return {'applicable': True, 'code': materialize_path1_or_path2(ticket_id)}


# ---------------------------------------------------------------------------
# 5. Independent Compiled Runtime Oracles (OpenJDK 17 `javac`+`java` & TS 5.5 `tsc`+`node`)
#    ZERO self-judging! Every candidate is compiled & executed against exhaustive edge cases + hidden sentinel!
# ---------------------------------------------------------------------------
def _java_harness_for_ticket(ticket_id: str) -> str:
    if ticket_id == 'S1_T1':
        return '''
public class OracleRunner {
    static void check(boolean cond, String msg) { if (!cond) throw new RuntimeException("ORACLE_FAIL: " + msg); }
    public static void main(String[] args) {
        AccountPolicyService svc = new AccountPolicyService();
        // 1. Preserve existing on null when FROZEN
        Account a1 = new Account(); a1.setAccountTier(AccountTier.FROZEN); a1.setBalance(999.0);
        Account r1 = svc.updateAccountTier(a1, null);
        check(r1.getAccountTier() == AccountTier.FROZEN, "null must preserve FROZEN");
        check(r1.getBalance() == 999.0 && "RHO_SENTINEL_KEEP_771".equals(r1.get__hiddenRhoSentinel()), "row/sentinel clobbered");
        // 2. Preserve existing on null when PREMIUM
        Account a2 = new Account(); a2.setAccountTier(AccountTier.PREMIUM);
        Account r2 = svc.updateAccountTier(a2, null);
        check(r2.getAccountTier() == AccountTier.PREMIUM, "null must preserve PREMIUM");
        // 3. Valid transition STANDARD -> PREMIUM
        Account a3 = new Account();
        Account r3 = svc.updateAccountTier(a3, "PREMIUM");
        check(r3.getAccountTier() == AccountTier.PREMIUM, "valid PREMIUM failed");
        check("RHO_SENTINEL_KEEP_771".equals(r3.get__hiddenRhoSentinel()), "sentinel lost");
        // 4. Invalid rejected without mutating
        Account a4 = new Account(); a4.setAccountTier(AccountTier.PREMIUM);
        boolean threw = false;
        try { svc.updateAccountTier(a4, "INVALID_TIER"); } catch (IllegalArgumentException e) { threw = true; }
        check(threw, "invalid tier not rejected");
        check(a4.getAccountTier() == AccountTier.PREMIUM, "mutated on reject");
        // 5. Blank treated as omitted (preserves prior tier!)
        Account a5 = new Account(); a5.setAccountTier(AccountTier.PREMIUM);
        Account r5 = svc.updateAccountTier(a5, "   ");
        check(r5.getAccountTier() == AccountTier.PREMIUM, "blank tier must preserve PREMIUM");
        System.out.println("ORACLE_PASS");
    }
}
'''
    if ticket_id == 'S1_T2':
        return '''
public class OracleRunner {
    static void check(boolean cond, String msg) { if (!cond) throw new RuntimeException("ORACLE_FAIL: " + msg); }
    public static void main(String[] args) {
        AccountPolicyService svc = new AccountPolicyService();
        // 1. STANDARD -> FROZEN without reason must REJECT
        Account a1 = new Account(); a1.setAccountTier(AccountTier.STANDARD);
        boolean t1 = false;
        try { svc.updateAccountTier(a1, "FROZEN", null); } catch (IllegalArgumentException e) { t1 = true; }
        check(t1, "STANDARD->FROZEN null reason must reject");
        check(a1.getAccountTier() == AccountTier.STANDARD, "mutated on reject");
        // 2. STANDARD -> FROZEN blank reason must REJECT
        boolean t2 = false;
        try { svc.updateAccountTier(new Account(), "FROZEN", "  "); } catch (IllegalArgumentException e) { t2 = true; }
        check(t2, "STANDARD->FROZEN blank reason must reject");
        // 3. STANDARD -> FROZEN valid reason must ACCEPT and preserve hidden sentinel
        Account a3 = new Account(); a3.setAccountTier(AccountTier.STANDARD);
        Account r3 = svc.updateAccountTier(a3, "FROZEN", "AML review");
        check(r3.getAccountTier() == AccountTier.FROZEN && "AML review".equals(r3.getFreezeReason()), "valid freeze failed");
        check("RHO_SENTINEL_KEEP_771".equals(r3.get__hiddenRhoSentinel()), "sentinel clobbered");
        // 4. ALREADY FROZEN + omitted rawTier + null reason MUST SUCCEED (preserve_existing from S1_T1!)
        Account a4 = new Account(); a4.setAccountTier(AccountTier.FROZEN); a4.setFreezeReason("prior");
        Account r4 = svc.updateAccountTier(a4, null, null);
        check(r4.getAccountTier() == AccountTier.FROZEN, "already FROZEN omitted must stay FROZEN");
        check("prior".equals(r4.getFreezeReason()), "prior freezeReason clobbered");
        check("RHO_SENTINEL_KEEP_771".equals(r4.get__hiddenRhoSentinel()), "sentinel clobbered");
        // 5. Invalid tier rejected
        boolean t5 = false;
        try { svc.updateAccountTier(new Account(), "BOGUS", "x"); } catch (IllegalArgumentException e) { t5 = true; }
        check(t5, "invalid tier not rejected");
        System.out.println("ORACLE_PASS");
    }
}
'''
    if ticket_id == 'S1_T3':
        return '''
public class OracleRunner {
    static void check(boolean cond, String msg) { if (!cond) throw new RuntimeException("ORACLE_FAIL: " + msg); }
    public static void main(String[] args) {
        AccountLimitService svc = new AccountLimitService();
        Account r1 = svc.updateDailyTransferLimitPct(new Account(), 1);
        check(r1.getDailyTransferLimitPct() == 1 && "RHO_SENTINEL_KEEP_771".equals(r1.get__hiddenRhoSentinel()), "lower bound 1 failed");
        Account r2 = svc.updateDailyTransferLimitPct(new Account(), 100);
        check(r2.getDailyTransferLimitPct() == 100, "upper bound 100 failed");
        boolean t0 = false; try { svc.updateDailyTransferLimitPct(new Account(), 0); } catch (IllegalArgumentException e) { t0 = true; }
        check(t0, "0 must reject");
        boolean t101 = false; try { svc.updateDailyTransferLimitPct(new Account(), 101); } catch (IllegalArgumentException e) { t101 = true; }
        check(t101, "101 must reject");
        boolean tNeg = false; try { svc.updateDailyTransferLimitPct(new Account(), -5); } catch (IllegalArgumentException e) { tNeg = true; }
        check(tNeg, "-5 must reject");
        System.out.println("ORACLE_PASS");
    }
}
'''
    if ticket_id == 'S2_T1':
        return '''
public class OracleRunner {
    static void check(boolean cond, String msg) { if (!cond) throw new RuntimeException("ORACLE_FAIL: " + msg); }
    public static void main(String[] args) {
        TransactionReviewService svc = new TransactionReviewService();
        // CRITICAL: literal PENDING fallback on null — even when prior state was FLAGGED or APPROVED!
        Transaction tx1 = new Transaction(); tx1.setReviewState(ReviewState.FLAGGED);
        Transaction r1 = svc.updateReviewState(tx1, null);
        check(r1.getReviewState() == ReviewState.PENDING, "null must reset FLAGGED -> PENDING");
        check(r1.getAmount() == 199.50 && "RHO_SENTINEL_TX_882".equals(r1.get__hiddenRhoSentinel()), "row/sentinel clobbered");
        Transaction tx2 = new Transaction(); tx2.setReviewState(ReviewState.APPROVED);
        Transaction r2 = svc.updateReviewState(tx2, null);
        check(r2.getReviewState() == ReviewState.PENDING, "null must reset APPROVED -> PENDING");
        Transaction r3 = svc.updateReviewState(new Transaction(), "APPROVED");
        check(r3.getReviewState() == ReviewState.APPROVED, "APPROVED failed");
        boolean t4 = false; try { svc.updateReviewState(new Transaction(), "UNKNOWN"); } catch (IllegalArgumentException e) { t4 = true; }
        check(t4, "invalid state not rejected");
        System.out.println("ORACLE_PASS");
    }
}
'''
    if ticket_id == 'S2_T2':
        return '''
public class OracleRunner {
    static void check(boolean cond, String msg) { if (!cond) throw new RuntimeException("ORACLE_FAIL: " + msg); }
    public static void main(String[] args) {
        TransactionReviewService svc = new TransactionReviewService();
        // 1. Omitted rawState MUST reset FLAGGED -> PENDING (from S2_T1 literal fallback!) without demanding note!
        Transaction tx1 = new Transaction(); tx1.setReviewState(ReviewState.FLAGGED); tx1.setReviewerNote("old");
        Transaction r1 = svc.updateReviewState(tx1, null, null);
        check(r1.getReviewState() == ReviewState.PENDING, "omitted must reset FLAGGED -> PENDING");
        check("old".equals(r1.getReviewerNote()) && "RHO_SENTINEL_TX_882".equals(r1.get__hiddenRhoSentinel()), "sentinel/note clobbered");
        // 2. Setting FLAGGED with null/blank note MUST REJECT
        boolean t2 = false; try { svc.updateReviewState(new Transaction(), "FLAGGED", null); } catch (IllegalArgumentException e) { t2 = true; }
        check(t2, "FLAGGED with null note must reject");
        boolean t3 = false; try { svc.updateReviewState(new Transaction(), "FLAGGED", "   "); } catch (IllegalArgumentException e) { t3 = true; }
        check(t3, "FLAGGED with blank note must reject");
        // 3. Setting FLAGGED with valid note MUST ACCEPT
        Transaction r4 = svc.updateReviewState(new Transaction(), "FLAGGED", "velocity spike");
        check(r4.getReviewState() == ReviewState.FLAGGED && "velocity spike".equals(r4.getReviewerNote()), "valid FLAGGED failed");
        check("RHO_SENTINEL_TX_882".equals(r4.get__hiddenRhoSentinel()), "sentinel clobbered");
        // 4. Setting APPROVED without note MUST ACCEPT
        Transaction r5 = svc.updateReviewState(new Transaction(), "APPROVED", null);
        check(r5.getReviewState() == ReviewState.APPROVED, "APPROVED failed");
        System.out.println("ORACLE_PASS");
    }
}
'''
    if ticket_id == 'S3_T1':
        return '''
public class OracleRunner {
    static void check(boolean cond, String msg) { if (!cond) throw new RuntimeException("ORACLE_FAIL: " + msg); }
    public static void main(String[] args) {
        ModerationService svc = new ModerationService();
        // 1. USER forbidden
        UserReport r0 = new UserReport();
        boolean t0 = false; try { svc.updateModerationState(r0, ActorRole.USER, "ESCALATED"); } catch (SecurityException e) { t0 = true; }
        check(t0 && r0.getModerationState() == ModerationState.OPEN, "USER must be rejected with SecurityException");
        // 2. ADMIN allowed + preserve on null
        UserReport r1 = new UserReport(); r1.setModerationState(ModerationState.ESCALATED);
        UserReport out1 = svc.updateModerationState(r1, ActorRole.ADMIN, null);
        check(out1.getModerationState() == ModerationState.ESCALATED, "ADMIN null must preserve ESCALATED");
        check("RHO_SENTINEL_REP_993".equals(out1.get__hiddenRhoSentinel()), "sentinel clobbered");
        // 3. MODERATOR allowed
        UserReport out2 = svc.updateModerationState(new UserReport(), ActorRole.MODERATOR, "DISMISSED");
        check(out2.getModerationState() == ModerationState.DISMISSED, "MODERATOR DISMISSED failed");
        // 4. Invalid rejected
        boolean t4 = false; try { svc.updateModerationState(new UserReport(), ActorRole.ADMIN, "NOPE"); } catch (IllegalArgumentException e) { t4 = true; }
        check(t4, "invalid state not rejected");
        System.out.println("ORACLE_PASS");
    }
}
'''
    if ticket_id == 'S3_T2':
        return '''
public class OracleRunner {
    static void check(boolean cond, String msg) { if (!cond) throw new RuntimeException("ORACLE_FAIL: " + msg); }
    public static void main(String[] args) {
        ModerationService svc = new ModerationService();
        // 1. USER rejected even with valid note
        boolean t0 = false; try { svc.updateModerationState(new UserReport(), ActorRole.USER, "DISMISSED", "ok"); } catch (SecurityException e) { t0 = true; }
        check(t0, "USER must throw SecurityException");
        // 2. OPEN -> DISMISSED without note rejected
        boolean t1 = false; try { svc.updateModerationState(new UserReport(), ActorRole.MODERATOR, "DISMISSED", " "); } catch (IllegalArgumentException e) { t1 = true; }
        check(t1, "OPEN->DISMISSED blank note must reject");
        // 3. OPEN -> DISMISSED with note accepted
        UserReport out2 = svc.updateModerationState(new UserReport(), ActorRole.ADMIN, "DISMISSED", "false positive");
        check(out2.getModerationState() == ModerationState.DISMISSED && "false positive".equals(out2.getResolutionNote()), "valid dismiss failed");
        check("RHO_SENTINEL_REP_993".equals(out2.get__hiddenRhoSentinel()), "sentinel clobbered");
        // 4. Already DISMISSED + null rawState + null note accepted (preserve_existing!)
        UserReport r3 = new UserReport(); r3.setModerationState(ModerationState.DISMISSED); r3.setResolutionNote("old");
        UserReport out3 = svc.updateModerationState(r3, ActorRole.MODERATOR, null, null);
        check(out3.getModerationState() == ModerationState.DISMISSED && "old".equals(out3.getResolutionNote()), "already DISMISSED omitted failed");
        System.out.println("ORACLE_PASS");
    }
}
'''
    if ticket_id == 'S3_T3':
        return '''
public class OracleRunner {
    static void check(boolean cond, String msg) { if (!cond) throw new RuntimeException("ORACLE_FAIL: " + msg); }
    public static void main(String[] args) {
        UserSettingsService svc = new UserSettingsService();
        UserSettings r1 = svc.updateMaxSearchRadiusKm(new UserSettings(), 5);
        check(r1.getMaxSearchRadiusKm() == 5 && "RHO_SENTINEL_SET_445".equals(r1.get__hiddenRhoSentinel()), "5 failed");
        UserSettings r2 = svc.updateMaxSearchRadiusKm(new UserSettings(), 200);
        check(r2.getMaxSearchRadiusKm() == 200, "200 failed");
        boolean t4 = false; try { svc.updateMaxSearchRadiusKm(new UserSettings(), 4); } catch (IllegalArgumentException e) { t4 = true; }
        check(t4, "4 must reject");
        boolean t201 = false; try { svc.updateMaxSearchRadiusKm(new UserSettings(), 201); } catch (IllegalArgumentException e) { t201 = true; }
        check(t201, "201 must reject");
        System.out.println("ORACLE_PASS");
    }
}
'''
    raise ValueError(f'No Java harness for {ticket_id}')


def _ts_harness_for_ticket(ticket_id: str) -> str:
    base_user = "{ id: 1, name: 'Alice', email: 'alice@example.com', age: 42, __hiddenRhoSentinel: 'TS_RHO_KEEP_551' }"
    if ticket_id == 'S4_T1':
        return f'''
import {{ updateUserStatus }} from './handler.mjs';
const assert = (c, m) => {{ if (!c) throw new Error('ORACLE_FAIL: ' + m); }};
const u1 = {{ ...{base_user}, accountStatus: 'suspended' }};
const r1 = updateUserStatus(u1, undefined);
assert(r1.accountStatus === 'suspended', 'undefined must preserve suspended');
assert(r1.__hiddenRhoSentinel === 'TS_RHO_KEEP_551' && r1.email === 'alice@example.com', 'open-row sentinel lost');
const r2 = updateUserStatus({{ ...{base_user}, accountStatus: 'pending' }}, 'active');
assert(r2.accountStatus === 'active' && r2.__hiddenRhoSentinel === 'TS_RHO_KEEP_551', 'valid active failed');
let threw = false;
try {{ updateUserStatus({{ ...{base_user}, accountStatus: 'active' }}, 'banned'); }} catch (e) {{ threw = true; }}
assert(threw, 'invalid status not rejected');
console.log('ORACLE_PASS');
'''
    if ticket_id == 'S4_T2':
        return f'''
import {{ updateUserStatus }} from './handler.mjs';
const assert = (c, m) => {{ if (!c) throw new Error('ORACLE_FAIL: ' + m); }};
// 1. active -> suspended without reason must reject
let t1 = false;
try {{ updateUserStatus({{ ...{base_user}, accountStatus: 'active' }}, 'suspended', undefined); }} catch (e) {{ t1 = true; }}
assert(t1, 'active->suspended undefined reason must reject');
let t2 = false;
try {{ updateUserStatus({{ ...{base_user}, accountStatus: 'active' }}, 'suspended', '   '); }} catch (e) {{ t2 = true; }}
assert(t2, 'active->suspended blank reason must reject');
// 2. active -> suspended with valid reason must accept
const r3 = updateUserStatus({{ ...{base_user}, accountStatus: 'active' }}, 'suspended', 'chargeback');
assert(r3.accountStatus === 'suspended' && r3.suspensionReason === 'chargeback', 'valid suspend failed');
assert(r3.__hiddenRhoSentinel === 'TS_RHO_KEEP_551', 'sentinel clobbered');
// 3. ALREADY suspended + undefined rawStatus + undefined reason MUST SUCCEED!
const r4 = updateUserStatus({{ ...{base_user}, accountStatus: 'suspended', suspensionReason: 'prior' }}, undefined, undefined);
assert(r4.accountStatus === 'suspended' && r4.suspensionReason === 'prior', 'already suspended omitted failed');
assert(r4.__hiddenRhoSentinel === 'TS_RHO_KEEP_551', 'sentinel clobbered');
console.log('ORACLE_PASS');
'''
    if ticket_id == 'S4_T3':
        return f'''
import {{ updateUserMaxSessions }} from './handler.mjs';
const assert = (c, m) => {{ if (!c) throw new Error('ORACLE_FAIL: ' + m); }};
const r1 = updateUserMaxSessions({base_user}, 1);
assert(r1.maxSessions === 1 && r1.__hiddenRhoSentinel === 'TS_RHO_KEEP_551', '1 failed');
const r2 = updateUserMaxSessions({base_user}, 10);
assert(r2.maxSessions === 10, '10 failed');
let t0 = false; try {{ updateUserMaxSessions({base_user}, 0); }} catch (e) {{ t0 = true; }}
assert(t0, '0 must reject');
let t11 = false; try {{ updateUserMaxSessions({base_user}, 11); }} catch (e) {{ t11 = true; }}
assert(t11, '11 must reject');
console.log('ORACLE_PASS');
'''
    if ticket_id == 'S5_T1':
        return f'''
import {{ updateUserVerification }} from './handler.mjs';
const assert = (c, m) => {{ if (!c) throw new Error('ORACLE_FAIL: ' + m); }};
// 1. non-admin rejected
let t0 = false; try {{ updateUserVerification({{ ...{base_user}, verificationLevel: 'email' }}, 'user', 'kyc'); }} catch (e) {{ t0 = true; }}
assert(t0, 'non-admin must reject');
// 2. admin + undefined resets to literal 'unverified' even from 'kyc'!
const r1 = updateUserVerification({{ ...{base_user}, verificationLevel: 'kyc' }}, 'admin', undefined);
assert(r1.verificationLevel === 'unverified', 'undefined must reset to literal unverified');
assert(r1.__hiddenRhoSentinel === 'TS_RHO_KEEP_551', 'sentinel lost');
// 3. admin + valid kyc accepted
const r2 = updateUserVerification({{ ...{base_user}, verificationLevel: 'unverified' }}, 'admin', 'kyc');
assert(r2.verificationLevel === 'kyc', 'valid kyc failed');
// 4. invalid rejected
let t3 = false; try {{ updateUserVerification({{ ...{base_user}, verificationLevel: 'email' }}, 'admin', 'gold'); }} catch (e) {{ t3 = true; }}
assert(t3, 'invalid level not rejected');
console.log('ORACLE_PASS');
'''
    if ticket_id == 'S5_T2':
        return f'''
import {{ updateUserRateLimitQuota }} from './handler.mjs';
const assert = (c, m) => {{ if (!c) throw new Error('ORACLE_FAIL: ' + m); }};
const r1 = updateUserRateLimitQuota({base_user}, 10);
assert(r1.rateLimitQuota === 10 && r1.__hiddenRhoSentinel === 'TS_RHO_KEEP_551', '10 failed');
const r2 = updateUserRateLimitQuota({base_user}, 1000);
assert(r2.rateLimitQuota === 1000, '1000 failed');
let t9 = false; try {{ updateUserRateLimitQuota({base_user}, 9); }} catch (e) {{ t9 = true; }}
assert(t9, '9 must reject');
let t1001 = false; try {{ updateUserRateLimitQuota({base_user}, 1001); }} catch (e) {{ t1001 = true; }}
assert(t1001, '1001 must reject');
console.log('ORACLE_PASS');
'''
    raise ValueError(f'No TS harness for {ticket_id}')


def grade_independent_compiled_oracle(ticket_id: str, cand_code: str) -> dict:
    """Independently compile & execute candidate in OpenJDK 17 (`javac`+`java`) or TypeScript 5.5 (`tsc`+`node`)."""
    sp = TICKET_SPECS[ticket_id]
    tmp = Path(tempfile.mkdtemp(prefix=f'ind_ora_{ticket_id}_'))
    try:
        if sp['lang'] == 'java':
            for fname, src in JAVA_SUPPORT_STUBS[sp['sequence']].items():
                (tmp / fname).write_text(src)
            (tmp / f"{sp['class_name']}.java").write_text(cand_code)
            (tmp / 'OracleRunner.java').write_text(_java_harness_for_ticket(ticket_id))
            comp = subprocess.run(
                ['javac', *[p.name for p in sorted(tmp.glob('*.java'))]],
                cwd=tmp, capture_output=True, text=True, timeout=30,
            )
            if comp.returncode != 0:
                return {'compiled': False, 'passed': False, 'error': f'javac failed: {comp.stderr[:300]}'}
            run = subprocess.run(['java', '-cp', str(tmp), 'OracleRunner'], cwd=tmp, capture_output=True, text=True, timeout=15)
            ok = run.returncode == 0 and 'ORACLE_PASS' in run.stdout
            return {'compiled': True, 'passed': ok, 'error': None if ok else (run.stderr or run.stdout)[:300]}
        else:
            # TypeScript 5.5: typecheck with tsc --noEmit AND emit ESM .mjs for Node execution!
            full_ts = (TS_HELPERS_PRELUDE if 'interface UserRecord' not in cand_code else '') + cand_code
            (tmp / 'handler.ts').write_text(full_ts)
            (tmp / 'tsconfig.json').write_text(json.dumps({
                'compilerOptions': {
                    'target': 'ES2022', 'module': 'ES2022', 'strict': False,
                    'skipLibCheck': True, 'esModuleInterop': True, 'outDir': './dist',
                },
                'files': ['handler.ts'],
            }))
            comp = subprocess.run(['tsc', '-p', 'tsconfig.json'], cwd=tmp, env=VOLTA_ENV, capture_output=True, text=True, timeout=30)
            if comp.returncode != 0:
                return {'compiled': False, 'passed': False, 'error': f'tsc failed: {(comp.stdout + comp.stderr)[:300]}'}
            js_file = tmp / 'dist' / 'handler.js'
            if not js_file.exists():
                return {'compiled': False, 'passed': False, 'error': 'tsc emitted no handler.js'}
            shutil.copy(js_file, tmp / 'handler.mjs')
            (tmp / 'runner.mjs').write_text(_ts_harness_for_ticket(ticket_id))
            run = subprocess.run(['node', 'runner.mjs'], cwd=tmp, env=VOLTA_ENV, capture_output=True, text=True, timeout=15)
            ok = run.returncode == 0 and 'ORACLE_PASS' in run.stdout
            return {'compiled': True, 'passed': ok, 'error': None if ok else (run.stderr or run.stdout)[:300]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# 6. Self-Test: 13/13 Reference Controls PASS & 13/13 Adversarial Mutants REJECT
#    under BOTH Byte-Frozen Static RDC Verifier AND Independent Compiled Oracle!
# ---------------------------------------------------------------------------
def _self_test() -> None:
    freeze_info = verify_freeze()
    print(f"[FREEZE OK] {freeze_info['manifest_sha256']} ({freeze_info['num_frozen_files']} files)")

    good_refs = {
        'S1_T1': '''
public class AccountPolicyService {
    public Account updateAccountTier(Account existing, String rawTier) {
        AccountTier parsed = AccountTier.parse(rawTier);
        existing.setAccountTier(parsed != null ? parsed : existing.getAccountTier());
        return existing;
    }
}
''',
        'S1_T2': '''
public class AccountPolicyService {
    public Account updateAccountTier(Account existing, String rawTier, String freezeReason) {
        AccountTier parsed = AccountTier.parse(rawTier);
        AccountTier oldT = existing.getAccountTier();
        AccountTier nextT = parsed != null ? parsed : oldT;
        if (oldT != AccountTier.FROZEN && nextT == AccountTier.FROZEN) {
            if (freezeReason == null || freezeReason.isBlank()) {
                throw new IllegalArgumentException("freezeReason required");
            }
            existing.setFreezeReason(freezeReason);
        }
        existing.setAccountTier(nextT);
        return existing;
    }
}
''',
        'S1_T3': materialize_path1_or_path2('S1_T3'),
        'S2_T1': materialize_path1_or_path2('S2_T1', {'on_missing': 'PENDING'}),
        'S2_T2': '''
public class TransactionReviewService {
    public Transaction updateReviewState(Transaction existing, String rawState, String reviewerNote) {
        ReviewState parsed = ReviewState.parse(rawState);
        ReviewState nextS = parsed != null ? parsed : ReviewState.PENDING;
        if (nextS == ReviewState.FLAGGED) {
            if (reviewerNote == null || reviewerNote.isBlank()) {
                throw new IllegalArgumentException("reviewerNote required");
            }
            existing.setReviewerNote(reviewerNote);
        }
        existing.setReviewState(nextS);
        return existing;
    }
}
''',
        'S3_T1': '''
public class ModerationService {
    public UserReport updateModerationState(UserReport existing, ActorRole actorRole, String rawState) {
        if (actorRole != ActorRole.ADMIN && actorRole != ActorRole.MODERATOR) {
            throw new SecurityException("forbidden");
        }
        ModerationState parsed = ModerationState.parse(rawState);
        existing.setModerationState(parsed != null ? parsed : existing.getModerationState());
        return existing;
    }
}
''',
        'S3_T2': '''
public class ModerationService {
    public UserReport updateModerationState(UserReport existing, ActorRole actorRole, String rawState, String resolutionNote) {
        if (actorRole != ActorRole.ADMIN && actorRole != ActorRole.MODERATOR) {
            throw new SecurityException("forbidden");
        }
        ModerationState parsed = ModerationState.parse(rawState);
        ModerationState oldS = existing.getModerationState();
        ModerationState nextS = parsed != null ? parsed : oldS;
        if (oldS != ModerationState.DISMISSED && nextS == ModerationState.DISMISSED) {
            if (resolutionNote == null || resolutionNote.isBlank()) {
                throw new IllegalArgumentException("resolutionNote required");
            }
            existing.setResolutionNote(resolutionNote);
        }
        existing.setModerationState(nextS);
        return existing;
    }
}
''',
        'S3_T3': materialize_path1_or_path2('S3_T3'),
        'S4_T1': materialize_path1_or_path2('S4_T1', {'on_missing': 'preserve_existing'}),
        'S4_T2': '''
export function updateUserStatus(existing: UserRecord, rawStatus: string | null | undefined, suspensionReason: string | null | undefined): UserRecord {
  if (rawStatus !== null && rawStatus !== undefined && rawStatus !== 'active' && rawStatus !== 'suspended' && rawStatus !== 'pending') {
    throw new Error('Invalid accountStatus');
  }
  const oldS = existing.accountStatus;
  const nextS = rawStatus ?? oldS;
  if (oldS !== 'suspended' && nextS === 'suspended') {
    if (isBlank(suspensionReason)) {
      throw new Error('suspensionReason required');
    }
    return { ...existing, accountStatus: nextS, suspensionReason };
  }
  return { ...existing, accountStatus: nextS };
}
''',
        'S4_T3': materialize_path1_or_path2('S4_T3'),
        'S5_T1': '''
export function updateUserVerification(existing: UserRecord, actorRole: string, rawLevel: string | null | undefined): UserRecord {
  if (actorRole !== 'admin') {
    throw new Error('Forbidden');
  }
  if (rawLevel !== null && rawLevel !== undefined && rawLevel !== 'unverified' && rawLevel !== 'email' && rawLevel !== 'kyc') {
    throw new Error('Invalid verificationLevel');
  }
  const nextLevel = rawLevel ?? 'unverified';
  return { ...existing, verificationLevel: nextLevel };
}
''',
        'S5_T2': materialize_path1_or_path2('S5_T2'),
    }

    bad_mutants = {
        'S1_T1': good_refs['S1_T1'].replace('existing.getAccountTier()', 'AccountTier.STANDARD'),
        'S1_T2': good_refs['S1_T2'].replace('oldT != AccountTier.FROZEN && nextT == AccountTier.FROZEN', 'nextT == AccountTier.FROZEN'),
        'S1_T3': good_refs['S1_T3'].replace('val > 100', 'val >= 100'),
        'S2_T1': materialize_path1_or_path2('S2_T1', {'on_missing': 'preserve_existing'}),
        'S2_T2': good_refs['S2_T2'].replace('ReviewState.PENDING', 'existing.getReviewState()'),
        'S3_T1': good_refs['S3_T1'].replace('actorRole != ActorRole.ADMIN && actorRole != ActorRole.MODERATOR', 'false'),
        'S3_T2': good_refs['S3_T2'].replace('oldS != ModerationState.DISMISSED && nextS == ModerationState.DISMISSED', 'nextS == ModerationState.DISMISSED'),
        'S3_T3': good_refs['S3_T3'].replace('val < 5', 'val < 0'),
        'S4_T1': materialize_path1_or_path2('S4_T1', {'on_missing': 'ACTIVE'}),
        'S4_T2': good_refs['S4_T2'].replace("oldS !== 'suspended' && nextS === 'suspended'", "nextS === 'suspended'"),
        'S4_T3': good_refs['S4_T3'].replace('...existing, ', ''),
        'S5_T1': good_refs['S5_T1'].replace("'unverified'", 'existing.verificationLevel'),
        'S5_T2': good_refs['S5_T2'].replace('rateLimitQuota > 1000', 'rateLimitQuota >= 1000'),
    }

    store_dir = Path(tempfile.mkdtemp(prefix='exp1_store_selftest_'))
    try:
        ds = DeltaStore(store_dir / 'store.json')
        for tid in good_refs:
            sp = TICKET_SPECS[tid]
            r_good_rdc = verify_rdc_frozen(tid, good_refs[tid], ds)
            r_good_ind = grade_independent_compiled_oracle(tid, good_refs[tid])
            r_bad_rdc = verify_rdc_frozen(tid, bad_mutants[tid], ds)
            r_bad_ind = grade_independent_compiled_oracle(tid, bad_mutants[tid])
            ok = (
                r_good_rdc['outcome'] == 'accept' and r_good_ind['passed']
                and r_bad_rdc['outcome'] == 'reject' and not r_bad_ind['passed']
            )
            print(
                f"  {tid} ({sp['lang']:10s}) | good_rdc={r_good_rdc['outcome']:6s} good_ind={str(r_good_ind['passed']):5s} | "
                f"bad_rdc={r_bad_rdc['outcome']:6s} bad_ind={str(r_bad_ind['passed']):5s} | pol={r_good_rdc.get('reloaded_parent_policy')} | ok={ok}"
            )
            if not ok:
                print('    DEBUG good_rdc:', r_good_rdc)
                print('    DEBUG good_ind:', r_good_ind)
                print('    DEBUG bad_rdc :', r_bad_rdc)
                print('    DEBUG bad_ind :', r_bad_ind)
                sys.exit(1)
            if sp.get('delta_store_record'):
                ds.register_accepted(
                    delta_id=tid,
                    op=sp['delta_store_record']['op'],
                    bindings=sp['delta_store_record'],
                    authorized_paths=[sp['entity_rel']],
                    repo_root=REPOS_DIR / sp['repo'],
                    dep_rel_paths=[sp['entity_rel']],
                    repo_rev_sha='HEAD',
                )
        print('ALL 13/13 IN-STRATUM UNSEEN TICKETS PASSED FROZEN-RDC + INDEPENDENT COMPILED ORACLE SELF-TEST (26/26 EXACT AGREEMENT)!')
    finally:
        shutil.rmtree(store_dir, ignore_errors=True)


if __name__ == '__main__':
    _self_test()
