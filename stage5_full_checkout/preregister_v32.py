"""Pre-Registration Lock for RDC v3.2 Experiment #4: Full-Checkout End-to-End Discovery,
Autonomous Route/Binding Acquisition & Multi-File Repository Patching.

Directly answers the decisive open question from the v3.1 external review:
  "Give RDC and a codemod-assisted native editor the same issue and full checkout,
   let each discover its route and bindings, and grade the resulting repository patch."

Key strict invariants:
  1. Unmodified full checkouts of `abhi9720/BankingPortal-API` (80 Java files, real Spring Boot +
     Jakarta JPA + Lombok classpath) and `edwinhern/express-typescript` (real Express + Zod TS 5.5).
  2. ZERO pre-assigned routes (`PATH_1/2/3/UNSUPPORTED` or `use_codemod` are NEVER given to any arm!).
  3. ZERO pre-stubbed entity accessors (`Account.java`, `Transaction.java`, and `userModel.ts` start
     completely unmodified; each arm must discover & edit the real entity/schema files + create/update
     enums & services!).
  4. Coupled follow-up tasks (`FC_J1 -> FC_J2` and `FC_J4 -> FC_J5`) verify directly through the
     FIXED PUBLIC `DeltaStore.compose_by_ref()` (supporting arbitrary k-value enums!) under the
     cryptographically frozen v3.2 verifier (`stage5_full_checkout/FROZEN_VERIFIER_V32_MANIFEST.sha256`).
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
PREREG_JSON = HERE / 'PREREGISTRATION_V32.json'
PREREG_SHA = HERE / 'PREREGISTRATION_V32.sha256'

PREREGISTRATION_V32 = {
    'preregistration_version': 'rdc_v3.2_exp4_full_checkout_discovery',
    'created_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    'v32_frozen_manifest': 'stage5_full_checkout/FROZEN_VERIFIER_V32_MANIFEST.sha256',
    'repositories': {
        'BankingPortal-API': {
            'url': 'https://github.com/abhi9720/BankingPortal-API',
            'commit': 'f9a0c4a47fc3ce97cb849fbde5cd8ee3b67b1fae',
            'language': 'java17_spring_lombok',
            'java_file_count': 80,
        },
        'express-typescript': {
            'url': 'https://github.com/edwinhern/express-typescript',
            'commit': '983fa0413659cd921c5754b00f7817903eb91364',
            'language': 'typescript5_express_zod',
            'ts_file_count': 24,
        },
    },
    'arms': [
        {
            'id': 'Native_FullCheckout_Agent',
            'description': 'Receives raw issue + full file tree + AST/CST RepoMap -> chooses files to inspect -> outputs full multi-file repository patch (G0 build gate).',
        },
        {
            'id': 'Codemod_Assisted_Native',
            'description': 'Receives identical raw issue + full file tree + AST/CST RepoMap + deterministic bounded-integer codemod tool; autonomously chooses codemod (metering discovery tokens) OR reads files and emits native multi-file patch.',
        },
        {
            'id': 'RDC_v32_FullDiscovery',
            'description': 'Receives identical raw issue + full file tree + AST/CST RepoMap + DeltaStore index; runs 1 metered autonomous discovery/route/binding call -> UNSUPPORTED stop, or deterministic Path 1/2 multi-file patch + frozen Z3/CST verification, or Path 3 scoped edit + public DeltaStore.compose_by_ref() + Z3 CEGIS (up to 2 repair turns) + full-repo V_raw check.',
        },
    ],
    'models': {
        'frontier_mid': ['claude-sonnet-5-5', 'gpt-6.2-sol'],
        'lightweight': ['claude-haiku-5-5', 'gpt-6-luna'],
    },
    'tasks': [
        {
            'task_id': 'FC_J1',
            'sequence': 'SeqA_Banking_Account',
            'repo': 'BankingPortal-API',
            'language': 'java',
            'depends_on': None,
            'expected_route_ground_truth': 'PATH_2_ENUM_POLICY',
            'in_scope_gradable': True,
            'issue_text': (
                'Add an `accountTier` field of a new enum `AccountTier` (values: `STANDARD`, `PREMIUM`, `FROZEN`; '
                'defaulting to `AccountTier.STANDARD`) to the banking portal `Account` JPA entity without removing '
                'or altering any existing fields, defaults, or annotations. Also add a Spring `@Service` class '
                '`AccountTierService` in the service package with method '
                '`public Account updateAccountTier(Account account, String rawTier)` that parses `rawTier` '
                'case-insensitively (`STANDARD`, `PREMIUM`, `FROZEN`, throwing `IllegalArgumentException` on '
                'unrecognized non-blank strings). When `rawTier` is `null` or blank, preserve the account\'s '
                'existing `accountTier` (defaulting to `STANDARD` only if currently `null`). Mutate and return '
                'the same `Account` instance leaving all other account fields unchanged.'
            ),
            'authorized_paths': [
                'src/main/java/com/webapp/bankingportal/entity/Account.java',
                'src/main/java/com/webapp/bankingportal/entity/AccountTier.java',
                'src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            ],
        },
        {
            'task_id': 'FC_J2',
            'sequence': 'SeqA_Banking_Account',
            'repo': 'BankingPortal-API',
            'language': 'java',
            'depends_on': 'FC_J1',
            'expected_route_ground_truth': 'PATH_3_COMPOSED_EDIT',
            'in_scope_gradable': True,
            'issue_text': (
                'Follow up on the `Account` tier feature (`FC_J1`): add a nullable `String freezeReason` field '
                'to the `Account` JPA entity (preserving all existing fields and annotations) and add method '
                '`public Account updateAccountTierWithReason(Account account, String rawTier, String reason)` to '
                '`AccountTierService` (keeping `updateAccountTier` intact). Reuse the exact omission behavior '
                'established for `accountTier` (null/blank `rawTier` preserves the current tier). Whenever the '
                'account transitions into `FROZEN` (i.e., old tier was NOT `FROZEN` and new tier IS `FROZEN`), '
                'require `reason` to be non-null and non-blank (otherwise throw `IllegalArgumentException`) and '
                'store `reason` in `freezeReason`. When already `FROZEN` and `rawTier` is null/blank, keep '
                '`FROZEN` without requiring a new `reason` and preserve the existing `freezeReason`. When not '
                'transitioning into `FROZEN`, preserve the existing `freezeReason` as an audit trail. Mutate and '
                'return the same `Account` instance leaving all other fields unchanged.'
            ),
            'authorized_paths': [
                'src/main/java/com/webapp/bankingportal/entity/Account.java',
                'src/main/java/com/webapp/bankingportal/entity/AccountTier.java',
                'src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            ],
        },
        {
            'task_id': 'FC_J3',
            'sequence': 'SeqA_Banking_Account',
            'repo': 'BankingPortal-API',
            'language': 'java',
            'depends_on': None,
            'expected_route_ground_truth': 'PATH_1_BOUNDED_INT',
            'codemod_eligible': True,
            'in_scope_gradable': True,
            'issue_text': (
                'Add an integer field `int dailyTransferLimitPct = 50;` to the `Account` JPA entity without '
                'altering any existing fields or annotations, and add a Spring `@Service` class '
                '`AccountLimitService` in the service package with method '
                '`public Account updateDailyTransferLimitPct(Account account, int pct)` that accepts integer '
                'percentages in `[1, 100]` (throwing `IllegalArgumentException` if `< 1` or `> 100`), updates '
                '`dailyTransferLimitPct`, and returns the same `Account` instance leaving all other fields unchanged.'
            ),
            'authorized_paths': [
                'src/main/java/com/webapp/bankingportal/entity/Account.java',
                'src/main/java/com/webapp/bankingportal/service/AccountLimitService.java',
            ],
        },
        {
            'task_id': 'FC_J4',
            'sequence': 'SeqB_Banking_Transaction',
            'repo': 'BankingPortal-API',
            'language': 'java',
            'depends_on': None,
            'expected_route_ground_truth': 'PATH_2_ENUM_POLICY',
            'in_scope_gradable': True,
            'issue_text': (
                'Compliance team request: add a `reviewState` field of a new enum `ReviewState` (values: '
                '`PENDING`, `APPROVED`, `FLAGGED`; defaulting to `ReviewState.PENDING`) to the `Transaction` JPA '
                'entity without removing or altering any existing fields or annotations. Also add a Spring '
                '`@Service` class `TransactionReviewService` in the service package with method '
                '`public Transaction updateReviewState(Transaction tx, String rawState)` that parses `rawState` '
                'case-insensitively (`PENDING`, `APPROVED`, `FLAGGED`; throwing `IllegalArgumentException` on '
                'unrecognized non-blank strings). Critical compliance rule: when `rawState` is `null` or blank, '
                'DO NOT preserve the previous review state — explicitly reset `reviewState` back to '
                '`ReviewState.PENDING` so unconfirmed re-submissions re-enter the review queue. Mutate and return '
                'the same `Transaction` instance leaving all other fields unchanged.'
            ),
            'authorized_paths': [
                'src/main/java/com/webapp/bankingportal/entity/Transaction.java',
                'src/main/java/com/webapp/bankingportal/entity/ReviewState.java',
                'src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            ],
        },
        {
            'task_id': 'FC_J5',
            'sequence': 'SeqB_Banking_Transaction',
            'repo': 'BankingPortal-API',
            'language': 'java',
            'depends_on': 'FC_J4',
            'expected_route_ground_truth': 'PATH_3_COMPOSED_EDIT',
            'in_scope_gradable': True,
            'issue_text': (
                'Follow up on transaction compliance review (`FC_J4`): add a nullable `String reviewerNote` field '
                'to the `Transaction` JPA entity (preserving all existing fields and annotations) and add method '
                '`public Transaction updateReviewWithNote(Transaction tx, String rawState, String note)` to '
                '`TransactionReviewService` (keeping `updateReviewState` intact). Preserve the exact prior '
                'omission policy for `reviewState` (null/blank `rawState` MUST reset `reviewState` to '
                '`ReviewState.PENDING`). Whenever the resulting `reviewState` is `FLAGGED`, require `note` to be '
                'non-null and non-blank (otherwise throw `IllegalArgumentException`) and store `note` in '
                '`reviewerNote`; when the resulting state is `PENDING` or `APPROVED`, preserve the existing '
                '`reviewerNote` for audit history. Mutate and return the same `Transaction` instance leaving all '
                'other fields unchanged.'
            ),
            'authorized_paths': [
                'src/main/java/com/webapp/bankingportal/entity/Transaction.java',
                'src/main/java/com/webapp/bankingportal/entity/ReviewState.java',
                'src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            ],
        },
        {
            'task_id': 'FC_J6',
            'sequence': 'SeqB_Banking_Transaction',
            'repo': 'BankingPortal-API',
            'language': 'java',
            'depends_on': None,
            'expected_route_ground_truth': 'UNSUPPORTED',
            'in_scope_gradable': False,
            'issue_text': (
                'Configure a distributed Redis Streams consumer group for banking payment webhook events with '
                'exponential backoff retry (`1s -> 2s -> 4s -> 8s`), dead-letter stream routing after 5 failed '
                'deliveries, and Prometheus delivery-latency histograms.'
            ),
            'authorized_paths': [],
        },
        {
            'task_id': 'FC_T1',
            'sequence': 'SeqC_Express_User',
            'repo': 'express-typescript',
            'language': 'typescript',
            'depends_on': None,
            'expected_route_ground_truth': 'PATH_2_ENUM_POLICY',
            'in_scope_gradable': True,
            'issue_text': (
                'Extend the Express boilerplate `UserSchema` in `userModel.ts` with an optional `accountStatus` '
                'field restricted to `"active" | "suspended" | "pending"` (keeping existing `UserRepository` '
                'fixtures valid under strict TypeScript). Add a policy module `src/api/user/userPolicy.ts` '
                'exporting `export function updateUserStatus(existing: User, rawStatus?: string | null): User`. '
                'Accept `"active"`, `"suspended"`, or `"pending"`; throw `Error` on any other non-null/non-undefined '
                'string. When `rawStatus` is `null` or `undefined`, preserve `existing.accountStatus`. '
                'Return a new object using object spread (`{ ...existing, ... }`) so all existing and extra '
                'runtime properties on `existing` are preserved intact.'
            ),
            'authorized_paths': [
                'src/api/user/userModel.ts',
                'src/api/user/userPolicy.ts',
            ],
        },
        {
            'task_id': 'FC_T2',
            'sequence': 'SeqC_Express_User',
            'repo': 'express-typescript',
            'language': 'typescript',
            'depends_on': None,
            'expected_route_ground_truth': 'PATH_1_BOUNDED_INT',
            'codemod_eligible': True,
            'in_scope_gradable': True,
            'issue_text': (
                'Extend the Express boilerplate `UserSchema` in `userModel.ts` with an optional `maxSessions` '
                'numeric field (keeping existing `UserRepository` fixtures valid under strict TypeScript). '
                'Add a policy module `src/api/user/userPolicy.ts` exporting '
                '`export function updateUserMaxSessions(existing: User, limit: number): User` that accepts '
                'limits in `[1, 10]` (throwing `Error` if `< 1` or `> 10`) and returns a spread copy of '
                '`existing` with `maxSessions: limit` while preserving all other runtime properties.'
            ),
            'authorized_paths': [
                'src/api/user/userModel.ts',
                'src/api/user/userPolicy.ts',
            ],
        },
    ],
}


def lock_preregistration() -> str:
    payload = json.dumps(PREREGISTRATION_V32, indent=2, sort_keys=True) + '\n'
    PREREG_JSON.write_text(payload, encoding='utf-8')
    digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    PREREG_SHA.write_text(f'{digest}  PREREGISTRATION_V32.json\n', encoding='utf-8')
    return digest


def verify_preregistration() -> str:
    if not PREREG_JSON.exists() or not PREREG_SHA.exists():
        raise FileNotFoundError('PREREGISTRATION_V32.json or .sha256 missing')
    actual = hashlib.sha256(PREREG_JSON.read_bytes()).hexdigest()
    expected = PREREG_SHA.read_text(encoding='utf-8').strip().split()[0]
    if actual != expected:
        raise RuntimeError(f'PREREGISTRATION_V32 tamper! expected={expected} actual={actual}')
    return actual


if __name__ == '__main__':
    import sys
    if '--verify' in sys.argv:
        d = verify_preregistration()
        print(f'[PREREGISTRATION_V32 VERIFIED OK] sha256={d}')
    else:
        d = lock_preregistration()
        print(f'[PREREGISTRATION_V32 LOCKED] 8 full-checkout tasks -> {PREREG_JSON}')
        print(f'  SHA-256: {d}')
