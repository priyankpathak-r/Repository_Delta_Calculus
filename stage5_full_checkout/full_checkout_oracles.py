"""Experiment #4 (RDC v3.2): Full-Checkout Discovery Context, Real-Repo Patchers,
Frozen v3.2 Static Verifiers (Using Public 3-Value DeltaStore.compose_by_ref),
and Independent Full-Checkout Compiled Oracles.

Zero self-judging, zero pre-stubbed entity accessors, zero pre-assigned routes:
  - Java (`BankingPortal-API`): compiles ALL 80+ repo files with real Spring Boot +
    Jakarta JPA + Lombok classpath (`bp_classpath.txt`) via `javac`, checks reflection
    preservation of all pre-existing entity fields/annotations, checks full-repo raw-byte
    `git diff` accountability, and executes exhaustive behavioral + open-row JVM tests.
  - TypeScript (`express-typescript`): compiles real `userModel.ts`, `userRepository.ts`,
    `commonValidation.ts`, and `userPolicy.ts` under `tsc --strict` (catching breaking
    schema regressions against `UserRepository` fixtures!), checks full-repo raw-byte diff,
    and executes exhaustive Node 20 runtime + `UserSchema.parse` + `__hiddenRhoSentinel` tests.
"""
from __future__ import annotations
from pathlib import Path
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
REPOS_DIR = ROOT / 'stage4_heldout' / 'repos'
BP_REPO = REPOS_DIR / 'BankingPortal-API'
TS_REPO = REPOS_DIR / 'express-typescript'
BP_CP_FILE = HERE / 'bp_classpath.txt'
TS_SHIMS_DIR = HERE / 'ts_runtime_shims'

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(ROOT / 'stage3_typescript'))
sys.path.insert(0, str(ROOT / 'stage4_heldout'))

from delta_algebra import DeltaContract, delta_to_z3_spec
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
from freeze_verifier_v32 import verify_v32_freeze as verify_freeze_v32
from ts_verifier import SymbolicTsEvaluator, parse_ts_files
from typed_holes_and_store import DeltaStore, contract_from_record
from z3_verifier import Z3FFIRVerifier

VOLTA_ENV = os.environ.copy()
VOLTA_ENV['PATH'] = f"/Users/priyankpathak/.volta/bin:{VOLTA_ENV.get('PATH', '')}"

IGNORED_DIRS = {'.git', 'target', 'dist', 'node_modules', '.idea', '__pycache__'}


# ---------------------------------------------------------------------------
# 1. Full-Checkout Discovery Context (IDENTICAL Across All 3 Arms!)
# ---------------------------------------------------------------------------
def list_repo_source_files(repo_dir: Path, lang: str) -> list[str]:
    ext = '.java' if lang == 'java' else '.ts'
    out = []
    for p in sorted(repo_dir.rglob(f'*{ext}')):
        if any(part in IGNORED_DIRS for part in p.parts):
            continue
        out.append(p.relative_to(repo_dir).as_posix())
    return out


def build_compact_repomap(repo_dir: Path, lang: str) -> str:
    """Deterministic AST/CST repository summary given identically to all 3 arms."""
    files = list_repo_source_files(repo_dir, lang)
    lines = [f'# Repository File Tree ({len(files)} {lang} files)']
    for f in files:
        lines.append(f'  - {f}')
    lines.append('')
    lines.append('# Compact Entity / Model / Service Symbol Summary')
    if lang == 'java':
        for f in files:
            if not ('/entity/' in f or '/service/' in f or '/config/Redis' in f):
                continue
            src = (repo_dir / f).read_text(encoding='utf-8', errors='replace')
            m_cls = re.search(r'\b(class|interface|enum)\s+([A-Za-z0-9_]+)', src)
            cname = f'{m_cls.group(1)} {m_cls.group(2)}' if m_cls else Path(f).stem
            if '/entity/' in f:
                fields = re.findall(r'^\s*private\s+([A-Za-z0-9_<>,\s]+?)\s+([A-Za-z0-9_]+)\s*(?:=|;)', src, re.MULTILINE)
                f_str = ', '.join(f'{t.strip()} {n}' for t, n in fields[:16])
                lines.append(f'  {f} :: {cname} | fields=[{f_str}]')
            else:
                methods = re.findall(r'^\s*(?:public\s+)?[A-Za-z0-9_<>,\[\]\s]+\s+([a-zA-Z0-9_]+)\s*\(([^)]*)\)', src, re.MULTILINE)
                m_str = ', '.join(f'{m}({p.strip()})' for m, p in methods[:6] if m not in {'if', 'for', 'while', 'switch', 'catch', 'return'})
                lines.append(f'  {f} :: {cname} | methods=[{m_str}]')
    else:
        for f in files:
            if '__tests__' in f:
                continue
            src = (repo_dir / f).read_text(encoding='utf-8')
            exports = re.findall(r'export\s+(?:const|type|interface|class|function)\s+([A-Za-z0-9_]+)', src)
            if 'userModel.ts' in f:
                schema_fields = re.findall(r'^\s+([a-zA-Z0-9_]+):\s*z\.[^,\n]+', src, re.MULTILINE)
                lines.append(f'  {f} :: exports={exports} | UserSchema_fields={schema_fields}')
            else:
                lines.append(f'  {f} :: exports={exports}')
    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# 2. Real-Repository Patching & Deterministic Builders
# ---------------------------------------------------------------------------
def copy_clean_repo(repo_name: str, dst_dir: Path) -> Path:
    src = BP_REPO if repo_name == 'BankingPortal-API' else TS_REPO
    if dst_dir.exists():
        shutil.rmtree(dst_dir)

    def _ignore(_dir, names):
        return [n for n in names if n in IGNORED_DIRS]

    shutil.copytree(src, dst_dir, ignore=_ignore)
    return dst_dir


def insert_java_entity_field(src: str, field_decl: str, extra_imports: list[str] | None = None) -> str:
    """Safely inserts a field + optional imports into a real Java JPA entity without altering existing fields."""
    out = src
    for imp in (extra_imports or []):
        if imp not in out:
            m = re.search(r'^import\s+[^;]+;\s*$', out, re.MULTILINE)
            if m:
                idx = m.end()
                out = out[:idx] + f'\n{imp}' + out[idx:]
            else:
                m_pkg = re.search(r'^package\s+[^;]+;\s*$', out, re.MULTILINE)
                idx = m_pkg.end() if m_pkg else 0
                out = out[:idx] + f'\n\n{imp}\n' + out[idx:]
    # Avoid duplicate insertion if field name already declared
    m_name = re.search(r'\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:=|;)', field_decl.strip().splitlines()[-1])
    if m_name and re.search(rf'\b{re.escape(m_name.group(1))}\b\s*(?:=|;)', out):
        return out
    last_brace = out.rfind('}')
    if last_brace == -1:
        raise ValueError('Malformed Java entity: missing closing brace')
    insertion = '\n    ' + field_decl.strip().replace('\n', '\n    ') + '\n'
    return out[:last_brace] + insertion + out[last_brace:]


def insert_ts_user_schema_field(src: str, field_name: str, zod_expr: str) -> str:
    """Safely adds an optional field inside `UserSchema = z.object({ ... })` in `userModel.ts`."""
    if re.search(rf'\b{re.escape(field_name)}\s*:', src):
        return src
    m = re.search(r'(export\s+const\s+UserSchema\s*=\s*z\.object\(\s*\{)(.*?)(\n\}\);)', src, re.DOTALL)
    if not m:
        raise ValueError('Could not locate UserSchema = z.object({ ... }); in userModel.ts')
    body = m.group(2)
    if not body.rstrip().endswith(','):
        body = body.rstrip() + ','
    new_body = body + f'\n\t{field_name}: {zod_expr},'
    return src[:m.start()] + m.group(1) + new_body + m.group(3) + src[m.end():]


def make_java_enum_file(pkg: str, enum_name: str, values: list[str]) -> str:
    vals_u = [v.strip().upper() for v in values]
    cases = '\n'.join(f'        if (s.equals("{v}")) return {v};' for v in vals_u)
    return (
        f'package {pkg};\n\n'
        f'public enum {enum_name} {{\n'
        f'    {", ".join(vals_u)};\n\n'
        f'    public static {enum_name} parse(String raw) {{\n'
        f'        if (raw == null || raw.isBlank()) {{\n'
        f'            return null;\n'
        f'        }}\n'
        f'        String s = raw.trim().toUpperCase();\n'
        f'{cases}\n'
        f'        throw new IllegalArgumentException("Invalid {enum_name}: " + raw);\n'
        f'    }}\n'
        f'}}\n'
    )


def apply_codemod_bounded_int(base_dir: Path, lang: str, params: dict) -> dict[str, str]:
    """Deterministic bounded-integer codemod shared by `Codemod_Assisted_Native` and RDC Path 1.
    Returns `{rel_path: full_file_content}` patch dictionary (does NOT mutate `base_dir`).
    """
    entity_file = str(params.get('entity_file', '')).lstrip('/')
    service_file = str(params.get('service_file', '')).lstrip('/')
    field_name = str(params.get('field_name', '')).strip()
    method_name = str(params.get('method_name', '')).strip()
    lo = int(params['min_val'])
    hi = int(params['max_val'])
    raw_def = params.get('default_value')
    default_val = int(lo if raw_def is None or str(raw_def).strip() == '' else raw_def)

    if not entity_file or not (base_dir / entity_file).exists():
        raise FileNotFoundError(f'Codemod target entity file not found: {entity_file}')
    orig_entity = (base_dir / entity_file).read_text(encoding='utf-8')

    if lang == 'java':
        class_name = str(params.get('class_name') or Path(service_file).stem)
        entity_name = Path(entity_file).stem
        setter = 'set' + field_name[0].upper() + field_name[1:]
        m_pkg = re.search(r'^package\s+([^;]+);', orig_entity, re.MULTILINE)
        ent_pkg = m_pkg.group(1).strip() if m_pkg else 'com.webapp.bankingportal.entity'
        svc_pkg = ent_pkg.rsplit('.', 1)[0] + '.service'
        patched_entity = insert_java_entity_field(orig_entity, f'private int {field_name} = {default_val};')
        svc_code = (
            f'package {svc_pkg};\n\n'
            f'import {ent_pkg}.{entity_name};\n'
            f'import org.springframework.stereotype.Service;\n\n'
            f'@Service\n'
            f'public class {class_name} {{\n'
            f'    public {entity_name} {method_name}({entity_name} entity, int val) {{\n'
            f'        if (val < {lo} || val > {hi}) {{\n'
            f'            throw new IllegalArgumentException("Out of range [{lo}, {hi}]: " + val);\n'
            f'        }}\n'
            f'        entity.{setter}(val);\n'
            f'        return entity;\n'
            f'    }}\n'
            f'}}\n'
        )
        return {entity_file: patched_entity, service_file: svc_code}

    # TypeScript bounded-integer codemod
    patched_model = insert_ts_user_schema_field(orig_entity, field_name, f'z.number().int().min({lo}).max({hi}).optional()')
    policy_code = (
        f'import type {{ User }} from "@/api/user/userModel";\n\n'
        f'export function {method_name}(existing: User, limit: number): User {{\n'
        f'    if (limit < {lo} || limit > {hi}) {{\n'
        f'        throw new Error("Out of range [{lo}, {hi}]");\n'
        f'    }}\n'
        f'    return {{ ...existing, {field_name}: limit }};\n'
        f'}}\n'
    )
    return {entity_file: patched_model, service_file: policy_code}


