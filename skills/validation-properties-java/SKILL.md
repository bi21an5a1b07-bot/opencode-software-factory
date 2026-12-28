---
name: validation-properties-java
description: "Java and Kotlin validation property pair syntax using jetCheck and optional Jazzer fuzzing. Use together with validation-properties in Java or Kotlin repositories."
---

# Validation properties: Java and Kotlin (jetCheck)

- Tags: "// VAL <field> reject" and "// VAL <field> accept"
- Use the RuleProps.forAll helper from rule-properties-java (it takes a Predicate).
- Optional coverage-guided fuzzer: Jazzer.

```java
// VAL age reject
@Test void ageRejectsInvalid() {
    RuleProps.forAll(Generator.anyOf(Generator.constant(-1), Generator.constant(131),
        Generator.integers(-1000, -1), Generator.integers(131, 1000)), a -> !Age.isValid(a));
}
// VAL age accept
@Test void ageAcceptsValid() {
    RuleProps.forAll(Generator.integers(0, 130), Age::isValid);
}
```
