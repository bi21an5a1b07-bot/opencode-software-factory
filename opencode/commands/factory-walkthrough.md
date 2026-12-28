---
description: "Version 4.3: a short demo-style report of what the app does now for its users; the user marks wrong behaviors (defects), confirms, then the business rules are validated against it"
agent: "factory-orchestrator"
---
The user ran /factory-walkthrough with these arguments: "$ARGUMENTS"

Version 4.3. The application walkthrough: a short report of what the application does NOW for
its users, as in a demo. Purpose: an incorrect behavior must not become a business rule.
Accuracy comes first: do every step; do not skip one to save tokens.
You read the repo (read only). You write only .factory/docs/walkthrough.md,
.factory/docs/walkthrough-validation.md and .factory/docs/walkthrough-challenge.md. Never edit
source, business-rules/RULES.md or .factory/approved/. Never write "Status: confirmed", an
ANSWER line or a DEFERRED line: only the user confirms and answers.

Arguments: none or "new" (steps 1 to 4), "status" (factory-walkthrough --status), "validate"
(steps 6 to 9), "defects" (factory-walkthrough --defects).

1. Run factory-walkthrough --status. If a confirmed report exists and is current, tell the user
   and stop, unless they said "new". Run factory-walkthrough --new (or --new --force for "new").
   The template has Status: draft, the date and the commit of HEAD.
2. Read, in this order, at most about 40 files: README and docs/, the start commands
   (package.json scripts, pyproject.toml, Makefile, Dockerfile, main entry points), the UI
   routes and pages, the CLI commands and options, the API endpoints (routes, controllers,
   OpenAPI files), the validation and the error messages. Read; do not run the app.
3. Fill the template. Write ASD-STE100: short sentences, active voice, no em or en dash.
   Write it as a demo: professional and to the point.
   - 1. Purpose and users. 2. How to start it (the command or URL, the first screen).
   - 3. Workflows: one "### W-n <name>" for each main user task. Each step is one line
     "- B-n: The user does X. The application shows Y. [code: src/a.py, src/b.ts]".
   - 4. Inputs and outputs, 5. Limits and errors: also "- B-n: ... [code: ...]" lines.
   - 6. Open questions: "- Q-n: ..." where the code is not clear. Never guess.
   - 7. Is this intended?: run factory-walkthrough --suspects <each code file>. For each file
     with a SUSPECT line (TODO, FIXME, HACK, XXX, a skipped test, a bug-fix commit), and for
     two similar cases with different handling, write "- S-n (B-k): <the sign>. Is this
     intended?". The report states these as questions, not as facts.
   - 8. Decisions for the user: "- D-n [category] (B-k): <the question>" for the edge cases. Each
     category needs a line: errors, empty input, rounding, limits, time zones, permissions
     ("(none): not in this app" when it does not apply).
   Describe what the code does, also when it looks wrong. Do not fix or judge it: the user does.
4. Run factory-walkthrough --check until it prints OK. Then run factory-walkthrough --show and
   give the user the path and these words: "Read each B-n line. Under a wrong one add:
   INCORRECT: should be <the intended behavior>. Under each S-n, D-n and Q-n add: ANSWER: yes,
   intended, or ANSWER: no, should be <...>, or DEFERRED: <reason>. Then say 'confirm
   walkthrough'." Stop. Do not continue without the user.
5. The user says "confirm walkthrough": run factory-walkthrough --show again, then
   factory-walkthrough --confirm --code <code>. OpenCode asks the user: their click is the
   confirmation. Never ask them to click "Always allow". It refuses an unanswered question.
   The INCORRECT marks and "ANSWER: no" answers become defects DEF-n, each with a fix request
   in .factory/docs/defects/DEF-n.md (a test for the intended behavior that fails until the
   fix lands). A defect is never a rule. Offer each one: /factory fix DEF-n.
6. Run factory-walkthrough --validate. It refuses a draft. A STALE warning means the code
   changed after the report: tell the user the two choices that it prints (a new draft, or they
   accept the report for HEAD with factory-walkthrough --accept-commit --code <code>).
7. Fill .factory/docs/walkthrough-validation.md. Put each rule in ONE category, in this order:
   Possible defect, not a rule (the rule matches a DEF-n: highest priority), Contradicts
   confirmed behavior, No support in the report, Consistent. Add "Candidate rules" and
   "Defects to fix". Run factory-walkthrough --check-validation until it prints PASS.
8. Second-model review: run factory-walkthrough --challenge. It names a read-only review agent
   of another model family than the inferring model. Start that subagent with a brief that
   starts with "RULE CHALLENGE" and holds the rules, the confirmed report, the defects and the
   deferred questions. Write each of its lines under "## Verdicts". Run factory-walkthrough
   --check-challenge until it prints PASS.
9. Report to the user: the counts; each DEFECT, REVIEW and DISPUTE line (only disputed rules, with
   the reason); the candidate rules; the fix requests. A rule change goes through the
   business-rules skill or factory-approve --brc and factory-run --apply-brc. factory-rules
   --check blocks the approval of a rule that is not Consistent (or code-only, user, spec or
   ticket evidence with no support), suspect (a deferred question), disputed without the user's
   dispute-answer:, or behind a code change since the report (needs-recheck).

Optional workflow verification map (version 4.7, user approval required):
After the user confirms the walkthrough, you may propose an optional .factory/workflows.json
file that maps confirmed workflows to existing test or drive commands. Never write or edit
.factory/workflows.json yourself; show the proposed JSON to the user so they can review and
save it. Schema: {"version": 1, "workflows": [{"id": "w1-id", "name": "Short name",
"paths": ["src/area/**"], "command": "pytest tests/e2e/test_area.py", "evidence": "Expected
outcome", "timeout_s": 60}]}. Validate with factory-workflows validate. The verifier runs
factory-workflows run only on the final task of a request (clean no-op when absent or 0 match).

Scope (version 4.3, the user: no scope creep): the walkthrough describes the app and records
defects; it fixes nothing and starts no request. A finding that is not a DEF-n of this
walkthrough and not part of the current request (for example a refactor idea or a missing
test) goes to factory-issue add --by factory-orchestrator --req <request or walkthrough> ...
(one file in .factory/issues/ of the main branch), not into this work.
