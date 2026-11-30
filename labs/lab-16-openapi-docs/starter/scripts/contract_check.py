"""Compare an OpenAPI contract with the document an API generated, and print what differs.

Usage: python -m scripts.contract_check CONTRACT.yaml DOCUMENT.json

Compared: the set of (method, path); each operation's success status; its error statuses, in both
directions (a status the contract declares and the API does not document fails, and so does a
status the API documents and the contract does not declare); and the property names of every
schema the contract names. Operations listed in pending.txt next to the contract
(one "METHOD path" per line, "#" starts a comment) are not built yet: they are skipped and
reported as pending, and listing one the API does build is an error.

Exit code 0: they agree. 1: they differ. 2: a file could not be read or has no operations.
"""

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")

Operation = tuple[str, str]  # ("GET", "/tasks/{task_id}")


@dataclass
class Report:
    differences: list[str] = field(default_factory=list)  # each one fails the check
    notes: list[str] = field(default_factory=list)  # reported, never failing
    pending: list[str] = field(default_factory=list)


def label(operation: Operation) -> str:
    return f"{operation[0]} {operation[1]}"


def read_operations(document: dict, prefix: str = "") -> dict[Operation, dict]:
    """Map (METHOD, path without the server prefix) to the operation object."""
    operations = {}
    for path, item in document.get("paths", {}).items():
        for method in METHODS:
            if method in item:
                operations[(method.upper(), path.removeprefix(prefix))] = item[method]
    return operations


def statuses(operation: dict) -> tuple[list[int], set[int]]:
    """The success statuses and the error statuses an operation declares."""
    codes = sorted(int(code) for code in operation.get("responses", {}) if str(code).isdigit())
    return [code for code in codes if code < 400], {code for code in codes if code >= 400}


def read_pending(path: Path) -> set[Operation]:
    if not path.is_file():
        return set()
    pending = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            method, route = line.split(maxsplit=1)
            pending.add((method.upper(), route.strip()))
    return pending


def odd_response_keys(operations: dict[Operation, dict], who: str) -> list[str]:
    """Response keys that are not a status code ("default", "4XX"): the check cannot compare them."""
    return [
        f"RESPONSE {label(operation)}: {who} uses {key!r}, which is not a status code"
        for operation, body in sorted(operations.items())
        for key in body.get("responses", {})
        if not str(key).isdigit()
    ]


def compare_operations(
    promised: dict[Operation, dict], built: dict[Operation, dict], pending: set[Operation]
) -> Report:
    report = Report()
    report.differences += odd_response_keys(promised, "the contract")
    report.differences += odd_response_keys(built, "the API")
    for operation in sorted(pending):
        if operation not in promised:
            report.differences.append(f"PENDING  {label(operation)}: not in the contract")
        elif operation in built:
            report.differences.append(
                f"PENDING  {label(operation)}: the API builds it, remove it from pending.txt"
            )
        else:
            report.pending.append(label(operation))
    for operation in sorted(promised.keys() - built.keys() - pending):
        report.differences.append(f"MISSING  {label(operation)}: in the contract, not in the API")
    for operation in sorted(built.keys() - promised.keys()):
        report.differences.append(f"EXTRA    {label(operation)}: in the API, not in the contract")

    for operation in sorted(promised.keys() & built.keys()):
        promised_ok, promised_errors = statuses(promised[operation])
        built_ok, built_errors = statuses(built[operation])
        if promised_ok != built_ok:
            report.differences.append(
                f"SUCCESS  {label(operation)}: contract {promised_ok}, API {built_ok}"
            )
        if promised_errors - built_errors:
            missing = sorted(promised_errors - built_errors)
            report.differences.append(f"ERRORS   {label(operation)}: not documented: {missing}")
        if built_errors - promised_errors:
            extra = sorted(built_errors - promised_errors)
            report.differences.append(f"ERRORS   {label(operation)}: not in the contract: {extra}")
    return report


def compare_schemas(promised: dict[str, dict], built: dict[str, dict]) -> Report:
    report = Report()
    for name in sorted(promised):
        if name not in built:
            report.differences.append(f"SCHEMA   {name}: in the contract, not in the API")
            continue
        wanted = set(promised[name].get("properties", {}))
        got = set(built[name].get("properties", {}))
        if wanted != got:
            report.differences.append(
                f"SCHEMA   {name}: properties missing {sorted(wanted - got)}, "
                f"unexpected {sorted(got - wanted)}"
            )
    for name in sorted(built.keys() - promised.keys()):
        report.notes.append(f"schema {name}: only in the API")
    return report


def compare(contract: dict, document: dict, pending: set[Operation]) -> Report:
    prefix = contract["servers"][0]["url"].rstrip("/") if contract.get("servers") else ""
    report = compare_operations(
        read_operations(contract), read_operations(document, prefix), pending
    )
    schemas = compare_schemas(
        contract.get("components", {}).get("schemas", {}),
        document.get("components", {}).get("schemas", {}),
    )
    report.differences += schemas.differences
    report.notes += schemas.notes
    return report


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    contract_path, document_path = Path(argv[0]), Path(argv[1])
    try:
        contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
        document = json.loads(document_path.read_text(encoding="utf-8"))
        pending = read_pending(contract_path.with_name("pending.txt"))
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"cannot read the input: {error}")
        return 2

    prefix = contract.get("servers", [{}])[0].get("url", "").rstrip("/") if contract else ""
    if not read_operations(contract) or not read_operations(document, prefix):
        print("cannot compare: the contract or the document has no operations")
        return 2
    report = compare(contract, document, pending)
    for line in report.differences:
        print(line)
    for line in report.pending:
        print(f"pending  {line}: not built yet, listed in pending.txt")
    for line in report.notes:
        print(f"note     {line}")
    if report.differences:
        print(f"FAILED: {len(report.differences)} difference(s) between the contract and the API")
        return 1
    print("OK: the API keeps the contract's promises")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
