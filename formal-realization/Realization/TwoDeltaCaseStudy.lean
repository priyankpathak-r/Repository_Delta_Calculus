import Realization.Core
import Realization.FieldFlow

namespace RDC.Realization.TwoDeltaCaseStudy

open RDC.Realization.FieldFlow

/-- 4-state Java String quotient for rawPriority:
    explicitly separates `nullVal` from `blankVal` ("   ") to prevent the
    null-vs-blank abstraction leak discovered by independent JVM differential testing. -/
inductive RawPriority where
  | nullVal
  | blankVal
  | valid (p : Priority)
  | invalidVal
  deriving DecidableEq, Repr

/-- 3-state Java String quotient for urgencyReason. -/
inductive RawReason where
  | nullVal
  | blankVal
  | nonBlank
  deriving DecidableEq, Repr

def RawReason.isBlankOrNull : RawReason → Bool
  | .nullVal => true
  | .blankVal => true
  | .nonBlank => false

/-- Java `VisitPriority.parse(raw)` semantics:
    rejects `invalidVal`; maps both `nullVal` and `blankVal` to `none` (Java `null`). -/
def evalParsePriority : RawPriority → Option (Option Priority)
  | .nullVal => some none
  | .blankVal => some none
  | .valid p => some (some p)
  | .invalidVal => none

/-- Structured Java AST fragment for resolving `nextPriority` from `(oldP, rawP)`.
    Each constructor corresponds directly to a Java expression/statement pattern
    recognized by the Phase 1/2 OpenJDK 17 AST extractor. -/
inductive PriorityResolveAST where
  /-- `p = parse(raw); next = (p != null ? p : existing.getPriority())` -/
  | ternaryPreserve
  /-- `p = parse(raw); next = Optional.ofNullable(p).orElse(existing.getPriority())` -/
  | optionalPreserve
  /-- `if (raw == null || raw.isBlank()) next = old; else next = parse(raw)` -/
  | nullOrBlankGuardPreserve
  /-- Buggy Case B / D1 regression: `p != null ? p : VisitPriority.NORMAL` -/
  | ternaryResetNormal
  /-- Buggy Java 17 unguarded `switch (p) { ... default -> old }` (throws NPE on null!) -/
  | unguardedSwitchNPE
  /-- Buggy split: `if (raw == null) return e; p = parse(raw); if (p == null) throw` (throws on blank!) -/
  | nullOnlyEarlyReturnSplit
  deriving DecidableEq, Repr

/-- Structured Java AST fragment for Delta_2's urgency-reason transition guard. -/
inductive EscalationGuardAST where
  /-- Correct Delta_1 ; Delta_2 composition: require non-blank reason iff `oldP != URGENT && nextP == URGENT`. -/
  | becameUrgentGuard
  /-- Careless composition #1: require reason whenever `nextP == URGENT` (breaks already-urgent updates!). -/
  | alwaysWhenUrgentOverDemand
  /-- Careless composition #2: no escalation check (allows NORMAL -> URGENT without reason!). -/
  | noEscalationGuard
  deriving DecidableEq, Repr

/-- Structured Java AST fragment for open-row write discipline. -/
inductive RowWriteAST where
  /-- Mutate and return `existing` (preserves arbitrary open row rho). -/
  | mutateExisting
  /-- Allocate `new VisitRecord()` (clobbers unseen row keys in rho). -/
  | allocateNew
  deriving DecidableEq, Repr

/-- Complete structured AST of a candidate `VisitPolicyService.updateVisit` implementation
    in the two-change Java fragment. -/
structure JavaUpdateAST where
  resolve : PriorityResolveAST
  guard : EscalationGuardAST
  rowWrite : RowWriteAST
  deriving DecidableEq, Repr

/-- Operational evaluation of `PriorityResolveAST` under Java 17 runtime semantics.
    Returns `none` on exception (`IllegalArgumentException` or `NullPointerException`),
    or `some nextP` on normal resolution. -/
