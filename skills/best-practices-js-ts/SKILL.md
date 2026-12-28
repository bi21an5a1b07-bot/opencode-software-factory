---
name: best-practices-js-ts
description: "Idiomatic JavaScript and TypeScript best practices, design patterns, and anti-patterns. Use when you write, verify, or review JS or TS code."
---

# Best practices and design patterns: JavaScript and TypeScript

## Idiomatic best practices
- Keep `strict` on. Do not turn off `noImplicitAny`, `strictNullChecks`, or `useUnknownInCatchVariables`.
- Consider `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes` for new strict projects.
- Throw only `Error` objects or subclasses. Never throw a string or a number.
- Catch as `unknown`. Narrow with `instanceof Error` before you read `.message`.
- Narrow unions with `typeof`, `===`, `in`, and `instanceof`. Check for `null` when `typeof` gives `"object"`.
- Declare locals with `const` by default and `let` only when reassigned. Mark fields that never change `readonly`.
- Use ECMAScript modules (`import` and `export`). Do not use TypeScript `namespace` in application code.
- Use named exports, so that each import has one canonical name.
- Release disposable resources with `using`, and asynchronous resources with `await using`, when the runtime and `lib` setting support them.
- Run independent asynchronous work with `Promise.all`. Use `Promise.allSettled` when every result is needed.
- Cancel work with `AbortController` and pass `signal` to abortable functions such as `fetch`.
- Use generics to keep the relation between input and output types. Constrain a type parameter when the code uses its members.
- Use `readonly` arrays and `Readonly<T>` for inputs that a function must not change.
- Keep modules small and focused. Export only the public surface, and do not re-export internals.
- Use `Promise` chains or `async` and `await` consistently in one function. Always handle or return a promise.

## Appropriate use of design patterns
- Use functions, closures, and object literals instead of Strategy or Command classes.
- Model variants as discriminated unions with a shared tag field such as `kind`.
- Switch on the tag and assign the value to `never` in the `default` branch, so a new variant fails compilation.
- Use discriminated unions and an exhaustive `switch` instead of Visitor or class-based State.
- Use structural types for contracts. `implements` only checks a class and does not type its method parameters.
- Compose behavior with functions and composition. Use mixins only when the project already uses them.
- Export small named functions from modules as test seams. Tests import the public surface.
- Pass dependencies as function parameters or constructor parameters instead of module-level mutable state.
- Put a side effect (network, clock, storage) behind a small function parameter, so tests pass a fake.
- Use `as const` for literal values that must keep their narrow literal types.
- Prefer function declarations for named functions, and arrow functions for callbacks.

## Pattern anti-patterns to avoid
- No `any` to silence the checker. Use `unknown` and narrow it.
- No `as Type` or `!` without a runtime check or a comment that proves it.
- No `@ts-ignore` or `eslint-disable` to hide a type error.
- No classes that only hold static methods for namespacing. Use module scope and named exports.
- No deep class hierarchies that wrap plain data or static helpers. Prefer functions and data.
- No Singleton modules with mutable state.
- No Factory or Repository layer without a second implementation or a test seam that needs it.
- No generic type parameter that the function does not use in its result, and no unconstrained type parameter whose members the code assumes.
- No default exports in shared libraries, because each importer can choose a different name.
- No type assertions on object literals to hide missing or wrong properties. Annotate the variable instead.
- No shared mutable module state that tests must reset.
