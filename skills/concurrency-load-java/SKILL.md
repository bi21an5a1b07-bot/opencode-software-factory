---
name: concurrency-load-java
description: "Java and Kotlin concurrency property guidance using Lincheck and jetCheck. Use together with concurrency-load in Java or Kotlin repositories."
---

# Concurrency properties: Java and Kotlin (Lincheck)

- Lincheck (MPL-2.0, org.jetbrains.lincheck:lincheck), with the jetCheck rule property as before.
- Lincheck.runConcurrentTest(invocations, Runnable) explores the thread orders.
- Keep the shared object in a static or instance field: Lincheck can miss a race on an object that
  only a lambda captures.
