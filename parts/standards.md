# Coding standards and factory floor
factory-gate runs this floor. Only the user changes this file (~/factory-kit/standards/).
factory-gate finds each stack by its files and uses the repo's own wrappers first
(./gradlew, ./mvnw, package.json scripts, uv or poetry).
A missing tool is a WARN. A tool in .factory/required-tools.txt is a FAIL when missing.

## All stacks
- Each new behavior has a test that names its AC.
- Surgical changes: each changed line traces to an AC of the task. No refactor, reformatting, comment edit, new feature, setting or abstraction that no AC asks for. Remove only the dead code that the change itself made.
- Comments give a reason that the code cannot show (why, a trap, a limit, a link to an outside rule). A comment that says what the next line does, what changed or which task asked for it is a violation: that text belongs in the commit message and the HANDOFF. The comment style of the file stays.
- Never delete, skip, disable or weaken a test, an assertion or a coverage threshold.
- Never change test config (which tests run, excludes, retries, thresholds) on a task branch.
- No new lint suppressions without a reason comment and a line in the HANDOFF.
- No secrets, tokens, kubeconfigs or customer data in code, tests, fixtures, values or logs.

## Java and Kotlin (Gradle or Maven)
- fast: Spotless / ktlint / detekt when the build has them, then compile main and test code.
- full: ./gradlew build  or  ./mvnw verify  (unit tests with Surefire, integration tests with Failsafe).
- Optional, FACTORY_MUTATION=1: PIT (Gradle plugin info.solidsoft.pitest, or pitest-maven).
  Scope PIT to the changed classes with targetClasses for big repos.
- Disabled tests (@Disabled, @Ignore, assume*, Kotest x-prefixes, "!" names, enabled = false) are blocked.

## Python
- ruff check . ; ruff format --check . (when the repo configures ruff)
- mypy or pyright, whichever the repo configures.
- full: pytest -q. Coverage threshold: [tool.coverage.report] fail_under. Do not lower it.
- Optional, FACTORY_MUTATION=1: mutmut run (needs [tool.mutmut]).
- Commands run through uv run or poetry run when the repo has uv.lock or poetry.lock.

## JavaScript and TypeScript
- The package.json scripts first: lint, typecheck (or type-check), test.
- If there is no script: node_modules/.bin/eslint . and node_modules/.bin/tsc --noEmit.
- The project's test runner (Jest, Vitest or Mocha) through the test script.
- Optional, FACTORY_MUTATION=1: Stryker (stryker run --incremental).
- .only, .skip, xit, xdescribe, fit and .todo in tests are blocked.

## Rust
- cargo fmt --all --check ; cargo clippy --all-targets -- -D warnings
- full: cargo nextest run with .factory/nextest.toml as a tool config (flaky tests fail)
- full: cargo mutants --in-diff <diff> (a surviving mutant in changed code is a finding)
- full: cargo deny check
- Miri only when the crate has unsafe code: cargo +nightly miri test

## Helm
- helm lint <chart>
- helm template <chart> -f <each values file> | kubeconform -strict -summary -ignore-missing-schemas -
- kube-linter lint <chart>
- Never use helm template --validate (it contacts the cluster).
- Production values (any values file with "prod" in its name) change only by the user. On a factory/* branch, factory-integrity fails.

## Docker
- hadolint <Dockerfile>
- Pin base images by digest (FROM image:tag@sha256:...). Removing a pin is blocked.
- Optional, FACTORY_SCAN=1: trivy config and grype (these download vulnerability data).

## Kubernetes manifests
- kubeconform -strict -summary -ignore-missing-schemas <file>
- conftest test <file> when the repo has a policy/ folder, else kube-linter lint <file>.

## Infra safety (all agents, always)
- Agents only render, lint and validate locally: helm lint, helm template, kubeconform,
  kube-linter, conftest, hadolint.
- Agents never run kubectl, helm install/upgrade/uninstall/rollback/test, docker push,
  docker login, or any command against a live cluster, a registry or a cloud account.
- Agents never publish or deploy (gradle publish, mvn deploy, jib, npm publish, twine, cargo publish).
- Only the user deploys, through the normal release process.

## Acceptance test locations (only the verifier writes these)
- Python, JS/TS: tests/acceptance/
- Rust: tests/acceptance/main.rs (cargo finds it as the test target "acceptance")
- Java/Kotlin with Gradle: src/acceptanceTest/ (a JVM test suite named acceptanceTest)
- Java/Kotlin with Maven: src/test/java/<package>/acceptance/ (or src/test/kotlin/...)