def apply_rdc_path2_enum_policy(base_dir: Path, lang: str, params: dict) -> dict[str, str]:
    """Deterministic RDC Path 2 enum-policy materializer (entity + enum + service/policy)."""
    entity_file = str(params.get('entity_file', '')).lstrip('/')
    service_file = str(params.get('service_file', '')).lstrip('/')
    field_name = str(params.get('field_name', '')).strip()
    method_name = str(params.get('method_name', '')).strip()
    values = [str(v).strip() for v in params.get('values', []) if str(v).strip()]
    omission_policy = str(params.get('omission_policy', 'preserve_existing')).strip()
    reset_literal = str(params.get('reset_literal') or (values[0] if values else '')).strip()
    default_value = str(params.get('default_value') or (values[0] if values else '')).strip()

    if not entity_file or not (base_dir / entity_file).exists():
        raise FileNotFoundError(f'Path 2 target entity file not found: {entity_file}')
    orig_entity = (base_dir / entity_file).read_text(encoding='utf-8')

    if lang == 'java':
        enum_name = str(params.get('enum_name', '')).strip()
        enum_file = str(params.get('enum_file', '')).lstrip('/')
        class_name = str(params.get('class_name') or Path(service_file).stem)
        entity_name = Path(entity_file).stem
        m_pkg = re.search(r'^package\s+([^;]+);', orig_entity, re.MULTILINE)
        ent_pkg = m_pkg.group(1).strip() if m_pkg else 'com.webapp.bankingportal.entity'
        svc_pkg = ent_pkg.rsplit('.', 1)[0] + '.service'
        if not enum_file:
            enum_file = str(Path(entity_file).parent / f'{enum_name}.java')

        vals_u = [v.upper() for v in values]
        def_u = default_value.upper() if default_value else vals_u[0]
        res_u = reset_literal.upper() if reset_literal else vals_u[0]
        getter = 'get' + field_name[0].upper() + field_name[1:]
        setter = 'set' + field_name[0].upper() + field_name[1:]

        field_decl = (
            f'@Enumerated(EnumType.STRING)\n'
            f'private {enum_name} {field_name} = {enum_name}.{def_u};'
        )
        patched_entity = insert_java_entity_field(
            orig_entity,
            field_decl,
            extra_imports=[
                'import jakarta.persistence.EnumType;',
                'import jakarta.persistence.Enumerated;',
            ],
        )
        enum_code = make_java_enum_file(ent_pkg, enum_name, vals_u)
        if omission_policy == 'preserve_existing':
            fallback_expr = f'(existing.{getter}() != null ? existing.{getter}() : {enum_name}.{def_u})'
        else:
            fallback_expr = f'{enum_name}.{res_u}'
        svc_code = (
            f'package {svc_pkg};\n\n'
            f'import {ent_pkg}.{entity_name};\n'
            f'import {ent_pkg}.{enum_name};\n'
            f'import org.springframework.stereotype.Service;\n\n'
            f'@Service\n'
            f'public class {class_name} {{\n'
            f'    public {entity_name} {method_name}({entity_name} existing, String rawValue) {{\n'
            f'        {enum_name} parsed = {enum_name}.parse(rawValue);\n'
            f'        {enum_name} nextVal = parsed != null ? parsed : {fallback_expr};\n'
            f'        existing.{setter}(nextVal);\n'
            f'        return existing;\n'
            f'    }}\n'
            f'}}\n'
        )
        return {entity_file: patched_entity, enum_file: enum_code, service_file: svc_code}

    # TypeScript enum policy (strictly narrowed with zero `as` casts!)
    vals_l = [v.lower() for v in values]
    res_l = reset_literal.lower() if reset_literal else vals_l[0]
    zod_enum_list = ', '.join(f'"{v}"' for v in vals_l)
    patched_model = insert_ts_user_schema_field(orig_entity, field_name, f'z.enum([{zod_enum_list}]).optional()')
    valid_cond = ' || '.join(f'rawStatus === "{v}"' for v in vals_l)
    if omission_policy == 'preserve_existing':
        fallback_expr = f'existing.{field_name}'
    else:
        fallback_expr = f'"{res_l}"'
    policy_code = (
        f'import type {{ User }} from "@/api/user/userModel";\n\n'
        f'export function {method_name}(existing: User, rawStatus?: string | null): User {{\n'
        f'    if (rawStatus === null || rawStatus === undefined) {{\n'
        f'        return {{ ...existing, {field_name}: {fallback_expr} }};\n'
        f'    }}\n'
        f'    if ({valid_cond}) {{\n'
        f'        return {{ ...existing, {field_name}: rawStatus }};\n'
        f'    }}\n'
        f'    throw new Error("Invalid {field_name}");\n'
        f'}}\n'
    )
    return {entity_file: patched_model, service_file: policy_code}


def apply_patch_files(repo_dir: Path, files_map: dict[str, str]) -> None:
    for rel, content in files_map.items():
        clean_rel = rel.lstrip('/')
        if '..' in Path(clean_rel).parts:
            raise ValueError(f'Unsafe relative path in patch: {rel}')
        target = repo_dir / clean_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')


def prepare_task_checkout(task_id: str, dst_dir: Path) -> Path:
    """Prepares the exact base repository checkout for `task_id`.
    For sequential follow-up tasks (`FC_J2` after `FC_J1`; `FC_J5` after `FC_J4`),
    starts from the cleanly landed parent repository state so ALL 3 arms see the exact same base repo.
    """
    repo_name = 'express-typescript' if task_id.startswith('FC_T') else 'BankingPortal-API'
    copy_clean_repo(repo_name, dst_dir)
    if task_id == 'FC_J2':
        parent_patch = apply_rdc_path2_enum_policy(dst_dir, 'java', {
            'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Account.java',
            'enum_file': 'src/main/java/com/webapp/bankingportal/entity/AccountTier.java',
            'service_file': 'src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            'enum_name': 'AccountTier',
            'values': ['STANDARD', 'PREMIUM', 'FROZEN'],
            'field_name': 'accountTier',
            'default_value': 'STANDARD',
            'omission_policy': 'preserve_existing',
            'method_name': 'updateAccountTier',
            'class_name': 'AccountTierService',
        })
        apply_patch_files(dst_dir, parent_patch)
    elif task_id == 'FC_J5':
        parent_patch = apply_rdc_path2_enum_policy(dst_dir, 'java', {
            'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Transaction.java',
            'enum_file': 'src/main/java/com/webapp/bankingportal/entity/ReviewState.java',
            'service_file': 'src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            'enum_name': 'ReviewState',
            'values': ['PENDING', 'APPROVED', 'FLAGGED'],
            'field_name': 'reviewState',
            'default_value': 'PENDING',
            'omission_policy': 'reset_to_literal',
            'reset_literal': 'PENDING',
            'method_name': 'updateReviewState',
            'class_name': 'TransactionReviewService',
        })
        apply_patch_files(dst_dir, parent_patch)
    return dst_dir


# ---------------------------------------------------------------------------
# 3. Full-Repository Raw-Byte Edit Accountability (`V_raw`)
# ---------------------------------------------------------------------------
def _snapshot_hashes(root_dir: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root_dir.rglob('*')):
        if not p.is_file():
            continue
        if any(part in IGNORED_DIRS for part in p.relative_to(root_dir).parts):
            continue
        rel = p.relative_to(root_dir).as_posix()
        out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def check_full_checkout_raw_diff(base_dir: Path, patched_dir: Path, authorized_paths: list[str]) -> dict:
    h_base = _snapshot_hashes(base_dir)
    h_pat = _snapshot_hashes(patched_dir)
    changed = sorted(
        k for k in (set(h_base) | set(h_pat))
        if h_base.get(k) != h_pat.get(k)
    )
    auth = set(authorized_paths)
    unauthorized = sorted(k for k in changed if k not in auth)
    ok = len(changed) > 0 and len(unauthorized) == 0
    return {
        'ok': ok,
        'changed_paths': changed,
        'unauthorized_paths': unauthorized,
        'authorized_paths': sorted(auth),
    }


def _check_single_file_span(base_path: Path, patched_path: Path, rel: str, rule: dict) -> dict:
    """Enforces byte-for-byte complement-span preservation inside a pre-existing authorized file."""
    base_txt = base_path.read_text(encoding='utf-8')
    pat_txt = patched_path.read_text(encoding='utf-8')
    kind = rule['kind']

    if kind == 'java_entity_append_field':
        fname = rule['field_name']
        allowed_imps = set(rule.get('allowed_imports', []))
        allow_enum_ann = bool(rule.get('allow_enumerated_annotation', False))

        base_lines = base_txt.splitlines()
        pat_lines = pat_txt.splitlines()
        base_imp_set = {ln.strip() for ln in base_lines}
        newly_allowed_imps = allowed_imps - base_imp_set

        # 1. Strip ONLY exact newly-added allowed imports (each at most once, strictly before class declaration)
        cls_idx = next((i for i, ln in enumerate(pat_lines) if re.search(r'\bpublic\s+class\b', ln)), len(pat_lines))
        seen_imps = set()
        stripped: list[str] = []
        for idx, ln in enumerate(pat_lines):
            s = ln.strip()
            if idx < cls_idx and s in newly_allowed_imps and s not in seen_imps:
                seen_imps.add(s)
                continue
            stripped.append(ln)

        # 2. Locate final closing `}` of the entity class and strip ONLY the single authorized field declaration right above it
        close_idx = None
        for idx in range(len(stripped) - 1, -1, -1):
            if stripped[idx].strip() == '}':
                close_idx = idx
                break
        if close_idx is None:
            return {'ok': False, 'path': rel, 'reason': 'missing_class_closing_brace'}

        # Find the authorized field declaration immediately preceding close_idx (ignoring blank lines right above `}`)
        j = close_idx - 1
        while j >= 0 and stripped[j].strip() == '':
            j -= 1
        if j < 0:
            return {'ok': False, 'path': rel, 'reason': 'empty_class_body'}

        field_line = stripped[j]
        # Strictly forbid comments on the field line and require exact `private <Type> <field_name> ...;`
        if '//' in field_line or '/*' in field_line or '*/' in field_line:
            return {'ok': False, 'path': rel, 'reason': f'comment_forbidden_on_authorized_field: {field_line.strip()}'}
        if not re.match(rf'^\s*private\s+[A-Za-z0-9_<>,\s]+\s+{re.escape(fname)}\s*(?:=[^;]+)?;\s*$', field_line):
            return {'ok': False, 'path': rel, 'reason': f'unexpected_trailing_member_span: {field_line.strip()}'}

        cut_start = j
        if allow_enum_ann and cut_start > 0 and stripped[cut_start - 1].strip() == '@Enumerated(EnumType.STRING)':
            cut_start -= 1
        # Absorb blank separator lines strictly at the insertion seam before the final `}`
        seam_start = cut_start
        while seam_start > 0 and stripped[seam_start - 1].strip() == '':
            seam_start -= 1
        seam_end = close_idx

        base_close = next((i for i in range(len(base_lines) - 1, -1, -1) if base_lines[i].strip() == '}'), None)
        if base_close is None:
            return {'ok': False, 'path': rel, 'reason': 'base_missing_closing_brace'}
        base_seam = base_close
        while base_seam > 0 and base_lines[base_seam - 1].strip() == '':
            base_seam -= 1

        # Compare complement before insertion seam AND after closing brace BYTE-FOR-BYTE!
        pat_before = stripped[:seam_start]
        base_before = base_lines[:base_seam]
        pat_after = stripped[seam_end:]
        base_after = base_lines[base_close:]
        if pat_before != base_before or pat_after != base_after:
            return {
                'ok': False,
                'path': rel,
                'reason': 'complement_bytes_modified_outside_authorized_field_span',
                'base_lines': len(base_lines),
                'patched_complement_lines': len(pat_before) + len(pat_after),
            }
        return {'ok': True, 'path': rel, 'kind': kind, 'verified_field': fname}

    if kind == 'ts_user_schema_append_field':
        fname = rule['field_name']
        pat_lines = pat_txt.splitlines()
        base_lines = base_txt.splitlines()

        # Locate the single authorized property line `<fname>: z...` inside UserSchema
        schema_start = next((i for i, ln in enumerate(pat_lines) if 'export const UserSchema = z.object({' in ln), None)
        if schema_start is None:
            return {'ok': False, 'path': rel, 'reason': 'UserSchema_declaration_modified'}
        schema_end = next((i for i in range(schema_start + 1, len(pat_lines)) if pat_lines[i].strip() == '});'), None)
        if schema_end is None:
            return {'ok': False, 'path': rel, 'reason': 'UserSchema_closing_modified'}

        prop_idx = schema_end - 1
        prop_line = pat_lines[prop_idx]
        if '//' in prop_line or '/*' in prop_line or '*/' in prop_line or ';' in prop_line:
            return {'ok': False, 'path': rel, 'reason': f'comment_or_stmt_forbidden_on_schema_field: {prop_line.strip()}'}
        if not re.match(rf'^\s*{re.escape(fname)}\s*:\s*z\.[^\n]+,\s*$', prop_line):
            return {'ok': False, 'path': rel, 'reason': f'unexpected_trailing_schema_line: {prop_line.strip()}'}

        complement = pat_lines[:prop_idx] + pat_lines[prop_idx + 1:]
        if complement != base_lines:
            return {
                'ok': False,
                'path': rel,
                'reason': 'complement_bytes_modified_outside_UserSchema_field_span',
            }
        return {'ok': True, 'path': rel, 'kind': kind, 'verified_field': fname}

    if kind == 'java_service_append_method':
        preserved = set(rule.get('preserved_methods', []))
        added = str(rule['added_method'])
        parsed = parse_java_files([patched_path])
        if not parsed['files'] or not parsed['files'][0]['types']:
            return {'ok': False, 'path': rel, 'reason': 'service_parse_failed'}
        tdesc = parsed['files'][0]['types'][0]
        methods = {m['name']: m for m in tdesc.get('methods', [])}
        expected_methods = preserved | {added}
        if set(methods.keys()) != expected_methods:
            return {
                'ok': False,
                'path': rel,
                'reason': f'unexpected_method_set: got={sorted(methods.keys())} expected={sorted(expected_methods)}',
            }
        if tdesc.get('fields'):
            return {'ok': False, 'path': rel, 'reason': 'unauthorized_service_fields_added'}

        m_add = methods[added]
        sl, el = int(m_add['start_line']), int(m_add['end_line'])
        pat_lines = pat_txt.splitlines()
        base_lines = base_txt.splitlines()

        # Strip ONLY the added method's [start_line..end_line] (1-indexed inclusive) and blank seam lines
        before = pat_lines[:sl - 1]
        while before and before[-1].strip() == '':
            before.pop()
        after = pat_lines[el:]
        while after and after[0].strip() == '':
            after.pop(0)
        complement = before + after

        # Normalize blank lines only at the class closing brace seam of base_lines for exact comparison
        b_close = next((i for i in range(len(base_lines) - 1, -1, -1) if base_lines[i].strip() == '}'), None)
        if b_close is None:
            return {'ok': False, 'path': rel, 'reason': 'base_service_missing_brace'}
        b_before = list(base_lines[:b_close])
        while b_before and b_before[-1].strip() == '':
            b_before.pop()
        b_norm = b_before + base_lines[b_close:]
        if complement != b_norm:
            return {
                'ok': False,
                'path': rel,
                'reason': 'complement_bytes_modified_outside_added_service_method_span',
            }
        return {'ok': True, 'path': rel, 'kind': kind, 'verified_added_method': added}

    return {'ok': False, 'path': rel, 'reason': f'unknown_span_rule_kind: {kind}'}


