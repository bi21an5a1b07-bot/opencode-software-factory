---
name: best-practices-rust
description: "Idiomatic Rust best practices, design patterns, and anti-patterns. Use when you write, verify, or review Rust code."
---

# Best practices and design patterns: Rust

## Idiomatic best practices
- Return `Result<T, E>` for failures that the caller can handle.
- Use `panic!` only for a broken contract or invariant. Use `expect("reason")` when the error is impossible.
- Use `unwrap` and `expect` freely in tests and examples, not in library code paths.
- In libraries, define typed errors. `thiserror` derives the `Error` implementation.
- In applications, use `anyhow::Result` with `.context(...)` to add meaning to errors.
- Make public error types implement `std::error::Error`, `Send`, and `Sync`. Write messages in lowercase without final punctuation.
- Let ownership and `Drop` release resources at the end of the scope.
- Borrow (`&T`) when the function only reads. Take ownership (`T`) when the function keeps the value.
- Keep struct fields private. Keep module items private unless they are part of the interface.
- Put the module tree in `src/lib.rs`. Keep `src/main.rs` a thin caller of the library.
- Use `Arc<Mutex<T>>` or channels to share data between threads. Use `Rc` only on one thread.
- Do not implement `Send` or `Sync` by hand.
- Keep `unsafe` in the smallest module that upholds the invariant, behind a safe interface.
- Accept `impl IntoIterator` or a generic bound instead of `&Vec<T>` when the function only iterates.
- Use `?` to propagate errors. Add context at the layer that knows what the operation means.
- Prefer iterators and `match` over index loops and manual flags.

## Appropriate use of design patterns
- Use a newtype (`struct Miles(f64)`) to add validation or to separate units. Use custom types instead of `bool` flags.
- Use the builder pattern for many optional parameters. Prefer a non-consuming builder (`&mut self`) when possible.
- Encode states as distinct types (typestate), so that invalid transitions do not compile.
- Use RAII guards: acquire in the constructor, release in `Drop`, and give access only through the guard.
- Use a trait or a closure for Strategy. A closure is enough for one operation.
- Use an enum with `match` instead of Visitor for a closed set of node types. Use a Visitor trait when algorithms must stay outside a large tree.
- Seal a trait with a private supertrait when downstream crates must not implement it.
- Use traits as test seams: generic bounds (`T: Clock`) or object-safe trait objects (`dyn Clock`) to inject fakes.
- Implement common traits (`Debug`, `Clone`, `PartialEq`) where they make sense. Convert with `From`.
- Keep a trait object-safe when the design uses `dyn Trait`. Mark generic methods `where Self: Sized` to exclude them from the object.
- Use enums with data (`enum Shape { Circle(f64), Rect(f64, f64) }`) as algebraic data types for a closed set of cases.

## Pattern anti-patterns to avoid
- No `clone()` only to satisfy the borrow checker. Change the ownership or the borrow instead.
- No `unwrap()` in library code on input that can fail.
- No scattered `unsafe` blocks.
- No object-oriented State with `Box<dyn State>` when distinct types can make illegal states impossible.
- No trait bounds on struct definitions that the derived implementations do not need.
- No premature traits or generics. Add a trait when there are two or more implementations or a test seam needs it.
- No emulation of inheritance through deep trait hierarchies.
- No `&T` parameter that the function then clones to keep, and no owned `T` that the function only reads and drops.
- No `()` as the error type of a public `Result`.
- No `String` error type in a library when callers must match on the error kind.
- No `Rc<RefCell<T>>` graphs to imitate shared mutable objects. Restructure ownership first.
