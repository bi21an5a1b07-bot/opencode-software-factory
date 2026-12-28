---
name: test-behavior
description: "Judge if a test checks behavior or only the implementation. The factory verifier loads it in step 5 (weak tests)."
---

<!-- Adapted for OpenCode and the factory from the pstack skill "principle-test-behavior-not-implementation" (https://github.com/cursor/plugins/tree/main/pstack/skills/principle-test-behavior-not-implementation, commit cdc384e, Dec 8, 2026). Changed: shortened, written as a verifier check. MIT License, Copyright (c) 2026 Lauren Tan. Full text: ../LICENSE-pstack.txt -->

# Test behavior, not implementation (factory verifier, step 5)

A test is a claim about what users of the code can see through its interface: return
values, errors, state they can read back, and effects on outside systems. Private helpers,
the order of internal calls and intermediate data are implementation.

Judge each test of the builder with two imagined edits:
- Break the behavior (a wrong value, an effect skipped or done two times). If the test
  still passes, it proves nothing. Usual causes: a loose assertion, an expected value that
  the code under test computes, an assertion on data that the test built itself.
- Change the internals and keep each visible result. If the test fails, it is pinned to
  the implementation.

A good test catches the first edit and survives the second. Report the others as weak
tests (severity medium) with the edit that shows it. A good test drives the public
interface with a concrete input, takes the expected value from the AC, asserts the error
type that callers use (not the message), and pairs "this never happens" with a case where
it does.
