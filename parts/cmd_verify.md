Read .factory/handoff/to-verifier.md if it exists (context only; verify against .factory/tasks/$1.md).
Verify task $1 on this branch. Do your steps 0 to 6 in order (also 4b and 5a when they apply).

SHA under test:
!`git rev-parse HEAD`
Changed files in this task (from .factory/TASK_START):
!`git diff --stat "$(cat .factory/TASK_START)"..HEAD`
Changed files in the whole request (from .factory/BASE):
!`git diff --stat "$(cat .factory/BASE)"...HEAD`
