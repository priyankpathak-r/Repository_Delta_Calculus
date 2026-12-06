"""Validate measured run records; never synthesize experimental observations."""
import argparse
import json
from pathlib import Path

from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent


def validate_record(record):
    schema = json.loads((HERE / "run.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(record)
    if record["attempt_index"] > record["tool_budget"]["max_attempts"]:
        raise ValueError("Attempt index exceeds the recorded attempt budget")
    if record["checker"]["outcome"] == "accept" and record["artifact_digest"] is None:
        raise ValueError("An accepted candidate needs an artifact identity")
    missing = any(value is None for name in ("usage", "time", "human_minutes")
                  for value in record[name].values())
    if missing and not record["measurement_notes"]:
        raise ValueError("Missing measurements require an explanatory note")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", nargs="*", type=Path)
    args = parser.parse_args()
    schema = json.loads((HERE / "run.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    if not args.records:
        print("Schema definition is valid. No experimental record was evaluated.")
    for path in args.records:
        validate_record(json.loads(path.read_text()))
        print(f"Record structure validated: {path}. Outcome truth is not established.")


if __name__ == "__main__":
    main()
