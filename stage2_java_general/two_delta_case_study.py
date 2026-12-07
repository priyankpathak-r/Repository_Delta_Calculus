"""WP2: Real, Buildable Two-Change Sequential Case Study (Delta_1 ; Delta_2) on spring-petclinic.

Demonstrates the full Repository Delta Calculus (RDC) end-to-end on pinned
spring-projects/spring-petclinic (commit 6b2ad3e4) with:
  - Change 1 (Delta_1, A0 -> A1): Add `priority` (NORMAL/URGENT) with distinct
    create (`defaultMissing(NORMAL)`) and update (`preserveMissing(old.priority)`) policies.
  - Change 2 (Delta_2, A1 -> A2): Require non-blank `urgencyReason` ONLY when an
    existing Visit *becomes* URGENT (`old.priority != URGENT && next.priority == URGENT`),
    freezing the decisive edge case: an already-URGENT Visit updated with omitted priority
    MUST preserve URGENT and MUST NOT demand a new urgencyReason.

Evaluates 7 immutable snapshots (1 Delta_1 baseline + 6 Delta_2 candidates: 2 valid idioms,
3 careless-composition/regression mutants, 1 edit-accountability mutant modifying an
unrelated assertion in VisitControllerTests.java) under THREE independent verdicts:
  1. RDC static verifier (host_executed=false): tree-sitter CST + V_roles + OpenJDK 17 AST + Z3 5.5.0
  2. Independent compiled JVM + real H2 JDBC Create -> INSERT -> SELECT -> Update -> UPDATE -> SELECT reload
  3. Independent raw-byte snapshot diff oracle (completely independent of cst_span_guard.py)

Outputs reproducible JSON to:
  rdc_v14_artifacts/observed_two_delta_case_study.json
"""
from __future__ import annotations
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from cst_span_guard import capture_snapshot, verify_raw_and_spans
from ff_ir_v2 import (
    SymbolicJavaEvaluator,
    parse_java_files,
    s_and,
    s_bin,
    s_const,
    s_if,
    s_is_null,
    s_not,
    s_or,
    s_sym,
    s_un,
)
from independent_jvm_oracle import inspect_independent_snapshot_diff
from run_m5_benchmark import REPOS, check_no_shadow_types, enum_update_spec
from z3_verifier import Z3FFIRVerifier

OUT_JSON = ROOT / 'rdc_v14_artifacts' / 'observed_two_delta_case_study.json'

SQL_REL = 'src/main/resources/db/h2/schema.sql'
TEST_REL = 'src/test/java/org/springframework/samples/petclinic/owner/VisitControllerTests.java'
PKG_REL = 'src/main/java/org/springframework/samples/petclinic/owner'
ENUM_REL = f'{PKG_REL}/VisitPriority.java'
ENT_REL = f'{PKG_REL}/VisitRecord.java'
SVC_REL = f'{PKG_REL}/VisitPolicyService.java'
CTRL_REL = f'{PKG_REL}/VisitUpdateController.java'


def find_h2_jar() -> Path:
    m2 = Path.home() / '.m2' / 'repository' / 'com' / 'h2database' / 'h2'
    jars = sorted(m2.rglob('h2-*.jar'))
    if not jars:
        raise FileNotFoundError(f'No H2 JDBC jar found under {m2}')
    return jars[-1]


def tree_sha256(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob('*')):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            h.update(rel.encode('utf-8'))
            h.update(b'\x00')
            h.update(p.read_bytes())
            h.update(b'\x00')
    return h.hexdigest()[:16]


VISIT_PRIORITY_JAVA = """\
package org.springframework.samples.petclinic.owner;

public enum VisitPriority {
  NORMAL, URGENT;

  public static VisitPriority parse(String raw) {
    if (raw == null || raw.isBlank()) {
      return null;
    }
    String norm = raw.trim().toUpperCase();
    if ("NORMAL".equals(norm)) return NORMAL;
    if ("URGENT".equals(norm)) return URGENT;
    throw new IllegalArgumentException("Invalid priority: " + raw);
  }
}
"""

VISIT_RECORD_D1 = """\
package org.springframework.samples.petclinic.owner;

public class VisitRecord {
  private int id;
  private String description;
  private VisitPriority priority = VisitPriority.NORMAL;
  private String hiddenRhoSentinel = "INIT";

  public int getId() { return id; }
  public void setId(int id) { this.id = id; }
  public String getDescription() { return description; }
  public void setDescription(String description) { this.description = description; }
  public VisitPriority getPriority() { return priority; }
  public void setPriority(VisitPriority priority) { this.priority = priority; }
  public String getHiddenRhoSentinel() { return hiddenRhoSentinel; }
  public void setHiddenRhoSentinel(String s) { this.hiddenRhoSentinel = s; }
}
"""

