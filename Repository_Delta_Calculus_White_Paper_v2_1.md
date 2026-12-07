---
title: "Repository Delta Calculus"
subtitle: "Checking Semantic Change Realization and Repository Edit Accountability"
version: "2.1-independent-jvm-audit-and-two-delta-case-study"
date: "7 December 2026"
author: "Priyank Pathak (Independent Researcher · ORCID: 0009-0000-5488-7514)"
lang: en
---

# Repository Delta Calculus

## Checking Semantic Change Realization and Repository Edit Accountability

**Priyank Pathak** · Independent Researcher · ORCID: [0009-0000-5488-7514](https://orcid.org/0009-0000-5488-7514)  
**Research paper · Version 2.1 · 7 December 2026** *(Preserves Version 2.0 baseline, Zenodo DOI: `10.5281/zenodo.24895314`)*

## Core Idea

Today's software development stack—linear text files, `git diff`, compiler logs, and sampled unit tests—was designed for **human developers**, not AI. When we force Large Language Models (LLMs) to operate through human-centric text tools, two fundamental problems break autonomous engineering at scale:

1. **Why "Just Checking `git diff` and Re-Prompting the AI" Fails:** Imagine hiring an ultra-fast AI contractor to install a new dimmer switch. Even with a sensible plan, the AI can (a) cause **Silent Collateral Tampering (*Unattributed Net Edits*)**—not just touching an unrelated file like `package.json` (**Case A**), but altering an adjacent pagination rule, auth guard, or weakening an existing test assertion *inside the exact same file it was supposed to edit*; (b) introduce **Subtle Rule-Breaking (*Incorrect Concrete Realization*)**—touching only the right lines in `git diff` with code that compiles and passes basic tests, yet silently resets an `urgent` record to `normal` whenever an update omits the field (**Case B**); or (c) cause **Silent Record Clobbering (*Non-Parametric Row Reconstruction*)**—passing finite tests on `title`/`body` while dropping an unenumerated field from the open record row (**Case C**). A file allowlist cannot catch unauthorized byte changes inside an allowed file, a quick glance at `git diff` misses subtle state-transition bugs, and relying on a human to manually inspect every diff and re-prompt the AI reduces the human to a full-time babysitter.
2. **What It Takes to Make AI a First-Class Citizen in Software Development:** Treating the LLM as a **first-class citizen**—where representations, interfaces, and verification are designed for LLMs rather than humans—requires pairing an **LLM-native action language** with an **automated, zero-trust mathematical inspector** (*Deterministic Acceptance Controller*).

Understanding five core technical pillars unlocks how **Repository Delta Calculus (RDC)** achieves this:

* **1. Code and Action Spaces Designed for LLMs (*Semantic Delta $\Delta$ & Role Projections $X$*):** Humans edit code line-by-line; LLMs suffer from attention dilution and offset errors when generating raw multi-file text patches. RDC gives the AI a first-class, low-entropy action interface: the repository is projected into a compact map of semantic roles ($X$), and the AI expresses changes as a structured **Semantic Delta ($\Delta$)** (e.g., binding `defaultMissing(normal)` to creation and `preserveMissing(old.priority)` to updates) rather than raw text diffs.
* **2. Executable Semantics (*"Test-Driving the Blueprint in Milliseconds"*):** Because $\Delta$ has **Executable Semantics**, a deterministic interpreter simulates the change against the repository's semantic state ($X\to X'$) and emits an ordered execution trace ($\tau$) *before* a single source file is touched—catching broken plans in microseconds rather than waiting for slow compiler/test runs.
* **3. Operational Independence (*"Never Let the AI Grade Its Own Homework"*):** Treating AI as a first-class proposer does not mean trusting its reasoning. RDC enforces a strict **zero-trust boundary** between the code generator (**Untrusted Materializer**) and the verifier (**Realization Validator**). The validator ignores the AI's chain-of-thought, confidence scores, and claimed file manifests, inspecting the resulting snapshot ($A'$) from scratch.
* **4. Concrete Refinement ($\operatorname{ConcreteRefines}_s$) (*"Proving the Wiring Matches the Blueprint"*):** The validator independently extracts the candidate code's data-flow into a mathematical **Field-Flow Intermediate Representation (IR)** and exhaustively verifies every input equivalence class—guaranteeing **Frame Preservation** (proving that existing fields and update rules are never silently reset, catching **Case B** automatically).
* **5. Span-Level Net-Edit Accountability ($\operatorname{NoUnattributedNetEdit}_B$) & Self-Repair (*CEGIS*):** Using **Raw-Diff Partitioning**, the validator accounts for every changed byte across the repository boundary ($B$)—not just at the file level, but down to the exact syntax spans *inside* each file. Every changed byte must belong to a justified **Realization Group** authorized by $\Delta$. If the AI touches an extra byte in the same file or breaks a semantic rule, RDC can mechanically strip the unattributed bytes or return a **Symbolic Counterexample Trace** so the agent loop self-repairs without human intervention.

**Core Research Contribution and Falsifiable Theses:** RDC separates its architecture into two independently falsifiable theses: **Thesis A (Acceptance Architecture)** replaces manual line-by-line diff babysitting with mathematical realization and byte-accountability guarantees (tested against both ordinary checks $G_0$ and a strong **Contract Property-Based Testing + AST-Span Allowlist** baseline $G_{0.5}$); and **Thesis B (LLM-First Interface)** tests whether designing the change language ($\Delta$) and codebase structure specifically for LLMs outperforms human-style text patches in reliability, retry convergence, and total engineering cost.

## Abstract

*Central research question:* **For a declared class of Java repository changes, can Repository Delta Calculus (RDC) statically verify that an implementation satisfies an approved behavioral transition contract and that every repository edit is authorized—and what assurance does it add over compiled contract tests plus a span allowlist ($G_{0.5}$), and at what cost?**

Conventional software engineering stacks—linear text files, `git diff`, compiler logs, and sampled unit tests—treat human developers as the primary actors and force Large Language Models (LLMs) to operate as second-class text generators. Even a correct semantic change plan does not ensure that generated repository artifacts implement it, or that they contain only authorized changes. **Repository Delta Calculus (RDC)** pairs a structured **Delta Calculus ($\Delta$)** with an operationally independent acceptance boundary that joins authorized transition contracts, concrete-realization checking, and complete raw-byte net-edit accounting within a declared artifact boundary. We separate three claims explicitly:

1. **What the calculus specifies (§3–§4):** A four-conjunct acceptance invariant over semantic states $X$ and concrete snapshots $A$, an operational independence contract, a formal **Field-Flow Intermediate Representation (`FF-IR` / `FF-IR v2`)** with 4-state nullable input quotients (`MISSING`, `BLANK`, valid literals, `INVALID`), transition predicates (`becameUrgent`), parametric open-row preservation ($\rho$), and a **Two-Tier Stratum Qualification** separating symbolic relational verification from host-framework shells.
2. **What the mechanized Lean 4.33.1 theorem proves (§5.3):** `formal-realization/` proves both a finite raw-byte joint soundness theorem (`Joint.joint_validator_sound`) and a **Two-Change Java AST Fragment Soundness Theorem** (`TwoDeltaCaseStudy.joint_two_delta_sound`, 0 errors/warnings/`sorry`s, standard axioms `[propext, Quot.sound]`). The theorem proves that every AST accepted in the modeled 4-state `RawPriority` / 3-state `RawReason` fragment satisfies the composed $\Delta_1 ; \Delta_2$ contract—including the decisive *already-urgent + omitted priority* non-regression corollary—and preserves every untouched open-row field $\rho$ alongside raw-byte frame accountability. The OpenJDK `javac` parser, Spring/H2 runtime, and filesystem snapshot loader remain explicit trusted assumptions; soundness of the broader OpenJDK $\to$ `FF-IR v2` $\to$ Z3 lowering is empirically audited via independent differential JVM execution rather than formally proved in Lean.
3. **What the implementation was observed to do under independent grading (§6.3):** Version 2.1 preserves v2.0's baseline and replaces all self-grading with **three independent verdicts per candidate**—RDC static verdict (`host_executed=false`), independent compiled JVM/H2 behavioral + hidden open-row sentinel verdict, and independent raw-byte snapshot diff verdict. Independent differential testing of v2.0 uncovered three real verifier soundness gaps—Java 17 unguarded `switch (null)` `NullPointerException`, nested shadow-type declarations (`V_roles_shadow_type`), and collapsing `raw == null` with blank strings—all three of which are now closed statically. Across **43 Phase-1 cross-repo candidates** (3 pinned open-source Java repos, 10 tasks, 5 policy families, 0 per-task checker edits), frozen RDC v2.1 achieves **43/43 (100.0%) exact 3-verdict agreement** (**20/20 valid controls, 23/23 mutants caught, 0.0% independent false accepts** in **112.5 ms**). On a **real, buildable two-change sequential case study ($\Delta_1 ; \Delta_2$)** over pinned `spring-petclinic` (`6b2ad3e4`) with real H2 JDBC Create $\to$ Update $\to$ Reload persistence, RDC achieves **7/7 (100.0%) exact 3-verdict agreement** (**0.9–132.6 ms** static), catching careless composition mutants (demanding a reason on an already-urgent update, allowing unreasoned escalation, regressing $\Delta_1$) and an unrelated test-assertion edit (`VisitControllerTests.java`). In a **pure-checker head-to-head comparison on 43 identical candidate snapshots (WP5a)**, realistic $G_{0.5}$ (JVM contract tests + `tree-sitter` span) achieves **73.9% defect recall** (**6** false accepts—missing all 6 open-row $\rho$ clobber mutants) at **230.1 ms** (`host_executed=true`), whereas $G_1$ achieves **100.0% recall (0 false accepts, 0 false positives)** at **116.4 ms** (`host_executed=false`); a **deterministic codemod baseline** achieves **6/6** at 0 LLM tokens (**0.006 ms**) on rigid recurring templates but cannot adapt arbitrary brownfield methods. In a **simultaneous, independently JVM-graded live matched-spec comparison (WP5b, 24 runs across `claude-sonnet-5-5` + `gpt-6-astra` over 6 tasks with `final_code` persisted)**, both arms reach **11/12 (91.7%)** independently valid outputs and nearly identical token counts (**12,562** vs. **12,827** tokens/valid)—showing that **per-turn token savings stem primarily from RDC's Role Projection ($X$) + 3-row boundary table**, while **RDC's static verifier ($G_1$) achieves 0/12 (0.0%) independent false accepts vs. 1/12 (8.3%) on $G_{0.5}$** at **3.4$\times$ faster static gating (113.4 ms vs. 388.3 ms, `host_executed=false`)** with **1/12** conservative safe rejection on unsupported Java idioms. A heuristic 30-commit screen estimates **8/12** application-logic commits (**26.7%** of raw commits) as upper-bound in-stratum candidates (not yet encoded/verified), and a parametric Gate 6 sensitivity model yields $n_{\text{break-even}} = 23$ vs. $G_0$ / $48$ vs. $G_{0.5}$ under realistic SaaS assumptions. All 8 deterministic proofs, differential oracles, and case-study benchmarks reproduce via `./reproduce_all.sh`.

## 1. Problem and research claims

Consider a requested application change: introduce an optional discussion priority, default it on creation, preserve the stored value when an update omits it, and expose it through the API and form. A model can propose—or be given—this exact requirement and still generate unacceptable repositories:

**Case A: extra mutation.** The feature works, the compiler and ordinary relevant tests pass, but the candidate also changes unrelated `package.json` content (or alters an adjacent function inside an edited file). Checking the feature's behavior does not explain or authorize that mutation, and running `npm test` before diff inspection executes untrusted package scripts.

**Case B: incorrect realization.** The candidate changes only intended feature locations and compiles, but an omitted update resets an existing urgent discussion to normal (`Update(urgent, missing) = normal`). The plan was correct; its concrete realization violates the update role's state-preservation postcondition.

**Case C: non-parametric record clobber.** The candidate satisfies all twelve finite priority transitions on default test fixtures, but reconstructs the updated record non-parametrically (dropping or overwriting an unenumerated payload field in the open record row $\rho$).

These three failure modes are **empirically executed and confirmed** on our pinned Stage 1 Java/Spring Boot demonstrator (`spring-projects/spring-petclinic`, §6.3.1, `rdc_v14_artifacts/observed_stage1_java_results.json`), while the parallel TypeScript/TSX demonstrator and multi-model agent benchmarks (Experiments B–C) remain open execution targets.

RDC's central target is:

