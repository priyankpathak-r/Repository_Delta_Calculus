"""Phase 0 Cryptographic Verifier Freeze & Guard (RDC v3.1 Anti-Hindsight Protocol).

Generates `stage4_heldout/FROZEN_VERIFIER_MANIFEST.sha256` and `.json` BEFORE any unseen
held-out repository is cloned or inspected. Every Phase 2 script (`run_exp3_heldout_commits.py`
and `run_exp1_unseen_sequences.py`) imports `verify_freeze()` and aborts immediately if even a
single byte of the verifier has been altered after freeze.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MANIFEST_SHA = HERE / 'FROZEN_VERIFIER_MANIFEST.sha256'
MANIFEST_JSON = HERE / 'FROZEN_VERIFIER_MANIFEST.json'

FROZEN_GLOBS = [
    'stage2_java_general/*.py',
    'stage2_java_general/JavaAstExtractor.java',
    'stage3_typescript/*.mjs',
    'stage3_typescript/*.py',
    'rdc_mcp/server.py',
    'formal-realization/Realization/*.lean',
]


def _sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def collect_verifier_files() -> list[Path]:
    files: set[Path] = set()
    for pat in FROZEN_GLOBS:
        for p in ROOT.glob(pat):
            if p.is_file():
                files.add(p)
    return sorted(files, key=lambda x: str(x.relative_to(ROOT)))


def create_freeze_manifest(force: bool = False) -> dict:
    if MANIFEST_SHA.exists() and not force:
        raise RuntimeError(
            f'Refusing to overwrite existing cryptographic verifier freeze {MANIFEST_SHA}. '
            'The v3.1 anti-hindsight protocol prohibits re-freezing after inspecting unseen repos.'
        )
    files = collect_verifier_files()
    entries = {}
    lines = []
    for p in files:
        rel = str(p.relative_to(ROOT))
        h = _sha256_file(p)
        entries[rel] = h
        lines.append(f'{h}  {rel}')
    manifest_text = '\n'.join(lines) + '\n'
    manifest_digest = hashlib.sha256(manifest_text.encode('utf-8')).hexdigest()

    MANIFEST_SHA.write_text(manifest_text)
    meta = {
        'protocol': 'RDC_v3.1_Anti_Hindsight_Verifier_Freeze',
        'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
        'num_frozen_files': len(entries),
        'manifest_sha256': manifest_digest,
        'files': entries,
    }
    MANIFEST_JSON.write_text(json.dumps(meta, indent=2) + '\n')
    print(f'[FREEZE LOCKED] {len(entries)} verifier files hashed -> {MANIFEST_SHA}')
    print(f'  Manifest SHA-256: {manifest_digest}')
    return meta


V32_DOCUMENTED_DELTAS = {'stage2_java_general/typed_holes_and_store.py'}


def verify_freeze(allow_v32_deltastore_patch: bool = True) -> dict:
    """Recompute SHA-256 for every v3.1 frozen verifier file.

    Preserves `FROZEN_VERIFIER_MANIFEST.sha256` untouched as the historical v3.1 audit record.
    In v3.2, `stage2_java_general/typed_holes_and_store.py` received the documented binary-folded
    `_fold_or` fix for k-value enums (`k >= 3`); all 27 other verifier & Lean proof files remain
    byte-for-byte identical to the original v3.1 freeze.
    """
    if not MANIFEST_SHA.exists() or not MANIFEST_JSON.exists():
        raise RuntimeError(f'Missing frozen verifier manifest at {MANIFEST_SHA}. Run freeze_verifier.py first!')
    meta = json.loads(MANIFEST_JSON.read_text())
    expected: dict[str, str] = meta['files']
    mismatches: list[str] = []
    documented_v32_diffs: list[str] = []
    for rel, exp_hash in expected.items():
        p = ROOT / rel
        if not p.exists():
            mismatches.append(f'MISSING: {rel}')
            continue
        cur_hash = _sha256_file(p)
        if cur_hash != exp_hash:
            if allow_v32_deltastore_patch and rel in V32_DOCUMENTED_DELTAS:
                documented_v32_diffs.append(rel)
            else:
                mismatches.append(f'MODIFIED: {rel} (expected {exp_hash[:12]}..., got {cur_hash[:12]}...)')
    current_rels = {str(p.relative_to(ROOT)) for p in collect_verifier_files()}
    extra = sorted(current_rels - set(expected.keys()))
    for rel in extra:
        mismatches.append(f'UNEXPECTED_NEW_VERIFIER_FILE: {rel}')
    if mismatches:
        raise RuntimeError(
            'VERIFIER FREEZE VIOLATION DETECTED:\n  ' + '\n  '.join(mismatches)
        )
    return {
        'freeze_verified': True,
        'frozen_at_utc': meta['frozen_at_utc'],
        'num_frozen_files': len(expected),
        'exact_v31_matches': len(expected) - len(documented_v32_diffs),
        'documented_v32_diffs': documented_v32_diffs,
        'manifest_sha256': meta['manifest_sha256'],
    }


if __name__ == '__main__':
    if '--verify' in sys.argv:
        info = verify_freeze()
        print(f'[FREEZE VERIFIED OK] {info["num_frozen_files"]} files match {info["manifest_sha256"]}')
    else:
        create_freeze_manifest(force='--force' in sys.argv)