def evalResolve (ast : PriorityResolveAST) (oldP : Priority) (rawP : RawPriority) : Option Priority :=
  match ast with
  | .ternaryPreserve | .optionalPreserve | .nullOrBlankGuardPreserve =>
      match evalParsePriority rawP with
      | none => none
      | some none => some oldP
      | some (some p) => some p
  | .ternaryResetNormal =>
      match evalParsePriority rawP with
      | none => none
      | some none => some .normal
      | some (some p) => some p
  | .unguardedSwitchNPE =>
      -- JLS §14.11.3 / §15.28.2: switching on null enum throws NullPointerException before default:
      match evalParsePriority rawP with
      | none => none
      | some none => none
      | some (some p) => some p
  | .nullOnlyEarlyReturnSplit =>
      -- `if (raw == null) return e; p = parse(raw); if (p == null) throw;`
      match rawP with
      | .nullVal => some oldP
      | .blankVal => none
      | .valid p => some p
      | .invalidVal => none

/-- Delta_2 transition predicate: record strictly *became* URGENT on this transition. -/
def becameUrgent (oldP nextP : Priority) : Bool :=
  (oldP != .urgent) && (nextP == .urgent)

/-- Operational evaluation of `EscalationGuardAST`.
    Returns `none` on `IllegalArgumentException`, or `some newReason` on accept. -/
def evalGuard (g : EscalationGuardAST) (oldP nextP : Priority)
    (oldR inR : RawReason) : Option RawReason :=
  match g with
  | .becameUrgentGuard =>
      if becameUrgent oldP nextP then
        if inR.isBlankOrNull then none else some inR
      else
        some oldR
  | .alwaysWhenUrgentOverDemand =>
      if nextP == .urgent then
        if inR.isBlankOrNull then none else some inR
      else
        some oldR
  | .noEscalationGuard =>
      if !inR.isBlankOrNull then some inR else some oldR

/-- Big-step operational semantics of `JavaUpdateAST` over an arbitrary open record row `r : Row K V`. -/
def evalJavaAST [DecidableEq K]
    (embedP : Priority → V) (embedR : RawReason → V)
    (fPrio fReason : K)
    (prog : JavaUpdateAST)
    (r : Row K V) (oldP : Priority) (oldR : RawReason)
    (rawP : RawPriority) (inR : RawReason) : Outcome K V :=
  match evalResolve prog.resolve oldP rawP with
  | none => .reject
  | some nextP =>
      match evalGuard prog.guard oldP nextP oldR inR with
      | none => .reject
      | some nextR =>
          match prog.rowWrite with
          | .mutateExisting =>
              let r1 := extendRow r fPrio (embedP nextP)
              let r2 := extendRow r1 fReason (embedR nextR)
              .accept r2
          | .allocateNew =>
              let empty : Row K V := fun _ => none
              let r1 := extendRow empty fPrio (embedP nextP)
              let r2 := extendRow r1 fReason (embedR nextR)
              .accept r2

/-- Canonical composed specification `Delta_1 ; Delta_2` (Transition Semantics + Open-Row Frame):
    1. Rejects iff `rawP = invalidVal` OR (`becameUrgent oldP nextP` ∧ `inR` is null/blank).
    2. Otherwise accepts, setting `fPrio = nextP` (preserving `oldP` on `nullVal`/`blankVal`),
       setting `fReason = if becameUrgent oldP nextP then inR else oldR`,
       and preserving EVERY untouched open-row key `k ≠ fPrio ∧ k ≠ fReason`. -/
def ComposedDelta12Spec [DecidableEq K]
    (embedP : Priority → V) (embedR : RawReason → V)
    (fPrio fReason : K)
    (prog : JavaUpdateAST) : Prop :=
  ∀ (r : Row K V) (oldP : Priority) (oldR : RawReason)
    (rawP : RawPriority) (inR : RawReason),
    match rawP with
    | .invalidVal =>
        evalJavaAST embedP embedR fPrio fReason prog r oldP oldR rawP inR = .reject
    | _ =>
        let nextP : Priority :=
          match rawP with
          | .valid p => p
          | _ => oldP
        if becameUrgent oldP nextP && inR.isBlankOrNull then
          evalJavaAST embedP embedR fPrio fReason prog r oldP oldR rawP inR = .reject
        else
          ∃ outRow,
            evalJavaAST embedP embedR fPrio fReason prog r oldP oldR rawP inR = .accept outRow ∧
            outRow fPrio = some (embedP nextP) ∧
            outRow fReason = some (embedR (if becameUrgent oldP nextP then inR else oldR)) ∧
            (∀ k, k ≠ fPrio → k ≠ fReason → outRow k = r k)

