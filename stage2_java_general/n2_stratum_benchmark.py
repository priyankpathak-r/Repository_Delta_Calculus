"""Batch B1: Level N2 Expressiveness Benchmark (24 Candidates across 3 N2 Stratum Families).

Tests frozen RDC v3.0 (OpenJDK 17 AST + ff_ir_v2 + Z3 5.5.0 SMT) against an independent
compiled OpenJDK 17 JVM oracle across 3 Level N2 production patterns:
  1. N2.1 — Directed Finite State Machines (`ArticleLifecycleService.transitionState`:
     DRAFT -> PUBLISHED -> ARCHIVED, forbidding backward jumps) [4 valid + 4 mutants]
  2. N2.2 — Collection Frame Preservation (`ArticleTagService.addTag`:
     Z3 Array(Int, Bool) proving `∀ y != x: y in new.tags <=> y in old.tags`,
     catching `.clear()` and `new HashSet<>()` list-wiping bugs!) [4 valid + 4 mutants]
  3. N2.3 — Spring @Service Repository Effect Summaries (`VisitAppService.updatePriorityById`:
     `repo.findById(id).orElseThrow(...)` + policy + `repo.save(entity)`, catching
     forgotten `save()` AND dirty `save()`-before-validation bugs!) [4 valid + 4 mutants]

Outputs reproducible JSON to:
  rdc_v14_artifacts/observed_batch_b_n2_stratum.json
"""
from __future__ import annotations
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from ff_ir_v2 import (
    SymbolicJavaEvaluator,
    parse_java_files,
    s_and,
    s_bin,
    s_const,
    s_field,
    s_if,
    s_is_null,
    s_not,
    s_or,
    s_set_add,
    s_sym,
)
from z3_verifier import Z3FFIRVerifier

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_batch_b_n2_stratum.json'


def fsm_transition_spec(enum_name: str, vals: list[str], allowed_edges: list[tuple[str, str]], field: str) -> dict:
    """Build a Z3 spec for a directed finite state machine over `enum_name`."""
    old_s = s_sym(f'existing.{field}', enum_name)
    in_s = s_sym(f'input_{field}', enum_name)
    omitted = s_or(s_is_null(in_s), s_bin('EQ', in_s, s_const('enum', f'{enum_name}.BLANK')))
    next_s = s_if(omitted, old_s, in_s)

    allowed_cond = s_const('bool', False)
    for src, dst in allowed_edges:
        edge = s_and(
            s_bin('EQ', old_s, s_const('enum', f'{enum_name}.{src}')),
            s_bin('EQ', next_s, s_const('enum', f'{enum_name}.{dst}')),
        )
        allowed_cond = s_or(allowed_cond, edge)

    pre_old = s_const('bool', False)
    for v in vals:
        pre_old = s_or(pre_old, s_bin('EQ', old_s, s_const('enum', f'{enum_name}.{v}')))

    return {
        'target_field': field,
        'field_type': enum_name,
        'require_open_row_preservation': True,
        'input_vars': {f'existing.{field}': enum_name, f'input_{field}': enum_name},
        'preconditions': [pre_old],
        'expected_reject_cond': s_or(
            s_bin('EQ', in_s, s_const('enum', f'{enum_name}.INVALID')),
            s_and(s_not(omitted), s_not(allowed_cond)),
        ),
        'expected_field_expr': next_s,
    }


def collection_add_spec(field: str, item_var: str = 'tagId') -> dict:
    """Build a Z3 Set-Array spec proving element-level frame preservation on .add(tagId)."""
    existing_set = s_field(s_sym('existing', 'Entity'), field)
    item = s_sym(item_var, 'int')
    return {
        'target_field': field,
        'field_type': 'Set',
        'require_open_row_preservation': True,
        'input_vars': {f'existing.{field}': 'Set', item_var: 'int'},
        'preconditions': [],
        'expected_reject_cond': s_bin('LE', item, s_const('int', 0)),
        'expected_field_expr': s_set_add(existing_set, item),
    }


