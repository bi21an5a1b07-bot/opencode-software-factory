---
name: factory-gate
description: Gate check in a factory repo. Use before a handoff, a commit or a verdict, and when a gate line says FAIL or WARN.
---

1. factory-gate fast after each change; factory-gate full before a handoff or a verdict.
2. FAIL stops the work. Fix the cause in product code; tests, test settings and
   rule files stay as they are. Done when the gate prints no FAIL line.
3. WARN lines go into the HANDOFF block or the verdict, under "Not verified" when a tool is missing.
4. Protected paths: run factory-protected to list them (GitLab CI and the paths
   in .factory/protected-paths.txt). Work that needs one of them ends in ESCALATE.
