# RDC v1.3 execution specifications

These files make the next implementation concrete. They are not a functioning TypeScript/React repository validator and contain no experimental detection or agent-performance results.

* `stage1-task.json` pins the inspected repository parent and the hypothetical downstream priority requirement, source roles, frames and scope.
* `reference_model.py` is an executable, independently specified finite create/update contract oracle. Run `python3 reference_model.py` to emit all 12 expected cases. Output is explicitly marked as expectations, not measurements.
* `check_reference.py` checks critical defaults and the preservation case against separately written expected outputs. It does not execute TypeScript.
* `mutation-catalog.json` lists all 14 requested adversarial categories and expected rejection stages, with observed results set to null.
* `run.schema.json` defines per-attempt experimental records. The future controller must obtain usage and timing from independent measurement, not the model's self-report, and must prevent model access to hidden adjudication.
* `validate_record.py` validates the schema definition or supplied JSON records using `jsonschema` (Draft 2020-12), and checks attempt-budget, candidate-identity and missing-measurement consistency. With no arguments it validates only the schema. Structural validity does not establish the truth of a result.

The actual materialization theorem is in `../formal-realization/`. The source-review pin is recorded in `../revision_rdc_2026_09_06/v13_pinned_requests-manifest.json`; the commit was dated 14 May 2026, 13:53:03 UTC. The inspected package declares TypeScript `^5.4.5`; an exact resolved toolchain and lockfile remain a prototype gate, not an invented version pin.

Before collecting results, validate records against the schema with a standard JSON Schema implementation, qualify mutation operators against the stated relation, freeze task eligibility and tool/model budgets, and run the actual TypeScript validator and independent adjudication. No empty or example record should be reported as empirical evidence.

The scripts were checked with Python 3.14.3. Only record-schema validation needs the third-party dependency pinned in `requirements.txt`; the finite oracle uses the standard library.
