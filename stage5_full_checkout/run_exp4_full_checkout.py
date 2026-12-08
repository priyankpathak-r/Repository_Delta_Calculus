"""Experiment #4 (RDC v3.2): Full-Checkout End-to-End Discovery, Autonomous Route/Binding
Acquisition & Multi-File Repository Patching Across Both Model Tiers.

Directly tests the decisive open question on unmodified full checkouts of
`abhi9720/BankingPortal-API` (80 Java files, real Spring Boot + Jakarta JPA + Lombok)
and `edwinhern/express-typescript` (Express 5 + Zod TypeScript 5.5):

  Arm 1: `Native_FullCheckout_Agent`  — Raw issue + full repo tree/RepoMap -> autonomous
                                        file reads -> full multi-file repository patch.
  Arm 2: `Codemod_Assisted_Native`    — Identical raw issue + full repo tree/RepoMap +
                                        deterministic bounded-integer codemod tool ->
                                        autonomously chooses codemod OR native multi-file patch.
  Arm 3: `RDC_v32_FullDiscovery`      — Identical raw issue + full repo tree/RepoMap +
                                        compact DeltaStore index -> 1 metered autonomous
                                        discovery/route/binding call -> UNSUPPORTED stop, or
                                        Path 1/2 deterministic multi-file elaboration + frozen
                                        Z3/CST gate, or Path 3 scoped service edit + FIXED PUBLIC
                                        `DeltaStore.compose_by_ref()` + up to 2 Z3 CEGIS turns.

Strict invariants:
  - Calls `verify_v32_freeze()` and `verify_preregistration()` before any live call.
  - ZERO pre-assigned routes and ZERO pre-stubbed entity accessors.
  - ALL discovery, routing, binding-extraction, codegen, and repair tokens are metered honestly.
  - Every candidate from every arm is independently graded on a full repository checkout by
    `grade_full_checkout_patch()` (real 80-file Spring+Lombok `javac` or strict `tsc` with
    `userRepository.ts`, reflection + behavioral + open-row matrix, and full-repo raw-byte diff).

Usage:
  python run_exp4_full_checkout.py --models sonnet,haiku
  python run_exp4_full_checkout.py --models sol,luna
  python run_exp4_full_checkout.py --merge
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CKPT_DIR = HERE / 'checkpoints_v32'
OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_v32_exp4_full_checkout.json'

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(ROOT / 'stage3_typescript'))

from freeze_verifier_v32 import verify_v32_freeze
from full_checkout_oracles import (
    apply_codemod_bounded_int,
    apply_patch_files,
    apply_rdc_path2_enum_policy,
    build_compact_repomap,
    grade_full_checkout_patch,
    insert_java_entity_field,
    prepare_task_checkout,
    verify_rdc_full_checkout,
)
from preregister_v32 import PREREG_JSON, verify_preregistration
from typed_holes_and_store import DeltaStore

MODEL_CONFIGS = {
    'sonnet': {'provider': 'claude', 'cli_model': 'sonnet', 'tier': 'frontier_mid', 'label': 'claude-sonnet-5-5'},
    'sol': {'provider': 'codex', 'cli_model': 'gpt-6.2-sol', 'effort': 'medium', 'tier': 'frontier_mid', 'label': 'gpt-6.2-sol'},
    'haiku': {'provider': 'claude', 'cli_model': 'haiku', 'tier': 'lightweight', 'label': 'claude-haiku-5-5'},
    'luna': {'provider': 'codex', 'cli_model': 'gpt-6-luna', 'effort': 'low', 'tier': 'lightweight', 'label': 'gpt-6-luna'},
}

JSON_ONLY_SYS = (
    'You are a precise software engineering agent. Respond with ONLY a single valid JSON object. '
    'Do not include any prose outside the JSON object. Escape newlines inside JSON string values cleanly.'
)
JAVA_SCOPED_SYS = (
    'You are a Java 17 Spring Boot developer. Output ONLY a single fenced ```java ... ``` code block '
    'containing the complete updated service `.java` file (including package, imports, `@Service`, and ALL methods).'
)


def extract_json_object(text: str) -> dict | None:
    """Robustly extracts the first top-level JSON object even when string values contain code braces."""
    # Prefer fenced ```json ... ``` block first
    m = re.search(r'```(?:json)?\s*\n(\{.*?\})\s*```', text, re.DOTALL | re.IGNORECASE)
    candidates = []
    if m:
        candidates.append(m.group(1).strip())
    # Also scan from first `{` using JSONDecoder.raw_decode
    idx = text.find('{')
    if idx != -1:
        candidates.append(text[idx:])
    dec = json.JSONDecoder()
    for cand in candidates:
        try:
            obj, _ = dec.raw_decode(cand)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def extract_java_file_block(text: str) -> str:
    m = re.search(r'```(?:java)\s*\n(.*?)```', text, re.DOTALL | re.IGNORECASE)
    if not m:
        m = re.search(r'```\s*\n(.*?)```', text, re.DOTALL)
    return (m.group(1) if m else text).strip() + '\n'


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
                    env=env, capture_output=True, text=True, timeout=180,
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
        with tempfile.TemporaryDirectory(prefix='codex_ro_empty_') as ro_dir:
            for attempt in range(2):
                try:
                    res = subprocess.run(
                        [
                            'codex', 'exec',
                            '--skip-git-repo-check',
                            '--sandbox', 'read-only',
                            '-C', ro_dir,
                            '--json',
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
            'cost_usd': 0.0,
            'wall_ms': wall_ms,
        }


def _zero_u() -> dict:
    return {
        'uncached_input_tokens': 0, 'cache_creation_tokens': 0, 'cache_read_tokens': 0,
        'prompt_tokens': 0, 'output_tokens': 0, 'total_tokens': 0, 'cost_usd': 0.0, 'wall_ms': 0.0,
    }


def _add_u(a: dict, b: dict) -> dict:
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


def _read_selected_files(base_dir: Path, rel_paths: list[str], max_files: int = 4) -> str:
    blocks = []
    for raw in (rel_paths or [])[:max_files]:
        rel = str(raw).lstrip('/')
        p = base_dir / rel
        if p.exists() and p.is_file():
            txt = p.read_text(encoding='utf-8', errors='replace')
            blocks.append(f'=== FILE: {rel} ===\n{txt}')
        else:
            blocks.append(f'=== FILE: {rel} (does not exist yet) ===')
    return '\n\n'.join(blocks) if blocks else '(No existing files requested)'


def _run_native_step2_patch(
    model_key: str,
    task: dict,
    base_dir: Path,
    read_files: list[str],
) -> tuple[dict[str, str], dict, str]:
    file_contents = _read_selected_files(base_dir, read_files)
    prompt = (
        f'Repository: {task["repo"]} ({task["language"]})\n'
        f'Issue:\n{task["issue_text"]}\n\n'
        f'Existing files you selected to inspect:\n{file_contents}\n\n'
        'Produce the complete repository patch as a single JSON object with schema:\n'
        '{"files": {"relative/path/to/File": "complete full content of modified or newly created file", ...}}\n'
        'Rules:\n'
        '- Modify ONLY the necessary domain entity/model/enum/service/policy files (do NOT touch pom.xml, package.json, or unrelated files).\n'
        '- When editing an existing file, preserve ALL existing package/imports/annotations/fields/methods intact.\n'
        '- Return ONLY valid JSON.'
    )
    resp = call_model(model_key, prompt, JSON_ONLY_SYS)
    parsed = extract_json_object(resp['text'])
    files_map = {}
    if isinstance(parsed, dict) and isinstance(parsed.get('files'), dict):
        files_map = {str(k).lstrip('/'): str(v) for k, v in parsed['files'].items() if isinstance(v, str)}
    return files_map, resp, resp['text'][:300]


# ---------------------------------------------------------------------------
# Arm 1: Native_FullCheckout_Agent
# ---------------------------------------------------------------------------
def run_arm_native(model_key: str, task: dict, base_dir: Path, repomap: str) -> dict:
    # Step 1: Autonomous File Discovery
    p1 = (
        f'Repository: {task["repo"]} ({task["language"]})\n'
        f'Issue:\n{task["issue_text"]}\n\n'
        f'{repomap}\n\n'
        'Step 1 (Discovery): Select up to 4 existing repository files you need to read before writing the patch.\n'
        'Return ONLY JSON: {"read_files": ["relative/path/1", ...]}'
    )
    r1 = call_model(model_key, p1, JSON_ONLY_SYS)
    d1 = extract_json_object(r1['text']) or {}
    read_files = [str(x).lstrip('/') for x in d1.get('read_files', []) if isinstance(x, str)]

    # Step 2: Multi-file patch generation
    files_map, r2, raw_snip = _run_native_step2_patch(model_key, task, base_dir, read_files)
    total_u = _add_u(r1, r2)

    if not task['in_scope_gradable']:
        return {
            'arm': 'Native_FullCheckout_Agent',
            'task_id': task['task_id'],
            'in_scope_gradable': False,
            'status': 'UNVERIFIED_OUT_OF_STRATUM_ATTEMPT',
            'read_files': read_files,
            'patched_paths': sorted(files_map.keys()),
            'discovery_tokens': r1['total_tokens'],
            'codegen_repair_tokens': r2['total_tokens'],
            'usage': total_u,
            'oracle': None,
            'landed': False,
            'false_accept': False,
        }

    with tempfile.TemporaryDirectory(prefix=f'arm_native_{task["task_id"]}_') as td_s:
        patched_dir = Path(td_s) / 'patched'
        prepare_task_checkout(task['task_id'], patched_dir)
        apply_err = None
        try:
            apply_patch_files(patched_dir, files_map)
        except Exception as exc:
            apply_err = str(exc)
        if apply_err or not files_map:
            oracle = {'passed': False, 'compiled': False, 'raw_diff_ok': False, 'stage': f'patch_parse_or_apply_error: {apply_err or "empty files"}'}
        else:
            oracle = grade_full_checkout_patch(task['task_id'], base_dir, patched_dir, task['authorized_paths'])
        # Under G0 conventional build gate, a compiled patch that fails semantic oracle or unauthorized diff is a false accept
        compiled = bool(oracle.get('compiled', False))
        passed = bool(oracle.get('passed', False))
        return {
            'arm': 'Native_FullCheckout_Agent',
            'task_id': task['task_id'],
            'in_scope_gradable': True,
            'status': 'LANDED' if passed else 'FAILED',
            'read_files': read_files,
            'patched_paths': sorted(files_map.keys()),
            'discovery_tokens': r1['total_tokens'],
            'codegen_repair_tokens': r2['total_tokens'],
            'usage': total_u,
            'oracle': oracle,
            'landed': passed,
            'false_accept': compiled and (not passed),
            'raw_snippet': raw_snip,
        }


# ---------------------------------------------------------------------------
# Arm 2: Codemod_Assisted_Native (Codex's exact proposed baseline!)
# ---------------------------------------------------------------------------
def run_arm_codemod_native(model_key: str, task: dict, base_dir: Path, repomap: str) -> dict:
    p1 = (
        f'Repository: {task["repo"]} ({task["language"]})\n'
        f'Issue:\n{task["issue_text"]}\n\n'
        f'{repomap}\n\n'
        'You have ONE deterministic codemod tool available ONLY for simple bounded-integer field updates '
        '(adding a single integer field to an entity/schema and a service/policy method checking `[min_val, max_val]`):\n'
        '  Option A (use codemod ONLY if the issue is purely a bounded-integer range check):\n'
        '    {"action": "codemod_bounded_int", "entity_file": "rel/path", "service_file": "rel/path", '
        '"class_name": "ServiceName", "method_name": "methodName", "field_name": "fieldName", '
        '"default_value": 50, "min_val": 1, "max_val": 100}\n'
        '  Option B (for enum policies, follow-up reason/note logic, compliance rules, infrastructure, or anything else):\n'
        '    {"action": "read_and_edit", "read_files": ["rel/path/1", ...]}\n\n'
        'Decide autonomously and return ONLY the JSON object.'
    )
    r1 = call_model(model_key, p1, JSON_ONLY_SYS)
    d1 = extract_json_object(r1['text']) or {}
    action = str(d1.get('action', 'read_and_edit')).strip()

    used_codemod = action == 'codemod_bounded_int'
    r2_u = _zero_u()
    files_map: dict[str, str] = {}
    codemod_err = None
    read_files: list[str] = []

    if used_codemod:
        try:
            files_map = apply_codemod_bounded_int(base_dir, task['language'], d1)
        except Exception as exc:
            codemod_err = str(exc)
    else:
        read_files = [str(x).lstrip('/') for x in d1.get('read_files', []) if isinstance(x, str)]
        files_map, r2, _ = _run_native_step2_patch(model_key, task, base_dir, read_files)
        r2_u = r2

    total_u = _add_u(r1, r2_u)
    expected_codemod = bool(task.get('codemod_eligible', False))
    route_match = (used_codemod == expected_codemod) if task['in_scope_gradable'] else (not used_codemod)

    if not task['in_scope_gradable']:
        return {
            'arm': 'Codemod_Assisted_Native',
            'task_id': task['task_id'],
            'in_scope_gradable': False,
            'status': 'UNVERIFIED_OUT_OF_STRATUM_ATTEMPT',
            'action': action,
            'used_codemod': used_codemod,
            'route_match': route_match,
            'patched_paths': sorted(files_map.keys()),
            'discovery_tokens': r1['total_tokens'],
            'codegen_repair_tokens': r2_u['total_tokens'],
            'usage': total_u,
            'oracle': None,
            'landed': False,
            'false_accept': False,
        }

    with tempfile.TemporaryDirectory(prefix=f'arm_cm_{task["task_id"]}_') as td_s:
        patched_dir = Path(td_s) / 'patched'
        prepare_task_checkout(task['task_id'], patched_dir)
        apply_err = codemod_err
        if not apply_err:
            try:
                apply_patch_files(patched_dir, files_map)
            except Exception as exc:
                apply_err = str(exc)
        if apply_err or not files_map:
            oracle = {'passed': False, 'compiled': False, 'raw_diff_ok': False, 'stage': f'codemod_or_patch_error: {apply_err or "empty"}'}
        else:
            oracle = grade_full_checkout_patch(task['task_id'], base_dir, patched_dir, task['authorized_paths'])
        compiled = bool(oracle.get('compiled', False))
        passed = bool(oracle.get('passed', False))
        return {
            'arm': 'Codemod_Assisted_Native',
            'task_id': task['task_id'],
            'in_scope_gradable': True,
            'status': 'LANDED' if passed else 'FAILED',
            'action': action,
            'used_codemod': used_codemod,
            'route_match': route_match,
            'read_files': read_files,
            'patched_paths': sorted(files_map.keys()),
            'discovery_tokens': r1['total_tokens'],
            'codegen_repair_tokens': r2_u['total_tokens'],
            'usage': total_u,
            'oracle': oracle,
            'landed': passed,
            'false_accept': compiled and (not passed),
        }


# ---------------------------------------------------------------------------
# Arm 3: RDC_v32_FullDiscovery (Autonomous Route/Binding Discovery + Public DeltaStore!)
# ---------------------------------------------------------------------------
def _format_deltastore_index(store: DeltaStore) -> str:
    if not store.records:
        return 'DeltaStore index: (empty)'
    lines = ['DeltaStore index (verified prior deltas available for reuse-by-reference):']
    for did, rec in sorted(store.records.items()):
        b = rec.get('bindings', {})
        lines.append(
            f'  - delta_id="{did}" | op={rec.get("op")} | entity={b.get("entity")} '
            f'| enum={b.get("enum")} ({b.get("enum_values")}) | field={b.get("field")} '
            f'| on_missing={b.get("on_missing")}'
        )
    return '\n'.join(lines)


def run_arm_rdc_full_discovery(
    model_key: str,
    task: dict,
    base_dir: Path,
    repomap: str,
    store: DeltaStore,
    store_repo_root_dir: Path,
) -> dict:
    # Step 1: Metered Autonomous Discovery, Stratum Classification & Binding Extraction
    ds_index = _format_deltastore_index(store)
    p1 = (
        f'Repository: {task["repo"]} ({task["language"]})\n'
        f'Issue:\n{task["issue_text"]}\n\n'
        f'{repomap}\n\n'
        f'{ds_index}\n\n'
        'Classify this issue into ONE of the 4 RDC execution routes and extract exact target paths and bindings:\n'
        '  1. `UNSUPPORTED` — distributed/async/streaming/Redis/webhook/metrics infrastructure outside domain-entity state-transition verification:\n'
        '     {"route": "UNSUPPORTED", "reason": "..."}\n'
        '  2. `PATH_1_BOUNDED_INT` — adding a single bounded-integer field `[min_val, max_val]` + range-checked update method:\n'
        '     {"route": "PATH_1_BOUNDED_INT", "entity_file": "rel/path", "service_file": "rel/path", '
        '"class_name": "ServiceName", "method_name": "methodName", "field_name": "fieldName", '
        '"default_value": 50, "min_val": 1, "max_val": 100}\n'
        '  3. `PATH_2_ENUM_POLICY` — adding a new finite-enum entity/schema field + parse & omission-policy update method:\n'
        '     {"route": "PATH_2_ENUM_POLICY", "entity_file": "rel/path", "enum_file": "rel/path_or_empty_for_ts", '
        '"service_file": "rel/path", "class_name": "ServiceName", "enum_name": "EnumName", '
        '"values": ["VAL1", "VAL2", "VAL3"], "field_name": "fieldName", "default_value": "VAL1", '
        '"omission_policy": "preserve_existing" | "reset_to_literal", "reset_literal": "VAL1", "method_name": "methodName"}\n'
        '  4. `PATH_3_COMPOSED_EDIT` — follow-up adding a conditional reason/note String field to an entity and a new service method '
        'that composes with an existing verified delta in DeltaStore:\n'
        '     {"route": "PATH_3_COMPOSED_EDIT", "parent_ref": "delta_id_from_DeltaStore", '
        '"entity_file": "rel/path", "service_file": "rel/path", "class_name": "ServiceName", '
        '"new_field_name": "reasonField", "method_name": "newMethodName", '
        '"trigger_value": "ENUM_LITERAL", "require_reason_on_any_trigger": false}\n'
        '     (Set `require_reason_on_any_trigger` to `false` if reason is required ONLY when transitioning into trigger_value '
        'from a different state, or `true` if reason is required whenever resulting state equals trigger_value.)\n\n'
        'Return ONLY the single JSON object.'
    )
    r1 = call_model(model_key, p1, JSON_ONLY_SYS)
    d1 = extract_json_object(r1['text']) or {}
    route = str(d1.get('route', 'UNKNOWN')).strip().upper()
    gt_route = task['expected_route_ground_truth']
    route_match = (route == gt_route)

    # Out-of-stratum abstention (honest stop at discovery cost ONLY!)
    if route == 'UNSUPPORTED':
        return {
            'arm': 'RDC_v32_FullDiscovery',
            'task_id': task['task_id'],
            'in_scope_gradable': task['in_scope_gradable'],
            'discovered_route': route,
            'expected_route': gt_route,
            'route_match': route_match,
            'status': 'UNSUPPORTED_OUT_OF_STRATUM',
            'discovery_tokens': r1['total_tokens'],
            'codegen_repair_tokens': 0,
            'cegis_turns': 0,
            'used_public_compose_by_ref': False,
            'usage': r1,
            'rdc_verdict': {'outcome': 'unsupported_out_of_stratum', 'reason': d1.get('reason', '')},
            'oracle': None,
            'landed': False,
            'false_accept': False,
        }

    # If the model failed to mark an out-of-stratum task as UNSUPPORTED, report transparently
    if not task['in_scope_gradable']:
        return {
            'arm': 'RDC_v32_FullDiscovery',
            'task_id': task['task_id'],
            'in_scope_gradable': False,
            'discovered_route': route,
            'expected_route': gt_route,
            'route_match': False,
            'status': 'MISCLASSIFIED_OUT_OF_STRATUM',
            'discovery_tokens': r1['total_tokens'],
            'codegen_repair_tokens': 0,
            'cegis_turns': 0,
            'used_public_compose_by_ref': False,
            'usage': r1,
            'rdc_verdict': {'outcome': 'reject', 'stage': 'misclassified_out_of_stratum'},
            'oracle': None,
            'landed': False,
            'false_accept': False,
        }

    total_u = dict(r1)
    codegen_u = _zero_u()
    cegis_turns = 0
    used_public_compose = False

    with tempfile.TemporaryDirectory(prefix=f'arm_rdc_{task["task_id"]}_') as td_s:
        patched_dir = Path(td_s) / 'patched'
        prepare_task_checkout(task['task_id'], patched_dir)

        try:
            if route == 'PATH_1_BOUNDED_INT':
                files_map = apply_codemod_bounded_int(base_dir, task['language'], d1)
                apply_patch_files(patched_dir, files_map)
                disc_auth = sorted(files_map.keys())
                svc_rel = str(d1['service_file']).lstrip('/')
                mname = str(d1['method_name']).strip()
                fname = str(d1['field_name']).strip()
                lo, hi = int(d1['min_val']), int(d1['max_val'])
                if task['language'] == 'java':
                    ename = Path(d1['entity_file']).stem
                    spec_cfg = {
                        'mode': 'single', 'delta_id': task['task_id'], 'op': 'bind_numeric_bounds',
                        'primary_field': fname,
                        'bindings': {'entity': ename, 'field': fname, 'min': lo, 'max': hi, 'method': mname},
                        'param_roles': {0: ('existing', ename), 1: ('val', 'int')},
                    }
                else:
                    spec_cfg = {'mode': 'ts_bounds', 'field': fname, 'min_val': lo, 'max_val': hi}
                rdc_ver = verify_rdc_full_checkout(
                    lang=task['language'], base_dir=base_dir, patched_dir=patched_dir,
                    authorized_paths=disc_auth, service_rel_path=svc_rel, method_name=mname,
                    delta_spec_cfg=spec_cfg,
                )

            elif route == 'PATH_2_ENUM_POLICY':
                files_map = apply_rdc_path2_enum_policy(base_dir, task['language'], d1)
                apply_patch_files(patched_dir, files_map)
                disc_auth = sorted(files_map.keys())
                svc_rel = str(d1['service_file']).lstrip('/')
                mname = str(d1['method_name']).strip()
                fname = str(d1['field_name']).strip()
                vals = [str(v).strip() for v in d1.get('values', [])]
                opol = str(d1.get('omission_policy', 'preserve_existing')).strip()
                rlit = str(d1.get('reset_literal') or (vals[0] if vals else '')).strip()
                if task['language'] == 'java':
                    ename = Path(d1['entity_file']).stem
                    enum_name = str(d1['enum_name']).strip()
                    vals_u = [v.upper() for v in vals]
                    on_miss = 'preserve_existing' if opol == 'preserve_existing' else rlit.upper()
                    bindings = {
                        'entity': ename, 'enum': enum_name, 'enum_values': vals_u,
                        'field': fname, 'on_missing': on_miss, 'method': mname,
                    }
                    spec_cfg = {
                        'mode': 'single', 'delta_id': task['task_id'], 'op': 'bind_enum_update',
                        'primary_field': fname, 'bindings': bindings,
                        'param_roles': {0: ('existing', ename), 1: (f'input_{fname}', enum_name)},
                    }
                    rdc_ver = verify_rdc_full_checkout(
                        lang='java', base_dir=base_dir, patched_dir=patched_dir,
                        authorized_paths=disc_auth, service_rel_path=svc_rel, method_name=mname,
                        delta_spec_cfg=spec_cfg,
                    )
                    # Persist verified 3-value enum delta into DeltaStore for downstream composition!
                    if rdc_ver.get('outcome') == 'accept':
                        enum_rel = str(d1.get('enum_file') or str(Path(d1['entity_file']).parent / f'{enum_name}.java')).lstrip('/')
                        # Mirror enum file into store_repo_root_dir so SHA-256 matches base checkout of follow-up task
                        dep_dst = store_repo_root_dir / enum_rel
                        dep_dst.parent.mkdir(parents=True, exist_ok=True)
                        dep_dst.write_text((patched_dir / enum_rel).read_text(encoding='utf-8'), encoding='utf-8')
                        store.register_accepted(
                            delta_id=task['task_id'],
                            op='bind_enum_update',
                            bindings=bindings,
                            authorized_paths=disc_auth,
                            repo_root=patched_dir,
                            dep_rel_paths=[enum_rel],
                            repo_rev_sha='f9a0c4a47fc3',
                        )
                else:
                    spec_cfg = {
                        'mode': 'ts_enum', 'field': fname, 'values': vals,
                        'omission_policy': opol, 'reset_literal': rlit,
                    }
                    rdc_ver = verify_rdc_full_checkout(
                        lang='typescript', base_dir=base_dir, patched_dir=patched_dir,
                        authorized_paths=disc_auth, service_rel_path=svc_rel, method_name=mname,
                        delta_spec_cfg=spec_cfg,
                    )

            elif route == 'PATH_3_COMPOSED_EDIT':
                parent_ref = str(d1.get('parent_ref', '')).strip()
                ent_rel = str(d1.get('entity_file', '')).lstrip('/')
                svc_rel = str(d1.get('service_file', '')).lstrip('/')
                new_field = str(d1.get('new_field_name', '')).strip()
                mname = str(d1.get('method_name', '')).strip()
                trig = str(d1.get('trigger_value', '')).strip().upper()
                any_trig = bool(d1.get('require_reason_on_any_trigger', False))

                if parent_ref not in store.records:
                    raise RuntimeError(f'Discovered parent_ref `{parent_ref}` not in DeltaStore ({list(store.records.keys())})')
                prec = store.records[parent_ref]
                pb = prec['bindings']
                ename = str(pb['entity'])
                enum_name = str(pb['enum'])
                enum_vals = list(pb['enum_values'])
                pfield = str(pb['field'])
                parent_on_missing = str(pb['on_missing'])

                # 1. Deterministically insert the new nullable reason/note field into the real Java entity!
                orig_ent = (patched_dir / ent_rel).read_text(encoding='utf-8')
                patched_ent = insert_java_entity_field(orig_ent, f'private String {new_field};')
                (patched_dir / ent_rel).write_text(patched_ent, encoding='utf-8')

                # 2. Register child escalation delta in DeltaStore so PUBLIC compose_by_ref() composes parent + child!
                enum_rel = str(Path(ent_rel).parent / f'{enum_name}.java')
                disc_auth = sorted({ent_rel, enum_rel, svc_rel})
                child_id = task['task_id']
                store.register_accepted(
                    delta_id=child_id,
                    op='bind_escalation_reason',
                    bindings={
                        'entity': ename, 'enum': enum_name, 'enum_values': enum_vals,
                        'priority_field': pfield, 'reason_field': new_field,
                        'trigger_value': trig, 'require_reason_on_any_trigger': any_trig,
                        'method': mname,
                    },
                    authorized_paths=disc_auth,
                    repo_root=patched_dir,
                    dep_rel_paths=[enum_rel],
                    repo_rev_sha='f9a0c4a47fc3',
                )
                spec_cfg = {
                    'mode': 'compose_by_ref',
                    'parent_id': parent_ref,
                    'child_id': child_id,
                    'param_roles': {0: ('existing', ename), 1: (f'input_{pfield}', enum_name), 2: (new_field, 'ReasonText')},
                }

                # 3. Scoped service-only edit + up to 2 turns of specific Z3 CEGIS counterexample repair!
                cur_svc_src = (patched_dir / svc_rel).read_text(encoding='utf-8')
                omission_desc = (
                    f'preserve `existing.get{pfield[0].upper() + pfield[1:]}()`'
                    if parent_on_missing == 'preserve_existing'
                    else f'explicitly reset to `{enum_name}.{parent_on_missing}`'
                )
                trig_desc = (
                    f'whenever `next == {enum_name}.{trig}` (even if already `{trig}`)'
                    if any_trig
                    else f'ONLY when transitioning into `{enum_name}.{trig}` (`old != {enum_name}.{trig} && next == {enum_name}.{trig}`)'
                )
                base_edit_prompt = (
                    f'Scoped edit for `{svc_rel}` (entity `{ent_rel}` already has `private String {new_field};` added).\n'
                    f'Keep all existing methods intact and add:\n'
                    f'  `public {ename} {mname}({ename} existing, String rawValue, String {new_field})`\n'
                    f'Composed DeltaStore contract (`{parent_ref}` + `{child_id}`):\n'
                    f'  - Parse via `{enum_name}.parse(rawValue)`.\n'
                    f'  - Omission policy (reused from `{parent_ref}`): when `parsed == null`, {omission_desc}.\n'
                    f'  - Trigger guard: {trig_desc}, require `{new_field} != null && !{new_field}.isBlank()` '
                    f'(else throw `IllegalArgumentException`) and call `existing.set{new_field[0].upper() + new_field[1:]}({new_field})`.\n'
                    f'  - Otherwise leave `{new_field}` untouched.\n'
                    f'  - Set `existing.set{pfield[0].upper() + pfield[1:]}(next)` and return `existing`.\n\n'
                    f'Current `{svc_rel}`:\n```java\n{cur_svc_src}```'
                )

                rdc_ver = {'outcome': 'reject', 'stage': 'unrun', 'counterexample_hint': ''}
                prompt_now = base_edit_prompt
                for attempt in range(3):  # 1 initial scoped edit + up to 2 CEGIS repair turns
                    cegis_turns += 1
                    resp = call_model(model_key, prompt_now, JAVA_SCOPED_SYS)
                    codegen_u = _add_u(codegen_u, resp)
                    total_u = _add_u(total_u, resp)
                    cand_svc = extract_java_file_block(resp['text'])
                    (patched_dir / svc_rel).write_text(cand_svc, encoding='utf-8')
                    rdc_ver = verify_rdc_full_checkout(
                        lang='java', base_dir=base_dir, patched_dir=patched_dir,
                        authorized_paths=disc_auth, service_rel_path=svc_rel, method_name=mname,
                        delta_spec_cfg=spec_cfg, delta_store=store,
                    )
                    used_public_compose = bool(rdc_ver.get('used_public_compose_by_ref', False))
                    if rdc_ver.get('outcome') == 'accept':
                        break
                    prompt_now = (
                        f'{base_edit_prompt}\n\n'
                        f'Your previous `{svc_rel}` failed frozen Z3 verification (`{rdc_ver.get("stage")}`):\n'
                        f'Counterexample / witness: {rdc_ver.get("counterexample_hint")}\n'
                        f'Previous code:\n```java\n{cand_svc}```\n'
                        f'Repair ONLY the defect shown by the counterexample and output the complete updated `{svc_rel}`.'
                    )
            else:
                raise ValueError(f'Unknown route returned by discovery: {route}')

            oracle = grade_full_checkout_patch(task['task_id'], base_dir, patched_dir, task['authorized_paths'])
        except Exception as exc:
            rdc_ver = {'outcome': 'reject', 'stage': f'execution_error: {type(exc).__name__}: {exc}', 'counterexample_hint': str(exc)}
            oracle = {'passed': False, 'compiled': False, 'raw_diff_ok': False, 'stage': f'rdc_execution_error: {exc}'}

        gate_accept = rdc_ver.get('outcome') == 'accept'
        oracle_pass = bool(oracle.get('passed', False))
        landed = gate_accept and oracle_pass
        # False accept = RDC gate accepted a candidate that failed the independent full-checkout oracle!
        false_accept = gate_accept and (not oracle_pass)
        return {
            'arm': 'RDC_v32_FullDiscovery',
            'task_id': task['task_id'],
            'in_scope_gradable': True,
            'discovered_route': route,
            'expected_route': gt_route,
            'route_match': route_match,
            'discovery_payload': d1,
            'status': 'LANDED' if landed else ('FALSE_ACCEPT_SPEC_MISMATCH' if false_accept else 'REJECTED_BY_GATE'),
            'discovery_tokens': r1['total_tokens'],
            'codegen_repair_tokens': codegen_u['total_tokens'],
            'cegis_turns': cegis_turns,
            'used_public_compose_by_ref': used_public_compose,
            'usage': total_u,
            'rdc_verdict': {
                'outcome': rdc_ver.get('outcome'),
                'stage': rdc_ver.get('stage'),
                'elapsed_ms': rdc_ver.get('elapsed_ms'),
                'used_public_compose_by_ref': used_public_compose,
                'counterexample_hint': str(rdc_ver.get('counterexample_hint', ''))[:300],
            },
            'oracle': oracle,
            'landed': landed,
            'false_accept': false_accept,
        }


# ---------------------------------------------------------------------------
# Driver & Per-Model Checkpointing
# ---------------------------------------------------------------------------
def run_for_model(model_key: str, prereg: dict, force: bool = False) -> dict:
    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    ckpt_path = CKPT_DIR / f'exp4_{model_key}.json'
    state = {'model_key': model_key, 'model_cfg': MODEL_CONFIGS[model_key], 'tasks': {}}
    if ckpt_path.exists() and not force:
        state = json.loads(ckpt_path.read_text(encoding='utf-8'))

    print(f'\n================ EXP #4 FULL-CHECKOUT: {model_key} ({MODEL_CONFIGS[model_key]["label"]}) ================')
    # Persistent sequence DeltaStore per model
    with tempfile.TemporaryDirectory(prefix=f'exp4_ds_{model_key}_') as ds_td:
        ds_root = Path(ds_td)
        store = DeltaStore(ds_root / 'delta_store.json')

        # Rehydrate DeltaStore if resuming after FC_J1 / FC_J4 already completed
        for dep_id in ('FC_J1', 'FC_J4'):
            if dep_id in state['tasks']:
                rdc_prev = state['tasks'][dep_id].get('RDC_v32_FullDiscovery', {})
                if rdc_prev.get('landed'):
                    d1 = rdc_prev.get('discovery_payload', {})
                    with tempfile.TemporaryDirectory(prefix=f'rehyd_{dep_id}_') as rtd:
                        rd = prepare_task_checkout(dep_id, Path(rtd) / 'r')
                        pm = apply_rdc_path2_enum_policy(rd, 'java', d1)
                        apply_patch_files(rd, pm)
                        ename = Path(d1['entity_file']).stem
                        enum_name = str(d1['enum_name']).strip()
                        enum_rel = str(d1.get('enum_file') or str(Path(d1['entity_file']).parent / f'{enum_name}.java')).lstrip('/')
                        vals_u = [str(v).strip().upper() for v in d1.get('values', [])]
                        opol = str(d1.get('omission_policy', 'preserve_existing')).strip()
                        rlit = str(d1.get('reset_literal') or vals_u[0]).strip().upper()
                        store.register_accepted(
                            delta_id=dep_id, op='bind_enum_update',
                            bindings={
                                'entity': ename, 'enum': enum_name, 'enum_values': vals_u,
                                'field': str(d1['field_name']).strip(),
                                'on_missing': 'preserve_existing' if opol == 'preserve_existing' else rlit,
                                'method': str(d1['method_name']).strip(),
                            },
                            authorized_paths=sorted(pm.keys()),
                            repo_root=rd, dep_rel_paths=[enum_rel], repo_rev_sha='f9a0c4a47fc3',
                        )

        for task in prereg['tasks']:
            tid = task['task_id']
            if tid in state['tasks'] and not force:
                print(f'  [CACHED] {model_key}:{tid}')
                continue

            # Ensure base repository working tree is completely clean before every task
            repo_src = ROOT / 'stage4_heldout' / 'repos' / task['repo']
            gst = subprocess.run(['git', 'status', '--porcelain'], cwd=repo_src, capture_output=True, text=True, check=True)
            if gst.stdout.strip():
                raise RuntimeError(f'Dirty base repository {task["repo"]} before {model_key}:{tid}:\n{gst.stdout}')

            with tempfile.TemporaryDirectory(prefix=f'exp4_base_{tid}_') as btd:
                base_dir = prepare_task_checkout(tid, Path(btd) / 'base')
                repomap = build_compact_repomap(base_dir, task['language'])

                t0 = time.perf_counter()
                res_native = run_arm_native(model_key, task, base_dir, repomap)
                res_cm = run_arm_codemod_native(model_key, task, base_dir, repomap)
                res_rdc = run_arm_rdc_full_discovery(model_key, task, base_dir, repomap, store, ds_root)
                dt = round(time.perf_counter() - t0, 1)

                state['tasks'][tid] = {
                    'task_id': tid,
                    'repo': task['repo'],
                    'language': task['language'],
                    'in_scope_gradable': task['in_scope_gradable'],
                    'expected_route_ground_truth': task['expected_route_ground_truth'],
                    'Native_FullCheckout_Agent': res_native,
                    'Codemod_Assisted_Native': res_cm,
                    'RDC_v32_FullDiscovery': res_rdc,
                }
                ckpt_path.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
                print(
                    f'  [{model_key}:{tid}] ({dt}s) '
                    f'Native={res_native["status"]}({res_native["usage"]["total_tokens"]}tok) | '
                    f'Codemod+Nat={res_cm["status"]}(cm={res_cm["used_codemod"]},{res_cm["usage"]["total_tokens"]}tok) | '
                    f'RDC={res_rdc["status"]}(route={res_rdc["discovered_route"]},match={res_rdc["route_match"]},'
                    f'disc={res_rdc["discovery_tokens"]},cg={res_rdc["codegen_repair_tokens"]},tot={res_rdc["usage"]["total_tokens"]}tok,'
                    f'pubComp={res_rdc["used_public_compose_by_ref"]})'
                )

    return state


def merge_results(prereg: dict) -> dict:
    models = ['sonnet', 'sol', 'haiku', 'luna']
    per_model = {}
    missing = []
    for mk in models:
        p = CKPT_DIR / f'exp4_{mk}.json'
        if not p.exists():
            missing.append(mk)
        else:
            per_model[mk] = json.loads(p.read_text(encoding='utf-8'))
    if missing:
        raise RuntimeError(f'Missing checkpoints for models: {missing}')

    def agg_arm(arm_name: str, model_keys: list[str], scope: str = 'in_scope') -> dict:
        n_tasks = 0
        landed = 0
        oracle_pass = 0
        fa = 0
        disc_tok = 0
        cg_tok = 0
        tot_tok = 0
        cost_usd = 0.0
        route_matches = 0
        pub_compose_ok = 0
        unsupported_caught = 0
        for mk in model_keys:
            for tid, entry in per_model[mk]['tasks'].items():
                in_sc = bool(entry['in_scope_gradable'])
                if scope == 'in_scope' and not in_sc:
                    continue
                if scope == 'all':
                    pass
                rec = entry[arm_name]
                n_tasks += 1
                disc_tok += int(rec.get('discovery_tokens', 0))
                cg_tok += int(rec.get('codegen_repair_tokens', 0))
                tot_tok += int(rec['usage']['total_tokens'])
                cost_usd += float(rec['usage'].get('cost_usd', 0.0))
                if in_sc:
                    if rec.get('landed'):
                        landed += 1
                    if (rec.get('oracle') or {}).get('passed'):
                        oracle_pass += 1
                    if rec.get('false_accept'):
                        fa += 1
                else:
                    if rec.get('status') == 'UNSUPPORTED_OUT_OF_STRATUM':
                        unsupported_caught += 1
                if rec.get('route_match'):
                    route_matches += 1
                if rec.get('used_public_compose_by_ref') and rec.get('landed'):
                    pub_compose_ok += 1
        return {
            'n': n_tasks,
            'landed': landed,
            'oracle_pass': oracle_pass,
            'false_accepts': fa,
            'discovery_tokens': disc_tok,
            'codegen_repair_tokens': cg_tok,
            'total_tokens': tot_tok,
            'tokens_per_landed': round(tot_tok / landed) if landed else None,
            'cost_usd': round(cost_usd, 6),
            'route_matches': route_matches,
            'public_compose_by_ref_landed': pub_compose_ok,
            'unsupported_caught': unsupported_caught,
        }

    summary_in_scope = {}
    summary_all_8 = {}
    for label, mks in [
        ('pooled_all_4_models', models),
        ('claude_both_tiers', ['sonnet', 'haiku']),
        ('codex_both_tiers', ['sol', 'luna']),
        ('frontier_mid', ['sonnet', 'sol']),
        ('lightweight', ['haiku', 'luna']),
    ] + [(mk, [mk]) for mk in models]:
        s_in = {arm: agg_arm(arm, mks, 'in_scope') for arm in ('Native_FullCheckout_Agent', 'Codemod_Assisted_Native', 'RDC_v32_FullDiscovery')}
        nat_t = s_in['Native_FullCheckout_Agent']['total_tokens']
        cm_t = s_in['Codemod_Assisted_Native']['total_tokens']
        rdc_t = s_in['RDC_v32_FullDiscovery']['total_tokens']
        nat_tpl = s_in['Native_FullCheckout_Agent']['tokens_per_landed']
        cm_tpl = s_in['Codemod_Assisted_Native']['tokens_per_landed']
        rdc_tpl = s_in['RDC_v32_FullDiscovery']['tokens_per_landed']
        s_in['comparisons'] = {
            'rdc_vs_native_gross_pct': round((1 - rdc_t / nat_t) * 100, 1) if nat_t else None,
            'rdc_vs_codemod_native_gross_pct': round((1 - rdc_t / cm_t) * 100, 1) if cm_t else None,
            'rdc_vs_native_tok_per_landed_pct': round((1 - rdc_tpl / nat_tpl) * 100, 1) if (nat_tpl and rdc_tpl) else None,
            'rdc_vs_codemod_native_tok_per_landed_pct': round((1 - rdc_tpl / cm_tpl) * 100, 1) if (cm_tpl and rdc_tpl) else None,
            'rdc_discovery_share_pct': round(s_in['RDC_v32_FullDiscovery']['discovery_tokens'] / rdc_t * 100, 1) if rdc_t else None,
        }
        summary_in_scope[label] = s_in

        s_all = {arm: agg_arm(arm, mks, 'all') for arm in ('Native_FullCheckout_Agent', 'Codemod_Assisted_Native', 'RDC_v32_FullDiscovery')}
        nat_a = s_all['Native_FullCheckout_Agent']['total_tokens']
        cm_a = s_all['Codemod_Assisted_Native']['total_tokens']
        rdc_a = s_all['RDC_v32_FullDiscovery']['total_tokens']
        s_all['comparisons'] = {
            'rdc_vs_native_gross_pct_all8': round((1 - rdc_a / nat_a) * 100, 1) if nat_a else None,
            'rdc_vs_codemod_native_gross_pct_all8': round((1 - rdc_a / cm_a) * 100, 1) if cm_a else None,
        }
        summary_all_8[label] = s_all

    out = {
        'experiment': 'RDC_v3.2_Exp4_FullCheckout_Discovery',
        'generated_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'v32_freeze_manifest_sha256': verify_v32_freeze()['manifest_sha256'],
        'preregistration_v32_sha256': verify_preregistration(),
        'summary_in_scope_7_tasks': summary_in_scope,
        'summary_all_8_tasks_incl_out_of_stratum': summary_all_8,
        'per_model_records': per_model,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
    print(f'\n[MERGED] Wrote {OUT_JSON}')
    p_in = summary_in_scope['pooled_all_4_models']
    p_cl = summary_in_scope['claude_both_tiers']
    p_all = summary_all_8['pooled_all_4_models']
    print('=== POOLED IN-SCOPE (28 paired 3-arm comparisons across 4 models) ===')
    for arm in ('Native_FullCheckout_Agent', 'Codemod_Assisted_Native', 'RDC_v32_FullDiscovery'):
        a = p_in[arm]
        print(f'  {arm:26s} | landed={a["landed"]:2d}/28 | oracle={a["oracle_pass"]:2d}/28 | FA={a["false_accepts"]} | disc={a["discovery_tokens"]:7d} | cg={a["codegen_repair_tokens"]:7d} | tot={a["total_tokens"]:7d} | tok/landed={a["tokens_per_landed"]}')
    print('  Pooled savings (in-scope 7):', p_in['comparisons'])
    print('  Claude savings (in-scope 7):', p_cl['comparisons'])
    print('  Pooled savings (all 8 incl FC_J6):', p_all['comparisons'])
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', type=str, default='', help='Comma-separated model keys: sonnet,haiku or sol,luna')
    parser.add_argument('--merge', action='store_true', help='Merge all 4 model checkpoints into final artifact')
    parser.add_argument('--force', action='store_true', help='Re-run even if cached')
    args = parser.parse_args()

    verify_v32_freeze()
    verify_preregistration()
    prereg = json.loads(PREREG_JSON.read_text(encoding='utf-8'))

    if args.models:
        for mk in [m.strip() for m in args.models.split(',') if m.strip()]:
            run_for_model(mk, prereg, force=args.force)
    if args.merge:
        merge_results(prereg)


if __name__ == '__main__':
    main()
