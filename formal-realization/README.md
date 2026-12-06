# Bounded artifact-realization nucleus (N1.5 slice)

This is a new, restricted mechanization accompanying RDC v1.3. It is separate from the older `formal/` N0 artifact. It does not implement or prove a general TypeScript validator.

Run with the pinned Lean 4.33.1 toolchain:

```sh
cd formal-realization
lake build
lake env lean Audit.lean
```

`Realization/Core.lean` defines:

* `Snapshot n = Fin n -> Entry`, where an entry is absent, regular bytes plus an executable flag, or a symlink target. `Fin n` is an already complete path inventory supplied to the model.
* `diffRaw`, a finite partial map of changed entries containing exact before/after values, and `applyDiff`.
* A fixed profile with one target path and frozen byte strings before and after a one-byte literal. The literal has values ASCII `0` or `1`.
* An untrusted delta with exact expected parent and expected/replacement values.
* A candidate parser that consumes the frozen prefix, reads a byte, checks the suffix, and decodes the literal. It does not call a materializer or regenerate a candidate source file.
* An executable Boolean validator that checks the parent, all non-target entries, target entry kind and mode, and independently decoded before/after values.

The main theorem is `validator_sound`: acceptance implies exact parent binding, the requested literal transition stated directly over raw bytes, and authorization of every nonempty raw-diff entry. `decode_sound` connects the parser to the separately stated byte-level relation. `diff_reconstructs` proves reconstruction. `reject_extra_path` proves rejection of a change at any non-target path.

Nine kernel-checked concrete examples cover a valid change, unchanged wrong value, unrelated config change, target mode change, same-file trailing bytes, deletion, creation, symlink replacement, and stale parent. They are implementation sanity examples, not a measured validator benchmark or empirical agent result.

## Exact boundary

The semantic state is one Boolean. The theorem covers this literal correspondence model for arbitrary finite inventory size; it does not cover arbitrary TypeScript semantics. A profile's bytes need not even encode valid TypeScript. The example uses `export const flag = '0';`, but no theorem connects the recognizer to a TypeScript compiler or ECMAScript execution.

The following remain outside the proof: filesystem enumeration; path normalization and aliasing; hashing; JSON serialization; real metadata beyond the admitted executable flag; external effects; authority of requirements; general N1 contract composition; multi-slot and cross-file field propagation; Zod/React/MSW behavior; actual storage publication. A loader that omits a changed path can invalidate the applicability of the theorem to the real repository even though the Lean theorem is sound.

There is no materializer in the trusted code. Candidate construction in `Examples.lean` is only test data. `digit` appears in the mathematical specification; the decoder checks literal byte constants independently. This is logical separation within one Lean artifact, not organizational diversity or protection from a shared specification error.

The next useful step is to connect a pinned host recognizer and complete raw-snapshot loader to this model, then generalize the correspondence to the finite field-flow language in the proposed Stage 1 TypeScript/TSX demonstrator. More generic evaluator algebra does not close that obligation.