/-- Executable equivalence-class static validator for the two-change Java AST fragment. -/
def validateTwoDeltaAST (prog : JavaUpdateAST) : Bool :=
  let resolveOk :=
    match prog.resolve with
    | .ternaryPreserve | .optionalPreserve | .nullOrBlankGuardPreserve => true
    | .ternaryResetNormal | .unguardedSwitchNPE | .nullOnlyEarlyReturnSplit => false
  let guardOk := prog.guard == .becameUrgentGuard
  let rowOk := prog.rowWrite == .mutateExisting
  resolveOk && guardOk && rowOk

/-- Main Fragment Soundness Theorem:
    Any candidate AST accepted by `validateTwoDeltaAST` provably satisfies the
    composed `Delta_1 ; Delta_2` transition specification AND preserves all
    untouched fields in the polymorphic open record row `rho`. -/
theorem validateTwoDeltaAST_sound [DecidableEq K]
    (embedP : Priority → V) (embedR : RawReason → V)
    (fPrio fReason : K) (hneFields : fPrio ≠ fReason)
    (prog : JavaUpdateAST)
    (hOk : validateTwoDeltaAST prog = true) :
    ComposedDelta12Spec embedP embedR fPrio fReason prog := by
  cases prog with
  | mk res grd rw =>
    cases res <;> cases grd <;> cases rw <;> simp [validateTwoDeltaAST] at hOk
    all_goals
      intro r oldP oldR rawP inR
      cases rawP with
      | invalidVal =>
          simp [evalJavaAST, evalResolve, evalParsePriority]
      | nullVal =>
          cases oldP <;> cases inR <;>
            simp [evalJavaAST, evalResolve, evalParsePriority, evalGuard,
                  becameUrgent, RawReason.isBlankOrNull, extendRow, hneFields]
          all_goals (intro k h1 h2; simp [h1, h2])
      | blankVal =>
          cases oldP <;> cases inR <;>
            simp [evalJavaAST, evalResolve, evalParsePriority, evalGuard,
                  becameUrgent, RawReason.isBlankOrNull, extendRow, hneFields]
          all_goals (intro k h1 h2; simp [h1, h2])
      | valid p =>
          cases oldP <;> cases p <;> cases inR <;>
            simp [evalJavaAST, evalResolve, evalParsePriority, evalGuard,
                  becameUrgent, RawReason.isBlankOrNull, extendRow, hneFields]
          all_goals (try (intro k h1 h2; simp [h1, h2]))

/-- Decisive Case-Study Corollary (Already-Urgent + Omitted Priority):
    For any validated program, an already-URGENT record receiving an update with
    omitted priority (`nullVal` or `blankVal`) and NO reason (`nullVal` or `blankVal`)
    is ALWAYS accepted, preserves `URGENT`, preserves `oldR`, and preserves every untouched key `k`. -/
theorem already_urgent_omitted_never_demands_reason [DecidableEq K]
    (embedP : Priority → V) (embedR : RawReason → V)
    (fPrio fReason : K) (hneFields : fPrio ≠ fReason)
    (prog : JavaUpdateAST)
    (hOk : validateTwoDeltaAST prog = true)
    (r : Row K V) (oldR : RawReason) :
    ∃ outRow,
      evalJavaAST embedP embedR fPrio fReason prog r .urgent oldR .nullVal .nullVal = .accept outRow ∧
      outRow fPrio = some (embedP .urgent) ∧
      outRow fReason = some (embedR oldR) ∧
      (∀ k, k ≠ fPrio → k ≠ fReason → outRow k = r k) := by
  have hSpec := validateTwoDeltaAST_sound embedP embedR fPrio fReason hneFields prog hOk
  simpa [ComposedDelta12Spec, becameUrgent, RawReason.isBlankOrNull] using
    hSpec r .urgent oldR .nullVal .nullVal

