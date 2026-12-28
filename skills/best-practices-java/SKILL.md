---
name: best-practices-java
description: "Idiomatic Java and Kotlin best practices, design patterns, and anti-patterns. Use when you write, verify, or review Java or Kotlin code."
---

# Best practices and design patterns: Java and Kotlin

## Idiomatic best practices: Java
- Model immutable data as `record` types. Validate and normalize in a compact constructor.
- Declare a type `sealed` with `permits` when the set of subtypes is part of the contract.
- Use pattern `switch` on sealed types and records, so the compiler checks that all cases are covered.
- Return `Optional<T>` only from a method that can have no result. Use `orElseThrow`, not `get()`.
- Return an empty collection or array instead of `null`.
- Close `AutoCloseable` resources with try-with-resources, not `try-finally`.
- Run blocking, request-scoped work on virtual threads, one virtual thread per task.
- Use `StructuredTaskScope` for related subtasks only when the project enables preview features.
- Minimize mutability. Make classes and members as private as possible.
- Check parameters for validity at the boundary. Make defensive copies of mutable inputs and outputs.
- Use exceptions only for exceptional conditions. Do not ignore a caught exception.
- Synchronize access to shared mutable data. Prefer concurrency utilities to `wait` and `notify`.

## Idiomatic best practices: Kotlin
- Declare locals and properties as `val` unless the code reassigns them.
- Expose read-only collection types (`List`, `Set`, `Map`) and create them with `listOf` and `setOf`.
- Encode nullability in the type (`String` or `String?`). Use `?.`, `?:`, and `requireNotNull`.
- Use `require` for arguments, `check` for state, and `error` for impossible branches.
- Release `Closeable` resources with the `use` function.
- Start coroutines only inside a `CoroutineScope`. Use `coroutineScope` so that the parent waits for its children and cancellation flows down.
- Declare the Kotlin type of a public declaration that gets a Java platform type.
- For libraries, write visibility modifiers and return types on public members.
- Keep a mutable backing property private with the `_` prefix and expose a read-only view.

## Appropriate use of design patterns
- Use sealed interfaces with `record` (Java) or `data class` and `data object` (Kotlin) subtypes, plus an exhaustive `switch` or `when`, instead of Visitor or State classes for a closed set of cases.
- Use lambdas and method references instead of single-method Strategy or Command classes. Prefer the standard functional interfaces.
- Prefer composition over inheritance. Design and document a class for inheritance, or make it `final`.
- Prefer interfaces to abstract classes.
- In Kotlin, use delegation (`class D(b: B) : B by b`) instead of inheritance for reuse.
- In Kotlin, use a top-level factory function named after the type when it only replaces a constructor.
- Consider a static factory method instead of a constructor. Consider a builder for many constructor parameters.
- Inject collaborators through the constructor or through function parameters. A dependency injection framework is not required.
- In Kotlin, use `object` only for a true single value, such as a sealed variant.

## Pattern anti-patterns to avoid
- Do not pool virtual threads.
- Do not use `Optional` as a field, a parameter, or a map key.
- Do not write record accessors that silently change the stored value.
- Do not build deep inheritance hierarchies for reuse.
- Do not use a Singleton for shared state. Pass one instance in through the constructor.
- Do not add interface and implementation pairs, or Factory and Repository layers, without a second implementation or a test seam that needs them.
- Do not add checked exceptions that callers cannot recover from.
- In Kotlin, do not use `!!` unless you can prove the value is not null.
- In Kotlin, do not start unstructured coroutines outside a scope, and do not name types `Manager` or `Wrapper`.
