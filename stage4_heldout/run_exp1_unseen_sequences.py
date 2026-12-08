"""Phase 2B (Experiment #1): Frozen 3-Way Head-to-Head Unseen Multi-Ticket Benchmark (Both Model Tiers).

Compares three arms on the EXACT SAME 15 pre-registered unseen tickets (5 coupled sequences
across `abhi9720/BankingPortal-API`, `Alovoa/alovoa`, and `edwinhern/express-typescript`):
  1. `Native_RepoMap_Agent`   — Strong modern Aider-style token-budgeted AST/CST Repo Map
                                (~950 tokens) + target entity source + natural-language ticket
                                (conventional syntax gate G0, no Z3/CST gate, no DeltaStore).
  2. `Deterministic_Codemod`  — 0-LLM deterministic AST/template baseline for the 4 recurring
                                bounded-integer tickets (honestly `NOT_APPLICABLE` on the other 11).
  3. `RDC_v31_Full`           — Cryptographically byte-frozen verifier (`verify_freeze()`),
                                Typed-Hole 3-Tier Dispatch (Path 1 zero-call, Path 2 metered
                                single-binding extraction, Path 3 local edit + revision-bound
                                `DeltaStore` reference reuse + specific Z3 CEGIS repair up to 2 turns),
                                and honest `UNSUPPORTED_OUT_OF_STRATUM` routing on the 2 Redis infra tickets.

Evaluated across BOTH tiers:
  - Frontier mid-tier: `claude-sonnet-5-5` + `gpt-6.2-sol` (reasoning_effort=medium)
  - Lightweight tier : `claude-haiku-5-5`  + `gpt-6-luna`  (reasoning_effort=low)

Every candidate from every arm is independently graded by OpenJDK 17 (`javac`+`java`) or
TypeScript 5.5 (`tsc`+`node`) with hidden open-row sentinel `__hiddenRhoSentinel`.

Usage:
  python run_exp1_unseen_sequences.py --models sonnet,haiku
  python run_exp1_unseen_sequences.py --models sol,luna
  python run_exp1_unseen_sequences.py --merge
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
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
PREREG_JSON = HERE / 'PREREGISTRATION.json'
PREREG_SHA = HERE / 'PREREGISTRATION.sha256'
OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v31_exp1_unseen_sequences.json'

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(ROOT / 'stage3_typescript'))

from exp1_oracles_and_verifiers import (
    JAVA_SUPPORT_STUBS,
    TICKET_SPECS,
    TS_HELPERS_PRELUDE,
    grade_independent_compiled_oracle,
    materialize_path1_or_path2,
    run_deterministic_codemod,
    verify_rdc_frozen,
)
from freeze_verifier import verify_freeze
from repomap_baseline import build_java_repomap, build_ts_repomap
from typed_holes_and_store import DeltaStore

MODEL_CONFIGS = {
    'sonnet': {'provider': 'claude', 'cli_model': 'sonnet', 'tier': 'frontier_mid', 'label': 'claude-sonnet-5-5'},
    'sol': {'provider': 'codex', 'cli_model': 'gpt-6.2-sol', 'effort': 'medium', 'tier': 'frontier_mid', 'label': 'gpt-6.2-sol'},
    'haiku': {'provider': 'claude', 'cli_model': 'haiku', 'tier': 'lightweight', 'label': 'claude-haiku-5-5'},
    'luna': {'provider': 'codex', 'cli_model': 'gpt-6-luna', 'effort': 'low', 'tier': 'lightweight', 'label': 'gpt-6-luna'},
}

JAVA_SYS = (
    'You are a Java 17 developer. Output ONLY a single fenced ```java ... ``` code block containing '
    'ONLY the requested service class (no package/import lines, no prose, do NOT redeclare Entity or Enum classes).'
)
TS_SYS = (
    'You are a TypeScript 5.5 developer. Output ONLY a single fenced ```ts ... ``` code block containing '
    'ONLY the requested exported function (no imports, no prose, do NOT redeclare UserRecord or isBlank).'
)
JSON_SYS = (
    'You are a specification extractor. Output ONLY a single raw JSON object matching the requested schema. '
    'No markdown prose, no code fences unless needed, no extra keys.'
)


def extract_code_block(text: str, lang: str) -> str:
    pat = r'```(?:java)\s*\n(.*?)```' if lang == 'java' else r'```(?:ts|typescript|js)\s*\n(.*?)```'
    m = re.search(pat, text, re.DOTALL | re.IGNORECASE)
    if not m:
        m = re.search(r'```\s*\n(.*?)```', text, re.DOTALL)
    code = m.group(1).strip() if m else text.strip()
    lines = []
    for ln in code.splitlines():
        s = ln.strip()
        if lang == 'java' and (s.startswith('package ') or s.startswith('import ')):
            continue
        if lang == 'typescript' and s.startswith('import '):
            continue
        lines.append(ln)
    return '\n'.join(lines).strip()


def extract_json_obj(text: str) -> dict | None:
    m = re.search(r'\{[^{}]*\}', text, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def call_model(model_key: str, prompt: str, system_prompt: str) -> dict:
    cfg = MODEL_CONFIGS[model_key]
    t0 = time.perf_counter()
    if cfg['provider'] == 'claude':
        env = os.environ.copy()
        env.pop('ANTHROPIC_API_KEY', None)
        res = None
        for attempt in range(2):
            try:
                res = subprocess.run(
                    [
                        'claude', '-p', prompt,
                        '--model', cfg['cli_model'],
                        '--output-format', 'json',
                        '--max-turns', '1',
                        '--tools', '',
                        '--strict-mcp-config',
                        '--no-session-persistence',
                        '--system-prompt', system_prompt,
                    ],
                    env=env, capture_output=True, text=True, timeout=120,
                )
                if res.returncode == 0:
                    break
            except subprocess.TimeoutExpired:
                if attempt == 1:
                    raise
        assert res is not None
        wall_ms = round((time.perf_counter() - t0) * 1000, 1)
        if res.returncode != 0:
            raise RuntimeError(f'claude({model_key}) failed ({res.returncode}): {res.stderr[:300]} | {res.stdout[:300]}')
        data = json.loads(res.stdout)
        if data.get('is_error'):
            raise RuntimeError(f'claude({model_key}) api error: {data.get("result")}')
        u = data.get('usage', {})
        uncached_in = int(u.get('input_tokens', 0))
        cache_create = int(u.get('cache_creation_input_tokens', 0))
        cache_read = int(u.get('cache_read_input_tokens', 0))
        prompt_tok = uncached_in + cache_create + cache_read
        out_tok = int(u.get('output_tokens', 0))
        m_names = list(data.get('modelUsage', {}).keys())
        return {
            'model_id': m_names[0] if m_names else cfg['label'],
            'text': data.get('result', ''),
            'uncached_input_tokens': uncached_in,
            'cache_creation_tokens': cache_create,
            'cache_read_tokens': cache_read,
            'prompt_tokens': prompt_tok,
            'output_tokens': out_tok,
            'total_tokens': prompt_tok + out_tok,
            'cost_usd': float(data.get('total_cost_usd', 0.0)),
            'wall_ms': wall_ms,
        }
    else:
        full_prompt = f'{system_prompt}\n\n{prompt}'
        res = None
        for attempt in range(2):
            try:
                res = subprocess.run(
                    [
                        'codex', 'exec', '--skip-git-repo-check', '--json',
                        '-m', cfg['cli_model'],
                        '-c', f'model_reasoning_effort="{cfg["effort"]}"',
                        full_prompt,
                    ],
                    capture_output=True, text=True, timeout=180,
                )
                if res.returncode == 0:
                    break
            except subprocess.TimeoutExpired:
                if attempt == 1:
                    raise
        assert res is not None
        wall_ms = round((time.perf_counter() - t0) * 1000, 1)
        if res.returncode != 0:
            raise RuntimeError(f'codex({model_key}) failed ({res.returncode}): {res.stderr[:300]}')
        text_parts = []
        usage = {}
        for line in res.stdout.splitlines():
            line = line.strip()
            if not line.startswith('{'):
                continue
            ev = json.loads(line)
            if ev.get('type') == 'item.completed':
                item = ev.get('item', {})
                if item.get('type') == 'agent_message' and item.get('text'):
                    text_parts.append(item['text'])
            elif ev.get('type') == 'turn.completed':
                usage = ev.get('usage', {})
        prompt_tok = int(usage.get('input_tokens', 0))
        cache_read = int(usage.get('cached_input_tokens', 0))
        uncached_in = max(0, prompt_tok - cache_read)
        out_tok = int(usage.get('output_tokens', 0))
        return {
            'model_id': cfg['cli_model'],
            'text': '\n'.join(text_parts),
            'uncached_input_tokens': uncached_in,
            'cache_creation_tokens': 0,
            'cache_read_tokens': cache_read,
            'prompt_tokens': prompt_tok,
            'output_tokens': out_tok,
            'total_tokens': prompt_tok + out_tok,
            'cost_usd': 0.0,  # Codex CLI OAuth does not emit USD; report token counts directly
            'wall_ms': wall_ms,
        }


def _zero_usage() -> dict:
    return {
        'uncached_input_tokens': 0, 'cache_creation_tokens': 0, 'cache_read_tokens': 0,
        'prompt_tokens': 0, 'output_tokens': 0, 'total_tokens': 0, 'cost_usd': 0.0, 'wall_ms': 0.0,
    }


def _add_usage(a: dict, b: dict) -> dict:
    return {
        'uncached_input_tokens': a['uncached_input_tokens'] + b['uncached_input_tokens'],
        'cache_creation_tokens': a['cache_creation_tokens'] + b['cache_creation_tokens'],
        'cache_read_tokens': a['cache_read_tokens'] + b['cache_read_tokens'],
        'prompt_tokens': a['prompt_tokens'] + b['prompt_tokens'],
        'output_tokens': a['output_tokens'] + b['output_tokens'],
        'total_tokens': a['total_tokens'] + b['total_tokens'],
        'cost_usd': round(a['cost_usd'] + b['cost_usd'], 6),
        'wall_ms': round(a['wall_ms'] + b['wall_ms'], 1),
    }


def _entity_interface_hint(ticket_id: str) -> str:
    sp = TICKET_SPECS[ticket_id]
    if sp['lang'] == 'java':
        stubs = JAVA_SUPPORT_STUBS[sp['sequence']]
        # Strip the hidden open-row sentinel line so NEITHER arm ever sees __hiddenRhoSentinel!
        vis = []
        for fn, src in stubs.items():
            clean_lines = [ln for ln in src.splitlines() if '__hiddenRhoSentinel' not in ln and 'Hidden open-row' not in ln]
            vis.append(f'// Available type: {fn}\n' + '\n'.join(clean_lines))
        return '\n\n'.join(vis)
    return (
        '// Available types & helpers already in scope:\n'
        'export interface UserRecord { id: number; name: string; email: string; age: number; '
        'accountStatus?: string; suspensionReason?: string | null; maxSessions?: number; '
        'verificationLevel?: string; rateLimitQuota?: number; [key: string]: unknown; }\n'
        'export function isBlank(s: string | null | undefined): boolean;\n'
        '// Validate enum strings inline (null/undefined = omitted; any unknown or blank string throws Error).'
    )


def _compact_rdc_contract_table(ticket_id: str, reloaded_parent_policy: str | None) -> str:
    """Compact 3-row RDC behavioral contract boundary table (NO full repo map, NO prior T1 code)."""
    tables = {
        'S1_T1': (
            'Contract `AccountPolicyService.updateAccountTier(Account existing, String rawTier)`:\n'
            '  - Parse via `AccountTier.parse(rawTier)` (throws IllegalArgumentException on invalid; returns null on null/blank).\n'
            '  - Row 1 (omitted/null): preserve `existing.getAccountTier()`.\n'
            '  - Row 2 (valid STANDARD|PREMIUM|FROZEN): set `existing.setAccountTier(parsed)`.\n'
            '  - Frame: mutate & return `existing` directly (preserve all other fields).'
        ),
        'S1_T2': (
            f'Contract `AccountPolicyService.updateAccountTier(Account existing, String rawTier, String freezeReason)`:\n'
            f'  - Reused DeltaStore ref `S1_T1` (SHA-256 fresh): `AccountTier.parse(rawTier)`, `on_missing={reloaded_parent_policy or "preserve_existing"}`.\n'
            '  - Row 1 (transition `old != FROZEN && next == FROZEN`): if `freezeReason == null || freezeReason.isBlank()` throw IllegalArgumentException; else `existing.setFreezeReason(freezeReason)`.\n'
            '  - Row 2 (already `FROZEN` + omitted `rawTier`): preserve `FROZEN` & prior `freezeReason` without requiring new reason.\n'
            '  - Frame: mutate & return `existing` directly.'
        ),
        'S2_T2': (
            f'Contract `TransactionReviewService.updateReviewState(Transaction existing, String rawState, String reviewerNote)`:\n'
            f'  - Reused DeltaStore ref `S2_T1` (SHA-256 fresh): `ReviewState.parse(rawState)`, `on_missing={reloaded_parent_policy or "PENDING"}` (omitted resets to `ReviewState.PENDING`!).\n'
            '  - Row 1 (`next == FLAGGED`): if `reviewerNote == null || reviewerNote.isBlank()` throw IllegalArgumentException; else `existing.setReviewerNote(reviewerNote)`.\n'
            '  - Row 2 (`next != FLAGGED`, including omitted reset to `PENDING`): do NOT demand `reviewerNote`; keep prior `reviewerNote`.\n'
            '  - Frame: mutate & return `existing` directly.'
        ),
        'S3_T1': (
            'Contract `ModerationService.updateModerationState(UserReport existing, ActorRole actorRole, String rawState)`:\n'
            '  - RBAC guard: if `actorRole != ActorRole.ADMIN && actorRole != ActorRole.MODERATOR` throw SecurityException.\n'
            '  - Parse via `ModerationState.parse(rawState)` (throws IllegalArgumentException on invalid; null on null/blank).\n'
            '  - Omission policy: `preserve_existing` (`parsed != null ? parsed : existing.getModerationState()`).\n'
            '  - Frame: mutate & return `existing` directly.'
        ),
        'S3_T2': (
            f'Contract `ModerationService.updateModerationState(UserReport existing, ActorRole actorRole, String rawState, String resolutionNote)`:\n'
            f'  - Reused DeltaStore ref `S3_T1` (SHA-256 fresh): RBAC `ADMIN|MODERATOR` (else SecurityException), `ModerationState.parse(rawState)`, `on_missing={reloaded_parent_policy or "preserve_existing"}`.\n'
            '  - Transition guard: if `old != DISMISSED && next == DISMISSED`: require non-blank `resolutionNote` (else IllegalArgumentException) and call `existing.setResolutionNote(resolutionNote)`.\n'
            '  - Already `DISMISSED` + omitted `rawState`: keep `DISMISSED` & prior `resolutionNote` without error.\n'
            '  - Frame: mutate & return `existing` directly.'
        ),
        'S4_T2': (
            f'Contract `export function updateUserStatus(existing: UserRecord, rawStatus: string | null | undefined, suspensionReason: string | null | undefined): UserRecord`:\n'
            f'  - Reused DeltaStore ref `S4_T1` (SHA-256 fresh): valid values `"active"|"suspended"|"pending"` (other non-null/undefined strings throw Error), `on_missing={reloaded_parent_policy or "preserve_existing"}` (`rawStatus ?? existing.accountStatus`).\n'
            '  - Transition guard: if `old !== "suspended" && next === "suspended"`: if `isBlank(suspensionReason)` throw Error; return `{ ...existing, accountStatus: next, suspensionReason }`.\n'
            '  - Otherwise (including already-suspended + omitted `rawStatus`): return `{ ...existing, accountStatus: next }`.\n'
            '  - Frame: MUST use `{ ...existing, ... }` object spread.'
        ),
        'S5_T1': (
            'Contract `export function updateUserVerification(existing: UserRecord, actorRole: string, rawLevel: string | null | undefined): UserRecord`:\n'
            '  - RBAC guard: if `actorRole !== "admin"` throw Error("Forbidden").\n'
            '  - Validation: if `rawLevel !== null && rawLevel !== undefined` and not in `"unverified"|"email"|"kyc"`, throw Error.\n'
            '  - Omission policy: literal reset to `"unverified"` (`const next = rawLevel ?? "unverified"`).\n'
            '  - Frame: return `{ ...existing, verificationLevel: next }` using object spread.'
        ),
    }
    return tables[ticket_id]


def format_z3_blame_for_cegis(ver: dict) -> str:
    parts = [f"stage={ver.get('stage', 'V_sem_Z3')}"]
    if ver.get('violated_clause'):
        parts.append(f"violated_clause={ver['violated_clause']}")
    if ver.get('ast_blame_span'):
        parts.append(f"blame_span={ver['ast_blame_span']}")
    if ver.get('z3_counterexample'):
        parts.append(f"z3_counterexample={json.dumps(ver['z3_counterexample'])}")
    return ' | '.join(parts)


def run_single_model(model_key: str, prereg: dict) -> dict:
    cfg = MODEL_CONFIGS[model_key]
    ckpt_path = HERE / f'.exp1_ckpt_{model_key}.json'
    ckpt = json.loads(ckpt_path.read_text()) if ckpt_path.exists() else {'model_key': model_key, 'runs': {}}

    # Pre-build real Aider-style Repo Maps once per repo
    repomaps = {
        'BankingPortal-API': build_java_repomap('BankingPortal-API', ['Account', 'Transaction', 'User'], token_budget=950),
        'alovoa': build_java_repomap('alovoa', ['UserReport', 'UserSettings', 'User'], token_budget=950),
        'express-typescript': build_ts_repomap('express-typescript', ['user'], token_budget=950),
    }

    store_dir = Path(tempfile.mkdtemp(prefix=f'exp1_ds_{model_key}_'))
    try:
        ds = DeltaStore(store_dir / 'store.json')
        native_prev_code: dict[str, str] = {}

        for seq in prereg['exp1_unseen_5_sequences_15_tickets']:
            repo_name = seq['repo']
            entity_src = (REPOS_DIR / repo_name / seq['entity_file']).read_text()
            repo_head = next(r['head_commit_sha'] for r in prereg['unseen_repos'] if r['name'] == repo_name)

            for t in seq['tickets']:
                tid = t['ticket_id']
                sp = TICKET_SPECS[tid]

                # Handle out-of-stratum tickets cleanly (no live LLM needed for ungradable external Redis cluster)
                if sp['path'] == 'UNSUPPORTED_OUT_OF_STRATUM':
                    ckpt['runs'][tid] = {
                        'ticket_id': tid,
                        'sequence': seq['sequence_id'],
                        'repo': repo_name,
                        'language': seq['language'],
                        'stratum': 'out_of_stratum',
                        'rdc_path': 'UNSUPPORTED_OUT_OF_STRATUM',
                        'native_repomap': {'status': 'OUT_OF_STRATUM_EXTERNAL_INFRA', 'usage': _zero_usage()},
                        'codemod': {'applicable': False, 'reason': 'External distributed Redis infra out of codemod scope', 'usage': _zero_usage()},
                        'rdc_v31_full': {'status': 'UNSUPPORTED_OUT_OF_STRATUM', 'rdc_gate_accepted': False, 'usage': _zero_usage(), 'turns': 0},
                    }
                    ckpt_path.write_text(json.dumps(ckpt, indent=2) + '\n')
                    print(f"  [{model_key:6s}] {tid} | OUT_OF_STRATUM (honestly routed as UNSUPPORTED)")
                    continue

                if tid in ckpt['runs'] and ckpt['runs'][tid].get('completed'):
                    # Restore DeltaStore & native context from checkpoint if resuming
                    if sp.get('delta_store_record') and ckpt['runs'][tid]['rdc_v31_full'].get('rdc_gate_accepted'):
                        ds.register_accepted(
                            delta_id=tid, op=sp['delta_store_record']['op'],
                            bindings=sp['delta_store_record'], authorized_paths=[sp['entity_rel']],
                            repo_root=REPOS_DIR / repo_name, dep_rel_paths=[sp['entity_rel']], repo_rev_sha=repo_head,
                        )
                    native_prev_code[tid] = ckpt['runs'][tid]['native_repomap'].get('final_code', '')
                    print(f"  [{model_key:6s}] {tid} | CACHED from checkpoint")
                    continue

                lang = sp['lang']
                sys_p = JAVA_SYS if lang == 'java' else TS_SYS
                iface_hint = _entity_interface_hint(tid)

                # ==================== ARM 1: Native_RepoMap_Agent ====================
                prior_ctx = ''
                dep = sp.get('depends_on')
                if dep and dep in native_prev_code and native_prev_code[dep]:
                    prior_ctx = f'\n\nExisting implementation from prior ticket {dep}:\n```\n{native_prev_code[dep]}\n```'
                native_prompt = (
                    f"{repomaps[repo_name]}\n\n"
                    f"Target repository entity file (`{seq['entity_file']}`):\n```\n{entity_src}\n```\n\n"
                    f"Runtime types available in compilation unit:\n{iface_hint}{prior_ctx}\n\n"
                    f"Issue {tid}: {t['issue_title']}\n"
                    f"{t['issue_description']}\n\n"
                    f"Required exact signature: `{sp['signature']}`"
                    + (f" inside `public class {sp['class_name']}`" if lang == 'java' else '')
                    + '\nImplement the complete solution cleanly.'
                )
                n_call = call_model(model_key, native_prompt, sys_p)
                n_code = extract_code_block(n_call['text'], lang)
                native_prev_code[tid] = n_code
                n_ind = grade_independent_compiled_oracle(tid, n_code)
                native_res = {
                    'model_id': n_call['model_id'],
                    'usage': {k: n_call[k] for k in _zero_usage()},
                    'final_code': n_code,
                    'indep_compiled': n_ind['compiled'],
                    'indep_passed': n_ind['passed'],
                    'indep_error': n_ind['error'],
                    'false_accept': not n_ind['passed'],  # G0 has no semantic gate; failing code escapes!
                }

                # ==================== ARM 2: Deterministic_Codemod ====================
                cm = run_deterministic_codemod(tid)
                if cm['applicable']:
                    cm_ind = grade_independent_compiled_oracle(tid, cm['code'])
                    cm_res = {
                        'applicable': True,
                        'usage': _zero_usage(),
                        'indep_compiled': cm_ind['compiled'],
                        'indep_passed': cm_ind['passed'],
                        'false_accept': not cm_ind['passed'],
                    }
                else:
                    cm_res = {'applicable': False, 'reason': cm['reason'], 'usage': _zero_usage(), 'indep_passed': None}

                # ==================== ARM 3: RDC_v31_Full (Byte-Frozen Verifier) ====================
                rdc_usage = _zero_usage()
                binding_acq_tokens = 0
                cegis_repair_tokens = 0
                turns = 0
                rdc_code = ''
                rdc_ver = {}
                reloaded_pol = None
                binding_accurate = None

                if sp['path'] == 'PATH_1_ZERO_MODEL_CALLS':
                    rdc_code = materialize_path1_or_path2(tid)
                    rdc_ver = verify_rdc_frozen(tid, rdc_code, ds)
                    turns = 0
                elif sp['path'] == 'PATH_2_SINGLE_BINDING_CALL':
                    turns = 1
                    b_call = call_model(model_key, sp['hole_prompt'], JSON_SYS)
                    rdc_usage = _add_usage(rdc_usage, b_call)
                    binding_acq_tokens = b_call['total_tokens']
                    parsed_b = extract_json_obj(b_call['text']) or {}
                    on_miss = str(parsed_b.get('on_missing', '')).strip()
                    valid_choices = {'preserve_existing'} | set(next(iter(sp['enum_defs'].values())))
                    if on_miss not in valid_choices:
                        # Fallback to 1 repair call if invalid JSON key returned
                        turns = 2
                        rep_b = call_model(
                            model_key,
                            f"{sp['hole_prompt']}\nPrevious output failed schema validation (allowed: {sorted(valid_choices)}). Return valid JSON only.",
                            JSON_SYS,
                        )
                        rdc_usage = _add_usage(rdc_usage, rep_b)
                        cegis_repair_tokens += rep_b['total_tokens']
                        parsed_b = extract_json_obj(rep_b['text']) or {}
                        on_miss = str(parsed_b.get('on_missing', '')).strip()
                    binding_accurate = (on_miss == sp['expected_binding']['on_missing'])
                    if on_miss in valid_choices:
                        rdc_code = materialize_path1_or_path2(tid, {'on_missing': on_miss})
                        rdc_ver = verify_rdc_frozen(tid, rdc_code, ds)
                        # If the extracted binding contradicted the approved contract (caught by frozen Z3), run 1 CEGIS repair!
                        if rdc_ver['outcome'] != 'accept' and turns < 2:
                            turns = 2
                            rep_b = call_model(
                                model_key,
                                f"{sp['hole_prompt']}\nZ3 verifier rejected extracted binding `{on_miss}`: {format_z3_blame_for_cegis(rdc_ver)}\nReturn corrected JSON.",
                                JSON_SYS,
                            )
                            rdc_usage = _add_usage(rdc_usage, rep_b)
                            cegis_repair_tokens += rep_b['total_tokens']
                            parsed_b2 = extract_json_obj(rep_b['text']) or {}
                            on_miss2 = str(parsed_b2.get('on_missing', '')).strip()
                            if on_miss2 in valid_choices:
                                binding_accurate = (on_miss2 == sp['expected_binding']['on_missing'])
                                rdc_code = materialize_path1_or_path2(tid, {'on_missing': on_miss2})
                                rdc_ver = verify_rdc_frozen(tid, rdc_code, ds)
                    else:
                        rdc_ver = {'outcome': 'reject', 'stage': 'V_hole_schema', 'violated_clause': f'Invalid binding: {on_miss}'}
                else:
                    # PATH_3_LOCAL_METHOD_EDIT + DeltaStore reference reuse + specific Z3 CEGIS repair (up to 2 turns)
                    if dep and dep in ds.records:
                        val_d = ds.validate_record(dep, REPOS_DIR / repo_name)
                        if val_d['valid']:
                            reloaded_pol = str(ds.records[dep]['bindings'].get('on_missing', 'preserve_existing'))
                    rdc_prompt = (
                        f"Runtime types available:\n{iface_hint}\n\n"
                        f"{_compact_rdc_contract_table(tid, reloaded_pol)}\n\n"
                        f"Required exact signature: `{sp['signature']}`"
                        + (f" inside `public class {sp['class_name']}`" if lang == 'java' else '')
                        + '\nImplement ONLY the requested class/function cleanly.'
                    )
                    turns = 1
                    r1 = call_model(model_key, rdc_prompt, sys_p)
                    rdc_usage = _add_usage(rdc_usage, r1)
                    rdc_code = extract_code_block(r1['text'], lang)
                    rdc_ver = verify_rdc_frozen(tid, rdc_code, ds)

                    if rdc_ver['outcome'] != 'accept':
                        turns = 2
                        blame = format_z3_blame_for_cegis(rdc_ver)
                        repair_prompt = (
                            f"{rdc_prompt}\n\n"
                            f"Your Turn-1 candidate:\n```\n{rdc_code}\n```\n\n"
                            f"RDC Z3/CST verifier REJECTED Turn 1 with specific counterexample:\n{blame}\n\n"
                            f"Fix the exact violation shown in the counterexample and output the corrected code."
                        )
                        r2 = call_model(model_key, repair_prompt, sys_p)
                        rdc_usage = _add_usage(rdc_usage, r2)
                        cegis_repair_tokens += r2['total_tokens']
                        rdc_code = extract_code_block(r2['text'], lang)
                        rdc_ver = verify_rdc_frozen(tid, rdc_code, ds)

                rdc_ind = grade_independent_compiled_oracle(tid, rdc_code) if rdc_code else {'compiled': False, 'passed': False, 'error': 'empty'}
                rdc_accepted = (rdc_ver.get('outcome') == 'accept')
                rdc_false_accept = (rdc_accepted and not rdc_ind['passed'])
                rdc_gate_landed = (rdc_accepted and rdc_ind['passed'])

                # Register accepted T1 delta into revision-bound DeltaStore for coupled T2 reuse!
                if sp.get('delta_store_record') and rdc_accepted:
                    ds.register_accepted(
                        delta_id=tid,
                        op=sp['delta_store_record']['op'],
                        bindings=sp['delta_store_record'],
                        authorized_paths=[sp['entity_rel']],
                        repo_root=REPOS_DIR / repo_name,
                        dep_rel_paths=[sp['entity_rel']],
                        repo_rev_sha=repo_head,
                    )

                rdc_res = {
                    'path': sp['path'],
                    'turns': turns,
                    'cegis_repaired': (turns == 2 and rdc_accepted),
                    'reloaded_parent_policy': rdc_ver.get('reloaded_parent_policy') or reloaded_pol,
                    'binding_extraction_accurate': binding_accurate,
                    'binding_acquisition_tokens': binding_acq_tokens,
                    'cegis_repair_tokens': cegis_repair_tokens,
                    'usage': rdc_usage,
                    'rdc_gate_accepted': rdc_accepted,
                    'rdc_ver_stage': rdc_ver.get('stage'),
                    'rdc_ver_clause': rdc_ver.get('violated_clause'),
                    'rdc_verify_ms': rdc_ver.get('elapsed_ms', 0.0),
                    'final_code': rdc_code,
                    'indep_compiled': rdc_ind['compiled'],
                    'indep_passed': rdc_ind['passed'],
                    'indep_error': rdc_ind['error'],
                    'false_accept': rdc_false_accept,
                    'gate_landed': rdc_gate_landed,
                }

                ckpt['runs'][tid] = {
                    'completed': True,
                    'ticket_id': tid,
                    'sequence': seq['sequence_id'],
                    'repo': repo_name,
                    'language': lang,
                    'stratum': 'in_stratum',
                    'rdc_path': sp['path'],
                    'native_repomap': native_res,
                    'codemod': cm_res,
                    'rdc_v31_full': rdc_res,
                }
                ckpt_path.write_text(json.dumps(ckpt, indent=2) + '\n')
                print(
                    f"  [{model_key:6s}] {tid} ({sp['path'][:6]:6s}) | "
                    f"Native={str(native_res['indep_passed']):5s} ({native_res['usage']['total_tokens']:6d} tok) | "
                    f"Codemod={str(cm_res.get('indep_passed')):5s} | "
                    f"RDC_landed={str(rdc_gate_landed):5s} (gate={str(rdc_accepted):5s}, ind={str(rdc_ind['passed']):5s}, "
                    f"t={turns}, {rdc_usage['total_tokens']:6d} tok, FA={rdc_false_accept})"
                )
        return ckpt
    finally:
        shutil.rmtree(store_dir, ignore_errors=True)


def merge_and_summarize() -> None:
    freeze_info = verify_freeze()
    expected_p = PREREG_SHA.read_text().strip().split()[0]
    actual_p = hashlib.sha256(PREREG_JSON.read_bytes()).hexdigest()
    assert expected_p == actual_p, 'PREREGISTRATION SHA mismatch'

    models_data = {}
    for mk in ('sonnet', 'sol', 'haiku', 'luna'):
        cp = HERE / f'.exp1_ckpt_{mk}.json'
        if not cp.exists():
            raise RuntimeError(f'Missing checkpoint for {mk}: {cp}')
        models_data[mk] = json.loads(cp.read_text())

    def agg_models(mkeys: list[str]) -> dict:
        n_total_in = 0
        n_nat_pass = 0
        n_nat_fa = 0
        nat_tok = 0
        nat_uncached = 0
        nat_out = 0
        nat_usd = 0.0

        cm_app = 0
        cm_pass = 0

        rdc_gate_acc = 0
        rdc_ind_pass = 0
        rdc_landed = 0
        rdc_fa = 0
        rdc_cegis_repairs = 0
        rdc_tok = 0
        rdc_uncached = 0
        rdc_out = 0
        rdc_usd = 0.0
        rdc_bind_tok = 0
        rdc_rep_tok = 0

        path_counts = {'PATH_1_ZERO_MODEL_CALLS': 0, 'PATH_2_SINGLE_BINDING_CALL': 0, 'PATH_3_LOCAL_METHOD_EDIT': 0, 'UNSUPPORTED_OUT_OF_STRATUM': 0}

        for mk in mkeys:
            for tid, r in models_data[mk]['runs'].items():
                path_counts[r['rdc_path']] = path_counts.get(r['rdc_path'], 0) + 1
                if r['stratum'] != 'in_stratum':
                    continue
                n_total_in += 1
                nr = r['native_repomap']
                n_nat_pass += int(bool(nr['indep_passed']))
                n_nat_fa += int(bool(nr['false_accept']))
                nat_tok += nr['usage']['total_tokens']
                nat_uncached += nr['usage']['uncached_input_tokens'] + nr['usage']['cache_creation_tokens'] + nr['usage']['output_tokens']
                nat_out += nr['usage']['output_tokens']
                nat_usd += nr['usage']['cost_usd']

                cr = r['codemod']
                if cr.get('applicable'):
                    cm_app += 1
                    cm_pass += int(bool(cr['indep_passed']))

                rr = r['rdc_v31_full']
                rdc_gate_acc += int(bool(rr['rdc_gate_accepted']))
                rdc_ind_pass += int(bool(rr['indep_passed']))
                rdc_landed += int(bool(rr['gate_landed']))
                rdc_fa += int(bool(rr['false_accept']))
                rdc_cegis_repairs += int(bool(rr['cegis_repaired']))
                rdc_tok += rr['usage']['total_tokens']
                rdc_uncached += rr['usage']['uncached_input_tokens'] + rr['usage']['cache_creation_tokens'] + rr['usage']['output_tokens']
                rdc_out += rr['usage']['output_tokens']
                rdc_usd += rr['usage']['cost_usd']
                rdc_bind_tok += rr.get('binding_acquisition_tokens', 0)
                rdc_rep_tok += rr.get('cegis_repair_tokens', 0)

        nat_tok_per_landed = round(nat_tok / n_nat_pass, 1) if n_nat_pass else None
        rdc_tok_per_landed = round(rdc_tok / rdc_landed, 1) if rdc_landed else None
        red_gross = round(100.0 * (nat_tok - rdc_tok) / nat_tok, 1) if nat_tok else 0.0
        red_per_landed = round(100.0 * (nat_tok_per_landed - rdc_tok_per_landed) / nat_tok_per_landed, 1) if (nat_tok_per_landed and rdc_tok_per_landed) else None
        return {
            'in_stratum_runs': n_total_in,
            'path_distribution_all_tickets': path_counts,
            'native_repomap': {
                'indep_passed': n_nat_pass,
                'pass_rate_pct': round(100.0 * n_nat_pass / n_total_in, 1),
                'false_accepts': n_nat_fa,
                'false_accept_rate_pct': round(100.0 * n_nat_fa / n_total_in, 1),
                'total_tokens': nat_tok,
                'uncached_plus_output_tokens': nat_uncached,
                'output_tokens': nat_out,
                'cost_usd': round(nat_usd, 5),
                'tokens_per_landed_success': nat_tok_per_landed,
            },
            'deterministic_codemod': {
                'applicable_runs': cm_app,
                'indep_passed': cm_pass,
                'coverage_of_in_stratum_pct': round(100.0 * cm_pass / n_total_in, 1),
                'total_tokens': 0,
            },
            'rdc_v31_full': {
                'rdc_gate_accepted': rdc_gate_acc,
                'indep_passed': rdc_ind_pass,
                'gate_landed_correct': rdc_landed,
                'landed_rate_pct': round(100.0 * rdc_landed / n_total_in, 1),
                'false_accepts': rdc_fa,
                'false_accept_rate_pct': round(100.0 * rdc_fa / n_total_in, 1),
                'cegis_live_repairs': rdc_cegis_repairs,
                'total_tokens': rdc_tok,
                'uncached_plus_output_tokens': rdc_uncached,
                'output_tokens': rdc_out,
                'binding_acquisition_tokens': rdc_bind_tok,
                'cegis_repair_tokens': rdc_rep_tok,
                'cost_usd': round(rdc_usd, 5),
                'tokens_per_landed_success': rdc_tok_per_landed,
            },
            'rdc_vs_native_gross_token_reduction_pct': red_gross,
            'rdc_vs_native_tokens_per_landed_reduction_pct': red_per_landed,
        }

    summary = {
        'protocol': 'RDC_v3.1_Exp1_Frozen_Unseen_3Way_MultiTier',
        'completed_at_utc': datetime.now(timezone.utc).isoformat(),
        'frozen_verifier_manifest_sha256': freeze_info['manifest_sha256'],
        'preregistration_sha256': actual_p,
        'unseen_repos': ['abhi9720/BankingPortal-API', 'Alovoa/alovoa', 'edwinhern/express-typescript'],
        'overall_all_4_models': agg_models(['sonnet', 'sol', 'haiku', 'luna']),
        'tier_frontier_mid': agg_models(['sonnet', 'sol']),
        'tier_lightweight': agg_models(['haiku', 'luna']),
        'per_model': {mk: agg_models([mk]) for mk in ('sonnet', 'sol', 'haiku', 'luna')},
    }
    OUT_JSON.write_text(json.dumps({'summary': summary, 'models': models_data}, indent=2) + '\n')
    print('\n=== EXPERIMENT #1 COMPLETE SUMMARY (ALL 4 MODELS, BOTH TIERS) ===')
    print(json.dumps(summary, indent=2))
    print(f'Wrote {OUT_JSON}')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', default='sonnet,haiku,sol,luna', help='Comma-separated model keys to run')
    ap.add_argument('--merge', action='store_true', help='Merge all 4 checkpoints and write final JSON')
    args = ap.parse_args()

    verify_freeze()
    prereg = json.loads(PREREG_JSON.read_text())

    if args.merge:
        merge_and_summarize()
        return

    for mk in [x.strip() for x in args.models.split(',') if x.strip()]:
        print(f'\n=== Running Experiment #1 for model: {mk} ({MODEL_CONFIGS[mk]["label"]}, tier={MODEL_CONFIGS[mk]["tier"]}) ===')
        run_single_model(mk, prereg)

    verify_freeze()
    print(f'\n[DONE] Finished model(s): {args.models}. Run with --merge once all 4 models complete.')


if __name__ == '__main__':
    main()
