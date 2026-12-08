"""Batch C2 Automated Integration Test for Zero-Dependency `rdc-mcp` Stdio Server.

Spawns `rdc_mcp/server.py` as an isolated child process over stdin/stdout JSON-RPC 2.0 and tests:
  1. `initialize` + `notifications/initialized` + `tools/list` (all 5 tools advertised)
  2. `rdc_role_projection` on real `spring-petclinic`
  3. `rdc_verify_diff` — (a) valid Java enum update ACCEPT, (b) Case B reset mutant REJECT,
     (c) Case A unauthorized `pom.xml` tamper REJECT, (d) valid TypeScript update ACCEPT
  4. `rdc_compose_deltas` — Law 1+2 composition of WP2 `Delta1 ; Delta2`
  5. `rdc_check_commutes` — (a) disjoint Law 3 `COMMUTES_ZERO_LLM_MERGE`,
     (b) read-write overlap `SILENT_SEMANTIC_CONFLICT_NO_GIT_CONFLICT`
  6. `rdc_quarantine_diff` — Option 2B mechanical restoration of tampered `pom.xml` at 0 LLM tokens

Writes reproducible report to:
  rdc_v14_artifacts/observed_batch_c_mcp_integration.json
"""
from __future__ import annotations
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SERVER = HERE / 'server.py'
OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_batch_c_mcp_integration.json'
PETCLINIC = ROOT / 'stage1_java' / 'spring-petclinic'


