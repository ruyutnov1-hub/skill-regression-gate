#!/usr/bin/env python3
"""Offline regression gate for AI skill outputs. Python 3.10+; no dependencies."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

VERSION = "0.1.0"
MAX_BYTES = 16 * 1024 * 1024
ID = re.compile(r"[A-Za-z0-9_.-]{1,80}\Z")


class InvalidInput(ValueError):
    """Invalid or inconsistent input."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidInput("duplicate JSON key")
        result[key] = value
    return result


def read_json(path):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise InvalidInput("input exceeds 16 MiB")
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        raise InvalidInput("unreadable or invalid UTF-8 JSON input") from None
    return data, hashlib.sha256(raw).hexdigest()


def validate_suite(suite):
    if (not isinstance(suite, dict) or set(suite) != {"version", "cases"}
            or type(suite["version"]) is not int or suite["version"] != 1
            or not isinstance(suite["cases"], list) or not suite["cases"]):
        raise InvalidInput("suite must have version 1 and a nonempty cases array")

    seen = set()
    for case in suite["cases"]:
        if (not isinstance(case, dict)
                or not {"id", "prompt", "checks"} <= set(case)
                or set(case) - {"id", "prompt", "checks", "critical"}):
            raise InvalidInput("invalid case fields")
        key = case["id"]
        if not isinstance(key, str) or not ID.fullmatch(key):
            raise InvalidInput("invalid case id")
        if key in seen:
            raise InvalidInput("duplicate case id")
        seen.add(key)
        if not isinstance(case["prompt"], str) or not case["prompt"].strip():
            raise InvalidInput("case requires a nonempty prompt")
        if type(case.get("critical", False)) is not bool:
            raise InvalidInput("critical must be true or false")
        if not isinstance(case["checks"], list) or not case["checks"]:
            raise InvalidInput("case requires nonempty checks")
        for check in case["checks"]:
            if (not isinstance(check, dict) or set(check) != {"kind", "value"}
                    or not isinstance(check["value"], str) or not check["value"].strip()):
                raise InvalidInput("invalid check fields or empty value")
            if check["kind"] not in ("contains", "excludes", "equals"):
                raise InvalidInput("unknown check kind")
    return suite["cases"]


def validate_outputs(outputs, cases, label):
    if not isinstance(outputs, dict):
        raise InvalidInput(f"{label}: expected an object mapping case ids to strings")
    expected = {case["id"] for case in cases}
    if expected - set(outputs):
        raise InvalidInput(f"{label}: missing case outputs")
    if set(outputs) - expected:
        raise InvalidInput(f"{label}: unexpected case outputs")
    if any(not isinstance(value, str) for value in outputs.values()):
        raise InvalidInput(f"{label}: all outputs must be strings")


def check_passes(output, check):
    kind, value = check["kind"], check["value"]
    if kind == "contains":
        return value in output
    if kind == "excludes":
        return value not in output
    return output.strip() == value.strip()


def compare(cases, baseline, candidate, suite_sha):
    validate_outputs(baseline, cases, "baseline")
    validate_outputs(candidate, cases, "candidate")
    results = []
    regressions = []
    critical_failures = []
    baseline_passed = candidate_passed = total = 0

    for case in cases:
        key = case["id"]
        checks = []
        for number, check in enumerate(case["checks"], 1):
            before = check_passes(baseline[key], check)
            after = check_passes(candidate[key], check)
            checks.append({"check": number, "kind": check["kind"],
                           "baseline": before, "candidate": after})
            total += 1
            baseline_passed += int(before)
            candidate_passed += int(after)
            if before and not after:
                regressions.append({"case": key, "check": number})
        critical = case.get("critical", False)
        if critical and not all(item["candidate"] for item in checks):
            critical_failures.append(key)
        results.append({"case": key, "critical": critical, "checks": checks})

    eligible = (candidate_passed > baseline_passed
                and not regressions and not critical_failures)
    return {
        "version": 1, "suite_sha256": suite_sha,
        "total_checks": total, "baseline_passed": baseline_passed,
        "candidate_passed": candidate_passed, "regressions": regressions,
        "critical_failures": critical_failures, "cases": results,
        "eligible_for_review": eligible, "automatic_promotion": False,
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--version", action="version", version=VERSION)
    commands = cli.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze", help="Validate and lock an unchanged test suite")
    freeze.add_argument("suite", type=Path)
    freeze.add_argument("lock", type=Path)
    evaluate = commands.add_parser("compare", help="Compare paired outputs against a locked suite")
    for name in ("suite", "lock", "baseline", "candidate"):
        evaluate.add_argument(name, type=Path)
    args = cli.parse_args(argv)
    try:
        suite, sha = read_json(args.suite)
        cases = validate_suite(suite)
        if args.command == "freeze":
            try:
                with args.lock.open("x", encoding="utf-8") as file:
                    json.dump({"version": 1, "suite_sha256": sha}, file, indent=2)
                    file.write("\n")
            except OSError:
                raise InvalidInput("cannot create lock; existing files are never overwritten") from None
            return 0
        lock, _ = read_json(args.lock)
        if (lock != {"version": 1, "suite_sha256": sha}
                or type(lock["version"]) is not int):
            raise InvalidInput("suite hash does not match the frozen lock")
        baseline, _ = read_json(args.baseline)
        candidate, _ = read_json(args.candidate)
        result = compare(cases, baseline, candidate, sha)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0 if result["eligible_for_review"] else 1
    except InvalidInput as exc:
        print(f"skillgate: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
