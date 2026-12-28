---
name: concurrency-load-rust
description: "Rust concurrency property guidance using loom or shuttle. Use together with concurrency-load in Rust repositories."
---

# Concurrency properties: Rust (loom or shuttle)

- loom (MIT) or shuttle (Apache-2.0).
- Both require their own synchronization primitives in the code under test.
