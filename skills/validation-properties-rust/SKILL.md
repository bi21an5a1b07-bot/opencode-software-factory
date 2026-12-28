---
name: validation-properties-rust
description: "Rust validation property pair syntax using proptest and optional cargo-fuzz. Use together with validation-properties in Rust repositories."
---

# Validation properties: Rust (proptest)

- Tags: "// VAL <field> reject" and "// VAL <field> accept"
- Optional coverage-guided fuzzer: cargo-fuzz.

```rust
proptest! {
    // VAL age reject
    #[test]
    fn age_rejects_invalid(a in prop_oneof![Just(-1i64), Just(131i64), -1000i64..0, 131i64..1000]) { prop_assert!(!is_valid_age(a)); }
    // VAL age accept
    #[test]
    fn age_accepts_valid(a in 0i64..=130) { prop_assert!(is_valid_age(a)); }
}
```
