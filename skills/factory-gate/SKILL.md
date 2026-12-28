---
name: factory-gate
description: Gate check in a factory repo. Use before a handoff, a commit or a verdict, and when a gate line says FAIL or WARN.
---

1. Builder: factory-gate fast after each change and factory-checks before the handoff. Verifier: factory-gate full
   (one time for each task) and factory-checks before the verdict. Only the verifier may run factory-gate full: the
   permissions deny it to every other agent (Dec 15, 2026). Version 4.5: each check runs once for each code
   state; "reused PASS from <time>, state <hash>" is valid proof of that check on this state. factory-checks prints one line for each check (types, lint,
   format, boundaries, dead code); the full output is in .factory/checks/<name>.log.
2. FAIL stops the work. Fix the cause in product code; tests, test settings and
   rule files stay as they are. Done when the gate prints no FAIL line.
3. WARN lines go into the HANDOFF block or the verdict, under "Not verified" when a tool is missing.
4. Protected paths: only factory-planner, factory-builder, factory-builder-strong and
   factory-verifier run factory-protected to list them (GitLab CI and the paths in
   .factory/protected-paths.txt). factory-orchestrator and the review agents read
   .factory/protected-paths.txt with the read tool. Work that needs one of them ends in ESCALATE.
5. Parallel requests (version 4.5, t264u): other requests can run at the same time in other worktrees. A line
   "waiting for ..." or "load: waiting for the load run of another request" means that another request holds a shared
   lock (load test, sync, ship, notes). It is not a FAIL: wait for the command. The verdict note is written with
   factory-note add (never git notes add).
