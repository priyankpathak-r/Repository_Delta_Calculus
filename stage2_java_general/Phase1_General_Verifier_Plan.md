# Phase 1 Plan: General Java AST/CFG + Z3 SMT + Auto-Frame Verifier (`stage2_java_general/`)

## Goal
Eliminate the *"this only works on one hand-crafted enum task"* objection (Gates 2 & 3) by building a **single frozen verifier** that handles arbitrary Java idioms, numeric/string/auth invariants, open-row preservation, and multiple open-source Java repositories with **0 lines of per-task checker code** and **< 2% false positives**.

## Architecture
1. **Auto-Frame & Spec Acquisition (`frame_synth.py`, `spec_table.py` — Options 1A + 1C):** Automatically synthesize $F_{\text{repo}}$ and $F_{\text{row}}(\rho)$ from parent AST/SQL schemas and generate 3–4 row Z3 differential boundary tables for < 30 s human approval.
2. **Independent CST Raw-Diff & Complement Span Gate (`cst_span_guard.py` — `tree-sitter-java`):** Independently parses parent and candidate files into CSTs, maps every changed byte in `DiffRaw_B(A, A')` to its minimal enclosing CST node, and proves exact byte-for-byte complement identity outside authorized spans before `javac`/`mvn` runs.
3. **Alpha-Invariant Java AST/CFG Extractor (`JavaAstExtractor.java` — OpenJDK 17 `com.sun.source.tree`):** Parses methods into SSA-like intra-procedural dataflow, normalizes variable names (alpha-invariance), inlines private helpers, and normalizes `if/else`, `switch`, ternary, and `Optional` into canonical `FF-IR v2` JSON.
4. **Z3 SMT Relational & Open-Row Verifier (`z3_verifier.py` — `z3-solver`):** Verifies finite enums, numeric bounds, string/nullability rules, cross-entity auth guards, and universal open-row preservation (`z3.Array` + `ForAll`). Returns `UNSAT` (proved equivalent) or `SAT` with a concrete counterexample model localized to the offending CST span.

## Milestones
- **M1:** Install `tree-sitter-java` + `z3-solver`; build `JavaAstExtractor.java` (OpenJDK 17 `jdk.compiler`) + `cst_span_guard.py` (`tree-sitter-java`).
- **M2:** Alpha-invariant intra-procedural dataflow + private helper inlining + control-flow normalization into `FF-IR v2`.
- **M3:** Z3 SMT relational verifier + automatic CEGIS counterexample blame.
- **M4:** Automatic frame synthesis (`frame_synth.py`) + differential boundary table generator (`spec_table.py`).
- **M5:** Freeze verifier and run 30+ diverse tasks across 3 open-source Java repositories (including two-delta sequential history replay) with < 2% false positives and 0 per-task checker edits.
