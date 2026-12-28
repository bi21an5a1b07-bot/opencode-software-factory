---
name: rule-properties
description: "Write or check a rule property: a property-based test that states one business rule as a fact for many random inputs. Load the active rule-properties-<lang> skill in your catalog for language syntax. The factory builder loads it in step 2, the verifier in step 3, and the business-rules skill in step 4."
---

# Rule properties (factory 4.1)

A rule property is a test that states one approved rule of business-rules/RULES.md as a
fact that must be true for each random input. It is not a unit test with examples. The
library shrinks a failure to a small counterexample. factory-rules --properties runs only
the properties of approved rules and prints one PASS, FAIL, WARN or SKIP line for each rule.

## How a property names its rule

- Put a "BR-n property" tag comment on the line above the test function (see the active
  rule-properties-<lang> skill in your catalog for the exact comment syntax and seed helper).
- The runner finds tagged properties. A rule block can also list them:
  "properties: FILE::NAME, FILE::NAME" (split on commas). Factory agents cannot edit
  business-rules/, so they use the tag only.
- Write the rule as a fact about the public interface: "for all X, the total after send
  equals the total before send". Generate the inputs that can break it (negative amounts,
  zero, large values, empty lists). Do not copy the production calculation into the test.
- Never fix a seed or a number of cases in a property. The runner sets them.

## Language syntax and examples

Load the active rule-properties-<lang> skill from your catalog for the property library,
seed/case configuration, and code example of this repo.

## Concurrency properties (factory 4.3)

A rule about shared state needs a property that runs operations at the same time (no lost
update, no double spend, no deadlock). Load the concurrency-load skill to write one.

## Steps

1. factory-rules --for <the paths of the task>: the rules that the change touches.
2. For each approved rule that can be a fact about inputs (limits, totals, states, order,
   round trips), write or update one property in the test folder of the repo. A rule
   about a document, a person or a process gets no property: write "Properties: none
   (reason)" in the handoff.
3. Run factory-rules --properties --rule BR-n. Then break the rule in your head: the
   property must fail for that break. A FAIL line gives the counterexample and the replay
   command (the same seed gives the same failure).
4. The library is missing: factory-rules --properties --libs prints the install command.
   Never install it. Write it in the handoff for the user.

The verifier: run factory-rules --properties --deep (1000 cases). Each FAIL line is a
finding (severity high) with the counterexample and the replay command. Each touched
approved rule with a WARN "no property" and no reason in the handoff is a finding
(severity medium).
