"""RDC v3.2 Cryptographic Verifier Freeze (Post 3-Value DeltaStore Fix, Pre-Exp #4).

Locks `stage5_full_checkout/FROZEN_VERIFIER_V32_MANIFEST.sha256` across all 28 verifier and
Lean proof files AFTER fixing the k-value enum `s_or` fold in `typed_holes_and_store.py` and
BEFORE executing Experiment #4 (Full-Checkout Discovery & Multi-File Patching).
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MANIFEST_SHA = HERE / 'FROZEN_VERIFIER_V32_MANIFEST.sha256'
MANIFEST_JSON = HERE / 'FROZEN_VERIFIER_V32_MANIFEST.json'

sys.path.insert(0, str(ROOT / 'stage4_heldout'))
from freeze_verifier import _sha256_file, collect_verifier_files, verify_freeze as verify_v31_historical


def create_v32_freeze(force: bool = False) -> dict:
    if MANIFEST_SHA.exists() and not force:
        raise RuntimeError(f'Refusing to overwrite existing v3.2 freeze {MANIFEST_SHA}.')
    v31 = verify_v31_historical(allow_v32_deltastore_patch=True)
    files = collect_verifier_files()
    entries = {}
    lines = []
    for p in files:
        rel = str(p.relative_to(ROOT))
        h = _sha256_file(p)
        entries[rel] = h
        lines.append(f'{h}  {rel}')
    txt = '\n'.join(lines) + '\n'
    digest = hashlib.sha256(txt.encode('utf-8')).hexdigest()
    MANIFEST_SHA.write_text(txt)
    meta = {
        'protocol': 'RDC_v3.2_Cryptographic_Verifier_Freeze',
        'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
        'prior_v31_manifest_sha256': v31['manifest_sha256'],
        'exact_v31_files_unchanged': v31['exact_v31_matches'],
        'documented_v32_changed_files': v31['documented_v32_diffs'],
        'num_frozen_files': len(entries),
        'manifest_sha256': digest,
        'files': entries,
    }
    MANIFEST_JSON.write_text(json.dumps(meta, indent=2) + '\n')
    print(f'[v3.2 FREEZE LOCKED] {len(entries)} files -> {MANIFEST_SHA}')
    print(f'  v3.2 Manifest SHA-256 : {digest}')
    print(f'  v3.1 Unchanged files  : {v31["exact_v31_matches"]}/{len(entries)} (only {v31["documented_v32_diffs"]} patched)')
    return meta


def verify_v32_freeze() -> dict:
    if not MANIFEST_SHA.exists() or not MANIFEST_JSON.exists():
        raise RuntimeError(f'Missing v3.2 freeze manifest {MANIFEST_SHA}')
    meta = json.loads(MANIFEST_JSON.read_text())
    expected: dict[str, str] = meta['files']
    mismatches = []
    for rel, exp_hash in expected.items():
        p = ROOT / rel
        if not p.exists():
            mismatches.append(f'MISSING: {rel}')
        elif _sha256_file(p) != exp_hash:
            mismatches.append(f'MODIFIED: {rel}')
    extra = sorted({str(p.relative_to(ROOT)) for p in collect_verifier_files()} - set(expected.keys()))
    for rel in extra:
        mismatches.append(f'EXTRA: {rel}')
    if mismatches:
        raise RuntimeError('v3.2 VERIFIER FREEZE VIOLATION:\n  ' + '\n  '.join(mismatches))
    return {'freeze_verified': True, 'manifest_sha256': meta['manifest_sha256'], 'num_frozen_files': len(expected)}


if __name__ == '__main__':
    if '--verify' in sys.argv:
        info = verify_v32_freeze()
        print(f'[v3.2 FREEZE VERIFIED OK] {info["num_frozen_files"]} files match {info["manifest_sha256"]}')
    else:
        create_v32_freeze(force='--force' in sys.argv)
