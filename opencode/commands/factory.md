---
description: "Talk to the orchestrator. One request runs on one Worktrunk branch; builders and verifiers run as OpenCode subagents."
agent: "factory-orchestrator"
---
$ARGUMENTS

Current request worktrees:
!`factory-status`

Claims of parallel requests (version 4.5; one OpenCode instance for each request):
!`factory-parallel list`
