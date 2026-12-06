"""Milestone 4 (Option 1C): Mechanical Frame Synthesis from Parent Repository AST & SQL Schemas.

Automatically scans any Java repository using tree-sitter-java and SQL table extraction to
synthesize F_repo (all existing classes, methods, fields, and tables) and F_row(rho)
(all existing fields of every entity class) with zero manual boilerplate.
"""
from __future__ import annotations
from pathlib import Path
import json
import time
from cst_span_guard import capture_snapshot, extract_java_cst_members, extract_sql_tables


def synthesize_frames(repo_root: Path) -> dict:
    t0 = time.perf_counter()
    snap = capture_snapshot(repo_root)
    f_repo_java: dict[str, list[str]] = {}
    f_row_entities: dict[str, list[str]] = {}
    f_repo_sql: dict[str, list[str]] = {}

    for path, entry in snap.items():
        if entry.kind != 'regular':
            continue
        if path.endswith('.java') and '/test/' not in path:
            members = extract_java_cst_members(entry.data)
            f_repo_java[path] = sorted(members.keys())
            txt = entry.data.decode('utf-8', errors='replace')
            if '@Entity' in txt or '@Table' in txt or 'extends BaseEntity' in txt or 'extends NamedEntity' in txt:
                fields = [k.split('::field:', 1)[1] for k in members if '::field:' in k]
                cname = Path(path).stem
                f_row_entities[cname] = sorted(fields)
        elif path.endswith('schema.sql'):
            tables = extract_sql_tables(entry.data)
            f_repo_sql[path] = sorted(tables.keys())

    ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        'repo': repo_root.name,
        'elapsed_ms': ms,
        'java_files_framed': len(f_repo_java),
        'total_java_members_framed': sum(len(v) for v in f_repo_java.values()),
        'sql_schemas_framed': len(f_repo_sql),
        'F_row_entities': f_row_entities,
        'F_repo_sql_tables': f_repo_sql,
        'F_repo_java_members': f_repo_java,
    }


if __name__ == '__main__':
    base = Path('/Users/priyankpathak/mcse/output/pdf/stage1_java/spring-petclinic')
    frames = synthesize_frames(base)
    print(f'Synthesized frames for {frames["repo"]} in {frames["elapsed_ms"]} ms:')
    print(f'  Java files framed: {frames["java_files_framed"]} ({frames["total_java_members_framed"]} members)')
    print(f'  Entities F_row(rho): {json.dumps(frames["F_row_entities"])}')
    print(f'  SQL tables F_repo:   {json.dumps(frames["F_repo_sql_tables"])}')