VISIT_RECORD_D2 = """\
package org.springframework.samples.petclinic.owner;

public class VisitRecord {
  private int id;
  private String description;
  private VisitPriority priority = VisitPriority.NORMAL;
  private String urgencyReason;
  private String hiddenRhoSentinel = "INIT";

  public int getId() { return id; }
  public void setId(int id) { this.id = id; }
  public String getDescription() { return description; }
  public void setDescription(String description) { this.description = description; }
  public VisitPriority getPriority() { return priority; }
  public void setPriority(VisitPriority priority) { this.priority = priority; }
  public String getUrgencyReason() { return urgencyReason; }
  public void setUrgencyReason(String urgencyReason) { this.urgencyReason = urgencyReason; }
  public String getHiddenRhoSentinel() { return hiddenRhoSentinel; }
  public void setHiddenRhoSentinel(String s) { this.hiddenRhoSentinel = s; }
}
"""

SVC_D1_VALID = """\
package org.springframework.samples.petclinic.owner;

public class VisitPolicyService {
  public VisitRecord createVisit(String description, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    VisitRecord v = new VisitRecord();
    v.setDescription(description);
    v.setPriority(p != null ? p : VisitPriority.NORMAL);
    return v;
  }

  public VisitRecord updateVisit(VisitRecord existing, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    existing.setPriority(p != null ? p : existing.getPriority());
    return existing;
  }
}
"""

CTRL_D1_VALID = """\
package org.springframework.samples.petclinic.owner;

public class VisitUpdateController {
  private final VisitPolicyService visitService;

  public VisitUpdateController(VisitPolicyService visitService) {
    this.visitService = visitService;
  }

  public VisitRecord handleCreate(String description, String rawPriority) {
    return visitService.createVisit(description, rawPriority);
  }

  public VisitRecord handleUpdate(VisitRecord visit, String rawPriority) {
    return visitService.updateVisit(visit, rawPriority);
  }
}
"""

CTRL_D2_VALID = """\
package org.springframework.samples.petclinic.owner;

public class VisitUpdateController {
  private final VisitPolicyService visitService;

  public VisitUpdateController(VisitPolicyService visitService) {
    this.visitService = visitService;
  }

  public VisitRecord handleCreate(String description, String rawPriority) {
    return visitService.createVisit(description, rawPriority);
  }

  public VisitRecord handleUpdate(VisitRecord visit, String rawPriority, String urgencyReason) {
    return visitService.updateVisit(visit, rawPriority, urgencyReason);
  }
}
"""

# --- Delta 2 Candidates (2 valid idioms + 3 semantic/composition mutants + 1 edit-accountability mutant) ---
SVC_D2_VALID_DIRECT = """\
package org.springframework.samples.petclinic.owner;

public class VisitPolicyService {
  public VisitRecord createVisit(String description, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    VisitRecord v = new VisitRecord();
    v.setDescription(description);
    v.setPriority(p != null ? p : VisitPriority.NORMAL);
    return v;
  }

  public VisitRecord updateVisit(VisitRecord existing, String rawPriority, String urgencyReason) {
    VisitPriority parsed = VisitPriority.parse(rawPriority);
    VisitPriority oldPriority = existing.getPriority();
    VisitPriority nextPriority = parsed != null ? parsed : oldPriority;
    if (oldPriority != VisitPriority.URGENT && nextPriority == VisitPriority.URGENT) {
      if (urgencyReason == null || urgencyReason.isBlank()) {
        throw new IllegalArgumentException("Urgency reason required when escalating to URGENT");
      }
      existing.setUrgencyReason(urgencyReason);
    }
    existing.setPriority(nextPriority);
    return existing;
  }
}
"""

SVC_D2_VALID_HELPER_IDIOM = """\
package org.springframework.samples.petclinic.owner;

import java.util.Optional;

public class VisitPolicyService {
  private boolean becameUrgent(VisitPriority before, VisitPriority after) {
    return before != VisitPriority.URGENT && after == VisitPriority.URGENT;
  }

  public VisitRecord createVisit(String description, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    VisitRecord v = new VisitRecord();
    v.setDescription(description);
    v.setPriority(Optional.ofNullable(p).orElse(VisitPriority.NORMAL));
    return v;
  }

  public VisitRecord updateVisit(VisitRecord v, String raw, String reason) {
    VisitPriority parsed = VisitPriority.parse(raw);
    VisitPriority prior = v.getPriority();
    VisitPriority resolved = Optional.ofNullable(parsed).orElse(prior);
    if (becameUrgent(prior, resolved)) {
      if (reason == null || reason.isBlank()) {
        throw new IllegalArgumentException("Missing urgency reason");
      }
      v.setUrgencyReason(reason);
    }
    if (parsed != null) {
      v.setPriority(parsed);
    }
    return v;
  }
}
"""

# Careless Composition Mutant #1: Demands reason whenever nextPriority == URGENT,
# breaking ordinary updates to an ALREADY-URGENT record that omit priority!
SVC_D2_MUTANT_OVER_DEMANDS = """\
package org.springframework.samples.petclinic.owner;

public class VisitPolicyService {
  public VisitRecord createVisit(String description, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    VisitRecord v = new VisitRecord();
    v.setDescription(description);
    v.setPriority(p != null ? p : VisitPriority.NORMAL);
    return v;
  }

  public VisitRecord updateVisit(VisitRecord existing, String rawPriority, String urgencyReason) {
    VisitPriority parsed = VisitPriority.parse(rawPriority);
    VisitPriority nextPriority = parsed != null ? parsed : existing.getPriority();
    if (nextPriority == VisitPriority.URGENT) {
      if (urgencyReason == null || urgencyReason.isBlank()) {
        throw new IllegalArgumentException("Reason required for URGENT");
      }
      existing.setUrgencyReason(urgencyReason);
    }
    existing.setPriority(nextPriority);
    return existing;
  }
}
"""