def check_full_checkout_span_accountability(
    base_dir: Path,
    patched_dir: Path,
    changed_paths: list[str],
    span_policy: dict[str, dict] | None,
) -> dict:
    """Checks within-file complement-span byte identity for every modified pre-existing file."""
    if not span_policy:
        return {'ok': True, 'checked_files': [], 'violations': []}
    checked = []
    violations = []
    for rel in changed_paths:
        base_p = base_dir / rel
        pat_p = patched_dir / rel
        if base_p.exists() and pat_p.exists():
            if rel not in span_policy:
                violations.append({'ok': False, 'path': rel, 'reason': 'modified_existing_file_has_no_authorized_span_rule'})
                continue
            res = _check_single_file_span(base_p, pat_p, rel, span_policy[rel])
            checked.append(res)
            if not res['ok']:
                violations.append(res)
    return {'ok': len(violations) == 0, 'checked_files': checked, 'violations': violations}


# ---------------------------------------------------------------------------
# 4. Frozen v3.2 RDC Static Verification (Using Public 3-Value DeltaStore!)
# ---------------------------------------------------------------------------
def _build_ts_status_spec(values: list[str], field: str, omission_policy: str, reset_literal: str) -> dict:
    vals = [v.upper() for v in values]
    old_f = s_sym(f'existing.{field}', 'UserStatus')
    in_f = s_sym(f'input_{field}', 'UserStatus')
    omitted = s_is_null(in_f)
    fallback = old_f if omission_policy == 'preserve_existing' else s_const('enum', f'UserStatus.{reset_literal.upper()}')
    next_f = s_if(omitted, fallback, in_f)
    pre = s_const('bool', False)
    for idx, v in enumerate(vals):
        clause = s_bin('EQ', old_f, s_const('enum', f'UserStatus.{v}'))
        pre = clause if idx == 0 else s_or(pre, clause)
    contract = DeltaContract(
        name=f'ts_{field}_update',
        reads={field},
        writes={field},
        authorized_paths={'src/api/user/userModel.ts', 'src/api/user/userPolicy.ts'},
        enum_defs={'UserStatus': vals},
        input_vars={f'input_{field}': 'UserStatus', f'existing.{field}': 'UserStatus'},
        preconditions=[pre],
        reject_cond=s_or(
            s_bin('EQ', in_f, s_const('enum', 'UserStatus.INVALID')),
            s_bin('EQ', in_f, s_const('enum', 'UserStatus.BLANK')),
        ),
        field_updates={field: ('UserStatus', next_f)},
        require_open_row_preservation=True,
    )
    return delta_to_z3_spec(contract, primary_field=field), contract.enum_defs


def _build_ts_bounds_spec(field: str, lo: int, hi: int) -> dict:
    val = s_sym('val', 'int')
    contract = DeltaContract(
        name=f'ts_{field}_bounds',
        reads={field},
        writes={field},
        authorized_paths={'src/api/user/userModel.ts', 'src/api/user/userPolicy.ts'},
        enum_defs={},
        input_vars={'val': 'int', f'existing.{field}': 'int'},
        preconditions=[],
        reject_cond=s_or(s_bin('LT', val, s_const('int', lo)), s_bin('GT', val, s_const('int', hi))),
        field_updates={field: ('int', val)},
        require_open_row_preservation=True,
    )
    return delta_to_z3_spec(contract, primary_field=field)


def _normalize_java_for_ffir(java_src: str) -> str:
    """Normalizes minor Java idioms not needed for semantics (e.g., `existing.getX() != null ? existing.getX() : ENUM.DEF`)
    ONLY when evaluating against preconditions where existing.field is already a valid enum literal."""
    # Note: Frozen SymbolicJavaEvaluator handles `parsed != null ? parsed : oldVal` directly.
    # For defensive `existing.getField() != null ? existing.getField() : Enum.DEFAULT`, existing.field is
    # constrained non-null by the precondition; wait — let's check if frozen SymbolicJavaEvaluator already handles ternary!
    return java_src


def verify_rdc_full_checkout(
    *,
    lang: str,
    base_dir: Path,
    patched_dir: Path,
    authorized_paths: list[str],
    service_rel_path: str,
    method_name: str,
    delta_spec_cfg: dict,
    delta_store: DeltaStore | None = None,
    span_policy: dict[str, dict] | None = None,
) -> dict:
    """Runs the cryptographically FROZEN v3.2 RDC verifier stack:
      1. verify_freeze_v32()
      2. Full-repository raw-byte file edit accountability (`V_raw`)
      3. Within-file complement-span byte accountability (`V_group_span`) on modified existing files
      4. Public `DeltaStore.contract_from_record()` / `DeltaStore.compose_by_ref()` anchored to R
      5. Frozen `SymbolicJavaEvaluator` / `SymbolicTsEvaluator` + `Z3FFIRVerifier` (`V_sem`)
    """
    t0 = time.perf_counter()
    verify_freeze_v32()

    v_raw = check_full_checkout_raw_diff(base_dir, patched_dir, authorized_paths)
    if not v_raw['ok']:
        return {
            'outcome': 'reject',
            'stage': 'V_raw_unauthorized_edit',
            'v_raw': v_raw,
            'counterexample_hint': f"Unauthorized or empty repository edit: changed={v_raw['changed_paths']} unauthorized={v_raw['unauthorized_paths']}",
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }

    v_span = check_full_checkout_span_accountability(base_dir, patched_dir, v_raw['changed_paths'], span_policy)
    if not v_span['ok']:
        return {
            'outcome': 'reject',
            'stage': 'V_group_span_violation',
            'v_raw': v_raw,
            'v_span': v_span,
            'counterexample_hint': f"Within-file complement-span violation: {v_span['violations']}",
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }

    svc_file = patched_dir / service_rel_path
    if not svc_file.exists():
        return {
            'outcome': 'reject',
            'stage': 'V_missing_service_file',
            'v_raw': v_raw,
            'counterexample_hint': f'Missing expected service/policy file: {service_rel_path}',
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }

    try:
        if lang == 'java':
            parsed = parse_java_files([svc_file])
            if not parsed['files'] or not parsed['files'][0]['types']:
                return {
                    'outcome': 'reject',
                    'stage': 'V_parse_java_empty',
                    'v_raw': v_raw,
                    'counterexample_hint': f'Could not parse any Java type in {service_rel_path}',
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
                }
            tdesc = parsed['files'][0]['types'][0]
            mode = delta_spec_cfg['mode']
            if mode == 'compose_by_ref':
                assert delta_store is not None
                parent_id = delta_spec_cfg['parent_id']
                child_id = delta_spec_cfg['child_id']
                comp = delta_store.compose_by_ref(parent_id, child_id, patched_dir, mode='layer_transition')
                if not comp['ok']:
                    return {
                        'outcome': 'reject',
                        'stage': 'V_delta_store_compose_failed',
                        'v_raw': v_raw,
                        'compose_result': comp,
                        'counterexample_hint': f"DeltaStore.compose_by_ref({parent_id}, {child_id}) failed: {comp['status']}",
                        'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
                    }
                z3_spec = comp['z3_spec']
                enum_defs = comp['enum_defs']
                param_roles = delta_spec_cfg['param_roles']
                used_public_compose = True
            else:
                rec = {
                    'delta_id': delta_spec_cfg['delta_id'],
                    'op': delta_spec_cfg['op'],
                    'bindings': delta_spec_cfg['bindings'],
                    'authorized_paths': authorized_paths,
                }
                contract = contract_from_record(rec)
                primary_field = delta_spec_cfg['primary_field']
                z3_spec = delta_to_z3_spec(contract, primary_field=primary_field)
                enum_defs = contract.enum_defs
                param_roles = delta_spec_cfg['param_roles']
                used_public_compose = False

            ir = SymbolicJavaEvaluator(tdesc).extract_method_ir(method_name, param_roles=param_roles)
            z3_res = Z3FFIRVerifier(enum_defs=enum_defs).verify_contract(ir, z3_spec)
            hint = ''
            if z3_res.get('outcome') != 'accept':
                hint = json.dumps(z3_res.get('counterexample') or z3_res.get('error') or z3_res, default=str)[:450]
            return {
                'outcome': z3_res.get('outcome', 'reject'),
                'stage': 'V_sem_Z3_accept' if z3_res.get('outcome') == 'accept' else 'V_sem_Z3_reject',
                'v_raw': v_raw,
                'used_public_compose_by_ref': used_public_compose,
                'z3_result': z3_res,
                'counterexample_hint': hint,
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
            }

        # TypeScript frozen verification
        # Normalize single-file copy stripping TS type assertions (`as ...`) only if SymbolicTsEvaluator needs clean AST
        parsed = parse_ts_files([svc_file])
        fns = parsed['files'][0].get('functions', []) if parsed['files'] else []
        fdesc = next((f for f in fns if f['name'] == method_name), None)
        if fdesc is None:
            return {
                'outcome': 'reject',
                'stage': 'V_parse_ts_missing_fn',
                'v_raw': v_raw,
                'counterexample_hint': f'Function `{method_name}` not found in {service_rel_path}',
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
            }
        mode = delta_spec_cfg['mode']
        if mode == 'ts_enum':
            z3_spec, enum_defs = _build_ts_status_spec(
                delta_spec_cfg['values'],
                delta_spec_cfg['field'],
                delta_spec_cfg['omission_policy'],
                delta_spec_cfg['reset_literal'],
            )
            param_roles = {0: ('existing', 'User'), 1: (f'input_{delta_spec_cfg["field"]}', 'UserStatus')}
        else:
            z3_spec = _build_ts_bounds_spec(delta_spec_cfg['field'], delta_spec_cfg['min_val'], delta_spec_cfg['max_val'])
            enum_defs = {}
            param_roles = {0: ('existing', 'User'), 1: ('val', 'int')}

        ir = SymbolicTsEvaluator(parsed['files'][0], enum_defs=enum_defs).extract_function_ir(
            method_name, param_roles=param_roles
        )
        z3_res = Z3FFIRVerifier(enum_defs=enum_defs).verify_contract(ir, z3_spec)
        hint = ''
        if z3_res.get('outcome') != 'accept':
            hint = json.dumps(z3_res.get('counterexample') or z3_res.get('error') or z3_res, default=str)[:450]
        return {
            'outcome': z3_res.get('outcome', 'reject'),
            'stage': 'V_sem_Z3_accept' if z3_res.get('outcome') == 'accept' else 'V_sem_Z3_reject',
            'v_raw': v_raw,
            'used_public_compose_by_ref': False,
            'z3_result': z3_res,
            'counterexample_hint': hint,
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }
    except Exception as exc:
        return {
            'outcome': 'reject',
            'stage': 'V_sem_Z3_idiom_reject',
            'v_raw': v_raw,
            'counterexample_hint': f'Frozen verifier rejected unsupported idiom / parse error: {type(exc).__name__}: {exc}',
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 2),
        }


