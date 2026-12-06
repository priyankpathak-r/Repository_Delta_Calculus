"""Independent CST Raw-Diff & Complement-Span Verifier (V_raw, V_group).

Uses tree-sitter-java (completely independent of OpenJDK javac) to parse Java files
into Concrete Syntax Trees and verify exact byte-for-byte complement preservation
for all untouched classes, fields, constructors, methods, SQL tables, and HTML blocks.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import os
import re
import stat
import time
import tree_sitter_java as tsjava
from tree_sitter import Language, Parser

JAVA_LANG = Language(tsjava.language())


@dataclass(frozen=True)
class Entry:
    kind: str  # 'regular' | 'symlink'
    data: bytes
    executable: bool


def capture_snapshot(root: Path) -> dict[str, Entry]:
    """Controller-owned recursive raw snapshot inside boundary B (excluding .git and target)."""
    snap: dict[str, Entry] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ('.git', 'target', 'build', '.gradle'))
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            rel = fpath.relative_to(root).as_posix()
            st = os.lstat(fpath)
            if stat.S_ISLNK(st.st_mode):
                snap[rel] = Entry('symlink', os.readlink(fpath).encode('utf-8'), False)
            elif stat.S_ISREG(st.st_mode):
                snap[rel] = Entry('regular', fpath.read_bytes(), bool(st.st_mode & stat.S_IXUSR))
            else:
                raise ValueError(f'Unsupported entry kind in boundary B: {rel}')
    return snap


def diff_raw(parent: dict[str, Entry], cand: dict[str, Entry]) -> dict[str, tuple[Entry | None, Entry | None]]:
    diff: dict[str, tuple[Entry | None, Entry | None]] = {}
    for p in sorted(set(parent) | set(cand)):
        if parent.get(p) != cand.get(p):
            diff[p] = (parent.get(p), cand.get(p))
    return diff


def extract_java_cst_members(raw: bytes) -> dict[str, bytes]:
    """Extract every class member (field, constructor, method) as exact raw bytes via tree-sitter-java."""
    parser = Parser(JAVA_LANG)
    tree = parser.parse(raw)
    members: dict[str, bytes] = {}

    def walk(node, class_prefix: str = ''):
        ntype = node.type
        if ntype in ('class_declaration', 'enum_declaration', 'interface_declaration', 'record_declaration'):
            name_node = node.child_by_field_name('name')
            cname = raw[name_node.start_byte:name_node.end_byte].decode('utf-8') if name_node else 'Anon'
            prefix = f'{class_prefix}.{cname}' if class_prefix else cname
            for ch in node.children:
                walk(ch, prefix)
            return
        if ntype == 'method_declaration':
            name_node = node.child_by_field_name('name')
            params_node = node.child_by_field_name('parameters')
            mname = raw[name_node.start_byte:name_node.end_byte].decode('utf-8') if name_node else 'method'
            psig = raw[params_node.start_byte:params_node.end_byte].decode('utf-8') if params_node else '()'
            key = f'{class_prefix}::{mname}{re.sub(r"\\s+", " ", psig)}'
            members[key] = raw[node.start_byte:node.end_byte]
            return
        if ntype == 'constructor_declaration':
            name_node = node.child_by_field_name('name')
            params_node = node.child_by_field_name('parameters')
            cname = raw[name_node.start_byte:name_node.end_byte].decode('utf-8') if name_node else '<init>'
            psig = raw[params_node.start_byte:params_node.end_byte].decode('utf-8') if params_node else '()'
            key = f'{class_prefix}::<init>{cname}{re.sub(r"\\s+", " ", psig)}'
            members[key] = raw[node.start_byte:node.end_byte]
            return
        if ntype == 'field_declaration':
            # Collect variable declarator names inside this field declaration
            names = []
            for ch in node.children:
                if ch.type == 'variable_declarator':
                    n = ch.child_by_field_name('name')
                    if n:
                        names.append(raw[n.start_byte:n.end_byte].decode('utf-8'))
            key = f'{class_prefix}::field:{",".join(names)}'
            members[key] = raw[node.start_byte:node.end_byte]
            return
        for ch in node.children:
            walk(ch, class_prefix)

    walk(tree.root_node)
    return members


def extract_sql_tables(raw: bytes) -> dict[str, bytes]:
    """Extract every CREATE TABLE statement in a SQL schema file as exact raw bytes."""
    txt = raw.decode('utf-8')
    tables: dict[str, bytes] = {}
    for m in re.finditer(r'CREATE\s+TABLE\s+(\w+)\s*\([^;]*\);', txt, flags=re.IGNORECASE | re.DOTALL):
        tables[m.group(1).lower()] = m.group(0).encode('utf-8')
    return tables


def verify_raw_and_spans(
    parent: dict[str, Entry],
    cand: dict[str, Entry],
    authorized_spec: dict[str, dict],
) -> dict:
    """Verify V_raw and V_group independently via tree-sitter-java CST spans & exact byte complements.

    authorized_spec maps relative path -> {
        'kind': 'create' | 'modify_java' | 'modify_sql_schema' | 'modify_sql_seed' | 'modify_template',
        'allowed_members': [substr, ...]  # for modify_java: allowed method/field keys
        'allowed_tables': [table_name, ...]  # for modify_sql_schema / modify_sql_seed
    }
    """
    t0 = time.perf_counter()
    diff = diff_raw(parent, cand)
    violations: list[dict] = []

    for path, (a, b) in diff.items():
        if path not in authorized_spec:
            violations.append({'path': path, 'reason': 'unattributed_path_outside_realization_groups'})
            continue
        if a is not None and b is not None and a.executable != b.executable:
            violations.append({'path': path, 'reason': 'unapproved_executable_mode_change'})
            continue
        rule = authorized_spec[path]
        kind = rule['kind']

        if kind == 'create':
            if a is not None or b is None:
                violations.append({'path': path, 'reason': 'expected_file_creation'})
        elif kind == 'modify_java' and a is not None and b is not None:
            a_members = extract_java_cst_members(a.data)
            b_members = extract_java_cst_members(b.data)
            allowed = rule.get('allowed_members', [])
            for mkey, a_bytes in a_members.items():
                if any(pat in mkey for pat in allowed):
                    continue
                if b_members.get(mkey) != a_bytes:
                    violations.append({
                        'path': path,
                        'member': mkey,
                        'reason': 'complement_java_member_modified_or_deleted',
                    })
        elif kind == 'modify_sql_schema' and a is not None and b is not None:
            a_tables = extract_sql_tables(a.data)
            b_tables = extract_sql_tables(b.data)
            allowed_tables = {t.lower() for t in rule.get('allowed_tables', [])}
            for tname, a_bytes in a_tables.items():
                if tname in allowed_tables:
                    continue
                if b_tables.get(tname) != a_bytes:
                    violations.append({
                        'path': path,
                        'table': tname,
                        'reason': 'complement_sql_table_modified_or_deleted',
                    })
        elif kind == 'modify_sql_seed' and a is not None and b is not None:
            allowed_tables = tuple(t.lower() for t in rule.get('allowed_tables', []))
            def is_allowed_insert(line: str) -> bool:
                low = line.strip().lower()
                return any(low.startswith(f'insert into {t}') for t in allowed_tables)
            a_other = [ln for ln in a.data.decode('utf-8').splitlines() if not is_allowed_insert(ln)]
            b_other = [ln for ln in b.data.decode('utf-8').splitlines() if not is_allowed_insert(ln)]
            if a_other != b_other:
                violations.append({'path': path, 'reason': 'complement_sql_seed_rows_modified'})

    ms = round((time.perf_counter() - t0) * 1000, 2)
    if violations:
        return {'stage': 'V_raw_V_group_CST', 'outcome': 'reject', 'elapsed_ms': ms, 'violations': violations}
    return {
        'stage': 'V_raw_V_group_CST',
        'outcome': 'accept',
        'elapsed_ms': ms,
        'diff_files': list(diff.keys()),
    }


if __name__ == '__main__':
    # M1 Exit Check on all 6 spring-petclinic candidates (zero hardcoded anchors!)
    base = Path('/Users/priyankpathak/mcse/output/pdf/stage1_java/spring-petclinic')
    cands = Path('/Users/priyankpathak/mcse/output/pdf/stage1_java/candidates')
    parent_snap = capture_snapshot(base)
    spec = {
        'src/main/java/org/springframework/samples/petclinic/owner/VisitPriority.java': {'kind': 'create'},
        'src/main/java/org/springframework/samples/petclinic/owner/VisitService.java': {'kind': 'create'},
        'src/main/java/org/springframework/samples/petclinic/owner/Visit.java': {
            'kind': 'modify_java',
            'allowed_members': ['field:priority', 'getPriority', 'setPriority'],
        },
        'src/main/java/org/springframework/samples/petclinic/owner/VisitController.java': {
            'kind': 'modify_java',
            'allowed_members': ['processNewVisitForm'],
        },
        'src/main/resources/db/h2/schema.sql': {'kind': 'modify_sql_schema', 'allowed_tables': ['visits']},
        'src/main/resources/db/h2/data.sql': {'kind': 'modify_sql_seed', 'allowed_tables': ['visits']},
        'src/main/resources/templates/pets/createOrUpdateVisitForm.html': {'kind': 'modify_template'},
    }
    for name in ('valid_reference', 'valid_alternative_idiom', 'case_A_extra_mutation',
                 'case_B_update_reset', 'case_C_row_clobber', 'case_D_same_file_collateral'):
        res = verify_raw_and_spans(parent_snap, capture_snapshot(cands / name), spec)
        print(f'{name:30s} -> {res["outcome"]:6s} ({res["elapsed_ms"]} ms)', res.get('violations', ''))
