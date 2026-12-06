import Std

namespace RDC.Realization.FieldFlow

/-- Finite enum domain for Discussion.priority in Stage 1. -/
inductive Priority where
  | normal
  | urgent
  deriving DecidableEq, Repr

/-- Abstract input quotient: missing, valid enum value, or invalid present value. -/
inductive InputVal where
  | missing
  | valid (p : Priority)
  | invalid
  deriving DecidableEq, Repr

/-- Open record row rho, polymorphic over arbitrary key type K and value type V. -/
abbrev Row (K V : Type) := K → Option V

/-- Functional record extension extend(r : rho, f |-> v). -/
def extendRow [DecidableEq K] (r : Row K V) (f : K) (v : V) : Row K V :=
  fun k => if k = f then some v else r k

/-- Parametric Row-Preservation Law: every untouched key k != f is preserved identically. -/
theorem extend_preserves_other_fields [DecidableEq K] (r : Row K V) (f k : K) (v : V)
    (hne : k ≠ f) : extendRow r f v k = r k := by
  simp [extendRow, hne]

/-- Target field update policy in FF-IR. -/
inductive FieldPolicy where
  | defaultMissing (c : Priority)
  | preserveMissing
  deriving DecidableEq, Repr

/-- Candidate record transformation recognized into FF-IR:
    - extendWith: parametric extension preserving open row rho
    - rebuildWithoutRow: non-parametric reconstruction dropping unseen row keys (Case C) -/
inductive RecordTransform where
  | extendWith (policy : FieldPolicy)
  | rebuildWithoutRow (policy : FieldPolicy)
  deriving DecidableEq, Repr

/-- Big-step denotation outcome for a handler transition. -/
inductive Outcome (K V : Type) where
  | accept (outRow : Row K V)
  | reject

/-- Evaluate a field policy against prior stored priority and incoming input quotient. -/
def evalPolicy (pol : FieldPolicy) (oldP : Priority) : InputVal → Option Priority
  | .missing =>
      match pol with
      | .defaultMissing c => some c
      | .preserveMissing => some oldP
  | .valid v => some v
  | .invalid => none

/-- Evaluate a recognized FF-IR record transform against an open row rho. -/
def evalTransform [DecidableEq K] (embed : Priority → V) (f : K)
    (t : RecordTransform) (r : Row K V) (oldP : Priority) (inp : InputVal) : Outcome K V :=
  match t with
  | .extendWith pol =>
      match evalPolicy pol oldP inp with
      | none => .reject
      | some newP => .accept (extendRow r f (embed newP))
  | .rebuildWithoutRow pol =>
      match evalPolicy pol oldP inp with
      | none => .reject
      | some newP => .accept (fun k => if k = f then some (embed newP) else none)

/-- Specification of R-priority Update semantics + Parametric Row Preservation over open row rho. -/
def UpdateSpec [DecidableEq K] (embed : Priority → V) (f : K)
    (t : RecordTransform) : Prop :=
  ∀ (r : Row K V) (oldP : Priority) (inp : InputVal),
    match inp with
    | .missing =>
        ∃ outRow,
          evalTransform embed f t r oldP inp = .accept outRow ∧
          outRow f = some (embed oldP) ∧
          (∀ k, k ≠ f → outRow k = r k)
    | .valid v =>
        ∃ outRow,
          evalTransform embed f t r oldP inp = .accept outRow ∧
          outRow f = some (embed v) ∧
          (∀ k, k ≠ f → outRow k = r k)
    | .invalid =>
        evalTransform embed f t r oldP inp = .reject

/-- Executable FF-IR validator for the R-priority Update role. -/
def checkUpdateRealization (t : RecordTransform) : Bool :=
  match t with
  | .extendWith .preserveMissing => true
  | _ => false

/-- Main FF-IR validator soundness theorem: acceptance implies both the 12-case Update policy
    and universal Parametric Row Preservation over arbitrary open rows rho. -/
theorem ff_update_validator_sound [DecidableEq K] (embed : Priority → V) (f : K)
    (t : RecordTransform) (h : checkUpdateRealization t = true) :
    UpdateSpec embed f t := by
  cases t with
  | rebuildWithoutRow pol => simp [checkUpdateRealization] at h
  | extendWith pol =>
    cases pol with
    | defaultMissing c => simp [checkUpdateRealization] at h
    | preserveMissing =>
      intro r oldP inp
      cases inp with
      | missing =>
        refine ⟨extendRow r f (embed oldP), rfl, ?_, ?_⟩
        · simp [extendRow]
        · intro k hne
          exact extend_preserves_other_fields r f k (embed oldP) hne
      | valid v =>
        refine ⟨extendRow r f (embed v), rfl, ?_, ?_⟩
        · simp [extendRow]
        · intro k hne
          exact extend_preserves_other_fields r f k (embed v) hne
      | invalid =>
        rfl

/-- Case B (create-style defaulting in UpdateHandler) is rejected by the FF-IR validator. -/
theorem case_B_rejected :
    checkUpdateRealization (.extendWith (.defaultMissing .normal)) = false := by
  rfl

/-- Case C (non-parametric record reconstruction dropping open row rho) is rejected. -/
theorem case_C_rejected :
    checkUpdateRealization (.rebuildWithoutRow .preserveMissing) = false := by
  rfl

end RDC.Realization.FieldFlow