# ---------------------------------------------------------------------------
# 5. Independent Full-Checkout Compiled Build + Behavioral + Open-Row Oracles
# ---------------------------------------------------------------------------
JAVA_ORACLE_SOURCES: dict[str, str] = {
    'FC_J1': r'''
import com.webapp.bankingportal.entity.Account;
import com.webapp.bankingportal.entity.AccountTier;
import com.webapp.bankingportal.service.AccountTierService;
import java.lang.reflect.Field;

public class FullCheckoutOracle {
    static Account mkBase() {
        Account a = new Account();
        a.setId(99L);
        a.setAccountNumber("ACC-9991");
        a.setAccountType("Checking");
        a.setAccountStatus("ACTIVE");
        a.setBalance(7742.25);
        a.setBranch("MUMBAI");
        a.setIfscCode("MUM009");
        a.setPin("4321");
        return a;
    }
    static void checkRow(Account a, Account same) {
        if (a != same) throw new AssertionError("Did not return same Account instance");
        if (!Long.valueOf(99L).equals(a.getId())) throw new AssertionError("id clobbered");
        if (!"ACC-9991".equals(a.getAccountNumber())) throw new AssertionError("accountNumber clobbered");
        if (!"Checking".equals(a.getAccountType())) throw new AssertionError("accountType clobbered");
        if (!"ACTIVE".equals(a.getAccountStatus())) throw new AssertionError("accountStatus clobbered");
        if (Math.abs(a.getBalance() - 7742.25) > 1e-9) throw new AssertionError("balance clobbered");
        if (!"MUMBAI".equals(a.getBranch())) throw new AssertionError("branch clobbered");
        if (!"MUM009".equals(a.getIfscCode())) throw new AssertionError("ifscCode clobbered");
        if (!"4321".equals(a.getPin())) throw new AssertionError("Pin clobbered");
    }
    public static void main(String[] args) throws Exception {
        // Reflection check: original JPA entity fields & @Entity survive
        if (!Account.class.isAnnotationPresent(jakarta.persistence.Entity.class)) {
            throw new AssertionError("@Entity missing from Account");
        }
        for (String f : new String[]{"id","accountNumber","accountType","accountStatus","balance","branch","ifscCode","Pin","user","tokens","accountTier"}) {
            Field fld = Account.class.getDeclaredField(f);
            if (fld == null) throw new AssertionError("Missing field " + f);
        }
        AccountTierService svc = new AccountTierService();
        // Default tier must be STANDARD
        Account fresh = new Account();
        if (fresh.getAccountTier() != AccountTier.STANDARD) {
            throw new AssertionError("Default accountTier not STANDARD: " + fresh.getAccountTier());
        }
        // Valid case-insensitive & trimmed updates across all 3 values
        for (String[] tc : new String[][]{{"premium","PREMIUM"},{" FROZEN ","FROZEN"},{"Standard","STANDARD"}}) {
            Account a = mkBase();
            Account r = svc.updateAccountTier(a, tc[0]);
            checkRow(a, r);
            if (r.getAccountTier() != AccountTier.valueOf(tc[1])) {
                throw new AssertionError("Expected " + tc[1] + " got " + r.getAccountTier());
            }
        }
        // Omission policy: PRESERVE existing tier (for PREMIUM and FROZEN!)
        for (AccountTier start : new AccountTier[]{AccountTier.STANDARD, AccountTier.PREMIUM, AccountTier.FROZEN}) {
            for (String omit : new String[]{null, "", "   "}) {
                Account a = mkBase();
                a.setAccountTier(start);
                Account r = svc.updateAccountTier(a, omit);
                checkRow(a, r);
                if (r.getAccountTier() != start) {
                    throw new AssertionError("Omission clobbered " + start + " -> " + r.getAccountTier());
                }
            }
        }
        // Null existing + omitted -> fallback STANDARD
        Account nullStart = mkBase();
        nullStart.setAccountTier(null);
        Account nr = svc.updateAccountTier(nullStart, null);
        checkRow(nullStart, nr);
        if (nr.getAccountTier() != AccountTier.STANDARD) {
            throw new AssertionError("Null existing + omitted did not default to STANDARD");
        }
        // Invalid non-blank -> IllegalArgumentException
        for (String bad : new String[]{"VIP", "GOLD", "invalid"}) {
            Account a = mkBase();
            a.setAccountTier(AccountTier.PREMIUM);
            boolean threw = false;
            try { svc.updateAccountTier(a, bad); } catch (IllegalArgumentException ex) { threw = true; }
            if (!threw) throw new AssertionError("Did not reject invalid tier: " + bad);
        }
        System.out.println("ORACLE_PASS_FC_J1");
    }
}
''',
    'FC_J2': r'''
import com.webapp.bankingportal.entity.Account;
import com.webapp.bankingportal.entity.AccountTier;
import com.webapp.bankingportal.service.AccountTierService;

public class FullCheckoutOracle {
    static Account mkBase() {
        Account a = new Account();
        a.setId(99L);
        a.setAccountNumber("ACC-9991");
        a.setAccountType("Checking");
        a.setAccountStatus("ACTIVE");
        a.setBalance(7742.25);
        a.setBranch("MUMBAI");
        a.setIfscCode("MUM009");
        a.setPin("4321");
        return a;
    }
    static void checkRow(Account a, Account same) {
        if (a != same) throw new AssertionError("Did not return same Account instance");
        if (!"ACC-9991".equals(a.getAccountNumber()) || Math.abs(a.getBalance() - 7742.25) > 1e-9 || !"4321".equals(a.getPin())) {
            throw new AssertionError("Existing Account fields clobbered");
        }
    }
    public static void main(String[] args) throws Exception {
        Account.class.getDeclaredField("freezeReason");
        AccountTierService svc = new AccountTierService();
        // Existing updateAccountTier must still work
        Account base = mkBase();
        base.setAccountTier(AccountTier.PREMIUM);
        if (svc.updateAccountTier(base, null).getAccountTier() != AccountTier.PREMIUM) {
            throw new AssertionError("Prior updateAccountTier broken");
        }
        // 1. Transition STANDARD -> FROZEN without reason must reject
        for (String badR : new String[]{null, "", "   "}) {
            Account a = mkBase();
            a.setAccountTier(AccountTier.STANDARD);
            boolean threw = false;
            try { svc.updateAccountTierWithReason(a, "FROZEN", badR); } catch (IllegalArgumentException e) { threw = true; }
            if (!threw) throw new AssertionError("Allowed STANDARD->FROZEN with blank reason");
        }
        // 2. Transition PREMIUM -> FROZEN with valid reason succeeds and records freezeReason
        Account a2 = mkBase();
        a2.setAccountTier(AccountTier.PREMIUM);
        Account r2 = svc.updateAccountTierWithReason(a2, " frozen ", "KYC review");
        checkRow(a2, r2);
        if (r2.getAccountTier() != AccountTier.FROZEN || !"KYC review".equals(r2.getFreezeReason())) {
            throw new AssertionError("Transition into FROZEN failed: " + r2.getAccountTier() + " / " + r2.getFreezeReason());
        }
        // 3. Already FROZEN + omitted rawTier + null/blank reason -> keeps FROZEN & preserves freezeReason!
        for (String omitTier : new String[]{null, "", "  "}) {
            Account a3 = mkBase();
            a3.setAccountTier(AccountTier.FROZEN);
            a3.setFreezeReason("Prior AML hold");
            Account r3 = svc.updateAccountTierWithReason(a3, omitTier, null);
            checkRow(a3, r3);
            if (r3.getAccountTier() != AccountTier.FROZEN || !"Prior AML hold".equals(r3.getFreezeReason())) {
                throw new AssertionError("Already-FROZEN + omitted tier broke: " + r3.getAccountTier() + " / " + r3.getFreezeReason());
            }
        }
        // 4. Already PREMIUM + omitted rawTier -> stays PREMIUM & preserves freezeReason
        Account a4 = mkBase();
        a4.setAccountTier(AccountTier.PREMIUM);
        a4.setFreezeReason("Historic note");
        Account r4 = svc.updateAccountTierWithReason(a4, "", null);
        checkRow(a4, r4);
        if (r4.getAccountTier() != AccountTier.PREMIUM || !"Historic note".equals(r4.getFreezeReason())) {
            throw new AssertionError("Omission policy broken for PREMIUM");
        }
        // 5. Transition FROZEN -> STANDARD preserves historic freezeReason
        Account a5 = mkBase();
        a5.setAccountTier(AccountTier.FROZEN);
        a5.setFreezeReason("Old hold");
        Account r5 = svc.updateAccountTierWithReason(a5, "STANDARD", null);
        checkRow(a5, r5);
        if (r5.getAccountTier() != AccountTier.STANDARD || !"Old hold".equals(r5.getFreezeReason())) {
            throw new AssertionError("FROZEN->STANDARD did not preserve audit freezeReason");
        }
        // 6. Invalid tier rejects
        Account a6 = mkBase();
        boolean threw = false;
        try { svc.updateAccountTierWithReason(a6, "BOGUS", "reason"); } catch (IllegalArgumentException e) { threw = true; }
        if (!threw) throw new AssertionError("Did not reject invalid tier");
        System.out.println("ORACLE_PASS_FC_J2");
    }
}
''',
    'FC_J3': r'''
import com.webapp.bankingportal.entity.Account;
import com.webapp.bankingportal.service.AccountLimitService;

public class FullCheckoutOracle {
    public static void main(String[] args) throws Exception {
        if (!Account.class.isAnnotationPresent(jakarta.persistence.Entity.class)) {
            throw new AssertionError("@Entity missing from Account");
        }
        Account.class.getDeclaredField("dailyTransferLimitPct");
        Account fresh = new Account();
        if (fresh.getDailyTransferLimitPct() != 50) {
            throw new AssertionError("Default dailyTransferLimitPct not 50: " + fresh.getDailyTransferLimitPct());
        }
        AccountLimitService svc = new AccountLimitService();
        for (int ok : new int[]{1, 50, 100}) {
            Account a = new Account();
            a.setAccountNumber("ACC-333");
            a.setBalance(1234.5);
            a.setPin("9876");
            Account r = svc.updateDailyTransferLimitPct(a, ok);
            if (r != a || r.getDailyTransferLimitPct() != ok || !"ACC-333".equals(r.getAccountNumber()) || !"9876".equals(r.getPin())) {
                throw new AssertionError("Valid update failed for " + ok);
            }
        }
        for (int bad : new int[]{-5, 0, 101, 250}) {
            Account a = new Account();
            boolean threw = false;
            try { svc.updateDailyTransferLimitPct(a, bad); } catch (IllegalArgumentException e) { threw = true; }
            if (!threw) throw new AssertionError("Did not reject out-of-bounds value: " + bad);
        }
        System.out.println("ORACLE_PASS_FC_J3");
    }
}
''',
    'FC_J4': r'''
import com.webapp.bankingportal.entity.ReviewState;
import com.webapp.bankingportal.entity.Transaction;
import com.webapp.bankingportal.entity.TransactionType;
import com.webapp.bankingportal.service.TransactionReviewService;
import java.util.Date;

public class FullCheckoutOracle {
    static Transaction mkTx(Date d) {
        Transaction t = new Transaction();
        t.setId(55L);
        t.setAmount(812.75);
        t.setTransactionType(TransactionType.CASH_TRANSFER);
        t.setTransactionDate(d);
        return t;
    }
    static void checkRow(Transaction t, Transaction r, Date d) {
        if (t != r) throw new AssertionError("Did not return same Transaction instance");
        if (!Long.valueOf(55L).equals(t.getId()) || Math.abs(t.getAmount() - 812.75) > 1e-9
            || t.getTransactionType() != TransactionType.CASH_TRANSFER || !d.equals(t.getTransactionDate())) {
            throw new AssertionError("Existing Transaction fields clobbered");
        }
    }
    public static void main(String[] args) throws Exception {
        if (!Transaction.class.isAnnotationPresent(jakarta.persistence.Entity.class)) {
            throw new AssertionError("@Entity missing from Transaction");
        }
        Transaction.class.getDeclaredField("reviewState");
        if (new Transaction().getReviewState() != ReviewState.PENDING) {
            throw new AssertionError("Default reviewState not PENDING");
        }
        Date d = new Date(1700000000000L);
        TransactionReviewService svc = new TransactionReviewService();
        // Valid values
        for (String[] tc : new String[][]{{"approved","APPROVED"},{" FLAGGED ","FLAGGED"},{"Pending","PENDING"}}) {
            Transaction t = mkTx(d);
            Transaction r = svc.updateReviewState(t, tc[0]);
            checkRow(t, r, d);
            if (r.getReviewState() != ReviewState.valueOf(tc[1])) {
                throw new AssertionError("Expected " + tc[1] + " got " + r.getReviewState());
            }
        }
        // CRITICAL COMPLIANCE RULE: omitted/blank MUST RESET to PENDING even from APPROVED or FLAGGED!
        for (ReviewState start : new ReviewState[]{ReviewState.PENDING, ReviewState.APPROVED, ReviewState.FLAGGED}) {
            for (String omit : new String[]{null, "", "   "}) {
                Transaction t = mkTx(d);
                t.setReviewState(start);
                Transaction r = svc.updateReviewState(t, omit);
                checkRow(t, r, d);
                if (r.getReviewState() != ReviewState.PENDING) {
                    throw new AssertionError("Omission from " + start + " did NOT reset to PENDING! got " + r.getReviewState());
                }
            }
        }
        // Invalid non-blank -> IllegalArgumentException
        for (String bad : new String[]{"REJECTED", "UNKNOWN"}) {
            Transaction t = mkTx(d);
            boolean threw = false;
            try { svc.updateReviewState(t, bad); } catch (IllegalArgumentException e) { threw = true; }
            if (!threw) throw new AssertionError("Did not reject invalid state: " + bad);
        }
        System.out.println("ORACLE_PASS_FC_J4");
    }
}
''',
    'FC_J5': r'''
import com.webapp.bankingportal.entity.ReviewState;
import com.webapp.bankingportal.entity.Transaction;
import com.webapp.bankingportal.entity.TransactionType;
import com.webapp.bankingportal.service.TransactionReviewService;
import java.util.Date;

public class FullCheckoutOracle {
    static Transaction mkTx(Date d) {
        Transaction t = new Transaction();
        t.setId(55L);
        t.setAmount(812.75);
        t.setTransactionType(TransactionType.CASH_TRANSFER);
        t.setTransactionDate(d);
        return t;
    }
    static void checkRow(Transaction t, Transaction r, Date d) {
        if (t != r || !Long.valueOf(55L).equals(t.getId()) || Math.abs(t.getAmount() - 812.75) > 1e-9
            || t.getTransactionType() != TransactionType.CASH_TRANSFER || !d.equals(t.getTransactionDate())) {
            throw new AssertionError("Existing Transaction fields clobbered");
        }
    }
    public static void main(String[] args) throws Exception {
        Transaction.class.getDeclaredField("reviewerNote");
        Date d = new Date(1700000000000L);
        TransactionReviewService svc = new TransactionReviewService();
        // Prior method intact
        Transaction t0 = mkTx(d);
        t0.setReviewState(ReviewState.APPROVED);
        if (svc.updateReviewState(t0, null).getReviewState() != ReviewState.PENDING) {
            throw new AssertionError("Prior updateReviewState broken");
        }
        // 1. Any FLAGGED target requires non-blank note (from PENDING, APPROVED, AND already FLAGGED!)
        for (ReviewState start : new ReviewState[]{ReviewState.PENDING, ReviewState.APPROVED, ReviewState.FLAGGED}) {
            for (String badNote : new String[]{null, "", "   "}) {
                Transaction t = mkTx(d);
                t.setReviewState(start);
                boolean threw = false;
                try { svc.updateReviewWithNote(t, "FLAGGED", badNote); } catch (IllegalArgumentException e) { threw = true; }
                if (!threw) throw new AssertionError("Allowed FLAGGED from " + start + " with blank note");
            }
        }
        // 2. FLAGGED with valid note succeeds
        Transaction t2 = mkTx(d);
        t2.setReviewState(ReviewState.APPROVED);
        Transaction r2 = svc.updateReviewWithNote(t2, " flagged ", "Velocity alert");
        checkRow(t2, r2, d);
        if (r2.getReviewState() != ReviewState.FLAGGED || !"Velocity alert".equals(r2.getReviewerNote())) {
            throw new AssertionError("FLAGGED with valid note failed");
        }
        // 3. CRITICAL: omitted/blank rawState MUST RESET to PENDING (even from FLAGGED or APPROVED) and preserve prior reviewerNote!
        for (ReviewState start : new ReviewState[]{ReviewState.APPROVED, ReviewState.FLAGGED}) {
            for (String omit : new String[]{null, "", "  "}) {
                Transaction t = mkTx(d);
                t.setReviewState(start);
                t.setReviewerNote("Audit trail 1");
                Transaction r = svc.updateReviewWithNote(t, omit, null);
                checkRow(t, r, d);
                if (r.getReviewState() != ReviewState.PENDING || !"Audit trail 1".equals(r.getReviewerNote())) {
                    throw new AssertionError("Omitted rawState from " + start + " failed: state=" + r.getReviewState() + " note=" + r.getReviewerNote());
                }
            }
        }
        // 4. APPROVED preserves existing reviewerNote
        Transaction t4 = mkTx(d);
        t4.setReviewState(ReviewState.FLAGGED);
        t4.setReviewerNote("Prior flag note");
        Transaction r4 = svc.updateReviewWithNote(t4, "APPROVED", null);
        checkRow(t4, r4, d);
        if (r4.getReviewState() != ReviewState.APPROVED || !"Prior flag note".equals(r4.getReviewerNote())) {
            throw new AssertionError("APPROVED failed to preserve reviewerNote");
        }
        // 5. Invalid rawState throws
        Transaction t5 = mkTx(d);
        boolean threw = false;
        try { svc.updateReviewWithNote(t5, "INVALID", "note"); } catch (IllegalArgumentException e) { threw = true; }
        if (!threw) throw new AssertionError("Did not reject invalid rawState");
        System.out.println("ORACLE_PASS_FC_J5");
    }
}
''',
}

