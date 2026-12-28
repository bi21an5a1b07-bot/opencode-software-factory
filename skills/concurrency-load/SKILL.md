---
name: concurrency-load
description: "Write a concurrency property (many operations at the same time, then the rule invariants) or run the load test (factory-load, .factory/load.txt). Load the active concurrency-load-<lang> skill in your catalog for language concurrency libraries. The factory builder loads it when a task touches shared state or a hot path; the verifier loads it in LOAD MODE and when the gate runs factory-load."
---

# Concurrency properties and load (factory 4.3)

Accuracy means that the software runs bug free in production under heavy user load. Two checks
find a rule that is true for one user but false for 50 users at the same time:

1. A concurrency property: a property test that runs operations in parallel, then checks the
   invariants of the rule. It is a rule property (the rule-properties skill): mark it
   "BR-n property" and factory-rules --properties counts and runs it. A pin test still cannot
   prove a rule.
2. A load test: factory-load runs the load tool of .factory/load.txt, checks the latency and
   error thresholds, then runs each "check: BR-n: ..." invariant command. Any breach fails.

## When

- Write a concurrency property when the rule is about shared state: a count, a balance, a
  stock, a unique name, a state change, a lock, a cache, a queue.
- The full gate runs factory-load when a changed path is a hot path (factory-load --needed).
  The small lane does not skip it. The fast gate never runs load.

## The invariants

State each one in the property and in the load check:
- No lost update: the start value plus the changes equals the end value.
- No double spend: a resource is never given two times (sold is never more than the stock).
- Linearizable results: each result is one that some serial order of the operations can give.
- No deadlock: each operation ends in a time limit (a timeout is a failure, not a skip).

## Language libraries

Load the active concurrency-load-<lang> skill from your catalog for the concurrency testing
library and thread/scheduler guidance of this repo.

## The load test

- Only the user edits .factory/load.txt (factory-load --help prints each key). You write the load
  script and the check commands in the repo when the task tells you to. A change to them is a
  full lane change.
- Each check command reads FACTORY_LOAD_URL, asks the app for its state, and exits 1 with one
  line that names the broken invariant.
- Exit codes: 0 PASS, 1 FAIL, 2 the setup file is wrong, 3 the tool is missing (it prints the
  install command), 4 ASK USER. On 2, 3 and 4 stop and give the user the output. Never
  install a tool, never edit load.txt, never lower a threshold to pass.
- Authenticated targets: load.txt names the variables (auth-env:). The user sets them. Never read,
  print, copy or store a token, key or certificate. The Chrome session is not for load.
- A remote target needs "remote: yes" from the user. Never point load at production.

## Verifier: LOAD MODE

The orchestrator starts the verifier in LOAD MODE on the tip of the request before review and
ship. Run factory-load in the request worktree. On PASS it writes .factory/load/pass.txt for
HEAD; factory-ship refuses without it. On FAIL write the breach lines in the verdict (FAIL), with
the path of .factory/load/last.log.
