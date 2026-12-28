# <TASK-ID>: <title>
Spec: <SPEC-ID>        Route: weak | strong        Merge danger: one-way | two-way
ACs: AC-1, AC-2
Type: feature | bug | refactor        Blast: yes | no
OWASP: <A01 to A10 (OWASP Top 10:2025) and LLM01 to LLM10 (OWASP Top 10 for LLM Applications 2026), comma separated> | none   (version 4.4)
Kind: behavior | test-infrastructure | configuration   (one kind only; the tests of the task's own behavior stay in the task)
Review-fix: round 1   (only the one fix task of a code review; delete this line otherwise)
Lane: small   (version 4.3: only the one task of a small-lane request, with "Spec: none (small lane)"; delete this line otherwise)
Builds on: <earlier task IDs of this spec whose work this task uses; that work is done and is not repeated> | none

## Answers
- (small lane only: the user's answers to the short grill, or "No questions."; delete this section otherwise)

## Steps (new work only)
1. <one step that no earlier task of this spec has done>
2. <the next step>

## Change
- Files: <path>, <path>   (5 files or fewer)
- Lines: about <n>   (changed lines including the tests: 150 to 250, 300 at most)
- Boundary: <only when the spec has more than 2 tasks, in each task after the first: the separate behavior that this task checks alone> | none
  Example: src/main/kotlin/com/acme/parser/Parser.kt, src/test/kotlin/com/acme/parser/ParserTest.kt
- Add or change: <exact signature>
  Example: fun parseFrame(buf: ByteArray): Result<Frame>
- Use: <existing helper, type or module>
- Build file change: none | <exact change> (the builder edits it when this task is about it)
- Docker or Helm file change: none | <exact change> (the builder edits it when this task is about it)
- Pin (refactor only): <the existing test or command whose result must stay the same>

## Tests
- Unit tests in: <path>
- New tests: <the names of the tests that this task adds or changes; never a test of an earlier task> | none
- Properties: <BR-n property name, only the new ones> | none
- Own test command: <one command that checks only this task; no other task of the spec uses it>
- Commands (pick the one for the stack):
  ./gradlew test --tests 'com.acme.parser.ParserTest'
  ./mvnw -Dtest=ParserTest test
  uv run pytest tests/test_parser.py
  npm run test -- parser
  cargo nextest run parser
  helm template charts/app -f charts/app/values.yaml
  kubeconform -strict -summary <rendered.yaml>

## Done when
- The commands above pass, factory-gate fast passes and factory-checks says OK.
- The HANDOFF block lists each AC above.

## Not in scope
- <what the builder must not touch>
- Never: kubectl, helm install/upgrade, docker push, publish or deploy.
