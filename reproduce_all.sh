#!/usr/bin/env bash
# Repository Delta Calculus (RDC) v3.3 — One-Command Artifact Reproduction Script
# Usage:
#   ./reproduce_all.sh          # Reproduces all 21 deterministic proofs & offline benchmarks (~80s)
#   ./reproduce_all.sh --live   # Also re-runs live Claude + Codex LLM benchmarks (requires auth)
set -euo pipefail

export PATH="/Users/priyankpathak/.volta/bin:$PATH"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${RDC_PYTHON:-/Users/priyankpathak/mcse/.venv/bin/python}"
LAKE="${LAKE_BIN:-/Users/priyankpathak/.elan/bin/lake}"

echo "=================================================================="
echo " Repository Delta Calculus (RDC) v3.3 — Artifact Reproduction"
echo "=================================================================="

echo ""
echo "[1/21] Lean 4.33.1 Mechanized Proofs & Axiom Audit (21 theorems incl. DeltaStoreRoundTrip)"
(cd "$ROOT/formal-realization" && "$LAKE" build && "$LAKE" env lean Audit.lean)

echo ""
echo "[2/21] Python Reference Oracle & Gate Simulator (rdc_v14_artifacts/reference_model.py)"
"$PY" "$ROOT/rdc_v14_artifacts/reference_model.py"

echo ""
echo "[3/21] Phase 1 Frozen Multi-Repo Java Verifier (3 repos, 43 candidates, 0 per-task edits)"
javac "$ROOT/stage2_java_general/JavaAstExtractor.java"
"$PY" "$ROOT/stage2_java_general/run_m5_benchmark.py"

echo ""
echo "[4/21] WP1 — Independent Compiled JVM + Raw-Byte Snapshot Diff Oracle (43/43 audit)"
"$PY" "$ROOT/stage2_java_general/independent_jvm_oracle.py"

echo ""
echo "[5/21] WP2 — Real Two-Change Sequential Case Study (spring-petclinic + H2 JDBC, 3 verdicts)"
"$PY" "$ROOT/stage2_java_general/two_delta_case_study.py"

echo ""
echo "[6/21] WP5a — Pure-Checker Comparison (43 Identical Snapshots) & Deterministic Codemod Baseline"
"$PY" "$ROOT/stage2_java_general/wp5_controlled_checker_benchmark.py"

echo ""
echo "[7/21] Milestone C — 4-Layer Multi-File Verifier (Controller -> Service -> Entity -> SQL)"
"$PY" "$ROOT/stage2_java_general/multifile_verifier.py"

echo ""
echo "[8/21] Batch A1 — Executable Delta Algebra (compose_deltas + Live Law 3 Semantic Merge Detector)"
"$PY" "$ROOT/stage2_java_general/delta_algebra.py"

echo ""
echo "[9/21] Batch A3 — 500-Program Automated Differential Fuzzer vs. Compiled OpenJDK 17"
"$PY" "$ROOT/stage2_java_general/differential_fuzzer.py"

echo ""
echo "[10/21] Batch B1 — Level N2 Expressiveness Benchmark (FSM + Collection Frames + Spring Repo Summaries)"
"$PY" "$ROOT/stage2_java_general/n2_stratum_benchmark.py"

echo ""
echo "[11/21] Batch B2 (WP6) — Training-Repo 20-Commit Funnel Study (Stage A + Stage B + Pre-Freeze Stage C)"
"$PY" "$ROOT/stage2_java_general/wp6_real_commits_study.py"

echo ""
echo "[12/21] Milestone C — Prospective 30-Commit Real-Repo Gate 3 Heuristic Scope Screen"
"$PY" "$ROOT/stage2_java_general/audit_30_real_commits.py"

echo ""
echo "[13/21] Milestone D — Gate 6 Total Economics & Break-Even Model (incl. Real Wall-Clock Stopwatch)"
"$PY" "$ROOT/phase2_agent_benchmark/compute_gate6_economics.py"

echo ""
echo "[14/21] Batch C1 — TypeScript/TSX Verifier (bulletproof-react, 16 candidates, unmodified Z3 core)"
"$PY" "$ROOT/stage3_typescript/ts_verifier.py"

echo ""
echo "[15/21] Option A — Typed-Hole 3-Tier Dispatch & Public k-Value DeltaStore (13/13 incl. 3-Val compose_by_ref)"
"$PY" "$ROOT/stage2_java_general/typed_holes_and_store.py"

