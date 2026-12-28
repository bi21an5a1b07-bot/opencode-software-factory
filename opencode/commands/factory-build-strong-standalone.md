---
description: "Run factory-builder-strong standalone without creating or needing a factory task"
agent: "factory-builder-strong"
---
STANDALONE MODE (explicit user command /factory-build-strong-standalone).
Follow the STANDALONE MODE section of your instructions.

1. Run `factory-standalone check --role builder` first. If it exits non-zero (for example, active factory pipeline state), print its message and stop.
2. Implement the user's request or the plan from this conversation:
   $ARGUMENTS
3. Do NOT create or require any file under `.factory/tasks/`, `.factory/specs/`, `.factory/handoff/`, `.factory/issues/`, `.factory/claims/`, or `.factory/requests/`. Do NOT create a branch or worktree.
4. Run `factory-gate fast`, relevant tests, and `factory-checks`. Never run `factory-gate full`.
   If the check prints "BaseConfigured: no", run `factory-standalone exec factory-gate fast` and `factory-standalone exec factory-checks` instead of the plain commands.
5. Run `factory-standalone report-template --role builder` and return the completed standalone build result directly to the user. Start no subagent and hand off to no other factory agent.
