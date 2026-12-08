# Repository Delta Calculus (RDC) — Version 3.1

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24895312.svg)](https://doi.org/10.5281/zenodo.24895312)

**Checking Semantic Change Realization and Repository Edit Accountability**

- **Author:** Priyank Pathak (Independent Researcher)
- **ORCID:** [0009-0000-5488-7514](https://orcid.org/0009-0000-5488-7514)
- **Zenodo Concept DOI (Always latest version):** [10.5281/zenodo.24895312](https://doi.org/10.5281/zenodo.24895312)
- **Version 3.0.1 DOI (8 Dec 2026, preserved):** [10.5281/zenodo.24964012](https://doi.org/10.5281/zenodo.24964012)
- **Version 3.0.0 DOI (8 Dec 2026, preserved):** [10.5281/zenodo.24962902](https://doi.org/10.5281/zenodo.24962902)
- **Version 2.1.0 DOI (7 Dec 2026, preserved):** [10.5281/zenodo.24948151](https://doi.org/10.5281/zenodo.24948151)
- **Version 2.0.0 DOI (6 Dec 2026, preserved):** [10.5281/zenodo.24895314](https://doi.org/10.5281/zenodo.24895314)
- **Latest Main Paper (v3.1):** [Repository_Delta_Calculus_White_Paper_v3_1.pdf](./Repository_Delta_Calculus_White_Paper_v3_1.pdf) (37 pp., 3 vector figures, 0 Overfull, 0 Missing)
- **Latest Plain-English 1-to-1 Mirror (v3.1):** [Repository_Delta_Calculus_White_Paper_v3_1_ELI5.pdf](./Repository_Delta_Calculus_White_Paper_v3_1_ELI5.pdf) (24 pp., 3 vector figures, 0 Overfull, 0 Missing)
- **Preserved Prior Versions:** [v3.0.1 PDF](./Repository_Delta_Calculus_White_Paper_v3_0_1.pdf) · [v3.0.1 ELI5](./Repository_Delta_Calculus_White_Paper_v3_0_1_ELI5.pdf) · [v3.0.0 PDF](./Repository_Delta_Calculus_White_Paper_v3_0.pdf) · [v2.1 PDF](./Repository_Delta_Calculus_White_Paper_v2_1.pdf) · [v2.0 PDF](./Repository_Delta_Calculus_White_Paper_v2_0.pdf)

## Highlights in Version 3.1 (Cryptographically Frozen Held-Out Generalization & Two-Tier Pareto Study)

- **Anti-Hindsight Cryptographic Verifier Freeze & Blinded Pre-Registration (`stage4_heldout/`):** Locked all **28 verifier and Lean proof files** (`FROZEN_VERIFIER_MANIFEST.sha256: 142a697091d44a35...`) *before* cloning **3 completely unseen open-source repositories** (`abhi9720/BankingPortal-API`, `Alovoa/alovoa`, `edwinhern/express-typescript`), and SHA-256 pre-registered (`PREREGISTRATION.sha256: fdfff2b3a8e5a67f...`) **20 consecutive non-merge Java commits** + **15 coupled sequential tickets** *before* viewing a single diff.
- **Experiment #3 — Byte-Frozen Held-Out 20-Commit Generalization (`0` New Operators):** On real `git show` snapshots of 20 consecutive unseen Java commits (`4` infra, `16` genuine app-logic), the byte-frozen verifier immediately proved **`8/16 (50.0%)` genuine unseen app-logic commits** end-to-end (`5/7` `BankingPortal-API`, `3/9` `alovoa`; **`8/8` real accepted, `8/8` pre-fix parent bugs caught with Z3/CST witnesses, `8/8` `pom.xml` tampers rejected**; `47.5–90.0 ms` static latency; **real wall-clock stopwatch `1.51 min`/contract** $\implies$ Gate 6 `wp6_stopwatch` $n_{\text{break-even}} = 23$ vs. $G_0$, `49` vs. $G_{0.5}$)—up from `0/12 (0.0%)` in v3.0 Stage A.
- **Experiment #1 — Frozen 3-Way Unseen Multi-Ticket Study Across Both Model Tiers (`N = 60` Live Runs):** Comparing (1) Aider-style AST/CST **`Native_RepoMap_Agent`**, (2) **`Deterministic_Codemod`**, and (3) **`RDC_v31_Full`** across **4 live models (`claude-sonnet-5-5`, `gpt-6.2-sol`, `claude-haiku-5-5`, `gpt-6-luna`)** on 15 unseen coupled tickets (all graded by independent compiled `javac`+`java` or `tsc`+`node` with hidden `__hiddenRhoSentinel`):
  - **`RDC_v31_Full`** landed **`50/52 (96.2%)`** in-stratum changes (`52/52` compiled+passed, **`0/52 = 0.0%` false accepts**) at **`-40.8%` gross tokens and `-46.7%` tokens per landed change (`8,005` vs. `15,016`)** vs. `Native_RepoMap_Agent` (`45/52 = 86.5%`, `7/52 = 13.5%` false accepts including live `S2_T2` literal-reset frame clobbers), while `Deterministic_Codemod` covered `16/52 (30.8%)` at `0` tokens and `8/60 (13.3%)` external Redis tickets honestly routed to `UNSUPPORTED`.
  - **Two-Tier Pareto Dominance:** Lightweight **`claude-haiku-5-5 + RDC`** (`92.3%`, `0%` FA, `$0.0063`, `1,842` tok/landed) beat frontier **`claude-sonnet-5-5` Native** (`84.6%`, `15.4%` FA, `$0.2161`) at **34$\times$ lower USD cost**, and **`gpt-6-luna + RDC`** (`100.0%`, `0%` FA, `13,114` tok/landed) beat **`gpt-6.2-sol` Native** (`84.6%`, `15.4%` FA, `26,141` tok/landed) at **`-49.8%` tokens/landed**.
- **Mechanized Lean 4.33.1 Foundations (6 Modules, 21 Kernel-Checked Theorems, 0 `sorry`s):** Adds **`Realization/DeltaStoreRoundTrip.lean`** proving `decode_encode_semantic_roundtrip` and `composed_ticket2_roundtrip_sound` (0 axioms!), `enum_delta_frame_sound`, and `omission_policies_semantically_distinct` alongside `Core.lean`, `FieldFlow.lean`, `Joint.lean`, `TwoDeltaCaseStudy.lean`, and `DeltaAlgebra.lean`.
- **3 Publication-Quality Vector Figures (`figures_v31/`):** System Architecture + `rdc-mcp`, Typed-Hole 3-Tier Execution Dispatcher, and Two-Tier Empirical Pareto Frontier.

## Quick Reproduction

```bash
./reproduce_all.sh          # All 18 deterministic Lean 4 + JVM/H2 + Fuzzer + N2 + WP6 + TypeScript + MCP + Exp 3/Exp 1 checks
./reproduce_all.sh --live   # Also re-runs all 6 live LLM benchmark suites (requires local CLI auth)
```

## MCP Client Integration

See [`rdc_mcp/README.md`](./rdc_mcp/README.md) for copy-paste stdio MCP config snippets for **Claude Code**, **Cursor**, and **OpenAI Codex CLI**.

## Citation

```bibtex
@techreport{pathak2026rdc,
  author      = {Pathak, Priyank},
  title       = {Repository Delta Calculus: Checking Semantic Change Realization and Repository Edit Accountability},
  version     = {3.1},
  year        = {2026},
  month       = dec,
  publisher   = {Zenodo},
  doi         = {10.5281/zenodo.24895312},
  url         = {https://doi.org/10.5281/zenodo.24895312}
}
```