echo ""
echo "[16/21] Batch C2 — Zero-Dependency rdc-mcp Server Stdio JSON-RPC 2.0 Integration Suite (6 tools, 13 checks)"
"$PY" "$ROOT/rdc_mcp/test_mcp_server.py"

echo ""
echo "[17/21] v3.1 Exp #3 — Historical v3.1 Freeze Audit & Held-Out 20-Commit Study (BankingPortal + alovoa)"
"$PY" "$ROOT/stage4_heldout/freeze_verifier.py" --verify
"$PY" "$ROOT/stage4_heldout/run_exp3_heldout_commits.py"

echo ""
echo "[18/21] v3.1 Exp #1 — 26-Case Frozen Verifier / Compiled Oracle Self-Test"
"$PY" "$ROOT/stage4_heldout/exp1_oracles_and_verifiers.py"

echo ""
echo "[19/21] v3.1.1 Audit — Deterministic Framework-Classpath Native Regrader & Codemod+Native Hybrid"
"$PY" "$ROOT/stage4_heldout/regrade_exp1_framework_classpath.py"

echo ""
echo "[20/21] v3.2 Exp #4 — v3.2 Verifier Freeze, 14-Check Full-Checkout Oracle & Public DeltaStore Self-Test + 4 Vector Figures"
"$PY" "$ROOT/stage5_full_checkout/freeze_verifier_v32.py" --verify
"$PY" "$ROOT/stage5_full_checkout/preregister_v32.py" --verify
"$PY" "$ROOT/stage5_full_checkout/full_checkout_oracles.py"
"$PY" "$ROOT/stage5_full_checkout/generate_v32_figures.py"

echo ""
echo "[21/21] v3.3 Audit — Exp #4 Authority-Separation & Within-File Complement-Span Audit (21/21 replays + 11/11 rejections)"
"$PY" "$ROOT/stage5_full_checkout/audit_exp4_authority_and_spans.py"

if [[ "${1:-}" == "--live" ]]; then
  echo ""
  echo "[LIVE 1/7] Phase 2 Live 3-Arm (G0 vs G0.5 vs G1) + CEGIS + Option 2B Quarantine"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_phase2_ab_benchmark.py"

  echo ""
  echo "[LIVE 2/7] Phase 2 Live Matched-Spec G0.5 Ablation"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_matched_spec_ablation.py"

  echo ""
  echo "[LIVE 3/7] Milestone D — Gate 5 Live Thesis B Interface Ablation (Clean Option 5A vs 5C)"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_gate5_interface_ablation.py"

  echo ""
  echo "[LIVE 4/7] Option A — Live CEGIS Witness Replay, 3-Ticket Sequential Reuse & Host-Floor Probe"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_option_a_token_experiments.py"

  echo ""
  echo "[LIVE 5/7] Lightweight-Tier v3.0 Full 36-Run 3-Arm + Clean Option 5A (Haiku 5.5 + GPT-6 Luna)"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_lightweight_3arm_v30.py"

  echo ""
  echo "[LIVE 6/7] v3.1 Exp #1 — Frozen Unseen 3-Way Study Across Both Tiers (Sonnet/Sol + Haiku/Luna)"
  "$PY" -u "$ROOT/stage4_heldout/run_exp1_unseen_sequences.py" --models sonnet,haiku
  "$PY" -u "$ROOT/stage4_heldout/run_exp1_unseen_sequences.py" --models sol,luna
  "$PY" -u "$ROOT/stage4_heldout/run_exp1_unseen_sequences.py" --merge

  echo ""
  echo "[LIVE 7/7] v3.2 Exp #4 — Full-Checkout Discovery & Multi-File Patching Across Both Tiers (Sonnet/Haiku + Sol/Luna)"
  "$PY" -u "$ROOT/stage5_full_checkout/run_exp4_full_checkout.py" --models sonnet,haiku
  "$PY" -u "$ROOT/stage5_full_checkout/run_exp4_full_checkout.py" --models sol,luna
  "$PY" -u "$ROOT/stage5_full_checkout/run_exp4_full_checkout.py" --merge
fi

echo ""
echo "=================================================================="
echo " ALL 21 RDC v3.3 ARTIFACT STAGES REPRODUCED SUCCESSFULLY!"
echo "=================================================================="
