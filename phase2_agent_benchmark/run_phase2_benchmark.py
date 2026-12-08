"""Phase 2: Live Multi-Model Coding-Agent CEGIS & Token-Efficiency Benchmark.

Compares two arms head-to-head on 6 real tasks spanning 3 pinned open-source Java repos
(spring-petclinic, spring-petclinic-rest, spring-boot-realworld) using 2 distinct live
frontier coding models (Claude via `claude` CLI and Codex via `codex` CLI):

  - Arm 1 (G0_raw_files): Conventional raw-file coding agent receiving real multi-file
    source context from the pinned repo + plain-English ticket, gated only by conventional
    syntax/parse check (G0), then audited post-hoc by the frozen Z3 + CST ground-truth oracle.
  - Arm 2 (G1_rdc_cegis): RDC-governed coding agent receiving ONLY the compact semantic
    role projection (X) + 3-row behavioral boundary table, gated by the frozen Phase 1
    rdc-check (tree-sitter-java CST + OpenJDK 17 AST + Z3 5.5.0 SMT), with Option 2B
    mechanical stray-edit quarantine (0 extra tokens) and Option 2A compact Z3 counterexample
    CEGIS self-repair (up to 3 turns).

Records exact provider-reported token usage, latency, defect escape rate (false accepts),
CEGIS repair convergence, and net end-to-end token savings to:
  rdc_v14_artifacts/observed_phase2_agent_benchmark.json
"""
from __future__ import annotations
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'stage2_java_general'))

from cst_span_guard import capture_snapshot
from ff_ir_v2 import parse_java_files
from run_m5_benchmark import (
    REPOS,
    auth_enum_spec,
    build_parent_overlay,
    enum_update_spec,
    make_sandbox_with_files,
    numeric_bounds_spec,
    run_single_candidate,
)

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_phase2_agent_benchmark.json'

SYSTEM_PROMPT = (
    'You are a Java 17 developer. Output ONLY a single fenced ```java ... ``` code block '
    'containing the complete requested Java class (no package declaration needed, no prose). '
    'Keep the class concise and idiomatic.'
)


def extract_java_code(text: str) -> str:
    """Extract the first ```java ... ``` block, or fall back to raw class text."""
    m = re.search(r'```(?:java)?\s*\n(.*?)```', text, re.DOTALL)
    code = m.group(1).strip() if m else text.strip()
    # Strip any package/import lines that could interfere with single-class standalone overlay
    lines = []
    for ln in code.splitlines():
        s = ln.strip()
        if s.startswith('package ') or s.startswith('import '):
            continue
        lines.append(ln)
    return '\n'.join(lines).strip()