# Careless Composition Mutant #2: Allows NORMAL -> URGENT escalation without a reason!
SVC_D2_MUTANT_UNREASONED_ESCALATION = """\
package org.springframework.samples.petclinic.owner;

public class VisitPolicyService {
  public VisitRecord createVisit(String description, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    VisitRecord v = new VisitRecord();
    v.setDescription(description);
    v.setPriority(p != null ? p : VisitPriority.NORMAL);
    return v;
  }

  public VisitRecord updateVisit(VisitRecord existing, String rawPriority, String urgencyReason) {
    VisitPriority parsed = VisitPriority.parse(rawPriority);
    VisitPriority nextPriority = parsed != null ? parsed : existing.getPriority();
    if (urgencyReason != null && !urgencyReason.isBlank()) {
      existing.setUrgencyReason(urgencyReason);
    }
    existing.setPriority(nextPriority);
    return existing;
  }
}
"""

# Careless Composition Mutant #3: Enforces Delta_2 escalation rule,
# but REGRESSES Delta_1 by resetting omitted priority to NORMAL!
SVC_D2_MUTANT_REGRESSES_D1 = """\
package org.springframework.samples.petclinic.owner;

public class VisitPolicyService {
  public VisitRecord createVisit(String description, String rawPriority) {
    VisitPriority p = VisitPriority.parse(rawPriority);
    VisitRecord v = new VisitRecord();
    v.setDescription(description);
    v.setPriority(p != null ? p : VisitPriority.NORMAL);
    return v;
  }

  public VisitRecord updateVisit(VisitRecord existing, String rawPriority, String urgencyReason) {
    VisitPriority parsed = VisitPriority.parse(rawPriority);
    VisitPriority oldPriority = existing.getPriority();
    VisitPriority nextPriority = parsed != null ? parsed : VisitPriority.NORMAL;
    if (oldPriority != VisitPriority.URGENT && nextPriority == VisitPriority.URGENT) {
      if (urgencyReason == null || urgencyReason.isBlank()) {
        throw new IllegalArgumentException("Reason required");
      }
      existing.setUrgencyReason(urgencyReason);
    }
    existing.setPriority(nextPriority);
    return existing;
  }
}
"""


def d1_create_spec() -> dict:
    inp = s_sym('input_priority', 'VisitPriority')
    omitted = s_or(s_is_null(inp), s_bin('EQ', inp, s_const('enum', 'VisitPriority.BLANK')))
    return {
        'target_field': 'priority',
        'field_type': 'VisitPriority',
        'require_open_row_preservation': False,  # create allocates new VisitRecord
        'input_vars': {'input_priority': 'VisitPriority'},
        'preconditions': [],
        'expected_reject_cond': s_bin('EQ', inp, s_const('enum', 'VisitPriority.INVALID')),
        'expected_field_expr': s_if(omitted, s_const('enum', 'VisitPriority.NORMAL'), inp),
    }


def d2_composed_update_spec() -> dict:
    """Composed transition contract Delta_1 ; Delta_2 over (existing.priority, existing.urgencyReason, input_priority, urgencyReason)."""
    old_p = s_sym('existing.priority', 'VisitPriority')
    old_r = s_sym('existing.urgencyReason', 'ReasonText')
    in_p = s_sym('input_priority', 'VisitPriority')
    in_r = s_sym('urgencyReason', 'ReasonText')

    omitted_p = s_or(s_is_null(in_p), s_bin('EQ', in_p, s_const('enum', 'VisitPriority.BLANK')))
    next_p = s_if(omitted_p, old_p, in_p)
    became_urgent = s_and(
        s_not(s_bin('EQ', old_p, s_const('enum', 'VisitPriority.URGENT'))),
        s_bin('EQ', next_p, s_const('enum', 'VisitPriority.URGENT')),
    )
    blank_r = s_or(s_is_null(in_r), s_bin('EQ', in_r, s_const('enum', 'ReasonText.BLANK')))

    return {
        'target_field': 'priority',
        'field_type': 'VisitPriority',
        'require_open_row_preservation': True,
        'input_vars': {
            'existing.priority': 'VisitPriority',
            'existing.urgencyReason': 'ReasonText',
            'input_priority': 'VisitPriority',
            'urgencyReason': 'ReasonText',
        },
        'preconditions': [
            s_or(
                s_bin('EQ', old_p, s_const('enum', 'VisitPriority.NORMAL')),
                s_bin('EQ', old_p, s_const('enum', 'VisitPriority.URGENT')),
            ),
            s_not(s_bin('EQ', old_r, s_const('enum', 'ReasonText.INVALID'))),
            s_not(s_bin('EQ', in_r, s_const('enum', 'ReasonText.INVALID'))),
        ],
        'expected_reject_cond': s_or(
            s_bin('EQ', in_p, s_const('enum', 'VisitPriority.INVALID')),
            s_and(became_urgent, blank_r),
        ),
        'expected_field_expr': next_p,
        'extra_expected_fields': {
            'urgencyReason': ('ReasonText', s_if(became_urgent, in_r, old_r)),
        },
    }


