# Repository Delta Calculus (RDC) — Version 2.1

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24895312.svg)](https://doi.org/10.5281/zenodo.24895312)

**Checking Semantic Change Realization and Repository Edit Accountability**

- **Author:** Priyank Pathak (Independent Researcher)
- **ORCID:** [0009-0000-5488-7514](https://orcid.org/0009-0000-5488-7514)
- **Zenodo Concept DOI (Always latest version):** [10.5281/zenodo.24895312](https://doi.org/10.5281/zenodo.24895312)
- **Version 2.1 DOI (7 Dec 2026):** [10.5281/zenodo.24948151](https://doi.org/10.5281/zenodo.24948151)
- **Version 2.0.0 DOI (6 Dec 2026, preserved baseline):** [10.5281/zenodo.24895314](https://doi.org/10.5281/zenodo.24895314)
- **Latest Main Paper (v2.1):** [Repository_Delta_Calculus_White_Paper_v2_1.pdf](./Repository_Delta_Calculus_White_Paper_v2_1.pdf)
- **Latest Plain-English 1-to-1 Mirror (v2.1):** [Repository_Delta_Calculus_White_Paper_v2_1_ELI5.pdf](./Repository_Delta_Calculus_White_Paper_v2_1_ELI5.pdf)
- **Preserved v2.0 Baseline:** [v2.0 PDF](./Repository_Delta_Calculus_White_Paper_v2_0.pdf) · [v2.0 ELI5 PDF](./Repository_Delta_Calculus_White_Paper_v2_0_ELI5.pdf)

## Highlights in Version 2.1 (Independent 3-Verdict Audit + Two-Change Case Study)

- **Independent 3-Verdict Differential Audit (WP1):** Replaces all self-judging with three independent verdicts per candidate — RDC static verdict (`host_executed=false`), independent compiled JVM + hidden open-row sentinel oracle (`independent_jvm_oracle.py`), and independent raw-byte snapshot diff oracle. Auditing v2.0 exposed and closed three real Java-to-`FF-IR` soundness gaps: Java 17 unguarded `switch (null)` NPE, nested shadow types (`V_roles_shadow_type`), and `raw == null` vs. blank-string enum collapsing. Frozen Phase 1 achieves **43/43 (100.0%) exact 3-verdict agreement** (**20/20 valid controls, 23/23 mutants caught, 0.0% independent false accepts** in **112.0 ms**).
- **Real, Buildable Two-Change Sequential Case Study (WP2, `two_delta_case_study.py`):** Executes $\Delta_1 ; \Delta_2$ on pinned `spring-projects/spring-petclinic` (`6b2ad3e4`) with real H2 JDBC (`h2-2.5.252.jar`) Create → `INSERT` → `SELECT` reload → Update → `UPDATE` → `SELECT` reload — proving the decisive *already-urgent + omitted priority* transition (`7/7 = 100.0%` exact 3-verdict agreement, `0.9–132.6 ms` static).
- **Lean 4.33.1 Mechanized Two-Change AST Fragment Proof (WP3, `formal-realization/Realization/TwoDeltaCaseStudy.lean`):** Builds with **0 errors, 0 warnings, 0 `sorry`s**, standard axioms only (`[propext, Quot.sound]` / none), proving `validateTwoDeltaAST_sound`, `already_urgent_omitted_never_demands_reason`, `valid_idioms_accepted`, `all_six_mutants_rejected`, and `joint_two_delta_sound` alongside `Joint.joint_validator_sound` with an explicit trusted boundary.
- **Controlled Pure-Checker Comparison & Deterministic Codemod (WP5a, `wp5_controlled_checker_benchmark.py`):** On **43 identical candidate snapshots**, realistic $G_{0.5}$ (JVM contract PBT + `tree-sitter` span) hits **73.9% defect recall** (`6` open-row $\rho$ false accepts at `230.1 ms`, `host_executed=true`), whereas **$G_1$ hits 100.0% recall (`0` false accepts, `0` false positives at `116.4 ms`, `host_executed=false`)**. A deterministic template codemod hits `6/6` at `0` LLM tokens (`0.006 ms`) on rigid recurring templates.
- **Simultaneous Live Independently JVM-Graded Matched-Spec Comparison (WP5b, `run_matched_spec_ablation.py`):** Across 24 live runs (`claude-sonnet-5-5` + `gpt-6-astra`, `final_code` persisted), **`G1_rdc_v21` achieves `0/12 (0.0%)` independent false accepts** vs. `1/12 (8.3%)` on `G0.5_matched_spec` at **3.4x faster static speed (`113.4 ms` vs. `388.3 ms`)** with `1/12` conservative safe rejection (`petclinic_T3`), cleanly attributing per-turn token savings to RDC's Role Projection + 3-row boundary spec.

## Quick Reproduction

```bash
./reproduce_all.sh          # All 9 deterministic Lean 4 + JVM/H2 Oracle + WP1/WP2/WP5a + Economics checks
./reproduce_all.sh --live   # Also re-runs live LLM benchmarks (requires local CLI auth)
```

## Citation

```bibtex
@techreport{pathak2026rdc,
  author      = {Pathak, Priyank},
  title       = {Repository Delta Calculus: Checking Semantic Change Realization and Repository Edit Accountability},
  version     = {2.1.0},
  year        = {2026},
  month       = dec,
  publisher   = {Zenodo},
  doi         = {10.5281/zenodo.24948151},
  url         = {https://doi.org/10.5281/zenodo.24895312}
}
```
