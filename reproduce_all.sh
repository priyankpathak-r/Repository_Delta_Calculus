#!/usr/bin/env bash
# Repository Delta Calculus (RDC) — One-Command Artifact Reproduction Script
# Usage:
#   ./reproduce_all.sh          # Reproduces all deterministic proofs & offline benchmarks (~30s)
#   ./reproduce_all.sh --live   # Also re-runs live Claude Sonnet + Codex LLM benchmarks (requires auth)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${RDC_PYTHON:-/Users/priyankpathak/mcse/.venv/bin/python}"
LAKE="${LAKE_BIN:-/Users/priyankpathak/.elan/bin/lake}"

echo "=================================================================="
echo " Repository Delta Calculus (RDC) v2.0 — Artifact Reproduction"
echo "=================================================================="

echo ""
echo "[1/6] Lean 4.33.1 Mechanized Proofs & Axiom Audit (formal-realization/)"
(cd "$ROOT/formal-realization" && "$LAKE" build && "$LAKE" env lean Audit.lean)

echo ""
echo "[2/6] Python Reference Oracle & Gate Simulator (rdc_v14_artifacts/reference_model.py)"
"$PY" "$ROOT/rdc_v14_artifacts/reference_model.py"

echo ""
echo "[3/6] Phase 1 Frozen Multi-Repo Java Verifier (3 repos, 40 candidates, 0 per-task edits)"
javac "$ROOT/stage2_java_general/JavaAstExtractor.java"
"$PY" "$ROOT/stage2_java_general/run_m5_benchmark.py"

echo ""
echo "[4/6] Milestone C — 4-Layer Multi-File Verifier (Controller -> Service -> Entity -> SQL)"
"$PY" "$ROOT/stage2_java_general/multifile_verifier.py"

echo ""
echo "[5/6] Milestone C — Prospective 30-Commit Real-Repo Gate 3 Coverage Audit"
"$PY" "$ROOT/stage2_java_general/audit_30_real_commits.py"

echo ""
echo "[6/6] Milestone D — Gate 6 Total Economics & Break-Even Calculator"
"$PY" "$ROOT/phase2_agent_benchmark/compute_gate6_economics.py"

if [[ "${1:-}" == "--live" ]]; then
  echo ""
  echo "[LIVE 1/3] Phase 2 Live 3-Arm (G0 vs G0.5 vs G1) + CEGIS + Option 2B Quarantine"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_phase2_ab_benchmark.py"

  echo ""
  echo "[LIVE 2/3] Phase 2 Live Matched-Spec G0.5 Ablation"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_matched_spec_ablation.py"

  echo ""
  echo "[LIVE 3/3] Milestone D — Gate 5 Live Thesis B Interface Ablation (Option 5A vs 5C)"
  "$PY" -u "$ROOT/phase2_agent_benchmark/run_gate5_interface_ablation.py"
fi

echo ""
echo "=================================================================="
echo " ALL REQUESTED RDC ARTIFACTS REPRODUCED SUCCESSFULLY!"
echo "=================================================================="
