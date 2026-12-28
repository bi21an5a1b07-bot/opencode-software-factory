# Coding standards: Rust

## Checks and commands
- Format and lint: cargo fmt --all --check ; cargo clippy --all-targets -- -D warnings
- Types and boundaries: cargo check ; cargo deny bans
- Full: cargo nextest run with .factory/nextest.toml as a tool config (flaky tests fail)
- Targeted test example: cargo nextest run parser
- Property-based tests: proptest.
- Full mutation: cargo mutants --in-diff <diff> (a surviving mutant in changed code is a finding)
- Full dependencies: cargo deny check
- Miri only when the crate has unsafe code: cargo +nightly miri test

## Build, config and suppression rules
- Build and dependency files: Cargo.toml, Cargo.lock, build.rs, .cargo/config.toml.
- Lint config files (Config: allowed <file> required): clippy.toml, rustfmt.toml, Cargo.toml lint sections.
- Suppressions blocked without task approval: #[allow(...)] on lint rules without approved Suppress tag, #[ignore] on tests.
- Agents never run cargo publish.

## Acceptance test location (only the verifier writes these)
- tests/acceptance/main.rs (cargo finds it as the test target "acceptance")

- Approved config task recommendation: configure [lints.clippy] reliability lints (unwrap_used, expect_used, panic, todo, unimplemented, dbg_macro) in Cargo.toml, with test allowances.
- Error handling: return Result or Option instead of calling unwrap, expect, or panic in non-test library code, and document any safety invariant on unsafe blocks.
