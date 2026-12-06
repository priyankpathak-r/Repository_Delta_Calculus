# Repository Delta Calculus (RDC) — Version 2.0

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24895314.svg)](https://doi.org/10.5281/zenodo.24895314)

**Checking Semantic Change Realization and Repository Edit Accountability**

- **Author:** Priyank Pathak (Independent Researcher)
- **ORCID:** [0009-0000-5488-7514](https://orcid.org/0009-0000-5488-7514)
- **DOI:** [10.5281/zenodo.24895314](https://doi.org/10.5281/zenodo.24895314)
- **Date:** 6 December 2026
- **Main Paper:** [Repository_Delta_Calculus_White_Paper_v2_0.pdf](./Repository_Delta_Calculus_White_Paper_v2_0.pdf)
- **Plain-English 1-to-1 Mirror:** [Repository_Delta_Calculus_White_Paper_v2_0_ELI5.pdf](./Repository_Delta_Calculus_White_Paper_v2_0_ELI5.pdf)

## Highlights (All 6 Decision Gates Executed)

- **Lean 4.33.1 Mechanized Soundness (`formal-realization/`):** Proves `Joint.joint_validator_sound` (0 `sorry`s, standard axioms only) composing raw-byte snapshot accountability (`Core.lean`) with polymorphic open-row `FF-IR` soundness (`FieldFlow.lean`).
- **Frozen Multi-Repo Static Verifier (`stage2_java_general/`):** OpenJDK 17 AST + independent `tree-sitter-java` CST + Z3 5.5.0 SMT + auto-frames across 3 open-source Java repos (211 files, 1,009 CST members, 40 candidates, 0 per-task edits): **20/20 valid (0.0% FP)**, **20/20 mutants (100.0% recall)** in **~112–129 ms** static latency (`host_executed=false`).
- **4-Layer Multi-File & Gate 3 Audit:** Verifies coupled `Controller -> Service -> Entity -> SQL` edits (2/2 valid, 6/6 mutants offline; **4/4 Turn-1 valid, 0% FA live across 4 models** vs. 0/4 under $G_0$), and audits 30 real historical commits (**66.7%** of app-logic commits directly covered).
- **116 Live Provider-Metered Runs Across 4 Models (`phase2_agent_benchmark/`):** `claude-sonnet-5-5`, `gpt-6-astra`, `claude-haiku-5-5`, and `gpt-6-luna`. Across 72 3-arm runs, $G_1$ reaches **95.8% valid, 0.0% false accepts** (3.4x faster than JVM PBT $G_{0.5}$), cutting net task tokens by **70.4%–83.9%** across both vendors. Lightweight `claude-haiku-5-5` + RDC reaches **6/6 (100%) valid** for **`$0.002566` total**, outperforming flagship Sonnet under $G_0$ and $G_{0.5}$.
- **Gate 5 & Gate 6:** Option 5A Surface Delta DSL cuts output tokens by **72%–86%** on frontier models & `gpt-6-luna`; realistic SaaS break-even is **23 tasks vs. $G_0$** and **48 tasks vs. $G_{0.5}$** (**8 / 18** in high-assurance teams).

## Quick Reproduction

```bash
./reproduce_all.sh          # Deterministic Lean 4 + Z3 + Multi-Repo + Economics checks
./reproduce_all.sh --live   # Also re-runs live LLM benchmarks (requires CLI auth)
```

## Citation

```bibtex
@techreport{pathak2026rdc,
  author      = {Pathak, Priyank},
  title       = {Repository Delta Calculus: Checking Semantic Change Realization and Repository Edit Accountability},
  version     = {2.0.0},
  year        = {2026},
  month       = dec,
  publisher   = {Zenodo},
  doi         = {10.5281/zenodo.24895314},
  url         = {https://doi.org/10.5281/zenodo.24895314}
}
```