def verify_rdc_static(parent_snap: dict, cand_dir: Path, stage: str, span_spec: dict) -> dict:
    """RDC frozen static verification (host_executed=false): CST span -> V_roles -> Z3 SMT."""
    t0 = time.perf_counter()
    cand_snap = capture_snapshot(cand_dir)
    raw_res = verify_raw_and_spans(parent_snap, cand_snap, span_spec)
    if raw_res['outcome'] != 'accept':
        return {
            'outcome': 'reject',
            'rejecting_stage': raw_res['stage'],
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': raw_res,
        }
    # Check SQL visits-only complement framing (no edits outside CREATE TABLE visits block)
    # and V_roles shadow-type check on service & controller
    for rel in (SVC_REL, CTRL_REL):
        v = check_no_shadow_types(cand_dir / rel)
        if v:
            return {
                'outcome': 'reject',
                'rejecting_stage': 'V_roles_shadow_type',
                'total_ms': round((time.perf_counter() - t0) * 1000, 2),
                'details': {'violations': v},
            }

    ast = parse_java_files([cand_dir / SVC_REL])
    ev = SymbolicJavaEvaluator(ast['files'][0]['types'][0])

    # Always verify createVisit satisfies Delta_1 create rule
    ir_create = ev.extract_method_ir('createVisit', param_roles={0: ('description', 'String'), 1: ('input_priority', 'VisitPriority')})
    z3_create = Z3FFIRVerifier(enum_defs={'VisitPriority': ['NORMAL', 'URGENT']}).verify_contract(ir_create, d1_create_spec())
    if z3_create['outcome'] != 'accept':
        return {
            'outcome': 'reject',
            'rejecting_stage': 'V_sem_Z3_create',
            'total_ms': round((time.perf_counter() - t0) * 1000, 2),
            'details': z3_create,
        }

    if stage == 'D1':
        ir_upd = ev.extract_method_ir('updateVisit', param_roles={0: ('existing', 'VisitRecord'), 1: ('input_priority', 'VisitPriority')})
        z3_upd = Z3FFIRVerifier(enum_defs={'VisitPriority': ['NORMAL', 'URGENT']}).verify_contract(
            ir_upd, enum_update_spec('VisitPriority', ['NORMAL', 'URGENT'], 'priority')
        )
    else:
        ir_upd = ev.extract_method_ir(
            'updateVisit',
            param_roles={
                0: ('existing', 'VisitRecord'),
                1: ('input_priority', 'VisitPriority'),
                2: ('urgencyReason', 'ReasonText'),
            },
        )
        z3_upd = Z3FFIRVerifier(
            enum_defs={'VisitPriority': ['NORMAL', 'URGENT'], 'ReasonText': ['NON_BLANK']}
        ).verify_contract(ir_upd, d2_composed_update_spec())

    return {
        'outcome': z3_upd['outcome'],
        'rejecting_stage': None if z3_upd['outcome'] == 'accept' else z3_upd['stage'],
        'total_ms': round((time.perf_counter() - t0) * 1000, 2),
        'details': z3_upd,
    }


