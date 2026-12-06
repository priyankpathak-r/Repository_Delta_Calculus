import Std

namespace RDC.Realization

abbrev Bytes := List UInt8

inductive Entry where
  | absent
  | regular (bytes : Bytes) (executable : Bool)
  | symlink (target : Bytes)
  deriving DecidableEq, Repr

abbrev Snapshot (n : Nat) := Fin n → Entry
abbrev RawDiff (n : Nat) := Fin n → Option (Entry × Entry)

def diffRaw (a b : Snapshot n) : RawDiff n :=
  fun p => if a p = b p then none else some (a p, b p)

def applyDiff (a : Snapshot n) (d : RawDiff n) : Snapshot n :=
  fun p => match d p with
    | none => a p
    | some (_, after) => after

theorem diff_exact (a b : Snapshot n) (p : Fin n) :
    diffRaw a b p = none ↔ a p = b p := by
  simp [diffRaw]

theorem diff_reconstructs (a b : Snapshot n) : applyDiff a (diffRaw a b) = b := by
  funext p
  by_cases h : a p = b p <;> simp [applyDiff, diffRaw, h]

structure Profile (n : Nat) where
  target : Fin n
  preBytes : Bytes
  postBytes : Bytes

structure Delta (n : Nat) where
  parent : Snapshot n
  before : Bool
  after : Bool

def digit (b : Bool) : UInt8 := if b then 49 else 48

def stripPrefix : Bytes → Bytes → Option Bytes
  | [], ys => some ys
  | _ :: _, [] => none
  | x :: xs, y :: ys => if x = y then stripPrefix xs ys else none

theorem stripPrefix_sound (preBytes bytes rest : Bytes)
    (h : stripPrefix preBytes bytes = some rest) : bytes = preBytes ++ rest := by
  induction preBytes generalizing bytes with
  | nil => simpa [stripPrefix] using h
  | cons x xs ih =>
    cases bytes with
    | nil => simp [stripPrefix] at h
    | cons y ys =>
      by_cases heq : x = y
      · subst y
        simp [stripPrefix] at h
        simp [ih ys h]
      · simp [stripPrefix, heq] at h

/-- Checker parses candidate bytes; it does not call an encoder/materializer. -/
def decode (s : Profile n) (bytes : Bytes) : Option Bool :=
  match stripPrefix s.preBytes bytes with
  | some (v :: rest) =>
    if rest = s.postBytes then
      if v = 48 then some false else if v = 49 then some true else none
    else none
  | _ => none

theorem decode_sound (s : Profile n) (bytes : Bytes) (b : Bool)
    (h : decode s bytes = some b) : bytes = s.preBytes ++ [digit b] ++ s.postBytes := by
  unfold decode at h
  split at h
  next v rest hp =>
    split at h
    next ht =>
      split at h
      next hv =>
        simp only [Option.some.injEq] at h
        subst b
        have hs := stripPrefix_sound s.preBytes bytes (v :: rest) hp
        simpa [digit, hv, ht, List.append_assoc] using hs
      next hv =>
        split at h
        next hv' =>
          simp only [Option.some.injEq] at h
          subst b
          have hs := stripPrefix_sound s.preBytes bytes (v :: rest) hp
          simpa [digit, hv', ht, List.append_assoc] using hs
        next hn => simp at h
    next hn => simp at h
  next hn => simp at h

def parentMatches (a : Snapshot n) (d : Delta n) : Bool :=
  decide (∀ p, a p = d.parent p)

def frameCheck (s : Profile n) (a b : Snapshot n) : Bool :=
  decide (∀ p, p ≠ s.target → b p = a p)

def validator (s : Profile n) (a b : Snapshot n) (d : Delta n) : Bool :=
  parentMatches a d && frameCheck s a b &&
  match a s.target, b s.target with
  | .regular old om, .regular candidate cm =>
    decide (om = cm) && decide (decode s old = some d.before) &&
      decide (decode s candidate = some d.after)
  | _, _ => false

/-- Specification is stated over raw bytes and preserved mode, independently of decode/validator. -/
def SemanticTransition (s : Profile n) (a b : Snapshot n) (d : Delta n) : Prop :=
  ∃ mode,
    a s.target = .regular (s.preBytes ++ [digit d.before] ++ s.postBytes) mode ∧
    b s.target = .regular (s.preBytes ++ [digit d.after] ++ s.postBytes) mode

def AuthorizedEdit (s : Profile n) (d : Delta n) (p : Fin n)
    (old candidate : Entry) : Prop :=
  p = s.target ∧ ∃ mode,
    old = .regular (s.preBytes ++ [digit d.before] ++ s.postBytes) mode ∧
    candidate = .regular (s.preBytes ++ [digit d.after] ++ s.postBytes) mode

def NoUnauthorizedRawEdit (s : Profile n) (a b : Snapshot n) (d : Delta n) : Prop :=
  ∀ p old candidate, diffRaw a b p = some (old, candidate) →
    AuthorizedEdit s d p old candidate

theorem validator_sound (s : Profile n) (a b : Snapshot n) (d : Delta n)
    (h : validator s a b d = true) :
    (∀ p, a p = d.parent p) ∧ SemanticTransition s a b d ∧
      NoUnauthorizedRawEdit s a b d := by
  unfold validator at h
  simp only [Bool.and_eq_true] at h
  obtain ⟨⟨hparent, hframe⟩, htarget⟩ := h
  have hp : ∀ p, a p = d.parent p := by simpa [parentMatches] using hparent
  have hf : ∀ p, p ≠ s.target → b p = a p := by simpa [frameCheck] using hframe
  cases ha : a s.target with
  | absent => simp [ha] at htarget
  | symlink bytes => simp [ha] at htarget
  | regular old om =>
    cases hb : b s.target with
    | absent => simp [ha, hb] at htarget
    | symlink bytes => simp [ha, hb] at htarget
    | regular candidate cm =>
      simp only [ha, hb, Bool.and_eq_true, decide_eq_true_eq] at htarget
      obtain ⟨⟨hm, hold⟩, hnew⟩ := htarget
      have oldShape := decode_sound s old d.before hold
      have newShape := decode_sound s candidate d.after hnew
      refine ⟨hp, ?_, ?_⟩
      · exact ⟨om, by simpa [oldShape] using ha, by simpa [newShape, hm] using hb⟩
      · intro p oldEntry newEntry he
        by_cases hpt : p = s.target
        · subst p
          simp only [diffRaw, ha, hb] at he
          split at he
          next hn => simp at he
          next hn =>
            simp only [Option.some.injEq, Prod.mk.injEq] at he
            obtain ⟨heold, henew⟩ := he
            refine ⟨rfl, om, ?_, ?_⟩
            · simpa [oldShape] using heold.symm
            · simpa [newShape, hm] using henew.symm
        · have heq : a p = b p := (hf p hpt).symm
          simp [diffRaw, heq] at he

theorem reject_extra_path (s : Profile n) (a b : Snapshot n) (d : Delta n)
    (p : Fin n) (hpt : p ≠ s.target) (hchanged : b p ≠ a p) :
    validator s a b d = false := by
  have hf : ¬ (∀ q, q ≠ s.target → b q = a q) := by
    intro hall
    exact hchanged (hall p hpt)
  simp [validator, frameCheck, hf]

end RDC.Realization
