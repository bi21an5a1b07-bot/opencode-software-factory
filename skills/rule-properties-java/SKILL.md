---
name: rule-properties-java
description: "Java and Kotlin rule property syntax and example using jetCheck, JUnit 5, Gradle, or Maven. Use together with rule-properties in Java or Kotlin repositories."
---

# Rule properties: Java and Kotlin (jetCheck + JUnit 5)

- Tag comment above the test function: "// BR-12 property"
- The runner sets the system properties factory.prop.seed and factory.prop.cases.
- One helper class for the project reads them:

```java
// src/test/java/.../RuleProps.java
@SuppressWarnings("deprecation")
static <T> void forAll(Generator<T> generator, Predicate<T> property) {
    PropertyChecker.customized()
        .withSeed(Long.getLong("factory.prop.seed", 4141L))
        .withIterationCount(Integer.getInteger("factory.prop.cases", 100))
        .forAll(generator, property);
}
```

A property uses the helper. A record gives the counterexample a readable name:

```java
record Discount(int price, int percent, int coupon) {}

// BR-2 property
@Test
void discountNeverMakesPriceNegative() {
    Generator<Discount> g = Generator.from(env -> new Discount(
        env.generate(Generator.integers(0, 10_000_000)),
        env.generate(Generator.integers(0, 100)),
        env.generate(Generator.integers(0, 10_000_000))));
    RuleProps.forAll(g, d -> Pricing.applyDiscount(d.price(), d.percent(), d.coupon()) >= 0);
}
```
