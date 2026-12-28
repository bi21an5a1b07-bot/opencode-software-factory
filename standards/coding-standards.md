# Coding standards and factory floor (general)
factory-gate runs this floor. Only the user changes these files (~/factory-kit/standards/).
factory-gate finds each stack by its files and uses the repo's own wrappers first.
A missing tool is a WARN. A tool in .factory/required-tools.txt is a FAIL when missing.
Per-language rules live in standards/langs/<stack>.md and load automatically for the active
stacks of this repo.

## All stacks
- Each new behavior has a test that names its AC.
- Surgical changes: each changed line traces to an AC of the task. No refactor, reformatting, comment edit, new feature, setting or abstraction that no AC asks for. Remove only the dead code that the change itself made.
- Comments give a reason that the code cannot show (why, a trap, a limit, a link to an outside rule). A comment that says what the next line does, what changed or which task asked for it is a violation: that text belongs in the commit message and the HANDOFF. The comment style of the file stays.
- Never delete, skip, disable or weaken a test, an assertion or a coverage threshold.
- Never change test config (which tests run, excludes, retries, thresholds) on a task branch.
- No new lint suppression unless the approved task has "Suppress: allowed <file>" (the user agreed); then give a reason comment and a line in the HANDOFF. Version 4.4: factory-integrity fails on every other new lint suppression in a file that is not a test file. Version 4.5: a suppression that the task allows is a gate WARN (the user sees it in the gate output and the gate log); it is never a silent pass.
- No secrets, tokens, kubeconfigs or customer data in code, tests, fixtures, values or logs.
- Every new dependency must resolve in the build environment and appear in the repo lock file.

## Order of checks (version 3.8)
A tool decides first; an agent judges only what no tool decides. factory-checks runs the
static checks that the repo configures, one short line each (logs in .factory/checks/):
- types: the configured type checker for each active stack
- lint: the configured linter for each active stack
- format: the configured formatter in check mode only
- boundaries: the configured module-boundary checker for each active stack
- dead code: the configured unused-code checker for each active stack
- custom: .factory/checks.txt, one line each "LAYER NAME: COMMAND" (only the user edits it)
A configured tool that is missing is a WARN, or a FAIL when .factory/required-tools.txt
names it. When a correction or a review finding comes back, make it a check (a type, a
test, a lint or boundary rule, a checks.txt line), not a new line of text.

## Security (version 4.4, OWASP layers)
Dec 15, 2026. The factory checks the OWASP Top 10:2025 (A01 to A10) and the OWASP Top 10
for LLM Applications 2026 (LLM01 to LLM10) in layers. A tool decides first; an agent judges only
what no tool decides.
- Plan: each task has "OWASP: <items>" or "OWASP: none". The tag loads the owasp-web or the
  owasp-llm skill; "OWASP: none" loads no OWASP skill.
- factory-checks, layer "security" (factory-security, one line for each tool):
  gitleaks (secrets), osv-scanner and grype (known flaws in dependencies), semgrep (static
  security rules), plus any active language security analyzer. A tool that the repo does not need does not run.
- FAIL: a NEW secret; a NEW semgrep finding of severity ERROR (4.5: a WARNING is a WARN); a NEW
  high-confidence static security finding of severity MEDIUM or HIGH; a NEW HIGH or CRITICAL
  dependency finding (osv-scanner, grype). NEW means on a line or in a commit of this request.
- WARN: a NEW dependency finding of lower severity, a PRE finding (on a line that the request did
  not change; record it with factory-issue add), offline skips or missing optional tools, and
  NETWORK BLOCKED (the line names the host and the exact command that the user must approve).
- End-of-request security (4.7): factory-security --final runs once on the last task for threat
  assessment lite (at most 5 rows when high-risk boundaries change) and any user-enabled opt-in
  checks in .factory/security.txt (ClamAV, Syft, passive loopback ZAP, manual TruffleHog).
  Set FACTORY_SECURITY_OFFLINE=1 (or offline=1 in .factory/security.txt) for offline operation.
- Ignored finding (4.5): only the user can ignore a finding of any security tool (factory-security
  --ignore FP --reason TEXT, in their own terminal). The gate then shows a WARN, not a FAIL. The
  row, with the finding id, tool, rule, file:line, date, request and reason, stays in
  .factory/security-findings.md. Agents never edit it or add inline tool ignores to hide a finding.
  factory-integrity reports each one; the builder asks the user first.
- LLM code: test with a stub model and the set in standards/llm-abuse-cases.md. Model output is
  input that you do not trust (escape it, validate it, never run it). A tool of a model gets the
  least rights and a limit on calls, tokens and time.

## Tests (version 3.8)
- Prefer integration and end-to-end tests of behavior over unit tests of internals.
- Golden or snapshot tests for stable output (reports, rendered templates, CLI output).
- Property-based tests where the active language has a property library, for parsers, encoders
  and functions with many inputs.
- Mutation testing (FACTORY_MUTATION=1) shows if the tests would catch a bug.
- Formal methods (TLA+, Lean) are optional: only for high-risk concurrency or distributed
  logic, and only when the user asks.

## Infra safety (all agents, always)
- Agents only render, lint and validate locally.
- Agents never run commands against a live cluster, a registry or a cloud account.
- Agents never publish or deploy artifacts or packages.
- Only the user deploys, through the normal release process.

## Acceptance test locations (only the verifier writes these)
- See the active language standard file in standards/langs/ for the exact acceptance test path.

## Shell
- Check scripts with bash -n and shellcheck -S warning.
- Error handling: use set -eu (and pipefail where supported), quote variable expansions, and handle command failure explicitly instead of ignoring exit status.
