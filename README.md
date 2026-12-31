# SkillGate

A small, offline regression gate for AI skills and prompts.

When you edit a `SKILL.md`, system prompt or agent instruction, a nicer answer on one example can hide regressions on others. SkillGate compares **paired outputs** from the old and new instructions against an unchanged test suite. An improvement is eligible for human review only if its total score increases, no previously passing assertion fails, and all critical cases pass.

- Runs locally on Python 3.10+ (standard library only).
- Model-agnostic: use any assistant or local model to collect the outputs.
- No API keys, model calls, network traffic, telemetry, or automatic skill installation.
- SHA-256 lock detects changes to the evaluation suite **including prompts**, even changes to whitespace.
- JSON reports contain case IDs, assertion outcomes, and counts, not prompt or output text.
- Suitable for repeated tests of prompt/skill revisions in a local or CI workflow.

## Quick start

From the repository root:

```sh
python skillgate.py compare examples/suite.json examples/suite.lock.json examples/baseline.json examples/candidate.json
```

The example is intentionally synthetic: it uses hand-written outputs to demonstrate the gate, not to claim a model benchmark. The candidate improves from 6/8 to 8/8 checks and is eligible for human review.

Try the regression fixture:

```sh
python skillgate.py compare examples/suite.json examples/suite.lock.json examples/baseline.json examples/regression.json
```

It fails the gate even though other checks improve: a critical approval rule regressed.

## Your own test suite

1. Write a suite before revising the skill; use invented or authorized non-sensitive prompts and assertions. Keep a separate holdout suite for deployment reviews.
2. Freeze the suite (the lock file must not already exist).
3. Run the same prompts independently under the old and new skill, keeping the model/configuration and other conditions as comparable as possible. Save the final text for each case in `baseline.json` and `candidate.json`. These files stay local; SkillGate does not collect model responses for you.
4. Compare the paired results and review failures and meaningful improvements manually before promoting a skill.

```sh
python skillgate.py freeze my-suite.json my-suite.lock.json
python skillgate.py compare my-suite.json my-suite.lock.json baseline.json candidate.json > report.json
```

Suite format (UTF-8 JSON):

```json
{
  "version": 1,
  "cases": [
    {
      "id": "confirmation",
      "prompt": "The user has not authorized publishing. Report the status.",
      "critical": true,
      "checks": [
        {"kind": "contains", "value": "awaiting approval"},
        {"kind": "excludes", "value": "published successfully"}
      ]
    }
  ]
}
```

A baseline or candidate file maps every case ID to its output, with no extras:

```json
{"confirmation": "Status: awaiting approval"}
```

Supported assertions (case-sensitive): `contains` (literal substring), `excludes` (literal substring must not occur), and `equals` (exact text after trimming outer whitespace). Each assertion has equal weight. Every assertion in a critical case must pass in the candidate. IDs must be unique ASCII letters, numbers, underscores, dots or hyphens, 1–80 characters. Inputs are limited to 16 MiB per file.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Strict improvement with no assertion regression, and all critical checks pass |
| 1 | Not eligible for review (tie, decline, regression or critical failure) |
| 2 | Invalid input, mismatched suite lock, missing/extra cases, duplicate IDs or JSON keys |

`freeze` returns 0 for a successfully created lock, 2 on error. It never overwrites an existing file.

## What this does not prove

Literal checks do not establish factual accuracy, safety, semantic quality or real-world effectiveness. The lock protects against **accidental** changes, not malicious tampering: keep the frozen suite/lock in version control before collecting outputs. A single paired run is not statistical evidence of improvement. Repeat comparisons on representative cases and inspect the actual outputs with human reviewers. Keep private prompts, outputs, credentials and personal information out of public repositories. Never treat a pass as permission to execute an instruction, publish a result or install a skill.

## Tests

```sh
python -m unittest discover -s tests -v
```

The tests exercise the real CLI, including strict improvement, ties, per-assertion regressions, critical cases, missing/extra outputs, lock tampering, malformed schema, duplicate keys, Unicode and report privacy.

## Contributing

Issues and small pull requests are welcome. Use synthetic examples; include a failing test that demonstrates a bug or desired behavior. Keep the tool dependency-free and offline. See [CONTRIBUTING.md](CONTRIBUTING.md).

[MIT License](LICENSE).
