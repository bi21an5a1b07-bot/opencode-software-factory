---
description: "Run factory-verifier standalone without tasks, notes, or factory handoffs"
agent: "factory-verifier"
---
STANDALONE MODE (explicit user command /factory-verify-standalone).
Follow the STANDALONE MODE section of your instructions.

1. Run `factory-standalone check --role verifier` first. If it exits non-zero (for example, active factory pipeline state), print its message and stop.
2. Verify the changes in the computed scope (commits from Base to Head plus working tree changes) against the user's requirements or build result:
   $ARGUMENTS
3. Run `factory-integrity`, `factory-checks`, and `factory-gate full` in fail-fast order. If the check prints "BaseConfigured: no", run `factory-standalone exec` before each of these three commands instead. If all machine checks pass, review the diff against standards and requirements yourself. Start no subagent (not `factory-reviewer`, not `review-*`). This overrides the general reviewer steps elsewhere in your instructions.
4. Do NOT edit or commit any file. Do NOT run `factory-note`. Do NOT create any task, todo, claim, ticket, git note, handoff file, request branch, or worktree. Do NOT hand off to the orchestrator, planner, reviewer, or ship process.
5. Run `factory-standalone report-template --role verifier` and return the verdict and findings directly to the user.