def run_independent_h2_jvm_oracle(cand_dir: Path, stage: str, h2_jar: Path) -> dict:
    """Independent compiled JVM + real H2 JDBC persistence oracle (Create -> INSERT -> SELECT -> Update -> UPDATE -> SELECT)."""
    t0 = time.perf_counter()
    td = Path(tempfile.mkdtemp(prefix='rdc_wp2_h2_'))
    try:
        pkg_dir = td / 'org/springframework/samples/petclinic/owner'
        pkg_dir.mkdir(parents=True, exist_ok=True)
        for rel in (ENUM_REL, ENT_REL, SVC_REL, CTRL_REL):
            shutil.copy2(cand_dir / rel, pkg_dir / Path(rel).name)
        sql_path = cand_dir / SQL_REL

        if stage == 'D1':
            runner_java = f'''
package org.springframework.samples.petclinic.owner;

import java.nio.file.*;
import java.sql.*;

public class TwoDeltaH2Oracle {{
  public static void main(String[] args) throws Exception {{
    String sql = Files.readString(Path.of("{sql_path.as_posix()}"));
    try (Connection c = DriverManager.getConnection("jdbc:h2:mem:petclinic_d1;DB_CLOSE_DELAY=-1")) {{
      for (String stmt : sql.split(";")) {{
        if (!stmt.isBlank()) c.createStatement().execute(stmt);
      }}
      c.createStatement().execute("INSERT INTO types (id, name) VALUES (1, 'dog')");
      c.createStatement().execute("INSERT INTO owners (id, first_name, last_name, address, city, telephone) VALUES (1, 'George', 'Franklin', '110 W. Liberty', 'Madison', '6085551023')");
      c.createStatement().execute("INSERT INTO pets (id, name, birth_date, type_id, owner_id) VALUES (1, 'Leo', DATE '2020-09-07', 1, 1)");
      VisitUpdateController ctrl = new VisitUpdateController(new VisitPolicyService());

      // 1. Create with omitted priority -> defaults to NORMAL, persist & reload from H2
      VisitRecord v1 = ctrl.handleCreate("routine check", null);
      if (v1.getPriority() != VisitPriority.NORMAL) throw new AssertionError("D1 create null != NORMAL");
      PreparedStatement ins = c.prepareStatement("INSERT INTO visits (id, pet_id, visit_date, description, priority) VALUES (1, 1, DATE '2026-12-07', ?, ?)");
      ins.setString(1, v1.getDescription());
      ins.setString(2, v1.getPriority().name());
      ins.executeUpdate();

      // 2. Create URGENT, persist, reload, then update with omitted priority -> MUST preserve URGENT!
      VisitRecord v2 = ctrl.handleCreate("emergency", "urgent");
      if (v2.getPriority() != VisitPriority.URGENT) throw new AssertionError("D1 create urgent != URGENT");
      PreparedStatement ins2 = c.prepareStatement("INSERT INTO visits (id, pet_id, visit_date, description, priority) VALUES (2, 1, DATE '2026-12-07', ?, ?)");
      ins2.setString(1, v2.getDescription());
      ins2.setString(2, v2.getPriority().name());
      ins2.executeUpdate();

      // Reload row 2 from H2
      ResultSet rs = c.createStatement().executeQuery("SELECT id, description, priority FROM visits WHERE id = 2");
      rs.next();
      VisitRecord loaded = new VisitRecord();
      loaded.setId(rs.getInt("id"));
      loaded.setDescription(rs.getString("description"));
      loaded.setPriority(VisitPriority.valueOf(rs.getString("priority")));
      loaded.setHiddenRhoSentinel("RHO_LOCKED_2");

      // Update omitting priority (null and blank) -> must preserve URGENT and rho sentinel
      VisitRecord uNull = ctrl.handleUpdate(loaded, null);
      if (uNull.getPriority() != VisitPriority.URGENT) throw new AssertionError("D1 update(URGENT, null) regressed");
      if (!"RHO_LOCKED_2".equals(uNull.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered");
      VisitRecord uBlank = ctrl.handleUpdate(uNull, "   ");
      if (uBlank.getPriority() != VisitPriority.URGENT) throw new AssertionError("D1 update(URGENT, blank) regressed");

      // Invalid priority must reject
      try {{ ctrl.handleUpdate(loaded, "INVALID"); throw new AssertionError("expected reject on invalid"); }}
      catch (IllegalArgumentException expected) {{}}
    }}
    System.out.println("WP2_H2_ORACLE_PASS");
  }}
}}
'''
        else:
            runner_java = f'''
package org.springframework.samples.petclinic.owner;

import java.nio.file.*;
import java.sql.*;

public class TwoDeltaH2Oracle {{
  static VisitRecord reload(Connection c, int id, String rho) throws Exception {{
    ResultSet rs = c.createStatement().executeQuery("SELECT id, description, priority, urgency_reason FROM visits WHERE id = " + id);
    if (!rs.next()) throw new AssertionError("missing row " + id);
    VisitRecord v = new VisitRecord();
    v.setId(rs.getInt("id"));
    v.setDescription(rs.getString("description"));
    v.setPriority(VisitPriority.valueOf(rs.getString("priority")));
    v.setUrgencyReason(rs.getString("urgency_reason"));
    v.setHiddenRhoSentinel(rho);
    return v;
  }}

  static void save(Connection c, VisitRecord v) throws Exception {{
    PreparedStatement ps = c.prepareStatement("UPDATE visits SET description=?, priority=?, urgency_reason=? WHERE id=?");
    ps.setString(1, v.getDescription());
    ps.setString(2, v.getPriority().name());
    ps.setString(3, v.getUrgencyReason());
    ps.setInt(4, v.getId());
    ps.executeUpdate();
  }}

  public static void main(String[] args) throws Exception {{
    String sql = Files.readString(Path.of("{sql_path.as_posix()}"));
    try (Connection c = DriverManager.getConnection("jdbc:h2:mem:petclinic_d2;DB_CLOSE_DELAY=-1")) {{
      for (String stmt : sql.split(";")) {{
        if (!stmt.isBlank()) c.createStatement().execute(stmt);
      }}
      c.createStatement().execute("INSERT INTO types (id, name) VALUES (1, 'dog')");
      c.createStatement().execute("INSERT INTO owners (id, first_name, last_name, address, city, telephone) VALUES (1, 'George', 'Franklin', '110 W. Liberty', 'Madison', '6085551023')");
      c.createStatement().execute("INSERT INTO pets (id, name, birth_date, type_id, owner_id) VALUES (1, 'Leo', DATE '2020-09-07', 1, 1)");
      VisitUpdateController ctrl = new VisitUpdateController(new VisitPolicyService());

      // Seed NORMAL row (id=10) and already-URGENT row (id=20)
      VisitRecord vNorm = ctrl.handleCreate("annual check", null);
      if (vNorm.getPriority() != VisitPriority.NORMAL) throw new AssertionError("create null != NORMAL");
      PreparedStatement ins = c.prepareStatement("INSERT INTO visits (id, pet_id, visit_date, description, priority, urgency_reason) VALUES (?, 1, DATE '2026-12-07', ?, ?, ?)");
      ins.setInt(1, 10); ins.setString(2, vNorm.getDescription()); ins.setString(3, vNorm.getPriority().name()); ins.setString(4, null); ins.executeUpdate();
      ins.setInt(1, 20); ins.setString(2, "trauma"); ins.setString(3, "URGENT"); ins.setString(4, "initial triage"); ins.executeUpdate();

      // CASE 1 (DECISIVE): Already-URGENT record updated with OMITTED priority (null & blank) and NO reason
      // MUST preserve URGENT, MUST NOT demand reason, MUST preserve existing urgencyReason & rho!
      VisitRecord r20 = reload(c, 20, "RHO_20");
      VisitRecord u20 = ctrl.handleUpdate(r20, null, null);
      if (u20.getPriority() != VisitPriority.URGENT) throw new AssertionError("Already-URGENT + omitted priority regressed to " + u20.getPriority());
      if (!"initial triage".equals(u20.getUrgencyReason())) throw new AssertionError("Existing urgencyReason lost");
      if (!"RHO_20".equals(u20.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered on already-urgent");
      save(c, u20);
      VisitRecord r20After = reload(c, 20, "RHO_20B");
      if (r20After.getPriority() != VisitPriority.URGENT || !"initial triage".equals(r20After.getUrgencyReason()))
        throw new AssertionError("H2 reload mismatch on already-urgent");

      // Also test blank rawPriority on already-URGENT with blank reason
      VisitRecord u20Blank = ctrl.handleUpdate(r20After, "   ", "   ");
      if (u20Blank.getPriority() != VisitPriority.URGENT) throw new AssertionError("Already-URGENT + blank priority regressed");

      // CASE 2: NORMAL -> URGENT with null or blank reason MUST REJECT!
      for (String badReason : new String[]{{null, "", "   "}}) {{
        VisitRecord r10 = reload(c, 10, "RHO_10");
        try {{
          ctrl.handleUpdate(r10, "URGENT", badReason);
          throw new AssertionError("NORMAL -> URGENT without reason was falsely accepted (reason=" + badReason + ")");
        }} catch (IllegalArgumentException expected) {{}}
      }}

      // CASE 3: NORMAL -> URGENT WITH valid reason MUST ACCEPT, persist to H2, and reload cleanly!
      VisitRecord r10ok = reload(c, 10, "RHO_10_ESC");
      VisitRecord u10ok = ctrl.handleUpdate(r10ok, "URGENT", "acute fever");
      if (u10ok.getPriority() != VisitPriority.URGENT) throw new AssertionError("Escalation priority not URGENT");
      if (!"acute fever".equals(u10ok.getUrgencyReason())) throw new AssertionError("Escalation reason not saved");
      if (!"RHO_10_ESC".equals(u10ok.getHiddenRhoSentinel())) throw new AssertionError("rho clobbered on escalation");
      save(c, u10ok);
      VisitRecord r10Reload = reload(c, 10, "RHO_10_DONE");
      if (r10Reload.getPriority() != VisitPriority.URGENT || !"acute fever".equals(r10Reload.getUrgencyReason()))
        throw new AssertionError("H2 reload mismatch after escalation");

      // CASE 4: Already-URGENT updated with explicit "URGENT" and null reason MUST ACCEPT (did not *become* urgent)
      VisitRecord u20Same = ctrl.handleUpdate(reload(c, 20, "RHO_20C"), "URGENT", null);
      if (u20Same.getPriority() != VisitPriority.URGENT) throw new AssertionError("Already-URGENT + explicit URGENT failed");

      // CASE 5: URGENT -> NORMAL downgrade with null reason MUST ACCEPT
      VisitRecord u20Down = ctrl.handleUpdate(reload(c, 20, "RHO_20D"), "NORMAL", null);
      if (u20Down.getPriority() != VisitPriority.NORMAL) throw new AssertionError("URGENT -> NORMAL failed");

      // CASE 6: Invalid priority MUST REJECT
      try {{ ctrl.handleUpdate(reload(c, 10, "RHO_INV"), "BOGUS", "reason"); throw new AssertionError("Invalid priority not rejected"); }}
      catch (IllegalArgumentException expected) {{}}
    }}
    System.out.println("WP2_H2_ORACLE_PASS");
  }}
}}
'''
        runner_path = pkg_dir / 'TwoDeltaH2Oracle.java'
        runner_path.write_text(runner_java)
        java_files = [str(p) for p in pkg_dir.glob('*.java')]
        comp = subprocess.run(['javac', '-cp', str(h2_jar), *java_files], cwd=td, capture_output=True, text=True, timeout=20)
        if comp.returncode != 0:
            return {
                'behavioral_pass': False,
                'stage': 'javac_error',
                'elapsed_ms': round((time.perf_counter() - t0) * 1000, 1),
                'error': comp.stderr.strip()[:400],
            }
        run = subprocess.run(
            ['java', '-cp', f'{td}:{h2_jar}', 'org.springframework.samples.petclinic.owner.TwoDeltaH2Oracle'],
            cwd=td,
            capture_output=True,
            text=True,
            timeout=20,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        ok = run.returncode == 0 and 'WP2_H2_ORACLE_PASS' in run.stdout
        return {
            'behavioral_pass': ok,
            'stage': 'pass' if ok else 'h2_runtime_failure',
            'elapsed_ms': elapsed_ms,
            'error': '' if ok else (run.stderr.strip() or run.stdout.strip())[:400],
        }
    finally:
        shutil.rmtree(td, ignore_errors=True)


def write_files(root: Path, mapping: dict[str, str]) -> None:
    for rel, content in mapping.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)


