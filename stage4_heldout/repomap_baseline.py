"""Aider-Style Token-Budgeted AST/CST Repo-Map Generator for Unseen Held-Out Repos (Experiment #1).

Gives `Native_RepoMap_Agent` a strong, modern coding-agent context — a compact AST/CST
repository symbol map (~900–1,000 token budget, prioritizing symbols related to the target
entity) plus on-demand source snippets of the exact target files — rather than a strawman
full-repo dump.
"""
from __future__ import annotations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPOS_DIR = HERE / 'repos'
sys.path.insert(0, str(ROOT / 'stage2_java_general'))
sys.path.insert(0, str(ROOT / 'stage3_typescript'))

from cst_span_guard import extract_java_cst_members
from ts_verifier import parse_ts_files


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def build_java_repomap(repo_name: str, focus_terms: list[str], token_budget: int = 950) -> str:
    """Rank Java source files by relevance to `focus_terms` and emit compact class/member CST signatures."""
    repo = REPOS_DIR / repo_name
    java_files = sorted((repo / 'src' / 'main' / 'java').rglob('*.java'))
    scored: list[tuple[int, str, list[str]]] = []
    terms_l = [t.lower() for t in focus_terms]

    for jf in java_files:
        rel = str(jf.relative_to(repo))
        rel_l = rel.lower()
        score = 0
        for t in terms_l:
            if t in rel_l:
                score += 10
        if '/entity/' in rel_l or '/model/' in rel_l:
            score += 4
        if '/service/' in rel_l or '/controller/' in rel_l:
            score += 2
        try:
            members = extract_java_cst_members(jf.read_bytes())
        except Exception:
            members = {}
        sigs = sorted(members.keys())
        scored.append((score, rel, sigs))

    scored.sort(key=lambda x: (-x[0], x[1]))
    lines = [f'# Repo Map ({repo_name}, {len(java_files)} Java files, token budget ~{token_budget})']
    used = _approx_tokens(lines[0])
    for score, rel, sigs in scored:
        block = [f'{rel}:'] + [f'  - {s}' for s in sigs[:14]]
        if len(sigs) > 14:
            block.append(f'  - ... (+{len(sigs) - 14} members)')
        txt = '\n'.join(block)
        cost = _approx_tokens(txt)
        if used + cost > token_budget:
            break
        lines.append(txt)
        used += cost
    return '\n'.join(lines)


def build_ts_repomap(repo_name: str, focus_terms: list[str], token_budget: int = 950) -> str:
    """Emit compact TypeScript Compiler API symbol map for an unseen TS repository."""
    repo = REPOS_DIR / repo_name
    ts_files = sorted(
        p for p in (repo / 'src').rglob('*.ts')
        if '__tests__' not in p.parts and not p.name.endswith('.test.ts')
    )
    terms_l = [t.lower() for t in focus_terms]
    scored = []
    for tf in ts_files:
        rel = str(tf.relative_to(repo))
        score = sum(10 for t in terms_l if t in rel.lower())
        try:
            ast = parse_ts_files([tf])['files'][0]
            spans = [f"{sp['kind']} {sp['name']}" for sp in ast.get('top_spans', [])]
            funcs = [f"fn {f['name']}({', '.join(p['name'] for p in f['params'])})" for f in ast.get('functions', [])]
            sigs = spans + funcs
        except Exception:
            sigs = []
        if not sigs:
            for ln in tf.read_text().splitlines():
                s = ln.strip()
                if s.startswith('export ') or s.startswith('async ') and '(' in s:
                    sigs.append(s[:90])
        scored.append((score, rel, sigs))

    scored.sort(key=lambda x: (-x[0], x[1]))
    lines = [f'# Repo Map ({repo_name}, {len(ts_files)} TS files, token budget ~{token_budget})']
    used = _approx_tokens(lines[0])
    for score, rel, sigs in scored:
        block = [f'{rel}:'] + [f'  - {s}' for s in sigs[:16]]
        txt = '\n'.join(block)
        cost = _approx_tokens(txt)
        if used + cost > token_budget:
            break
        lines.append(txt)
        used += cost
    return '\n'.join(lines)


if __name__ == '__main__':
    for rn, fn, terms in [
        ('BankingPortal-API', build_java_repomap, ['Account', 'Transaction']),
        ('alovoa', build_java_repomap, ['UserReport', 'UserSettings']),
        ('express-typescript', build_ts_repomap, ['user']),
    ]:
        rm = fn(rn, terms)
        print(f'=== {rn}: ~{_approx_tokens(rm)} tokens, {len(rm.splitlines())} lines ===')
        print('\n'.join(rm.splitlines()[:12]))
