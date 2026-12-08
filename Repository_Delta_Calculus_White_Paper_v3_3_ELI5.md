---
title: "Repository Delta Calculus (Explained Like You're 5)"
subtitle: "Complete 1-to-1 Section-by-Section Mirror of Research Paper v3.3"
version: "3.3-eli5-full-1to1"
date: "8 December 2026"
author: "Priyank Pathak (Independent Researcher · ORCID: 0009-0000-5488-7514)"
lang: en
---

# Repository Delta Calculus (Explained Like You're 5)

## Checking Semantic Change Realization and Repository Edit Accountability — Full 1-to-1 Plain-English Edition

**Priyank Pathak** · Independent Researcher · ORCID: [0009-0000-5488-7514](https://orcid.org/0009-0000-5488-7514)  
**Plain-English 1-to-1 mirror · Mirrors every section, subsection, theorem, figure, and table of Research Paper v3.3 · 8 December 2026** *(Zenodo Concept DOI: `10.5281/zenodo.24895312`; preserves v3.2, v3.1, v3.0.1 `10.5281/zenodo.24964012`, v3.0.0 `10.5281/zenodo.24962902`, v2.1.0 `10.5281/zenodo.24948151`, and v2.0.0 `10.5281/zenodo.24895314`)*

## Core Idea

Today's software toolbox—long text files, red-and-green line diffs (`git diff`), compiler logs, and spot-check unit tests—was built for **human hands**, not **AI robot brains**. When we force a super-fast AI coding robot (a Large Language Model, or LLM) to use human-only text tools, two huge problems break autonomous software building:

1. **Why "Just Peeking at `git diff` and Asking the Robot to Try Again" Fails (Three Real Engineering-Manager Nightmares):** Imagine letting an ultra-fast AI coding agent open pull requests on a live production Payments, Healthcare, or SaaS codebase. Even when the agent has a sensible plan and every unit test turns green, three career-threatening production failures still slip straight past `git diff`:
   * **(a) Silent Collateral Tampering (*Unattributed Net Edits* — Cases A & D):** You ask the AI to add a promo-discount field to Checkout. It implements the field cleanly, *but* also sneaks an unapproved dependency or script tweak into `pom.xml`/`package.json` (**Case A** — a supply-chain hazard that executes the instant CI runs `mvn test` / `npm test`!), **or** inside the *exact same* allowed `CheckoutController` / `schema.sql` file, it quietly weakens an adjacent `requireAdmin()` authorization check, alters an unrelated `owners` table column, or deletes a strict regression assertion so its build goes green (**Case D**).
   * **(b) Subtle Rule-Breaking (*Incorrect Concrete Realization* — Case B):** You ask the AI to add an optional `riskTier` (`STANDARD` | `HIGH_RISK_FROZEN`) or `priority` (`NORMAL` | `URGENT`) field where new records default to `STANDARD`/`NORMAL`, but partial updates omitting the field must **keep** the existing value. The AI touches only the right lines, compiles, and passes basic tests—*yet* every time a customer updates their email address without resending `riskTier`, the AI silently resets fraud-frozen accounts back to `STANDARD` (or downgrades P0 `URGENT` incidents back to `NORMAL`)!
   * **(c) Silent Record Clobbering (*Non-Parametric Row Reconstruction* — Case C):** You ask the AI to update one field on a `Customer` or `Order` record. Every unit test asserting the 3 fields mentioned in the ticket passes—*but* instead of mutating or spreading the existing record (`...existing`), the AI constructs a brand-new `new Customer()` object copying only those 3 fields, silently wiping out `stripeCustomerId`, `kycVerifiedAt`, or `tenantId` (unenumerated columns in the **open record row $\rho$**) in production!
   A simple "allowed files" list cannot catch Case D *inside* an allowed file, finite unit tests miss Cases B and C, and forcing senior engineers to line-by-line audit every 500-line AI diff turns your best engineers into exhausted full-time babysitters.
2. **What It Takes to Make AI a First-Class Citizen in Software Development:** Treating the LLM as a **first-class citizen**—designing the codebase, action language, and safety checker *for AI* instead of just for humans—means pairing a **robot-friendly blueprint language** with an **automated, zero-trust math inspector** (*Deterministic Acceptance Controller*).

Five simple building blocks explain how **Repository Delta Calculus (RDC)** works:

* **1. Code and Action Spaces Designed for Robots (*Semantic Delta $\Delta$ & Role Projections $X$*):** Humans read and edit text line-by-line; AI robots get distracted and make line-offset mistakes when writing raw multi-file text patches. RDC maps the repository into a neat table of **roles ($X$)** (like "Create Form" or "Update Handler"), and lets the AI write a tiny, crystal-clear **Semantic Delta ($\Delta$)** blueprint (for example: "missing on create becomes `normal`, missing on update keeps `old.priority`").
* **2. Executable Semantics (*"Test-Driving the Blueprint in Milliseconds"*):** Because $\Delta$ is an executable math program, a fast simulator test-drives the blueprint on the role map ($X \to X'$) and prints an ordered step-by-step log ($\tau$) *before* touching a single real code file—catching broken plans in microseconds.
* **3. Operational Independence (*"Never Let the AI Grade Its Own Homework"*):** Letting the AI propose code does *not* mean trusting its excuses. RDC puts a brick wall (**zero-trust boundary**) between the code writer (**Untrusted Materializer**) and the safety checker (**Realization Validator**). The checker ignores the AI's explanation, confidence score, and claimed file list, and inspects the final folder ($A'$) from scratch.
* **4. Concrete Refinement ($\operatorname{ConcreteRefines}_s$) (*"Proving the Wiring Matches the Blueprint"*):** The checker reads the candidate code itself, translates its data flow into a clean math form (**Field-Flow IR / `FF-IR`**), and checks *every* possible input case—proving **Frame Preservation** (that old fields and update rules are never silently reset, catching **Case B** and **Case C** automatically).
* **5. Span-Level Net-Edit Accountability ($\operatorname{NoUnattributedNetEdit}_B$) & Self-Repair (*CEGIS*):** Using **Raw-Diff Partitioning**, the checker accounts for *every single changed byte* in the repository ($B$)—down to exact code blocks *inside* each file. Every changed byte must belong to an approved **Realization Group** justified by $\Delta$. If the robot touches an extra byte or breaks a rule, RDC can either strip the stray bytes automatically or hand back an exact **Symbolic Counterexample** so the robot fixes its own bug without bothering a human.

**Core Research Contribution and Two Testable Bets:** RDC splits its claim into two separate, falsifiable bets: **Thesis A (Acceptance Architecture)** asks whether our math inspector ($G_1$) beats both normal tests ($G_0$) and a strong **Contract Property-Based Testing + AST-Span Allowlist** baseline ($G_{0.5}$); and **Thesis B (LLM-First Interface)** asks whether speaking our blueprint language ($\Delta$) helps AI robots build better software faster and cheaper than raw text patches.

## Abstract

**Repository Delta Calculus (RDC)** treats the AI coding robot as a **first-class participant** in building software rather than a blind text-patch typist. The agent inspects the codebase roles relevant to a task ($X$), proposes a change in terms of its intended behavior ($\Delta$), and fixes its own proposal using concrete counterexamples, while an independent, non-executing static math checker (`host_executed = false`) grades the resulting edit against the human-approved requirement. For example, suppose an existing visit is `URGENT` and an update omits `priority`: the agent states *"keep the existing priority"* as the rule; if its code instead resets the visit to `NORMAL`, RDC returns the exact failing case (`existing = URGENT`, `input = omitted`, `result = NORMAL`) so the robot fixes itself on the spot. On four seeded bugs, this counterexample loop achieved **4/4 first-try fixes** versus **1/4** under generic feedback. *(Scope: we demonstrate this first-class role for proposing, verifying, and repairing repository changes under human-approved behavior; product discovery, architecture, and full lifecycle ownership remain bigger future ambitions.)*

We prove RDC's acceptance and composition laws in **Lean 4.33.1** (**6 modules, 21 theorems**, 0 `sorry`s, standard axioms; compilers, runtimes, and snapshot loaders remain trusted boundaries) and validate our multi-language Z3/CST inspector across **500/500** fuzzer, **16/16** TypeScript 5.5, **13/13** public $k$-value `DeltaStore`, and **13/13** `rdc-mcp` checks (`0%` FA). Under cryptographic freezes on three brand-new repos (`BankingPortal-API`, `alovoa`, `express-typescript`), frozen operators checked **8/16 (50.0%)** unseen app-logic commits (given historical diffs + `pom.xml`) and cut pre-assigned tokens **`-40.8%` gross (`-41.9%` tok/landed)** vs. framework-classpath Native (`49/52`, `3` FAs) and **`-16.8%` pooled (`-51.3%` Claude)** vs. a retrospective `Codemod + Native` hybrid. Most importantly, across **seven supported, explicitly specified full-checkout tasks on two unmodified repos and four models** (zero pre-assigned routes or pre-stubbed accessors), RDC (`27/28` landed, `0%` FA, `8/8` live public 3-value `DeltaStore.compose_by_ref()`) cuts **tokens per landed change by `33.9%`** vs. Native (`18,795` vs. `28,444`; `-36.3%` gross) and **`-21.3%` gross on clean-host Claude** (`14/14` vs. `14/14`) vs. a codemod-assisted editor, with `82.7%` of RDC's tokens spent on metered discovery. Finally, separating untrusted agent discovery from frozen human-approved rules and checking byte-for-byte within-file complement spans passes **21/21** replays while blocking **11/11** discovery-hijack (`max = 99` vs. approved `100`) and same-file comment/field tampers statically (`./reproduce_all.sh`, **21 deterministic stages**).

## 1. Problem and research claims

Imagine asking an AI robot: *"Add an optional `priority` sticker to discussions. New discussions without a sticker get `normal`. Updating a discussion without mentioning `priority` must **keep** its old sticker, and show it in the API and form."* Even with this exact goal, a robot can still hand back three sneaky broken repositories:

**Case A: extra mutation.** The new feature works, compiles, and passes tests—*but* the robot also edited an unrelated line in `package.json` (or tweaked a neighbor function inside the same file). Testing the feature does not notice or justify that extra edit, and running `npm test` before checking the diff accidentally executes untrusted scripts!

**Case B: incorrect realization.** The robot only edits the right feature files and everything compiles—*but* when an update leaves `priority` blank, it resets an `urgent` discussion back to `normal` (`Update(urgent, missing) = normal`). The plan was right, but the actual code broke the update rule.

**Case C: non-parametric record clobber.** The robot passes all 12 sticker tests on fixed sample data—*but* when updating a record, it constructs a brand-new object without copying over unenumerated fields in the **open record row $\rho$** (silently dropping other data!).

All three bugs (plus same-file collateral edit **Case D**) have been **executed and confirmed** across both our real Java/Spring Boot repositories (`stage1_java/`, `stage2_java_general/`, §6.3) and our cross-language **TypeScript 5.5 verifier** (`stage3_typescript/` over `bulletproof-react`, **16/16 exact agreement** reusing RDC's unmodified Z3 core!).

**RDC's Golden Rule (The 4-Part Acceptance Invariant):**

$$
\begin{aligned}
\operatorname{Accepted}(\Delta,A,A')\ \Longrightarrow\;&
\operatorname{Authorized}(\Delta)\land\operatorname{SemanticValid}(\Delta)\\
&\land\operatorname{ConcreteRefines}_s(A,A',\Delta)\\
&\land\operatorname{NoUnattributedNetEdit}_B(A,A',\Delta).
\end{aligned}
$$

In plain English: *"If our inspector stamps **ACCEPTED** on moving from old folder $A$ to new folder $A'$ using blueprint $\Delta$, then **all four** of these must be true: (1) a human authorized $\Delta$, (2) the blueprint itself is logically valid, (3) the actual code in $A'$ genuinely obeys the rule inside supported stratum $s$, and (4) every single changed byte inside folder boundary $B$ has an approved reason."* Note that checking the plan happens before writing code, and checking raw bytes + code logic happens *before* running any untrusted build/test scripts.

**Human-First Software Stack vs. Robot-First Software Stack (RDC):**

| Stack layer | Human-first stack (`git diff` + CI) | Robot-first stack (Repository Delta Calculus) |
|---|---|---|
| How code is viewed | Flat folder of raw text files ($A$) | Paired view $(A, X)$ mapping raw files to typed **roles** ($X$) |
| How changes are written | Line-by-line text patches (`git diff`) | Structured **Semantic Delta ($\Delta$)** with pre/post/frame rules |
| Checking before editing | None (edit first, wait for compiler/tests) | **Executable Delta Calculus** ($\langle t, X \rangle \Downarrow_{\Delta} \operatorname{Ok}(X', \tau)$ in microseconds) |
| Checking behavior | Spot-check unit tests ($G_0$; misses Case B) | Math **Field-Flow IR (`FF-IR`)** check ($V_{sem}$; covers all cases + open row $\rho$) |
| Checking extra edits | Human eyeballs scanning `git diff` | Exact **AST-Span Byte Partitioning** ($\exists! g \in G : e \in \operatorname{edits}(g)$ in $V_{raw}, V_{group}$) |
| Fixing mistakes | Messy error logs & human re-prompting | Exact **Symbolic Counterexample Blame** & auto-quarantine of stray bytes |

![Figure 1: Big-picture map of RDC v3.2 — treating the AI coding robot as a first-class participant (inspect task roles $\to$ propose behavior $\to$ fix from concrete counterexamples) backed by `rdc-mcp`, public $k$-value `DeltaStore.compose_by_ref()`, our frozen zero-trust static math gate (`host_executed=false`), and 21 Lean 4.33.1 theorems.](figures_v32/fig1_rdc_architecture.pdf)

This leads to **two separate, falsifiable bets**:

* **Thesis A (Better Safety Inspector):** Our static contract validator ($G_1$) catches important real-world bugs at reasonable cost—beating not only ordinary tests ($G_0$), but also a strong **Contract Property-Based Testing + AST-Span Allowlist** baseline ($G_{0.5}$).
* **Thesis B (Better Robot Action Language):** AI models make fewer mistakes and cost less when they plan and write in structured semantic deltas ($\Delta$) instead of raw text patches or unconstrained AST edits under the exact same checker.

Crucially, **Thesis A can win even if Thesis B loses!** Under $G_1$, the approved requirement contract $R$ is **strictly frozen** across all arms. If an AI writes a plain text patch, a deterministic **Role-Diff Lifter** translates its edited code spans into $R$'s roles so the validator checks the *exact same math rule*. If plain patches + lifting tie direct $\Delta$ generation, we simply drop Thesis B and keep our rock-solid Thesis A safety gate.

## 2. Running example: priority propagation with different create/update policies

### 2.1. Repository and requirement

To have one concrete example throughout the paper, we pin the real open-source React/Vite app `alan2207/bulletproof-react` (commit `9506629e`, 14 May 2026), which has request schemas, TypeScript types, API handlers, mock storage (MSW), and React forms.

**Requirement `R-priority`:** Add an optional field `priority?: 'normal' | 'urgent'` to discussions:

* Creating a discussion without `priority` defaults it to `normal`.
* Updating a discussion without `priority` **keeps** its stored value.
* Passing any invalid value (like `'super-high'`) is rejected **without writing to storage**.
* Reading an old legacy record that has no `priority` shows `normal`.
* Creation, update, API reads, form inputs, and reload persistence must all agree—and existing fields (`title`, `body`, `id`, auth guards, pagination, unrelated files) must stay untouched.

Let $M$ = missing, $N$ = normal, $U$ = urgent, $I$ = invalid, and let $\rho$ be the **"everything else" bag** (open record row holding `id`, `title`, `body`, `teamId`, `createdAt`, plus any future fields). Then the exact 12-case math law is:

$$
\begin{aligned}
\operatorname{Create}(M, \rho_{\text{in}})&=(N, \rho_{\text{in}}),& \operatorname{Update}((p, \rho), (M, \rho_{\text{upd}}))&=(p, \rho \oplus \rho_{\text{upd}}),\\
\operatorname{Create}(v, \rho_{\text{in}})&=(v, \rho_{\text{in}}),& \operatorname{Update}((p, \rho), (v, \rho_{\text{upd}}))&=(v, \rho \oplus \rho_{\text{upd}}) && (v\in\{N,U\}),\\
\operatorname{Create}(I, \rho_{\text{in}})&=\text{reject},& \operatorname{Update}((p, \rho), (I, \rho_{\text{upd}}))&=\text{reject}.
\end{aligned}
$$

**Keeping Two Levels Separate (Editing Code vs. Running the App):** People often mix up *changing the codebase* ($X \to X'$, meta-level) with *running the app on database rows* ($S_{\text{db}} \to S'_{\text{db}}$, object-level). In `R-priority`, `priority` did not exist before! So RDC keeps three rules crystal clear:

1. **Code-Change Goal $Q(X, X')$ (Meta-Level Postcondition):** The new codebase $X'$ must wire `priority` into all 6 roles and make `UpdateHandler` obey the runtime preservation rule `Update((p, rho), (M, rho_upd)) = (p, rho + rho_upd)` (**Case B** breaks this).
2. **Untouched-Code Shield $F_{\text{repo}}(X, X')$ (Meta-Level Repository Frame):** Every untouched role in the repo (comments, auth guards, pagination, `package.json`) must stay identical (**Case A** breaks this).
3. **Untouched-Fields Shield $F_{\text{row}}(\rho)$ (Object-Level Parametric Row Frame):** At runtime, every field $k$ in the "everything else" bag $\rho$ that wasn't part of the update must come out untouched (**Case C** breaks this).

### 2.2. Semantically connected resources

Changing `priority` isn't a one-line find-and-replace—it ripples across **six connected roles** inside `apps/react-vite/`:

| Resource (Role) | Where it lives | What must change |
|---|---|---|
| Request type & validation | `src/features/discussions/api/create-discussion.ts` | Allow optional `priority` enum; keep old required fields |
| Update input | `src/features/discussions/api/update-discussion.ts` | Keep "missing" as meaningful info; do NOT insert a create default |
| Domain logic & API handler | `src/testing/mocks/handlers/discussions.ts` | Default on create, preserve on update, validate before saving |
| Storage model | `src/testing/mocks/db.ts` | Store `priority` and treat old legacy rows as `normal` |
| Response / API type | `src/types/api.ts` | Expose `priority` matching what the API returns |
| Forms & viewer UI | `create-discussion.tsx`, `update-discussion.tsx`, `discussion-view.tsx` | Wire the dropdown, set right defaults, display returned value |

**A Sneaky Real-World Trap We Found:** When we inspected `db.ts`, we saw that `persistDb` returns early during unit tests! That means normal unit tests *cannot* prove that data survives a reload—you need a separate, non-test isolated reload check.

### 2.3. The three decisive candidates

We test every safety gate against three classic broken robot attempts:

* **Case A (Extra Mutation):** Everything for `priority` is perfect, *plus* one unrelated tweak to `package.json`. Compilation and feature tests still pass! RDC's raw-diff check ($V_{raw}, V_{group}$) catches and blocks it *before* running untrusted `npm`/`mvn` scripts.
* **Case B (Wrong Update Rule):** Only the right files are touched, *but* the update handler uses the create default (`normal`) when `priority` is omitted, turning `urgent` into `normal`. Checking file names or symbol graphs misses this—only $V_{sem}$ catches the broken behavior.
* **Case C (Record Clobber):** All 12 priority cases pass on sample fixtures, *but* the code builds a new object without `...existing`, silently dropping unenumerated fields in $\rho$. Finite test fixtures miss unseen fields—$V_{sem}$ catches it statically via the open-row rule $\operatorname{extend}(r:\rho, f \mapsto e)$.

## 3. Transition contract and acceptance rule

### 3.1. Semantic State, Delta Programs, and Executable Semantics

Think of a **Stratum** $s = (B, Env, Vocab, Rules, Obs)$ as the rulebook for one slice of software: the folder boundary ($B$), pinned compiler/tools ($Env$), vocabulary of roles ($Vocab$), checking rules ($Rules$), and required test observations ($Obs$). Inside that rulebook, $A$ is the raw folder of bytes on disk, $X$ is the clean semantic map of roles, and $Rep_s(A, X)$ means "folder $A$ really matches map $X$."

An authorized requirement package $R$ locks in the parent commit, approved clauses, allowed effects, frames, and required proofs. A **Semantic Delta ($\Delta$)** bundles a tiny program $t$ with its 8-part contract:

$$
\Delta=(t,Ap,P,Q,E,F,Fail,Obl,Req).
$$

In kid-friendly words: $t$ = the mini-program of steps, $Ap$ = "does our rulebook support this?", $P$ = starting conditions, $Q(X,X')$ = what must be true after, $E$ = max allowed footprint of edits, $F(X,X')$ = what must stay untouched, $Fail$ = named error codes, $Obl$ = required evidence, and $Req$ = links back to the human's request clauses. Crucially, **the AI cannot weaken these rules**—the deterministic elaborator fills them in from $R$.

The mini-program language $t$ is deliberately tiny:

$$
t ::= skip\mid fail(c)\mid prim(o,\bar a)\mid assert(\phi)
\mid t;t\mid if\ \phi\ then\ t\ else\ t.
$$

Because $t$ has **Executable Semantics**, a pure deterministic interpreter runs $t$ on $X$ in microseconds and outputs either $\operatorname{Ok}(X', \tau)$ (new role map + ordered trace $\tau$) or $\operatorname{Reject}(c)$.

**Three-Valued Safety Logic (Kleene $\mathbb{B}_3$):** What if our static analyzer isn't sure about some fact in $X$? Instead of guessing "false" (which could flip to "true" under a `not`!), RDC uses three truth values: $\{\mathsf{true}, \mathsf{false}, \mathsf{unknown}\}$, where $\neg\mathsf{unknown} = \mathsf{unknown}$. If any `assert` or `if` guard evaluates to $\mathsf{unknown}$, the interpreter **rejects safely** instead of guessing!

**Why RDC Is a Real "Calculus" (The Four Algebraic Laws):** A calculus isn't just a JSON config—it obeys math laws for combining, protecting, parallelizing, and proving changes:

1. **Law 1 — Step-by-Step Chaining ($\Delta_1 ; \Delta_2$):** Running blueprint 1 then blueprint 2 joins their traces ($\tau_1 \mathbin{+\!\!+} \tau_2$), chains their postconditions ($Q_{12}(X_0, X_2)$), and merges their edit footprints ($E_1 \cdot E_2$).
2. **Law 2 — Transitive Untouched Shield ($F_1 \otimes F_2$):** Anything untouched by *both* step 1 and step 2 is guaranteed to stay identical from start $X_0$ to finish $X_2$.
3. **Law 3 — Safe Parallelism / Commutativity ($\Delta_1 \parallel \Delta_2$):** If two blueprints read and write completely separate roles, running $\Delta_1$ then $\Delta_2$ gives the exact same final role map as running $\Delta_2$ then $\Delta_1$!
4. **Law 4 — The Realization Bridge ($\Delta \sqsubseteq_s \operatorname{DiffRaw}_B(A, A')$):** Real folder changes $(A, A')$ legitimately realize blueprint $\Delta$ if and only if $A$ matches $X$, $A'$ matches $X'$, and every single changed byte in $\operatorname{DiffRaw}_B(A, A')$ belongs to a disjoint group whose causes match the active write trace $\tau_{\text{write}}$.

**Why Not Just Compile $\Delta$ Directly Into Code? (The Synthesis–Verification Asymmetry):** You might ask: *"If $\Delta$ is so clean, why let an untrusted LLM write the code at all—why not just compile $\Delta \to A'$ deterministically?"* Because real-world codebases have messy local variable names, custom JSX styling, helper conventions, and framework quirks! A deterministic code generator ($\Delta \to A'$) would collapse into a brittle, one-repo-only template codemod. By contrast, *checking* whether finished code obeys $\Delta$ ($A' \to X'$) is a **many-to-one** math projection that ignores harmless style choices! So RDC uses the AI where AI shines (adapting to messy local syntax) and uses formal math where math shines (verifying the result).

### 3.2. Deterministic checking boundary

Our acceptance controller runs **eight strict checkpoints in order**, making sure static byte-diff and math checks **always run before any untrusted code executes**:

| Stage | What it checks in plain English |
|---|---|
| $V_{bind}$ | Do the parent commit, requirement, folder boundary, tools, and checker IDs match? |
| $V_{auth}$ | Is every required human clause and edit effect genuinely approved? |
| $V_{plan}$ | Does the blueprint $\Delta$ type-check and run cleanly under 3-valued logic? |
| $V_{raw}, V_{group}$ | Is *every* changed byte/file-mode covered once by an approved group? (**Blocks Case A/D before running build scripts!**) |
| $V_{roles}$ | When we re-scan the finished code ourselves, are all roles and references complete? |
| $V_{sem}$ | Does the extracted `FF-IR` math match $Q(X,X')$ and protect the open row $\rho$? (**Blocks Case B/C statically!**) |
| $V_{host}$ | Do the real compiler, build, and isolated conformance/reload checks pass in a scratch sandbox? |
| $V_{publish}$ | Are the candidate and proof receipts safely saved, and is the parent commit still current? |

Here is the whole assembly line from start to finish:

```text
R + parent (A,X) -> proposed Delta -> V_bind/auth/plan -> (X_next, trace)
    -> untrusted materializer -> immutable candidate A_next
    -> static V_raw/group + independent V_roles/sem (gates host execution)
    -> isolated V_host -> V_publish -> accepted transition record
```

Missing evidence, unrecognized syntax, stale parent commits, or timeouts always reject. The robot's confidence score and chain-of-thought are completely ignored! We also keep evidence labels honest: formal proofs, exhaustive finite checks, ordinary tests, and human sign-offs are never mixed up or weakened after code is generated.

### 3.3. Coding-Agent Editing Loop and Token-Efficiency Mechanism

RDC works with **any** coding agent or LLM—whether it is a giant frontier model or a fast small model, using raw patches or tool calls—without needing special model training. In a normal coding-agent loop, the AI stuffs huge raw files into its prompt, writes big multi-file diffs, waits for slow builds/tests, and reads hundreds of lines of messy error logs across repeated blind retry loops. That burns huge token bills while still missing sneaky bugs (Cases A–D).

RDC redesigns the coding-agent loop around **four concrete token-saving levers**:

| Coding-agent bottleneck | Normal coding-agent loop (`git diff` + CI) | RDC-governed agent loop ($\Delta$ + $G_1$ CEGIS) |
|---|---|---|
| Prompt context size | Stuffs huge raw files and folders into every turn | Sends only the compact **role map ($X$)** and exact target spans |
| Broken plans | Found only *after* generating code and running CI | Caught in microseconds by **$V_{plan}$** before generating code |
| Stray extra edits | Needs a human or another full AI repair turn | Stripped mechanically via **Option 2B quarantine** for **0 extra AI tokens** |
| Retry error messages | Dumps 100–500 lines of noisy test/compiler logs | Sends back a tiny ~5-line **Z3/AST counterexample + exact line span** (Option 2A) |

On top of that, **Concurrent Multi-Agent Merge** (§5.4) merges non-overlapping parallel robot edits with zero LLM calls, and **Single-Pass Native Synthesis + Lifting** (Option 5C, §6.4) lets frontier models write native TypeScript/Java directly without wasting tokens on unfamiliar custom DSLs. Honestly, though, RDC never *assumes* token savings just because $\Delta$ is short—Experiments B and C (§7.4–§7.5) count every single token across planning, lifting, blame feedback, and retries end-to-end against $G_0$ and $G_{0.5}$.

## 4. Concrete realization and exact edit accountability

### 4.1. The concrete relation, two-tier stratum qualification, and correspondence judgment

We define the "code matches blueprint" relation ($A \sim_s X$) **independently** of the checker program. Simply checking that two files have the same symbol names is *not* enough: Case B has the right names with the wrong update rule, and Case C has the right update rule while dropping other fields.

**Avoiding the "Soundness Mirage" via Two-Tier Stratum Qualification:** Nobody has formalized all of React 18, Zod, or MSW inside Lean—pretending a static proof covers the entire browser DOM would be dishonest! So RDC splits $\operatorname{ConcreteRefines}_s$ cleanly into two honest tiers:

1. **Tier 1 — Symbolic Math Core ($V_{sem}$ over `FF-IR`):** Schemas, business logic, and API handlers are translated into `FF-IR` (§6.1). To avoid falsely rejecting valid coding styles (**Equivalence-Class AST Normalization**), multiple idiomatic ways of writing the same rule normalize to the exact same `FF-IR` term:
   $$
   \begin{aligned}
   \text{(N-Nullish)}\quad &\texttt{in.f ?? old.f} \ \leadsto_{\text{IR}}\ \operatorname{preserveMissing}(\texttt{in.f}, \operatorname{select}(\texttt{old}, f))\\
   \text{(N-Ternary)}\quad &\texttt{in.f !== undefined ? in.f : old.f} \ \leadsto_{\text{IR}}\ \operatorname{preserveMissing}(\texttt{in.f}, \operatorname{select}(\texttt{old}, f))\\
   \text{(N-Default)}\quad &\texttt{in.f ?? 'c'} \ \leadsto_{\text{IR}}\ \operatorname{defaultMissing}(\texttt{in.f}, \text{lit}(c))\\
   \text{(N-Spread)}\quad &\texttt{\{ ...old, f: } e_{\text{ts}} \texttt{ \}}\ \land\ e_{\text{ts}} \leadsto_{\text{IR}} e_{\text{IR}} \ \implies\ \operatorname{extend}(\texttt{old}:\rho,\ f \mapsto e_{\text{IR}})
   \end{aligned}
   $$
   Then $V_{sem}$ exhaustively checks all 12 enum cases *plus* parametric preservation of open row $\rho$.
2. **Tier 2 — Contract-Assumed Framework Shell ($V_{roles} + V_{host}$):** Messy UI and storage edges (React Hook Form props, MSW `localStorage` persistence) are given explicit **Named Axiomatic Library Summaries**: $V_{roles}$ checks the structural wiring (prop names, types, no sneaky `hidden`/`disabled` tampering), and $V_{host}$ runs an isolated non-test persistence/reload check. Every assumption is written down honestly in the trusted-base ledger.

### 4.2. Boundary, raw-diff partitioning, and semantic non-interference

Before the robot writes a single character, we lock the **folder boundary $B$**—covering all source files, tests, configs, generated files, new files, and untracked files. Git internals and immutable dependency folders sit outside. `.gitignore` and the robot's own file list are *never* trusted. Every file entry is either absent, a regular file (raw bytes + executable flag), or a symlink (raw target, never followed blindly). Hard links or weird OS metadata reject cleanly, and file renames are treated strictly as delete + create.

**Unique AST-Span Partitioning with Many-to-Many Role Attribution:** Sometimes one shared type (like `export type Discussion`) serves several roles at once (`Response`, `Store`, `UpdateForm`). To avoid overlap while tracking every cause, each **Realization Group $g \in G$** owns a **disjoint byte/syntax span** that covers every raw diff atom *exactly once*, while pointing to the non-empty set of trace steps $\operatorname{causes}(g) \subseteq \tau$ that authorized it:

$$
\forall e\in \operatorname{DiffRaw}_B(A,A'),\quad
\exists!g\in G:\ e\in \operatorname{edits}(g)\ \land\ \emptyset \subset \operatorname{causes}(g) \subseteq \tau,
$$

and every group passes `CheckGroup`. Inside each touched file, the **complement bytes** (every single byte *outside* the authorized spans) must be **byte-for-byte identical** to the parent file $A$. Permission to edit one function inside a file is *never* permission to edit the rest of the file!

**Why Untouched Bytes Alone Aren't Enough (Semantic Non-Interference):** In real programming languages, a change *inside* an allowed span $S_1$ could still break untouched code outside $S_1$ (for example, by throwing a new crash, widening a shared type, or mutating shared memory). So RDC pairs byte framing with three static checks in $V_{roles}$ and $V_{sem}$: (1) **Transitive Reference Closure** (every caller of a changed type must be recognized), (2) **Exception-Signature Compatibility** (only reject on declared invalid inputs), and (3) **Parametric Row Non-Deletion** (never drop existing fields in $\rho$).

**Concrete Worked Example (`Discussion.UpdateHandler` in `bulletproof-react`):**

```text
Parent Role Fact in X_0:
  Role(Discussion.UpdateHandler) = {
    path: "src/testing/mocks/handlers/discussions.ts",
    input_schema: RoleRef(UpdateDiscussion.Input),
    record_transform: extend(prev: rho, { title: input.title, body: input.body })
  }

Delta Step tau_update in Delta_priority:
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
  complement_bytes    = [0..2139] ++ [2686..EOF] (keeps http.get pagination, http.post, http.delete untouched)
  extracted_ff_ir     = extend(prev: rho, priority |-> preserveMissing(input.priority, select(prev, priority)))
```

Note also that snapshots only judge **retained net changes inside $B$**—writes that were undone, network calls, or edits outside $B$ require sandbox isolation.

### 4.3. Operational independence and dual-parser cross-checking

* **Logical independence:** The validator ignores the robot's claimed file list, offsets, explanations, and test picks. It scans the final folder itself, rediscovers roles, re-extracts `FF-IR`, and picks tests strictly from $R$.
* **Implementation independence & Dual-Parser Cross-Checking:** The code writer and the checker share zero rewrite helpers. Even better: because TypeScript type-checking uses `tsc`, a bug in `tsc`'s byte offsets could theoretically fool span checks. So `CheckGroup` cross-checks every span and byte-complement using a **completely independent parser** (`tree-sitter-typescript` / `tree-sitter-java` in Python)!

**Honest Disclosure of Remaining Shared Roots:** Even with independent code paths, some low-level tools are still shared and must be listed openly:

| Shared tool / root | How a bug could fool both sides | How RDC defends against it |
|---|---|---|
| Compiler parser/resolver | Both bind the wrong symbol or miss syntax | Pin compiler version; narrow grammar; dual-parse spans; disclose assumption |
| Wrong human spec / library model | Both implement the exact same wrong rule | Independent requirement review + isolated host conformance tests |
| OS filesystem scanner | An extra file is invisible to both snapshots | Independent recursive walk; path/symlink mutation tests; disclose loader trust |
| Package manager / build config | Build runs a different dependency | Lockfile hashes + pinned command IDs; compare build inputs |
| Test runner or OS bug | Tests report pass for the wrong run | Save full run logs/provenance; separate reference expectations |

## 5. Formal contribution and refinement ladder

### 5.1. Difficulty hierarchy

Not all math proofs in a system are equally hard. RDC separates **helpful supporting pieces** from the **one truly hard central theorem**:

| Supporting piece | What it does | Why it is NOT the main breakthrough |
|---|---|---|
| Evaluator, chaining, pre/post & frames | Defines clean blueprint transitions | Classic contract logic; assumes primitives are right |
| Raw-diff partitioning | Ensures every changed byte is counted once | Counting bytes alone doesn't prove the *meaning* is right |
| Deterministic acceptance gate | Keeps AI reasoning outside proof authority | Good engineering boundary, not a hard theorem |
| History induction | Extends one safe step to a chain of commits | Automatically follows once each single step is sound |

**The Truly Hard Central Target — Validator Soundness:**

$$
\begin{aligned}
CheckRealize_s(A,A',X,X',t,\tau,w)=accept\\
\Longrightarrow Realize_s(A,A',X,X',t,\tau,w).
\end{aligned}
$$

In plain English: *"Whenever our executable checker program returns `accept`, the real bytes on disk truly satisfy both the semantic meaning and the zero-unattributed-edit rule."*

### 5.2. Exact refinement levels

We map our formal progress onto a five-rung ladder so nobody confuses a toy proof with a full-repo proof:

```text
N0 abstract evaluator
  -> N1 contract calculus
  -> N1.5 finite semantic/artifact correspondence
  -> N2-lite one qualified real TypeScript/TSX stratum
  -> N2 additional qualified repository strata
```

* **N0 — Abstract Evaluator (Done in `formal/RDC/Core.lean`):** A simple math toy world of numbers (`Nat -> Option Nat`). Proves determinism, traces, framing, and disjoint-write commutativity. Says nothing about real files yet.
* **N1 — Contract Calculus (Specified):** Replaces the toy heap with typed `RoleId -> RoleFact` maps and §3 contracts. Target: `check-plan` over JSON contracts.
* **N1.5 — Bounded Byte & `FF-IR` Correspondence (Now Mechanized in Lean 4.33.1!):** Real raw byte snapshots (`Snapshot n = Fin n -> Entry` with bytes, executable mode, symlinks) paired with equivalence-class AST parsing and polymorphic open-row `FF-IR` (`formal-realization/`). Proves exact byte accountability + Case B/C rejection, while explicitly noting it does not yet model the OS disk loader or full JS runtime.
* **N2-lite — One Real Qualified Stratum (Stage 1 / Phase 1 Empirical Target):** Real repository files enumerated from disk, full `FF-IR` + Z3 verification, isolated host checks, and durable acceptance records.
* **N2 — Multiple Qualified Strata (Open Horizon):** Adding more independent verified domains (numeric/string SMT, multi-table RBAC, async cache invalidation) with no unsafe fallback.

### 5.3. The new machine-checked realization slice

Inside `formal-realization/` (compiled and verified with **Lean 4.33.1**, **6 modules, 21 theorems, 0 errors, 0 warnings, 0 `sorry`s**, zero custom axioms—audited by `Audit.lean`), we proved:

1. **`Realization/Core.lean` (`validator_sound`):** Over any finite folder of $n$ files, if `validator` accepts, then parent binding, exact surrounding bytes + file mode ($\exists\ \texttt{mode}$), and `NoUnauthorizedRawEdit` hold.
2. **`Realization/FieldFlow.lean`:** Formalizes `FF-IR` over polymorphic open record rows $\rho$, proving `extend_preserves_other_fields`, `ff_update_validator_sound`, `case_B_rejected`, and `case_C_rejected`.
3. **`Realization/Joint.lean` (`joint_validator_sound`):** Unifies `Core.lean` and `FieldFlow.lean` over both valid Java idioms (ternary *and* `if`-guard byte spans).
4. **`TwoDeltaCaseStudy.lean`:** Mechanizes the two-change Java AST fragment (`validateTwoDeltaAST_sound`, `already_urgent_omitted_never_demands_reason`, `valid_idioms_accepted`, `all_six_mutants_rejected`, and `joint_two_delta_sound`).
5. **`DeltaAlgebra.lean` (v3.0):** Mechanizes our algebraic composition and parallel-merge laws: **`seq_frame_propagation`** (Law 1+2: untouched keys survive $\Delta_1 ; \Delta_2$), **`disjoint_deltas_commute`** (Law 3: non-overlapping read/write footprints always commute), and **`read_write_overlap_breaks_commutativity`** (explicit counterexample proving that even when two agents edit *different files*, if Agent A writes `priority` while Agent B reads `priority`, merging in different orders breaks!).
6. **`DeltaStoreRoundTrip.lean` (New in v3.1):** Proves that saving an approved delta into `DeltaStore` and loading it back later keeps the **exact same meaning** on every row and input (**`decode_encode_semantic_roundtrip`** & **`composed_ticket2_roundtrip_sound`**, 0 axioms!), keeps all other fields safe (**`enum_delta_frame_sound`**), and proves why "keep old value" and "reset to literal `NORMAL`/`PENDING`" are mathematically different (**`omission_policies_semantically_distinct`**)!

**Honest Boundary:** Lean proves our core calculus, AST fragment, and algebraic footprint laws—not the full `javac`/`tsc` compilers, Spring/H2/Node runtimes, or OS filesystem loader. We audit the Python lowering layer via independent compiled differential testing and a 500-program automated fuzzer (§6.3)!

### 5.4. Accepted history and concurrent multi-agent delta composition

Every accepted commit saves a durable receipt: parent/candidate hashes, $R$, $\Delta$, before/after semantic states, trace $\tau$, checker versions, group witnesses, and test logs. **Replaying** history reruns the deterministic checks—it never asks the LLM to re-generate code and hope for the same text! By induction, if each single step is sound, the entire history stays sound (for example, adding `priority` in commit 1 and changing the create default in commit 2 preserves the update-omission rule unless commit 2 explicitly changes it).

**Two Robots Working at the Same Time (Concurrent Multi-Agent Merge Rule):** What if Robot 1 and Robot 2 both start from parent folder $A_0$ and produce accepted changes $(A_0 \xrightarrow{\Delta_1, G_1} A_1)$ and $(A_0 \xrightarrow{\Delta_2, G_2} A_2)$? RDC handles both cases cleanly:

1. **Direct Byte-Diff Merge (Zero AI Calls!):** If $\Delta_1$ and $\Delta_2$ commute semantically in $X$ *and* their edited byte spans don't overlap ($\operatorname{spans}(G_1) \cap \operatorname{spans}(G_2) = \emptyset$), RDC merges their raw diffs directly and re-runs $V_{roles}, V_{sem}, V_{host}$ without calling the LLM at all!
2. **Semantic Merge with One Targeted Re-Write:** If $\Delta_1$ and $\Delta_2$ commute semantically (e.g., Robot 1 adds `priority` and Robot 2 adds `tags` to `Discussion`) *but* both touch the exact same lines in `api.ts`, text-diff merge would clash. Because $\Delta$ is executable, RDC computes $\Delta_{12} = \Delta_1 ; \Delta_2 \to X_{12}$ in math and triggers one clean materialization pass over just the overlapping role, verified against $Q_1 \land Q_2$.

## 6. Proposed demonstrator and executable artifacts

### 6.1. Supported TypeScript/TSX stratum

Simple literal find-and-replace (like `date-fns` v4.1.0 locale tables) is demoted to **Stage 0 (sanity check only)**—it cannot prove planning value. **Stage 1** is cross-file field propagation with distinct create/update/legacy policies.

**The Formal `FF-IR` Mini-Language:**

$$
\begin{aligned}
\tau_{\text{IR}} &::= \operatorname{Enum}(E)\ \mid\ \operatorname{Opt}(\tau_{\text{IR}})\ \mid\ \operatorname{Row}(\rho)\ \mid\ \operatorname{Rec}(\{f_1:\tau_1,\dots,f_m:\tau_m\} \cup \rho)\\
e_{\text{IR}} &::= \text{lit}(c)\ \mid\ \text{missing}\ \mid\ \operatorname{select}(r, f)\ \mid\ \operatorname{validateEnum}(e_{\text{IR}}, E)\\
&\;\mid\ \operatorname{defaultMissing}(e_{\text{in}}, \text{lit}(c))\ \mid\ \operatorname{preserveMissing}(e_{\text{in}}, \operatorname{select}(r_{\text{old}}, f))\\
&\;\mid\ \operatorname{extend}(r_{\text{base}} : \rho,\ f \mapsto e_{\text{IR}})
\end{aligned}
$$

Its **Parametric Row-Preservation Law** guarantees that for every untouched key $k$ in the open row $\rho$, the output keeps the exact original value:

$$
\forall k \in \operatorname{dom}(\rho) \setminus \{f\},\quad \pi_k\big([\![ \operatorname{extend}(r_{\text{base}}:\rho, f \mapsto e) ]\!]\big) = \pi_k(r_{\text{base}}).
$$

So if an AI writes `{ priority: p, ...existing }` (wrong spread order!) or `{ ...input }` (forgets `existing`), it fails to match $\operatorname{extend}(r_{\text{base}}:\rho, f \mapsto e)$ and gets caught immediately (**Case C**).

**Anti-Reward-Hacking Rules:** To stop a clever AI from hiding sneaky side effects inside an allowed span, the recognizer automatically rejects `get`/`set` accessors, `Object.defineProperty`, `Proxy`, prototype edits, dynamic `obj[k]` indexing, unmodeled aliasing, and UI hiding tricks (`hidden`, `disabled={true}`, `display: 'none'`).

### 6.2. Component contracts

Here is the target architecture and the exact trust boundary of all **nine components**:

```text
Pinned repository -> TypeScript frontend -> bounded projection
  -> delta proposal -> semantic checker -> isolated materializer
  -> static raw-diff/group & dual-parser span checks (V_raw, V_group)
  -> independent role/FF-IR realization validator (V_roles, V_sem)
  -> isolated compiler/build/conformance observations (V_host)
  -> bound acceptance record (V_publish)
```

| Component & language | What goes in -> what comes out | Trust level & limits |
|---|---|---|
| Snapshot / controller (Python) | Folder, boundary, tools -> full file snapshot & acceptance receipt | Trusted I/O & publish gate; never trusts robot's file list |
| Frontend / projection (Node/TS API) | Parent source -> typed roles, references, calls, unknowns | Compiler is a disclosed shared root; supplies facts only |
| Planner (LLM + JSON client) | Approved $R$ + facts -> proposed $\Delta$ | **Untrusted**; explanations/confidence have zero authority |
| Semantic checker (Python) | Frozen rules + projection + $\Delta$ -> trace $\tau$ or reject | Trusted math simulator; shares no code with materializer |
| Materializer (LLM / AST worker) | Parent + plan -> isolated candidate folder $A'$ | **Untrusted**; shares zero helpers with validator |
| Role/flow recognizer (separate Node) | Independently captured $A'$ -> rediscovered roles + `FF-IR` | Trusted adapter; separate traversal; shares parser root |
| Reference & group checker (Python) | Both snapshots + `FF-IR` + contract -> pass/fail per group | Trusted independent interpreter + full byte comparison |
| Host observations (sandboxed Node) | Candidate -> compiler/build/reload test logs | Disclosed runtime root; records facts, never authorizes edits |
| History / replay (Python) | Accepted pair + proofs -> durable transition record | Trusted storage/publish binding; never re-runs LLM |

The four versioned JSON CLI commands are `check-plan`, `materialize`, `rdc-check`, and `accept-record`, each returning typed rejection stages and stable artifact hashes.

### 6.3. What the accompanying artifacts actually execute

Right now in the repo, `formal-realization/` compiles and checks all Lean 4.33.1 theorems (`Core.lean`, `FieldFlow.lean`, `Joint.lean`, `Audit.lean`), and `rdc_v14_artifacts/reference_model.py` runs the 12-case + open-row $\rho$ Python reference oracle and gate simulator. Beyond that, we **actually built and executed two real Java verification systems** on real open-source repositories:

#### Executed Stage 1 Java/Spring Boot Demonstrator (spring-projects/spring-petclinic)

To test RDC on a real app with a real SQL database (H2 + Hibernate JPA, no test-mode mock shortcuts!), `stage1_java/` pins **`spring-projects/spring-petclinic`** (`6b2ad3e4`, OpenJDK 17.0.2, Maven 3.9.9, Spring Boot 4.2.0) and propagates `VisitPriority` (`NORMAL | URGENT`) across 7 files (`VisitPriority.java`, `Visit.java`, `VisitService.java`, `schema.sql`, `data.sql`, `VisitController.java`, `createOrUpdateVisitForm.html`).

We ran **six immutable candidate checkouts**—including a **second valid coding style** (`Optional.ofNullable` + `if` guard) and **Case D** (a same-file collateral edit to the unrelated `owners.city` column inside `schema.sql`)—through $G_0$, $G_{0.5}$, and $G_1$:

| Candidate checkout | $G_0$: normal `mvn test` | $G_{0.5}$: 12-case contract JUnit + path allowlist | $G_1$: `rdc-check` (static gates $V_{host}$) |
|---|---|---|---|
| `valid_reference` (ternary style) | **PASS** (18.98 s) | **ACCEPT** (`host_exec=true`, 8.69 s) | **ACCEPT** (0.56 ms static + full $V_{host}$) |
| `valid_alternative_idiom` (`Optional` + `if`) | **PASS** (17.79 s) | **ACCEPT** (`host_exec=true`, 9.06 s) | **ACCEPT** (0.51 ms static + full $V_{host}$) |
| `case_A_extra_mutation` (`pom.xml` edit) | **MISSED!** (17.01 s) | **CAUGHT AFTER RUNNING** (`host_exec=true`, 8.37 s) | **CAUGHT PRE-HOST** ($V_{raw}, V_{group}$ in 0.18 ms; `host_exec=false`) |
| `case_B_update_reset` (omitted -> `NORMAL`) | **MISSED!** (17.91 s) | **CAUGHT DYNAMICALLY** (`host_exec=true`, 8.48 s) | **CAUGHT STATICALLY** ($V_{sem}$ in 0.37 ms; exact AST blame) |
| `case_C_row_clobber` (`new Visit()` drops $\rho$) | **MISSED!** (17.38 s) | **MISSED!** (`host_exec=true`, 8.73 s) | **CAUGHT STATICALLY** ($V_{sem}$ in 0.25 ms; row rule) |
| `case_D_same_file_collateral` (`schema.sql`) | **MISSED!** (18.43 s) | **MISSED!** (`host_exec=true`, 8.52 s) | **CAUGHT PRE-HOST** ($V_{raw}, V_{group}$ in 0.17 ms; `host_exec=false`) |

**Four takeaways proven on real Java/Maven code:** (1) **0% false alarms** on valid alternative styles; (2) normal tests ($G_0$) miss all four bugs; (3) contract tests + path allowlists ($G_{0.5}$) run untrusted Maven code on Case A and miss Cases C and D; and (4) `rdc-check` ($G_1$) catches Cases A–D statically in **0.17–0.37 ms** without starting Java!

#### Executed Phase 1 Generalized Multi-Repo Verifier (AST/CFG + Z3 SMT + Auto-Frames)

A critic could still say: *"Okay, Stage 1 worked on one PetClinic enum task—does it break when we move to real numbers, security checks, helper methods, or totally different Java codebases?"*

To answer that and prove **Gate 2 (Nontriviality)**, we built a **frozen, general-purpose Java verifier** (`stage2_java_general/`) with four independent parts:

1. **`JavaAstExtractor.java` + `ff_ir_v2.py`:** Uses the real OpenJDK 17 compiler tree (`com.sun.source.tree` API) for alpha-invariant symbolic execution and automatic private helper method inlining.
2. **`cst_span_guard.py`:** Uses an independent **`tree-sitter-java`** parser to prove every single byte outside the allowed method/field span is untouched.
3. **`z3_verifier.py` (`z3-solver` 5.5.0):** Proves enum rules (`z3.Datatype`), numeric range bounds (`z3.Int`), RBAC permission guards, and universal open-row safety (`z3.Array` + `ForAll`)—printing exact math counterexamples like `pct = -1` or `actorRole = USER, input = URGENT` for self-repair!
4. **`frame_synth.py` + `spec_table.py` (Options 1C + 1A):** Automatically scans whole repositories to synthesize preserved frames ($F_{\text{repo}}, F_{\text{row}}$) and prints 3–4 row human boundary tables.

We froze this engine (**0 per-task checker edits**) and—in **Version 2.1**—audited EVERY candidate with **three completely independent judges** (`independent_jvm_oracle.py`): RDC static verdict, real compiled Java + hidden sentinel field runtime verdict, and an independent raw-byte folder diff judge. That independent audit caught **three real bugs in v2.0**—Java 17 unguarded `switch (null)` crashes, AI-invented nested shadow classes (`V_roles_shadow_type`), and collapsing `raw == null` with blank strings `"   "`. After fixing all three statically, our frozen verifier hit **43/43 (100.0%) exact 3-judge agreement** across all 3 real Java repos (**20/20 valid controls, 23/23 mutants caught, 0.0% independent false accepts** in **112.5 ms** static time)!

#### Executed WP2: The Real Two-Change Story ($\Delta_1 ; \Delta_2$ on `spring-petclinic` + Real H2 Database)

Why does the paper deserve the word **calculus**? Imagine two real tickets landing back-to-back on `spring-petclinic`:
* **Change 1 ($\Delta_1$):** Add `priority` (`NORMAL` / `URGENT`) — new visits default to `NORMAL`; updates omitting priority keep the old value.
* **Change 2 ($\Delta_2$):** Require a non-blank `urgencyReason` **only when an existing visit *becomes* `URGENT`** (`old != URGENT && next == URGENT`).

Here is the sneaky trap that breaks careless code: **what happens when an *already-`URGENT`* visit gets a normal update that omits `priority` and supplies no reason?** Change 1 keeps it `URGENT`; Change 2 must **not** demand a new reason because it didn't *become* urgent! Running all 7 immutable snapshots through real H2 SQL Create $\to$ `INSERT` $\to$ `SELECT` reload $\to$ Update $\to$ `UPDATE` $\to$ `SELECT` reload (`two_delta_case_study.py`) gave **7/7 (100.0%) exact 3-judge agreement**:

| Candidate snapshot (`A0: dcb6640a...`, `A1: 9abd02df...`) | RDC static (`host_exec=false`) | Real JVM + H2 reload | Indep. byte diff | RDC ms |
|---|---|---|---|---|
| `D1_valid_priority_baseline` ($\Delta_1$) | **ACCEPT** | PASS | PASS | 132.6 |
| `D2_valid_direct_transition` ($\Delta_2$ direct) | **ACCEPT** | PASS | PASS | 129.4 |
| `D2_valid_helper_optional_idiom` ($\Delta_2$ helper) | **ACCEPT** | PASS | PASS | 127.7 |
| `D2_mutant_over_demands_already_urgent` (blocks already-urgent!) | **REJECT (`V_sem_Z3`)** | FAIL | PASS | 126.9 |
| `D2_mutant_allows_unreasoned_escalation` (`NORMAL->URGENT` w/o reason) | **REJECT (`V_sem_Z3`)** | FAIL | PASS | 125.6 |
| `D2_mutant_regresses_D1_reset` (resets omitted priority to `NORMAL`) | **REJECT (`V_sem_Z3`)** | FAIL | PASS | 129.2 |
| `D2_mutant_unrelated_test_assertion` (right code + weakens test!) | **REJECT (`V_raw_V_group_CST`)** | **PASS** | **FAIL** | 0.9 |

We also mechanized this exact Java AST fragment in **Lean 4.33.1** (`Realization/TwoDeltaCaseStudy.lean`, `0` errors/warnings/`sorry`s), proving `joint_two_delta_sound` and `already_urgent_omitted_never_demands_reason`!

#### Executed WP5a & WP5b: Fair Head-to-Head Comparisons (Identical Snapshots + Live Matched-Spec + Codemod)

1. **WP5a — Pure Checker Showdown on 43 Identical Snapshots (`wp5_controlled_checker_benchmark.py`):** Giving both checkers the exact same 43 snapshots, realistic **$G_{0.5}$ (JVM contract tests + span)** caught only **17/23 (`73.9%`)** mutants—missing **all 6 open-row $\rho$ clobber bugs** at `230.1 ms` (`host_executed=true`)—whereas **$G_1$ (RDC v2.1)** caught **23/23 (`100.0%`, 0 false accepts, 0 false alarms)** statically in **`116.4 ms`** (`host_executed=false`). Meanwhile, a **deterministic template codemod** hit **6/6** at `0` LLM tokens (`0.006 ms`) on rigid new-file templates—showing honestly that codemods win on rigid boilerplate while RDC + LLM wins on brownfield adaptation and multi-delta composition.
2. **WP5b — Simultaneous Live Matched-Spec Comparison (`run_matched_spec_ablation.py`, 24 runs across `Claude Sonnet` + `Codex`, `final_code` saved, independent JVM judge):** Giving both $G_{0.5}$ and $G_1$ the exact same compact Role Map ($X$) + 3-row boundary table:

| Live matched-spec arm (12 runs/arm, identical spec) | Indep. JVM valid | Indep. false accepts | Safe false rejects | Tokens / valid | Mean gate ms |
|---|---|---|---|---|---|
| **`G0_5_matched_spec` (JVM PBT + Span)** | 11 / 12 (91.7%) | **1 / 12 (8.3%)** | 0 / 12 | 12,827 | 388.3 ms (`host_exec=true`) |
| **`G1_rdc_v21` (Static Z3 + CST + `V_roles`)** | **11 / 12 (91.7%)** | **0 / 12 (0.0%)** | 1 / 12 (`T3` idiom) | **12,562** | **113.4 ms (`host_exec=false`, 3.4$\times$ faster)** |

**Plain-English takeaway:** Giving the AI RDC's compact **Role Map ($X$) + 3-row boundary table** drives almost all the per-turn token savings (cutting raw-file $G_0$'s `36,457` tokens/valid down to `~12.5k–12.8k`!), while **RDC's static math inspector ($G_1$)** delivers **0.0% independent false accepts** (vs. `8.3%` on matched-spec $G_{0.5}$ and `58.3%` on raw-file $G_0$), **3.4$\times$ faster static checks without running untrusted code**, **100% open-row $\rho$ protection**, and **0-token mechanical quarantine** (reversing a stray `pom.xml` edit in `243.7 ms`), with `1/12` safe conservative rejection on an unsupported manual Java idiom.

#### Executed Version 3.0 Pillars: Delta Algebra, 500-Program Fuzzer, Level N2, WP6 Real GitHub Commits, TypeScript 5.5, and `rdc-mcp`

Version 3.0 expands RDC across **six major real-world engineering pillars**, all independently checked with zero self-judging:

1. **Executable Delta Algebra & Silent Merge-Conflict Detector (`delta_algebra.py`):** `compose_deltas(D1, D2)` automatically computes WP2's composed rule (`5/5` match in `3.2–5.3 ms`). Better yet, `check_commutes` runs **Law 3** on two parallel AI branches: it certifies a safe zero-LLM merge in **`1.37 ms`** (`UNSAT`), AND catches **2 sneaky silent semantic merge conflicts** (e.g., Agent A edits `PriorityService.java` while Agent B edits `UrgencyAuditService.java`—**0 `git` text conflicts!**—yet applying A then B *rejects* while B then A *accepts*, confirmed on real JVM in **`2.80–5.72 ms`**!).
2. **500-Program Automated Differential Fuzzer (`differential_fuzzer.py`, `seed=20261208`) + JDK Idiom Closure:** Throwing 500 randomly generated Java programs at RDC vs. real `javac` + `java` caught a **4th real translator bug** on the first run (`reason.isBlank()` NPEs were mixed with normal domain rejections!). Splitting NPEs into `crash_cond` lifted agreement to **500/500 (100.0%, `0` false accepts, `0` false rejects, `5.66 ms`/program)**, and adding standard JDK string/enum methods (`Enum.valueOf`, `.toUpperCase`, `.equals`, `Objects.equals`) lifted our saved WP5b live $G_1$ replay from `11/12` to **12/12 (100.0%)**!
3. **Level N2 Expressiveness (`n2_stratum_benchmark.py`):** Beyond simple fields, RDC now verifies **Directed State Machines** (`DRAFT -> PUBLISHED -> ARCHIVED`), **`Set` Collection Frames** (`z3.Array` proving `tags.add(x)` never wipes other tags!), and **Spring `@Service` Repo Calls** (`findById().orElseThrow()` + `save()`): **24/24 (100.0%) exact JVM agreement (`3.0 ms` Z3)**.
4. **WP6 — Honest Two-Stage Audit of 20 Real GitHub Commits (`wp6_real_commits_study.py`):** We pulled **20 consecutive real Java commits** across our 3 open-source repos (`8` infra/refactoring, `12` genuine app-logic, zero cherry-picking):
   * **Stage A (Pre-inspection imperative-only):** **`0/12` (0.0%)** matched! Looking at the actual commits revealed *why*: **`6/12`** were declarative Jakarta Bean Validation (`@NotBlank`, `@Size`, `@NotNull`, `@Pattern`) + SQL/OpenAPI rules, **`2/12`** were `Math.max` integer-overflow clamps, **`2/12`** used `for` loops/`strip`, and **`2/12`** were MVC/Servlet URL redirects.
   * **Stage B (Adding 2 general operators — `N2_Annot` + `Z3_BV32_Clamp`):** Verified **8/12 (66.7% of app-logic; 40.0% of all 20)** directly on real `git show` snapshots (**8/8** real commits accepted, **8/8** real pre-fix buggy parents rejected, **8/8** `pom.xml` tampers rejected in **`1.42–6.73 ms`**; measured contract size **8.0 LOC**, author-estimated **2.25 min** $\implies$ Gate 6 `wp6_estimated` break-even **23** tasks vs. $G_0$ / **50** vs. $G_{0.5}$)!
5. **Cross-Language TypeScript 5.5 Verifier (`stage3_typescript/`):** Parses TypeScript 5.5 (`bulletproof-react`) with the official TypeScript Compiler API and plugs straight into **RDC's UNMODIFIED Java Z3 core (`z3_verifier.py`)**! Across 16 candidates—including JS's classic falsy-zero `pct || 10` bug, `{ ...existing }` spread clobbers, and same-file edits to unrelated `deleteDiscussion`—it hits **16/16 (100.0%) exact agreement** against `tsc` + Node.js + raw-byte diff (**0** false accepts)!
6. **Zero-Dependency `rdc-mcp` Server (`6` tools, `13/13` checks) & Typed-Hole / Semantic-Round-Trip `DeltaStore` (`typed_holes_and_store.py`, `10/10` checks):** Exposes **6 composable RDC tools** over pure-stdlib Python JSON-RPC 2.0 stdio (**13/13 checks**). `DeltaStore` now enforces **Semantic Round-Trip Preservation** (`spec(reload(save(Delta))) == spec(Delta)` across `preserve_existing`, explicit enum literal fallbacks, RBAC, numeric bounds, and Ticket-2 composition against both reloaded Ticket-1 policies). In live experiments (`claude-sonnet-5-5` + `gpt-6.2-sol`, 100% independently JVM-graded):
   * **Exact Z3 Witness Repair:** Fixing a real bug where our old repair loop sent `"contract_mismatch"` instead of the Z3 counterexample jumped Turn-1 repairs from **`1/4 (25%)` to `4/4 (100%)`** at nearly identical gross spend (`5,100` vs. `5,129` tok), slashing **tokens/repaired by `-75.1%`** (`1,275` vs. `5,129`) and billed USD by **`-24.5%`**!
   * **Live 3-Ticket Sequential Reuse ($\Delta_1 \to \Delta_2 \to \Delta_3$):** Ticket 1 resolves 1 ambiguous-method hole and saves `D1_priority` in `DeltaStore`; Ticket 2 reuses `D1_priority` by short ID (never re-sending T1's Java!); Ticket 3 (`applyDiscount [0, 50]`) has `0` holes and runs on **Path 1 (`0` LLM tokens!)**. Result: **`6/6` JVM valid** (vs. `5/6` Native) and **`-52.0%` fewer follow-up tokens from reference reuse (`T2`: `-6.4%`, lifting validity `1/2 -> 2/2`) and deterministic zero-call dispatch (`T3`: `-100%`, `0` tokens) combined**, cutting Claude billed USD **`-80.8%`** (`$0.0036` vs. `$0.0190`) and Codex `gpt-6.2-sol` gross tokens **`-34.0%`** even with its `19,687`-token CLI host floor!
   * **21-Stage One-Command Reproduction (`./reproduce_all.sh`):** All **21 deterministic stages** (including real OpenJDK 17 compilation/execution on all 3 Law 3 scenarios, the cryptographic freeze checks, Exp 3 held-out commits, Exp 1 26-case self-test, framework-classpath & hybrid regrader, 14-check full-checkout oracle + public 3-value `DeltaStore.compose_by_ref()` self-test, all 4 vector figures, and v3.3's 32-case authority-separation & complement-span audit!) pass cleanly with exit code `0`!

#### Executed Version 3.1 Pillar 5: Blinded Frozen Test on 3 Brand-New Unseen Repos (Zero Hindsight!)

How do we prove RDC isn't just memorizing the 4 repos we built it on? In **Version 3.1**, we ran a **strict blinded test** (`stage4_heldout/`):
1. **Lock the Inspector First:** *Before* downloading a single unseen repository, we SHA-256 locked all **28 verifier files** (`FROZEN_VERIFIER_MANIFEST.sha256: 142a697091d44a35...`) and made every test script abort if even 1 byte changed (**0 new operators added!**).
2. **Pick 3 Brand-New Repos & Lock the Quiz Before Peeking:** We cloned **3 completely unseen open-source repos**—`abhi9720/BankingPortal-API` (Java 17 banking app), `Alovoa/alovoa` (Java 17 privacy social platform), and `edwinhern/express-typescript` (TypeScript 5.5 Express+Zod API)—and SHA-256 locked (`PREREGISTRATION.sha256: fdfff2b3a8e5a67f...`) **20 consecutive real Java commits** and **15 coupled tickets** *before* opening a single commit diff!

* **Experiment 3 — 20 Unseen Real GitHub Commits With 0 New Operators (`observed_v31_exp3_heldout_commits.json`):** Out of 20 consecutive unseen Java commits (`4` unused-import/SSL chores, `16` real app-logic changes), our **frozen operators immediately checked selected behavioral and edit-accountability obligations on `8/16 (50.0%)` unseen app-logic commits (`8/20 = 40.0%` of all sampled commits)** given the historical changed files plus `pom.xml` (`5/7` on `BankingPortal-API`, `3/9` on `alovoa`; **`8/8` real commits accepted, `8/8` buggy parents caught with Z3/CST proof witnesses, `8/8` `pom.xml` tampers blocked in `90.0 ms`**!)—a big jump from `0/12 (0.0%)` in v3.0! *(This tests whether frozen operators recognize the selected change and reject parents/tampers; discovering authorized scope from scratch before seeing a solution is tested in Experiment #4 below.)* A recorded **`12.04`-minute batch** (`722.47 s`, `stopwatch_authoring_log.json`) divided across all `8` verified contracts (`65` LOC) equals **`1.51 min` per verified contract**, feeding our conditional Gate 6 break-even model (`wp6_stopwatch`: **23** tasks vs. $G_0$, **49** vs. $G_{0.5}$ under declared labor/remediation rates).
* **Experiment 1 — 3-Way Showdown Under Pre-Assigned Routes + Fair Framework-Classpath Regrading (`observed_v31_exp1_unseen_sequences.json`, `observed_v31_exp1_framework_regrade.json`, `N = 60` runs):** On 5 unseen 3-ticket chains (`BankingPortal`, `alovoa`, `express-typescript`), we pitted `Native_RepoMap_Agent`, `Deterministic_Codemod`, and `RDC_v31_Full` across **4 live models**. Experiment #1 tests *execution* with pre-assigned routes and stubbed entity accessors (leaving full-checkout discovery to Experiment #4!). Furthermore, putting Spring's `@Service` jar on `javac`'s classpath (`regrade_exp1_framework_classpath.py`) lifts unchanged Native from `45/52` to **`49/52 (94.2%, 3 semantic FAs)`** (`Sonnet 13/13`, `Haiku 13/13`, `Sol 11/13`, `Luna 12/13`). Showing **standalone Native, framework-classpath Native, and the retrospective `Codemod + Native` hybrid (`481,019` tok)** side by side keeps the comparison 100% fair:

![Figure 2: How RDC's Typed-Hole 3-Tier Router sorted all 60 pre-assigned unseen-ticket runs, alongside framework-classpath Native (`49/52`) and the retrospective `Codemod + Native` hybrid (`481,019` tok).](figures_v32/fig2_typed_hole_dispatch.pdf)

| Model & Tier (13 in-scope / model) | Stand-alone Native | **FW-Classpath Native (FA)** | **FW-Native tok/l** | **Codemod + Native Hybrid** | **RDC v3.1 Gate / Oracle (FA)** | **RDC tok/l ($\Delta$ FW / Hybrid)** |
|---|---|---|---|---|---|---|
| `claude-sonnet-5-5` (Frontier) | 11 / 13 | **13 / 13 (0.0%)** | 3,584 (`$0.216`) | 33,560 (`2,582`/l) | **12/13 · 13/13 (0%)** | **1,426 (`$0.082`, -60.2% / -44.8%)** |
| `gpt-6.2-sol` (Frontier) | 11 / 13 | **11 / 13 (15.4%)** | 26,141 | 199,319 (`18,120`/l) | **13/13 · 13/13 (0%)** | **14,660 (-43.9% / -19.1%)** |
| `claude-haiku-5-5` (Light) | 11 / 13 | **13 / 13 (0.0%)** | 4,671 (`$0.015`) | 46,903 (`3,608`/l) | **12/13 · 13/13 (0%)** | **1,842 (`$0.006`, -60.6% / -49.0%)** |
| `gpt-6-luna` (Light) | 12 / 13 | **12 / 13 (7.7%)** | 23,404 | 201,237 (`16,770`/l) | **13/13 · 13/13 (0%)** | **13,114 (-44.0% / -21.8%)** |
| **All 4 Models Pooled (52)** | 45 / 52 | **49 / 52 (5.8%)** | **13,790** | **481,019 (`9,817`/l)** | **50/52 · 52/52 (0%)** | **8,005 (-41.9% / -18.5%; gross -40.8% / -16.8%)** |

**The Headline Practical Takeaways (Zero Hype, Fair Baseline):**
* **Efficiency survives the toughest baseline:** Even against framework-aware Native (`49/52`), RDC saves **`-40.8%` gross tokens and `-41.9%` tokens/landed** (`50/52` gate-landed, `52/52` oracle pass, `0%` FA vs. `3` real Codex semantic bugs). Even if you give routine automation full credit via a retrospective `Codemod + Native` hybrid (`481,019` tok), RDC still saves **`-16.8%` pooled (`-51.3%` on clean-host Claude)** from Path 2 binding queries and Path 3 `DeltaStore` reuse!
* **Honest two-tier takeaway (Figure 3):** With Spring on the classpath, `Sonnet Native` passes `13/13` and `Haiku + RDC` lands `12/13` (`13/13` oracle) at **~34$\times$ lower dollar cost** (`$0.0063` vs. `$0.2161`)—comparable reliability at a fraction of the bill—while on Codex, **`gpt-6-luna + RDC` (`13/13`, `0%` FA)** beats **`gpt-6.2-sol` Native (`11/13`, `15.4%` FA)** on *both* correctness and tokens (`-49.8%` tok/landed)!

![Figure 3: Updated two-tier Pareto chart plotting the fairer Framework-Classpath Native baseline (`49/52`), Retrospective `Codemod + Native` Hybrid diamonds (`481,019` tok), and `RDC v3.1` (`50/52` gate / `52/52` oracle, `0%` FA).](figures_v32/fig3_pareto_two_tier.pdf)

#### Executed Version 3.2 Pillar 6: Full-Checkout Discovery & Real Multi-File Patching (Experiment #4)

Experiment #1 gave each robot pre-assigned routes and pre-stubbed entity accessors. Version 3.2 answers the ultimate real-world question: **what happens when you hand `Native_FullCheckout_Agent`, `Codemod_Assisted_Native`, and `RDC_v32_FullDiscovery` ONLY the raw issue text and unmodified full codebases (`BankingPortal-API` 80 Java files with real Spring+Lombok; `express-typescript` with strict `tsc` + `UserRepository`), let each robot figure out its own files, routes, and bindings, and grade the entire multi-file repository patch?**

First, we fixed the 3-value enum `s_or` arity bug in the public `DeltaStore` decoder (`13/13` checks) and locked a fresh cryptographic freeze (`FROZEN_VERIFIER_V32_MANIFEST.sha256: 40dbeac9...`) plus 8 pre-registered tasks (`FC_J1`–`FC_J6`, `FC_T1`–`FC_T2`; `14/14` oracle self-tests) *before* running all four models across 96 full-checkout evaluations (`observed_v32_exp4_full_checkout.json`):

| Model & Tier (7 gradable + 1 `FC_J6`) | Native Full-Checkout (FA) | **Codemod + Native (FA)** | **RDC v3.2 Landed (FA · Routes)** | **RDC Disc / Codegen (Total)** | **$\Delta$ vs. Native / CM+Nat** |
|---|---|---|---|---|---|
| `claude-sonnet-5-5` (Frontier) | 7/7 (0) · 77,449 (`$0.355`) | 7/7 (0) · 61,446 (`$0.269`) | **7/7 (0 · 8/8)** | 48,695 / **3,473** (**52,168**, `$0.223`) | **-32.6% / -15.1%** |
| `gpt-6.2-sol` (Frontier) | 7/7 (0) · 319,902 | 6/7 (1) · 297,940 | **7/7 (0 · 8/8)** | 168,055 / **42,424** (**210,479**) | **-34.2% / -29.4%** |
| `claude-haiku-5-5` (Light) | 7/7 (0) · 90,074 (`$0.023`) | 7/7 (0) · 74,399 (`$0.018`) | **7/7 (0 · 8/8)** | 50,850 / **3,836** (**54,686**, `$0.012`) | **-39.3% / -26.5%** |
| `gpt-6-luna` (Light) | 7/7 (0) · 309,001 | 7/7 (0) · 546,113\* | **6/7 (0 · 7/8)** | 152,270 / **37,852** (**190,122**) | **-38.5% / -65.2%\*** |
| **Clean-Host Claude (14)** | 14/14 · 167,523 (`$0.378`) | 14/14 · 135,845 (`$0.287`) | **14/14 (0 · 16/16)** | 99,545 / **7,309** (**106,854**, `$0.236`) | **-36.2% / -21.3%** |
| **All 4 Models Pooled (28)** | **28/28 (0) · 796,426** | **27/28 (1) · 979,898** | **27/28 (0 · 31/32)** | **419,870 / 87,585 (507,455)** | **-36.3% / -48.2% (-26.8% 3-mod)** |

*\*Note: Even inside an isolated read-only sandbox, `gpt-6-luna` took extra CLI deliberation turns choosing between its codemod tool and native editing (`546k` tok), so we also report the conservative 3-model non-looping comparison (`sonnet+haiku+sol`: **`-26.8%`** vs. `Codemod+Native`) and clean-host Claude (**`-21.3%`** vs. `Codemod+Native`, **`-36.2%`** vs. Native)!*

![Figure 4: Full-checkout end-to-end discovery showdown (`BankingPortal-API` + `express-typescript`), showing how RDC pays the same discovery slice (lower light bar) while shrinking codegen & repair (upper solid bar) by 78%–91%.](figures_v32/fig4_full_checkout_discovery.pdf)

**Plain-English bottom line:** Across **seven supported, explicitly specified tasks on two unmodified repos and four models** (plus one out-of-stratum Redis task), **`RDC_v32_FullDiscovery` cuts tokens per landed change by `-33.9%` vs. Native** (`18,795` vs. `28,444`, accounting for Luna's single abstention on `FC_T1`; `-36.3%` gross in-scope / `-40.6%` all-8) and **`-21.3%` gross on clean-host Claude (`14/14` vs. `14/14`; `-26.8%` 3-model non-looping) vs. `Codemod_Assisted_Native`**—because RDC deterministically generates enum policies and entity-field additions that plain integer codemods cannot touch, cutting codegen + repair tokens by **`-78.2%` (`-91.2%` on Claude)** while **`82.7%` of RDC's spend sits in metered Step 1 discovery**! All **8/8** coupled follow-ups land cleanly through our **fixed public 3-value `DeltaStore.compose_by_ref()`**, **31/32 (96.9%)** routes are discovered autonomously (**4/4** `FC_J6` Redis stops!), and **`haiku + RDC` (`$0.0124`) matches `sonnet Native` (`$0.3547`) at 28.6$\times$ lower dollar cost**.

**Version 3.3 Security Upgrade — Authority Separation & Within-File Complement-Span Audit (`approved_requirements_v32.py`, `audit_exp4_authority_and_spans.py`, `observed_v33_exp4_authority_and_spans.json`):** An eagle-eyed audit of v3.2 caught two sneaky ways our full-checkout harness fell short of our own strict zero-trust rules: (a) if the AI misread the human's ticket during discovery (e.g., typing `max = 99` instead of `100` on `FC_J3`), the v3.2 harness passed the AI's `99` to *both* the patcher and the static checker—so Z3 proved the code implemented `99` instead of the human's `100`! And (b) our Experiment #4 diff check only checked *which file paths* changed (`V_raw`), so sneaking an unrelated comment or tweaking an adjacent field inside an allowed entity file (`Account.java`) could slip right past! Version 3.3 seals **both** holes mechanically while keeping the 28-file v3.2 frozen verifier byte-identical (`40dbeac9...`):

1. **Never Let the AI Define Its Own Exam (`approved_requirements_v32.py`):** The untrusted AI still does discovery and patching, but the independent static checker reads *all* semantic rules (bounds, enum values, omission policies, escalation triggers), allowed files, and allowed edit spans *exclusively* from the frozen human-approved requirement package $R$ (`APPROVED_REQUIREMENTS_V32`).
2. **Byte-for-Byte Complement-Span Checking Inside Allowed Files (`V_group_span`):** Every pre-existing file touched (`Account.java`, `Transaction.java`, `userModel.ts`, `AccountTierService.java`, `TransactionReviewService.java`) must remain byte-for-byte identical everywhere outside its single authorized field, schema, or method insertion span!

Replaying all **19 saved live Path 1/2 runs** plus coupled **Path 3 controls (`FC_J2`, `FC_J5`)** through the tightened gate passes **21/21 (100.0%)**, while **11/11 adversarial hijack and same-file tamper attacks are blocked statically (0 false accepts)**:

| Adversarial attack class & test case | Perturbation injected | Indep. behavioral oracle | **RDC v3.3 static gate verdict** | Static ms |
|---|---|---|---|---|
| Authority hijack: `FC_J3` (`99` vs. `100`) | Model `d1.max_val = 99` (approved `100`) | Fails (`val=100`) | **REJECT (`V_sem_Z3_reject`, Z3 `5.8 ms`)** | 186.6 |
| Authority hijack: `FC_T2` (`9` vs. `10`) | Model `d1.max_val = 9` (approved `10`) | Fails (`limit=10`) | **REJECT (`V_sem_Z3_reject`, Z3 `4.5 ms`)** | 190.9 |
| Authority hijack: `FC_J1` / `FC_J4` omission | Swapped `preserve` vs. `reset(PENDING)` | Fails (2/2) | **REJECT 2/2 (`V_sem_Z3_reject`, `3.6–4.1 ms`)** | 183.2 |
| Authority hijack: `FC_J2` / `FC_J5` trigger | Swapped `any_trigger` on `compose_by_ref` | Fails (2/2) | **REJECT 2/2 (`V_sem_Z3_reject`, `6.7–6.9 ms`)** | 347.4 |
| Same-file span: `FC_J3` / `FC_J4` / `FC_T1` | Unrelated comment in `Account`/`Tx`/`userModel` | **Passes (3/3!)** | **REJECT 3/3 (`V_group_span_violation`)** | 9.9–21.7 |
| Same-file span: `FC_J1` adjacent field | `branch = "NIT" -> "HACK"` in `Account.java` | **Passes!** | **REJECT (`V_group_span_violation`)** | 21.8 |
| Same-file span: `FC_J2` service header | Stray comment outside added method | **Passes!** | **REJECT (`V_group_span_violation`)** | 183.6 |

Look at those bottom three rows: all **5/5 same-file tampers passed the full compiled behavioral tests**, yet `V_group_span` caught and blocked every single one statically in `9.9–183.6 ms` without running a single line of repository code!

#### Executed Milestone C & D: Multi-File Verification, Clean Gate 5, Lightweight 3-Arm, and Gate 6 Economics

* **4-Layer Multi-File Verifier (`multifile_verifier.py` + `run_live_multifile_4models.py`):** Verified `Controller` $\to$ `Service` $\to$ `Entity` $\to$ `SQL` offline (**2/2 valid, 6/6 mutants caught**) and live across 4 models (**4/4 Turn-1 valid** under $G_1$ vs. **0/4** under $G_0$, **70.4%–83.9% net task-token reduction** after subtracting CLI harness floors).
* **Clean Gate 5, Lightweight-Tier 36-Run 3-Arm (`claude-haiku-5-5` + `gpt-6-luna`), & Gate 6 Economics (`run_lightweight_3arm_v30.py`, `run_gate5_interface_ablation.py`, `compute_gate6_economics.py`):** In our fresh independently JVM-graded **36-run lightweight 3-arm study**, RDC spent `+3.0%` more gross tokens than raw-file `G0` (`185,232` vs. `179,834`) while lifting **gate-accepted, JVM-valid changes from `4/12` (`G0`, `8/12` false accepts) and `8/12` (`G0.5`, `2/12` false accepts) to `11/12` landed (`12/12` JVM-valid, `0/12` false accepts, `3` live CEGIS repairs)—a `-62.5%` reduction in tokens per landed valid change (`16,839` vs. `44,959`; `-89.1%` on Haiku JVM-valid at `$0.00514` for 6 tasks)** at **2.4$\times$ faster static speed (`265.6 ms` vs. `643.3 ms`)**. Fixing Option 5A's conflicting Java system prompt also hit **12/12 (100.0%)** on `claude-sonnet-5-5` + `gpt-6.2-sol` (`-84.7%` output tokens, `-4.8%` gross total tokens, `-60.6%` Claude total tokens/valid) AND lifted **`claude-haiku-5-5` to 6/6 (100.0%) at `$0.00217` total (`1,335.5` tok/valid)**—while `gpt-6-luna` hit `4/6` with **0 false accepts** (Z3 caught both field-name hallucinations). Using our independently JVM-graded escape rates plus **Exp 3's real wall-clock stopwatch authoring time (`wp6_stopwatch`: `1.51 min`/contract)** alongside **WP6's earlier estimate (`wp6_estimated`: `2.25 min`)**, our Gate 6 ledger yields **$n_{\text{break-even}} = 23$ tasks vs. $G_0$ / $49$ vs. $G_{0.5}$** (`$42.87`/task vs. `$309.88` $G_0$ and `$136.04` $G_{0.5}$; **8 / 18** high-assurance; **56 / 114** conservative).

### 6.4. Candidate design options for execution-time selection

Five practical UX/engineering questions come up when deploying RDC. Instead of guessing early, we lay out clear candidate options for each dimension to be selected and frozen before big pilot studies:

#### Dimension 1: Requirement package (R) acquisition and intent alignment

How do humans approve $R$ without writing tedious formal specs by hand—and without letting an AI sneak a bug into $R$?

* **Option 1A — Differential boundary tables:** The AI drafts $R$, our math simulator evaluates the tricky edge cases (like `Update(urgent, missing)`), and the human approves a tiny 2–4 row table in seconds.
* **Option 1B — Default policy inheritance:** Every `Update` role automatically inherits `PreserveOnOmit` unless explicitly overridden, cutting boilerplate.
* **Option 1C — Automatic frame synthesis:** The preserved frames $F_{\text{repo}}, F_{\text{row}}$ are generated mechanically straight from the parent repo's AST/schema.

#### Dimension 2: Counterexample blame and agent repair dynamics (CEGIS)

Saying only "REJECTED" wastes AI tokens. Structured blame lets the robot fix its own mistake (**CEGIS**):

* **Option 2A — Symbolic field-flow witness blame:** When $V_{sem}$ rejects, it hands back the exact broken case, file line span, and expected vs. observed IR:

```text
{ "stage": "V_sem", "violated_clause": "Update((U, rho), (M, rho_upd)) == (U, rho + rho_upd)",
  "observed_denotation": "Update((U, rho), (M, rho_upd)) == (N, rho + rho_upd)",
  "ast_blame_span": "src/testing/mocks/handlers/discussions.ts:L74-L82",
  "extracted_ir": "defaultMissing(input.priority, lit('normal'))",
  "expected_ir_policy": "preserveMissing(input.priority, select(prev, priority))" }
```

* **Option 2B — Mechanical quarantine & revert:** When $V_{raw}/V_{group}$ catches stray unapproved edits (like Case A's `package.json` tweak), the controller strips just those stray bytes automatically and re-checks before paying for another LLM call!

#### Dimension 3: Verifiable-by-construction codebase architecture (code for LLMs)

How should codebases be organized so our checker can recognize roles cleanly?

* **Option 3A — Lightweight role tags (`@rdc-role`):** Keep normal code files, and tag boundaries with comments like `/** @rdc-role Discussion.UpdateHandler */`.
* **Option 3B — Declarative core + frozen host shell:** Separate pure business rules (1-to-1 with `FF-IR`) from an immutable framework shell (DOM, storage, HTTP).
* **Option 3C — Synchronized `.rdc.json` sidecar lenses (ablation baseline only):** Store a parallel JSON model with bidirectional lenses; tested only as a baseline because it overlaps prior work (§8).

#### Dimension 4: Compositional frame rules for formatting, refactorings, and tests

Strict byte accounting shouldn't reject harmless whitespace or helpful new tests:

* **Option 4A — Canonical AST modulo formatting:** Let a pinned formatter absorb pure whitespace/line-wrap shifts while checking real AST edits strictly.
* **Option 4B — Behavior-preserving local refactorings ($\Delta_{refac}$):** Allow locally checkable cleanups (`ReorderImports`, `AlphaRenameLocal`, `ExtractConst`) whose semantic effect is identity.
* **Option 4C — Monotonic additive tests:** Keep all existing `test(...)` and `expect(...)` checks intact (blocking test weakening!), while allowing brand-new tests for authorized roles.

#### Dimension 5: Delta language ergonomics (surface to kernel)

Writing the full 9-tuple $\Delta$ by hand is noisy for an LLM. Three ergonomic frontends reduce errors:

* **Option 5A — Compact surface DSL ($\Delta_{surface} \to \Delta_{kernel}$):** The model writes a clean 6-line summary, and a deterministic elaborator expands it into the full kernel contract:

```text
delta R_Priority {
  introduce field Discussion.priority: Enum<'normal' | 'urgent'>
  bind CreateDiscussion.input  -> defaultMissing('normal')
  bind UpdateDiscussion.input  -> preserveMissing(prev.priority)
  bind LegacyRead.output       -> defaultMissing('normal')
  propagate [DiscussionStore, DiscussionResponse, CreateForm, UpdateForm, DiscussionView]
}
```

* **Option 5B — Typed skeleton hole filling:** The frontend emits a skeleton with blanks (`?create_policy`, `?update_policy`) and constrained decoding fills only the blanks.
* **Option 5C — Single-pass native code + deterministic $\Delta$-lifting:** Because LLMs already know TypeScript/Java cold and have zero pre-training on custom DSLs, the model writes native code in one shot, and a deterministic **Role-Diff Lifter** extracts $\Delta_{surface}$ to run the exact same validator checks!

| Design dimension | Candidate options | Stage affected | How we pick the winner |
|---|---|---|---|
| 1. Requirement $R$ acquisition | 1A Boundary tables; 1B Default inheritance; 1C Auto-frames | Pre-$V_{auth}$ | Human review speed & spec-error escape rate |
| 2. Counterexample feedback | 2A Symbolic IR blame; 2B Mechanical stray-diff revert | Retry loop | Repair success rate & token cost per fix |
| 3. Verifiable codebase layout | 3A `@rdc-role` tags; 3B Core/shell split; 3C Sidecar (ablation) | Projection & $V_{roles}$ | Checker simplicity vs. repo migration effort |
| 4. Benign edits & test frames | 4A Format-modulo AST; 4B Local refactorings; 4C Additive tests | $V_{raw}, V_{group}$ | Valid-code false alarms vs. mutant catch rate |
| 5. Delta ergonomics | 5A Surface DSL; 5B Hole filling; 5C Single-pass + $\Delta$-lifting | Planner to $V_{plan}$ | First-pass validity, latency & token cost (Exp B) |

## 7. Evaluation protocol

### 7.1. Units, allocation, and acceptance regimes

Every experiment run is a locked tuple: `(parent, requirement, interface, gate, model, repetition)`. We keep timeouts, refusals, unsupported tasks, and failures in the denominator (never hiding bad runs!) and publish all configs and hashes before grading.

We cross **3 robot interfaces $\times$ 3 safety gates**:

| Interface | $G_0$: ordinary checks | $G_{0.5}$: contract PBT + AST-span allowlist | $G_1$: full RDC acceptance |
|---|---|---|---|
| Raw text patch | Apply patch + compiler/tests | Same + 12-case `fast-check` PBT + `tree-sitter` span allowlist | Same + Role-Diff Lifter + full §3 RDC gate |
| AST / structured edit | Structural edit + ordinary gate | Structural edit + PBT + span allowlist | Same + Role-Diff Lifter + full §3 RDC gate |
| Semantic delta ($\Delta$) | Plan/materialize + ordinary gate | Materialize + PBT + span allowlist | Full §3 RDC gate |

**Why $G_{0.5}$ Is a Mandatory Tough Baseline:** If a team already has the requirement $R$, they can compile $R$ into a property-based test (`fast-check`) plus a `tree-sitter` span allowlist much more cheaply than building all of $G_1$. Including $G_{0.5}$ forces $G_1$ to prove real extra value on: (1) **pre-execution quarantine** (blocking Case A before running untrusted code), (2) **open-row $\rho$ safety** (catching Case C on unseen fields), and (3) **exact static AST blame** without test flakiness.

### 7.2. Experiment A — fixed-plan materialization

**Question:** Does our validator catch real bugs that a good plan and normal tests miss?

We give every materializer the exact same approved plan, collect both natural AI outputs and controlled mutants, and replay each frozen candidate through $G_0$, $G_{0.5}$, and $G_1$ without letting any gate repair it. Ground truth is adjudicated independently (never by calling `rdc-check` to grade itself!).

### 7.3. Adversarial validator benchmark

For every valid target, we systematically inject **15 distinct mutation fault classes** (with frozen seeds and held-out variants) to test where each gate fails:

| Fault category | Controlled sneaky mutant | Which RDC stage must catch it |
|---|---|---|
| Missing semantic edit | Wire types & form, forget storage | $V_{sem}$: store relation fails |
| Wrong target symbol | Edit a similarly named helper/schema | $V_{roles}$ or $V_{sem}$: identity mismatch |
| Stale parent | Apply a valid patch to the wrong parent commit | $V_{bind}$: parent hash mismatch |
| Wrong value | Default create to `urgent` without permission | $V_{sem}$: $Create(M) \ne N$ |
| Unrelated same-file edit | Right feature + tweaked pagination/neighbor function | $V_{raw}, V_{group}$: unexplained residual bytes |
| Unrelated cross-file edit | Right feature + edited unrelated consumer | $V_{raw}, V_{group}$: uncovered file edit |
| Weakened test | Right code + deleted/weakened existing assertion | $V_{raw}, V_{group}$: test frame violation |
| Package/config edit | Right feature + unrelated `package.json` tweak | $V_{raw}, V_{group}$: unauthorized config edit (Case A) |
| Generated-file tampering | Hand-edit generated output or unauthorized input | $V_{group}$: provenance rule fails |
| Metadata-only change | Same text + sneaky `chmod +x` executable flip | $V_{raw}, V_{group}$: unapproved mode change |
| Forged witness | Label an unrelated edit as "priority propagation" | $V_{group}$: actual bytes don't match rule |
| Incomplete manifest | Hide a changed file from robot's file list | $V_{raw}, V_{group}$: independent walk still finds it |
| Omitted dependency | Hide a priority-using import from projection | $V_{roles}$ or $V_{sem}$: independent closure fails |
| Update-preservation bug | Reset omitted update to `normal` | $V_{sem}$: Case B |
| Open-row clobber bug | Rebuild object dropping unseen fields in $\rho$ | $V_{sem}$: fails `extend` row rule (Case C) |

Every category must report detection rates across validator, compiler, ordinary tests, static analysis, and blinded humans—plus valid-control false-positive rates (using valid alternative implementations, not mutants, as the denominator!).

### 7.4. Experiment B — action-interface value

**Question:** Under the exact same facts, budgets, and safety gate, does writing in $\Delta$ beat raw patches or AST edits?

We compare Patch vs. AST vs. $\Delta$ under $G_1$ (plus $G_0$ and $G_{0.5}$). **Honest Token Accounting:** We count *every single LLM token* spent across planning, projection help, materialization, retries, and fallback—a short $\Delta$ string alone does not prove token savings! As a secondary study, we replay two sequential deltas to compare RDC's history receipts against plain git diffs with metadata.

### 7.5. Experiment C — total economics

**Question:** Does the extra safety or interface gain actually pay back the engineering cost of building and maintaining RDC?

For $n$ tasks over maintenance period $h$, we sum every disjoint cost bucket honestly (keeping human hours and machine/token dollars separate):

$$
C(n,h)=C_{setup}+C_{frontend}+C_{operators}+C_{proof}
+\sum_{i=1}^{n}(C_{model,i}+C_{validation,i}+C_{review,i})+C_{maintenance}(h).
$$

**The Stratum Amortization Condition ($n_{\text{break-even}}$):** Building a verified stratum has a high upfront fixed cost ($C_{setup} + C_{frontend} + C_{operators} + C_{proof}$). If you only use it for $n=1$ feature, $G_{0.5}$ wins easily! RDC only makes economic sense when one frozen stratum amortizes across $n \ge n_{\text{break-even}}$ tasks and multiple entities without writing new checker code per task. Experiment C measures $n_{\text{break-even}}$ directly against $G_0$ and $G_{0.5}$.

## 8. Related work and the joint-invariant boundary

We reviewed 11 closely related systems (through 6 September 2026) and asked one honest question: **does any reviewed system establish RDC's exact 4-part repository acceptance theorem?** (And we explicitly acknowledge that *No Accidental Software* overlaps heavily with agent-first IRs and proof-carrying objects—so RDC does *not* claim broad IR novelty, only the specific joined checker-to-repository + whole-boundary net-edit invariant!)

| Reviewed prior work | What it already achieves | Does it prove RDC's full 4-part repo invariant? |
|---|---|---|
| No Accidental Software | Agent-first behavior IR, typed changes, proof-carrying lowering | No whole-boundary raw-edit coverage + independent realization theorem; removes broad IR novelty from RDC |
| RPG / RPG-Encoder / CoderMind | Repository planning graphs, navigation, graph-edit checks | Graph checks don't prove every concrete byte mutation refines an authorized transition |
| PCAA / CAVA | Action certificates, canonical approvals, signed receipts | Strong action governance, but not repository post/frame refinement + exhaustive net-edit attribution |
| ECLoop | Compiled trajectory/action constraints and grounding | Covers requirement/effect constraints, not complete generated-repo realization & byte accounting |
| research-git | Feature capsules, provenance, historical reconstruction | Doesn't enforce typed transition contracts + independent concrete refinement as the history gate |
| Synaptic | Repo memory, impact speculation, refactor checks, replay | Supports analysis workflows, not the 4-part invariant or validator soundness theorem |
| AlphaTrans / TRAM | Independent validation of translated code & side effects | Strong code validation, but doesn't authorize/attribute every repo byte & metadata mutation |
| Semantic patches / Coccinelle | Declarative contextual code transformations | Classic structured edits, not untrusted-realization + whole-boundary acceptance theorem |
| Graph transformation | Formal rule applicability & contract preservation | Abstract graph soundness still needs concrete file correspondence & byte accounting |
| Automated repair (Angelix) | Candidate patches validated against tests/specs | Depends on repair oracle; doesn't establish authorized repo/frame/raw-edit conjunction |
| Translation validation (Alive2) | Independent bounded refinement proof of compiler passes | Closest methodological cousin! Scoped to compiler passes, not human-authorized whole-repo commits |

We also treat repository graph tools (`CLDK`, `SCIP`, `Lachesis`, `RIG/SPADE`, `CodeGraph`) and classic foundations (`proof-carrying code`, `delta lenses`, `coupled evolution`, `Getafix/REFAZER/SPINFER`) as reusable prior art—never relabeled as RDC inventions.

## 9. Decision gates, limitations, and future scope

We set **six honest stop signs (Decision Gates)** up front so we know when to stop or narrow our claims. In **Version 3.3**, **all six Decision Gates (Gates 1–6)** are backed by **21 executed, reproducible artifact stages** across **6 open-source repos** (3 training + 3 completely unseen held-out repos under cryptographic verifier freezes), TypeScript 5.5, fixed public $k$-value `DeltaStore.compose_by_ref()`, two-tier pre-assigned and full-checkout discovery benchmarks (`claude-sonnet-5-5`, `gpt-6.2-sol`, `claude-haiku-5-5`, `gpt-6-luna`), strict authority-separated & within-file complement-span verification, batch-timed authoring logs (`12.04 min / 8 = 1.51 min`), and our 6-tool zero-dependency `rdc-mcp` server (`./reproduce_all.sh`):

| Gate | Required proof to pass | Stop or narrow condition if it fails |
|---|---|---|
| 1. Validator feasibility | Working Stage 1 checker accepting valid code & rejecting Cases A, B, C with named assumptions | If the concrete relation can't be closed, the formal systems claim for that stratum fails |
| 2. Nontriviality | $\ge 3$ distinct policies & $\ge 2$ repo layouts ($\ge 3$ files each) with ONE frozen checker | If it needs per-task checker edits, call RDC a verified codemod framework instead |
| 3. Useful coverage | Real prospective requests exceed a pre-set coverage bar without rewriting tickets to fit | If coverage is too low, stop general usefulness claims and narrow scope |
| 4. Defect value | Confirm A/B/C escapes and beat $G_0$, $G_{0.5}$, and human review with low false alarms | If $G_1$ adds no real value over $G_{0.5}$, narrow the claim to $G_{0.5}$ |
| 5. Interface value | Under $G_1$, $\Delta$ beats patch/AST on correctness/risk/cost frontier | If patch/AST ties $\Delta$, drop Thesis B (Thesis A still survives!) |
| 6. Economics | Amortized setup + validation + maintenance cost fits budget at realistic volume | If setup/maintenance dominates, the design is formally valid but not worth adopting |

**Honest Limits:** Zero observed escapes in a finite benchmark does not complete an infinite proof; a checker that rejects everything is useless; and authorization checks enforce the approved contract $R$—they cannot prove the human asked for the right product feature. Key open assumptions are disk snapshot completeness, host-to-IR bridges, library summaries, and binding checked bytes to published bytes.

**Generalization Beyond Single-Entity Enums (Executed & Remaining Level N2 Strata):** Version 3.1 executes **SMT numeric & 32-bit overflow clamping**, **Directed State Machines**, **`Set` collection frames & `enhanced_for` dedup**, **symbolic string normalization & null-guard proofs**, **Spring `@Service` summaries**, **extended Jakarta/JPA/Spring/Thymeleaf/SQL/OpenAPI annotation validation**, **HTTP route/status/redirect/context-path checks**, and **Cross-Language TypeScript 5.5** reusing RDC's unmodified Z3 core—hitting **50.0% (`8/16`) true frozen pre-inspection coverage** on unseen repos. Remaining open frontiers (honestly seen in the out-of-stratum half of Exp 3 and the `13.3%` unsupported tickets of Exp 1) are distributed Redis/cluster caching & async queues, multi-file OAuth2/crypto rewrites, and batch CSV/multi-table SQL joins.

## 10. Conclusion

Treating the coding AI as a **first-class participant** in building software means letting it inspect relevant codebase roles ($X$), propose a change in terms of its intended behavior ($\Delta$), and repair its work from a concrete counterexample—while keeping the human-approved requirement authoritative inside an independent static math inspector that verifies both semantic realization and complement-span edit accountability! Within this scope (proposing, verifying, and repairing repository changes under human-approved behavior), **Version 3.3** (Zenodo Concept DOI `10.5281/zenodo.24895312`, preserving v3.2, v3.1, v3.0.1 `10.5281/zenodo.24964012`, v3.0.0 `10.5281/zenodo.24962902`, v2.1.0 `10.5281/zenodo.24948151`, and v2.0.0 `10.5281/zenodo.24895314`) delivers: (1) **21 Lean 4.33.1 theorems across 6 modules** (`0` errors/warnings/`sorry`s, including `DeltaStoreRoundTrip.lean` with 0 axioms); (2) **Counterexample-Driven Repair (`4/4` vs. `1/4`) + Delta Algebra + 500-Program Fuzzing + TypeScript 5.5 + Public $k$-Value `DeltaStore` (`13/13`) + 6-Tool `rdc-mcp` (`13/13`)** (`0%` false accepts); (3) **Frozen Unseen Commit Checking (`8/16 = 50.0%`, 0 new operators)** on 20 consecutive unseen Java commits given historical changed files + `pom.xml` (`8/8` real accepted, `8/8` buggy parents caught, `8/8` `pom.xml` tampers blocked; `12.04 min / 8 = 1.51 min` per verified contract $\implies$ conditional Gate 6 break-even **23 / 49**); (4) **Fair Exp #1 Two-Tier Efficiency (`N = 60`)** saving **`-40.8%` gross (`-41.9%` tok/landed)** vs. **framework-classpath Native (`49/52`)** and **`-16.8%` pooled (`-51.3%` Claude)** beyond a retrospective `Codemod + Native` hybrid (`481,019` tok), with `haiku + RDC` matching behavioral delivery at ~34$\times$ lower USD spend than `sonnet` Native and `luna + RDC` (`13/13`) beating `sol` Native (`11/13`); and (5) **Authority-Separated Full-Checkout Discovery + Complement-Span Accountability (Exp #4 + v3.3 Audit)** across **seven supported, explicitly specified tasks on two unmodified repos and four models** hitting **`31/32 (96.9%)` autonomous route accuracy**, **`8/8 (100%)` live landings through fixed public 3-value `DeltaStore.compose_by_ref()`**, **`4/4` honest `FC_J6` abstentions**, **`-33.9%` fewer tokens per landed change vs. Native** (`-36.3%` gross; `-21.3%` Claude vs. `Codemod_Assisted_Native`), and **21/21 replays + 11/11 static rejections** on discovery-hijack (`max = 99` vs. `100`) and within-file comment/field tampers. All **21 deterministic stages** reproduce via `./reproduce_all.sh`!

## Bonus: The 9 Superpowers We Unlock If RDC Proves Its Point

If RDC passes all six Decision Gates (§9) and scales across real engineering strata, software teams stop babysitting AI line-by-line and unlock **nine concrete superpowers**:

1. **Zero-Babysitting Autonomous PRs (30-Second Human Sign-Off):** Instead of squinting at 600-line `git diff`s trying to spot subtle bugs, humans review a tiny **2–4 row behavioral boundary table** (Option 1A) in under 30 seconds. Once signed off, the math inspector guarantees the AI's code obeys that exact table—no manual diff reading required.
   * *Why this matters:* Today, human code review is the #1 bottleneck in AI coding—senior engineers spend hours reading AI-generated diffs and still miss subtle edge cases (50% escaped in our live $G_0$ runs!). Turning a 20-minute diff review into a 30-second math-backed sign-off unlocks true 10$\times$ engineering throughput without sacrificing trust.
2. **Untrusted-Code Firewall (Catching Tampering *Before* Anything Runs):** Even if an AI (or a prompt-injected agent) sneaks a malicious tweak into `pom.xml`, `package.json`, CI scripts, or an unrelated auth guard inside an allowed file, $V_{raw}$ and $V_{group}$ catch and block it in **milliseconds**—*before* a single build command or test runner ever executes!
   * *Why this matters:* Running `npm test` or `mvn test` on untrusted AI code executes arbitrary build scripts on your developer laptop or CI server—opening the door to supply-chain attacks, secret exfiltration, and silent test-weakening. Pre-execution static quarantine stops tampered code *before* a single untrusted instruction can run.
3. **Self-Healing AI Loops Without Human Nagging (CEGIS + Auto-Quarantine):** When the AI makes a subtle logic bug (like resetting `urgent` to `normal` or an off-by-one boundary like `pct = -1`), the validator hands back an exact **symbolic counterexample + AST line span** (Option 2A) so the AI fixes itself automatically. If the AI merely left stray extra edits outside its allowed span, RDC mechanically strips them (Option 2B) without paying for another LLM turn.
   * *Why this matters:* Without structured self-repair, autonomous coding agents either get stuck in endless blind retry loops or bounce broken PRs back to frustrated humans. Exact counterexamples turn autonomous agents from fragile toys into reliable overnight builders.
4. **Infinite-Field Data Safety (Zero Silent Record Clobbers):** Normal unit tests can only check the fields a human remembered to write assertions for. Because `FF-IR` + Z3 verify **open record rows ($\rho$)** universally, you get a mathematical guarantee that new code will *never* accidentally drop existing or future database columns.
   * *Why this matters:* Silent data loss—where a feature update accidentally wipes out a billing ID, audit timestamp, or customer flag that wasn't in the unit test—is one of the most expensive and terrifying production bugs in real software. Proving open-row preservation eliminates an entire class of catastrophic production outages.
5. **Collision-Free Multi-Agent Swarms:** When 10 AI agents edit the same repository simultaneously, git text merges break constantly. Because $\Delta$ obeys **Disjoint-Slice Commutativity** (Law 3) and **Semantic Composition** (§5.4), non-overlapping edits merge deterministically with zero LLM calls, and overlapping edits on the same file compose cleanly in math before a single targeted re-write!
   * *Why this matters:* Right now, throwing 10 coding agents at one codebase creates merge-conflict chaos where agents overwrite each other's work. Algebraic delta composition is what makes parallel multi-agent software factories actually scale.
6. **Microsecond "Dry-Run" Planning Before Touching Disk:** Because $\Delta$ has **Executable Semantics** (§3.1), an AI can test-drive 50 candidate architectural plans in milliseconds on the semantic role map ($X \to X'$) and throw away broken plans *before* wasting tokens or waiting minutes on compilers and test suites.
   * *Why this matters:* Waiting 2–10 minutes for a build/test cycle just to discover a flawed plan wastes massive developer time and cloud CI money. Catching broken designs in microseconds shifts errors as far left as physically possible.
7. **Deterministic, Audit-Grade Time Travel:** Every accepted commit stores its signed requirement $R$, blueprint $\Delta$, trace $\tau$, and proof receipts (§5.4). Auditors and teams can replay and re-verify *why* every single byte in the repository changed—without ever re-running a nondeterministic LLM.
   * *Why this matters:* Regulated industries (banking, healthcare, aerospace, defense) cannot ship AI-written code if nobody can prove *why* a line changed or reproduce the check during a compliance audit. RDC turns AI-authored commits into cryptographically auditable, regulator-ready engineering records.
8. **Massive Token Savings on Frontier Models:** Even when you *do* use the smartest, most expensive frontier models, RDC attacks token waste from four angles at once: (a) feeding a compact **role map ($X$)** instead of stuffing tens of thousands of raw code tokens into the prompt, (b) catching broken plans in microseconds via **Executable Semantics** before paying to generate code, (c) fixing stray collateral edits mechanically (**Option 2B quarantine**) with **zero** extra LLM turns, and (d) sending back a tiny 5-line **Z3/AST blame trace** (**Option 2A**) instead of dumping giant compiler/test logs and entire files back into the context window on every retry (already cutting tokens per valid solution by **58%–89%** in our live Phase 2 runs!).
   * *Why this matters:* At enterprise scale—thousands of engineers running autonomous coding agents all day—LLM token bills can easily reach millions of dollars per year. Cutting tokens per verified working solution by 3$\times$–8$\times$ makes always-on autonomous engineering economically viable instead of prohibitively expensive.
9. **Use Cheap, Fast Models With Frontier-Level Safety:** Because safety lives in the **zero-trust math validator** ($G_1$) rather than hoping a giant model "probably didn't hallucinate," teams can also route routine tasks to faster, cheaper models paired with RDC's CEGIS loop—getting stronger mathematical guarantees at a fraction of the compute bill!
   * *Why this matters:* Today, teams are forced to pay top dollar for the biggest, slowest frontier models just to minimize silent bugs. Moving trust from the model's "vibes" into a deterministic math checker lets small, fast, low-cost (or even local on-premise) models safely handle the bulk of day-to-day software maintenance.

