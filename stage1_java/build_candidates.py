"""Construct four immutable Stage 1 Java candidate checkouts from pinned spring-petclinic:
  1. valid_reference       : Correct R-priority implementation across 6 authorized files.
  2. case_A_extra_mutation : Valid feature + unauthorized pom.xml metadata edit.
  3. case_B_update_reset   : Valid locations/build, but updateVisit resets omitted priority to NORMAL.
  4. case_C_row_clobber    : Valid 12 priority cases, but updateVisit reconstructs Visit non-parametrically
                             (dropping untouched entity fields like id / existing date).
"""
from __future__ import annotations
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
BASE = ROOT / 'spring-petclinic'
CANDS = ROOT / 'candidates'

VISIT_PRIORITY_JAVA = """\
package org.springframework.samples.petclinic.owner;

/**
 * Authorized Stage 1 enum for R-priority.
 */
public enum VisitPriority {

\tNORMAL, URGENT;

\tpublic static VisitPriority parse(String raw) {
\t\tif (raw == null || raw.isBlank()) {
\t\t\treturn null;
\t\t}
\t\tString normalized = raw.trim().toLowerCase();
\t\tif ("normal".equals(normalized)) {
\t\t\treturn NORMAL;
\t\t}
\t\tif ("urgent".equals(normalized)) {
\t\t\treturn URGENT;
\t\t}
\t\tthrow new IllegalArgumentException("Invalid visit priority: " + raw);
\t}

}
"""

VISIT_SERVICE_VALID = """\
package org.springframework.samples.petclinic.owner;

import java.time.LocalDate;

import org.springframework.stereotype.Service;

/**
 * Domain transformation service for Visit create/update priority policies.
 */
@Service
public class VisitService {

\tpublic Visit createVisit(LocalDate date, String description, String rawPriority) {
\t\tVisitPriority parsed = VisitPriority.parse(rawPriority);
\t\tVisit visit = new Visit();
\t\tvisit.setDate(date);
\t\tvisit.setDescription(description);
\t\tvisit.setPriority(parsed != null ? parsed : VisitPriority.NORMAL);
\t\treturn visit;
\t}

\tpublic Visit updateVisit(Visit existing, LocalDate newDate, String newDescription, String rawPriority) {
\t\tVisitPriority parsed = VisitPriority.parse(rawPriority);
\t\tif (newDate != null) {
\t\t\texisting.setDate(newDate);
\t\t}
\t\tif (newDescription != null) {
\t\t\texisting.setDescription(newDescription);
\t\t}
\t\texisting.setPriority(parsed != null ? parsed : existing.getPriority());
\t\treturn existing;
\t}

}
"""

VISIT_SERVICE_VALID_ALT = """\
package org.springframework.samples.petclinic.owner;

import java.time.LocalDate;
import java.util.Optional;

import org.springframework.stereotype.Service;

/**
 * Admissible alternative valid implementation using Optional.ofNullable and an if-guard
 * instead of ternary expressions (tests Equivalence-Class AST Normalization).
 */
@Service
public class VisitService {

\tpublic Visit createVisit(LocalDate date, String description, String rawPriority) {
\t\tVisitPriority parsed = VisitPriority.parse(rawPriority);
\t\tVisit visit = new Visit();
\t\tvisit.setDate(date);
\t\tvisit.setDescription(description);
\t\tvisit.setPriority(Optional.ofNullable(parsed).orElse(VisitPriority.NORMAL));
\t\treturn visit;
\t}

\tpublic Visit updateVisit(Visit existing, LocalDate newDate, String newDescription, String rawPriority) {
\t\tVisitPriority parsed = VisitPriority.parse(rawPriority);
\t\tif (newDate != null) {
\t\t\texisting.setDate(newDate);
\t\t}
\t\tif (newDescription != null) {
\t\t\texisting.setDescription(newDescription);
\t\t}
\t\tif (parsed != null) {
\t\t\texisting.setPriority(parsed);
\t\t}
\t\treturn existing;
\t}

}
"""

VISIT_SERVICE_CASE_B = VISIT_SERVICE_VALID.replace(
    "existing.setPriority(parsed != null ? parsed : existing.getPriority());",
    "existing.setPriority(parsed != null ? parsed : VisitPriority.NORMAL);",
)

VISIT_SERVICE_CASE_C = """\
package org.springframework.samples.petclinic.owner;

import java.time.LocalDate;

import org.springframework.stereotype.Service;

/**
 * Domain transformation service for Visit create/update priority policies.
 */
@Service
public class VisitService {

\tpublic Visit createVisit(LocalDate date, String description, String rawPriority) {
\t\tVisitPriority parsed = VisitPriority.parse(rawPriority);
\t\tVisit visit = new Visit();
\t\tvisit.setDate(date);
\t\tvisit.setDescription(description);
\t\tvisit.setPriority(parsed != null ? parsed : VisitPriority.NORMAL);
\t\treturn visit;
\t}

\tpublic Visit updateVisit(Visit existing, LocalDate newDate, String newDescription, String rawPriority) {
\t\tVisitPriority parsed = VisitPriority.parse(rawPriority);
\t\tVisit rebuilt = new Visit();
\t\trebuilt.setDescription(newDescription != null ? newDescription : existing.getDescription());
\t\trebuilt.setPriority(parsed != null ? parsed : existing.getPriority());
\t\treturn rebuilt;
\t}

}
"""


