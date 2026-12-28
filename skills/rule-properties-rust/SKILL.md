---
name: rule-properties-rust
description: "Rust rule property syntax and example using proptest and cargo test. Use together with rule-properties in Rust repositories."
---

# Rule properties: Rust (proptest)

- Tag comment above the test function: "// BR-12 property"
- The runner sets PROPTEST_CASES and PROPTEST_RNG_SEED.

```rust
proptest! {
    // BR-2 property
    #[test]
    fn discount_never_makes_price_negative(p in 0i64..10_000_000, pct in 0i64..=100, c in 0i64..10_000_000) {
        prop_assert!(apply_discount(p, pct, c).unwrap() >= 0);
    }
}
```
