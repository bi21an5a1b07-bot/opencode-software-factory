---
description: "Turn on the software factory in this repo (run in the main or master worktree). /factory-init --check only checks."
agent: "factory-orchestrator"
---
The user ran /factory-init with these arguments: "$ARGUMENTS"

This is the one factory command that runs in a repo where the factory is not on.
1. If the arguments contain --check, run: factory-init --check
   Otherwise run: factory-init --main
   No other command. Never run factory-init --remove (the user runs that in their terminal).
2. Show the user the full output. factory-init refuses when this worktree is not on the
   default branch, when main and master are both missing or both present (the user
   decides), or when git tracks factory files. Explain the refusal in one line.
3. On "factory-init: OK": tell the user to quit OpenCode, then in their terminal run
   opencode service restart, then start opencode (or factory) in this folder, or in
   any worktree of this repo where factory-init ran. The repo config loads only at
   start, and it makes factory-orchestrator the default agent.
It is safe to run again: a second run changes nothing and repairs drift.
