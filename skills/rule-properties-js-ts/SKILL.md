---
name: rule-properties-js-ts
description: "JavaScript and TypeScript rule property syntax and example using fast-check with Vitest or Jest. Use together with rule-properties in JS/TS repositories."
---

# Rule properties: JavaScript and TypeScript (fast-check)

- Tag comment above the test function: "// BR-12 property"
- One line in each file reads FACTORY_PROP_SEED and FACTORY_PROP_CASES:

```ts
import fc from 'fast-check';
fc.configureGlobal({ seed: Number(process.env.FACTORY_PROP_SEED ?? 4141), numRuns: Number(process.env.FACTORY_PROP_CASES ?? 100) });
// BR-2 property
test('discount never makes a price negative', () => {
  fc.assert(fc.property(
    fc.integer({ min: 0, max: 1e7 }),
    fc.integer({ min: 0, max: 100 }),
    fc.integer({ min: 0, max: 1e7 }),
    (p, pct, c) => applyDiscount(p, pct, c) >= 0));
});
```
