import Realization.Core
import Realization.FieldFlow

namespace RDC.Realization.Joint

open RDC.Realization
open RDC.Realization.FieldFlow

/-- Concrete byte encodings for four canonical Java UpdateHandler spans:
    two distinct admissible surface idioms (ternary and if-guard) plus Case B and Case C. -/
def bytesTernary : Bytes :=
  "existing.setPriority(parsed != null ? parsed : existing.getPriority());".toUTF8.data.toList

def bytesIfGuard : Bytes :=
  "if (parsed != null) { existing.setPriority(parsed); }".toUTF8.data.toList

def bytesCaseB : Bytes :=
  "existing.setPriority(parsed != null ? parsed : VisitPriority.NORMAL);".toUTF8.data.toList

def bytesCaseC : Bytes :=
  "Visit rebuilt = new Visit(); rebuilt.setPriority(parsed != null ? parsed : existing.getPriority());".toUTF8.data.toList

/-- Profile pinning the target file and frozen complement bytes (preBytes, postBytes). -/
structure FieldFlowProfile (n : Nat) where
  target : Fin n
  preBytes : Bytes
  postBytes : Bytes

/-- Equivalence-class AST-to-FF-IR recognizer over raw span bytes. -/
def recognizeSpan (span : Bytes) : Option RecordTransform :=
  if span = bytesTernary then some (.extendWith .preserveMissing)
  else if span = bytesIfGuard then some (.extendWith .preserveMissing)
  else if span = bytesCaseB then some (.extendWith (.defaultMissing .normal))
  else if span = bytesCaseC then some (.rebuildWithoutRow .preserveMissing)
  else none

/-- Independent raw-byte slot decoder: verifies exact prefix/suffix complement bytes
    and extracts the canonical FF-IR RecordTransform from the interior span. -/
def decodeSlot (s : FieldFlowProfile n) (bytes : Bytes) : Option RecordTransform :=
  match stripPrefix s.preBytes bytes with
  | none => none
  | some rest =>
      -- Check whether rest = span ++ s.postBytes for one of the recognized spans
      if rest = bytesTernary ++ s.postBytes then recognizeSpan bytesTernary
      else if rest = bytesIfGuard ++ s.postBytes then recognizeSpan bytesIfGuard
      else if rest = bytesCaseB ++ s.postBytes then recognizeSpan bytesCaseB
      else if rest = bytesCaseC ++ s.postBytes then recognizeSpan bytesCaseC
      else none

/-- Declarative correspondence judgment A ~_s X for a recognized slot span. -/
def AdmissibleSlotBytes (s : FieldFlowProfile n) (bytes : Bytes) (t : RecordTransform) : Prop :=
  ∃ span, bytes = s.preBytes ++ span ++ s.postBytes ∧ recognizeSpan span = some t

theorem decodeSlot_sound (s : FieldFlowProfile n) (bytes : Bytes) (t : RecordTransform)
    (h : decodeSlot s bytes = some t) : AdmissibleSlotBytes s bytes t := by
  unfold decodeSlot at h
  split at h
  · simp at h
  · next rest hp =>
    have hs := stripPrefix_sound s.preBytes bytes rest hp
    split at h
    · next heq => exact ⟨bytesTernary, by simpa [heq, List.append_assoc] using hs, h⟩
    · split at h
      · next heq => exact ⟨bytesIfGuard, by simpa [heq, List.append_assoc] using hs, h⟩
      · split at h
        · next heq => exact ⟨bytesCaseB, by simpa [heq, List.append_assoc] using hs, h⟩
        · split at h
          · next heq => exact ⟨bytesCaseC, by simpa [heq, List.append_assoc] using hs, h⟩
          · simp at h

/-- Joint executable validator composing raw snapshot binding, non-target framing,
    mode preservation, complement-byte preservation, and FF-IR UpdateSpec checking. -/
def jointValidator (s : FieldFlowProfile n) (a b expectedParent : Snapshot n) : Bool :=
  decide (∀ p, a p = expectedParent p) &&
  decide (∀ p, p ≠ s.target → b p = a p) &&
  match a s.target, b s.target with
  | .regular _ om, .regular candBytes cm =>
      decide (om = cm) &&
      match decodeSlot s candBytes with
      | some t => checkUpdateRealization t
      | none => false
  | _, _ => false

/-- Joint accountability relation: every raw diff entry is at the target path with preserved mode
    and admissible complement-preserving bytes. -/
def NoUnauthorizedJointEdit (s : FieldFlowProfile n) (a b : Snapshot n) (t : RecordTransform) : Prop :=
  ∀ p oldEntry newEntry, diffRaw a b p = some (oldEntry, newEntry) →
    p = s.target ∧ ∃ oldBytes newBytes mode,
      oldEntry = .regular oldBytes mode ∧
      newEntry = .regular newBytes mode ∧
      AdmissibleSlotBytes s newBytes t

/-- Unified Joint Soundness Theorem: acceptance by jointValidator implies
    (1) exact parent binding,
    (2) concrete byte correspondence A' ~_s t and universal UpdateSpec (12-case + open row rho), and
    (3) NoUnauthorizedJointEdit across the entire finite repository boundary. -/
theorem joint_validator_sound [DecidableEq K] (embed : Priority → V) (f : K)
    (s : FieldFlowProfile n) (a b expectedParent : Snapshot n)
    (h : jointValidator s a b expectedParent = true) :
    (∀ p, a p = expectedParent p) ∧
    (∃ t candBytes mode,
      b s.target = .regular candBytes mode ∧
      AdmissibleSlotBytes s candBytes t ∧
      UpdateSpec embed f t ∧
      NoUnauthorizedJointEdit s a b t) := by
  unfold jointValidator at h
  simp only [Bool.and_eq_true, decide_eq_true_eq] at h
  obtain ⟨⟨hparent, hframe⟩, htarget⟩ := h
  cases ha : a s.target with
  | absent => simp [ha] at htarget
  | symlink _ => simp [ha] at htarget
  | regular oldBytes om =>
    cases hb : b s.target with
    | absent => simp [ha, hb] at htarget
    | symlink _ => simp [ha, hb] at htarget
    | regular candBytes cm =>
      simp only [ha, hb, Bool.and_eq_true, decide_eq_true_eq] at htarget
      obtain ⟨hmode, hdec⟩ := htarget
      cases hd : decodeSlot s candBytes with
      | none => simp [hd] at hdec
      | some t =>
        simp only [hd] at hdec
        have hadm := decodeSlot_sound s candBytes t hd
        have hspec := ff_update_validator_sound embed f t hdec
        refine ⟨hparent, t, candBytes, cm, rfl, hadm, hspec, ?_⟩
        intro p oldEntry newEntry he
        by_cases hpt : p = s.target
        · subst p
          simp only [diffRaw, ha, hb] at he
          split at he
          · simp at he
          · simp only [Option.some.injEq, Prod.mk.injEq] at he
            obtain ⟨heold, henew⟩ := he
            exact ⟨rfl, oldBytes, candBytes, om, heold.symm, by simpa [hmode] using henew.symm, hadm⟩
        · have heq : a p = b p := (hframe p hpt).symm
          simp [diffRaw, heq] at he

end RDC.Realization.Joint