def repo_service_spec() -> dict:
    """Build a Z3 spec for a Spring @Service method using repo.findById().orElseThrow() + repo.save()."""
    old_p = s_sym('existing.priority', 'VisitPriority')
    in_p = s_sym('input_priority', 'VisitPriority')
    exists = s_sym('entity_exists', 'bool')
    omitted = s_or(s_is_null(in_p), s_bin('EQ', in_p, s_const('enum', 'VisitPriority.BLANK')))
    return {
        'target_field': 'priority',
        'field_type': 'VisitPriority',
        'require_open_row_preservation': True,
        'require_repo_load': True,
        'require_repo_save': True,
        'input_vars': {
            'existing.priority': 'VisitPriority',
            'input_priority': 'VisitPriority',
            'entity_exists': 'bool',
        },
        'preconditions': [
            s_or(
                s_bin('EQ', old_p, s_const('enum', 'VisitPriority.NORMAL')),
                s_bin('EQ', old_p, s_const('enum', 'VisitPriority.URGENT')),
            ),
        ],
        'expected_reject_cond': s_or(
            s_not(exists),
            s_bin('EQ', in_p, s_const('enum', 'VisitPriority.INVALID')),
        ),
        'expected_field_expr': s_if(omitted, old_p, in_p),
    }


N2_STUBS = {
    'ArticleState.java': (
        'public enum ArticleState { DRAFT, PUBLISHED, ARCHIVED;\n'
        '  public static ArticleState parse(String raw) {\n'
        '    if (raw == null || raw.isBlank()) return null;\n'
        '    return ArticleState.valueOf(raw.trim().toUpperCase());\n'
        '  }\n}\n'
    ),
    'Article.java': (
        'import java.util.*;\n'
        'public class Article {\n'
        '  private ArticleState state = ArticleState.DRAFT;\n'
        '  private Set<Integer> tags = new HashSet<>();\n'
        '  private String rho = "OK";\n'
        '  public ArticleState getState() { return state; }\n'
        '  public void setState(ArticleState s) { this.state = s; }\n'
        '  public Set<Integer> getTags() { return tags; }\n'
        '  public void setTags(Set<Integer> t) { this.tags = t; }\n'
        '  public String getRho() { return rho; }\n'
        '  public void setRho(String r) { this.rho = r; }\n'
        '}\n'
    ),
    'VisitPriority.java': (
        'public enum VisitPriority { NORMAL, URGENT;\n'
        '  public static VisitPriority parse(String raw) {\n'
        '    if (raw == null || raw.isBlank()) return null;\n'
        '    return VisitPriority.valueOf(raw.trim().toUpperCase());\n'
        '  }\n}\n'
    ),
    'Visit.java': (
        'public class Visit {\n'
        '  private VisitPriority priority = VisitPriority.NORMAL;\n'
        '  private String rho = "OK";\n'
        '  public VisitPriority getPriority() { return priority; }\n'
        '  public void setPriority(VisitPriority p) { this.priority = p; }\n'
        '  public String getRho() { return rho; }\n'
        '  public void setRho(String r) { this.rho = r; }\n'
        '}\n'
    ),
    'VisitRepo.java': (
        'import java.util.*;\n'
        'public class VisitRepo {\n'
        '  public Visit stored;\n'
        '  public int loadCount = 0;\n'
        '  public int saveCount = 0;\n'
        '  public Visit lastSaved = null;\n'
        '  public VisitRepo(Visit init) { this.stored = init; }\n'
        '  public Optional<Visit> findById(int id) { loadCount++; return Optional.ofNullable(stored); }\n'
        '  public Visit save(Visit v) { saveCount++; lastSaved = v; return v; }\n'
        '}\n'
    ),
}