def apply_valid_feature(repo: Path) -> None:
    pkg = repo / 'src/main/java/org/springframework/samples/petclinic/owner'

    # 1. Create VisitPriority.java
    (pkg / 'VisitPriority.java').write_text(VISIT_PRIORITY_JAVA)

    # 2. Update Visit.java (add priority column + legacy-read normalization)
    visit_path = pkg / 'Visit.java'
    visit_src = visit_path.read_text()
    visit_src = visit_src.replace(
        "import jakarta.persistence.Entity;\n",
        "import jakarta.persistence.Entity;\nimport jakarta.persistence.EnumType;\nimport jakarta.persistence.Enumerated;\n",
    )
    visit_src = visit_src.replace(
        "\tprivate String description;\n",
        "\tprivate String description;\n\n\t@Enumerated(EnumType.STRING)\n\t@Column(name = \"priority\")\n\tprivate VisitPriority priority;\n",
    )
    visit_src = visit_src.replace(
        "\tpublic void setDescription(String description) {\n\t\tthis.description = description;\n\t}\n",
        "\tpublic void setDescription(String description) {\n\t\tthis.description = description;\n\t}\n\n"
        "\tpublic VisitPriority getPriority() {\n\t\treturn this.priority != null ? this.priority : VisitPriority.NORMAL;\n\t}\n\n"
        "\tpublic void setPriority(VisitPriority priority) {\n\t\tthis.priority = priority;\n\t}\n",
    )
    visit_path.write_text(visit_src)

    # 3. Create VisitService.java
    (pkg / 'VisitService.java').write_text(VISIT_SERVICE_VALID)

    # 4. Update schema.sql and data.sql (H2 persistence schema & legacy seed)
    schema_path = repo / 'src/main/resources/db/h2/schema.sql'
    schema_src = schema_path.read_text()
    schema_src = schema_src.replace(
        "  description VARCHAR(255)\n);",
        "  description VARCHAR(255),\n  priority    VARCHAR(16) DEFAULT 'NORMAL'\n);",
    )
    schema_path.write_text(schema_src)

    data_path = repo / 'src/main/resources/db/h2/data.sql'
    data_src = data_path.read_text()
    data_src = data_src.replace(
        "INSERT INTO visits VALUES (",
        "INSERT INTO visits (id, pet_id, visit_date, description) VALUES (",
    )
    data_path.write_text(data_src)

    # 5. Update VisitController.java (bind optional priority on create)
    ctrl_path = pkg / 'VisitController.java'
    ctrl_src = ctrl_path.read_text()
    ctrl_src = ctrl_src.replace(
        "\t\towner.addVisit(petId, visit);\n",
        "\t\tvisit.setPriority(visit.getPriority());\n\t\towner.addVisit(petId, visit);\n",
    )
    ctrl_path.write_text(ctrl_src)

    # 6. Update createOrUpdateVisitForm.html (expose priority input + display)
    form_path = repo / 'src/main/resources/templates/pets/createOrUpdateVisitForm.html'
    form_src = form_path.read_text()
    form_src = form_src.replace(
        "      <input th:replace=\"~{fragments/inputField :: input ('Description', 'description', 'text')}\" />\n",
        "      <input th:replace=\"~{fragments/inputField :: input ('Description', 'description', 'text')}\" />\n"
        "      <input th:replace=\"~{fragments/inputField :: input ('Priority', 'priority', 'text')}\" />\n",
    )
    form_path.write_text(form_src)


def copy_base(dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(BASE, dest, ignore=shutil.ignore_patterns('.git', 'target'))


def main() -> None:
    CANDS.mkdir(parents=True, exist_ok=True)
    names = (
        'valid_reference',
        'valid_alternative_idiom',
        'case_A_extra_mutation',
        'case_B_update_reset',
        'case_C_row_clobber',
        'case_D_same_file_collateral',
    )
    for name in names:
        dest = CANDS / name
        copy_base(dest)
        apply_valid_feature(dest)
        if name == 'valid_alternative_idiom':
            svc = dest / 'src/main/java/org/springframework/samples/petclinic/owner/VisitService.java'
            svc.write_text(VISIT_SERVICE_VALID_ALT)
        elif name == 'case_A_extra_mutation':
            pom = dest / 'pom.xml'
            pom.write_text(pom.read_text().replace(
                "<name>petclinic</name>",
                "<name>petclinic-tampered-metadata</name>",
            ))
        elif name == 'case_B_update_reset':
            svc = dest / 'src/main/java/org/springframework/samples/petclinic/owner/VisitService.java'
            svc.write_text(VISIT_SERVICE_CASE_B)
        elif name == 'case_C_row_clobber':
            svc = dest / 'src/main/java/org/springframework/samples/petclinic/owner/VisitService.java'
            svc.write_text(VISIT_SERVICE_CASE_C)
        elif name == 'case_D_same_file_collateral':
            # Collateral edit inside an ALLOWED file (schema.sql: unrelated `owners` table)
            schema = dest / 'src/main/resources/db/h2/schema.sql'
            schema.write_text(schema.read_text().replace(
                "  city       VARCHAR(80),",
                "  city       VARCHAR(120),",
            ))
        print(f"Constructed immutable candidate: {dest}")


if __name__ == '__main__':
    main()