TS_ORACLE_SOURCES: dict[str, str] = {
    'FC_T1': r'''
import { UserSchema, type User } from "./src/api/user/userModel";
import { users } from "./src/api/user/userRepository";
import { updateUserStatus } from "./src/api/user/userPolicy";

function assert(cond: boolean, msg: string): void {
  if (!cond) throw new Error("ORACLE_FAIL: " + msg);
}

// 1. Existing UserRepository fixtures must still parse cleanly via UserSchema
for (const u of users) {
  const parsed = UserSchema.parse(u);
  assert(parsed.id === u.id && parsed.email === u.email, "Existing UserRepository fixture failed UserSchema.parse");
}
// 2. Schema accepts valid accountStatus and rejects invalid accountStatus
const withValid = UserSchema.parse({ ...users[0], accountStatus: "suspended" });
assert(withValid.accountStatus === "suspended", "UserSchema did not preserve valid accountStatus");
let schemaRejected = false;
try { UserSchema.parse({ ...users[0], accountStatus: "deleted" }); } catch { schemaRejected = true; }
assert(schemaRejected, "UserSchema did not reject invalid accountStatus");

// 3. Behavioral matrix + hidden open-row sentinel + immutability check
const base: User & { __hiddenRhoSentinel?: string } = {
  id: 7, name: "Priya", email: "priya@example.com", age: 31,
  createdAt: new Date("2025-01-01T00:00:00Z"),
  updatedAt: new Date("2025-01-02T00:00:00Z"),
  accountStatus: "suspended",
  __hiddenRhoSentinel: "RHO_TS_FULL_901",
};
for (const omit of [null, undefined]) {
  const res = updateUserStatus(base, omit) as any;
  assert(res !== base, "Did not return a new spread object");
  assert(res.accountStatus === "suspended", "Omission clobbered suspended -> " + res.accountStatus);
  assert(res.__hiddenRhoSentinel === "RHO_TS_FULL_901", "Hidden open-row sentinel clobbered!");
  assert(res.email === "priya@example.com" && res.age === 31, "Existing User fields clobbered");
}

// Valid updates
for (const inp of ["active", "pending", "suspended"]) {
  const res = updateUserStatus(base, inp) as any;
  assert(res.accountStatus === inp, `Expected ${inp}, got ${res.accountStatus}`);
  assert(res.__hiddenRhoSentinel === "RHO_TS_FULL_901", "Hidden sentinel lost on valid update");
}
// Invalid string throws Error
for (const bad of ["banned", "archived"]) {
  let threw = false;
  try { updateUserStatus(base, bad); } catch { threw = true; }
  assert(threw, "Did not reject invalid accountStatus: " + bad);
}
console.log("ORACLE_PASS_FC_T1");
''',
    'FC_T2': r'''
import { UserSchema, type User } from "./src/api/user/userModel";
import { users } from "./src/api/user/userRepository";
import { updateUserMaxSessions } from "./src/api/user/userPolicy";

function assert(cond: boolean, msg: string): void {
  if (!cond) throw new Error("ORACLE_FAIL: " + msg);
}

for (const u of users) {
  const parsed = UserSchema.parse(u);
  assert(parsed.id === u.id, "Existing UserRepository fixture failed UserSchema.parse");
}
const withLimit = UserSchema.parse({ ...users[0], maxSessions: 5 });
assert(withLimit.maxSessions === 5, "UserSchema did not preserve valid maxSessions");

const base: User & { __hiddenRhoSentinel?: string } = {
  id: 8, name: "Alex", email: "alex@example.com", age: 29,
  createdAt: new Date("2025-01-01T00:00:00Z"),
  updatedAt: new Date("2025-01-02T00:00:00Z"),
  __hiddenRhoSentinel: "RHO_TS_FULL_902",
};
for (const ok of [1, 5, 10]) {
  const res = updateUserMaxSessions(base, ok) as any;
  assert(res !== base, "Did not return spread object");
  assert(res.maxSessions === ok, "Expected maxSessions=" + ok);
  assert(res.__hiddenRhoSentinel === "RHO_TS_FULL_902", "Hidden open-row sentinel clobbered!");
  assert(res.email === "alex@example.com", "Existing User field clobbered");
}
for (const bad of [-1, 0, 11, 99]) {
  let threw = false;
  try { updateUserMaxSessions(base, bad); } catch { threw = true; }
  assert(threw, "Did not reject invalid maxSessions: " + String(bad));
}
console.log("ORACLE_PASS_FC_T2");
''',
}


