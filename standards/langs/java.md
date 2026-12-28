# Coding standards: Java and Kotlin (Gradle or Maven)

## Checks and commands
- Fast: Spotless / ktlint / detekt / Checkstyle / PMD when the build has them, then compile main and test code.
- Full: ./gradlew build  or  ./mvnw verify  (unit tests with Surefire, integration tests with Failsafe).
- Targeted test examples: ./gradlew test --tests 'com.acme.ParserTest'  or  ./mvnw -Dtest=ParserTest test
- Property-based tests: jetCheck.
- Optional, FACTORY_MUTATION=1: PIT (Gradle plugin info.solidsoft.pitest, or pitest-maven).
  Scope PIT to the changed classes with targetClasses for big repos.
- Disabled tests (@Disabled, @Ignore, assume*, Kotest x-prefixes, "!" names, enabled = false) are blocked.

## Build, config and suppression rules
- Build and wrapper files: pom.xml, build.gradle, build.gradle.kts, settings.gradle, settings.gradle.kts, gradlew, mvnw.
- Lint config files (Config: allowed <file> required): detekt, PMD and Checkstyle rule files, pom.xml, build.gradle.
- Suppressions blocked without task approval: NOPMD, @SuppressWarnings for lint rules without approved Suppress tag.
- A build plugin that Gradle or Maven downloads is a project dependency, not a system tool install.
- Agents never run gradle publish, mvn deploy, or jib.

## Acceptance test locations (only the verifier writes these)
- Gradle: src/acceptanceTest/ (a JVM test suite named acceptanceTest)
- Maven: src/test/java/<package>/acceptance/ (or src/test/kotlin/<package>/acceptance/)

- In Maven, factory-gate detects spotless-maven-plugin, detekt-maven-plugin, and ktlint-maven-plugin, and runs spotless:check, detekt:check, and ktlint:check in full mode when not bound to verify.
- Keep detekt on the stable 1.23.8 line until detekt 2.0.0 is stable. Keep jetCheck for JVM property-based tests (do not add jqwik 1.10.1 or newer).
- Approved config task recommendation: enable compiler warnings as errors (Java javac -Xlint:all -Werror; Kotlin compilerOptions allWarningsAsErrors).
- Error handling (Java): no empty catch blocks, no silent catch of Exception or Throwable without a documented reason, and use try-with-resources for all Closeable resources.
- Error handling (Kotlin): avoid the !! non-null assertion operator, check Java platform types for null, do not swallow CancellationException, and run coroutine tests with runTest.
