# Contributing

SkillGate is a small, model-agnostic, offline tool. Its scope is deterministic paired evaluation, not automatic prompt optimization or skill deployment.

- Use Python 3.10+ and the standard library.
- Add a test first for any changed behavior. Run `python -m unittest discover -s tests -v`.
- Include an invented, minimal fixture that reproduces the issue; never post user data, tokens, private prompts, or confidential responses.
- Keep assertion names and report schema stable. Document any necessary version change.
- Explain the problem and how the change was verified in your pull request.

For security issues, use GitHub's private vulnerability reporting if available. Do not include live credentials or sensitive system data in an issue.
