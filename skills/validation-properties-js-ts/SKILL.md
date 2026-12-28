---
name: validation-properties-js-ts
description: "JavaScript and TypeScript validation property pair syntax using fast-check and optional Jazzer.js fuzzing. Use together with validation-properties in JS/TS repositories."
---

# Validation properties: JavaScript and TypeScript (fast-check)

- Tags: "// VAL <field> reject" and "// VAL <field> accept"
- Optional coverage-guided fuzzer: Jazzer.js.

```ts
import fc from 'fast-check';
fc.configureGlobal({ seed: Number(process.env.FACTORY_PROP_SEED ?? 4141), numRuns: Number(process.env.FACTORY_PROP_CASES ?? 100) });
const invalidAge = fc.oneof(fc.constant(-1), fc.constant(131), fc.integer({ max: -1 }), fc.integer({ min: 131 }), fc.string(), fc.constant(null));
// VAL age reject
test('age rejects invalid values', () => { fc.assert(fc.property(invalidAge, (a) => !isValidAge(a))); });
// VAL age accept
test('age accepts valid values', () => { fc.assert(fc.property(fc.integer({ min: 0, max: 130 }), (a) => isValidAge(a))); });
```
