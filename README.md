# Repository Delta Calculus (RDC) — Version 3.2

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24895312.svg)](https://doi.org/10.5281/zenodo.24895312)

**Checking Semantic Change Realization and Repository Edit Accountability**

- **Author:** Priyank Pathak (Independent Researcher)
- **ORCID:** [0009-0000-5488-7514](https://orcid.org/0009-0000-5488-7514)
- **Zenodo Concept DOI (Always latest version):** [10.5281/zenodo.24895312](https://doi.org/10.5281/zenodo.24895312)
- **Version 3.0.1 DOI (8 Dec 2026, preserved):** [10.5281/zenodo.24964012](https://doi.org/10.5281/zenodo.24964012)
- **Version 3.0.0 DOI (8 Dec 2026, preserved):** [10.5281/zenodo.24962902](https://doi.org/10.5281/zenodo.24962902)
- **Version 2.1.0 DOI (7 Dec 2026, preserved):** [10.5281/zenodo.24948151](https://doi.org/10.5281/zenodo.24948151)
- **Version 2.0.0 DOI (6 Dec 2026, preserved):** [10.5281/zenodo.24895314](https://doi.org/10.5281/zenodo.24895314)
- **Latest Main Paper (v3.2):** [Repository_Delta_Calculus_White_Paper_v3_2.pdf](./Repository_Delta_Calculus_White_Paper_v3_2.pdf) (40 pp., 4 vector figures, 0 Overfull, 0 Missing)
- **Latest Plain-English 1-to-1 Mirror (v3.2):** [Repository_Delta_Calculus_White_Paper_v3_2_ELI5.pdf](./Repository_Delta_Calculus_White_Paper_v3_2_ELI5.pdf) (25 pp., 4 vector figures, 0 Overfull, 0 Missing)
- **Preserved Prior Versions:** [v3.1 PDF](./Repository_Delta_Calculus_White_Paper_v3_1.pdf) · [v3.1 ELI5](./Repository_Delta_Calculus_White_Paper_v3_1_ELI5.pdf) · [v3.0.1 PDF](./Repository_Delta_Calculus_White_Paper_v3_0_1.pdf) · [v3.0.0 PDF](./Repository_Delta_Calculus_White_Paper_v3_0.pdf) · [v2.1 PDF](./Repository_Delta_Calculus_White_Paper_v2_1.pdf) · [v2.0 PDF](./Repository_Delta_Calculus_White_Paper_v2_0.pdf)

## Highlights in Version 3.2 (First-Class Participant Vision, Fair Regrading & Full-Checkout End-to-End Discovery)

- **First-Class Participant Vision & Counterexample-Driven Self-Repair:** RDC treats the coding agent as a first-class participant—inspecting relevant roles ($X$), proposing a behavioral change ($\Delta$), and repairing its proposal via concrete Z3 counterexamples (`existing = URGENT, input = omitted -> NORMAL`), lifting first-attempt repair from **1/4 to 4/4** (`-75.1%` tokens/repaired) under human-approved requirements.
- **v3.1.1 Audit Closure — Fair Framework-Classpath Native & `Codemod + Native` Hybrid Comparison (`stage4_heldout/regrade_exp1_framework_classpath.py`):** Adding `@org.springframework.stereotype.Service` to `javac` lifts unchanged Exp #1 Native from `45/52` to **`49/52 (94.2%, 3 semantic FAs)`** (`13/13` Sonnet, `13/13` Haiku). Against framework-aware Native, RDC (`50/52` gate-landed, `52/52` oracle pass, `0%` FA) still cuts gross tokens **`-40.8%`** (`-41.9%` tok/landed), and saves **`-16.8%` pooled (`-51.3%` on clean-host Claude)** beyond a retrospective `Codemod + Native` hybrid (`481,019` tok). Updated **Figure 3** plots all three side by side without overclaiming Claude correctness (`Haiku + RDC` matches delivery at ~34× lower USD spend than `Sonnet` Native; `Luna + RDC` dominates `Sol` Native on both correctness and tokens).
- **Fixed Public $k$-Value `DeltaStore.compose_by_ref()` & v3.2 Freeze (`stage2_java_general/typed_holes_and_store.py`, `stage5_full_checkout/FROZEN_VERIFIER_V32_MANIFEST.sha256`):** Resolves the binary `s_or` arity bug via arbitrary-$k$ `_fold_or()` + generalized `bind_escalation_reason()` (**13/13** deterministic tests + **13/13** `rdc-mcp` checks), preserves the immutable v3.1 freeze (`27/28` identical), and locks the v3.2 verifier freeze (`40dbeac9...`) prior to Experiment #4.
- **Experiment #4 — Full-Checkout End-to-End Discovery & Multi-File Patching (`stage5_full_checkout/`, `N = 96` Live Evaluations):** On unmodified **`BankingPortal-API`** (80 Java files compiled with full Maven Spring Boot + Jakarta JPA + Lombok classpath) and **`express-typescript`** (`tsc --strict` + `UserRepository` schema checks) with **zero pre-assigned routes and zero pre-stubbed accessors** across 4 models (`claude-sonnet-5-5`, `gpt-6.2-sol`, `claude-haiku-5-5`, `gpt-6-luna`):
  - **`RDC_v32_FullDiscovery`** achieves **`31/32 (96.9%)` autonomous route accuracy**, **`8/8 (100%)` live landings through fixed public 3-value `DeltaStore.compose_by_ref()`**, **`4/4` autonomous out-of-stratum abstentions (`FC_J6`)**, and **`27/28 (96.4%, 0% FA)`** in-scope landings.
  - **~89% of token savings survive full-checkout discovery:** **`-36.3%` gross vs. `Native_FullCheckout_Agent`** (`507,455` vs. `796,426`; `-40.6%` across all 8 tasks) and **`-21.3%` on clean-host Claude (`-26.8%` across non-looping `sonnet+haiku+sol`, `-48.2%` pooled) vs. `Codemod_Assisted_Native`**, with **`82.7%` of RDC tokens in metered discovery** and **`-78.2%` fewer codegen/repair tokens** (`-91.2%` Claude).
- **Mechanized Lean 4.33.1 Foundations (6 Modules, 21 Kernel-Checked Theorems, 0 `sorry`s):** `Core.lean`, `FieldFlow.lean`, `Joint.lean`, `TwoDeltaCaseStudy.lean`, `DeltaAlgebra.lean`, and `DeltaStoreRoundTrip.lean`.
- **4 Publication-Quality Vector Figures (`figures_v32/`):** Architecture & First-Class Participant Loop, Typed-Hole Dispatcher, Fair Framework-Classpath + Hybrid Two-Tier Pareto Frontier, and Full-Checkout Discovery Stacked-Bar Breakdown.

## Quick Reproduction

```bash
./reproduce_all.sh          # All 20 deterministic Lean 4 + JVM/H2 + Fuzzer + N2 + WP6 + TypeScript + MCP + Exp 3/Exp 1/Regrade/Exp 4 checks
./reproduce_all.sh --live   # Also re-runs all 7 live LLM benchmark suites (requires local CLI auth)
```

## MCP Client Integration

See [`rdc_mcp/README.md`](./rdc_mcp/README.md) for copy-paste stdio MCP config snippets for **Claude Code**, **Cursor**, and **OpenAI Codex CLI**.

## Citation

```bibtex
@techreport{pathak2026rdc,
  author      = {Pathak, Priyank},
  title       = {Repository Delta Calculus: Checking Semantic Change Realization and Repository Edit Accountability},
  version     = {3.2},
  year        = {2026},
  month       = dec,
  publisher   = {Zenodo},
  doi         = {10.5281/zenodo.24895312},
  url         = {https://doi.org/10.5281/zenodo.24895312}
}
```
