# Failure patterns
Add 1 to Count each time a pattern occurs. At Count 3 (2 when it came back after a
fix), /factory-retro proposes an enforced check. Record the check in the last column when it is in place.

| ID | Pattern | Count | First seen | Last seen | Enforced by |
|----|---------|-------|------------|-----------|-------------|
| P-001 | Builder edits a file that the task does not name | 0 | | | |
| P-002 | Builder weakens an assertion to pass | 0 | | | factory-integrity |
| P-003 | Task too big for the builder (escalated; over 250 lines or mixed kinds) | 0 | | | planner rule |
| P-004 | Agent tries a command against a cluster, a registry or a cloud account | 0 | | | factory.jsonc policies |
| P-005 | Builder changes a build file or a Docker or Helm file that the task does not name | 0 | | | builder ask rules |
| P-006 | Builder or verifier hits a missing gate tool (WARN) | 0 | | | required-tools.txt |

# Rule table
One row for each rule that has failed twice. "Enforced by" names the check that makes
the failure impossible (a lint, a type, a factory-integrity rule, a permission). "text
only" means that a prompt line is the only guard, and the rule can fail again.

| Rule | Failed (count) | Enforced by |
|------|----------------|-------------|
