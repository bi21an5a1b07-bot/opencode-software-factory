# Repo notes for the factory (.factory/notes.md, not in git)
Keep this file under 60 lines. It is a map, not a manual. The user or the planner
updates it. Each request worktree gets a copy when factory-run runs factory-init.

## Stack
<list the stacks that this repo uses, for example Kotlin (Gradle), Helm>

## Build, run and test
- <for example ./gradlew test>

## Layout
- <for example src/main/kotlin/com/acme/...: service code>

## Smoke (one command that shows the real artifact works)
<one command that the verifier may run, for example a test-runner command that starts
the app or renders the chart, or "none". The verifier runs it once, on the last task of a
request. A command that is not a test runner or lint tool asks the user first.>

## Repo AGENTS.md
<none | "tracked AGENTS.md exists": list each line that conflicts with the factory
rules, for example "push when done" or other test commands>