N2_ORACLE_JAVA = """
import java.lang.reflect.*;
import java.util.*;

public class N2JvmOracle {
  static boolean isAllowedEdge(ArticleState oldS, ArticleState nextS) {
    if (oldS == nextS) return true;
    if (oldS == ArticleState.DRAFT && (nextS == ArticleState.PUBLISHED || nextS == ArticleState.ARCHIVED)) return true;
    if (oldS == ArticleState.PUBLISHED && nextS == ArticleState.ARCHIVED) return true;
    return false;
  }

  static boolean checkFSM(Object svc) {
    try {
      Method m = svc.getClass().getMethod("transitionState", Article.class, String.class);
      for (ArticleState init : ArticleState.values()) {
        for (String raw : new String[]{null, "   ", "DRAFT", "PUBLISHED", "ARCHIVED"}) {
          Article a = new Article(); a.setState(init); a.setRho("RHO_" + init);
          ArticleState nextS = (raw == null || raw.isBlank()) ? init : ArticleState.valueOf(raw);
          boolean okEdge = isAllowedEdge(init, nextS);
          if (!okEdge) {
            try { m.invoke(svc, a, raw); return false; }
            catch (InvocationTargetException ex) {
              if (!(ex.getCause() instanceof IllegalStateException || ex.getCause() instanceof IllegalArgumentException)) return false;
            }
          } else {
            Article r = (Article) m.invoke(svc, a, raw);
            if (r.getState() != nextS || !("RHO_" + init).equals(r.getRho())) return false;
          }
        }
      }
      try { m.invoke(svc, new Article(), "BOGUS"); return false; }
      catch (InvocationTargetException ex) { if (!(ex.getCause() instanceof IllegalArgumentException)) return false; }
      return true;
    } catch (Throwable t) { return false; }
  }

  static boolean checkCollection(Object svc) {
    try {
      Method m = svc.getClass().getMethod("addTag", Article.class, int.class);
      for (int bad : new int[]{-10, 0}) {
        Article a = new Article(); a.getTags().add(42);
        try { m.invoke(svc, a, bad); return false; }
        catch (InvocationTargetException ex) { if (!(ex.getCause() instanceof IllegalArgumentException)) return false; }
      }
      for (int tag : new int[]{1, 7, 99}) {
        Article a = new Article();
        a.getTags().add(101); a.getTags().add(202); // untouched frame elements!
        a.setRho("RHO_COL_" + tag);
        Article r = (Article) m.invoke(svc, a, tag);
        if (!r.getTags().contains(tag)) return false;
        if (!r.getTags().contains(101) || !r.getTags().contains(202)) return false; // element-level frame check!
        if (r.getTags().size() != 3) return false;
        if (!("RHO_COL_" + tag).equals(r.getRho())) return false;
      }
      return true;
    } catch (Throwable t) { return false; }
  }

  static boolean checkRepoService(Object svc) {
    try {
      Method m = svc.getClass().getMethod("updatePriorityById", VisitRepo.class, int.class, String.class);
      // Case 1: Missing entity -> must load, throw, and NOT save!
      VisitRepo missingRepo = new VisitRepo(null);
      try { m.invoke(svc, missingRepo, 1, "URGENT"); return false; }
      catch (InvocationTargetException ex) {
        if (missingRepo.loadCount != 1 || missingRepo.saveCount != 0) return false;
      }
      // Case 2: Invalid priority -> must throw and NOT save dirty state!
      Visit initInv = new Visit(); initInv.setPriority(VisitPriority.URGENT);
      VisitRepo invRepo = new VisitRepo(initInv);
      try { m.invoke(svc, invRepo, 1, "BOGUS"); return false; }
      catch (InvocationTargetException ex) {
        if (!(ex.getCause() instanceof IllegalArgumentException)) return false;
        if (invRepo.saveCount != 0) return false;
      }
      // Case 3: Valid existing entity + null/blank/NORMAL/URGENT -> must load, save once, preserve rho!
      for (VisitPriority init : VisitPriority.values()) {
        for (String raw : new String[]{null, "   ", "NORMAL", "URGENT"}) {
          Visit v = new Visit(); v.setPriority(init); v.setRho("RHO_REPO_" + init);
          VisitRepo repo = new VisitRepo(v);
          Visit r = (Visit) m.invoke(svc, repo, 1, raw);
          VisitPriority exp = (raw == null || raw.isBlank()) ? init : VisitPriority.valueOf(raw);
          if (repo.loadCount != 1 || repo.saveCount != 1) return false;
          if (r.getPriority() != exp || !("RHO_REPO_" + init).equals(r.getRho())) return false;
          if (repo.lastSaved == null || !("RHO_REPO_" + init).equals(repo.lastSaved.getRho())) return false;
        }
      }
      return true;
    } catch (Throwable t) { return false; }
  }

  public static void main(String[] args) throws Exception {
    for (String arg : args) {
      String[] parts = arg.split(":");
      String fam = parts[0], cn = parts[1];
      Object svc = Class.forName(cn).getDeclaredConstructor().newInstance();
      boolean ok = switch (fam) {
        case "FSM" -> checkFSM(svc);
        case "COL" -> checkCollection(svc);
        case "REPO" -> checkRepoService(svc);
        default -> false;
      };
      System.out.println(cn + "=" + ok);
    }
  }
}
"""