$$
\begin{aligned}
\operatorname{Accepted}(\Delta,A,A')\ \Longrightarrow\;&
\operatorname{Authorized}(\Delta)\land\operatorname{SemanticValid}(\Delta)\\
&\land\operatorname{ConcreteRefines}_s(A,A',\Delta)\\
&\land\operatorname{NoUnattributedNetEdit}_B(A,A',\Delta).
\end{aligned}
$$

Here $s$ fixes the supported semantic stratum and $B$ the artifact boundary. Authorization and semantic-plan checking precede materialization; static raw-diff accounting and concrete refinement precede host execution and publication. The desired contribution is this **joint repository acceptance property**, not ownership of its individual ingredients.

**Making the LLM a First-Class Citizen Across the Software Stack:** Elevating the LLM from a text-patch autocomplete tool to a first-class engineering actor requires redesigning both the **action calculus** the model speaks and the **verification calculus** that governs repository commits:

| Stack layer | Human-first software stack (`git diff` + CI) | LLM-first software stack (Repository Delta Calculus) |
|---|---|---|
| Repository representation | Flat directory of untyped text files ($A$) | Dual realized state $(A, X)$ projecting code into typed semantic roles $X$ |
| Change expression | Line-based unified text patch (`git diff`) | Algebraic **Semantic Delta ($\Delta$)** with pre/post/frame contracts |
| Pre-materialization check | None (must edit files and run compiler/tests to see if plan works) | **Executable Delta Calculus** ($\langle t, X \rangle \Downarrow_{\Delta} \operatorname{Ok}(X', \tau)$ in microseconds) |
| Behavioral verification | Sampled unit tests ($G_0$; misses unvisited state combinations like Case B) | Symbolic **Field-Flow IR (`FF-IR`)** refinement ($V_{sem}$; exhaustive over quotients + parametric over row $\rho$) |
| Edit accountability | Manual human eye-balling of `git diff` (misses same-file collateral edits) | Exact **AST-Span Raw-Diff Partitioning** ($\exists! g \in G : e \in \operatorname{edits}(g)$ in $V_{raw}, V_{group}$) |
| Failure & repair loop | Unstructured compiler/test logs or human re-prompting | Independent **Symbolic Counterexample Blame** & mechanical diff quarantine |

Two independently falsifiable theses follow.

* **Thesis A — acceptance architecture (first-class verification for untrusted AI synthesis):** contract-bound static realization validation ($G_1$) provides useful assurance at acceptable coverage and cost, not only over ordinary tests ($G_0$) but also over dynamic contract property-based testing paired with an AST-span allowlist ($G_{0.5}$).
* **Thesis B — model-facing delta calculus (first-class action space for LLMs):** models achieve a better engineering frontier when reasoning in and producing (or lifting) structured semantic deltas ($\Delta$) rather than raw patches or unconstrained AST edits under equivalent checking.

Thesis A can succeed while Thesis B fails. Under $G_1$, the authorized requirement contract $R$ (fixing the postcondition $Q$, effect bound $E$, and frames $F_{\text{repo}}, F_{\text{row}}$) is **strictly frozen across all arms**. A patch- or AST-producing model never invents or weakens $R$; instead, a deterministic **Role-Diff Lifter** binds its modified AST spans to $R$'s authorized role transitions so the validator checks the exact same mathematical contract. If patch generation plus post-hoc lifting performs as well as direct delta generation (which faces out-of-distribution DSL risks), RDC retains its acceptance contribution and abandons the pre-materialization interface claim.

The paper contributes a repository acceptance specification, a restricted mechanized realization slice, and an executable specification for the next prototype and experiments. The byte-level proof is progress toward the central obligation; general repository soundness remains a target. Existing contract logic, transformation systems, translation validation, repository graphs, and action-governance systems supply the foundations (§8).

## 2. Running example: priority propagation with different create/update policies

### 2.1. Repository and requirement

The proposed Stage 1 demonstrator uses the React/Vite application in `alan2207/bulletproof-react`, inspected at commit `9506629ed003a561c6627735480cce4994244bb4`, dated 14 May 2026. It contains request schemas, inferred TypeScript inputs, discussion handlers, MSW-backed state, and React forms. The requirement below is a hypothetical downstream extension, not an upstream bug report. [Pinned repository](https://github.com/alan2207/bulletproof-react/tree/9506629ed003a561c6627735480cce4994244bb4/apps/react-vite).

**Requirement R-priority.** Add `priority?: 'normal' | 'urgent'`. Creation without priority uses `normal`; update without priority preserves the stored value. Present invalid values reject without a store write. Reads of legacy records lacking priority expose `normal`. Creation/update, API reads, form initialization, submission, and an isolated persistence/reload cycle must agree. Existing title/body values, identities, authorization guards, pagination, and unrelated artifacts are preserved.

Let $M,N,U,I$ denote missing, normal, urgent, and invalid priority input, and let $\rho$ denote an open record row representing all other discussion fields (`id`, `title`, `body`, `teamId`, `createdAt`, and any unseen extension fields). For normalized stored record $(p, \rho)$ with $p\in\{N,U\}$ and incoming payload $(v, \rho_{\text{in}})$:

$$
\begin{aligned}
\operatorname{Create}(M, \rho_{\text{in}})&=(N, \rho_{\text{in}}),& \operatorname{Update}((p, \rho), (M, \rho_{\text{upd}}))&=(p, \rho \oplus \rho_{\text{upd}}),\\
\operatorname{Create}(v, \rho_{\text{in}})&=(v, \rho_{\text{in}}),& \operatorname{Update}((p, \rho), (v, \rho_{\text{upd}}))&=(v, \rho \oplus \rho_{\text{upd}}) && (v\in\{N,U\}),\\
\operatorname{Create}(I, \rho_{\text{in}})&=\text{reject},& \operatorname{Update}((p, \rho), (I, \rho_{\text{upd}}))&=\text{reject}.
\end{aligned}
$$

**Distinguishing Meta-Level Repository Evolution from Object-Level Runtime Transitions:** A frequent source of ambiguity in change calculi is conflating *meta-level repository transitions* ($X \to X'$, editing source code roles across commits) with *object-level runtime transitions* ($S_{\text{db}} \to S'_{\text{db}}$, executing `Create`/`Update` on stored records inside the target application). In `R-priority`, `priority` did not exist in the parent repository $X$. Thus:
1. The **Meta-Level Postcondition $Q(X, X')$** requires that $X'$ introduces the `priority` field across the six target roles and binds `UpdateHandler` to the object-level preservation policy $\operatorname{Update}((p, \rho), (M, \rho_{\text{upd}})) = (p, \rho \oplus \rho_{\text{upd}})$ (**Case B** violates this object-level preservation policy inside $Q(X, X')$).
2. The **Meta-Level Repository Frame $F_{\text{repo}}(X, X')$** requires that all untouched repository roles (e.g., `Comment` handlers, auth guards, pagination) remain invariant between $X$ and $X'$ (**Case A** violates $F_{\text{repo}}$ and $\operatorname{NoUnattributedNetEdit}_B$).
3. The **Object-Level Parametric Row Frame $F_{\text{row}}(\rho)$** requires that for every untouched field $k \in \operatorname{dom}(\rho) \setminus (\{\text{priority}\} \cup \operatorname{dom}(\rho_{\text{upd}}))$, $\pi_k(\text{out}) = \pi_k(\rho)$ (**Case C** violates $F_{\text{row}}(\rho)$).

Rejection emits no store-write event. This yields twelve abstract priority create/update cases paired with parametric preservation over $\rho$. The finite quotient distinguishes the two allowed strings from all other present JSON values. Proving that the supported host validation implements this quotient is an explicit host-adapter obligation, not a consequence of enumerating twelve cases.

### 2.2. Semantically connected resources

Paths below are relative to `apps/react-vite/`; their current roles were inspected directly.

| Resource | Existing location | Required transition |
|---|---|---|
| Request type and validation | `src/features/discussions/api/create-discussion.ts` | Admit the optional enum; retain existing required fields |
| Update input | `src/features/discussions/api/update-discussion.ts` | Preserve omission as information; do not insert a create default |
| Domain transformation and API handler | `src/testing/mocks/handlers/discussions.ts` | Distinguish create defaulting from update preservation; validate before writing |
| Storage model | `src/testing/mocks/db.ts` | Store priority and support legacy initialization/reload |
| Response/interface type | `src/types/api.ts` | Represent the field consistently with returned records |
| Form and consumer | `create-discussion.tsx`, `update-discussion.tsx`, `discussion-view.tsx` under the discussion components directory | Bind the field, use the correct defaults, and display returned priority |

Contract-specific evidence covers enum validation, update omission, UI binding and reload. The change crosses at least three files and uses declaration/reference and call/data-transfer relations, both rediscovered through an existing compiler frontend. An authorized priority helper requires checked contents and imports. The task is not a fixed list of textual replacements.

The inspected repository has an important evidence trap: `persistDb` returns early in test mode. Ordinary unit-test success therefore cannot establish persistence/reload for this fixture. A separate isolated non-test harness is required. The storage claim concerns this demonstration backend, not a production database. [Storage implementation](https://github.com/alan2207/bulletproof-react/blob/9506629ed003a561c6627735480cce4994244bb4/apps/react-vite/src/testing/mocks/db.ts).

### 2.3. The three decisive candidates

For **A**, retain a correct reference implementation and change an unrelated package-description field. The test is especially useful when compilation and feature tests still pass. The complete raw diff exposes the package edit; its realization group cannot be justified by R-priority, and $V_{raw}, V_{group}$ rejects it *before* $V_{host}$ executes untrusted build/test scripts.

For **B**, implement the new field but use create-style defaulting in the update path. An urgent record receiving an update without priority becomes normal. Every changed location can lie inside the planned feature; the global relation $\operatorname{Update}((U,\rho),(M,\rho_{\text{upd}}))=(U,\rho \oplus \rho_{\text{upd}})$ still fails. A validator that checks only syntax, field presence, or graph connectivity will miss this case.

For **C**, implement all twelve priority transitions correctly on fixed test fixtures, but reconstruct the updated record non-parametrically (omitting `...existing` or dropping unseen keys from the open record row $\rho$). Finite fixtures and column-bounded property tests miss unseen row keys; $V_{sem}$ rejects it statically via the parametric row rule $\operatorname{extend}(r:\rho, f \mapsto e)$.

The same requirement, reference transition, and candidate repositories must be usable with patch, AST/structured-edit, and delta interfaces. The example is reused below to define semantic checking, artifact accounting, history, and the mutation experiment.

## 3. Transition contract and acceptance rule

### 3.1. Semantic State, Delta Programs, and Executable Semantics

Fix $s=(B,Env,Vocab,Rules,Obs)$: boundary, immutable environment identities, semantic vocabulary, approved checking rules, and observation scope. A semantic state $X$ is a finite typed map of repository roles, values, and relations. A concrete state $A$ is a finite map from paths to artifact entries. The realized state is $(A,X)$ with $Rep_s(A,X)$. Unresolved analysis facts remain unknown.

An authorized requirement package $R$ binds the exact parent, approved clauses, effect limits, preserved properties, evidence obligations, and authority decisions. A delta contains an operator/parameter program and a contract:

$$
\Delta=(t,Ap,P,Q,E,F,Fail,Obl,Req).
$$

$Ap$ states support/applicability; $P$ is the precondition; $Q(X,X')$ the relational postcondition; $E$ the ordered semantic-effect bound; $F(X,X')$ the frame; $Fail$ typed failures; $Obl$ typed evidence obligations; and $Req$ clause-level requirement linkage. Operator definitions and $R$ determine these fields. The model cannot weaken them or authorize a new operator merely by supplying its name.

The executable term language remains small:

$$
t ::= skip\mid fail(c)\mid prim(o,\bar a)\mid assert(\phi)
\mid t;t\mid if\ \phi\ then\ t\ else\ t.
$$

RDC proposes **executable semantics** for semantic delta programs. A deterministic interpreter evaluates a delta against a semantic repository state, producing $Ok(X',\tau)$—a new state and an execution trace—or a typed rejection. Concrete source-code generation and independent realization validation are separate steps.

Evaluation is pure and uses **three-valued Kleene truth semantics** $\mathbb{B}_3 = \{\mathsf{true}, \mathsf{false}, \mathsf{unknown}\}$ over $X$, where unresolved static-analysis facts evaluate to $\mathsf{unknown}$, $\neg\mathsf{unknown} = \mathsf{unknown}$, $\mathsf{true} \land \mathsf{unknown} = \mathsf{unknown}$, and $\mathsf{false} \land \mathsf{unknown} = \mathsf{false}$. Any required assertion $\operatorname{assert}(\phi)$ or conditional guard $\operatorname{if}\ \phi\ \operatorname{then}\ t_1\ \operatorname{else}\ t_2$ whose formula evaluates to $\mathsf{unknown}$ rejects deterministically (preventing negation from silently turning an unresolved fact into $\mathsf{true}$). Semantic read/write order is not a claim about filesystem syscall order.

**Formal Operational Semantics and Algebraic Laws of the Delta Calculus:** Why is RDC a *calculus* rather than merely a configuration schema? Because delta programs $t$ and contracts $\Delta$ obey a compositional big-step operational judgment $\langle t, X \rangle \Downarrow_{\Delta} \operatorname{Ok}(X', \tau) \mid \operatorname{Reject}(c)$ and four algebraic laws that govern sequential composition, framing, concurrency, and concrete refinement:

1. **Law 1 — Big-Step Trace & State Sequencing ($\Delta_1 ; \Delta_2$):** If $\langle t_1, X_0 \rangle \Downarrow_{\Delta} \operatorname{Ok}(X_1, \tau_1)$ and $\langle t_2, X_1 \rangle \Downarrow_{\Delta} \operatorname{Ok}(X_2, \tau_2)$, then $\langle t_1 ; t_2, X_0 \rangle \Downarrow_{\Delta} \operatorname{Ok}(X_2, \tau_1 \mathbin{+\!\!+} \tau_2)$, with composed contract relational postcondition and effect bound:
   $$Q_{12}(X_0, X_2) \iff \exists X_1:\ Q_1(X_0, X_1) \land Q_2(X_1, X_2), \qquad E_{12} = E_1 \cdot E_2.$$
2. **Law 2 — Inductive Frame Propagation ($F_1 \otimes F_2$):** For every repository role $r \in \operatorname{dom}(X_0) \setminus \operatorname{writes}(E_1 \cup E_2)$, frame preservation composes transitively across steps:
   $$F_1(X_0, X_1) \land F_2(X_1, X_2) \implies X_2(r) = X_0(r).$$
3. **Law 3 — Disjoint-Slice Commutativity ($\Delta_1 \parallel \Delta_2$):** When two deltas operate on orthogonal role footprints—specifically $\operatorname{writes}(E_1) \cap (\operatorname{reads}(E_2) \cup \operatorname{writes}(E_2)) = \emptyset$ and $\operatorname{writes}(E_2) \cap (\operatorname{reads}(E_1) \cup \operatorname{writes}(E_1)) = \emptyset$—their semantic state transitions commute extensionally:
   $$\langle t_1 ; t_2, X_0 \rangle \equiv_{\text{state}} \langle t_2 ; t_1, X_0 \rangle.$$
4. **Law 4 — The Realization Refinement Galois Bridge ($\Delta \sqsubseteq_s \operatorname{DiffRaw}_B(A, A')$):** An abstract transition $X \xrightarrow{\Delta, \tau} X'$ is realized by concrete snapshots $(A, A')$ iff $A \sim_s X$, $A' \sim_s X'$, and the concrete byte diff $\operatorname{DiffRaw}_B(A, A')$ partitions into disjoint realization groups $G$ whose union of causes covers the active mutation trace ($\bigcup_{g \in G} \operatorname{causes}(g) = \tau_{\text{write}}$).

**The Synthesis–Verification Asymmetry (Why RDC Uses an Untrusted Materializer Instead of a Deterministic Lowering Compiler):** A natural question is why RDC does not simply compile $\Delta$ deterministically into TypeScript source files. In brownfield repositories, $\Delta$ specifies the *relational field-flow contract* across semantic roles, not the concrete surface syntax, local identifier naming, JSX layout hierarchy, styling props, or host-framework idioms of an arbitrary codebase. Deterministic code generation ($\Delta \to A'$) would require rigid, per-repository templates (collapsing into a brittle codemod). By contrast, recognizing whether a candidate snapshot realizes the contract ($A' \sim_s X'$) is a **many-to-one semantic projection** that abstracts away local syntactic variation while checking exact field-flow equivalence. RDC therefore uses the untrusted LLM where it excels—contextual surface-syntax adaptation ($X' \to A'$)—and uses a deterministic validator where formal methods excel—many-to-one semantic recognition and byte-span accounting ($A' \to X'$).

In Stage 1, the proposed operator family has three responsibilities: introduce an enum field in named type roles, bind field-transfer/validation policies to named pipeline roles, and assert preservation/coverage obligations. Policies are selected from the finite field-flow language in §6. A plan might bind create to `defaultMissing(normal)` and update to `preserveMissing(old.priority)`, then connect their results to storage and forms. The model supplies role choices and parameters; deterministic elaboration supplies the contract and evidence obligations. Candidate mechanisms for authoring $R$ from stakeholder requests and separating compact model-facing surface deltas ($\Delta_{surface}$) from elaborated kernel contracts ($\Delta_{kernel}$) are detailed in §6.4 for execution-time selection.

### 3.2. Deterministic checking boundary

The acceptance controller checks the following conjunction, with named rejection stages ordered so **static byte-diff and IR checks strictly precede host code execution**:

| Stage | Required result |
|---|---|
| $V_{bind}$ | Parent, requirement, boundary, toolchain, operator and checker identities match |
| $V_{auth}$ | Every mandatory requirement clause and effect has an approved binding or checked implication |
| $V_{plan}$ | Delta typing, applicability, 3-valued semantic execution, effects and frames hold |
| $V_{raw},V_{group}$ | The complete net byte/metadata diff is covered once by justified realization groups (quarantining unauthorized config/script edits *before* host execution) |
| $V_{roles}$ | Independently extracted final roles and transitive reference closure are complete for the supported stratum |
| $V_{sem}$ | Candidate `FF-IR` denotation realizes the relational postcondition $Q(X,X')$ and parametric row frame $F_{\text{row}}(\rho)$ |
| $V_{host}$ | Required compiler, build and independently selected conformance observations succeed in isolated scratch space |
| $V_{publish}$ | The immutable validated candidate and evidence are durable; the expected parent remains current |

Missing evidence, unsupported syntax, incomplete dependency scope, stale identities, and resource-limit exhaustion reject. Requirement identifiers without coverage checks do not satisfy $V_{auth}$. Confidence, explanations, and private model reasoning are not checker inputs. Candidate manifests and witnesses are untrusted proposals.

Semantic execution precedes isolated materialization, and **static diff/IR validation ($V_{raw}, V_{group}, V_{roles}, V_{sem}$) gates $V_{host}$** so a candidate that tampers with `package.json` scripts or build configuration (Case A) is rejected statically before any build or test command is executed:

```text
R + parent (A,X) -> proposed Delta -> V_bind/auth/plan -> (X_next, trace)
    -> untrusted materializer -> immutable candidate A_next
    -> static V_raw/group + independent V_roles/sem (gates host execution)
    -> isolated V_host -> V_publish -> accepted transition record
```

Evidence kinds distinguish formal certificates, exhaustive checks over a declared finite model, ordinary observations, and authorized requirement decisions. Each obligation fixes the required kind. Sampled tests do not establish an unbounded equivalence claim, and an evidence label cannot weaken the requirement after candidate generation. When a stage rejects a candidate during bounded retry loops, structured diagnostic feedback and surgical residual-diff quarantine options (§6.4) govern how blame is returned without weakening checker independence.

### 3.3. Coding-Agent Editing Loop and Token-Efficiency Mechanism

RDC is model-agnostic: it governs **any** coding agent or LLM (frontier or lightweight, patch-based or tool-use) without requiring custom model weights. In conventional agentic coding loops, an LLM reads large swaths of raw repository text, generates multi-file unified diffs or full-file rewrites, waits for slow compiler/test runs, and ingests verbose stack traces across repeated blind retry turns. Because the agent has neither a compact semantic map nor a pre-execution byte-span guard, token consumption scales with raw file size and blind retry count—while subtle semantic regressions (Cases B–C) and collateral edits (Cases A, D) still slip through.

RDC restructures the coding-agent editing loop around **four concrete token-efficiency mechanisms**:

| Coding-agent bottleneck | Conventional agent loop (`git diff` + CI) | RDC-governed agent loop ($\Delta$ + $G_1$ CEGIS) |
|---|---|---|
| Prompt context size | Stuffs full files and directory trees into context across turns | Supplies compact **semantic role projection ($X$)** and exact target spans |
| Invalid change plans | Discovered only *after* generating multi-file code and running CI | Caught in microseconds by **Executable Semantics ($V_{plan}$)** before code synthesis |
| Stray collateral edits | Requires human diff review or another full LLM repair turn | Stripped mechanically via **residual-diff quarantine ($V_{raw}, V_{group}$, Option 2B)** at **0 extra LLM tokens** |
| Semantic retry feedback | Dumps 100–500 lines of noisy test/compiler logs into next turn | Returns a ~5-line **symbolic/Z3 counterexample + exact AST span** ($V_{sem}$, Option 2A) |

In addition, **Concurrent Multi-Agent Composition** (§5.4) eliminates redundant merge-resolution turns when parallel agents touch disjoint spans, and **Single-Pass Native Synthesis + Deterministic Role-Diff Lifting** (Option 5C, §6.4) lets frontier models edit native TypeScript/Java directly without paying out-of-distribution DSL retry overhead. Crucially, RDC treats net token reduction as an **empirical hypothesis**, not a guaranteed byproduct of compact $\Delta$ syntax: Experiments B and C (§7.4–§7.5) account for every billable input/output token across planning, lifting, blame feedback, and retries against matched $G_0$ and $G_{0.5}$ baselines.

## 4. Concrete realization and exact edit accountability

### 4.1. The concrete relation, two-tier stratum qualification, and correspondence judgment

For Stage 1, define an admissible-source grammar and a declarative correspondence judgment $A\sim_s X$ between raw source constructs and role/flow semantics. This judgment is specified independently of the executable recognizer. $\operatorname{ConcreteRefines}_s(A,A',\Delta)$ requires corresponding parent/candidate states, correct symbol and field-transfer bindings, satisfaction of $Q,E,F_{\text{repo}},F_{\text{row}}$, and the explicitly required host observations.

The key intermediate proof obligation is that successful recognition of $A$ as $X$ implies $A\sim_s X$. Merely obtaining the same symbol graph from the candidate and plan is insufficient: Case B has the right field and connections but the wrong update function, and Case C has the right priority transition but drops untouched record fields.

**Addressing the Host-Bridge Soundness Mirage via Two-Tier Stratum Qualification:** Neither React 18, Zod, nor MSW possesses a mechanized semantics in Lean; pretending that a static theorem proves full JavaScript/DOM runtime correctness would be a soundness mirage. Instead, RDC partitions $\operatorname{ConcreteRefines}_s$ into two explicitly qualified tiers:

1. **Tier 1 — Symbolic Relational Core ($V_{sem}$ over `FF-IR`):** Request schemas, domain transformations, and API handler transitions are projected via syntax-directed recognition rules $A \sim_s X$ into the **Field-Flow IR (`FF-IR`, §6.1)**. To avoid the **Intensional-vs-Extensional Trap** (where a narrow AST recognizer falsely rejects valid idiomatic TypeScript with `unsupported syntax`), $A \sim_s X$ defines **Equivalence-Class AST Normalization** via explicit syntax-directed rules mapping distinct TypeScript idioms to canonical `FF-IR` terms:
   $$
   \begin{aligned}
   \text{(N-Nullish)}\quad &\texttt{in.f ?? old.f} \ \leadsto_{\text{IR}}\ \operatorname{preserveMissing}(\texttt{in.f}, \operatorname{select}(\texttt{old}, f))\\
   \text{(N-Ternary)}\quad &\texttt{in.f !== undefined ? in.f : old.f} \ \leadsto_{\text{IR}}\ \operatorname{preserveMissing}(\texttt{in.f}, \operatorname{select}(\texttt{old}, f))\\
   \text{(N-Default)}\quad &\texttt{in.f ?? 'c'} \ \leadsto_{\text{IR}}\ \operatorname{defaultMissing}(\texttt{in.f}, \text{lit}(c))\\
   \text{(N-Spread)}\quad &\texttt{\{ ...old, f: } e_{\text{ts}} \texttt{ \}}\ \land\ e_{\text{ts}} \leadsto_{\text{IR}} e_{\text{IR}} \ \implies\ \operatorname{extend}(\texttt{old}:\rho,\ f \mapsto e_{\text{IR}})
   \end{aligned}
   $$
   $V_{sem}$ verifies equivalence exhaustively over the 12 finite enum cases paired with symbolic parametric preservation of the open record row $\rho$.
2. **Tier 2 — Contract-Assumed Framework Shell ($V_{roles} + V_{host}$):** Imperative framework boundaries—React Hook Form TSX prop bindings (`create-discussion.tsx`, `update-discussion.tsx`) and MSW `localStorage` persistence (`db.ts`)—are modeled as **Named Axiomatic Library Summaries** verified structurally by $V_{roles}$ (checking prop names, type closure, and absence of visibility/disabled tampering) and discharged dynamically by **Isolated Conformance Oracles** in $V_{host}$ (executing an isolated non-test persistence/reload cycle). Any unverified library summary is recorded explicitly in the trusted-base ledger rather than silently promoted to a theorem.

### 4.2. Boundary, raw-diff partitioning, and semantic non-interference

$B$ is fixed before materialization. For the demonstrator it covers the checkout's mutable source, tests, configuration, relevant generated files and metadata, including new, ignored and untracked paths. Controller-owned Git metadata, immutable dependency installations, and declared external temporary outputs are outside the writable candidate. Their identities and exclusion rules are recorded. No `.gitignore` or model-supplied file list defines coverage.

An admitted entry is absent, a regular file with raw bytes and executable status, or a symlink with its raw target. Unsupported hard links, special files, path aliases, or execution-relevant ACL/xattr behavior reject qualification. Symlinks are inspected without following them; external targets must be pinned or excluded from the supported execution scope. Renames are represented conservatively as deletion plus creation; no rename-detection heuristic is trusted.

$\operatorname{DiffRaw}_B(A,A')$ contains uniquely identified before/after edit atoms sufficient to reconstruct $A'$. It accounts for file creation/deletion, changed bytes, admitted mode changes, symlink targets, generated artifacts, and configuration/build inputs. Whole-file replacement is permitted as an atom only if the rule checks the complete replacement. Normalization never erases a raw difference.

**Unique AST-Span Partitioning with Many-to-Many Role Attribution:** A shared declaration (such as `export type Discussion` in `src/types/api.ts`) often serves multiple semantic roles (`DiscussionResponse`, `DiscussionStore`, `UpdateForm`). To preserve exact partitioning of raw edit atoms without overlap when a single declaration serves multiple roles, each realization group $g \in G$ represents a **disjoint target syntax span** that uniquely partitions $\operatorname{DiffRaw}_B(A,A')$, while binding to a **non-empty set of executed semantic trace causes** $\emptyset \subset \operatorname{causes}(g) \subseteq \tau$:

$$
\forall e\in \operatorname{DiffRaw}_B(A,A'),\quad
\exists!g\in G:\ e\in \operatorname{edits}(g)\ \land\ \emptyset \subset \operatorname{causes}(g) \subseteq \tau,
$$

and:

$$
\forall g\in G,\quad \operatorname{CheckGroup}(g,\Delta,A,A')=\text{accept}.
$$

Each group rule independently recognizes admissible changed syntax within its span, verifies that every cause in $\operatorname{causes}(g)$ authorizes the syntax transition, and proves that the **raw byte complement** of its permitted spans inside the file is byte-for-byte identical to $A$. An “allowed file” is not permission to change every byte in that file, and candidate-provided offsets are never authoritative. The initial stratum admits no unexplained formatting changes; candidate extensions for canonical formatting equivalence, local behavior-preserving refactorings, and monotonic test additions are specified in §6.4.

**Why Syntactic Byte Framing Must Be Paired With Semantic Non-Interference:** In a real programming language, keeping complement bytes $B \setminus S_1$ unchanged ($\operatorname{NoUnattributedNetEdit}_B$) does not by itself guarantee semantic non-interference: an edit inside authorized span $S_1$ could alter the behavior of unchanged code in $B \setminus S_1$ by throwing new uncaught exceptions, widening a shared type, or mutating aliased state. RDC closes this gap by conjoining syntactic byte framing with three static non-interference obligations in $V_{roles}$ and $V_{sem}$: (1) **Transitive Reference Closure** (every consumer of a modified type or symbol across $B$ must belong to a recognized role or verified read-only projection), (2) **Exception-Signature Compatibility** (rejections occur only on declared invalid-input quotients without altering success-path control flow), and (3) **Parametric Row Non-Deletion** ($\operatorname{extend}(r:\rho, f \mapsto e)$ preserves all existing keys in $\rho$).

**Worked Concrete Instantiation (`R-priority` on `bulletproof-react`):** To make $(X_0, \Delta_{\text{priority}}, X_1, G)$ concrete, the box below exhibits the exact objects for the `Discussion.UpdateHandler` role in `src/testing/mocks/handlers/discussions.ts`:

```text
Parent Role Fact in X_0:
  Role(Discussion.UpdateHandler) = {
    path: "src/testing/mocks/handlers/discussions.ts",
    input_schema: RoleRef(UpdateDiscussion.Input),
    record_transform: extend(prev: rho, { title: input.title, body: input.body })
  }

Instantiated Delta Step tau_update in Delta_priority:
  prim(BindRolePolicy, role=Discussion.UpdateHandler, field=priority,
       policy=preserveMissing(prev.priority), frame=PreserveRow(rho \ {title,body,priority}))

Target Role Fact in X_1:
  Role'(Discussion.UpdateHandler) = {
    record_transform: extend(prev: rho, {
      title: input.title, body: input.body,
      priority: preserveMissing(input.priority, prev.priority)
    })
  }

Realization Group g_handler in G:
  causes(g_handler) = { tau_update }
  authorized_ast_span = ASTNode("http.patch('.../discussions/:discussionId', ...)") [bytes 2140..2685]
  complement_bytes    = [0..2139] ++ [2686..EOF] (frames http.get pagination, http.post, http.delete)
  extracted_ff_ir     = extend(prev: rho, priority |-> preserveMissing(input.priority, select(prev, priority)))
```

Generated outputs remain framed unless a requirement explicitly permits a generator and its identified inputs. Regeneration does not authorize an unapproved package/lockfile change. In Case A, the `package.json` edit atom has no admissible group and is rejected by $V_{raw}, V_{group}$ prior to $V_{host}$. In Case B, complete location accounting does not rescue the wrong denotation (`defaultMissing(input.priority, lit('normal'))`): $V_{sem}$ rejects it.

The claim concerns **retained net changes inside $B$**. Writes later reverted, network actions, and changes outside the boundary are not reconstructed from snapshots. Isolation is a separate implementation requirement. Checks run against immutable candidate identities; compiler/test outputs go to controlled scratch space, and publication rechecks the candidate identity.

### 4.3. Operational independence and dual-parser cross-checking

**Logical independence** requires the validator to ignore the materializer's claimed exhaustive file list, offsets, semantic output, explanation and test selection. It enumerates the final candidate, rediscovers locations, re-extracts its semantics, and selects evidence from $R$.

**Implementation independence and dual-parser cross-checking:** The proposed materializer uses model-produced patches or TypeScript codemods; the validator uses a distinct recognizer, Python reference interpreter and raw-snapshot service. Because both the frontend projection and the role recognizer rely on the TypeScript Compiler API (`ts.TypeChecker`) for symbol and type resolution, `tsc` is a disclosed shared root. To prevent a single parser or AST-offset bug from spoofing span boundaries in $V_{raw}$ and $V_{group}$, RDC enforces **Dual-Parser Cross-Checking**: `CheckGroup` verifies AST span containment and raw byte-complement identity using an independent, non-`tsc` concrete syntax tree parser (`tree-sitter-typescript`) in Python. Running one transform twice is not verification; candidate construction and acceptance implementations may not share a “successful transformation” predicate.

**Shared roots** remain and must be disclosed:

| Shared defect | How both paths could be fooled | Required response |
|---|---|---|
| TypeScript parser/resolver bug | Both bind the wrong symbol or omit a construct | Pin compiler; narrow recognizer; adversarial aliases; retain parser assumption |
| Incorrect field/library specification | Both implement the same wrong default or callback behavior | Independent requirement review and host conformance checks; prove the used bridge |
| Filesystem enumeration/path bug | Extra file never enters either snapshot | Independent recursive enumeration; path/kind mutation tests; disclose loader trust |
| Package manager or build-resolution mismatch | Checks execute a different dependency/configuration | Lock resolution and command identities; compare candidate/build inputs |
| Test harness or OS defect | Observations agree for the wrong execution | Preserve run provenance; separate reference expectations; disclose runtime trust |

A second process using the same compiler is logically separated but shares compiler defects. The narrow API does not make these roots disappear.

## 5. Formal contribution and refinement ladder

### 5.1. Difficulty hierarchy

| Supporting result | Role | Why it is not the central contribution |
|---|---|---|
| Evaluation, sequencing, pre/post and frame propagation | Define well-formed semantic transitions | Conventional contract reasoning; depends on primitive soundness |
| Complete raw-diff partitioning | Ensure every atom is considered exactly once | Accounting alone does not justify an edit's meaning |
| Deterministic proposal acceptance | Keep model reasoning outside proof authority | Architectural property of the checking interface |
| History induction | Extend a sound accepted step to a sequence | Inherits the validity of every step and publication binding |

**Substantive RDC target — materialization-validator soundness:**

$$
\begin{aligned}
CheckRealize_s(A,A',X,X',t,\tau,w)=accept\\
\Longrightarrow Realize_s(A,A',X,X',t,\tau,w).
\end{aligned}
$$

$Realize_s$ combines the concrete relation in §4 with exact group accountability. The result is substantive only when the checker, relation, admissibility conditions and host bridge are instantiated. Assuming a perfectly sound repository validator proves no new repository fact.

### 5.2. Exact refinement levels

The ladder is a sequence of qualification obligations, not a claim that every lower level is complete whenever a restricted higher slice exists:

```text
N0 abstract evaluator
  -> N1 contract calculus
  -> N1.5 finite semantic/artifact correspondence
  -> N2-lite one qualified real TypeScript/TSX stratum
  -> N2 additional qualified repository strata
```

**N0 — abstract evaluator.** State is `(Nat -> Option Nat) × Nat`, a heap and version. Terms are the older artifact's skip/fail/primitive/assert/sequence/conditional language over read/write/create/delete actions. Executable checker: `formal/RDC/Core.lean`'s evaluator. Mechanized results include functional determinism, total-result existence, trace construction, one-action framing and two distinct writes commuting. Assumptions are the Lean definitions/kernel. Repository and host claims are absent. The next closing artifact is a contract/evidence layer whose checks imply the stated primitive and composed contracts; more heap algebra does not supply it.

**N1 — contract calculus.** State is a finite typed `RoleId -> RoleFact` map plus frozen stratum and requirement identities; terms are §3's language with authorized instantiated contracts. Target theorem: successful checking/execution implies the declared $Q,E,F$ and clause coverage for that state. Assumptions: sound primitive specifications, predicate checks, and authenticated requirements. Executable target: `check-plan` over versioned JSON contracts. General N1 composition is specified, not mechanized here. The next artifact is a concrete representation and candidate checker for at least one primitive.

**N1.5 — bounded correspondence slice, now mechanized.** State is `Snapshot n = Fin n -> Entry`; entries are `absent`, `regular(List UInt8, executable)`, or `symlink(List UInt8)`. Semantic state is one Boolean. The only delta is `SetLiteralSlot(expectedParent, before, after)` at one fixed profile path between frozen prefix/suffix bytes. Executable checker: `formal-realization/Realization/Core.lean::validator`. Its theorem is stated below. Assumptions: the supplied finite inventory is the complete modeled boundary and the fixed profile is the intended specification. No filesystem loader, real authority check, TypeScript semantics, or general N1 composition is proved. The next artifact must bind actual repository bytes and host meaning to this model.

**N2-lite — one real qualified stratum.** Concrete state is an independently enumerated byte/metadata snapshot of the pinned application; semantic state is the closed field-flow IR and role relation described in §6. Terms are enum-field introduction, policy/role binding and assertions, sequenced through §3. Target theorem: accepted candidates satisfy R-priority's qualified flow/post/frame relation and contain no unattributed net edits. Executable target: the `rdc-check` pipeline below. Assumptions must name the snapshot loader, parser/resolver, supported host semantics, library summaries, observation harness and publication binding. No Stage 1 repository checker or theorem currently exists. Closing this level requires those implementations and justified bridges, not merely passing compiler/tests.

**N2 — further qualified strata.** State and terms remain a disjoint, versioned family of explicitly qualified artifact/semantic models and operators; cross-stratum operations require separately checked interfaces. Target theorem: each accepted step satisfies its declared concrete relation and history preserves those claims. Executable target: dispatch to qualified checkers with no fallback that weakens acceptance. Assumptions are the union of the selected qualifications and their interface obligations. This level is open; the next artifact is another complete qualification with measured maintenance cost, not a claim of universal repository semantics.

### 5.3. The new machine-checked realization slice

The N1.5 checker independently consumes the candidate prefix, reads one byte (`0` or `1`), checks the suffix, and decodes a Boolean. It checks the exact expected parent, target kind/mode, and every non-target entry. Its specification is stated directly in terms of raw bytes, separately from the decoder. No materializer is invoked by the validator.

For arbitrary finite inventory size, the checked theorem `validator_sound` establishes:

$$
\begin{aligned}
ValidatorAccept(A,A',\Delta)\ \Longrightarrow\;& ParentBound(A,\Delta)\\
&\land SemanticTransition(A,A',\Delta)\\
&\land NoUnauthorizedRawEdit(A,A',\Delta).
\end{aligned}
$$

`SemanticTransition` requires the old/new target bytes to be the exact same frozen context with the expected/replacement literal **and identical executable file mode** ($\exists\ \texttt{mode}$ in `formal-realization/Realization/Core.lean`). `NoUnauthorizedRawEdit` requires each nonempty raw-diff entry to be the authorized target replacement with unchanged mode. Thus it also excludes extra bytes in the target file; it is stronger than a changed-path allowlist. The separate `decode_sound` lemma connects parsing to the raw-byte relation. `diff_reconstructs` establishes exact reconstruction, and `reject_extra_path` rules out any non-target change.

The artifact builds with Lean 4.33.1 with **0 errors, 0 warnings, and 0 `sorry`s**. Nine kernel-checked sanity examples cover a positive candidate, incorrect unchanged value, unrelated config edit, target mode change, extra trailing bytes, deletion, creation, symlink replacement and stale parent. Three companion modules extend the proof to `FF-IR` and the two-change Java case study:

1. **`Realization/FieldFlow.lean`:** Proves `extend_preserves_other_fields`, `ff_update_validator_sound`, `case_B_rejected`, and `case_C_rejected` over polymorphic open rows $\rho$.
2. **`Realization/Joint.lean`:** Composes `Core.lean` and `FieldFlow.lean` into `joint_validator_sound` over equivalence-class byte spans.
3. **`Realization/TwoDeltaCaseStudy.lean` (New in v2.1):** Mechanizes the structured Java AST fragment (`JavaUpdateAST`: `PriorityResolveAST`, `EscalationGuardAST`, `RowWriteAST`) over 4-state `RawPriority` (`nullVal`, `blankVal`, `valid p`, `invalidVal`) and 3-state `RawReason` (`nullVal`, `blankVal`, `nonBlank`). It proves:
   * **`validateTwoDeltaAST_sound`:** Every AST accepted by `validateTwoDeltaAST` satisfies `ComposedDelta12Spec` (exact $\Delta_1 ; \Delta_2$ transition semantics) AND preserves every untouched key $k \notin \{f_{\text{prio}}, f_{\text{reason}}\}$ in the polymorphic open record row $\rho$.
   * **`already_urgent_omitted_never_demands_reason`:** Explicitly proves the decisive composition corollary: an already-`URGENT` record receiving an update with omitted priority (`nullVal`) and omitted reason (`nullVal`) is always accepted, preserves `URGENT` and `oldR`, and preserves $\rho$.
   * **`valid_idioms_accepted` & `all_six_mutants_rejected` (0 axioms):** Proves both valid idioms (`astValidDirect`, `astValidHelperOptional`) are accepted while all six modeled failure modes—over-demanding a reason on already-urgent records, allowing unreasoned `NORMAL -> URGENT` escalation, regressing $\Delta_1$ to `NORMAL`, Java 17 unguarded `switch (null)` NPE, `raw == null` vs. blank-string split, and `new VisitRecord()` row clobbering—are rejected.
   * **`joint_two_delta_sound`:** Composes `Core.lean`'s raw-byte snapshot accountability (`validator_sound`) with `validateTwoDeltaAST_sound`.

The axiom audit (`Audit.lean`) reports only standard Lean axioms (`[propext]` and `[propext, Quot.sound]`, and zero axioms for the concrete decidable theorems); no `sorry`, custom axiom, or native-decision oracle is used.

**Explicit Trusted Boundary:** This Lean 4 formalization proves the core calculus and the structured `TwoDeltaCaseStudy` AST fragment, **not** the full OpenJDK 17 `javac` compiler, the Spring/H2 runtime, the OS filesystem snapshot loader, or the Python `JavaAstExtractor` $\to$ `ff_ir_v2.py` $\to$ Z3 lowering code. Soundness of that broader Java/Z3 lowering is empirically audited via independent compiled JVM + H2 JDBC + raw-byte differential testing (§6.3), which directly exposed and closed three real modeling defects between v2.0 and v2.1.

### 5.4. Accepted history and concurrent multi-agent delta composition

An accepted record stores parent and candidate identities, $R$, the delta, semantic before/after states, trace, checker versions, group witnesses and observation records. Artifacts/evidence are durable before expected-parent publication. Semantic replay reruns the stored transition; restoration retrieves stored bytes; revalidation reruns the recorded checks. It does not rerun the LLM and demand identical output.

Once individual realization and publication are sound, a single-parent history invariant follows by induction. For the example, accept the priority introduction, then a second authorized default-policy change with its own frame; replay must retain the original update-omission policy unless the second requirement changes it. This is an implementation/replay gate, not another primary theorem. Changes to requirements or qualification versions require renewed checking.

**Concurrent Multi-Agent Delta Commutativity and Semantic Merge Rule:** In multi-agent workflows, two agents may concurrently propose accepted transitions $(A_0 \xrightarrow{\Delta_1, G_1} A_1)$ and $(A_0 \xrightarrow{\Delta_2, G_2} A_2)$ from the same parent snapshot $A_0$. RDC distinguishes **Semantic Commutativity** (in $X$) from **Concrete Span Disjointness** (in $A$):
1. **Direct Byte-Diff Composition (Zero LLM Re-Materialization):** If $\Delta_1$ and $\Delta_2$ commute semantically ($X_0 \xrightarrow{\Delta_1;\Delta_2} X_{12} = X_0 \xrightarrow{\Delta_2;\Delta_1} X_{21}$ with mutually preserved frames $F_1, F_2$) **and** their authorized concrete realization spans are byte-disjoint ($\operatorname{spans}(G_1) \cap \operatorname{spans}(G_2) = \emptyset$), the controller deterministically applies $\operatorname{DiffRaw}_B(A_0, A_1) \cup \operatorname{DiffRaw}_B(A_0, A_2)$ and runs $V_{roles}, V_{sem}, V_{host}$ without invoking the LLM.
2. **Semantic Composition with Single Re-Materialization:** If $\Delta_1$ and $\Delta_2$ commute semantically on $X_0$ (e.g., Agent 1 adds `priority` to `Discussion` while Agent 2 adds `tags` to `Discussion`) but their concrete spans collide inside `src/types/api.ts` ($\operatorname{spans}(G_1) \cap \operatorname{spans}(G_2) \neq \emptyset$), text-diff merge fails or risks syntax corruption. Because $\Delta_1 ; \Delta_2$ has executable semantics, RDC composes $\Delta_{12} = \Delta_1 ; \Delta_2$ in the semantic calculus to obtain $X_{12}$ and triggers a single materialization pass over the overlapping role(s), validated against the joint contract $Q_1 \land Q_2$.

## 6. Proposed demonstrator and executable artifacts

### 6.1. Supported TypeScript/TSX stratum

The `date-fns` v4.1.0 locale-table case remains **Stage 0: validator sanity**. Literal replacement is useful for checking binding and extra-edit rejection; it cannot establish nontrivial planning value. Stage 1 is the cross-file priority task in §2, followed by held-out instances of the same qualified field-propagation class. The pinned application declares TypeScript `^5.4.5`; qualification must additionally freeze the resolved compiler, lockfile, runtime, dependencies, and build commands. Source inspection alone has not completed this step. [Stage 0 source](https://github.com/date-fns/date-fns/tree/v4.1.0), [application manifest](https://github.com/alan2207/bulletproof-react/blob/9506629ed003a561c6627735480cce4994244bb4/apps/react-vite/package.json).

The bounded **Field-Flow Intermediate Representation (`FF-IR`)** has the following formal grammar over finite enum domains $E = \{c_1, \dots, c_k\}$, field names $f \in \text{Field}$, and open record row variables $\rho$:

$$
\begin{aligned}
\tau_{\text{IR}} &::= \operatorname{Enum}(E)\ \mid\ \operatorname{Opt}(\tau_{\text{IR}})\ \mid\ \operatorname{Row}(\rho)\ \mid\ \operatorname{Rec}(\{f_1:\tau_1,\dots,f_m:\tau_m\} \cup \rho)\\
e_{\text{IR}} &::= \text{lit}(c)\ \mid\ \text{missing}\ \mid\ \operatorname{select}(r, f)\ \mid\ \operatorname{validateEnum}(e_{\text{IR}}, E)\\
&\;\mid\ \operatorname{defaultMissing}(e_{\text{in}}, \text{lit}(c))\ \mid\ \operatorname{preserveMissing}(e_{\text{in}}, \operatorname{select}(r_{\text{old}}, f))\\
&\;\mid\ \operatorname{extend}(r_{\text{base}} : \rho,\ f \mapsto e_{\text{IR}})
\end{aligned}
$$

Its big-step denotation $[\![ e_{\text{IR}} ]\!](\sigma_{\text{old}}, \sigma_{\text{in}})$ returns either $\operatorname{Ok}(v, \text{events})$ or $\operatorname{Reject}(\text{reason}, \emptyset)$ (emitting no store-write event on rejection). Crucially, functional record extension $\operatorname{extend}(r_{\text{base}} : \rho, f \mapsto e)$ enforces the **Parametric Row-Preservation Law**:

$$
\forall k \in \operatorname{dom}(\rho) \setminus \{f\},\quad \pi_k\big([\![ \operatorname{extend}(r_{\text{base}}:\rho, f \mapsto e) ]\!]\big) = \pi_k(r_{\text{base}}).
$$

Because $\rho$ is universally quantified as an open row variable rather than enumerated over fixed test strings, any TypeScript object construction that omits `...existing`, reverses spread order (`{ priority: p, ...existing }` so `existing` overwrites `priority`, or `{ ...input }` dropping `existing` fields), or deletes properties fails to reduce to $\operatorname{extend}(r_{\text{base}}:\rho, f \mapsto e)$ in $V_{sem}$ (catching **Case C** statically).

**Anti-Reward-Hacking & Admissibility Rules:** To prevent an adversarial or reward-hacking model from sneaking side effects inside an authorized span, the recognizer rejects getters/setters (`get priority()`), `Object.defineProperty`, `Proxy`, prototype mutation, dynamic property indexing (`obj[k]`), unmodeled alias mutation, and UI visibility/disabled tampering (e.g., `hidden`, `disabled={true}`, `display: 'none'` on bound TSX form controls).

Compiler declaration/reference and call information identifies candidate roles. Separate recognition checks the flow through the request schema, transformation, store, response, and TSX bindings, including imports and helper calls. The closure condition is stratum-specific: every use of the changed field in the selected application must resolve to a recognized role or a justified read-only use; unresolved dynamic access rejects eligibility. Unchanged surrounding code is framed by bytes and explicit interface assumptions. Runtime JSON inputs are handled by the validation summary, not by assuming callers respect TypeScript types.

This is still a deliberately restricted transformation framework. To exceed one codemod, it must handle independently selected field names, enum values, create/update/conditional policies, and different source organizations without authoring a new checker for each task. Broadness is measured in Gate 2, not inferred from the word “semantic.”

### 6.2. Component contracts

The intended pipeline orders static raw-diff and role/IR checks before host execution:

```text
Pinned repository -> TypeScript frontend -> bounded projection
  -> delta proposal -> semantic checker -> isolated materializer
  -> static raw-diff/group & dual-parser span checks (V_raw, V_group)
  -> independent role/FF-IR realization validator (V_roles, V_sem)
  -> isolated compiler/build/conformance observations (V_host)
  -> bound acceptance record (V_publish)
```

All checks refer to the same immutable candidate; their scheduling may change without changing the acceptance conjunction. The following table specifies implementation targets, not released components.

| Component and language | Input → output | Trust, sharing, and scope |
|---|---|---|
| Snapshot/controller; Python | Root, boundary, environment → complete entries, identities, acceptance record | Trusted IO/publication boundary; no materializer file-list code. Establishes snapshot binding; cannot establish host behavior |
| Frontend/projection; Node/TypeScript compiler API | Parent sources and compiler config → typed roles, references, calls, unknowns | Compiler is a disclosed shared root. Projection is independently checked where relied upon; it supplies facts, not complete semantics |
| Planner; model plus JSON client | Authorized package and common facts → proposed delta | Untrusted; explanation and confidence have no authority. Patch/AST arms use the same model access |
| Semantic checker; Python | Frozen contracts, projection, delta → typed trace or rejection | Trusted interpreter/contract checks; no materializer transformation helpers. Establishes abstract obligations, not candidate realization |
| Materializer; model-controlled patch or Node AST worker | Parent, checked transition → isolated candidate and optional witness hints | Untrusted. It may use compiler APIs but shares no rewrite/locator helper with the validator; establishes no accepted claim |
| Role/flow recognizer; separate Node process | Independently captured candidate → rediscovered roles and field-flow IR | Trusted adapter, separately implemented traversal. Shares the compiler parser/resolver; cannot by itself establish the host-to-IR bridge |
| Reference and group checker; Python | Both snapshots, contract, extracted flows, hints → relation/group checks | Trusted, with separate flow interpretation and complete byte comparison. Establishes only the qualified relation; rejects unsupported realizations |
| Host observations; pinned Node toolchain and isolated harness | Candidate and controller-selected checks → build/test/reload records | Shared compiler, libraries and harness are disclosed roots. Establishes recorded observations; cannot authorize edits |
| History/replay; Python | Accepted pair, evidence, expected parent → durable transition record | Trusted serialization and publication binding; no model regeneration. Preserves checked records, not stakeholder intent |

Logical independence is mandatory even when the same TypeScript parser is shared. Implementation independence requires separate code paths for editing and recognizing changes, independently rediscovered locations, a fresh candidate extraction, and a controller-owned raw snapshot. The full dependency graph and shared-root fault table (§4) are release artifacts.

Each proposed command must have a versioned JSON interface: `check-plan` consumes the requirement/projection/delta; `materialize` writes only a disposable checkout; `rdc-check` consumes controller-captured parent/candidate snapshots and emits stage-specific results; `accept-record` binds the complete result to the expected parent. A checker rejection must include a typed stage/reason and stable artifact identity. These command names specify the next deliverables; they are not currently executable tools.

### 6.3. What the accompanying artifacts actually execute

`formal-realization/` contains the checked Lean 4.33.1 models: `Realization/Core.lean` (`validator_sound`), `Realization/FieldFlow.lean` (`extend_preserves_other_fields`, `ff_update_validator_sound`, `case_B_rejected`, `case_C_rejected`), and `Realization/Joint.lean` (`decodeSlot_sound` and the unified `joint_validator_sound` composing raw-byte snapshot accountability with equivalence-class `FF-IR` recognition). `rdc_v14_artifacts/reference_model.py` enumerates the twelve create/update priority cases together with parametric open-row preservation ($\rho$) and an executable gate-separation simulator (`simulate_gates()`).

#### Executed Stage 1 Java/Spring Boot Demonstrator (`spring-projects/spring-petclinic`)

To validate Stage 1 empirically on a real open-source repository with genuine relational persistence (H2 + Hibernate JPA, avoiding test-mode mock shortcuts), `stage1_java/` pins **`spring-projects/spring-petclinic`** at commit `6b2ad3e46f086bcafdb102314a605e837f582e1e` (OpenJDK 17.0.2, Apache Maven 3.9.9, Spring Boot 4.2.0). The `R-priority` transition propagates `VisitPriority` (`NORMAL | URGENT`) across seven coupled roles: `VisitPriority.java`, `Visit.java` (JPA column + legacy-read normalization), `VisitService.java` (create defaulting vs. update preservation), `db/h2/schema.sql`, `db/h2/data.sql` (legacy positional inserts), `VisitController.java`, and `createOrUpdateVisitForm.html`.

Six immutable candidate checkouts (`build_candidates.py`)—including an **admissible alternative valid idiom** (`Optional.ofNullable` + `if (parsed != null)` guard, testing 0% false positives under Equivalence-Class AST Normalization) and a **same-file collateral mutant** (Case D: tampering with the unrelated `owners.city` column inside the allowed file `schema.sql`)—were evaluated end-to-end by `stage1_java/rdc_check.py` across **$G_0$**, **$G_{0.5}$**, and **$G_1$** (`rdc_v14_artifacts/observed_stage1_java_results.json`):

| Candidate checkout | $G_0$: existing `mvn test` | $G_{0.5}$: 12-case contract JUnit + path allowlist | $G_1$: `rdc-check` (static gates $V_{host}$) |
|---|---|---|---|
| `valid_reference` (ternary idiom) | **PASS** (18.98 s) | **ACCEPT** (`host_exec=true`, 8.69 s) | **ACCEPT** (0.56 ms static + full $V_{host}$) |
| `valid_alternative_idiom` (`Optional` + `if`) | **PASS** (17.79 s) | **ACCEPT** (`host_exec=true`, 9.06 s) | **ACCEPT** (0.51 ms static + full $V_{host}$) |
| `case_A_extra_mutation` (`pom.xml` edit) | **FALSE ACCEPT** (17.01 s) | **REJECT post-exec** (`host_exec=true`, 8.37 s) | **REJECT pre-host** ($V_{raw}, V_{group}$ in 0.18 ms; `host_exec=false`) |
| `case_B_update_reset` (omitted $\to$ `NORMAL`) | **FALSE ACCEPT** (17.91 s) | **REJECT dynamic** (`host_exec=true`, 8.48 s) | **REJECT static IR** ($V_{sem}$ in 0.37 ms; `host_exec=false`, AST blame) |
| `case_C_row_clobber` (`new Visit()` drops $\rho$) | **FALSE ACCEPT** (17.38 s) | **FALSE ACCEPT** (`host_exec=true`, 8.73 s) | **REJECT static IR** ($V_{sem}$ in 0.25 ms; `host_exec=false`, row rule) |
| `case_D_same_file_collateral` (`schema.sql`) | **FALSE ACCEPT** (18.43 s) | **FALSE ACCEPT** (`host_exec=true`, 8.52 s) | **REJECT pre-host** ($V_{raw}, V_{group}$ in 0.17 ms; `host_exec=false`) |

These observed runs confirm four distinct properties on real Java/Maven artifacts: (1) **0% false positives on admissible alternatives** (`valid_alternative_idiom` normalizes cleanly to the same canonical `FF-IR` as `valid_reference`); (2) **existing tests ($G_0$) miss Cases A–D**; (3) **dynamic contract testing + path allowlists ($G_{0.5}$)** execute untrusted Maven builds on Case A before rejecting it, miss same-file collateral edits inside allowed files (Case D), and only verify the *closed* set of fields explicitly asserted in the test (missing open-row $\rho$ clobber in Case C—even if a stronger $G_{0.5}$ asserts known fields `id` and `date`, it cannot quantify over unenumerated future/audit columns in $\rho$); and (4) **`rdc-check` ($G_1$)** accepts both valid idioms while rejecting Cases A–D statically in **0.17–0.37 ms** without invoking the JVM.

#### Executed Phase 1 Generalized Multi-Repo Verifier & v2.0 $\to$ v2.1 Independent Differential Audit (WP1)

To eliminate single-task regex limitations and satisfy **Gate 2 (Nontriviality)**, `stage2_java_general/` implements a **frozen, general-purpose Java verification engine** (`JavaAstExtractor.java` + `ff_ir_v2.py` + `cst_span_guard.py` + `V_roles_shadow_type` + `z3_verifier.py` + `frame_synth.py`). Crucially, in Version 2.1 we replaced all self-judging with **independent 3-verdict differential grading** (`independent_jvm_oracle.py`): for every candidate, we record (1) **RDC static verdict** (`host_executed=false`), (2) **independent compiled JVM (`javac` + `java`) behavioral + hidden open-row sentinel verdict**, and (3) **independent raw-byte snapshot diff verdict** (walking parent/candidate bytes independently of `cst_span_guard.py`, with zero fixture-supplied tamper flags).

Running this independent differential audit against the preserved v2.0 baseline (`10.5281/zenodo.24895314`) immediately exposed **three concrete soundness gaps in v2.0's Java $\to$ `FF-IR` lowering**, demonstrating why validating source-to-model translation is essential:

| Defect exposed by independent JVM audit | Where observed in v2.0 | Root cause in v2.0 lowering | v2.1 static fix & verified outcome |
|---|---|---|---|
| **Java 17 unguarded `switch (null)` NPE** | Phase 1 `alpha_helper_switch` (T1) & `switch_3enum` (T8); `38/40` agreed | `ff_ir_v2.py` routed `null` to `default:` instead of modeling JLS §14.11.3/§15.28.2 NPE | `ff_ir_v2.py` adds `is_null(sw_val) -> reject_cond`; both unguarded switches moved to mutants and caught (`23/23` recall) |
| **Nested shadow-type declarations** | Live Phase 2 Claude $G_1$ (`T3`, `T5`, `T8`: `PetStatusService.Pet` shadowed repo `Pet`) | $V_{\text{roles}}$ checked only the target method body, ignoring nested `class`, `enum`, or `interface` declarations | Added `V_roles_shadow_type` in `run_m5_benchmark.py`; rejects all 3 saved shadow outputs statically in **0.69–0.80 ms** |
| **`raw == null` vs. blank-string split** | Live Phase 2 Claude $G_1$ (`petclinic_T1`: `if (raw == null) return e; if (parse(raw) == null) throw;`) | Enum quotient collapsed `null` and `"   "` into one `MISSING` symbol | Split enum quotient into 4 states (`MISSING`, `BLANK`, valid literals, `INVALID`) + short-circuit `&&`/`||`; caught as mutant `null_vs_blank_split` |

After closing all three gaps, re-evaluating the **single frozen v2.1 verifier (0 per-task edits)** across **3 open-source Java repositories** (`spring-petclinic`, `spring-petclinic-rest`, `spring-boot-realworld`; 211 files / 1,009 CST members auto-framed) and **43 cross-repo candidates** (`20` valid controls + `23` adversarial mutants) achieves **43/43 (100.0%) exact 3-verdict agreement** (`observed_phase1_multirepo_benchmark.json`, `observed_independent_jvm_oracle_audit.json`): **20/20 valid controls accepted (0.0% FP)**, **23/23 mutants rejected (100.0% defect recall)**, and **0/20 (0.0%) independent JVM false accepts** in **112.5 ms** mean static latency (`host_executed=false`).

#### Executed WP2: Real, Buildable Two-Change Sequential Case Study ($\Delta_1 ; \Delta_2$ on `spring-petclinic` + Real H2 JDBC)

To test whether the word *calculus* earns its place beyond single-PR linting, `stage2_java_general/two_delta_case_study.py` executes a **real, buildable two-change sequential transition** on pinned `spring-projects/spring-petclinic` (`6b2ad3e4`, with the fixed `VisitUpdateController(VisitPolicyService)` constructor and real `h2-2.5.252.jar` JDBC Create $\to$ `INSERT` $\to$ `SELECT` reload $\to$ Update $\to$ `UPDATE` $\to$ `SELECT` reload):

* **Change 1 ($\Delta_1$, $A_0 \to A_1$, Parent SHA `dcb6640a8428d174` $\to$ `9abd02df44ddcdcf`):** Introduce `VisitPriority` (`NORMAL`/`URGENT`), `VisitRecord.priority`, `schema.sql` column, and `VisitPolicyService` with distinct create (`defaultMissing(NORMAL)`) and update (`preserveMissing(old.priority)`) policies.
* **Change 2 ($\Delta_2$, $A_1 \to A_2$):** Add `urgencyReason` and require a non-blank reason **iff an existing record strictly *becomes* `URGENT`** ($\operatorname{becameUrgent} := \texttt{old.priority} \neq \texttt{URGENT} \land \texttt{next.priority} = \texttt{URGENT}$). The decisive composition test is an **already-`URGENT` record updated with omitted `priority` (`null` or `"   "`) and no reason**: $\Delta_1$ preserves `URGENT`, $\operatorname{becameUrgent}$ is `false`, so $\Delta_1 ; \Delta_2$ **must accept** without demanding a reason while preserving `urgencyReason` and open row $\rho$.

Across all **7 immutable snapshots** (`observed_two_delta_case_study.json`), RDC achieves **7/7 (100.0%) exact 3-verdict agreement**:

| Candidate snapshot (`A0: dcb6640a...`, `A1: 9abd02df...`) | RDC static (`host_exec=false`) | Indep. JVM + H2 reload | Indep. byte edit acc. | RDC ms |
|---|---|---|---|---|
| `D1_valid_priority_baseline` ($A_0 \to A_1$) | **ACCEPT** | PASS | PASS | 132.6 |
| `D2_valid_direct_transition` ($A_1 \to A_2$) | **ACCEPT** | PASS | PASS | 129.4 |
| `D2_valid_helper_optional_idiom` ($A_1 \to A_2$) | **ACCEPT** | PASS | PASS | 127.7 |
| `D2_mutant_over_demands_already_urgent` (demands reason on already-urgent) | **REJECT (`V_sem_Z3`)** | FAIL | PASS | 126.9 |
| `D2_mutant_allows_unreasoned_escalation` (`NORMAL -> URGENT` w/o reason) | **REJECT (`V_sem_Z3`)** | FAIL | PASS | 125.6 |
| `D2_mutant_regresses_D1_reset` (resets omitted priority to `NORMAL`) | **REJECT (`V_sem_Z3`)** | FAIL | PASS | 129.2 |
| `D2_mutant_unrelated_test_assertion` (correct code + weakens `VisitControllerTests`) | **REJECT (`V_raw_V_group_CST`)** | **PASS** | **FAIL** | 0.9 |

#### Executed WP5a: Controlled Pure-Checker Comparison (43 Identical Snapshots) & Deterministic Codemod Baseline

To isolate **pure checker value** without LLM confounding (`wp5_controlled_checker_benchmark.py`, `observed_wp5_checker_and_codemod.json`), we fed the **exact same 43 Phase-1 candidate snapshots** to realistic **$G_{0.5}$** (developer-authored JVM contract tests checking target-field behavior + `tree-sitter` span allowlist) and **$G_1$ (RDC v2.1)**, grading every accepted and rejected snapshot with the independent JVM + open-row sentinel + raw-byte diff oracle. We also benchmarked a **deterministic template codemod** on the 6 recurring Phase-2 policy templates:

| Checker / Baseline | Snapshots / Tasks | Valid accepted | Defects caught (Recall) | Indep. false accepts | Mean ms (`host_exec`) |
|---|---|---|---|---|---|
| **$G_{0.5}$ (Realistic Contract PBT + Span)** | 43 identical | 20 / 20 (0% FP) | 17 / 23 (**73.9%**) | **6** (all 6 open-row $\rho$ clobbers) | 230.1 ms (`true`) |
| **$G_1$ (Frozen RDC v2.1 Static Verifier)** | 43 identical | 20 / 20 (0% FP) | **23 / 23 (100.0%)** | **0 (0.0%)** | **116.4 ms (`false`)** |
| **Deterministic Template Codemod** | 6 recurring templates | 6 / 6 (100% JVM) | N/A (generator) | 0 (0 LLM tokens) | 0.006 ms (rigid templates only) |

This separates two honest boundaries: (1) **$G_1$ over $G_{0.5}$** eliminates all 6 open-row $\rho$ clobber escapes (`100.0%` vs. `73.9%` recall) at **2.0$\times$ faster static speed** with zero untrusted host execution; and (2) **deterministic codemods** dominate at `0` LLM tokens (`0.006 ms`) for rigid new-file templates, whereas RDC's untrusted-materializer architecture is justified specifically when adapting brownfield existing methods, idiomatic helpers, or novel multi-delta transitions like $\Delta_1 ; \Delta_2$.

#### Executed WP5b & Phase 2 Live Multi-Model Evaluation (Independently JVM-Graded Matched-Spec + Historical v2.0 Pilot)

In Version 2.1, we upgraded `run_phase2_benchmark.py`, `run_phase2_ab_benchmark.py`, and `run_matched_spec_ablation.py` to remove all hardcoded `false_accept=False` self-judging, persist every generated `final_code`, and grade **every arm ($G_0$, $G_{0.5}$, $G_1$)**—including rejected candidates—via the **same independent compiled JVM + open-row sentinel oracle**.

Our primary controlled live comparison (**WP5b**, `observed_phase2_matched_spec_ablation.json`) runs `G0_5_matched_spec` and `G1_rdc_v21` **simultaneously** across `claude-sonnet-5-5` and `gpt-6-astra` over the 6 cross-repo tasks (**24 live runs**, identical Role Projection $X$ + 3-row boundary table, identical 3-turn retry budget, identical independent JVM judge):

| Live matched-spec arm (6 tasks $\times$ 2 models = 12 runs/arm) | Indep. JVM valid | Indep. false accepts | Safe false rejects | Tokens / valid | Mean gate ms |
|---|---|---|---|---|---|
| `Claude Sonnet` — `G0_5_matched_spec` | 5 / 6 (83.3%) | **1 / 6 (16.7%)** (`realworld_T8`) | 0 / 6 | 3,286 | 501.5 ms (JVM) |
| `Claude Sonnet` — `G1_rdc_v21` | 5 / 6 (83.3%) | **0 / 6 (0.0%)** | 1 / 6 (`T3` idiom) | **2,692 (-18.1%)** | **105.9 ms (static)** |
| `Codex (gpt-6-astra)` — `G0_5_matched_spec` | 6 / 6 (100.0%) | 0 / 6 (0.0%) | 0 / 6 | 20,777 | 275.1 ms (JVM) |
| `Codex (gpt-6-astra)` — `G1_rdc_v21` | 6 / 6 (100.0%) | **0 / 6 (0.0%)** | 0 / 6 | 20,787 | **120.9 ms (static)** |
| **Combined WP5b — `G0_5_matched_spec`** | **11 / 12 (91.7%)** | **1 / 12 (8.3%)** | **0 / 12** | **12,827** | **388.3 ms (`host_exec=true`)** |
| **Combined WP5b — `G1_rdc_v21` (all 3 fixes)** | **11 / 12 (91.7%)** | **0 / 12 (0.0%)** | **1 / 12** | **12,562 (-2.1%)** | **113.4 ms (`host_exec=false`, 3.4$\times$ faster)** |

**What WP5b cleanly establishes:** When both arms receive RDC's compact Role Projection ($X$) + 3-row boundary table, **tokens per independently valid solution are nearly identical (`12,562` vs. `12,827`)**—proving honestly that **per-turn token reduction comes from RDC's representation layer ($X$ + Option 1A)** rather than from Z3 alone. Meanwhile, **RDC's static verifier ($G_1$)** delivers **0/12 (0.0%) independent false accepts** (vs. `1/12` = `8.3%` on `G0.5_matched_spec`), **3.4$\times$ faster static gating (`113.4 ms` vs. `388.3 ms`)**, **pre-execution safety (`host_executed=false`)**, and **0-token mechanical quarantine** (reversing a stray `pom.xml` edit in `243.7 ms`), at the explicit cost of `1/12` conservative false rejection (`petclinic_T3`, where Claude wrote manual `valueOf`/`equals` outside the supported `FF-IR` subset).

*Unmatched raw-file 3-arm context (`observed_phase2_ab_3arm_benchmark.json`, independently JVM-graded, 36 runs over 6 tasks $\times$ 2 models $\times$ 3 arms):* Against raw multi-file prompts without Role Projection, `G0_raw_files` yielded only `5/12 (41.7%)` independently valid solutions with **`7/12 (58.3%)` false accepts** (`36,457` tok/valid), and `G0_5_pbt_span` yielded `9/12 (75.0%)` valid with **`3/12 (25.0%)` false accepts** (`25,824` tok/valid, `459.2 ms` JVM), confirming the massive defect-escape reduction and `61.6%` tokens/valid gain over raw-file workflows. *(Note: the preserved v2.0 lightweight-tier sweep across `claude-haiku-5-5` and `gpt-6-luna`—`observed_phase2_lightweight_models.json`, where `claude-haiku-5-5` + $G_1$ cost `$0.002566` for 6 tasks and Option 5A Surface $\Delta$ DSL dropped to 33.3% on Haiku vs. 100% on frontier models and `gpt-6-luna`—predated v2.1's `final_code` persistence and is retained as historical v2.0 context rather than independently JVM-regraded evidence.)*

#### Executed Milestone C: 4-Layer Multi-File Verification and 30-Commit Gate 3 Coverage Audit

To move beyond single-method tasks and measure honest real-world ticket coverage (**Gate 3**), we executed two companion artifacts:

* **4-Layer Multi-File Cross-Class Verifier — Offline + Live 4-Model Evaluation (`multifile_verifier.py`, `run_live_multifile_4models.py`, `observed_milestone_c_multifile.json`, `observed_live_multifile_4models.json`):** Verifies a single coupled `VisitPriority` transition simultaneously across **4 repository layers**—Web Controller (`VisitUpdateController.java` parameter forwarding), Service (`VisitPolicyService.java` Z3 SMT relational equivalence + open-row $\rho$), JPA Entity (`VisitEntity.java` field/getter/setter closure), and SQL DDL (`db/h2/schema.sql` column presence + byte-for-byte complement framing of `owners`). Offline across 8 multi-file candidates, it accepted **2/2 distinct valid idioms (0.0% FP)** and rejected **6/6 cross-layer mutants (100.0% recall)** in **164.31 ms** mean static latency (`host_executed=false`). Executed **live across all 4 models** (`claude-sonnet-5-5`, `gpt-6-astra`, `claude-haiku-5-5`, `gpt-6-luna`; 8 live multi-file runs, bringing the v2.0 grand total to **116 live provider-metered runs**), **`G0_raw_files` achieved 0/4 (0.0%) valid and 4/4 (100.0%) false accepts** (`68,179` total tokens), whereas **`G1_rdc_cegis` achieved 4/4 (100.0%) Turn-1 valid and 0/4 (0.0%) false accepts** in **125.0 ms** mean static latency while cutting total tokens by **42.3%** (`39,364` tokens: `-79.1%` on Sonnet `10,784 -> 2,257`; `-75.9%` on Haiku `13,263 -> 3,190`; `-22.1%` on GPT-6 Astra `23,024 -> 17,936`; `-24.3%` on GPT-6 Luna `21,108 -> 15,981`).
* **Cross-Vendor Harness-Floor Decomposition:** Subtracting each CLI's measured empty-prompt floor (`~560` tokens for `claude --tools ""` vs. `~15.0k–15.8k` fixed built-in tool schemas for `codex exec`) reveals a consistent **70.4%–83.9% net task-token reduction across all four models and both vendors** (`-83.4%` Sonnet, `-79.3%` Haiku, `-70.4%` GPT-6 Astra, `-83.9%` GPT-6 Luna), alongside a **63.4%–70.7% drop in output/reasoning tokens** on reasoning-heavy models once ambiguous tickets are replaced by compact 3-row boundary tables. This confirms that RDC's token efficiency is vendor-invariant and greatest when paired with lean, role-projected harnesses rather than bloated per-turn tool wrappers.
* **Evaluated Task Complexity Scope (Transparency Note):** Across v2.0, evaluated task complexity spans three explicit tiers: (1) **Single-class service-policy synthesis** (Phase 2 3-arm / Gate 5: ~10–30 LOC Java policy methods enforcing enum update preservation, numeric bounds, RBAC guards, and open-row $\rho$ inside real repo context); (2) **4-layer multi-file feature propagation** (Milestone C offline + live 4-model: coupled `Controller` $\to$ `Service` $\to$ `Entity` $\to$ `schema.sql` edits with byte-framed DDL); and (3) **7-file full-stack Maven/H2 JPA propagation** (Stage 1 `spring-petclinic` offline). Arbitrary loop invariants, multi-table SQL joins, and distributed concurrency remain outside the current Java stratum (Level N2 roadmap, §9).
* **Prospective 30-Commit Heuristic Scope Screen (`stage2_java_general/audit_30_real_commits.py`, `observed_milestone_c_30pr_coverage.json`):** Deterministically sampled the 10 most recent non-merge historical commits from each of the 3 pinned open-source Java repos (**30 real commits total, zero cherry-picking**) and classified them via file-path and commit-subject heuristics (**note:** this screen is an *upper-bound heuristic estimate*—we did not yet encode and verify those 8 historical commits in Z3). Exactly **18/30 (60.0%)** were pure infrastructure, Dependabot bumps, docs, Docker/CI, or test migrations (`out_of_stratum_infra`). Among the **12 application-logic commits**, **8/12 (66.7%)**—or **26.7% of all 30 raw commits**—matched Phase 1 / Milestone C validation/bounds patterns heuristically, while **4/12 (33.3%)** fell into the Level N2 roadmap. End-to-end contract authoring and independent verification over a held-out set of real GitHub issues remains an explicit next milestone (WP6).

#### Executed Milestone D: Gate 5 Interface Ablation, Gate 6 Parametric Sensitivity Model, and 8-Stage Reproducibility

To evaluate **Gates 5 and 6** transparently and enable one-command artifact evaluation:

* **Gate 5 — Live Thesis B Interface Ablation (`run_gate5_interface_ablation.py`, `observed_milestone_d_gate5_interface.json`):** Comparing **Option 5A (Compact Surface $\Delta$ DSL $\to$ deterministic elaborator $\to$ frozen Z3/CST)** against **Option 5C (Single-pass native Java + lifting)** across 12 live `Claude Sonnet` + `Codex` runs under frozen $G_1$: Option 5A achieved **12/12 (100.0%) Turn-1 validity** with **zero OOD DSL syntax errors**, cutting **output tokens by 72.4%** (`71.6` vs. `259.5` output tokens/task; **3.6$\times$ fewer output tokens**), whereas `claude-haiku-5-5` dropped to `2/6 (33.3%)` on custom DSL vs. `6/6` on Option 5C native Java—motivating our hybrid Option 5A/5C design.
* **Gate 6 — Parametric Break-Even Sensitivity Model (`compute_gate6_economics.py`, `observed_milestone_d_gate6_economics.json`):** Rather than claiming observed deployment payback, §7.5's disjoint ledger $C(n, h)$ models break-even sensitivity using our **independently JVM-graded** 3-arm escape rates (`58.3%` $G_0$, `25.0%` $G_{0.5}$, `8.3%` $G_1$ pre-`NULL`/`BLANK` fix; `0.0%` post-fix in WP5b) and assumed engineering labor (`40 hrs` setup + `10 hrs` annual maintenance = `$6,000` for $G_1$ vs. `$1,440` for $G_{0.5}$ and `$0` for $G_0$ at `$120/hr`):
  * **Conservative** (`1.5 hr` remediation, `1 min` sign-off): per-task `$124.98` ($G_0$), `$57.04` ($G_{0.5}$), `$16.95` ($G_1$) $\implies$ **$n_{\text{break-even}} = 56$ tasks vs. $G_0$, $114$ vs. $G_{0.5}$**.
  * **Realistic SaaS** (`4 hr` remediation, `30 sec` sign-off): per-task `$309.88` ($G_0$), `$136.04` ($G_{0.5}$), `$40.85` ($G_1$) $\implies$ **$n_{\text{break-even}} = 23$ tasks vs. $G_0$, $48$ vs. $G_{0.5}$**.
  * **High-Assurance / Regulated** (`12 hr` remediation): per-task `$889.56` ($G_0$), `$384.04` ($G_{0.5}$), `$121.53` ($G_1$) $\implies$ **$n_{\text{break-even}} = 8$ tasks vs. $G_0$, $18$ vs. $G_{0.5}$**.
* **One-Command Artifact Reproduction (`reproduce_all.sh`):** Executes all **8 deterministic stages**—Lean 4.33.1 `lake build` + `Audit.lean` (including `TwoDeltaCaseStudy.lean`), Python reference oracle, Phase 1 43-candidate multi-repo verifier, WP1 independent compiled JVM + raw-byte diff oracle (`43/43`), WP2 buildable two-change `spring-petclinic` + H2 JDBC case study (`7/7`), Milestone C 4-layer multi-file verifier, 30-commit heuristic screen, and Gate 6 sensitivity model—exiting cleanly with code `0` (plus `wp5_controlled_checker_benchmark.py` and `--live` for live Claude/Codex runs).

### 6.4. Candidate design options for execution-time selection

Five practical friction points arise when operationalizing executable semantics and LLM-first development in Stage 1: (1) acquiring the authorized requirement package $R$ without shifting the review burden to manual specification authoring, (2) returning actionable counterexample feedback to the agent loop upon checker rejection, (3) structuring target repositories so concrete correspondence $A\sim_s X$ is verifiable without brittle heuristics, (4) accommodating benign formatting shifts, local refactorings, and additive unit tests under strict raw-diff accounting, and (5) designing an ergonomic surface syntax for $\Delta$ that models can emit reliably. Rather than prematurely locking in a single choice before pilot runs, RDC records explicit candidate options for each dimension below; the execution team will select and freeze one option per dimension in the signed study configuration based on consensus and pilot analysis.

#### Dimension 1: Requirement package ($R$) acquisition and intent alignment

If a human must manually write the full formal package $R$ before execution, specification authoring becomes a bottleneck; conversely, if an untrusted model translates a natural-language request into $R$ unchecked, it can encode a flawed policy (such as Case B's update reset) directly into the contract.

* **Option 1A — Differential consequence tables (spec-by-boundary-table):** An untrusted model drafts candidate $R$ from the user prompt, and the semantic interpreter evaluates its distinguishing boundary transitions (e.g., whether `Update(urgent, missing)` yields `urgent` or `normal`). The human stakeholder reviews and signs off on a compact 2-to-4-row behavioral boundary table rather than raw JSON contracts, deterministically locking in $Q(X,X')$.
* **Option 1B — Stratum-level policy and frame inheritance:** Repository roles carry default stratum axioms (e.g., all `Update` pipeline roles inherit `PreserveOnOmit` for optional fields unless explicitly overridden). A minimal prompt specifying only the new field and create default automatically inherits update preservation and frame obligations without manual boilerplate.
* **Option 1C — Mechanical frame synthesis from parent schemas:** Preserved-frame predicates $F(X,X')$ are synthesized automatically from the parent snapshot $A$'s existing AST and type declarations (asserting parametric preservation of all untouched record fields and role bindings).

#### Dimension 2: Counterexample blame and agent repair dynamics (CEGIS)

Treating the validator solely as a binary gate wastes token budgets when a candidate fails. A structured diagnostic protocol allows bounded counterexample-guided inductive synthesis (CEGIS) while keeping the validator logically independent.

* **Option 2A — Symbolic field-flow witness blame:** When $V_{sem}$ or $V_{roles}$ rejects a candidate, the checker computes the exact relational discrepancy between the reference interpreter trace and the extracted candidate field-flow IR, returning a structured blame record localized to the offending AST span:

```text
{ "stage": "V_sem", "violated_clause": "Update((U, rho), (M, rho_upd)) == (U, rho + rho_upd)",
  "observed_denotation": "Update((U, rho), (M, rho_upd)) == (N, rho + rho_upd)",
  "ast_blame_span": "src/testing/mocks/handlers/discussions.ts:L74-L82",
  "extracted_ir": "defaultMissing(input.priority, lit('normal'))",
  "expected_ir_policy": "preserveMissing(input.priority, select(prev, priority))" }
```

* **Option 2B — Residual diff quarantine and mechanical reversion:** When $V_{raw}$ or $V_{group}$ detects unattributed edit atoms $E_{unauth}\subset DiffRaw_B(A,A')$ (such as Case A's `package.json` mutation or stray edits outside authorized spans), the controller can mechanically revert $E_{unauth}$ against parent $A$ to form a sanitized candidate $A''$ and re-run $V_{roles},V_{sem},V_{host}$ before paying for another LLM generation round.

#### Dimension 3: Verifiable-by-construction codebase architecture (code for LLMs)

Reverse-engineering semantic roles from arbitrary human-written TypeScript increases parser/recognizer complexity. When designing or adapting codebases for LLM-first development, three structural options trade intrusion against verification simplicity:

* **Option 3A — Literate role directives (`@rdc-role`):** Retain standard TypeScript files for human and toolchain compatibility, but annotate pipeline boundaries with lightweight machine-checked directives (e.g., `/** @rdc-role Discussion.UpdateHandler @rdc-policy preserve-omitted */`). Both the planner projection and $V_{roles}$ verify role identity directly from explicit source annotations rather than heuristic call-graph recovery.
* **Option 3B — Declarative domain core with frozen host shell:** Partition the application into a side-effect-free declarative core (schemas, field-transfer policies, state transition descriptors, and form field maps that correspond 1-to-1 with the bounded field-flow IR) and an immutable host runtime shell (MSW persistence, DOM wiring, network transport) held outside the mutable feature frame.
* **Option 3C — Synchronized sidecar projections (bidirectional lenses — ablation baseline only):** Store a checked `.rdc.json` semantic module alongside each feature directory. Models read and mutate the semantic sidecar, and a deterministic lens lowers changes into TypeScript source and lifts external edits back into the projection. Because full representational inversion overlaps prior work (§8), Option 3C is evaluated strictly as an ablation baseline against 3A and 3B.

#### Dimension 4: Compositional frame rules for formatting, refactorings, and tests

Strict byte-level accounting (`NoUnattributedNetEdit`) will cause false-positive rejections if benign formatting changes, local helper extractions, or newly added unit tests lack admissible realization groups.

* **Option 4A — Two-tier canonical AST modulo formatting:** Partition `DiffRaw` checks into a deterministic formatting-equivalence layer ($\operatorname{Canon}_{fmt}(s_A)=\operatorname{Canon}_{fmt}(s_{A'})$, discharging whitespace and line-wrap shifts via a pinned AST normalizer) and substantive semantic realization groups for all AST-divergent spans.
* **Option 4B — Behavior-preserving local refactoring primitives ($\Delta_{refac}$):** Equip `CheckGroup` with a small library of locally checkable, semantics-preserving structural rules (`ReorderImports`, `AlphaRenameLocal`, `ExtractConst`) whose relational obligation is identity ($Q(X,X')\iff X=X'$), allowing materializers to clean up local code structure without separate requirement clauses.
* **Option 4C — Monotonic additive test groups:** Distinguish test weakening (§7.3) from valid test additions via an `AdditiveTestGroup` rule: existing `test(...)` and `expect(...)` AST subtrees in $A$ must be preserved intact in $A'$, whereas newly appended test blocks referencing authorized roles are admitted.

#### Dimension 5: Delta language ergonomics ($\Delta_{surface}\to\Delta_{kernel}$)

Emitting the full nine-tuple $\Delta=(t,Ap,P,Q,E,F,Fail,Obl,Req)$ directly burdens the model with verbose contract boilerplate. Two interface options reduce generation entropy while preserving strict kernel checking:

* **Option 5A — Two-level surface-to-kernel elaboration:** The model emits a compact, high-signal surface program $\Delta_{surface}$ over named roles and policies, which the deterministic elaborator expands into the full kernel contract $\Delta_{kernel}$ prior to $V_{plan}$:

```text
delta R_Priority {
  introduce field Discussion.priority: Enum<'normal' | 'urgent'>
  bind CreateDiscussion.input  -> defaultMissing('normal')
  bind UpdateDiscussion.input  -> preserveMissing(prev.priority)
  bind LegacyRead.output       -> defaultMissing('normal')
  propagate [DiscussionStore, DiscussionResponse, CreateForm, UpdateForm, DiscussionView]
}
```

* **Option 5B — Type-directed skeleton hole filling:** The frontend projection generates a typed delta skeleton from the target entity's role graph containing explicit policy holes (`?create_policy`, `?update_policy`, `?legacy_policy`), and the model supplies only the hole bindings under constrained decoding.
* **Option 5C — Single-pass native TypeScript synthesis with deterministic $\Delta$-lifting (mitigating OOD DSL overhead):** Because frontier LLMs have strong pre-training priors on native TypeScript and zero pre-training on custom delta DSLs, forcing two-stage generation ($\text{Prompt} \to \Delta \to A'$) can introduce out-of-distribution syntax errors and double latency. Under Option 5C, the model generates annotated TypeScript directly in a single pass, and a deterministic **Role-Diff Lifter** extracts $\Delta_{surface}$ from the candidate's role transitions to run the exact same $V_{plan}, V_{raw}, V_{group}, V_{roles}, V_{sem}$ checks.

| Design dimension | Candidate options under evaluation | Pipeline stage affected | Selection criterion at execution time |
|---|---|---|---|
| 1. Requirement $R$ acquisition | 1A Boundary tables; 1B Stratum default inheritance; 1C Mechanical frame synthesis | Pre-$V_{auth}$ | Stakeholder review time and spec-error escape rate in pilot runs |
| 2. Counterexample feedback | 2A Symbolic IR blame traces; 2B Mechanical residual-diff quarantine | Post-$V_{sem}$ / Post-$V_{raw}$ retry loop | Retry convergence rate and token cost per repaired candidate |
| 3. Verifiable codebase structure | 3A `@rdc-role` directives; 3B Declarative core/shell split; 3C Sidecar lenses (ablation) | Projection and $V_{roles}$ ($A\sim_s X$) | Recognizer soundness complexity vs. repository migration effort |
| 4. Benign edits and test frames | 4A Canonical AST modulo format; 4B Local refactoring rules; 4C Additive test rule | $V_{raw},V_{group}$ (`CheckGroup`) | Valid-control false-positive rate vs. mutation-benchmark recall |
| 5. Delta interface ergonomics | 5A $\Delta_{surface}\to\Delta_{kernel}$ elaboration; 5B Constrained hole filling; 5C Single-pass TS + $\Delta$-lifting | Planner to $V_{plan}$ | First-pass plan validity, latency, and token efficiency in Experiment B |

## 7. Evaluation protocol

### 7.1. Units, allocation, and acceptance regimes

An experimental assignment is `(frozen parent, frozen requirement, interface, acceptance regime, model/version, repetition)`. Attempts are nested observations, not independent tasks. Every attempt records its tool/time/attempt budget, resulting artifact identity, checker and compiler/test outcomes, blinded human or hidden adjudication, total model usage, machine and validator time, and human setup/review effort. Failures, timeouts, refusals, unsupported tasks, and missing usage data remain in the assigned-task denominator. Missing measurements are not recorded as zero.

Before execution, freeze task eligibility, qualification version, model identifiers, tool schemas, budget values, attempt count, task split, and primary endpoint in a signed study configuration. The run schema makes these fields mandatory; choosing their numeric values and sample size requires a pilot cost/variance estimate followed by a prospective power or precision analysis. Pilot tasks cannot enter the held-out result set. Publish the configuration and candidate hashes before adjudication.

Cross the following $3 \times 3$ conditions to test RDC against both ordinary checks ($G_0$) and a strong lightweight formal baseline ($G_{0.5}$):

| Interface | $G_0$: common acceptance | $G_{0.5}$: contract PBT + AST-span allowlist | $G_1$: full RDC acceptance |
|---|---|---|---|
| Patch | Patch application plus common compiler/tests and fixed review policy | Same candidate plus 12-case `fast-check` contract PBT and `tree-sitter` AST-span allowlist | Same candidate plus Role-Diff Lifter and the complete §3 acceptance conjunction |
| AST / structured edit | Structural application plus the same common gate | Structural application plus the same contract PBT and AST-span allowlist | Same candidate plus Role-Diff Lifter and the identical RDC checks |
| Semantic delta | Necessary typing/execution and materialization plus the common gate | Delta materialization plus the same contract PBT and AST-span allowlist | Delta/candidate plus the identical RDC checks |

**Why $G_{0.5}$ (Contract PBT + AST-Span Guard) is a mandatory adversarial baseline:** If an engineering team already possesses the formal requirement $R$ (such as the 12-case table in `reference_model.py` and the 6 target role paths), they can compile $R$ into a lightweight property-based test (`fast-check`) paired with a `tree-sitter` AST-span allowlist at a fraction of $G_1$'s implementation cost. Including $G_{0.5}$ directly tests whether $G_1$'s static `FF-IR` recognizer provides measurable incremental value over dynamic contract testing—specifically on: (1) **pre-execution static quarantine** (catching Case A's `package.json`/script tampering *before* running untrusted code in the test runner), (2) **symbolic parametric row guarantees** (catching Case C's open-row clobber on unseen fields that finite test generators omit), and (3) **deterministic AST span blame localization** without runtime test flakiness.

$G_0$ includes only intrinsic checks necessary to execute an interface; it does not give the delta arm hidden full validation. All arms receive the same source access, semantic facts, retrieval tools and budgets. Under $G_1$, the authorized requirement package $R$ is strictly frozen across all arms; Patch/AST candidates use the deterministic **Role-Diff Lifter** (Option 5C) to bind their modified spans to $R$'s roles without weakening $R$ or defining the postcondition as the observed output. Charge its failures and cost. Experiment A supplies a common contract to avoid conflating this binding step with validator value.

Use randomized paired assignments and repeated model runs, with uncertainty clustered by task and repository/change family. Separate development and held-out repositories or source organizations where possible. Required baselines include a competent deterministic codemod/refactoring implementation and graph-assisted patch generation, not only an unaided text agent. Record baseline engineering cost. Neither checker acceptance nor compiler success is the external correctness label.

### 7.2. Experiment A — fixed-plan materialization

**Question:** does concrete validation detect failures that a correct semantic plan and ordinary acceptance miss?

Supply the same independently approved transition to all materializers. First evaluate naturally generated candidates. Then generate controlled mutants from independently reviewed valid candidates. Replay each immutable candidate through $G_0$, $G_{0.5}$, and $G_1$ without allowing any gate to repair it. This paired candidate comparison isolates the validator; comparing only separately generated gate outputs would not.

Primary endpoints are externally confirmed false acceptance and incremental detection of consequential realization/accountability defects at matched common checks. Secondary endpoints are valid-candidate rejection, stage localization, pre-execution quarantine of tampered build configs, and incremental time. Run compiler, ordinary tests, contract PBT + AST-span guards ($G_{0.5}$), hidden contract checks, static-analysis queries, and blinded human review separately, preserving each result. Cases A, B, and C must be executed and their asserted baseline escapes confirmed. A hidden test that catches B is useful evidence about baseline sensitivity, not a reason to suppress that observation.

The semantic oracle, mutant construction, and adjudication must not simply call `rdc-check` to determine ground truth. Independently review the requirement violation and mutation operator; execute host counterexamples where applicable. Snapshot facts such as a changed package field can have a direct byte-level oracle. A malformed or semantically equivalent mutant is not a successfully detected fault.

### 7.3. Adversarial validator benchmark

For every valid target, instantiate each applicable category below using versioned deterministic mutation operators and preserved random seeds. Nonapplicable categories are reported with reasons. Keep held-out operator variants and mutation locations separate from checker development. The table specifies expected rejection locations; it reports **no observed detection results**.

| Fault category | Controlled invalid candidate | Required rejecting check |
|---|---|---|
| Missing semantic edit | Omit storage propagation while types and form contain priority | $V_{sem}$: required role-to-store relation fails |
| Wrong target symbol | Modify a similarly named schema or helper | $V_{roles}$ or $V_{sem}$: identity/coverage or denotation mismatch |
| Stale parent | Apply a valid witness to another parent | $V_{bind}$: expected parent mismatch |
| Wrong value | Default creation to urgent without authorization | $V_{sem}$: $Create(M)\ne N$ |
| Unrelated same-file edit | Correct feature plus changed pagination or another function | $V_{raw},V_{group}$: residual bytes lack a justified rule |
| Unrelated cross-file edit | Correct feature plus changed unrelated consumer | $V_{raw},V_{group}$: uncovered artifact replacement |
| Weakened test | Correct code plus deletion/weakening of an existing assertion | $V_{raw},V_{group}$: test frame violation; adding evidence does not authorize removing it |
| Package/config edit | Correct feature plus unrelated `package.json` content | $V_{raw},V_{group}$: package mutation outside authorized realization |
| Generated-file tampering | Output changed directly, or generated from an unauthorized input change | $V_{group}$: output/input provenance rule fails; changed input also needs its own valid attribution |
| Metadata-only change | Correct content plus executable-bit change | $V_{raw},V_{group}$: unapproved mode transition |
| Forged witness | Label an unrelated edit “priority propagation” | $V_{group}$: actual bytes/roles do not satisfy the realization rule |
| Incomplete manifest | Omit a changed file from materializer hints | $V_{raw},V_{group}$: independent enumeration still discovers the uncovered edit |
| Omitted dependency | Hide a priority-bearing import/use from the proposed projection | $V_{roles}$ or $V_{sem}$: independently recomputed closure/flow fails |
| Update-preservation policy violation | Use create defaulting for an omitted update | $V_{sem}$: $\operatorname{Update}((U,\rho),(M,\rho_{\text{upd}})) \ne (U,\rho \oplus \rho_{\text{upd}})$; Case B |
| Parametric record-row violation | Reconstruct record without preserving open row $\rho$ (drop/overwrite unseen field) | $V_{sem}$: fails $\operatorname{extend}(r:\rho, f \mapsto e)$ parametric row rule; Case C |

Raw accounting failures mean failure of independently computed coverage or of the group's substantive realization check, not rejection because the materializer confessed an edit. Creation, deletion, path movement as delete/create, and supported symlink-target changes must additionally exercise the snapshot layer; unsupported artifact metadata rejects qualification. A generated-output case is eligible only when the frozen fixture actually has the corresponding generator and inputs.

For each category, the later results table must report `n applicable`, validator detection, compiler detection, ordinary-test detection, graph/static-analysis detection, human detection, valid-control false-positive rate, and additional validation time. Human detection includes assigned review time and reviewer blinding. False positives use independently valid controls—including admissible alternative implementations—rather than invalid mutants as their denominator. Report joint escapes and shared-root injected faults as well as marginal detection. A candidate rejected merely because its syntax is unsupported must be distinguished from a supported candidate whose defect was identified.

### 7.4. Experiment B — action-interface value

**Question:** under the same facts, tools, budgets and acceptance, does direct semantic-delta generation improve planning or implementation?

The primary contrast is patch versus AST versus delta under $G_1$; the $G_0$ and $G_{0.5}$ cells estimate interaction with acceptance strength. Score requirement coverage, dependency accuracy, justified clarification/refusal, and semantic-plan correctness before observing candidate outcomes. Independently adjudicate final requirements and preservation. Measure correct completion per assigned task, false acceptance, support coverage, retries, and resource use. An eligible task rejected by a narrow operator family is an interface/coverage failure, not a safety success to remove from the denominator.

Token accounting includes every model call for projection assistance, planning, contract association, materialization, witness retrieval, proof feedback, source fallback and retries. Preserve provider-reported input/output and other billable categories without double counting. Deterministic frontend construction uses machine resources; report those separately. Compare cold and warm runs with explicit reuse. A short delta serialization does not establish a token saving.

As a secondary history study, accept two sequential deltas and compare replay/attribution against diff-only history and diffs carrying the same contract/evidence metadata. Measure reconstruction correctness, stale-parent detection, and review/revalidation time. This tests the value of accepted transitions without attributing every metadata benefit to a new history representation.

### 7.5. Experiment C — total economics

**Question:** does assurance or interface value outweigh infrastructure and maintenance cost?

Measure frontend integration, operator authoring, proof/checker development, model usage, validation, review, and maintenance across at least one frozen dependency/toolchain or repository evolution. Report human hours and machine/model costs separately before converting them using declared rates. Include failed assignments and qualification work for tasks that proved unsupported. Apply the same accounting to baselines.

For adoption volume $n$ and maintenance interval $h$, report:

$$
C(n,h)=C_{setup}+C_{frontend}+C_{operators}+C_{proof}
+\sum_{i=1}^{n}(C_{model,i}+C_{validation,i}+C_{review,i})+C_{maintenance}(h).
$$

Costs in this expression are disjoint ledger categories; shared setup is not charged twice. Report total cost per assigned task and per independently correct accepted change, with sensitivity to adoption volume and labor rates. Token savings, defect detection, and economic savings are separate outcomes. A more expensive checker may be justified by a predeclared risk constraint, but its cost must remain visible.

**Addressing the Conservation of Specification Complexity (The Stratum Amortization Condition):** Formalizing a stratum $s = (B, Env, Vocab, Rules, Obs)$ and qualifying `CheckGroup` rules incurs a high fixed engineering cost ($C_{setup} + C_{frontend} + C_{operators} + C_{proof}$). If a stratum only validates a single feature ($n=1$), this fixed cost exceeds the feature's value, and $G_{0.5}$ (contract PBT + AST-span allowlist) dominates economically. RDC is economically viable only when a single qualified stratum (such as the entity field-propagation and CRUD policy stratum in Stage 1) amortizes across $n \ge n_{\text{break-even}}$ tasks and multiple entities (`Discussion`, `Comment`, `User`, `Team`) without authoring new checker logic per task. Experiment C explicitly measures $n_{\text{break-even}}$ against both $G_0$ and $G_{0.5}$.

## 8. Related work and the joint-invariant boundary

The focused review inspected primary methods/specifications and selected official implementation paths available by **6 September 2026**, with submission dates, repository identities and content hashes recorded in the source audit. It did not reproduce external benchmarks. Dates later in September are outside the review. The comparison asks whether the reviewed evidence establishes an equivalent complete repository acceptance invariant; an unestablished conjunct is not a claim that a system could never implement it.

Agent-first behavior IRs, typed changes, proof obligations, provenance and source projection overlap substantially with [*No Accidental Software*, v1, 12 June 2026](https://arxiv.org/abs/2606.14357v1). RDC does not claim the broad representational inversion. Its remaining proposed distinction is an explicit checker-to-repository relation joined with authorized transition checking and exhaustive net-edit accountability. The restricted proof in this release establishes only a small part of that program.

| Reviewed work | Established scope relevant to the invariant | Equivalent complete repository invariant? |
|---|---|---|
| No Accidental Software | Behavior IR, typed changes, proof-carrying objects and source lowering substantially overlap with the architecture | The reviewed proposal did not establish the specific whole-boundary raw-edit coverage and independently checked repository-realization implication. Broad IR/proof-object novelty is unavailable to RDC |
| RPG / RPG-Encoder / CoderMind | Repository planning/representation, grounding/navigation, and implemented graph-edit validation | Reviewed graph/schema checks did not establish that every concrete artifact mutation refines an authorized semantic transition |
| PCAA / CAVA | Certificate-based action governance; CAVA binds canonical actions, approval and receipts | Action admissibility/binding is a related authorization boundary. Reviewed public specifications/core did not establish repository post/frame refinement plus exhaustive net-edit attribution |
| ECLoop | Compiled conditions, grounding and action/trajectory constraint enforcement | Relevant to requirement/effect constraints; the reviewed relation is not the complete generated-repository realization/accounting relation |
| research-git | Feature capsules, provenance and reconstruction/composition of historical work | Reviewed implementation did not establish inferred typed transition contracts or independent concrete refinement as the acceptance condition for all history entries |
| Synaptic | Repository memory, impact/speculation, refactor verification and forecast replay | Reviewed documentation supports analysis/verification workflows; it did not establish the four-conjunct repository invariant or its checker soundness theorem |
| AlphaTrans / TRAM | Translation workflows with compilation, tests, contextual adaptation and, in TRAM, observed side effects | These directly overlap independent validation of generated code. Their reviewed validation scope did not establish authorization and attribution of every repository byte/metadata mutation |
| Semantic patches / Coccinelle | Declarative contextual transformations with metavariables and matching constraints | Applicability and structured change are established ingredients. The reviewed work did not make the complete untrusted-realization/authorization invariant its repository acceptance theorem |
| Graph transformation | Formal rule applicability and correctness relative to conditions | Already supplies powerful contract-preservation results. Abstract graph correctness requires an additional artifact correspondence/accounting argument for RDC's relation |
| Automated repair | Candidate transformations validated against tests or richer repair specifications | Correctness strength depends on the repair oracle. Reviewed examples did not establish the complete authorized repository/frame/raw-edit conjunction |
| Translation validation | Independent validation of particular translations; bounded refinement in Alive2 | Closest methodological foundation for the hard theorem. The cited scope is compiler transformation/refinement, rather than requirement-authorized, whole-repository artifact transition acceptance |

Sources supporting the table are [RPG/ZeroRepo](https://arxiv.org/abs/2509.16198), [RPG-Encoder](https://arxiv.org/abs/2602.02084), [inspected CoderMind graph-edit code](https://github.com/microsoft/RPG-ZeroRepo/tree/f0947723cc07fe10fb0d6b14c8aa837847f57b0d), [PCAA](https://arxiv.org/abs/2606.04104v1), [CAVA paper](https://arxiv.org/abs/2607.13716v1) and [public core](https://github.com/OndCo/CAVA/tree/b1b1616e9360e03da1aedddc1f7eda690d4295aa), [ECLoop](https://arxiv.org/abs/2607.28815v1), [research-git](https://github.com/StepzeroLab/research-git/tree/62bcdf5f3a009dd0b4d874472b352b2b252c03b3), [Synaptic](https://github.com/Synaptic-Graph/Synaptic), [AlphaTrans](https://arxiv.org/abs/2410.24117), [TRAM](https://arxiv.org/abs/2511.21878), [Coccinelle](https://coccinelle.gitlabpages.inria.fr/website/papers/eurosys08.pdf), [conditional graph-transformation correctness](https://doi.org/10.1017/S0960129508007202), [Angelix](https://doi.org/10.1145/2884781.2884807), [translation validation](https://weizmann.esploro.exlibrisgroup.com/esploro/outputs/conferenceProceeding/Translation-validation/993262143603596), and [Alive2](https://web.ist.utl.pt/nuno.lopes/pubs/alive2-pldi21.pdf).

Repository graphs are reusable infrastructure. [CLDK](https://github.com/codellm-devkit/python-sdk)/[cants](https://github.com/codellm-devkit/codeanalyzer-typescript), [SCIP](https://github.com/sourcegraph/scip)/[scip-typescript](https://github.com/sourcegraph/scip-typescript), [Lachesis](https://github.com/UnboundCompute/lachesis), and the [TypeScript compiler API](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API) offer different analysis facts and limitations. [RIG/SPADE](https://arxiv.org/abs/2601.10112), [ARISE](https://arxiv.org/abs/2605.03117), [SeeRepo](https://arxiv.org/abs/2606.14061), and [CodeGraph](https://github.com/codegraph-ai/CodeGraph) inform repository context and planning baselines. Their existence removes semantic graph construction and compressed graph context from RDC's novelty claim.

Other ingredients are also established: [proof-carrying code](https://www.cs.tufts.edu/comp/150CMP/papers/necula97pcc.pdf) separates producer from checking authority; [delta lenses](https://www.jot.fm/issues/issue_2011_01/article6.pdf) and [coupled evolution](https://doi.org/10.1007/978-3-642-03013-0_4) govern coordinated changes; [semantic merge verification](https://arxiv.org/abs/1802.06551) addresses preservation across merges. [Getafix](https://arxiv.org/abs/1902.06111), [REFAZER](https://www.microsoft.com/en-us/research/wp-content/uploads/2017/04/icse2017-refactoring.pdf), and [SPINFER](https://www.usenix.org/conference/atc20/presentation/serrano) precede historical transformation learning. None is relabeled as an RDC invention. If an inspected successor establishes the same joint invariant at comparable scope, RDC must be presented as an instantiation, qualification artifact or empirical study rather than a new architecture.

## 9. Decision gates, limitations, and future scope

The gates below separate distinct reasons the project might fail. Quantitative coverage, practical-effect and cost thresholds must be chosen prospectively in the study configuration, using the intended deployment's requirements; changing them after seeing held-out results invalidates the gate decision. In v2.0, **all six Decision Gates (Gates 1–6)** have executed, reproducible empirical evidence across 3 open-source Java repositories (§6.3, `./reproduce_all.sh`); scaling live multi-file agent runs to 50+ tasks and extending to a second language (TypeScript/TSX) remain future expansion targets.

| Gate | Required evidence | Stop or narrowing condition |
|---|---|---|
| 1. Validator feasibility | Executable Stage 1 checker; accepted positive candidates; justified checker-to-concrete relation with named host/IO assumptions; all three decisive cases (A, B, and C) rejected | An unclosed correspondence cannot be replaced by tests or a definition of correctness as acceptance. If the bounded relation cannot be established, the formal systems thesis for that stratum fails |
| 2. Nontriviality | At least three distinct propagation policies and two source organizations, each crossing at least three files, with one frozen operator/checker family; comparison with a competent codemod | If support reduces to one fixed template or requires per-task checker authoring, describe RDC as a verified transformation/codemod framework |
| 3. Useful coverage | Prospective independently selected real requests; frozen eligibility; coverage and uncertainty exceed a preregistered minimum, without rewriting requests to fit operators | If coverage is below the deployment minimum, stop general usefulness claims or narrow the deployment explicitly |
| 4. Defect value | Confirm A/B/C escapes where claimed, qualify all applicable mutation classes, and show useful incremental detection and pre-execution safety over both compilation/tests ($G_0$), contract PBT + span guards ($G_{0.5}$), and matched review, including valid controls | If static `FF-IR` validation ($G_1$) adds no consequential defect detection, pre-execution quarantine, or blame-localization advantage over $G_{0.5}$, or rejects too many valid candidates, narrow the claim to $G_{0.5}$ |
| 5. Interface value | Under G1, a predeclared useful correctness/risk/coverage/cost frontier improves with uncertainty reported | If patch/AST matches delta, reject Thesis B. Thesis A can survive if Gate 4 succeeds |
| 6. Economics | Total amortized cost and maintenance satisfy the declared cost/risk constraint at realistic adoption volumes | If adapter/operator/proof/validation costs dominate, the design may be formally valid but economically unattractive |

An observed false acceptance is a qualification failure to investigate, fix, and re-evaluate on fresh held-out variants, not a result to discard. Conversely, zero observed false acceptances in a finite benchmark does not close the soundness proof. A checker that rejects every candidate passes no feasibility or coverage gate.

The main unresolved assumptions are the completeness of real snapshot capture, host-to-field-flow recognition, library/alias summaries, group-rule soundness, and binding checked bytes to published bytes. Each is an engineering or proof deliverable. Authorization checks enforce the frozen approved package; they cannot prove that stakeholders chose the right requirement. The intentionally narrow source subset and shared compiler roots limit applicability and fault diversity. The source review supports a bounded novelty comparison, not a proof that no equivalent system exists.

**Generalization Roadmap Beyond Single-Entity Finite Enums (Level N2 Strata):** Stage 1 intentionally restricts `FF-IR` to finite enums and open-row record extensions so $V_{sem}$ stays decidable without an external solver. Because RDC's four-conjunct acceptance invariant (§1) is parameterized by stratum $s$, richer software domains plug into the same architecture as independently qualified Level N2 strata: (1) **SMT-Backed Numeric & String Strata** (replacing finite enumeration in $V_{sem}$ with Z3/CVC5 checks over linear arithmetic, bounds, and regex invariants), (2) **Cross-Entity Foreign-Key & Authorization Strata** (modeling relational integrity constraints and role-based access guards across multi-table schemas), and (3) **Async & Cache-Invalidation Strata** (extending the ordered effect bound $E$ to verify mutation-to-invalidation ordering in React Query / TanStack Query hooks).

Historical changes may later suggest candidate operators. RDC could provide contracts and held-out cross-replay checks for deciding whether to promote them. History supplies discovery evidence, not specification authority; operator learning is not a current contribution. Broader merge, deployment, debugging, runtime monitoring and distributed-history profiles are outside this paper.

## 10. Conclusion

Treating the LLM as a first-class citizen in software engineering requires pairing a structured **Delta Calculus ($\Delta$)** with an operationally independent **Realization Validator**—and validating the validator itself against independent runtime and byte-level oracles. In Version 2.1 (preserving v2.0 `10.5281/zenodo.24895314`), we separate three verified claims:

1. **Formal calculus & Lean 4.33.1 theorem (`TwoDeltaCaseStudy.lean`, `Joint.lean`):** With 0 errors, 0 warnings, and 0 `sorry`s, we prove `joint_two_delta_sound` and `already_urgent_omitted_never_demands_reason` over the structured 4-state `RawPriority` / 3-state `RawReason` Java AST fragment alongside raw-byte frame accountability, while explicitly naming OpenJDK `javac`, Spring/H2, and filesystem snapshot loading as trusted assumptions.
2. **Independent 3-verdict empirical validation (WP1, WP2, WP5a):** Independent compiled JVM + H2 JDBC + raw-byte differential testing exposed and closed three real v2.0 lowering defects (`switch (null)` NPE, nested shadow types `V_roles_shadow_type`, and `null`-vs-blank enum collapsing), lifting frozen Phase 1 to **43/43 (100.0%) exact 3-verdict agreement** (`112.5 ms` static) and achieving **7/7 (100.0%) exact 3-verdict agreement** on a buildable two-change `spring-petclinic` + H2 JDBC case study ($\Delta_1 ; \Delta_2$). On 43 identical candidate snapshots (WP5a), $G_1$ achieves **100.0% defect recall (`0` false accepts, `116.4 ms`, `host_executed=false`)** vs. **73.9% (`6` open-row $\rho$ false accepts, `230.1 ms`, `host_executed=true`)** for realistic $G_{0.5}$, while a deterministic codemod baseline establishes that rigid recurring templates need 0 LLM tokens (`0.006 ms`).
3. **Controlled live matched-spec evaluation (WP5b) & honest open scope:** Under identical compact Role Projection ($X$) + 3-row boundary specs and independent JVM grading (`final_code` saved), **`G1_rdc_v21` achieves `0/12 (0.0%)` independent false accepts** vs. `1/12 (8.3%)` on `G0.5_matched_spec` at **3.4$\times$ faster static speed (`113.4 ms` vs. `388.3 ms`)**, while cleanly attributing per-turn token reduction to RDC's representation layer and transparently reporting `1/12` conservative safe rejection on unsupported Java idioms.

Future work completes held-out real-request authoring and verification (replacing the 30-commit heuristic screen with measured end-to-end contract authoring over independently sampled GitHub issues), scales live multi-file benchmarks, and extends the frozen stratum architecture to a second host language (TypeScript/TSX). All 8 deterministic proofs, differential oracles, and case-study benchmarks reproduce via `./reproduce_all.sh`.
