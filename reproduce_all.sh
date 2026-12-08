#!/usr/bin/env bash
# Repository Delta Calculus (RDC) v3.0 — One-Command Artifact Reproduction Script
# Usage:
#   ./reproduce_all.sh          # Reproduces all 16 deterministic proofs & offline benchmarks (~45s)
#   ./reproduce_all.sh --live   # Also re-runs live Claude Sonnet + Codex LLM benchmarks (requires auth)
set -euo pipefail

export PATH="/Users/priyankpathak/.volta/bin:$PATH"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${RDC_PYTHON:-/Users/priyankpathak/mcse/.venv/bin/python}"
LAKE="${LAKE_BIN:-/Users/priyankpathak/.elan/bin/lake}"

echo "=================================================================="
echo " Repository Delta Calculus (RDC) v3.0 — Artifact Reproduction"
echo "=================================================================="

echo ""
echo "[1/16] Lean 4.33.1 Mechanized Proofs & Axiom Audit (formal-realization/ incl. TwoDeltaCaseStudy & DeltaAlgebra)"
(cd "$ROOT/formal-realization" && "$LAKE" build && "$LAKE" env lean Audit.lean)

echo ""
echo "[2/16] Python Reference Oracle & Gate Simulator (rdc_v14_artifacts/reference_model.py)"
"$PY" "$ROOT/rdc_v14_artifacts/reference_model.py"

echo ""
echo "[3/16] Phase 1 Frozen Multi-Repo Java Verifier (3 repos, 43 candidates, 0 per-task edits)"
javac "$ROOT/stage2_java_general/JavaAstExtractor.java"
"$PY" "$ROOT/stage2_java_general/run_m5_benchmark.py"

echo ""
echo "[4/16] WP1 — Independent Compiled JVM + Raw-Byte Snapshot Diff Oracle (43/43 audit)"
"$PY" "$ROOT/stage2_java_general/independent_jvm_oracle.py"

echo ""
echo "[5/16] WP2 — Real Two-Change Sequential Case Study (spring-petclinic + H2 JDBC, 3 verdicts)"
"$PY" "$ROOT/stage2_java_general/two_delta_case_study.py"

echo ""
echo "[6/16] WP5a — Pure-Checker Comparison (43 Identical Snapshots) & Deterministic Codemod Baseline"
"$PY" "$ROOT/stage2_java_general/wp5_controlled_checker_benchmark.py"

echo ""
echo "[7/16] Milestone C — 4-Layer Multi-File Verifier (Controller -> Service -> Entity -> SQL)"
"$PY" "$ROOT/stage2_java_general/multifile_verifier.py"

echo ""
echo "[8/16] Batch A1 — Executable Delta Algebra (compose_deltas + Live Law 3 Semantic Merge Detector)"
"$PY" "$ROOT/stage2_java_general/delta_algebra.py"

echo ""
echo "[9/16] Batch A3 — 500-Program Automated Differential Fuzzer vs. Compiled OpenJDK 17"
"$PY" "$ROOT/stage2_java_general/differential_fuzzer.py"

echo ""
echo "[10/16] Batch B1 — Level N2 Expressiveness Benchmark (FSM + Collection Frames + Spring Repo Summaries)"
"$PY" "$ROOT/stage2_java_general/n2_stratum_benchmark.py"

echo ""
echo "[11/16] Batch B2 (WP6) — Real-World Held-Out 20-Commit GitHub Funnel Study (Stage A + Stage B)"
"$PY" "$ROOT/stage2_java_general/wp6_real_commits_study.py"

echo ""
echo "[12/16] Milestone C — Prospective 30-Commit Real-Repo Gate 3 Heuristic Scope Screen"
"$PY" "$ROOT/stage2_java_general/audit_30_real_commits.py"

echo ""
echo "[13/16] Milestone D — Gate 6 Total Economics & Break-Even Sensitivity Model (incl. WP6 Measured Authoring)"
"$PY" "$ROOT/phase2_agent_benchmark/compute_gate6_economics.py"

echo ""
echo "[14/16] Batch C1 — TypeScript/TSX Verifier (bulletproof-react, 16 candidates, unmodified Z3 core)"
"$PY" "$ROOT/stage3_typescript/ts_verifier.py"

echo ""
echo "[15/16] Option A — Typed-Hole 3-Tier Dispatch & Revision-Bound DeltaStore (0-LLM Path 1 + Staleness Guard)"
"$PY" "$ROOT/stage2_java_general/typed_holes_and_store.py"

echo ""
echo "[16/16] Batch C2 — Zero-Dependency rdc-mcp Server Stdio JSON-RPC 2.0 Integration Suite (6 tools, 13 checks)"
"$PY" "$ROOT/rdc_mcp/test_mcp_server.py"

if [[ "${1:-}" == "--live" ]]; then
  echo ""
  echo "[LIVE 1/5] Phase 2 Live 3-Arm (G0 vs G0.5 vs G1) + CEGIS + Option 2B Quarantine"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_phase2_ab_benchmark.py"

  echo ""
  echo "[LIVE 2/5] Phase 2 Live Matched-Spec G0.5 Ablation"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_matched_spec_ablation.py"

  echo ""
  echo "[LIVE 3/5] Milestone D — Gate 5 Live Thesis B Interface Ablation (Clean Option 5A vs 5C)"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_gate5_interface_ablation.py"

  echo ""
  echo "[LIVE 4/5] Option A — Live CEGIS Witness Replay, 3-Ticket Sequential Reuse & Host-Floor Probe"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_option_a_token_experiments.py"

  echo ""
  echo "[LIVE 5/5] Lightweight-Tier v3.0 Full 36-Run 3-Arm + Clean Option 5A (Haiku 5.5 + GPT-6 Luna)"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_lightweight_3arm_v30.py"
fi

echo ""
echo "=================================================================="
echo " ALL 16 RDC v3.0 ARTIFACT STAGES REPRODUCED SUCCESSFULLY!"
echo "=================================================================="
