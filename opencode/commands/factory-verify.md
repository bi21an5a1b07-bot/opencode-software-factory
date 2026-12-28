---
description: "Strong model verifies this SHA and records a verdict"
agent: "factory-verifier"
---
If the task file and handoff are already inlined below, do not spend a turn re-reading them.
Read .factory/handoff/to-verifier.md if it exists (context only; verify against .factory/tasks/$1.md).
Load the skills of your SKILLS list whose trigger is true, and each one that the "Skills:" line of the handoff names.
Verify task $1 on this branch. Do your steps 0 to 6 in order (also 4b and 5a when they apply).

SHA under test:
!`git rev-parse HEAD`
Base commit of this task (version 4.3: the approved head of the earlier task; review only the diff from here to HEAD; earlier tasks are done and verified):
!`cat .factory/TASK_START`
Changed files in this task (from the base commit):
!`git diff --stat "$(cat .factory/TASK_START)"..HEAD`
Changed files in the whole request (from .factory/BASE; context for a failing regression test only, not for review):
!`git diff --stat "$(cat .factory/BASE)"...HEAD`