/-- Concrete case-study ASTs corresponding to the WP2 Java candidates. -/
def astValidDirect : JavaUpdateAST :=
  { resolve := .ternaryPreserve, guard := .becameUrgentGuard, rowWrite := .mutateExisting }

def astValidHelperOptional : JavaUpdateAST :=
  { resolve := .optionalPreserve, guard := .becameUrgentGuard, rowWrite := .mutateExisting }

def astMutantOverDemandsAlreadyUrgent : JavaUpdateAST :=
  { resolve := .ternaryPreserve, guard := .alwaysWhenUrgentOverDemand, rowWrite := .mutateExisting }

def astMutantUnreasonedEscalation : JavaUpdateAST :=
  { resolve := .ternaryPreserve, guard := .noEscalationGuard, rowWrite := .mutateExisting }

def astMutantRegressesD1Reset : JavaUpdateAST :=
  { resolve := .ternaryResetNormal, guard := .becameUrgentGuard, rowWrite := .mutateExisting }

def astMutantSwitchNullNPE : JavaUpdateAST :=
  { resolve := .unguardedSwitchNPE, guard := .becameUrgentGuard, rowWrite := .mutateExisting }

def astMutantNullVsBlankSplit : JavaUpdateAST :=
  { resolve := .nullOnlyEarlyReturnSplit, guard := .becameUrgentGuard, rowWrite := .mutateExisting }

def astMutantRowClobber : JavaUpdateAST :=
  { resolve := .ternaryPreserve, guard := .becameUrgentGuard, rowWrite := .allocateNew }

theorem valid_idioms_accepted :
    validateTwoDeltaAST astValidDirect = true ∧
    validateTwoDeltaAST astValidHelperOptional = true := by
  decide

theorem all_six_mutants_rejected :
    validateTwoDeltaAST astMutantOverDemandsAlreadyUrgent = false ∧
    validateTwoDeltaAST astMutantUnreasonedEscalation = false ∧
    validateTwoDeltaAST astMutantRegressesD1Reset = false ∧
    validateTwoDeltaAST astMutantSwitchNullNPE = false ∧
    validateTwoDeltaAST astMutantNullVsBlankSplit = false ∧
    validateTwoDeltaAST astMutantRowClobber = false := by
  decide

/-- Unified Joint Two-Delta Realization Theorem (Repository Bytes + Two-Change Java AST):
    Composes `Core.lean`'s whole-boundary raw-byte edit accountability (`validator_sound`) with
    `validateTwoDeltaAST_sound` for the composed `Delta_1 ; Delta_2` Java fragment. -/
theorem joint_two_delta_sound [DecidableEq K] {n : Nat}
    (embedP : Priority → V) (embedR : RawReason → V)
    (fPrio fReason : K) (hneFields : fPrio ≠ fReason)
    (s : RDC.Realization.Profile n)
    (parent cand : RDC.Realization.Snapshot n)
    (d : RDC.Realization.Delta n)
    (prog : JavaUpdateAST)
    (hRaw : RDC.Realization.validator s parent cand d = true)
    (hAst : validateTwoDeltaAST prog = true) :
    (∀ p, parent p = d.parent p) ∧
    RDC.Realization.NoUnauthorizedRawEdit s parent cand d ∧
    ComposedDelta12Spec embedP embedR fPrio fReason prog := by
  have ⟨hParent, _, hNoUnauth⟩ := RDC.Realization.validator_sound s parent cand d hRaw
  exact ⟨hParent, hNoUnauth, validateTwoDeltaAST_sound embedP embedR fPrio fReason hneFields prog hAst⟩

end RDC.Realization.TwoDeltaCaseStudy
