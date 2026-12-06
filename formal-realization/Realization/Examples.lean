import Realization.Core

namespace RDC.Realization.Examples

def bytes (s : String) : Bytes := s.toUTF8.data.toList

def profile : Profile 4 := ⟨0, bytes "export const flag = '", bytes "';\n"⟩

def parent : Snapshot 4 := fun p =>
  if p.val = 0 then .regular (bytes "export const flag = '0';\n") false
  else if p.val = 1 then .regular (bytes "{\"name\":\"fixture\"}\n") false
  else if p.val = 2 then .regular (bytes "export const unchanged = 7;\n") false
  else .absent

def delta : Delta 4 := ⟨parent, false, true⟩

def correct : Snapshot 4 := fun p =>
  if p.val = 0 then .regular (bytes "export const flag = '1';\n") false else parent p

def replace (a : Snapshot 4) (slot : Fin 4) (e : Entry) : Snapshot 4 :=
  fun p => if p = slot then e else a p

example : validator profile parent correct delta = true := by decide
example : validator profile parent parent delta = false := by decide
example : validator profile parent (replace correct 1 (.regular (bytes "{}") false)) delta = false := by decide
example : validator profile parent (replace correct 0 (.regular (bytes "export const flag = '1';\n") true)) delta = false := by decide
example : validator profile parent (replace correct 0 (.regular (bytes "export const flag = '1';\n// extra\n") false)) delta = false := by decide
example : validator profile parent (replace correct 2 .absent) delta = false := by decide
example : validator profile parent (replace correct 3 (.regular [1, 2] false)) delta = false := by decide
example : validator profile parent (replace correct 2 (.symlink (bytes "other"))) delta = false := by decide
example : validator profile correct correct delta = false := by decide

#eval validator profile parent correct delta
#eval validator profile parent (replace correct 1 (.regular (bytes "{}") false)) delta

end RDC.Realization.Examples
