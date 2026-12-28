---
name: best-practices-go
description: "Idiomatic Go best practices, design patterns, and anti-patterns. Use when you write, verify, or review Go code."
---

# Best practices and design patterns: Go

## Idiomatic best practices
- Check every returned error. Handle it, return it, or panic only in a truly exceptional case.
- Handle the error first and return, so the success path stays at the left margin.
- Write error strings in lowercase without final punctuation.
- Wrap an error with `fmt.Errorf("...: %w", err)` only when callers must see the cause. Inspect wrapped errors with `errors.Is` and `errors.As`.
- Return errors for expected failures. Do not panic in request paths. Call `log.Fatal` or `os.Exit` only in `main`.
- Pass `context.Context` as the first parameter of request-scoped functions. Do not store it in a struct.
- Derive child contexts with `WithCancel` or `WithTimeout`, and call `defer cancel()`.
- Run a group of related subtasks with `errgroup.WithContext`, `g.Go`, and `g.Wait`. Do not reuse a group.
- Call `defer` for `Close` and `Unlock` directly after the acquire.
- Define an interface in the package that uses it. Return concrete types.
- Name one-method interfaces with an `-er` suffix, such as `Reader`.
- Keep package names short, lowercase, and singular. Do not use `util`, `common`, or `helper`.
- Use short receiver names. Do not use `this` or `self`. Do not mix pointer and value receivers on one type.
- Copy slices and maps at boundaries when the other side can change them.
- Prefer a nil slice to an empty slice. Do not treat nil and empty slices differently.
- Give each goroutine a known exit. Prefer synchronous functions, and wait for goroutines to finish.
- Size channels at 0 or 1 unless a measurement shows a need for more.
- Inject dependencies as parameters instead of changing package-level variables.
- Pass small values by value. Do not pass pointers such as `*string` only to avoid a copy.
- Use the smallest mechanism that works: a language construct, then the standard library, then another library.

## Appropriate use of design patterns
- Use functions and small interfaces defined by the consumer instead of Strategy or Command types.
- Pass behavior as a function parameter when one operation varies, such as a comparator or a handler.
- Use struct or interface embedding for composition. Do not embed a type in a public struct when that leaks the inner methods.
- Use functional options for a constructor with many optional parameters that can grow later.
- Use `context` with `errgroup` as structured concurrency: one parent, nested children, shared cancellation.
- Use sentinel errors (`var ErrNotFound = errors.New(...)`) or custom error types when callers must match the error.
- Use a small consumer-side interface as a test seam. Do not define an interface on the producer side only for mocks.
- Use table-driven tests for repeated cases.
- Rely on useful zero values, such as `sync.Mutex` and `bytes.Buffer`, instead of adding constructors.

## Pattern anti-patterns to avoid
- No producer-side interfaces created before a real consumer exists.
- No pointers to interfaces, such as `*io.Reader`.
- No `%w` wrapping that makes an internal error, such as `sql.ErrNoRows`, part of the public contract.
- No mutable globals and no goroutines started from `init()`.
- No fire-and-forget goroutines.
- No generic Repository, Factory, or Service layers when a function, a concrete struct, or a small interface is enough.
- No `Get` prefix on simple accessors.
- No package-level Singleton. Pass the dependency in.
- No premature generics. Add a type parameter only when the same code serves more than one type.