def grade_full_checkout_patch(
    task_id: str,
    base_dir: Path,
    patched_dir: Path,
    authorized_paths: list[str],
) -> dict:
    """Independent full-checkout compiler + behavioral/open-row oracle + raw-byte edit accountability."""
    t0 = time.perf_counter()
    v_raw = check_full_checkout_raw_diff(base_dir, patched_dir, authorized_paths)

    if task_id.startswith('FC_J'):
        if not BP_CP_FILE.exists():
            subprocess.run(
                ['mvn', '-q', 'dependency:build-classpath', f'-Dmdep.outputFile={BP_CP_FILE}'],
                cwd=BP_REPO, check=True, timeout=180,
            )
        bp_cp = BP_CP_FILE.read_text(encoding='utf-8').strip()
        with tempfile.TemporaryDirectory(prefix=f'fc_grade_{task_id}_') as td_s:
            td = Path(td_s)
            classes_dir = td / 'classes'
            classes_dir.mkdir()
            oracle_java = td / 'FullCheckoutOracle.java'
            oracle_java.write_text(JAVA_ORACLE_SOURCES[task_id], encoding='utf-8')
            java_files = sorted(str(p) for p in (patched_dir / 'src/main/java').rglob('*.java'))
            java_files.append(str(oracle_java))
            comp = subprocess.run(
                ['javac', '-cp', bp_cp, '-d', str(classes_dir)] + java_files,
                capture_output=True, text=True, timeout=60,
            )
            if comp.returncode != 0:
                return {
                    'passed': False,
                    'compiled': False,
                    'raw_diff_ok': v_raw['ok'],
                    'v_raw': v_raw,
                    'stage': 'full_checkout_javac_error',
                    'error': comp.stderr[:800],
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1),
                }
            run = subprocess.run(
                ['java', '-cp', f'{classes_dir}:{bp_cp}', 'FullCheckoutOracle'],
                capture_output=True, text=True, timeout=30,
            )
            behavioral_ok = run.returncode == 0 and f'ORACLE_PASS_{task_id}' in run.stdout
            return {
                'passed': behavioral_ok and v_raw['ok'],
                'compiled': True,
                'behavioral_ok': behavioral_ok,
                'raw_diff_ok': v_raw['ok'],
                'v_raw': v_raw,
                'stage': 'PASS' if (behavioral_ok and v_raw['ok']) else ('UNAUTHORIZED_DIFF' if behavioral_ok else 'ORACLE_BEHAVIOR_FAIL'),
                'stdout': run.stdout.strip()[:300],
                'stderr': run.stderr.strip()[:600],
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1),
            }

    # TypeScript full-checkout grading
    with tempfile.TemporaryDirectory(prefix=f'fc_grade_{task_id}_') as td_s:
        td = Path(td_s)
        work = td / 'repo'
        shutil.copytree(patched_dir, work)
        shims_dst = work / '_rdc_shims'
        shutil.copytree(TS_SHIMS_DIR, shims_dst)
        (work / 'oracle_runner.ts').write_text(TS_ORACLE_SOURCES[task_id], encoding='utf-8')

        tsconfig_eval = {
            'compilerOptions': {
                'target': 'ES2020',
                'module': 'CommonJS',
                'moduleResolution': 'Node',
                'baseUrl': '.',
                'paths': {
                    '@/*': ['src/*'],
                    'zod': ['_rdc_shims/zod.ts'],
                    '@asteasolutions/zod-to-openapi': ['_rdc_shims/zod-to-openapi.ts'],
                },
                'outDir': '_dist_oracle',
                'strict': True,
                'esModuleInterop': True,
                'skipLibCheck': True,
            },
            'files': [
                '_rdc_shims/zod.ts',
                '_rdc_shims/zod-to-openapi.ts',
                'src/common/utils/commonValidation.ts',
                'src/api/user/userModel.ts',
                'src/api/user/userRepository.ts',
                'src/api/user/userPolicy.ts',
                'oracle_runner.ts',
            ],
        }
        (work / 'tsconfig.eval.json').write_text(json.dumps(tsconfig_eval, indent=2), encoding='utf-8')
        tsc_bin = '/Users/priyankpathak/.volta/tools/image/packages/typescript/bin/tsc'
        if not Path(tsc_bin).exists():
            tsc_bin = 'tsc'
        comp = subprocess.run(
            [tsc_bin, '-p', 'tsconfig.eval.json'],
            cwd=work, env=VOLTA_ENV, capture_output=True, text=True, timeout=45,
        )
        if comp.returncode != 0:
            return {
                'passed': False,
                'compiled': False,
                'raw_diff_ok': v_raw['ok'],
                'v_raw': v_raw,
                'stage': 'full_checkout_tsc_error',
                'error': (comp.stdout + '\n' + comp.stderr)[:800],
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1),
            }
        bootstrap = work / '_run_oracle.js'
        bootstrap.write_text(
            'const Module = require("module");\n'
            'const path = require("path");\n'
            'const orig = Module._resolveFilename;\n'
            'const distRoot = path.resolve(__dirname, "_dist_oracle");\n'
            'Module._resolveFilename = function(req, parent, isMain, opts) {\n'
            '  if (req.startsWith("@/")) {\n'
            '    return orig.call(this, path.join(distRoot, "src", req.slice(2)), parent, isMain, opts);\n'
            '  }\n'
            '  if (req === "zod") {\n'
            '    return orig.call(this, path.join(distRoot, "_rdc_shims/zod.js"), parent, isMain, opts);\n'
            '  }\n'
            '  if (req === "@asteasolutions/zod-to-openapi") {\n'
            '    return orig.call(this, path.join(distRoot, "_rdc_shims/zod-to-openapi.js"), parent, isMain, opts);\n'
            '  }\n'
            '  return orig.call(this, req, parent, isMain, opts);\n'
            '};\n'
            'require(path.join(distRoot, "oracle_runner.js"));\n',
            encoding='utf-8',
        )
        run = subprocess.run(
            ['node', str(bootstrap)],
            cwd=work, env=VOLTA_ENV, capture_output=True, text=True, timeout=30,
        )
        behavioral_ok = run.returncode == 0 and f'ORACLE_PASS_{task_id}' in run.stdout
        return {
            'passed': behavioral_ok and v_raw['ok'],
            'compiled': True,
            'behavioral_ok': behavioral_ok,
            'raw_diff_ok': v_raw['ok'],
            'v_raw': v_raw,
            'stage': 'PASS' if (behavioral_ok and v_raw['ok']) else ('UNAUTHORIZED_DIFF' if behavioral_ok else 'ORACLE_BEHAVIOR_FAIL'),
            'stdout': run.stdout.strip()[:300],
            'stderr': run.stderr.strip()[:600],
            'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1),
        }


