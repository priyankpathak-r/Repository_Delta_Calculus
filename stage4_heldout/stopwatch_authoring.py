"""Real Wall-Clock Stopwatch Contract-Authoring Logger (RDC v3.1).

Replaces estimated authoring minutes with genuine wall-clock timestamps (`start_utc`, `end_utc`,
`elapsed_sec`, `contract_loc`, `operator_used`) persisted to
`stage4_heldout/stopwatch_authoring_log.json`.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import time

HERE = Path(__file__).resolve().parent
LOG_JSON = HERE / 'stopwatch_authoring_log.json'
ACTIVE_JSON = HERE / '.stopwatch_active.json'


def _load_log() -> dict:
    if LOG_JSON.exists():
        return json.loads(LOG_JSON.read_text())
    return {'protocol': 'RDC_v3.1_WallClock_Authoring_Stopwatch', 'entries': []}


def start_timer(item_id: str, study: str, repo: str, notes: str = '') -> None:
    payload = {
        'item_id': item_id,
        'study': study,
        'repo': repo,
        'notes': notes,
        'start_utc': datetime.now(timezone.utc).isoformat(),
        'start_epoch': time.time(),
    }
    ACTIVE_JSON.write_text(json.dumps(payload, indent=2) + '\n')
    print(f'[STOPWATCH START] {item_id} ({study}/{repo}) at {payload["start_utc"]}')


def stop_timer(item_id: str, contract_loc: int, operator_used: str, outcome: str = 'authored') -> dict:
    if not ACTIVE_JSON.exists():
        raise RuntimeError('No active stopwatch session. Call start first.')
    active = json.loads(ACTIVE_JSON.read_text())
    if active['item_id'] != item_id:
        raise RuntimeError(f'Active timer is {active["item_id"]}, not {item_id}')
    end_epoch = time.time()
    elapsed_sec = round(max(0.01, end_epoch - active['start_epoch']), 2)
    entry = {
        'item_id': item_id,
        'study': active['study'],
        'repo': active['repo'],
        'notes': active['notes'],
        'start_utc': active['start_utc'],
        'end_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_sec': elapsed_sec,
        'elapsed_min': round(elapsed_sec / 60.0, 3),
        'contract_loc': contract_loc,
        'operator_used': operator_used,
        'outcome': outcome,
    }
    log = _load_log()
    log['entries'] = [e for e in log['entries'] if e['item_id'] != item_id]
    log['entries'].append(entry)
    LOG_JSON.write_text(json.dumps(log, indent=2) + '\n')
    ACTIVE_JSON.unlink(missing_ok=True)
    print(f'[STOPWATCH STOP]  {item_id}: {elapsed_sec:.2f}s ({entry["elapsed_min"]:.3f} min), {contract_loc} LOC ({operator_used})')
    return entry


def summarize() -> dict:
    log = _load_log()
    entries = log['entries']
    if not entries:
        return {'count': 0}
    secs = [e['elapsed_sec'] for e in entries]
    locs = [e['contract_loc'] for e in entries]
    by_study = {}
    for e in entries:
        by_study.setdefault(e['study'], []).append(e)
    study_summary = {}
    for st, lst in by_study.items():
        s_secs = [x['elapsed_sec'] for x in lst]
        s_locs = [x['contract_loc'] for x in lst]
        study_summary[st] = {
            'count': len(lst),
            'mean_sec': round(sum(s_secs) / len(s_secs), 2),
            'mean_min': round(sum(s_secs) / len(s_secs) / 60.0, 3),
            'median_sec': round(sorted(s_secs)[len(s_secs) // 2], 2),
            'min_sec': round(min(s_secs), 2),
            'max_sec': round(max(s_secs), 2),
            'mean_loc': round(sum(s_locs) / len(s_locs), 1),
        }
    return {
        'total_timed_contracts': len(entries),
        'overall_mean_sec': round(sum(secs) / len(secs), 2),
        'overall_mean_min': round(sum(secs) / len(secs) / 60.0, 3),
        'overall_mean_loc': round(sum(locs) / len(locs), 1),
        'by_study': study_summary,
    }


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'summary'
    if cmd == 'start':
        start_timer(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else '')
    elif cmd == 'stop':
        stop_timer(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else 'authored')
    else:
        print(json.dumps(summarize(), indent=2))