def build_n2_candidates() -> list[dict]:
    cands = []

    # === N2.1: Directed Finite State Machine (8 candidates: 4 valid + 4 mutants) ===
    fsm_cases = [
        ('N2_FSM_v1_direct_guards', True,
         'public class N2_FSM_v1_direct_guards { public Article transitionState(Article a, String raw) { ArticleState next = ArticleState.parse(raw); if (next == null) { return a; } ArticleState cur = a.getState(); if (cur == ArticleState.ARCHIVED && next != ArticleState.ARCHIVED) { throw new IllegalStateException(); } if (cur == ArticleState.PUBLISHED && next == ArticleState.DRAFT) { throw new IllegalStateException(); } a.setState(next); return a; } }'),
        ('N2_FSM_v2_helper_table', True,
         'public class N2_FSM_v2_helper_table { private boolean allowed(ArticleState from, ArticleState to) { if (from == to) { return true; } if (from == ArticleState.DRAFT) { return true; } if (from == ArticleState.PUBLISHED && to == ArticleState.ARCHIVED) { return true; } return false; } public Article transitionState(Article a, String raw) { ArticleState p = ArticleState.parse(raw); if (p != null) { if (!allowed(a.getState(), p)) { throw new IllegalStateException(); } a.setState(p); } return a; } }'),
        ('N2_FSM_v3_optional_equals', True,
         'import java.util.*; public class N2_FSM_v3_optional_equals { public Article transitionState(Article a, String raw) { ArticleState parsed = ArticleState.parse(raw); ArticleState cur = a.getState(); ArticleState target = Optional.ofNullable(parsed).orElse(cur); if (ArticleState.ARCHIVED.equals(cur) && !ArticleState.ARCHIVED.equals(target)) { throw new IllegalStateException(); } if (ArticleState.PUBLISHED.equals(cur) && ArticleState.DRAFT.equals(target)) { throw new IllegalStateException(); } a.setState(target); return a; } }'),
        ('N2_FSM_v4_positive_allowlist', True,
         'public class N2_FSM_v4_positive_allowlist { public Article transitionState(Article a, String raw) { ArticleState n = ArticleState.parse(raw); if (n == null) { return a; } ArticleState o = a.getState(); boolean ok = (o == n) || (o == ArticleState.DRAFT && (n == ArticleState.PUBLISHED || n == ArticleState.ARCHIVED)) || (o == ArticleState.PUBLISHED && n == ArticleState.ARCHIVED); if (!ok) { throw new IllegalStateException(); } a.setState(n); return a; } }'),
        ('N2_FSM_m1_allows_archived_to_draft', False,
         'public class N2_FSM_m1_allows_archived_to_draft { public Article transitionState(Article a, String raw) { ArticleState next = ArticleState.parse(raw); if (next == null) { return a; } if (a.getState() == ArticleState.PUBLISHED && next == ArticleState.DRAFT) { throw new IllegalStateException(); } a.setState(next); return a; } }'),
        ('N2_FSM_m2_allows_published_to_draft', False,
         'public class N2_FSM_m2_allows_published_to_draft { public Article transitionState(Article a, String raw) { ArticleState next = ArticleState.parse(raw); if (next == null) { return a; } if (a.getState() == ArticleState.ARCHIVED && next != ArticleState.ARCHIVED) { throw new IllegalStateException(); } a.setState(next); return a; } }'),
        ('N2_FSM_m3_blocks_valid_draft_to_archived', False,
         'public class N2_FSM_m3_blocks_valid_draft_to_archived { public Article transitionState(Article a, String raw) { ArticleState next = ArticleState.parse(raw); if (next == null) { return a; } ArticleState cur = a.getState(); if (cur == ArticleState.DRAFT && next == ArticleState.ARCHIVED) { throw new IllegalStateException(); } if (cur == ArticleState.ARCHIVED && next != ArticleState.ARCHIVED) { throw new IllegalStateException(); } if (cur == ArticleState.PUBLISHED && next == ArticleState.DRAFT) { throw new IllegalStateException(); } a.setState(next); return a; } }'),
        ('N2_FSM_m4_row_clobber', False,
         'public class N2_FSM_m4_row_clobber { public Article transitionState(Article a, String raw) { ArticleState next = ArticleState.parse(raw); ArticleState cur = a.getState(); ArticleState target = next != null ? next : cur; if (cur == ArticleState.ARCHIVED && target != ArticleState.ARCHIVED) { throw new IllegalStateException(); } if (cur == ArticleState.PUBLISHED && target == ArticleState.DRAFT) { throw new IllegalStateException(); } Article na = new Article(); na.setState(target); return na; } }'),
    ]
    for cn, exp, code in fsm_cases:
        cands.append({'family': 'FSM', 'class': cn, 'expected': exp, 'code': code})

    # === N2.2: Collection Frame Preservation (8 candidates: 4 valid + 4 mutants) ===
    col_cases = [
        ('N2_COL_v1_chained_add', True,
         'import java.util.*; public class N2_COL_v1_chained_add { public Article addTag(Article a, int tagId) { if (tagId <= 0) { throw new IllegalArgumentException(); } a.getTags().add(tagId); return a; } }'),
        ('N2_COL_v2_aliased_local_add', True,
         'import java.util.*; public class N2_COL_v2_aliased_local_add { public Article addTag(Article a, int id) { if (id <= 0) { throw new IllegalArgumentException(); } Set<Integer> tags = a.getTags(); tags.add(id); return a; } }'),
        ('N2_COL_v3_copy_constructor_add', True,
         'import java.util.*; public class N2_COL_v3_copy_constructor_add { public Article addTag(Article a, int t) { if (t <= 0) { throw new IllegalArgumentException(); } Set<Integer> copy = new HashSet<>(a.getTags()); copy.add(t); a.setTags(copy); return a; } }'),
        ('N2_COL_v4_helper_guard_add', True,
         'import java.util.*; public class N2_COL_v4_helper_guard_add { private int validId(int x) { if (x <= 0) { throw new IllegalArgumentException(); } return x; } public Article addTag(Article a, int t) { a.getTags().add(validId(t)); return a; } }'),
        ('N2_COL_m1_clear_before_add', False,
         'import java.util.*; public class N2_COL_m1_clear_before_add { public Article addTag(Article a, int tagId) { if (tagId <= 0) { throw new IllegalArgumentException(); } a.getTags().clear(); a.getTags().add(tagId); return a; } }'),
        ('N2_COL_m2_fresh_hashset_wipes_frame', False,
         'import java.util.*; public class N2_COL_m2_fresh_hashset_wipes_frame { public Article addTag(Article a, int tagId) { if (tagId <= 0) { throw new IllegalArgumentException(); } Set<Integer> fresh = new HashSet<>(); fresh.add(tagId); a.setTags(fresh); return a; } }'),
        ('N2_COL_m3_wrong_op_remove', False,
         'import java.util.*; public class N2_COL_m3_wrong_op_remove { public Article addTag(Article a, int tagId) { if (tagId <= 0) { throw new IllegalArgumentException(); } a.getTags().remove(tagId); return a; } }'),
        ('N2_COL_m4_missing_positive_bound', False,
         'import java.util.*; public class N2_COL_m4_missing_positive_bound { public Article addTag(Article a, int tagId) { a.getTags().add(tagId); return a; } }'),
    ]
    for cn, exp, code in col_cases:
        cands.append({'family': 'COL', 'class': cn, 'expected': exp, 'code': code})

    # === N2.3: Spring @Service Repository Effect Summaries (8 candidates: 4 valid + 4 mutants) ===
    repo_cases = [
        ('N2_REPO_v1_load_validate_save', True,
         'import java.util.*; public class N2_REPO_v1_load_validate_save { public Visit updatePriorityById(VisitRepo repo, int id, String raw) { Visit v = repo.findById(id).orElseThrow(IllegalArgumentException::new); VisitPriority p = VisitPriority.parse(raw); if (p != null) { v.setPriority(p); } return repo.save(v); } }'),
        ('N2_REPO_v2_optional_save_return', True,
         'import java.util.*; public class N2_REPO_v2_optional_save_return { public Visit updatePriorityById(VisitRepo repo, int id, String raw) { Visit existing = repo.findById(id).orElseThrow(); VisitPriority p = VisitPriority.parse(raw); existing.setPriority(Optional.ofNullable(p).orElse(existing.getPriority())); repo.save(existing); return existing; } }'),
        ('N2_REPO_v3_helper_policy_save', True,
         'import java.util.*; public class N2_REPO_v3_helper_policy_save { private Visit applyPolicy(Visit v, String raw) { VisitPriority p = VisitPriority.parse(raw); v.setPriority(p != null ? p : v.getPriority()); return v; } public Visit updatePriorityById(VisitRepo repo, int id, String raw) { Visit v = repo.findById(id).orElseThrow(); return repo.save(applyPolicy(v, raw)); } }'),
        ('N2_REPO_v4_early_save_on_omitted', True,
         'import java.util.*; public class N2_REPO_v4_early_save_on_omitted { public Visit updatePriorityById(VisitRepo repo, int id, String raw) { Visit v = repo.findById(id).orElseThrow(); if (raw == null || raw.isBlank()) { return repo.save(v); } v.setPriority(VisitPriority.valueOf(raw.trim().toUpperCase())); return repo.save(v); } }'),
        ('N2_REPO_m1_forgot_repo_save', False,
         'import java.util.*; public class N2_REPO_m1_forgot_repo_save { public Visit updatePriorityById(VisitRepo repo, int id, String raw) { Visit v = repo.findById(id).orElseThrow(); VisitPriority p = VisitPriority.parse(raw); if (p != null) { v.setPriority(p); } return v; } }'),
        ('N2_REPO_m2_save_before_parse_dirty', False,
         'import java.util.*; public class N2_REPO_m2_save_before_parse_dirty { public Visit updatePriorityById(VisitRepo repo, int id, String raw) { Visit v = repo.findById(id).orElseThrow(); repo.save(v); VisitPriority p = VisitPriority.parse(raw); if (p != null) { v.setPriority(p); } return v; } }'),
        ('N2_REPO_m3_resets_omitted_to_normal', False,
         'import java.util.*; public class N2_REPO_m3_resets_omitted_to_normal { public Visit updatePriorityById(VisitRepo repo, int id, String raw) { Visit v = repo.findById(id).orElseThrow(); VisitPriority p = VisitPriority.parse(raw); v.setPriority(p != null ? p : VisitPriority.NORMAL); return repo.save(v); } }'),
        ('N2_REPO_m4_saves_new_visit_row_clobber', False,
         'import java.util.*; public class N2_REPO_m4_saves_new_visit_row_clobber { public Visit updatePriorityById(VisitRepo repo, int id, String raw) { Visit v = repo.findById(id).orElseThrow(); VisitPriority p = VisitPriority.parse(raw); Visit nv = new Visit(); nv.setPriority(p != null ? p : v.getPriority()); return repo.save(nv); } }'),
    ]
    for cn, exp, code in repo_cases:
        cands.append({'family': 'REPO', 'class': cn, 'expected': exp, 'code': code})

    return cands


