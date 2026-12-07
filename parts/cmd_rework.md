Read .factory/handoff/to-builder.md and .factory/handoff/from-verifier.md if they exist (context only; the task file wins).
Task $1 got the verdict CHANGES. Read .factory/tasks/$1.md and the
verdict below. Fix only the findings. Do not change tests to make them pass.
Before you edit, write in 2 lines or fewer why each finding happened (the root cause) and
fix that, not only the line that the finding names. If a first fix did not work, write the
"Premise:" line of the builder rules. Commit, then end with the HANDOFF block.

Last verdict note on this branch:
!`git log -1 --notes=factory --format=%N`
