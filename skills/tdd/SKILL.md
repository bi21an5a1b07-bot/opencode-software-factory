---
name: tdd
description: "Fix a bug with a regression test that fails before the fix and passes after it. The factory builder loads it for a task with Type: bug, when the task names a cheap local test target."
---

<!-- Adapted for OpenCode and the factory from the pstack skill "tdd" (https://github.com/cursor/plugins/tree/main/pstack/skills/tdd, commit cdc384e, Dec 8, 2026). Changed: shortened; the report goes into the factory HANDOFF block. MIT License, Copyright (c) 2026 Lauren Tan. Full text: ../LICENSE-pstack.txt -->

# TDD bug fix (factory builder, Type: bug)

1. Understand the bug: intended behavior, current behavior, the code path, the smallest
   input that shows it (AC-1 of the task).
2. Choose the narrowest check that already exists for that code path (unit, component or
   integration test). Do not build a new test harness for a small fix.
3. Write the failing test first. It states the intended behavior, not the current code.
4. Run it before the fix. It must fail for the reason of the bug. If it passes, or fails
   for another reason, fix the test first.
5. Make the smallest code change that gives the intended behavior.
6. Run the test again: it passes. Then run the task's test commands.

No practical test (it needs wide setup, mocks of everything, slow infrastructure or
production state): use the closest command that shows the bug, and say why in the HANDOFF.
No new test is better than a bad test (one that tests mocks or the current
implementation, or depends on timing). Never change a test to match wrong code, and never
weaken an assertion.

HANDOFF, line Ran: the test, its failing output before the fix, and the passing run after.