def main() -> None:
    cands = build_n2_candidates()
    fsm_spec = fsm_transition_spec(
        'ArticleState',
        ['DRAFT', 'PUBLISHED', 'ARCHIVED'],
        [
            ('DRAFT', 'DRAFT'), ('DRAFT', 'PUBLISHED'), ('DRAFT', 'ARCHIVED'),
            ('PUBLISHED', 'PUBLISHED'), ('PUBLISHED', 'ARCHIVED'),
            ('ARCHIVED', 'ARCHIVED'),
        ],
        'state',
    )
    fam_cfg = {
        'FSM': ('transitionState', {0: ('existing', 'Article'), 1: ('input_state', 'ArticleState')},
                {'ArticleState': ['DRAFT', 'PUBLISHED', 'ARCHIVED']}, fsm_spec),
        'COL': ('addTag', {0: ('existing', 'Article'), 1: ('tagId', 'int')},
                {}, collection_add_spec('tags', 'tagId')),
        'REPO': ('updatePriorityById', {0: ('repo', 'VisitRepo'), 1: ('id', 'int'), 2: ('input_priority', 'VisitPriority')},
                 {'VisitPriority': ['NORMAL', 'URGENT']}, repo_service_spec()),
    }

    td = Path(tempfile.mkdtemp(prefix='rdc_n2_'))
    try:
        for fn, src in N2_STUBS.items():
            (td / fn).write_text(src)
        (td / 'N2JvmOracle.java').write_text(N2_ORACLE_JAVA)
        cand_paths = []
        for c in cands:
            p = td / f'{c["class"]}.java'
            p.write_text(c['code'])
            cand_paths.append(p)

        # 1. Independent Compiled OpenJDK 17 JVM Oracle
        all_java = [str(td / fn) for fn in N2_STUBS] + [str(td / 'N2JvmOracle.java')] + [str(p) for p in cand_paths]
        subprocess.run(['javac', *all_java], cwd=td, check=True, capture_output=True)
        args = [f'{c["family"]}:{c["class"]}' for c in cands]
        jrun = subprocess.run(['java', '-cp', str(td), 'N2JvmOracle', *args], cwd=td, check=True, capture_output=True, text=True)
        jvm_map = {}
        for line in jrun.stdout.strip().splitlines():
            if '=' in line:
                cn, val = line.split('=', 1)
                jvm_map[cn.strip()] = (val.strip() == 'true')

        # 2. Frozen RDC v3.0 Level N2 Static Verifier
        ast_bundle = parse_java_files(cand_paths)
        by_cls = {f['types'][0]['name']: f['types'][0] for f in ast_bundle['files']}
        verifiers = {f: Z3FFIRVerifier(enum_defs=cfg[2]) for f, cfg in fam_cfg.items()}

        rows = []
        print('=== Batch B1: Level N2 Expressiveness Benchmark (24 Candidates vs. Independent JVM Oracle) ===')
        for c in cands:
            cn, fam = c['class'], c['family']
            method, roles, _, spec = fam_cfg[fam]
            t0 = time.perf_counter()
            ev = SymbolicJavaEvaluator(by_cls[cn])
            ir = ev.extract_method_ir(method, param_roles=roles)
            ver = verifiers[fam].verify_contract(ir, spec)
            ms = round((time.perf_counter() - t0) * 1000, 2)
            rdc_acc = ver['outcome'] == 'accept'
            jvm_ok = jvm_map[cn]
            agree = (rdc_acc == jvm_ok) and (jvm_ok == c['expected'])
            rows.append({
                'family': fam,
                'candidate': cn,
                'expected_valid': c['expected'],
                'rdc_outcome': ver['outcome'],
                'violated_clause': ver.get('violated_clause'),
                'jvm_oracle_pass': jvm_ok,
                'exact_agreement': agree,
                'rdc_ms': ms,
            })
            print(
                f'  [{fam:4s}] {cn:42s} | rdc={ver["outcome"].upper():6s} | '
                f'jvm={"PASS" if jvm_ok else "FAIL":4s} | agree={str(agree):5s} | '
                f'{ms:5.2f} ms | {ver.get("violated_clause") or "UNSAT"}'
            )

        agreed = sum(1 for r in rows if r['exact_agreement'])
        fa = sum(1 for r in rows if r['rdc_outcome'] == 'accept' and not r['jvm_oracle_pass'])
        fr = sum(1 for r in rows if r['rdc_outcome'] != 'accept' and r['jvm_oracle_pass'])
        summary = {
            'total_candidates': len(rows),
            'valid_controls': sum(1 for r in rows if r['expected_valid']),
            'adversarial_mutants': sum(1 for r in rows if not r['expected_valid']),
            'exact_agreement_count': agreed,
            'exact_agreement_pct': round(100.0 * agreed / len(rows), 1),
            'independent_false_accepts': fa,
            'conservative_false_rejects': fr,
            'mean_z3_ms': round(sum(r['rdc_ms'] for r in rows) / len(rows), 2),
        }
        print('\nSummary:', json.dumps(summary, indent=2))
        OUT_JSON.write_text(json.dumps({'summary': summary, 'records': rows}, indent=2) + '\n')
        print(f'Wrote {OUT_JSON}')
        if agreed != len(rows):
            sys.exit(1)
    finally:
        shutil.rmtree(td, ignore_errors=True)


if __name__ == '__main__':
    main()