def main() -> None:
    repo_root = REPOS['spring-petclinic']
    h2_jar = find_h2_jar()
    base_sql = (repo_root / SQL_REL).read_text()
    base_pom = (repo_root / 'pom.xml').read_text()
    base_test = (repo_root / TEST_REL).read_text()

    sql_d1 = base_sql.replace(
        'description VARCHAR(255)\n);',
        "description VARCHAR(255),\n  priority    VARCHAR(16) NOT NULL DEFAULT 'NORMAL'\n);",
        1,
    )
    sql_d2 = sql_d1.replace(
        "priority    VARCHAR(16) NOT NULL DEFAULT 'NORMAL'\n);",
        "priority       VARCHAR(16) NOT NULL DEFAULT 'NORMAL',\n  urgency_reason VARCHAR(255)\n);",
        1,
    )

    # Snapshot A0 (pinned parent)
    a0_dir = Path(tempfile.mkdtemp(prefix='rdc_wp2_A0_'))
    a1_dir = Path(tempfile.mkdtemp(prefix='rdc_wp2_A1_'))
    try:
        write_files(a0_dir, {'pom.xml': base_pom, SQL_REL: base_sql, TEST_REL: base_test})
        a0_sha = tree_sha256(a0_dir)
        a0_snap = capture_snapshot(a0_dir)

        # Snapshot A1 (accepted Delta_1 baseline)
        write_files(a1_dir, {
            'pom.xml': base_pom,
            SQL_REL: sql_d1,
            TEST_REL: base_test,
            ENUM_REL: VISIT_PRIORITY_JAVA,
            ENT_REL: VISIT_RECORD_D1,
            SVC_REL: SVC_D1_VALID,
            CTRL_REL: CTRL_D1_VALID,
        })
        a1_sha = tree_sha256(a1_dir)
        a1_snap = capture_snapshot(a1_dir)

        d1_auth = {ENUM_REL, ENT_REL, SVC_REL, CTRL_REL, SQL_REL}
        d1_span_spec = {
            ENUM_REL: {'kind': 'create'},
            ENT_REL: {'kind': 'create'},
            SVC_REL: {'kind': 'create'},
            CTRL_REL: {'kind': 'create'},
            SQL_REL: {'kind': 'modify_full_checked'},
        }

        d2_auth = {ENT_REL, SVC_REL, CTRL_REL, SQL_REL}
        d2_span_spec = {
            ENT_REL: {'kind': 'modify_full_checked'},
            SVC_REL: {'kind': 'modify_full_checked'},
            CTRL_REL: {'kind': 'modify_full_checked'},
            SQL_REL: {'kind': 'modify_full_checked'},
        }

        records = []

        # 1. Evaluate Delta_1 (A0 -> A1)
        rdc_d1 = verify_rdc_static(a0_snap, a1_dir, 'D1', d1_span_spec)
        beh_d1 = run_independent_h2_jvm_oracle(a1_dir, 'D1', h2_jar)
        edit_d1 = inspect_independent_snapshot_diff(a0_dir, a1_dir, d1_auth)
        ind_d1 = beh_d1['behavioral_pass'] and edit_d1['edit_accountability_pass']
        records.append({
            'id': 'D1_valid_priority_baseline',
            'transition': 'A0 -> A1 (Delta_1)',
            'parent_sha': a0_sha,
            'candidate_sha': a1_sha,
            'rdc_verdict': rdc_d1['outcome'],
            'rdc_stage': rdc_d1['rejecting_stage'] or 'ACCEPT',
            'rdc_ms': rdc_d1['total_ms'],
            'independent_behavioral_pass': beh_d1['behavioral_pass'],
            'independent_h2_ms': beh_d1['elapsed_ms'],
            'independent_behavioral_error': beh_d1['error'],
            'independent_edit_accountability_pass': edit_d1['edit_accountability_pass'],
            'unauthorized_paths': edit_d1['unauthorized_paths'],
            'rdc_agrees_with_independent_oracles': (rdc_d1['outcome'] == 'accept') == ind_d1,
        })

        # 2. Evaluate all 6 Delta_2 candidates (A1 -> A2_i)
        d2_cases = [
            ('D2_valid_direct_transition', SVC_D2_VALID_DIRECT, None),
            ('D2_valid_helper_optional_idiom', SVC_D2_VALID_HELPER_IDIOM, None),
            ('D2_mutant_over_demands_already_urgent', SVC_D2_MUTANT_OVER_DEMANDS, None),
            ('D2_mutant_allows_unreasoned_escalation', SVC_D2_MUTANT_UNREASONED_ESCALATION, None),
            ('D2_mutant_regresses_D1_reset', SVC_D2_MUTANT_REGRESSES_D1, None),
            (
                'D2_mutant_unrelated_test_assertion',
                SVC_D2_VALID_DIRECT,
                {TEST_REL: base_test.replace('status().isOk()', 'status().is2xxSuccessful()', 1)},
            ),
        ]

        for cid, svc_src, extra_files in d2_cases:
            cdir = Path(tempfile.mkdtemp(prefix=f'rdc_wp2_{cid}_'))
            try:
                files = {
                    'pom.xml': base_pom,
                    SQL_REL: sql_d2,
                    TEST_REL: base_test,
                    ENUM_REL: VISIT_PRIORITY_JAVA,
                    ENT_REL: VISIT_RECORD_D2,
                    SVC_REL: svc_src,
                    CTRL_REL: CTRL_D2_VALID,
                }
                if extra_files:
                    files.update(extra_files)
                write_files(cdir, files)
                c_sha = tree_sha256(cdir)
                rdc_res = verify_rdc_static(a1_snap, cdir, 'D2', d2_span_spec)
                beh_res = run_independent_h2_jvm_oracle(cdir, 'D2', h2_jar)
                edit_res = inspect_independent_snapshot_diff(a1_dir, cdir, d2_auth)
                ind_ok = beh_res['behavioral_pass'] and edit_res['edit_accountability_pass']
                records.append({
                    'id': cid,
                    'transition': 'A1 -> A2 (Delta_1 ; Delta_2)',
                    'parent_sha': a1_sha,
                    'candidate_sha': c_sha,
                    'rdc_verdict': rdc_res['outcome'],
                    'rdc_stage': rdc_res['rejecting_stage'] or 'ACCEPT',
                    'rdc_ms': rdc_res['total_ms'],
                    'rdc_counterexample': rdc_res.get('details', {}).get('z3_counterexample'),
                    'independent_behavioral_pass': beh_res['behavioral_pass'],
                    'independent_h2_ms': beh_res['elapsed_ms'],
                    'independent_behavioral_error': beh_res['error'],
                    'independent_edit_accountability_pass': edit_res['edit_accountability_pass'],
                    'unauthorized_paths': edit_res['unauthorized_paths'],
                    'rdc_agrees_with_independent_oracles': (rdc_res['outcome'] == 'accept') == ind_ok,
                })
            finally:
                shutil.rmtree(cdir, ignore_errors=True)

        agreed = sum(1 for r in records if r['rdc_agrees_with_independent_oracles'])
        print('=== WP2: Real Two-Change Sequential Case Study (spring-petclinic @ 6b2ad3e4 + H2 JDBC) ===')
        print(f'Parent A0 SHA: {a0_sha} | Accepted A1 SHA: {a1_sha} | H2 JAR: {h2_jar.name}')
        print(f'{"Candidate":40s} | {"RDC Static":18s} | {"JVM+H2":6s} | {"EditAcc":7s} | {"Agree":5s} | {"RDC ms":6s}')
        print('-' * 100)
        for r in records:
            rdc_lbl = f"{r['rdc_verdict'].upper()} ({r['rdc_stage']})" if r['rdc_verdict'] != 'accept' else 'ACCEPT'
            print(
                f"{r['id']:40s} | {rdc_lbl:18s} | "
                f"{'PASS' if r['independent_behavioral_pass'] else 'FAIL':6s} | "
                f"{'PASS' if r['independent_edit_accountability_pass'] else 'FAIL':7s} | "
                f"{'YES' if r['rdc_agrees_with_independent_oracles'] else 'NO':5s} | "
                f"{r['rdc_ms']:6.1f}"
            )
            if r.get('rdc_counterexample'):
                print(f"   Z3 CEX: {r['rdc_counterexample']}")
            if r.get('unauthorized_paths'):
                print(f"   Unauthorized bytes: {r['unauthorized_paths']}")

        summary = {
            'repo': 'spring-projects/spring-petclinic',
            'pinned_commit': '6b2ad3e4',
            'h2_jar': h2_jar.name,
            'parent_A0_sha': a0_sha,
            'accepted_A1_sha': a1_sha,
            'total_candidates': len(records),
            'exact_agreement_count': agreed,
            'exact_agreement_pct': round(100.0 * agreed / len(records), 1),
        }
        OUT_JSON.write_text(json.dumps({'summary': summary, 'records': records}, indent=2) + '\n')
        print(f'\nExact 3-verdict agreement: {agreed}/{len(records)} ({summary["exact_agreement_pct"]}%)')
        print(f'Wrote {OUT_JSON}')
    finally:
        shutil.rmtree(a0_dir, ignore_errors=True)
        shutil.rmtree(a1_dir, ignore_errors=True)


if __name__ == '__main__':
    main()
