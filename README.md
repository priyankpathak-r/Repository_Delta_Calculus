# Repository Delta Calculus (RDC) — Version 3.0.1

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24895312.svg)](https://doi.org/10.5281/zenodo.24895312)

**Checking Semantic Change Realization and Repository Edit Accountability**

- **Author:** Priyank Pathak (Independent Researcher)
- **ORCID:** [0009-0000-5488-7514](https://orcid.org/0009-0000-5488-7514)
- **Zenodo Concept DOI (Always latest version):** [10.5281/zenodo.24895312](https://doi.org/10.5281/zenodo.24895312)
- **Version 3.0.1 DOI (8 Dec 2026):** [10.5281/zenodo.24964012](https://doi.org/10.5281/zenodo.24964012)
- **Version 3.0.0 DOI (8 Dec 2026, preserved):** [10.5281/zenodo.24962902](https://doi.org/10.5281/zenodo.24962902)
- **Version 2.1.0 DOI (7 Dec 2026, preserved):** [10.5281/zenodo.24948151](https://doi.org/10.5281/zenodo.24948151)
- **Version 2.0.0 DOI (6 Dec 2026, preserved):** [10.5281/zenodo.24895314](https://doi.org/10.5281/zenodo.24895314)
- **Latest Main Paper (v3.0.1):** [Repository_Delta_Calculus_White_Paper_v3_0_1.pdf](./Repository_Delta_Calculus_White_Paper_v3_0_1.pdf)
- **Latest Plain-English 1-to-1 Mirror (v3.0.1):** [Repository_Delta_Calculus_White_Paper_v3_0_1_ELI5.pdf](./Repository_Delta_Calculus_White_Paper_v3_0_1_ELI5.pdf)
- **Preserved Prior Versions:** [v3.0.0 PDF](./Repository_Delta_Calculus_White_Paper_v3_0.pdf) · [v3.0.0 ELI5](./Repository_Delta_Calculus_White_Paper_v3_0_ELI5.pdf) · [v2.1 PDF](./Repository_Delta_Calculus_White_Paper_v2_1.pdf) · [v2.0 PDF](./Repository_Delta_Calculus_White_Paper_v2_0.pdf)

## Highlights in Version 3.0.1 (Round-Trip `DeltaStore` & Audit Hardening)

- **Semantic Round-Trip Preservation in `DeltaStore` (`typed_holes_and_store.py`, `10/10` checks):** Fixes a v3.0.0 bug where `contract_from_record()` ignored non-`preserve_existing` omission fallbacks; reloading any saved record now faithfully preserves `preserve_existing`, explicit enum literals (`NORMAL`, `ACTIVE`), RBAC guards, numeric bounds, and Ticket-2 composition against both reloaded Ticket-1 policies, with SHA-256 staleness rejection on 1-byte dependency drift.
- **All 3 Law 3 Scenarios Genuinely Compiled & Executed on OpenJDK 17 (`delta_algebra.py`):** Replaces the arithmetic note on Scenario 3 (`S3_write_write_cap_conflict`) with genuine `javac` + `java ConflictCheck3` execution confirming the Z3 divergence witness.
- **Tightened Evidence Labels & Crisp Publication Abstract (~420 words, cut >50% from v3.0.0):** Clearly distinguishes WP6's **measured `8.0`-LOC contract size** from its **author-estimated `2.25 min` authoring time (`wp6_estimated`)**; headlines lightweight **gate-accepted, JVM-valid efficiency (`11/12` landed vs. `4/12` on $G_0$, `16,839` vs. `44,959` tok/landed = `-62.5%`, `0` FA, `+3.0%` gross tokens)**; and explicitly disaggregates the `52.0%` follow-up savings into **T2 reference reuse (`-6.4%`, `2/2` vs. `1/2` valid)** and **T3 zero-call dispatch (`-100.0%`, `0` LLM tokens)**.

- **Mechanized Lean 4.33.1 Foundations (5 Modules, 17 Kernel-Checked Theorems, 0 `sorry`s):** Extends `Core.lean`, `FieldFlow.lean`, `Joint.lean`, and `TwoDeltaCaseStudy.lean` with **`Realization/DeltaAlgebra.lean`** proving Law 1+2 (`seq_frame_propagation`), Law 3 (`disjoint_deltas_commute`), and the necessity counterexample (`read_write_overlap_breaks_commutativity`), audited by `Audit.lean` with standard Lean axioms only.
- **Executable Delta Algebra & 500-Program Automated Differential Fuzzer:** `stage2_java_general/delta_algebra.py` mechanically derives WP2's composed contract (`5/5`) and uses Law 3 to certify zero-LLM merges (`1.37 ms`) while catching **2 silent semantic merge conflicts despite `0` git text conflicts** (`2.80–5.72 ms`, JVM-confirmed). `differential_fuzzer.py` (`seed=20261208`) exposed and closed a 4th lowering bug (`crash_cond` vs. `reject_cond` for NPEs) and reached **500/500 (100.0%, `0` FA, `0` FR, `5.66 ms`/program)** against OpenJDK 17; closing standard JDK idioms lifted saved WP5b live $G_1$ replay to **12/12 (100.0%)**.
- **Level N2 Expressiveness (`24/24`) & Honest WP6 20-Commit Real GitHub Funnel:** Level N2 verifies Directed FSMs, `z3.Array` collection set-frames, and Spring `@Service` repository summaries (**24/24 = 100.0%**, `3.0 ms` Z3). On 20 consecutive real GitHub Java commits (`8` infra/refactor, `12` app-logic), honest two-stage reporting documents **`0/12`** pre-inspection imperative-only coverage and **`8/12` (66.7%)** verified directly on real `git show` snapshots after adding two general operators (`N2_Annot` + `Z3_BV32_Clamp`: `8/8` real commits accepted, `8/8` pre-fix parents rejected, `8/8` tampers rejected in `1.42–6.73 ms`; mean contract `8.0 LOC / 2.25 min` $\implies$ Gate 6 `wp6_measured` $n_{\text{break-even}} = 23$ vs. $G_0$, `50` vs. $G_{0.5}$).
- **Cross-Language TypeScript 5.5 Verifier (`stage3_typescript/`, `16/16 = 100.0%`):** Lowers TypeScript 5.5 Compiler API ASTs (`bulletproof-react`, catching JS falsy-zero `||`, spread-less clobbers, and same-file collateral edits) directly into RDC's **unmodified `stage2_java_general/z3_verifier.py` core** (`0` FA vs. `tsc` + Node.js + raw-byte diff).
- **Typed-Hole 3-Tier Dispatch, Revision-Bound `DeltaStore`, & 6-Tool Zero-Dependency `rdc-mcp` (`rdc_mcp/server.py`):** Pure Python stdlib JSON-RPC 2.0 stdio MCP server exposing 6 tools (`13/13` stdio integration checks). Fixing `format_z3_blame()` Z3 witness forwarding jumped live Turn-1 CEGIS repair from `1/4` to **`4/4 (100%, -75.1% tok/repaired)`**; clean single-schema Option 5A hit **`12/12 (100%)` JVM valid** across `claude-sonnet-5-5` + `gpt-6.2-sol` (`-84.7%` output tokens, `-60.6%` Claude total tok/valid); and live **3-ticket sequential reuse ($\Delta_1 \to \Delta_2 \to \Delta_3$)** hit **6/6 JVM valid** while cutting T2+T3 reuse tokens **`-52.0%`**, LLM calls **`-50.0%`** (T3 = `0` tokens), Claude billed USD **`-80.8%`**, and Codex (`gpt-6.2-sol`) gross tokens **`-34.0%`** even with its `19.7k` CLI host floor.
- **Independently JVM-Graded Lightweight-Tier 36-Run 3-Arm Study (`claude-haiku-5-5` + `gpt-6-luna`):** $G_1$ lifts validity from `33.3%` ($G_0$, `66.7%` FA) and `66.7%` ($G_{0.5}$, `16.7%` FA) to **12/12 (100.0%, `0.0%` FA, 3 live CEGIS repairs)** while cutting `tokens/valid` **`-65.7%` vs. $G_0$ (`-89.1%` on Haiku at `$0.00514` total for 6 tasks)**; clean Option 5A lifts Haiku to **`6/6 (100.0%)` at `$0.00217` total**.

## Quick Reproduction

```bash
./reproduce_all.sh          # All 16 deterministic Lean 4 + JVM/H2 + Fuzzer + N2 + WP6 + TypeScript + MCP checks
./reproduce_all.sh --live   # Also re-runs all 5 live LLM benchmark suites (requires local CLI auth)
```

## MCP Client Integration

See [`rdc_mcp/README.md`](./rdc_mcp/README.md) for copy-paste stdio MCP config snippets for **Claude Code**, **Cursor**, and **OpenAI Codex CLI**.

## Citation

```bibtex
@techreport{pathak2026rdc,
  author      = {Pathak, Priyank},
  title       = {Repository Delta Calculus: Checking Semantic Change Realization and Repository Edit Accountability},
  version     = {3.0.1},
  year        = {2026},
  month       = dec,
  publisher   = {Zenodo},
  doi         = {10.5281/zenodo.24964012},
  url         = {https://doi.org/10.5281/zenodo.24895312}
}
```
