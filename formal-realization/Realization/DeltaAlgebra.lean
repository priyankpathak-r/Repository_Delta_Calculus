import Realization.FieldFlow

namespace RDC.Realization.DeltaAlgebra

open RDC.Realization.FieldFlow

/-- A framed algebraic delta operating over an arbitrary open record row `Row K V`.
    - `reads` and `writes` declare the semantic footprint of the delta.
    - `apply` maps an input row to an optional output row (`none` = reject).
    - `frame_sound` guarantees every key outside `writes` is preserved untouched.
    - `read_local` guarantees `apply` depends ONLY on keys in `reads` (for acceptance and written values). -/
structure FramedDelta (K V : Type) [DecidableEq K] where
  reads : K → Bool
  writes : K → Bool
  apply : Row K V → Option (Row K V)
  frame_sound :
    ∀ r r' k, apply r = some r' → writes k = false → r' k = r k
  read_local_accept :
    ∀ r₁ r₂, (∀ k, reads k = true → r₁ k = r₂ k) →
      (apply r₁).isSome = (apply r₂).isSome
  read_local_write :
    ∀ r₁ r₂ r₁' r₂' k,
      (∀ j, reads j = true → r₁ j = r₂ j) →
      apply r₁ = some r₁' →
      apply r₂ = some r₂' →
      writes k = true →
      r₁' k = r₂' k

/-- Sequential composition of two framed deltas (Law 1: Delta_1 ; Delta_2). -/
def applySeq [DecidableEq K] (d₁ d₂ : FramedDelta K V) (r : Row K V) : Option (Row K V) :=
  match d₁.apply r with
  | none => none
  | some r₁ => d₂.apply r₁

/-- Law 2 — Inductive Frame Propagation:
    Any key untouched by both `d₁.writes` and `d₂.writes` is preserved identically across `d₁ ; d₂`. -/
theorem seq_frame_propagation [DecidableEq K] (d₁ d₂ : FramedDelta K V)
    (r r₂ : Row K V) (k : K)
    (hSeq : applySeq d₁ d₂ r = some r₂)
    (hW1 : d₁.writes k = false)
    (hW2 : d₂.writes k = false) :
    r₂ k = r k := by
  unfold applySeq at hSeq
  cases h1 : d₁.apply r with
  | none => simp [h1] at hSeq
  | some r₁ =>
    simp [h1] at hSeq
    have hStep2 := d₂.frame_sound r₁ r₂ k hSeq hW2
    have hStep1 := d₁.frame_sound r r₁ k h1 hW1
    rw [hStep2, hStep1]

/-- Disjointness predicate for Law 3 (Concurrent Multi-Agent Commutativity):
    Neither delta writes any key read or written by the other. -/
def DisjointFootprints [DecidableEq K] (d₁ d₂ : FramedDelta K V) : Prop :=
  (∀ k, d₁.writes k = true → d₂.reads k = false ∧ d₂.writes k = false) ∧
  (∀ k, d₂.writes k = true → d₁.reads k = false ∧ d₁.writes k = false)

/-- Law 3 — Disjoint-Slice Commutativity (`Delta_1 || Delta_2`):
    If two framed deltas have disjoint read/write footprints, their sequential compositions
    `d₁ ; d₂` and `d₂ ; d₁` are extensionally identical on EVERY polymorphic open row `r : Row K V`. -/
