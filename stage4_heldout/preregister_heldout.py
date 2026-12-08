"""Phase 1: Blinded Pre-Registration of Unseen Repos, 20 Consecutive Java Commits, and 15 Sequential Tickets.

Executed STRICTLY AFTER `FROZEN_VERIFIER_MANIFEST.sha256` is locked and STRICTLY BEFORE
inspecting any commit diff of the 20 held-out commits. Writes immutable `PREREGISTRATION.json`
and `PREREGISTRATION.sha256`.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPOS_DIR = HERE / 'repos'
PREREG_JSON = HERE / 'PREREGISTRATION.json'
PREREG_SHA = HERE / 'PREREGISTRATION.sha256'

sys.path.insert(0, str(HERE))
from freeze_verifier import verify_freeze

EXCLUDED_TRAINING_REPOS = {
    'spring-petclinic',
    'spring-petclinic-rest',
    'spring-boot-realworld',
    'bulletproof-react',
}

UNSEEN_REPOS = [
    {
        'name': 'BankingPortal-API',
        'url': 'https://github.com/abhi9720/BankingPortal-API',
        'language': 'Java 17 (Spring Boot Maven)',
        'role': 'Exp3_Commits_10 + Exp1_Seq1_Seq2',
    },
    {
        'name': 'alovoa',
        'url': 'https://github.com/Alovoa/alovoa',
        'language': 'Java 17 (Spring Boot Maven)',
        'role': 'Exp3_Commits_10 + Exp1_Seq3',
    },
    {
        'name': 'express-typescript',
        'url': 'https://github.com/edwinhern/express-typescript',
        'language': 'TypeScript 5.5 (Express + Zod)',
        'role': 'Exp1_Seq4_Seq5',
    },
]


def git_out(repo: Path, args: list[str]) -> str:
    return subprocess.check_output(['git', *args], cwd=repo, text=True).strip()


def extract_10_consecutive_java_commits(repo_name: str) -> list[dict]:
    repo = REPOS_DIR / repo_name
    raw = git_out(
        repo,
        ['log', '--no-merges', '-n', '10', '--format=%H\t%ad\t%s', '--date=short', '--', 'src/main/java'],
    )
    out = []
    for idx, line in enumerate(raw.splitlines(), 1):
        sha, cdate, subj = line.split('\t', 2)
        out.append({
            'index': idx,
            'repo': repo_name,
            'sha_full': sha,
            'sha_short': sha[:7],
            'commit_date': cdate,
            'subject': subj,
            'diff_inspected_at_preregistration': False,
        })
    assert len(out) == 10, f'Expected 10 commits in {repo_name}, got {len(out)}'
    return out


EXP1_SEQUENCES = [
    {
        'sequence_id': 'Seq1_Banking_Account',
        'repo': 'BankingPortal-API',
        'language': 'java',
        'entity': 'Account',
        'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Account.java',
        'tickets': [
            {
                'ticket_id': 'S1_T1',
                'order': 1,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_3_LOCAL_METHOD_EDIT',
                'codemod_eligible': False,
                'depends_on': None,
                'issue_title': 'Add Account.accountTier (STANDARD | PREMIUM | FROZEN) with preserve-on-omit update policy',
                'issue_description': (
                    'Add an `accountTier` enum field (`STANDARD`, `PREMIUM`, `FROZEN`, default `STANDARD`) to `Account` '
                    'and implement `updateAccountTier(Account account, String requestedTier)` on `AccountPolicyService`: '
                    'if `requestedTier` is null/omitted, preserve the existing `account.getAccountTier()`; if valid '
                    '(`STANDARD`, `PREMIUM`, `FROZEN`), set it; if invalid, reject with `IllegalArgumentException` without '
                    'mutating `account`. Preserve all other `Account` fields (`accountNumber`, `balance`, `branch`, `ifscCode`, etc.).'
                ),
            },
            {
                'ticket_id': 'S1_T2',
                'order': 2,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_3_LOCAL_METHOD_EDIT',
                'codemod_eligible': False,
                'depends_on': 'S1_T1',
                'issue_title': 'Require non-blank freezeReason when transitioning Account to FROZEN (depends on S1_T1)',
                'issue_description': (
                    'Building on S1_T1 (`Account.accountTier`), add a `freezeReason` field to `Account` and extend '
                    '`updateAccountTier(Account account, String requestedTier, String freezeReason)`: preserve S1_T1 omission '
                    'semantics (null `requestedTier` keeps prior tier), AND require non-blank `freezeReason` ONLY when the '
                    'account transitions from a non-FROZEN tier to `FROZEN` (an already-FROZEN account with omitted '
                    '`requestedTier` must succeed without demanding a new `freezeReason`). Preserve all other `Account` fields.'
                ),
            },
            {
                'ticket_id': 'S1_T3',
                'order': 3,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_1_ZERO_MODEL_CALLS',
                'codemod_eligible': True,
                'depends_on': None,
                'issue_title': 'Add Account.dailyTransferLimitPct bounded integer [1, 100]',
                'issue_description': (
                    'Add integer field `dailyTransferLimitPct` to `Account` and handler `updateDailyTransferLimitPct(Account account, Integer pct)`: '
                    'if `pct == null` or `pct < 1` or `pct > 100`, throw `IllegalArgumentException` without mutating `account`; '
                    'otherwise set `dailyTransferLimitPct = pct` while preserving all other fields on `Account`.'
                ),
            },
        ],
    },
    {
        'sequence_id': 'Seq2_Banking_Transaction',
        'repo': 'BankingPortal-API',
        'language': 'java',
        'entity': 'Transaction',
        'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Transaction.java',
        'tickets': [
            {
                'ticket_id': 'S2_T1',
                'order': 1,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_2_SINGLE_BINDING_CALL',
                'codemod_eligible': False,
                'depends_on': None,
                'issue_title': 'Add Transaction.reviewState (PENDING | APPROVED | FLAGGED) resetting omitted updates to PENDING',
                'issue_description': (
                    'Unstructured compliance request: transactions now need a review workflow state (`PENDING`, `APPROVED`, `FLAGGED`) '
                    'stored on `Transaction` (`reviewState`). Implement `updateReviewState(Transaction tx, String requestedState)` on '
                    '`TransactionReviewService`: unlike S1_T1, whenever `requestedState` is null/omitted during an update, reset '
                    '`reviewState` to `PENDING` (explicit literal fallback); reject unknown state values with `IllegalArgumentException` '
                    'without mutating `tx`; preserve `amount`, `transactionType`, `transactionDate`, and all other fields.'
                ),
            },
            {
                'ticket_id': 'S2_T2',
                'order': 2,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_3_LOCAL_METHOD_EDIT',
                'codemod_eligible': False,
                'depends_on': 'S2_T1',
                'issue_title': 'Require reviewerNote when flagging a Transaction (reusing S2_T1 literal-PENDING policy)',
                'issue_description': (
                    'Building on S2_T1 (`Transaction.reviewState`), add `reviewerNote` to `Transaction` and extend '
                    '`updateReviewState(Transaction tx, String requestedState, String reviewerNote)`: retain S2_T1 literal-PENDING '
                    'reset on null `requestedState` (so omitting `requestedState` resets even a `FLAGGED` transaction back to `PENDING` '
                    'without requiring `reviewerNote`), AND whenever `requestedState` is `FLAGGED`, require non-blank `reviewerNote` '
                    '(rejecting blank/null notes with `IllegalArgumentException` without mutating `tx`).'
                ),
            },
            {
                'ticket_id': 'S2_T3',
                'order': 3,
                'expected_stratum': 'out_of_stratum',
                'expected_rdc_path': 'UNSUPPORTED_OUT_OF_STRATUM',
                'codemod_eligible': False,
                'depends_on': 'S2_T2',
                'issue_title': 'Async exponential-backoff fraud webhook dispatcher for flagged transactions',
                'issue_description': (
                    'Implement a non-blocking scheduled retry queue using Redis Streams and CompletableFuture with jittered '
                    'exponential backoff (5 retries, dead-letter topic) to POST signed HMAC-SHA256 webhooks to an external '
                    'fraud-scoring endpoint whenever a transaction is flagged.'
                ),
            },
        ],
    },
    {
        'sequence_id': 'Seq3_Alovoa_Moderation',
        'repo': 'alovoa',
        'language': 'java',
        'entity': 'UserReport',
        'entity_file': 'src/main/java/com/nonononoki/alovoa/entity/user/UserReport.java',
        'tickets': [
            {
                'ticket_id': 'S3_T1',
                'order': 1,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_3_LOCAL_METHOD_EDIT',
                'codemod_eligible': False,
                'depends_on': None,
                'issue_title': 'RBAC-guarded UserReport.moderationState (OPEN | ESCALATED | DISMISSED)',
                'issue_description': (
                    'Add `moderationState` (`OPEN`, `ESCALATED`, `DISMISSED`) to `UserReport` and implement '
                    '`updateModerationState(UserReport report, String actorRole, String requestedState)` on `ModerationService`: '
                    'ONLY callers with `actorRole` equal to `ADMIN` or `MODERATOR` may update (otherwise throw `SecurityException` '
                    'without mutation); if `requestedState` is null, preserve existing `moderationState`; reject invalid values with '
                    '`IllegalArgumentException`; preserve `comment`, `date`, `userFrom`, `userTo`, and all other fields.'
                ),
            },
            {
                'ticket_id': 'S3_T2',
                'order': 2,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_3_LOCAL_METHOD_EDIT',
                'codemod_eligible': False,
                'depends_on': 'S3_T1',
                'issue_title': 'Require resolutionNote when dismissing a UserReport (retaining S3_T1 RBAC guard)',
                'issue_description': (
                    'Building on S3_T1 (`UserReport.moderationState`), add `resolutionNote` to `UserReport` and extend '
                    '`updateModerationState(UserReport report, String actorRole, String requestedState, String resolutionNote)`: '
                    'keep S3_T1 RBAC (`ADMIN` or `MODERATOR` only) and preserve-on-omit behavior, AND require non-blank '
                    '`resolutionNote` when transitioning from a non-DISMISSED state to `DISMISSED`.'
                ),
            },
            {
                'ticket_id': 'S3_T3',
                'order': 3,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_1_ZERO_MODEL_CALLS',
                'codemod_eligible': True,
                'depends_on': None,
                'issue_title': 'Add UserSettings.maxSearchRadiusKm bounded integer [5, 200]',
                'issue_description': (
                    'Add integer field `maxSearchRadiusKm` to `UserSettings` and handler '
                    '`updateMaxSearchRadiusKm(UserSettings settings, Integer radiusKm)`: reject null, `< 5`, or `> 200` with '
                    '`IllegalArgumentException` without mutating `settings`; otherwise set `maxSearchRadiusKm = radiusKm` while '
                    'preserving `emailLike`, `emailChat`, `user`, and all other fields.'
                ),
            },
        ],
    },
    {
        'sequence_id': 'Seq4_ExpressTS_UserLifecycle',
        'repo': 'express-typescript',
        'language': 'typescript',
        'entity': 'User',
        'entity_file': 'src/api/user/userModel.ts',
        'tickets': [
            {
                'ticket_id': 'S4_T1',
                'order': 1,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_2_SINGLE_BINDING_CALL',
                'codemod_eligible': False,
                'depends_on': None,
                'issue_title': 'Add User.accountStatus ("active" | "suspended" | "pending") with preserve-on-omit',
                'issue_description': (
                    'Unstructured product ticket: add `accountStatus` (`"active" | "suspended" | "pending"`) to the `User` '
                    'update handler `updateUserStatus(existing, input)` in `express-typescript`: when `input.accountStatus` is '
                    'undefined, preserve `existing.accountStatus`; reject unknown status strings by throwing `Error`; return a '
                    'new object preserving all existing properties (`id`, `name`, `email`, `age`, `createdAt`, `updatedAt`, and '
                    'any additional unknown row properties via object spread).'
                ),
            },
            {
                'ticket_id': 'S4_T2',
                'order': 2,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_3_LOCAL_METHOD_EDIT',
                'codemod_eligible': False,
                'depends_on': 'S4_T1',
                'issue_title': 'Require suspensionReason when transitioning User to "suspended" (depends on S4_T1)',
                'issue_description': (
                    'Building on S4_T1 (`User.accountStatus`), extend `updateUserStatus(existing, input)` to accept optional '
                    '`suspensionReason`: preserve S4_T1 omission semantics, AND require non-blank `suspensionReason` ONLY when '
                    'transitioning from a non-suspended status into `"suspended"` (an already-suspended user with omitted '
                    '`accountStatus` must succeed without demanding a new reason). Preserve all other open-row properties.'
                ),
            },
            {
                'ticket_id': 'S4_T3',
                'order': 3,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_1_ZERO_MODEL_CALLS',
                'codemod_eligible': True,
                'depends_on': None,
                'issue_title': 'Add User.maxSessions bounded integer [1, 10]',
                'issue_description': (
                    'Implement `updateUserMaxSessions(existing, input)` enforcing integer `maxSessions` in `[1, 10]` '
                    '(reject undefined, non-integer, `< 1`, or `> 10` by throwing `Error`); preserve all other existing '
                    'properties on `User` via open-row spread.'
                ),
            },
        ],
    },
    {
        'sequence_id': 'Seq5_ExpressTS_RBAC_RateLimit',
        'repo': 'express-typescript',
        'language': 'typescript',
        'entity': 'User',
        'entity_file': 'src/api/user/userModel.ts',
        'tickets': [
            {
                'ticket_id': 'S5_T1',
                'order': 1,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_3_LOCAL_METHOD_EDIT',
                'codemod_eligible': False,
                'depends_on': None,
                'issue_title': 'Admin-only User.verificationLevel ("unverified" | "email" | "kyc") resetting omitted to "unverified"',
                'issue_description': (
                    'Implement `updateUserVerification(existing, input, actorRole)` in `express-typescript`: ONLY callers with '
                    '`actorRole === "admin"` may update (otherwise throw `Error("Forbidden")`); if `input.verificationLevel` is '
                    'undefined, reset to `"unverified"` (literal fallback); reject invalid values; preserve all other properties.'
                ),
            },
            {
                'ticket_id': 'S5_T2',
                'order': 2,
                'expected_stratum': 'in_stratum',
                'expected_rdc_path': 'PATH_1_ZERO_MODEL_CALLS',
                'codemod_eligible': True,
                'depends_on': None,
                'issue_title': 'Add User.rateLimitQuota bounded integer [10, 1000]',
                'issue_description': (
                    'Implement `updateUserRateLimitQuota(existing, input)` enforcing integer `rateLimitQuota` in `[10, 1000]` '
                    '(reject undefined, non-integer, `< 10`, or `> 1000` by throwing `Error`); preserve all other existing '
                    'properties via open-row spread.'
                ),
            },
            {
                'ticket_id': 'S5_T3',
                'order': 3,
                'expected_stratum': 'out_of_stratum',
                'expected_rdc_path': 'UNSUPPORTED_OUT_OF_STRATUM',
                'codemod_eligible': False,
                'depends_on': 'S5_T2',
                'issue_title': 'Distributed Redis Lua sliding-window token-bucket rate limiter across cluster workers',
                'issue_description': (
                    'Replace in-memory `rateLimiter.ts` with a distributed Redis Lua atomic script implementing sliding-window '
                    'token-bucket bursts across multi-process Node cluster workers with graceful degradation on Redis failover.'
                ),
            },
        ],
    },
]


def main() -> None:
    if PREREG_JSON.exists() and '--force' not in sys.argv:
        raise RuntimeError(f'Refusing to overwrite existing pre-registration {PREREG_JSON}.')
    freeze_info = verify_freeze()
    repos_meta = []
    for r in UNSEEN_REPOS:
        assert r['name'] not in EXCLUDED_TRAINING_REPOS, f'Training repo leaked: {r["name"]}'
        rp = REPOS_DIR / r['name']
        assert rp.exists(), f'Missing cloned repo {rp}'
        repos_meta.append({
            **r,
            'head_commit_sha': git_out(rp, ['rev-parse', 'HEAD']),
        })

    commits_20 = (
        extract_10_consecutive_java_commits('BankingPortal-API')
        + extract_10_consecutive_java_commits('alovoa')
    )
    total_tickets = sum(len(s['tickets']) for s in EXP1_SEQUENCES)
    assert len(commits_20) == 20
    assert total_tickets == 15

    payload = {
        'protocol': 'RDC_v3.1_Blinded_Preregistration',
        'preregistered_at_utc': datetime.now(timezone.utc).isoformat(),
        'frozen_verifier_manifest_sha256': freeze_info['manifest_sha256'],
        'frozen_verifier_at_utc': freeze_info['frozen_at_utc'],
        'excluded_training_repos': sorted(EXCLUDED_TRAINING_REPOS),
        'unseen_repos': repos_meta,
        'exp3_heldout_20_java_commits': commits_20,
        'exp1_unseen_5_sequences_15_tickets': EXP1_SEQUENCES,
        'exp1_model_tiers': {
            'frontier_mid_tier': ['claude-sonnet-5-5', 'gpt-6.2-sol'],
            'lightweight_tier': ['claude-haiku-5-5', 'gpt-6-luna'],
        },
        'summary_counts': {
            'unseen_repos': len(repos_meta),
            'exp3_consecutive_java_commits': len(commits_20),
            'exp1_sequences': len(EXP1_SEQUENCES),
            'exp1_tickets_total': total_tickets,
            'exp1_tickets_in_stratum': sum(1 for s in EXP1_SEQUENCES for t in s['tickets'] if t['expected_stratum'] == 'in_stratum'),
            'exp1_tickets_out_of_stratum': sum(1 for s in EXP1_SEQUENCES for t in s['tickets'] if t['expected_stratum'] == 'out_of_stratum'),
            'exp1_codemod_eligible_tickets': sum(1 for s in EXP1_SEQUENCES for t in s['tickets'] if t['codemod_eligible']),
        },
    }
    text = json.dumps(payload, indent=2) + '\n'
    PREREG_JSON.write_text(text)
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()
    PREREG_SHA.write_text(f'{digest}  stage4_heldout/PREREGISTRATION.json\n')
    print(f'[PREREGISTRATION LOCKED] -> {PREREG_JSON}')
    print(f'  PREREGISTRATION SHA-256 : {digest}')
    print(f'  Frozen Verifier SHA-256 : {freeze_info["manifest_sha256"]}')
    print('  Counts:', json.dumps(payload['summary_counts']))


if __name__ == '__main__':
    main()