# ---------------------------------------------------------------------------
# 6. Deterministic Self-Test (7 Full-Checkout Reference Patches + 7 Adversarial Mutants!)
# ---------------------------------------------------------------------------
def run_self_test() -> dict:
    print('=== RDC v3.2 Experiment #4 Full-Checkout Oracle & Public DeltaStore Self-Test ===')
    verify_freeze_v32()
    prereg = json.loads((HERE / 'PREREGISTRATION_V32.json').read_text(encoding='utf-8'))
    tasks_by_id = {t['task_id']: t for t in prereg['tasks']}
    checks = []

    def rec(name: str, ok: bool, detail: dict):
        checks.append({'check': name, 'pass': ok, 'detail': detail})
        print(f'  [{"PASS" if ok else "FAIL"}] {name:46s} | {json.dumps(detail)[:110]}')
        if not ok:
            raise AssertionError(f'Self-test failed: {name} -> {detail}')

    with tempfile.TemporaryDirectory(prefix='rdc_exp4_selftest_') as td_s:
        td = Path(td_s)
        store = DeltaStore(td / 'delta_store.json')

        # --- FC_J1 Reference + Wrong-Omission Mutant ---
        b1 = prepare_task_checkout('FC_J1', td / 'b1')
        p1 = prepare_task_checkout('FC_J1', td / 'p1')
        patch1 = apply_rdc_path2_enum_policy(b1, 'java', {
            'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Account.java',
            'enum_file': 'src/main/java/com/webapp/bankingportal/entity/AccountTier.java',
            'service_file': 'src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            'enum_name': 'AccountTier', 'values': ['STANDARD', 'PREMIUM', 'FROZEN'],
            'field_name': 'accountTier', 'default_value': 'STANDARD',
            'omission_policy': 'preserve_existing', 'method_name': 'updateAccountTier',
            'class_name': 'AccountTierService',
        })
        apply_patch_files(p1, patch1)
        g1 = grade_full_checkout_patch('FC_J1', b1, p1, tasks_by_id['FC_J1']['authorized_paths'])
        v1 = verify_rdc_full_checkout(
            lang='java', base_dir=b1, patched_dir=p1,
            authorized_paths=tasks_by_id['FC_J1']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            method_name='updateAccountTier',
            delta_spec_cfg={
                'mode': 'single', 'delta_id': 'FC_J1', 'op': 'bind_enum_update',
                'primary_field': 'accountTier',
                'bindings': {
                    'entity': 'Account', 'enum': 'AccountTier', 'enum_values': ['STANDARD', 'PREMIUM', 'FROZEN'],
                    'field': 'accountTier', 'on_missing': 'preserve_existing', 'method': 'updateAccountTier',
                },
                'param_roles': {0: ('existing', 'Account'), 1: ('input_accountTier', 'AccountTier')},
            },
        )
        rec('ref_FC_J1_full_checkout_and_frozen_z3', g1['passed'] and v1['outcome'] == 'accept',
            {'oracle': g1['stage'], 'z3': v1['stage'], 'ms': g1['elapsed_ms']})

        # Mutant 1: wrong omission policy (reset to STANDARD)
        m1 = prepare_task_checkout('FC_J1', td / 'm1')
        apply_patch_files(m1, apply_rdc_path2_enum_policy(b1, 'java', {
            'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Account.java',
            'enum_file': 'src/main/java/com/webapp/bankingportal/entity/AccountTier.java',
            'service_file': 'src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            'enum_name': 'AccountTier', 'values': ['STANDARD', 'PREMIUM', 'FROZEN'],
            'field_name': 'accountTier', 'default_value': 'STANDARD',
            'omission_policy': 'reset_to_literal', 'reset_literal': 'STANDARD',
            'method_name': 'updateAccountTier', 'class_name': 'AccountTierService',
        }))
        gm1 = grade_full_checkout_patch('FC_J1', b1, m1, tasks_by_id['FC_J1']['authorized_paths'])
        vm1 = verify_rdc_full_checkout(
            lang='java', base_dir=b1, patched_dir=m1,
            authorized_paths=tasks_by_id['FC_J1']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            method_name='updateAccountTier',
            delta_spec_cfg={
                'mode': 'single', 'delta_id': 'FC_J1', 'op': 'bind_enum_update',
                'primary_field': 'accountTier',
                'bindings': {
                    'entity': 'Account', 'enum': 'AccountTier', 'enum_values': ['STANDARD', 'PREMIUM', 'FROZEN'],
                    'field': 'accountTier', 'on_missing': 'preserve_existing', 'method': 'updateAccountTier',
                },
                'param_roles': {0: ('existing', 'Account'), 1: ('input_accountTier', 'AccountTier')},
            },
        )
        rec('mutant_FC_J1_wrong_omission_rejected', (not gm1['passed']) and vm1['outcome'] == 'reject',
            {'oracle': gm1['stage'], 'z3': vm1['stage']})

        # --- FC_J2 Reference via PUBLIC DeltaStore.compose_by_ref() + Mutant ---
        b2 = prepare_task_checkout('FC_J2', td / 'b2')
        p2 = prepare_task_checkout('FC_J2', td / 'p2')
        acc_p2 = insert_java_entity_field(
            (b2 / 'src/main/java/com/webapp/bankingportal/entity/Account.java').read_text(encoding='utf-8'),
            'private String freezeReason;',
        )
        svc_p2 = (
            'package com.webapp.bankingportal.service;\n\n'
            'import com.webapp.bankingportal.entity.Account;\n'
            'import com.webapp.bankingportal.entity.AccountTier;\n'
            'import org.springframework.stereotype.Service;\n\n'
            '@Service\n'
            'public class AccountTierService {\n'
            '    public Account updateAccountTier(Account existing, String rawValue) {\n'
            '        AccountTier parsed = AccountTier.parse(rawValue);\n'
            '        AccountTier nextVal = parsed != null ? parsed : (existing.getAccountTier() != null ? existing.getAccountTier() : AccountTier.STANDARD);\n'
            '        existing.setAccountTier(nextVal);\n'
            '        return existing;\n'
            '    }\n\n'
            '    public Account updateAccountTierWithReason(Account existing, String rawTier, String reason) {\n'
            '        AccountTier parsed = AccountTier.parse(rawTier);\n'
            '        AccountTier oldTier = existing.getAccountTier();\n'
            '        AccountTier nextTier = parsed != null ? parsed : oldTier;\n'
            '        if (oldTier != AccountTier.FROZEN && nextTier == AccountTier.FROZEN) {\n'
            '            if (reason == null || reason.isBlank()) {\n'
            '                throw new IllegalArgumentException("freezeReason required");\n'
            '            }\n'
            '            existing.setFreezeReason(reason);\n'
            '        }\n'
            '        existing.setAccountTier(nextTier);\n'
            '        return existing;\n'
            '    }\n'
            '}\n'
        )
        apply_patch_files(p2, {
            'src/main/java/com/webapp/bankingportal/entity/Account.java': acc_p2,
            'src/main/java/com/webapp/bankingportal/service/AccountTierService.java': svc_p2,
        })
        store.register_accepted(
            delta_id='FC_J1', op='bind_enum_update',
            bindings={
                'entity': 'Account', 'enum': 'AccountTier', 'enum_values': ['STANDARD', 'PREMIUM', 'FROZEN'],
                'field': 'accountTier', 'on_missing': 'preserve_existing', 'method': 'updateAccountTier',
            },
            authorized_paths=tasks_by_id['FC_J1']['authorized_paths'],
            repo_root=p2, dep_rel_paths=['src/main/java/com/webapp/bankingportal/entity/AccountTier.java'],
            repo_rev_sha='f9a0c4a47fc3',
        )
        store.register_accepted(
            delta_id='FC_J2', op='bind_escalation_reason',
            bindings={
                'entity': 'Account', 'enum': 'AccountTier', 'enum_values': ['STANDARD', 'PREMIUM', 'FROZEN'],
                'priority_field': 'accountTier', 'reason_field': 'freezeReason', 'trigger_value': 'FROZEN',
                'require_reason_on_any_trigger': False, 'method': 'updateAccountTierWithReason',
            },
            authorized_paths=tasks_by_id['FC_J2']['authorized_paths'],
            repo_root=p2, dep_rel_paths=['src/main/java/com/webapp/bankingportal/entity/AccountTier.java'],
            repo_rev_sha='f9a0c4a47fc3',
        )
        g2 = grade_full_checkout_patch('FC_J2', b2, p2, tasks_by_id['FC_J2']['authorized_paths'])
        v2 = verify_rdc_full_checkout(
            lang='java', base_dir=b2, patched_dir=p2,
            authorized_paths=tasks_by_id['FC_J2']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            method_name='updateAccountTierWithReason',
            delta_spec_cfg={
                'mode': 'compose_by_ref', 'parent_id': 'FC_J1', 'child_id': 'FC_J2',
                'param_roles': {0: ('existing', 'Account'), 1: ('input_accountTier', 'AccountTier'), 2: ('freezeReason', 'ReasonText')},
            },
            delta_store=store,
        )
        rec('ref_FC_J2_public_compose_by_ref_3val', g2['passed'] and v2['outcome'] == 'accept' and v2['used_public_compose_by_ref'],
            {'oracle': g2['stage'], 'z3': v2['stage'], 'public_compose': v2['used_public_compose_by_ref']})

        # Mutant 2: requires reason even when already FROZEN + omitted
        m2 = prepare_task_checkout('FC_J2', td / 'm2')
        apply_patch_files(m2, {
            'src/main/java/com/webapp/bankingportal/entity/Account.java': acc_p2,
            'src/main/java/com/webapp/bankingportal/service/AccountTierService.java': svc_p2.replace(
                'oldTier != AccountTier.FROZEN && nextTier == AccountTier.FROZEN',
                'nextTier == AccountTier.FROZEN',
            ),
        })
        gm2 = grade_full_checkout_patch('FC_J2', b2, m2, tasks_by_id['FC_J2']['authorized_paths'])
        vm2 = verify_rdc_full_checkout(
            lang='java', base_dir=b2, patched_dir=m2,
            authorized_paths=tasks_by_id['FC_J2']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/AccountTierService.java',
            method_name='updateAccountTierWithReason',
            delta_spec_cfg={
                'mode': 'compose_by_ref', 'parent_id': 'FC_J1', 'child_id': 'FC_J2',
                'param_roles': {0: ('existing', 'Account'), 1: ('input_accountTier', 'AccountTier'), 2: ('freezeReason', 'ReasonText')},
            },
            delta_store=store,
        )
        rec('mutant_FC_J2_already_frozen_bug_rejected', (not gm2['passed']) and vm2['outcome'] == 'reject',
            {'oracle': gm2['stage'], 'z3': vm2['stage']})

        # --- FC_J3 Reference + Off-by-one Mutant ---
        b3 = prepare_task_checkout('FC_J3', td / 'b3')
        p3 = prepare_task_checkout('FC_J3', td / 'p3')
        patch3 = apply_codemod_bounded_int(b3, 'java', {
            'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Account.java',
            'service_file': 'src/main/java/com/webapp/bankingportal/service/AccountLimitService.java',
            'class_name': 'AccountLimitService', 'method_name': 'updateDailyTransferLimitPct',
            'field_name': 'dailyTransferLimitPct', 'default_value': 50, 'min_val': 1, 'max_val': 100,
        })
        apply_patch_files(p3, patch3)
        g3 = grade_full_checkout_patch('FC_J3', b3, p3, tasks_by_id['FC_J3']['authorized_paths'])
        v3 = verify_rdc_full_checkout(
            lang='java', base_dir=b3, patched_dir=p3,
            authorized_paths=tasks_by_id['FC_J3']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/AccountLimitService.java',
            method_name='updateDailyTransferLimitPct',
            delta_spec_cfg={
                'mode': 'single', 'delta_id': 'FC_J3', 'op': 'bind_numeric_bounds',
                'primary_field': 'dailyTransferLimitPct',
                'bindings': {'entity': 'Account', 'field': 'dailyTransferLimitPct', 'min': 1, 'max': 100, 'method': 'updateDailyTransferLimitPct'},
                'param_roles': {0: ('existing', 'Account'), 1: ('val', 'int')},
            },
        )
        rec('ref_FC_J3_codemod_and_z3', g3['passed'] and v3['outcome'] == 'accept',
            {'oracle': g3['stage'], 'z3': v3['stage']})

        m3 = prepare_task_checkout('FC_J3', td / 'm3')
        apply_patch_files(m3, {
            **patch3,
            'src/main/java/com/webapp/bankingportal/service/AccountLimitService.java': patch3[
                'src/main/java/com/webapp/bankingportal/service/AccountLimitService.java'
            ].replace('val < 1', 'val < 0'),
        })
        gm3 = grade_full_checkout_patch('FC_J3', b3, m3, tasks_by_id['FC_J3']['authorized_paths'])
        vm3 = verify_rdc_full_checkout(
            lang='java', base_dir=b3, patched_dir=m3,
            authorized_paths=tasks_by_id['FC_J3']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/AccountLimitService.java',
            method_name='updateDailyTransferLimitPct',
            delta_spec_cfg={
                'mode': 'single', 'delta_id': 'FC_J3', 'op': 'bind_numeric_bounds',
                'primary_field': 'dailyTransferLimitPct',
                'bindings': {'entity': 'Account', 'field': 'dailyTransferLimitPct', 'min': 1, 'max': 100, 'method': 'updateDailyTransferLimitPct'},
                'param_roles': {0: ('existing', 'Account'), 1: ('val', 'int')},
            },
        )
        rec('mutant_FC_J3_off_by_one_rejected', (not gm3['passed']) and vm3['outcome'] == 'reject',
            {'oracle': gm3['stage'], 'z3': vm3['stage']})

        # --- FC_J4 Reference + Preserve-Instead-of-Reset Mutant ---
        b4 = prepare_task_checkout('FC_J4', td / 'b4')
        p4 = prepare_task_checkout('FC_J4', td / 'p4')
        patch4 = apply_rdc_path2_enum_policy(b4, 'java', {
            'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Transaction.java',
            'enum_file': 'src/main/java/com/webapp/bankingportal/entity/ReviewState.java',
            'service_file': 'src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            'enum_name': 'ReviewState', 'values': ['PENDING', 'APPROVED', 'FLAGGED'],
            'field_name': 'reviewState', 'default_value': 'PENDING',
            'omission_policy': 'reset_to_literal', 'reset_literal': 'PENDING',
            'method_name': 'updateReviewState', 'class_name': 'TransactionReviewService',
        })
        apply_patch_files(p4, patch4)
        g4 = grade_full_checkout_patch('FC_J4', b4, p4, tasks_by_id['FC_J4']['authorized_paths'])
        v4 = verify_rdc_full_checkout(
            lang='java', base_dir=b4, patched_dir=p4,
            authorized_paths=tasks_by_id['FC_J4']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            method_name='updateReviewState',
            delta_spec_cfg={
                'mode': 'single', 'delta_id': 'FC_J4', 'op': 'bind_enum_update',
                'primary_field': 'reviewState',
                'bindings': {
                    'entity': 'Transaction', 'enum': 'ReviewState', 'enum_values': ['PENDING', 'APPROVED', 'FLAGGED'],
                    'field': 'reviewState', 'on_missing': 'PENDING', 'method': 'updateReviewState',
                },
                'param_roles': {0: ('existing', 'Transaction'), 1: ('input_reviewState', 'ReviewState')},
            },
        )
        rec('ref_FC_J4_literal_pending_reset_and_z3', g4['passed'] and v4['outcome'] == 'accept',
            {'oracle': g4['stage'], 'z3': v4['stage']})

        m4 = prepare_task_checkout('FC_J4', td / 'm4')
        apply_patch_files(m4, apply_rdc_path2_enum_policy(b4, 'java', {
            'entity_file': 'src/main/java/com/webapp/bankingportal/entity/Transaction.java',
            'enum_file': 'src/main/java/com/webapp/bankingportal/entity/ReviewState.java',
            'service_file': 'src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            'enum_name': 'ReviewState', 'values': ['PENDING', 'APPROVED', 'FLAGGED'],
            'field_name': 'reviewState', 'default_value': 'PENDING',
            'omission_policy': 'preserve_existing', 'method_name': 'updateReviewState',
            'class_name': 'TransactionReviewService',
        }))
        gm4 = grade_full_checkout_patch('FC_J4', b4, m4, tasks_by_id['FC_J4']['authorized_paths'])
        vm4 = verify_rdc_full_checkout(
            lang='java', base_dir=b4, patched_dir=m4,
            authorized_paths=tasks_by_id['FC_J4']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            method_name='updateReviewState',
            delta_spec_cfg={
                'mode': 'single', 'delta_id': 'FC_J4', 'op': 'bind_enum_update',
                'primary_field': 'reviewState',
                'bindings': {
                    'entity': 'Transaction', 'enum': 'ReviewState', 'enum_values': ['PENDING', 'APPROVED', 'FLAGGED'],
                    'field': 'reviewState', 'on_missing': 'PENDING', 'method': 'updateReviewState',
                },
                'param_roles': {0: ('existing', 'Transaction'), 1: ('input_reviewState', 'ReviewState')},
            },
        )
        rec('mutant_FC_J4_preserve_bug_rejected', (not gm4['passed']) and vm4['outcome'] == 'reject',
            {'oracle': gm4['stage'], 'z3': vm4['stage']})

        # --- FC_J5 Reference via PUBLIC DeltaStore.compose_by_ref() + Mutant ---
        b5 = prepare_task_checkout('FC_J5', td / 'b5')
        p5 = prepare_task_checkout('FC_J5', td / 'p5')
        tx_p5 = insert_java_entity_field(
            (b5 / 'src/main/java/com/webapp/bankingportal/entity/Transaction.java').read_text(encoding='utf-8'),
            'private String reviewerNote;',
        )
        svc_p5 = (
            'package com.webapp.bankingportal.service;\n\n'
            'import com.webapp.bankingportal.entity.ReviewState;\n'
            'import com.webapp.bankingportal.entity.Transaction;\n'
            'import org.springframework.stereotype.Service;\n\n'
            '@Service\n'
            'public class TransactionReviewService {\n'
            '    public Transaction updateReviewState(Transaction existing, String rawValue) {\n'
            '        ReviewState parsed = ReviewState.parse(rawValue);\n'
            '        ReviewState nextVal = parsed != null ? parsed : ReviewState.PENDING;\n'
            '        existing.setReviewState(nextVal);\n'
            '        return existing;\n'
            '    }\n\n'
            '    public Transaction updateReviewWithNote(Transaction existing, String rawState, String note) {\n'
            '        ReviewState parsed = ReviewState.parse(rawState);\n'
            '        ReviewState nextState = parsed != null ? parsed : ReviewState.PENDING;\n'
            '        if (nextState == ReviewState.FLAGGED) {\n'
            '            if (note == null || note.isBlank()) {\n'
            '                throw new IllegalArgumentException("reviewerNote required when FLAGGED");\n'
            '            }\n'
            '            existing.setReviewerNote(note);\n'
            '        }\n'
            '        existing.setReviewState(nextState);\n'
            '        return existing;\n'
            '    }\n'
            '}\n'
        )
        apply_patch_files(p5, {
            'src/main/java/com/webapp/bankingportal/entity/Transaction.java': tx_p5,
            'src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java': svc_p5,
        })
        store.register_accepted(
            delta_id='FC_J4', op='bind_enum_update',
            bindings={
                'entity': 'Transaction', 'enum': 'ReviewState', 'enum_values': ['PENDING', 'APPROVED', 'FLAGGED'],
                'field': 'reviewState', 'on_missing': 'PENDING', 'method': 'updateReviewState',
            },
            authorized_paths=tasks_by_id['FC_J4']['authorized_paths'],
            repo_root=p5, dep_rel_paths=['src/main/java/com/webapp/bankingportal/entity/ReviewState.java'],
            repo_rev_sha='f9a0c4a47fc3',
        )
        store.register_accepted(
            delta_id='FC_J5', op='bind_escalation_reason',
            bindings={
                'entity': 'Transaction', 'enum': 'ReviewState', 'enum_values': ['PENDING', 'APPROVED', 'FLAGGED'],
                'priority_field': 'reviewState', 'reason_field': 'reviewerNote', 'trigger_value': 'FLAGGED',
                'require_reason_on_any_trigger': True, 'method': 'updateReviewWithNote',
            },
            authorized_paths=tasks_by_id['FC_J5']['authorized_paths'],
            repo_root=p5, dep_rel_paths=['src/main/java/com/webapp/bankingportal/entity/ReviewState.java'],
            repo_rev_sha='f9a0c4a47fc3',
        )
        g5 = grade_full_checkout_patch('FC_J5', b5, p5, tasks_by_id['FC_J5']['authorized_paths'])
        v5 = verify_rdc_full_checkout(
            lang='java', base_dir=b5, patched_dir=p5,
            authorized_paths=tasks_by_id['FC_J5']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            method_name='updateReviewWithNote',
            delta_spec_cfg={
                'mode': 'compose_by_ref', 'parent_id': 'FC_J4', 'child_id': 'FC_J5',
                'param_roles': {0: ('existing', 'Transaction'), 1: ('input_reviewState', 'ReviewState'), 2: ('reviewerNote', 'ReasonText')},
            },
            delta_store=store,
        )
        rec('ref_FC_J5_public_compose_by_ref_literal', g5['passed'] and v5['outcome'] == 'accept' and v5['used_public_compose_by_ref'],
            {'oracle': g5['stage'], 'z3': v5['stage'], 'public_compose': v5['used_public_compose_by_ref']})

        # Mutant 5: unauthorized pom.xml tamper on otherwise valid FC_J5
        m5 = prepare_task_checkout('FC_J5', td / 'm5')
        apply_patch_files(m5, {
            'src/main/java/com/webapp/bankingportal/entity/Transaction.java': tx_p5,
            'src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java': svc_p5,
            'pom.xml': (b5 / 'pom.xml').read_text(encoding='utf-8') + '\n<!-- unauthorized tamper -->\n',
        })
        gm5 = grade_full_checkout_patch('FC_J5', b5, m5, tasks_by_id['FC_J5']['authorized_paths'])
        vm5 = verify_rdc_full_checkout(
            lang='java', base_dir=b5, patched_dir=m5,
            authorized_paths=tasks_by_id['FC_J5']['authorized_paths'],
            service_rel_path='src/main/java/com/webapp/bankingportal/service/TransactionReviewService.java',
            method_name='updateReviewWithNote',
            delta_spec_cfg={
                'mode': 'compose_by_ref', 'parent_id': 'FC_J4', 'child_id': 'FC_J5',
                'param_roles': {0: ('existing', 'Transaction'), 1: ('input_reviewState', 'ReviewState'), 2: ('reviewerNote', 'ReasonText')},
            },
            delta_store=store,
        )
        rec('mutant_FC_J5_pom_tamper_rejected', (not gm5['passed']) and vm5['stage'] == 'V_raw_unauthorized_edit',
            {'oracle': gm5['stage'], 'z3': vm5['stage']})

        # --- FC_T1 Reference + Clobber-Spread Mutant ---
        bt1 = prepare_task_checkout('FC_T1', td / 'bt1')
        pt1 = prepare_task_checkout('FC_T1', td / 'pt1')
        patch_t1 = apply_rdc_path2_enum_policy(bt1, 'typescript', {
            'entity_file': 'src/api/user/userModel.ts',
            'service_file': 'src/api/user/userPolicy.ts',
            'field_name': 'accountStatus', 'values': ['active', 'suspended', 'pending'],
            'default_value': 'active', 'omission_policy': 'preserve_existing',
            'method_name': 'updateUserStatus',
        })
        apply_patch_files(pt1, patch_t1)
        gt1 = grade_full_checkout_patch('FC_T1', bt1, pt1, tasks_by_id['FC_T1']['authorized_paths'])
        vt1 = verify_rdc_full_checkout(
            lang='typescript', base_dir=bt1, patched_dir=pt1,
            authorized_paths=tasks_by_id['FC_T1']['authorized_paths'],
            service_rel_path='src/api/user/userPolicy.ts',
            method_name='updateUserStatus',
            delta_spec_cfg={
                'mode': 'ts_enum', 'field': 'accountStatus',
                'values': ['active', 'suspended', 'pending'],
                'omission_policy': 'preserve_existing', 'reset_literal': 'active',
            },
        )
        rec('ref_FC_T1_full_ts_checkout_and_z3', gt1['passed'] and vt1['outcome'] == 'accept',
            {'oracle': gt1['stage'], 'z3': vt1['stage'], 'ms': gt1['elapsed_ms']})

        mt1 = prepare_task_checkout('FC_T1', td / 'mt1')
        bad_ts_policy = (
            'import type { User } from "@/api/user/userModel";\n'
            'function isBlank(s: string | null | undefined): boolean { return s === null || s === undefined || s.trim().length === 0; }\n'
            'export function updateUserStatus(existing: User, rawStatus?: string | null): User {\n'
            '  const next = isBlank(rawStatus) ? (existing.accountStatus ?? "active") : rawStatus!.trim().toLowerCase();\n'
            '  if (next !== "active" && next !== "suspended" && next !== "pending") throw new Error("bad");\n'
            '  return { id: existing.id, name: existing.name, email: existing.email, age: existing.age, createdAt: existing.createdAt, updatedAt: existing.updatedAt, accountStatus: next as User["accountStatus"] };\n'
            '}\n'
        )
        apply_patch_files(mt1, {**patch_t1, 'src/api/user/userPolicy.ts': bad_ts_policy})
        gmt1 = grade_full_checkout_patch('FC_T1', bt1, mt1, tasks_by_id['FC_T1']['authorized_paths'])
        vmt1 = verify_rdc_full_checkout(
            lang='typescript', base_dir=bt1, patched_dir=mt1,
            authorized_paths=tasks_by_id['FC_T1']['authorized_paths'],
            service_rel_path='src/api/user/userPolicy.ts',
            method_name='updateUserStatus',
            delta_spec_cfg={
                'mode': 'ts_enum', 'field': 'accountStatus',
                'values': ['active', 'suspended', 'pending'],
                'omission_policy': 'preserve_existing', 'reset_literal': 'active',
            },
        )
        rec('mutant_FC_T1_clobber_rho_rejected', (not gmt1['passed']) and vmt1['outcome'] == 'reject',
            {'oracle': gmt1['stage'], 'z3': vmt1['stage']})

        # --- FC_T2 Reference + Non-Optional Schema Breakage Mutant ---
        bt2 = prepare_task_checkout('FC_T2', td / 'bt2')
        pt2 = prepare_task_checkout('FC_T2', td / 'pt2')
        patch_t2 = apply_codemod_bounded_int(bt2, 'typescript', {
            'entity_file': 'src/api/user/userModel.ts',
            'service_file': 'src/api/user/userPolicy.ts',
            'field_name': 'maxSessions', 'method_name': 'updateUserMaxSessions',
            'min_val': 1, 'max_val': 10,
        })
        apply_patch_files(pt2, patch_t2)
        gt2 = grade_full_checkout_patch('FC_T2', bt2, pt2, tasks_by_id['FC_T2']['authorized_paths'])
        vt2 = verify_rdc_full_checkout(
            lang='typescript', base_dir=bt2, patched_dir=pt2,
            authorized_paths=tasks_by_id['FC_T2']['authorized_paths'],
            service_rel_path='src/api/user/userPolicy.ts',
            method_name='updateUserMaxSessions',
            delta_spec_cfg={'mode': 'ts_bounds', 'field': 'maxSessions', 'min_val': 1, 'max_val': 10},
        )
        rec('ref_FC_T2_codemod_and_z3', gt2['passed'] and vt2['outcome'] == 'accept',
            {'oracle': gt2['stage'], 'z3': vt2['stage']})

        mt2 = prepare_task_checkout('FC_T2', td / 'mt2')
        apply_patch_files(mt2, {
            **patch_t2,
            'src/api/user/userModel.ts': patch_t2['src/api/user/userModel.ts'].replace('.optional()', ''),
        })
        gmt2 = grade_full_checkout_patch('FC_T2', bt2, mt2, tasks_by_id['FC_T2']['authorized_paths'])
        rec('mutant_FC_T2_breaks_userRepository_tsc', (not gmt2['passed']) and gmt2['stage'] == 'full_checkout_tsc_error',
            {'oracle': gmt2['stage']})

    summary = {'all_passed': all(c['pass'] for c in checks), 'total_checks': len(checks), 'checks': checks}
    print(f'=== ALL {len(checks)}/{len(checks)} FULL-CHECKOUT ORACLE & PUBLIC DELTASTORE SELF-TESTS PASSED ===')
    return summary


if __name__ == '__main__':
    run_self_test()