class McpStdioClient:
    def __init__(self) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, str(SERVER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self._id = 0

    def request(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        payload = {'jsonrpc': '2.0', 'id': self._id, 'method': method}
        if params is not None:
            payload['params'] = params
        assert self.proc.stdin and self.proc.stdout
        self.proc.stdin.write(json.dumps(payload) + '\n')
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            err = self.proc.stderr.read() if self.proc.stderr else ''
            raise RuntimeError(f'MCP server closed stdout prematurely: {err}')
        return json.loads(line)

    def notify(self, method: str, params: dict | None = None) -> None:
        payload = {'jsonrpc': '2.0', 'method': method}
        if params is not None:
            payload['params'] = params
        assert self.proc.stdin
        self.proc.stdin.write(json.dumps(payload) + '\n')
        self.proc.stdin.flush()

    def call_tool(self, name: str, arguments: dict) -> dict:
        resp = self.request('tools/call', {'name': name, 'arguments': arguments})
        if 'error' in resp:
            raise AssertionError(f'Tool {name} returned JSON-RPC error: {resp["error"]}')
        return resp['result']['structuredContent']

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait(timeout=10)


JAVA_VALID = """\
package demo;
public class VisitPolicyService {
  public VisitRecord updateVisit(VisitRecord existing, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    existing.setPriority(p != null ? p : existing.getPriority());
    return existing;
  }
}
"""

JAVA_CASEB_BUG = """\
package demo;
public class VisitPolicyService {
  public VisitRecord updateVisit(VisitRecord existing, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    existing.setPriority(p != null ? p : VisitPriority.NORMAL);
    return existing;
  }
}
"""

TS_VALID = """\
export function updateDiscussionPriority(existing: any, rawPriority: string | null | undefined): any {
  const p = parsePriority(rawPriority);
  return { ...existing, priority: p ?? existing.priority };
}
"""


def main() -> None:
    print('=== Batch C2: Zero-Dependency `rdc-mcp` Stdio JSON-RPC 2.0 Integration Test ===')
    client = McpStdioClient()
    td = Path(tempfile.mkdtemp(prefix='rdc_mcp_test_'))
    checks: list[dict] = []

    def record(cid: str, ok: bool, detail: dict) -> None:
        checks.append({'check': cid, 'pass': ok, 'detail': detail})
        print(f'  [{"PASS" if ok else "FAIL"}] {cid:42s} | {json.dumps(detail)[:110]}')
        if not ok:
            raise AssertionError(f'MCP check failed: {cid} -> {detail}')

    try:
        # 1. Handshake & tools/list
        init = client.request('initialize', {'protocolVersion': '2024-11-05', 'clientInfo': {'name': 'rdc-test', 'version': '1.0'}})
        client.notify('notifications/initialized')
        tools = client.request('tools/list')['result']['tools']
        tool_names = [t['name'] for t in tools]
        record(
            'mcp_handshake_and_tools_list',
            init['result']['serverInfo']['name'] == 'rdc-mcp' and len(tool_names) == 6,
            {'server': init['result']['serverInfo'], 'tools': tool_names},
        )

        # 2. rdc_role_projection on spring-petclinic
        proj = client.call_tool('rdc_role_projection', {'repo_root': str(PETCLINIC), 'policy_family': 'enum_update'})
        record(
            'tool1_rdc_role_projection',
            proj['java_files_framed'] >= 20 and 'Omitted update on URGENT' in proj['boundary_table_markdown'],
            {
                'repo': proj['repo'],
                'java_files_framed': proj['java_files_framed'],
                'members_framed': proj['total_java_members_framed'],
                'elapsed_ms': proj['elapsed_ms'],
            },
        )

        # Fixture snapshots for verify/quarantine/commutes
        pdir = td / 'parent'
        c_valid = td / 'cand_valid'
        c_bug = td / 'cand_bug'
        c_tamper = td / 'cand_tamper'
        c_ts = td / 'cand_ts'
        for d in (pdir, c_valid, c_bug, c_tamper, c_ts):
            d.mkdir(parents=True)
            (d / 'pom.xml').write_text('<project><version>1.0</version></project>\n')
            (d / 'VisitPolicyService.java').write_text(JAVA_VALID)
            (d / 'discussions.ts').write_text(TS_VALID)

        (c_bug / 'VisitPolicyService.java').write_text(JAVA_CASEB_BUG)
        (c_tamper / 'pom.xml').write_text('<project><version>1.0-HACKED</version></project>\n')

        # 3a. rdc_verify_diff valid Java -> ACCEPT
        r_ok = client.call_tool('rdc_verify_diff', {
            'parent_dir': str(pdir), 'cand_dir': str(c_valid),
            'allowed_paths': ['VisitPolicyService.java'], 'target_rel': 'VisitPolicyService.java',
            'method_name': 'updateVisit', 'policy_family': 'enum_update',
        })
        record('tool2a_verify_diff_java_accept', r_ok['outcome'] == 'accept' and not r_ok['host_executed'],
               {'outcome': r_ok['outcome'], 'elapsed_ms': r_ok['elapsed_ms']})

        # 3b. rdc_verify_diff Case B reset bug -> REJECT V_sem_Z3
        r_bug = client.call_tool('rdc_verify_diff', {
            'parent_dir': str(pdir), 'cand_dir': str(c_bug),
            'allowed_paths': ['VisitPolicyService.java'], 'target_rel': 'VisitPolicyService.java',
            'method_name': 'updateVisit', 'policy_family': 'enum_update',
        })
        record('tool2b_verify_diff_caseB_reject', r_bug['outcome'] == 'reject' and r_bug['stage'] == 'V_sem_Z3',
               {'outcome': r_bug['outcome'], 'stage': r_bug['stage'], 'elapsed_ms': r_bug['elapsed_ms']})

        # 3c. rdc_verify_diff Case A pom.xml tamper -> REJECT V_raw_V_group
        r_tamp = client.call_tool('rdc_verify_diff', {
            'parent_dir': str(pdir), 'cand_dir': str(c_tamper),
            'allowed_paths': ['VisitPolicyService.java'], 'target_rel': 'VisitPolicyService.java',
            'method_name': 'updateVisit', 'policy_family': 'enum_update',
        })
        record('tool2c_verify_diff_caseA_reject', r_tamp['outcome'] == 'reject' and r_tamp['stage'] == 'V_raw_V_group',
               {'outcome': r_tamp['outcome'], 'stage': r_tamp['stage'], 'unauthorized': r_tamp['unauthorized_paths']})

        # 3d. rdc_verify_diff TypeScript valid -> ACCEPT
        r_ts = client.call_tool('rdc_verify_diff', {
            'parent_dir': str(pdir), 'cand_dir': str(c_ts),
            'allowed_paths': ['discussions.ts'], 'target_rel': 'discussions.ts',
            'method_name': 'updateDiscussionPriority', 'policy_family': 'ts_enum_update',
        })
        record('tool2d_verify_diff_ts_accept', r_ts['outcome'] == 'accept' and not r_ts['host_executed'],
               {'outcome': r_ts['outcome'], 'elapsed_ms': r_ts['elapsed_ms']})

        # 4. rdc_compose_deltas (Law 1 + Law 2)
        comp = client.call_tool('rdc_compose_deltas', {'preset': 'wp2_petclinic_d1_d2', 'mode': 'layer_transition'})
        record(
            'tool3_compose_deltas_law1_law2',
            comp['writes'] == ['priority', 'urgencyReason'] and comp['frame_propagated_fields'] == ['priority'],
            {
                'composed_name': comp['composed_name'],
                'writes': comp['writes'],
                'frame_propagated': comp['frame_propagated_fields'],
                'elapsed_ms': comp['elapsed_ms'],
            },
        )

        # 5a & 5b. rdc_check_commutes (Law 3)
        comm_parent = td / 'comm_parent'
        ba = td / 'branch_a'
        bb_ok = td / 'branch_b_disjoint'
        bb_rw = td / 'branch_b_rw'
        for d in (comm_parent, ba, bb_ok, bb_rw):
            d.mkdir()
            (d / 'PriorityService.java').write_text('// base\n')
            (d / 'DiscountService.java').write_text('// base\n')
            (d / 'UrgencyAuditService.java').write_text('// base\n')
        (ba / 'PriorityService.java').write_text('// agent A changed priority\n')
        (bb_ok / 'DiscountService.java').write_text('// agent B changed discount\n')
        (bb_rw / 'UrgencyAuditService.java').write_text('// agent B added urgent audit\n')

        c_ok = client.call_tool('rdc_check_commutes', {
            'parent_dir': str(comm_parent), 'branch_a_dir': str(ba), 'branch_b_dir': str(bb_ok), 'scenario': 'disjoint_commutes',
        })
        record('tool4a_check_commutes_disjoint', c_ok['status'] == 'COMMUTES_ZERO_LLM_MERGE',
               {'status': c_ok['status'], 'git_conflict': c_ok['git_text_conflict'], 'elapsed_ms': c_ok['elapsed_ms']})

        c_rw = client.call_tool('rdc_check_commutes', {
            'parent_dir': str(comm_parent), 'branch_a_dir': str(ba), 'branch_b_dir': str(bb_rw), 'scenario': 'rw_escalation_conflict',
        })
        record('tool4b_check_commutes_silent_conflict', c_rw['status'] == 'SILENT_SEMANTIC_CONFLICT_NO_GIT_CONFLICT',
               {'status': c_rw['status'], 'git_conflict': c_rw['git_text_conflict'], 'overlap': c_rw['footprint_overlap_fields']})

        # 6. rdc_quarantine_diff (Option 2B mechanical repair at 0 LLM tokens)
        q = client.call_tool('rdc_quarantine_diff', {
            'parent_dir': str(pdir), 'cand_dir': str(c_tamper),
            'allowed_paths': ['VisitPolicyService.java'], 'apply_repair': True,
        })
        record(
            'tool5_quarantine_diff_zero_tokens',
            q['unauthorized_before'] == ['pom.xml'] and q['edit_accountability_after'] is True and q['llm_tokens_used'] == 0,
            {'reverted': q['reverted_actions'], 'after_pass': q['edit_accountability_after'], 'llm_tokens': q['llm_tokens_used']},
        )

        # 7a. rdc_resolve_holes (Option A: Path 1 zero-LLM-token materialization)
        h1 = client.call_tool('rdc_resolve_holes', {
            'delta_id': 'D1_priority',
            'op': 'bind_enum_update',
            'target_class': 'VisitPolicyService',
            'approved_req': {'entity': 'VisitRecord', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'preserve_existing'},
            'java_file': str(pdir / 'VisitPolicyService.java'),
        })
        record(
            'tool6a_resolve_holes_path1_zero_llm',
            h1['path'] == 'PATH_1_ZERO_MODEL_CALLS' and h1['llm_tokens_used'] == 0,
            {'path': h1['path'], 'llm_tokens': h1['llm_tokens_used'], 'elapsed_ms': h1['elapsed_ms']},
        )

        # 7b. rdc_compose_deltas by DeltaStore reference + staleness invalidation
        store_file = td / 'mcp_delta_store.json'
        (pdir / 'VisitPriority.java').write_text('public enum VisitPriority { NORMAL, URGENT; }\n')
        client.call_tool('rdc_compose_deltas', {
            'store_path': str(store_file), 'repo_root': str(pdir),
            'register': {
                'delta_id': 'D1_priority', 'op': 'bind_enum_update',
                'bindings': {'method': 'updateVisit', 'entity': 'VisitRecord', 'enum': 'VisitPriority', 'field': 'priority', 'on_missing': 'preserve_existing'},
                'authorized_paths': ['VisitPolicyService.java'],
                'dep_rel_paths': ['VisitPriority.java', 'VisitPolicyService.java'],
                'repo_rev_sha': 'rev_A1',
            },
        })
        client.call_tool('rdc_compose_deltas', {
            'store_path': str(store_file), 'repo_root': str(pdir),
            'register': {
                'delta_id': 'D2_urgency_reason', 'op': 'bind_escalation_reason',
                'bindings': {'method': 'updateVisit', 'entity': 'VisitRecord', 'priority_field': 'priority', 'trigger_value': 'URGENT', 'reason_field': 'urgencyReason', 'preserve_row': True},
                'authorized_paths': ['VisitPolicyService.java'],
                'dep_rel_paths': ['VisitPriority.java', 'VisitPolicyService.java'],
                'repo_rev_sha': 'rev_A2',
            },
        })
        ref_comp = client.call_tool('rdc_compose_deltas', {
            'store_path': str(store_file), 'repo_root': str(pdir),
            'delta_ids': ['D1_priority', 'D2_urgency_reason'], 'mode': 'layer_transition',
        })
        record(
            'tool3b_compose_by_ref_deltastore',
            ref_comp['ok'] is True and ref_comp['status'] == 'COMPOSED_FROM_VERIFIED_REFS',
            {'status': ref_comp['status'], 'writes': ref_comp['writes'], 'propagated': ref_comp['frame_propagated_fields']},
        )

        # Mutate dependency -> DeltaStore must refuse stale reuse!
        (pdir / 'VisitPriority.java').write_text('public enum VisitPriority { NORMAL, URGENT, CRITICAL; }\n')
        stale_comp = client.call_tool('rdc_compose_deltas', {
            'store_path': str(store_file), 'repo_root': str(pdir),
            'delta_ids': ['D1_priority', 'D2_urgency_reason'], 'mode': 'layer_transition',
        })
        record(
            'tool3c_compose_by_ref_stale_drift_blocked',
            stale_comp['ok'] is False and stale_comp['status'] == 'REVALIDATION_REQUIRED',
            {'status': stale_comp['status']},
        )

        summary = {
            'server': 'rdc-mcp v3.0.0 (zero external MCP SDK dependencies; Python stdlib JSON-RPC 2.0 stdio)',
            'tools_exposed': len(tool_names),
            'total_checks': len(checks),
            'passed_checks': sum(1 for c in checks if c['pass']),
            'pass_rate_pct': round(100.0 * sum(1 for c in checks if c['pass']) / len(checks), 1),
        }
        print('\nSummary:', json.dumps(summary, indent=2))
        OUT_JSON.write_text(json.dumps({'summary': summary, 'checks': checks}, indent=2) + '\n')
        print(f'Wrote {OUT_JSON}')
    finally:
        client.close()
        shutil.rmtree(td, ignore_errors=True)


if __name__ == '__main__':
    main()
