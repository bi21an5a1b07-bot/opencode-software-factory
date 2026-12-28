---
description: "Strong model resolves the conflicts of a factory-sync merge (builder rules)"
agent: "factory-builder-strong"
---
Task $1: factory-sync merged the merge request target (the upstream of the base
branch) into this request worktree and git stopped
on conflicts. You resolve them. Load the resolving-merge-conflicts skill (and factory-gate before the
gate run) and follow
it, with these factory limits:
- The target is in .factory/BASE. Read the history of both sides with git log and
  git show. The task files in .factory/tasks/ (the last one is $1) are the goal of
  this merge.
- Protected files (GitLab CI, .gitlab/, the files that factory-protected lists): never
  edit them. factory-sync already took the target's version. If one is still
  in conflict, stop and write ESCALATE.
- Never run git merge --abort, git checkout --ours/--theirs, rebase, reset or stash.
  Edit the conflicted files, then git add each file.
- Run factory-gate fast. Fix what the merge broke, inside the scope of the tasks only.
- Finish with: git commit --no-edit (the pre-commit hook runs the gate).
- Done when git status shows no merge in progress. If a conflict needs a product
  decision, stop and write ESCALATE with the file, both intents and the choice.
End with the HANDOFF block and the line "Resolved: yes" or "Resolved: no".

Conflicted files now:
!`git diff --name-only --diff-filter=U`
