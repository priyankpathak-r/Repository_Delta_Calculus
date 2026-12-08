# `rdc-mcp` — Zero-Dependency MCP Server for Repository Delta Calculus (v3.0)

`rdc-mcp` exposes the **Repository Delta Calculus (RDC)** verification, algebraic composition, commutativity, and mechanical quarantine engines directly to coding agents (**Claude Code**, **Cursor**, **OpenAI Codex CLI**, and any MCP-compatible IDE) over standard **MCP JSON-RPC 2.0 stdio**.

- **Zero external MCP SDK dependencies:** Uses only Python's standard library (`sys`, `json`, `shutil`, `pathlib`, `time`) for protocol transport.
- **Zero execution of untrusted repository code (`host_executed = false`):** Every check runs statically over raw bytes, CST/AST spans, FF-IR v2, and Z3 5.5.0.
- **Zero API keys required:** Runs 100% locally.

## Exposed Tools (6)

| Tool | RDC Mechanism | Purpose |
|---|---|---|
| `rdc_role_projection` | `frame_synth.py` + `spec_table.py` | Scans Java/SQL repository frames ($F_{\mathrm{repo}}$, $F_{\mathrm{row}}(\rho)$) and emits a Z3-synthesized stakeholder boundary table. |
| `rdc_verify_diff` | $V_{\mathrm{raw}} \to V_{\mathrm{group}} \to V_{\mathrm{roles}} \to V_{\mathrm{sem}}$ (Z3) | Statically verifies Java or TypeScript diffs against behavioral & edit-accountability contracts with counterexample witnesses. |
| `rdc_compose_deltas` | Law 1 + Law 2 (`delta_algebra.py` + `DeltaStore`) | Composes revision-bound accepted delta records by reference (`delta_ids` + SHA-256 staleness guard) with inductive frame propagation. |
| `rdc_resolve_holes` | Typed-Hole 3-Tier Dispatch (`typed_holes_and_store.py`) | Derives uniquely determined bindings from repo CST + approved spec: Path 1 (`0` LLM tokens), Path 2 (unresolved holes only), or Path 3 (local edit). |
| `rdc_check_commutes` | Law 3 (`delta_algebra.py`) | Certifies zero-LLM concurrent multi-agent merges (`UNSAT`) or catches silent semantic conflicts despite `0` git text conflicts. |
| `rdc_quarantine_diff` | Option 2B mechanical quarantine | Identifies and reverts unauthorized edits outside `allowed_paths` at `0` LLM tokens. |

## Client Configuration Snippets

### Claude Code (`~/.claude.json` or `.mcp.json`)
```json
{
  "mcpServers": {
    "rdc": {
      "command": "/Users/priyankpathak/mcse/.venv/bin/python",
      "args": ["/Users/priyankpathak/mcse/output/pdf/rdc_mcp/server.py"]
    }
  }
}
```

### Cursor (`.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "rdc": {
      "command": "/Users/priyankpathak/mcse/.venv/bin/python",
      "args": ["/Users/priyankpathak/mcse/output/pdf/rdc_mcp/server.py"]
    }
  }
}
```

### OpenAI Codex CLI (`~/.codex/config.toml`)
```toml
[mcp_servers.rdc]
command = "/Users/priyankpathak/mcse/.venv/bin/python"
args = ["/Users/priyankpathak/mcse/output/pdf/rdc_mcp/server.py"]
```

## Integration Verification
```bash
/Users/priyankpathak/mcse/.venv/bin/python /Users/priyankpathak/mcse/output/pdf/rdc_mcp/test_mcp_server.py
```
