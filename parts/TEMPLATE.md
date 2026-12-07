# <TASK-ID>: <title>
Spec: <SPEC-ID>        Route: weak | strong        Merge danger: one-way | two-way
ACs: AC-1, AC-2
Type: feature | bug | refactor        Blast: yes | no
Review-fix: round 1   (only the one fix task of a code review; delete this line otherwise)

## Change
- Files: <path>, <path>   (3 files or fewer)
  Example: src/main/kotlin/com/acme/parser/Parser.kt, src/test/kotlin/com/acme/parser/ParserTest.kt
- Add or change: <exact signature>
  Example: fun parseFrame(buf: ByteArray): Result<Frame>
- Use: <existing helper, type or module>
- Build file or Dockerfile change: none | <exact change> (the user approves it)
- Pin (refactor only): <the existing test or command whose result must stay the same>

## Tests
- Unit tests in: <path>
- Commands (pick the one for the stack):
  ./gradlew test --tests 'com.acme.parser.ParserTest'
  ./mvnw -Dtest=ParserTest test
  uv run pytest tests/test_parser.py
  npm run test -- parser
  cargo nextest run parser
  helm template charts/app -f charts/app/values.yaml | kubeconform -strict -summary -

## Done when
- The commands above pass and factory-gate fast passes.
- The HANDOFF block lists each AC above.

## Not in scope
- <what the builder must not touch>
- Never: kubectl, helm install/upgrade, docker push, publish or deploy.