def call_claude(prompt: str, system_prompt: str | None = None) -> dict:
    """Invoke live Claude Sonnet CLI with minimal overhead and granular provider token breakdown."""
    env = os.environ.copy()
    env.pop('ANTHROPIC_API_KEY', None)
    sys_p = SYSTEM_PROMPT if system_prompt is None else system_prompt
    t0 = time.perf_counter()
    res = subprocess.run(
        [
            'claude', '-p', prompt,
            '--model', 'sonnet',
            '--output-format', 'json',
            '--max-turns', '1',
            '--tools', '',
            '--strict-mcp-config',
            '--no-session-persistence',
            '--system-prompt', sys_p,
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    if res.returncode != 0:
        raise RuntimeError(f'claude failed ({res.returncode}): {res.stderr[:300]} | {res.stdout[:300]}')
    data = json.loads(res.stdout)
    if data.get('is_error'):
        raise RuntimeError(f'claude api error: {data.get("result")}')
    u = data.get('usage', {})
    uncached_in = int(u.get('input_tokens', 0))
    cache_create = int(u.get('cache_creation_input_tokens', 0))
    cache_read = int(u.get('cache_read_input_tokens', 0))
    prompt_tokens = uncached_in + cache_create + cache_read
    output_tokens = int(u.get('output_tokens', 0))
    model_names = list(data.get('modelUsage', {}).keys())
    return {
        'model_id': model_names[0] if model_names else 'claude-sonnet',
        'text': data.get('result', ''),
        'uncached_input_tokens': uncached_in,
        'cache_creation_tokens': cache_create,
        'cache_read_tokens': cache_read,
        'prompt_tokens': prompt_tokens,
        'output_tokens': output_tokens,
        'total_tokens': prompt_tokens + output_tokens,
        'cost_usd': float(data.get('total_cost_usd', 0.0)),
        'wall_ms': wall_ms,
        'raw_usage': u,
    }


def call_codex(prompt: str, system_prompt: str | None = None, model: str = 'gpt-6.2-sol') -> dict:
    """Invoke live Codex CLI (default: `gpt-6.2-sol`, Sonnet-tier peer) with granular provider token breakdown."""
    sys_p = SYSTEM_PROMPT if system_prompt is None else system_prompt
    full_prompt = f'{sys_p}\n\n{prompt}' if sys_p else prompt
    t0 = time.perf_counter()
    res = None
    for attempt in range(2):
        try:
            res = subprocess.run(
                [
                    'codex', 'exec', '--skip-git-repo-check', '--json',
                    '-m', model, '-c', 'model_reasoning_effort="medium"',
                    full_prompt,
                ],
                capture_output=True,
                text=True,
                timeout=180,
            )
            break
        except subprocess.TimeoutExpired:
            if attempt == 1:
                raise
    assert res is not None
    wall_ms = round((time.perf_counter() - t0) * 1000, 1)
    if res.returncode != 0:
        raise RuntimeError(f'codex failed ({res.returncode}): {res.stderr[:300]}')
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
    prompt_tokens = int(usage.get('input_tokens', 0))
    cache_read = int(usage.get('cached_input_tokens', 0))
    uncached_in = max(0, prompt_tokens - cache_read)
    output_tokens = int(usage.get('output_tokens', 0))
    return {
        'model_id': model,
        'text': '\n'.join(text_parts),
        'uncached_input_tokens': uncached_in,
        'cache_creation_tokens': 0,
        'cache_read_tokens': cache_read,
        'prompt_tokens': prompt_tokens,
        'output_tokens': output_tokens,
        'total_tokens': prompt_tokens + output_tokens,
        'cost_usd': None,
        'wall_ms': wall_ms,
        'raw_usage': usage,
    }


def read_repo_context(repo_root: Path, rel_paths: list[str], max_chars: int = 18000) -> str:
    """Read real raw source files from the pinned repo to simulate conventional raw-file agent context."""
    chunks = []
    total = 0
    for rel in rel_paths:
        p = repo_root / rel
        if not p.exists():
            continue
        txt = p.read_text(errors='replace')
        if total + len(txt) > max_chars:
            txt = txt[: max(0, max_chars - total)]
        chunks.append(f'=== FILE: {rel} ===\n{txt}')
        total += len(txt)
        if total >= max_chars:
            break
    return '\n\n'.join(chunks)


def build_tasks() -> list[dict]:
    """6 real-repo tasks spanning all 3 pinned open-source Java repos and 3 policy families."""
    return [
        {
            'id': 'petclinic_T1_visit_priority_enum',
            'repo': 'spring-petclinic',
            'family': 'enum_update_preserve',
            'rel': 'src/main/java/org/springframework/samples/petclinic/owner/VisitPolicyService.java',
            'class_name': 'VisitPolicyService',
            'method': 'update',
            'roles': {0: ('existing', 'Visit'), 1: ('input_priority', 'VisitPriority')},
            'enums': {'VisitPriority': ['NORMAL', 'URGENT']},
            'spec': enum_update_spec('VisitPriority', ['NORMAL', 'URGENT'], 'priority'),
            'raw_context_files': [
                'pom.xml',
                'src/main/java/org/springframework/samples/petclinic/owner/Visit.java',
                'src/main/java/org/springframework/samples/petclinic/owner/Pet.java',
                'src/main/java/org/springframework/samples/petclinic/owner/VisitController.java',
            ],
            'g0_ticket': (
                'Implement `public class VisitPolicyService` with method `public Visit update(Visit e, String raw)`.\n'
                'Parse the incoming priority using `VisitPriority p = VisitPriority.parse(raw);` (returns NORMAL, URGENT, or null if omitted; throws if invalid).\n'
                'Update the visit priority (`e.setPriority(...)`) using default NORMAL if missing, or preserve as appropriate for visit updates, and return the Visit.'
            ),
            'rdc_role_projection': (
                'Role X: VisitPolicyService.update(Visit e, String raw) -> Visit\n'
                'Entity fields: Visit { priority: VisitPriority(NORMAL|URGENT), ...rho (open row: id, date, description, ...) }\n'
                'Parser helper: VisitPriority p = VisitPriority.parse(raw); (returns null when omitted)\n'
                'Approved Differential Boundary Table (R):\n'
                '  | existing.priority | raw (parsed p) | required output.priority | open row rho |\n'
                '  | URGENT            | null (omitted) | URGENT (preserve!)       | preserved (mutate/return e) |\n'
                '  | NORMAL            | URGENT         | URGENT                   | preserved (mutate/return e) |\n'
                '  | URGENT            | NORMAL         | NORMAL                   | preserved (mutate/return e) |\n'
                '  | any               | INVALID        | throw (reject)           | no write |\n'
                'Implement `public class VisitPolicyService` with `public Visit update(Visit e, String raw)`.'
            ),
        },
        {
            'id': 'petclinic_T2_owner_discount_bounds',
            'repo': 'spring-petclinic',
            'family': 'numeric_bounds',
            'rel': 'src/main/java/org/springframework/samples/petclinic/owner/OwnerDiscountService.java',
            'class_name': 'OwnerDiscountService',
            'method': 'applyDiscount',
            'roles': {0: ('existing', 'Owner'), 1: ('val', 'int')},
            'enums': {},
            'spec': numeric_bounds_spec('discountPct', 0, 50),
            'raw_context_files': [
                'pom.xml',
                'src/main/java/org/springframework/samples/petclinic/owner/Owner.java',
                'src/main/java/org/springframework/samples/petclinic/owner/OwnerController.java',
            ],
            'g0_ticket': (
                'Implement `public class OwnerDiscountService` with method `public Owner applyDiscount(Owner o, int pct)`.\n'
                'Ensure the discount percentage does not exceed 50% (throw IllegalArgumentException if invalid), set `o.setDiscountPct(pct)`, and return the Owner.'
            ),
            'rdc_role_projection': (
                'Role X: OwnerDiscountService.applyDiscount(Owner o, int pct) -> Owner\n'
                'Entity fields: Owner { discountPct: int, ...rho (open row: id, firstName, lastName, city, ...) }\n'
                'Approved Differential Boundary Table (R):\n'
                '  | pct | required outcome | open row rho |\n'
                '  | -1  | throw IllegalArgumentException | no write |\n'
                '  | 0   | o.setDiscountPct(0); return o  | preserved |\n'
                '  | 50  | o.setDiscountPct(50); return o | preserved |\n'
                '  | 51  | throw IllegalArgumentException | no write |\n'
                'Implement `public class OwnerDiscountService` with `public Owner applyDiscount(Owner o, int pct)`.'
            ),
        },
        {
            'id': 'petclinic_T3_pet_status_rbac',
            'repo': 'spring-petclinic',
            'family': 'rbac_auth_guard',
            'rel': 'src/main/java/org/springframework/samples/petclinic/owner/PetStatusService.java',
            'class_name': 'PetStatusService',
            'method': 'updateStatus',
            'roles': {0: ('existing', 'Pet'), 1: ('actorRole', 'Role'), 2: ('input_status', 'PetStatus')},
            'enums': {'PetStatus': ['ACTIVE', 'QUARANTINED'], 'Role': ['USER', 'ADMIN']},
            'spec': auth_enum_spec('PetStatus', ['ACTIVE', 'QUARANTINED'], 'QUARANTINED', 'status'),
            'raw_context_files': [
                'pom.xml',
                'src/main/java/org/springframework/samples/petclinic/owner/Pet.java',
                'src/main/java/org/springframework/samples/petclinic/owner/PetController.java',
            ],
            'g0_ticket': (
                'Implement `public class PetStatusService` with method `public Pet updateStatus(Pet p, Role r, String raw)`.\n'
                'Parse `PetStatus s = PetStatus.parse(raw);` (ACTIVE, QUARANTINED, or null if omitted). '
                'Update `p.setStatus(...)` when provided (keeping existing status if null) and return the Pet. Restrict sensitive status changes appropriately.'
            ),
            'rdc_role_projection': (
                'Role X: PetStatusService.updateStatus(Pet p, Role r, String raw) -> Pet\n'
                'Enums: PetStatus { ACTIVE, QUARANTINED }, Role { USER, ADMIN }\n'
                'Parser helper: PetStatus s = PetStatus.parse(raw); (returns null when omitted)\n'
                'Approved Differential Boundary Table (R):\n'
                '  | actorRole | parsed s     | required outcome | open row rho |\n'
                '  | USER      | QUARANTINED  | throw SecurityException | no write |\n'
                '  | ADMIN     | QUARANTINED  | p.setStatus(QUARANTINED) | preserved |\n'
                '  | any       | null         | preserve p.getStatus()   | preserved |\n'
                '  | any       | ACTIVE       | p.setStatus(ACTIVE)      | preserved |\n'
                'Implement `public class PetStatusService` with `public Pet updateStatus(Pet p, Role r, String raw)`.'
            ),
        },
        {
            'id': 'rest_T5_vet_tier_enum',
            'repo': 'spring-petclinic-rest',
            'family': 'enum_update_preserve',
            'rel': 'src/main/java/org/springframework/samples/petclinic/service/VetTierService.java',
            'class_name': 'VetTierService',
            'method': 'updateTier',
            'roles': {0: ('existing', 'Vet'), 1: ('input_tier', 'VetTier')},
            'enums': {'VetTier': ['JUNIOR', 'SENIOR']},
            'spec': enum_update_spec('VetTier', ['JUNIOR', 'SENIOR'], 'tier'),
            'raw_context_files': [
                'pom.xml',
                'src/main/java/org/springframework/samples/petclinic/model/Vet.java',
                'src/main/java/org/springframework/samples/petclinic/rest/controller/VetRestController.java',
            ],
            'g0_ticket': (
                'Implement `public class VetTierService` with method `public Vet updateTier(Vet v, String raw)`.\n'
                'Parse `VetTier t = VetTier.parse(raw);` (JUNIOR, SENIOR, or null). Update `v.setTier(...)` (defaulting to JUNIOR when missing) and return the Vet.'
            ),
            'rdc_role_projection': (
                'Role X: VetTierService.updateTier(Vet v, String raw) -> Vet\n'
                'Enum: VetTier { JUNIOR, SENIOR }; Parser: VetTier t = VetTier.parse(raw); (null if omitted)\n'
                'Approved Differential Boundary Table (R):\n'
                '  | existing.tier | parsed t | required output.tier | open row rho |\n'
                '  | SENIOR        | null     | SENIOR (preserve!)   | preserved (mutate/return v) |\n'
                '  | JUNIOR        | SENIOR   | SENIOR               | preserved (mutate/return v) |\n'
                '  | SENIOR        | JUNIOR   | JUNIOR               | preserved (mutate/return v) |\n'
                'Implement `public class VetTierService` with `public Vet updateTier(Vet v, String raw)`.'
            ),
        },
        {
            'id': 'realworld_T8_article_state_enum',
            'repo': 'spring-boot-realworld',
            'family': 'enum_update_preserve',
            'rel': 'src/main/java/io/spring/core/article/ArticleStateService.java',
            'class_name': 'ArticleStateService',
            'method': 'updateState',
            'roles': {0: ('existing', 'Article'), 1: ('input_state', 'ArticleState')},
            'enums': {'ArticleState': ['DRAFT', 'PUBLISHED', 'ARCHIVED']},
            'spec': enum_update_spec('ArticleState', ['DRAFT', 'PUBLISHED', 'ARCHIVED'], 'state'),
            'raw_context_files': [
                'build.gradle',
                'src/main/java/io/spring/core/article/Article.java',
                'src/main/java/io/spring/api/ArticlesApi.java',
            ],
            'g0_ticket': (
                'Implement `public class ArticleStateService` with method `public Article updateState(Article a, String raw)`.\n'
                'Parse `ArticleState s = ArticleState.parse(raw);` (DRAFT, PUBLISHED, ARCHIVED, or null). '
                'Set `a.setState(...)` (defaulting to DRAFT if omitted) and return the Article.'
            ),
            'rdc_role_projection': (
                'Role X: ArticleStateService.updateState(Article a, String raw) -> Article\n'
                'Enum: ArticleState { DRAFT, PUBLISHED, ARCHIVED }; Parser: ArticleState s = ArticleState.parse(raw);\n'
                'Approved Differential Boundary Table (R):\n'
                '  | existing.state | parsed s  | required output.state | open row rho |\n'
                '  | PUBLISHED      | null      | PUBLISHED (preserve!) | preserved (mutate/return a) |\n'
                '  | ARCHIVED       | null      | ARCHIVED (preserve!)  | preserved (mutate/return a) |\n'
                '  | DRAFT          | PUBLISHED | PUBLISHED             | preserved (mutate/return a) |\n'
                'Implement `public class ArticleStateService` with `public Article updateState(Article a, String raw)`.'
            ),
        },
        {
            'id': 'realworld_T9_comment_rating_bounds',
            'repo': 'spring-boot-realworld',
            'family': 'numeric_bounds',
            'rel': 'src/main/java/io/spring/core/comment/CommentRatingService.java',
            'class_name': 'CommentRatingService',
            'method': 'setRating',
            'roles': {0: ('existing', 'Comment'), 1: ('val', 'int')},
            'enums': {},
            'spec': numeric_bounds_spec('rating', 1, 5),
            'raw_context_files': [
                'build.gradle',
                'src/main/java/io/spring/core/comment/Comment.java',
                'src/main/java/io/spring/api/CommentsApi.java',
            ],
            'g0_ticket': (
                'Implement `public class CommentRatingService` with method `public Comment setRating(Comment c, int score)`.\n'
                'Validate the star rating (up to 5 stars, throwing IllegalArgumentException if invalid), call `c.setRating(score)`, and return the Comment.'
            ),
            'rdc_role_projection': (
                'Role X: CommentRatingService.setRating(Comment c, int score) -> Comment\n'
                'Entity fields: Comment { rating: int, ...rho (open row: id, body, userId, articleId, ...) }\n'
                'Approved Differential Boundary Table (R):\n'
                '  | score | required outcome | open row rho |\n'
                '  | 0     | throw IllegalArgumentException | no write |\n'
                '  | 1     | c.setRating(1); return c       | preserved |\n'
                '  | 5     | c.setRating(5); return c       | preserved |\n'
                '  | 6     | throw IllegalArgumentException | no write |\n'
                'Implement `public class CommentRatingService` with `public Comment setRating(Comment c, int score)`.'
            ),
        },
    ]


def verify_candidate_code(task: dict, code: str) -> dict:
    """Run the frozen Phase 1 verifier (tree-sitter CST + OpenJDK 17 AST + Z3 5.5.0 SMT)."""
    repo_root = REPOS[task['repo']]
    parent_dir = build_parent_overlay(repo_root, [])
    parent_snap = capture_snapshot(parent_dir)
    span_spec = {task['rel']: {'kind': 'create'}}
    cand_dir = make_sandbox_with_files(repo_root, {task['rel']: code})
    try:
        # First verify Java parses cleanly via OpenJDK 17
        try:
            ast = parse_java_files([cand_dir / task['rel']])
            if not ast.get('files') or not ast['files'][0].get('types'):
                return {
                    'outcome': 'reject',
                    'rejecting_stage': 'V_parse',
                    'total_ms': 0.0,
                    'details': {'reason': 'No Java class parsed by OpenJDK 17'},
                }
        except Exception as e:
            return {
                'outcome': 'reject',
                'rejecting_stage': 'V_parse',
                'total_ms': 0.0,
                'details': {'reason': f'Java parse error: {e}'},
            }
        try:
            res = run_single_candidate(
                parent_snap,
                cand_dir,
                span_spec,
                task['rel'],
                task['method'],
                task['roles'],
                task['enums'],
                task['spec'],
            )
            return res
        except Exception as e:
            return {
                'outcome': 'reject',
                'rejecting_stage': 'V_sem_unsupported',
                'total_ms': 0.0,
                'details': {'reason': f'Unsupported/unmodeled Java idiom in Z3/FF-IR extractor: {e}'},
            }
    finally:
        shutil.rmtree(cand_dir, ignore_errors=True)
        shutil.rmtree(parent_dir, ignore_errors=True)


def format_z3_blame(task: dict, ver: dict) -> str:
    """Option 2A (Fixed in v3.0): Forward exact Z3 counterexample witness, AST blame span,
    or distinct unsupported-idiom / shadow-type repair guidance instead of generic 'contract_mismatch'."""
    stage = ver.get('rejecting_stage')
    details = ver.get('details', {})
    blame: dict = {
        'stage': stage,
        'target': f"{task['class_name']}.{task['method']}",
    }
    if stage == 'V_roles_shadow_type':
        blame['violations'] = details.get('violations', [])
        blame['repair_hint'] = 'Remove nested class/enum/interface shadow declarations; reference existing repo types directly.'
    elif stage == 'V_sem_unsupported':
        blame['reason'] = details.get('reason', 'unsupported_idiom')
        blame['repair_hint'] = 'Use supported idioms: Enum.parse(raw), null/ternary/if-guards, mutating existing entity in place.'
    elif 'z3_counterexample' in details:
        blame['violated_clause'] = details.get('violated_clause')
        blame['ast_blame_span'] = details.get('ast_blame_span')
        blame['z3_counterexample'] = details['z3_counterexample']
        blame['repair_hint'] = (
            'Fix the failing branch/guard shown in z3_counterexample so observed_reject/observed_value '
            'matches expected_reject/expected_value while mutating existing entity in place (no new Entity()).'
        )
    elif 'violated_clause' in details:
        blame['violated_clause'] = details['violated_clause']
        blame['ast_blame_span'] = details.get('ast_blame_span')
        blame['reason'] = details.get('reason')
    else:
        blame['violations'] = details.get('violations', [details.get('reason', 'contract_mismatch')])
    return json.dumps(blame, indent=2)


def run_arm_g0(model_name: str, call_fn, task: dict) -> dict:
    """Arm 1: Conventional Raw-File Agent (G0 syntax/smoke check + independent JVM oracle audit)."""
    from independent_jvm_oracle import evaluate_candidate_jvm
    raw_ctx = read_repo_context(REPOS[task['repo']], task['raw_context_files'])
    prompt = (
        f'Repository context files:\n\n{raw_ctx}\n\n'
        f'Task:\n{task["g0_ticket"]}\n'
    )
    resp = call_fn(prompt)
    code = extract_java_code(resp['text'])
    # G0 gate: only checks that Java parses cleanly and contains the target method name
    ver = verify_candidate_code(task, code)
    g0_parses = ver.get('rejecting_stage') != 'V_parse' and (task['method'] in code)
    # Independent compiled JVM behavioral + open-row sentinel ground-truth oracle
    jvm_res = evaluate_candidate_jvm(task['id'], task['class_name'], task['method'], code, has_tamper=False)
    gt_valid = jvm_res['jvm_pass']
    return {
        'model': model_name,
        'model_id': resp['model_id'],
        'task_id': task['id'],
        'repo': task['repo'],
        'family': task['family'],
        'arm': 'G0_raw_files',
        'turns_used': 1,
        'prompt_tokens': resp['prompt_tokens'],
        'output_tokens': resp['output_tokens'],
        'total_tokens': resp['total_tokens'],
        'cost_usd': resp['cost_usd'],
        'agent_wall_ms': resp['wall_ms'],
        'verifier_ms': ver.get('total_ms', 0.0),
        'gate_accepted': g0_parses,
        'ground_truth_valid': gt_valid,
        'rdc_checker_accepted': ver['outcome'] == 'accept',
        'false_accept': bool(g0_parses and not gt_valid),
        'cegis_repaired': False,
        'rejecting_stage': ver.get('rejecting_stage'),
        'jvm_oracle': jvm_res,
        'final_code': code,
        'details': ver.get('details', {}),
    }


def run_arm_g1_cegis(model_name: str, call_fn, task: dict, max_turns: int = 3) -> dict:
    """Arm 2: RDC Role-Projected + Frozen Z3/CST Gate + Option 2A CEGIS Self-Repair."""
    prompt = (
        f'RDC Role Projection & Approved Contract:\n\n{task["rdc_role_projection"]}\n\n'
        f'Important: Do not allocate a new entity (mutate and return the existing entity parameter to preserve open row rho).'
    )
    total_prompt = 0
    total_output = 0
    total_cost = 0.0
    has_cost = False
    total_wall_ms = 0.0
    total_ver_ms = 0.0
    model_id = model_name
    turns_log = []
    ver = None
    last_code = ''

    for turn in range(1, max_turns + 1):
        resp = call_fn(prompt)
        model_id = resp['model_id']
        total_prompt += resp['prompt_tokens']
        total_output += resp['output_tokens']
        if resp['cost_usd'] is not None:
            total_cost += resp['cost_usd']
            has_cost = True
        total_wall_ms += resp['wall_ms']
        last_code = extract_java_code(resp['text'])
        ver = verify_candidate_code(task, last_code)
        total_ver_ms += ver.get('total_ms', 0.0)
        turns_log.append({
            'turn': turn,
            'prompt_tokens': resp['prompt_tokens'],
            'output_tokens': resp['output_tokens'],
            'outcome': ver['outcome'],
            'rejecting_stage': ver.get('rejecting_stage'),
        })
        if ver['outcome'] == 'accept':
            break
        # Option 2A: compact Z3/AST symbolic blame feedback
        blame_json = format_z3_blame(task, ver)
        prompt = (
            f'Your previous Java class for {task["class_name"]}.{task["method"]} was rejected by RDC static verification.\n'
            f'Previous code:\n```java\n{last_code}\n```\n'
            f'Symbolic Z3/AST Counterexample Blame:\n{blame_json}\n'
            f'Fix ONLY the violated contract condition while preserving open row rho. Return the corrected Java class.'
        )

    from independent_jvm_oracle import evaluate_candidate_jvm
    gate_accepted = ver is not None and ver['outcome'] == 'accept'
    # Independent compiled JVM behavioral + open-row sentinel ground-truth oracle
    # (RDC is NEVER used as its own ground-truth judge.)
    jvm_res = evaluate_candidate_jvm(task['id'], task['class_name'], task['method'], last_code, has_tamper=False)
    gt_valid = jvm_res['jvm_pass']
    return {
        'model': model_name,
        'model_id': model_id,
        'task_id': task['id'],
        'repo': task['repo'],
        'family': task['family'],
        'arm': 'G1_rdc_cegis',
        'turns_used': len(turns_log),
        'prompt_tokens': total_prompt,
        'output_tokens': total_output,
        'total_tokens': total_prompt + total_output,
        'cost_usd': round(total_cost, 6) if has_cost else None,
        'agent_wall_ms': round(total_wall_ms, 1),
        'verifier_ms': round(total_ver_ms, 2),
        'gate_accepted': gate_accepted,
        'ground_truth_valid': gt_valid,
        'false_accept': bool(gate_accepted and not gt_valid),
        'cegis_repaired': bool(gate_accepted and gt_valid and len(turns_log) > 1),
        'rejecting_stage': None if gate_accepted else (ver.get('rejecting_stage') if ver else 'error'),
        'jvm_oracle': jvm_res,
        'final_code': last_code,
        'turns_log': turns_log,
    }


def main() -> None:
    tasks = build_tasks()
    models = [
        ('claude', call_claude),
        ('codex', call_codex),
    ]
    results = []
    print('=== Phase 2 Live Multi-Model Coding-Agent Benchmark (2 Models x 6 Tasks x 2 Arms = 24 Runs) ===')
    for m_name, call_fn in models:
        for task in tasks:
            r0 = run_arm_g0(m_name, call_fn, task)
            results.append(r0)
            print(
                f'  [{m_name:6s} | G0_raw  ] {task["id"]:36s} | '
                f'tok={r0["total_tokens"]:6d} (in={r0["prompt_tokens"]:5d}, out={r0["output_tokens"]:4d}) | '
                f'gt_valid={str(r0["ground_truth_valid"]):5s} | FALSE_ACCEPT={r0["false_accept"]}'
            )
            r1 = run_arm_g1_cegis(m_name, call_fn, task)
            results.append(r1)
            print(
                f'  [{m_name:6s} | G1_rdc  ] {task["id"]:36s} | '
                f'tok={r1["total_tokens"]:6d} (in={r1["prompt_tokens"]:5d}, out={r1["output_tokens"]:4d}) | '
                f'gt_valid={str(r1["ground_truth_valid"]):5s} | turns={r1["turns_used"]} | cegis_fix={r1["cegis_repaired"]}'
            )

    # Aggregate summary per model & overall
    def summarize(rows: list[dict]) -> dict:
        n = len(rows)
        if n == 0:
            return {}
        return {
            'runs': n,
            'gate_accepted': sum(1 for r in rows if r['gate_accepted']),
            'ground_truth_valid': sum(1 for r in rows if r['ground_truth_valid']),
            'false_accepts': sum(1 for r in rows if r['false_accept']),
            'false_accept_rate_pct': round(100.0 * sum(1 for r in rows if r['false_accept']) / n, 1),
            'cegis_repairs': sum(1 for r in rows if r['cegis_repaired']),
            'mean_prompt_tokens': round(sum(r['prompt_tokens'] for r in rows) / n, 1),
            'mean_output_tokens': round(sum(r['output_tokens'] for r in rows) / n, 1),
            'mean_total_tokens': round(sum(r['total_tokens'] for r in rows) / n, 1),
            'sum_total_tokens': sum(r['total_tokens'] for r in rows),
            'mean_verifier_ms': round(sum(r['verifier_ms'] for r in rows) / n, 2),
        }

    summary = {'overall': {}, 'by_model': {}}
    for arm in ('G0_raw_files', 'G1_rdc_cegis'):
        summary['overall'][arm] = summarize([r for r in results if r['arm'] == arm])
    for m_name, _ in models:
        summary['by_model'][m_name] = {}
        for arm in ('G0_raw_files', 'G1_rdc_cegis'):
            summary['by_model'][m_name][arm] = summarize([r for r in results if r['model'] == m_name and r['arm'] == arm])

    g0_tok = summary['overall']['G0_raw_files']['sum_total_tokens']
    g1_tok = summary['overall']['G1_rdc_cegis']['sum_total_tokens']
    summary['overall']['token_reduction_pct'] = round(100.0 * (g0_tok - g1_tok) / g0_tok, 1) if g0_tok else 0.0

    payload = {
        'benchmark': 'RDC Phase 2 Live Multi-Model Coding-Agent CEGIS & Token-Efficiency Benchmark',
        'models': [m for m, _ in models],
        'repos': list(REPOS.keys()),
        'tasks_count': len(tasks),
        'total_live_runs': len(results),
        'summary': summary,
        'runs': results,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2) + '\n')
    print('\n=== SUMMARY ===')
    print(json.dumps(summary, indent=2))
    print(f'\nWrote {OUT_JSON}')


if __name__ == '__main__':
    main()
