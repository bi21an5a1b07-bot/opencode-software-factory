---
name: validation-properties
description: "Write or check a validation property pair: for each input validator, a reject property (all invalid values are rejected) and an accept property (all valid values, including the exact limits, are accepted). Load the active validation-properties-<lang> skill in your catalog for language syntax. The builder loads it when the task has a Validation: line, the verifier in step 3."
---

# Validation properties (factory 4.5, Dec 16, 2026, t262u)

A validator is code that accepts or rejects external input: a validator function, a schema, a guard
clause on external input, a form or API field rule, or a parser of user data. A rule property
(rule-properties skill) exists only for an approved business rule. A validation property pair checks
each validator, also when it is not a business rule.

## The pair

For each validated field, write two properties:

- **Reject property.** Generate invalid values and check that the validator rejects every one:
  wrong types, values just past each limit (limit + 1, limit - 1), wrong formats, null or missing,
  empty strings where they are not allowed, very long strings, and bad encodings where relevant.
- **Accept property.** Generate valid values, including the exact limits (the minimum and the
  maximum), and check that the validator accepts every one.

The two together catch a validator that is too loose and one that is too strict. Test the public
interface of the validator. Do not copy the validator into the test.

Put the values just past each limit (limit - 1 and limit + 1) in the reject generator as constants.
A wide random range rarely gives exactly these values.

## Tag convention

Put a "VAL <field> reject" and "VAL <field> accept" comment tag on the line above each test
function (see the active validation-properties-<lang> skill in your catalog for comment syntax).

<field> is the name in the "Validation:" line of the task (for example age, email, user.name).
factory-rules --validation [TASK] finds the tags and prints "PAIR VAL <field>" or
"MISSING VAL <field> reject|accept". Exit 1 when a half is missing.

## Seeds and cases

Never fix a seed or a number of cases in a property. The runner sets them, as for rule properties.
Load the active validation-properties-<lang> skill in your catalog for examples and optional
coverage-guided fuzzing details.

## Optional coverage-guided fuzzing (parser code)

Off by default. Only the user opts in: ".factory/fuzz.txt" with the line "fuzz: on", or FACTORY_FUZZ=1.
Then gate full runs a short fuzz (default 20s for each target; "time: 20s" changes it) after the
tests stage. A crash is a FAIL with the path of the reproducer. A fuzzer finds crashes. It does
not show that a validation is correct: the pair does that. Never install a tool.
factory_setup.py --prereqs prints OPTIONAL lines.

## Steps

Builder:
1. Read the "Validation:" line of the task: the fields and their limits.
2. For each field, write the reject property and the accept property with the tags.
3. Run factory-rules --validation <T>. It must print a PAIR line for each field.
4. Break the validator in your head (move a limit by one): one half of the pair must fail.

Verifier:
1. When the task has a validation AC or a "Validation:" line, run factory-rules --validation <T>.
2. A MISSING line is a finding: severity medium; severity high when the validator guards a security
   boundary (authentication, authorization, a trust boundary, untrusted input to a parser or a query).
3. Read the two properties: the reject property must generate values just past each limit, and the
   accept property must include the exact limits.
4. Mutation: when the mutation stage ran (FACTORY_MUTATION=1), read its lines in the gate output. A
   mutant that changes a limit of the validator and survives shows that the pair does not catch the
   change: a finding (severity medium). When the mutation stage did not run, write under
   "Not verified": "mutation check of the validation pair: the mutation stage did not run".
