import Realization.FieldFlow
import Realization.DeltaAlgebra

namespace RDC.Realization.DeltaStoreRoundTrip

open RDC.Realization.FieldFlow
open RDC.Realization.DeltaAlgebra

/-- Explicit stakeholder-approved omission policy for an update delta when the
    incoming payload omits the target field (`none`). -/
inductive OmissionPolicy (V : Type) where
  | preserveExisting
  | fallbackLiteral (val : V)
  deriving DecidableEq, Repr

/-- Structured contract for an approved field-update delta over an arbitrary open row `Row K V`.
    `guard` models authorization / validity preconditions (e.g., RBAC or range guards). -/
structure EnumUpdateDelta (K V : Type) where
  targetField : K
  omissionPolicy : OmissionPolicy V
  guard : Row K V → Option V → Bool

/-- Direct operational semantics of an approved `EnumUpdateDelta` over an open row `r : Row K V`. -/
def evalEnumDelta [DecidableEq K] (d : EnumUpdateDelta K V) (r : Row K V) (input : Option V) :
    Option (Row K V) :=
  if d.guard r input = false then
    none
  else
    match input with
    | some v => some (extendRow r d.targetField v)
    | none =>
      match d.omissionPolicy with
      | .preserveExisting => some r
      | .fallbackLiteral v => some (extendRow r d.targetField v)

/-- Canonical revision-bound record persisted inside `DeltaStore`. -/
structure StoredDeltaRecord (K V : Type) where
  storedField : K
  storedPolicy : OmissionPolicy V
  storedGuard : Row K V → Option V → Bool

/-- Lossless serialization of an approved delta into `DeltaStore`. -/
def encodeDelta (d : EnumUpdateDelta K V) : StoredDeltaRecord K V :=
  { storedField := d.targetField
    storedPolicy := d.omissionPolicy
    storedGuard := d.guard }

/-- Semantic-preserving reconstruction of a contract from a `DeltaStore` record. -/
def decodeDelta (rec : StoredDeltaRecord K V) : EnumUpdateDelta K V :=
  { targetField := rec.storedField
    omissionPolicy := rec.storedPolicy
    guard := rec.storedGuard }

/-- **Theorem 1 (DeltaStore Semantic Round-Trip Preservation):**
    Saving an approved delta to `DeltaStore` and reconstructing its contract preserves
    both its acceptance condition and resulting open-row state for EVERY row `r` and
    EVERY input (present or omitted), under BOTH `preserveExisting` and `fallbackLiteral`. -/
theorem decode_encode_semantic_roundtrip [DecidableEq K]
    (d : EnumUpdateDelta K V) (r : Row K V) (input : Option V) :
    evalEnumDelta (decodeDelta (encodeDelta d)) r input = evalEnumDelta d r input := by
  rfl

/-- **Theorem 2 (Reloaded Cross-Ticket Composition Soundness):**
    Verifying or composing a follow-up Ticket-2 delta `d₂ : FramedDelta K V` against
    a Ticket-1 contract reloaded from `DeltaStore` yields the EXACT same composite
    acceptance and output row as composing directly against the original Ticket-1 contract. -/
theorem composed_ticket2_roundtrip_sound [DecidableEq K]
    (d₁ : EnumUpdateDelta K V) (d₂ : FramedDelta K V)
    (r : Row K V) (input : Option V) :
    (evalEnumDelta (decodeDelta (encodeDelta d₁)) r input).bind d₂.apply =
    (evalEnumDelta d₁ r input).bind d₂.apply := by
  rw [decode_encode_semantic_roundtrip]

/-- **Theorem 3 (Frame Soundness Across Both Omission Policies):**
    For every untouched open-row field `k ≠ d.targetField`, evaluating `d` preserves `r k`
    identically regardless of whether the input is provided or omitted and regardless of
    which omission policy is active. -/
theorem enum_delta_frame_sound [DecidableEq K]
    (d : EnumUpdateDelta K V) (r r' : Row K V) (input : Option V) (k : K)
    (hEval : evalEnumDelta d r input = some r')
    (hNe : k ≠ d.targetField) :
    r' k = r k := by
  unfold evalEnumDelta at hEval
  by_cases hg : d.guard r input = false
  · simp [hg] at hEval
  · simp [hg] at hEval
    cases input with
    | some v =>
      simp at hEval
      rw [← hEval]
      exact extend_preserves_other_fields r d.targetField k v hNe
    | none =>
      cases hp : d.omissionPolicy with
      | preserveExisting =>
        simp [hp] at hEval
        rw [← hEval]
      | fallbackLiteral v =>
        simp [hp] at hEval
        rw [← hEval]
        exact extend_preserves_other_fields r d.targetField k v hNe

/-- **Theorem 4 (Omission Policy Semantic Distinctness — Codex Regression Witness):**
    On an already-urgent visit (`priority = 2`) with omitted input (`none`),
    `preserveExisting` preserves `2` (`URGENT`) whereas `fallbackLiteral 0` sets `0` (`NORMAL`).
    Therefore, any `DeltaStore` decoder that ignores `storedPolicy` and always reconstructs
    `preserveExisting` violates semantic round-trip soundness. -/
theorem omission_policies_semantically_distinct :
    let dPreserve : EnumUpdateDelta Nat Nat :=
      { targetField := 0, omissionPolicy := .preserveExisting, guard := fun _ _ => true }
    let dLiteral : EnumUpdateDelta Nat Nat :=
      { targetField := 0, omissionPolicy := .fallbackLiteral 0, guard := fun _ _ => true }
    let rUrgent : Row Nat Nat := fun k => if k == 0 then some 2 else some 99
    (evalEnumDelta dPreserve rUrgent none).bind (fun r' => r' 0) ≠
    (evalEnumDelta dLiteral rUrgent none).bind (fun r' => r' 0) := by
  intro dPreserve dLiteral rUrgent hEq
  simp [evalEnumDelta, dPreserve, dLiteral, rUrgent, extendRow] at hEq

end RDC.Realization.DeltaStoreRoundTrip