theorem disjoint_deltas_commute [DecidableEq K] (d₁ d₂ : FramedDelta K V)
    (hDisj : DisjointFootprints d₁ d₂) (r : Row K V) :
    applySeq d₁ d₂ r = applySeq d₂ d₁ r := by
  obtain ⟨h12, h21⟩ := hDisj
  unfold applySeq
  cases hA : d₁.apply r with
  | none =>
    cases hB : d₂.apply r with
    | none => rfl
    | some rB =>
      -- Since d₂ preserves all keys read by d₁, d₁.apply rB must also be none!
      have hEqReads1 : ∀ k, d₁.reads k = true → rB k = r k := by
        intro k hk
        have hW2f : d₂.writes k = false := by
          cases hw : d₂.writes k with
          | false => rfl
          | true =>
            have ⟨hr1f, _⟩ := h21 k hw
            rw [hr1f] at hk
            contradiction
        exact d₂.frame_sound r rB k hB hW2f
      have hSome := d₁.read_local_accept rB r hEqReads1
      rw [hA] at hSome
      cases hA2 : d₁.apply rB with
      | none => simp [hA2]
      | some _ => simp [hA2] at hSome
  | some rA =>
    have hEqReads2 : ∀ k, d₂.reads k = true → rA k = r k := by
      intro k hk
      have hW1f : d₁.writes k = false := by
        cases hw : d₁.writes k with
        | false => rfl
        | true =>
          have ⟨hr2f, _⟩ := h12 k hw
          rw [hr2f] at hk
          contradiction
      exact d₁.frame_sound r rA k hA hW1f
    cases hB : d₂.apply r with
    | none =>
      have hSome := d₂.read_local_accept rA r hEqReads2
      rw [hB] at hSome
      cases hB2 : d₂.apply rA with
      | none => simp [hB2]
      | some _ => simp [hB2] at hSome
    | some rB =>
      have hEqReads1 : ∀ k, d₁.reads k = true → rB k = r k := by
        intro k hk
        have hW2f : d₂.writes k = false := by
          cases hw : d₂.writes k with
          | false => rfl
          | true =>
            have ⟨hr1f, _⟩ := h21 k hw
            rw [hr1f] at hk
            contradiction
        exact d₂.frame_sound r rB k hB hW2f
      have hSomeB2 := d₂.read_local_accept rA r hEqReads2
      rw [hB] at hSomeB2
      have hSomeA2 := d₁.read_local_accept rB r hEqReads1
      rw [hA] at hSomeA2
      cases hB2 : d₂.apply rA with
      | none => simp [hB2] at hSomeB2
      | some rAB =>
        cases hA2 : d₁.apply rB with
        | none => simp [hA2] at hSomeA2
        | some rBA =>
          simp only [hB2, hA2]
          congr 1
          funext k
          cases hw1 : d₁.writes k with
          | true =>
            have ⟨_, hw2f⟩ := h12 k hw1
            have h1 := d₂.frame_sound rA rAB k hB2 hw2f
            have h2 := d₁.read_local_write rB r rBA rA k hEqReads1 hA2 hA hw1
            rw [h1, ← h2]
          | false =>
            cases hw2 : d₂.writes k with
            | true =>
              have h1 := d₁.frame_sound rB rBA k hA2 hw1
              have h2 := d₂.read_local_write rA r rAB rB k hEqReads2 hB2 hB hw2
              rw [h2, ← h1]
            | false =>
              have hAB1 := d₂.frame_sound rA rAB k hB2 hw2
              have hAB2 := d₁.frame_sound r rA k hA hw1
              have hBA1 := d₁.frame_sound rB rBA k hA2 hw1
              have hBA2 := d₂.frame_sound r rB k hB hw2
              rw [hAB1, hAB2, hBA1, hBA2]

/-- Concrete witness proving that when two deltas violate DisjointFootprints
    (Agent A writes `priority = urgent` while Agent B reads `priority` and rejects urgent
    without reason), `(A ; B)` rejects while `(B ; A)` accepts! -/
theorem read_write_overlap_breaks_commutativity :
    let dA : FramedDelta Nat Nat := {
      reads := fun _ => false,
      writes := fun k => k == 0,
      apply := fun r => some (extendRow r 0 1),
      frame_sound := by
        intro r r' k h hw
        cases h
        have hne : k ≠ 0 := by simpa using hw
        exact extend_preserves_other_fields r 0 k 1 hne,
      read_local_accept := by intro _ _ _; rfl,
      read_local_write := by
        intro r₁ r₂ r₁' r₂' k _ h1 h2 hw
        cases h1; cases h2
        have hk : k = 0 := by simpa using hw
        simp [extendRow, hk]
    }
    let dB : FramedDelta Nat Nat := {
      reads := fun k => k == 0,
      writes := fun _ => false,
      apply := fun r => if r 0 == some 1 then none else some r,
      frame_sound := by
        intro r r' k h _
        by_cases h0 : (r 0 == some 1) = true
        · simp [h0] at h
        · simp [h0] at h; rw [← h],
      read_local_accept := by
        intro r₁ r₂ heq
        have h0 := heq 0 (by decide)
        simp [h0]
        split <;> rfl,
      read_local_write := by
        intro _ _ _ _ _ _ _ _ hw; simp at hw
    }
    let r0 : Row Nat Nat := fun _ => some 0
    applySeq dA dB r0 ≠ applySeq dB dA r0 := by
  intro dA dB r0 hEq
  have hL : applySeq dA dB r0 = none := by
    simp [applySeq, dA, dB, extendRow]
  have hR : applySeq dB dA r0 = some (extendRow r0 0 1) := by
    simp [applySeq, dA, dB, r0]
  rw [hL, hR] at hEq
  cases hEq

end RDC.Realization.DeltaAlgebra
