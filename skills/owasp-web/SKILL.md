---
name: owasp-web
description: "Safe patterns and abuse-case tests for the OWASP Top 10:2025 items (A01 to A10) that a task names in its OWASP: line. The factory builder loads it in step 2 and the verifier in step 2, only when the OWASP: line of the task file names an A item. A task with OWASP: none loads no OWASP skill."
---

# OWASP Top 10:2025 for one task (factory 4.4)

The task file has a line "OWASP: A05, A01" (or "OWASP: none"). Work only on the items that it
names, only in the lines of this task. A risk that you see outside the task is an out-of-scope
issue: factory-issue add. Source: the OWASP Top 10:2025 (final status by March 9, 2026) and the
factory research report of Dec 14, 2026.

## Order of checks

1. A tool decides first. factory-checks runs the security layer: gitleaks (secrets), osv-scanner
   (dependencies), semgrep and bandit (code). A FAIL line stops the work. Fix the cause in the
   product code. Never add a suppression comment (nosec, nosemgrep, gitleaks:allow,
   "pragma: allowlist secret"), an ignore file entry or a baseline row: factory-integrity reports
   each one, and only the user accepts a finding (factory-security --accept, their own terminal).
2. A test decides next. Each named item gets one abuse-case test (verifier) or one test of the
   safe behavior (builder): a hostile input, and the expected safe result.
3. An agent decides last: the review reads the lines for the named items.

## The items: safe pattern, abuse-case test, what no tool finds

| Item | Safe pattern (builder) | Abuse-case test (verifier) | A tool cannot see |
| --- | --- | --- | --- |
| A01 Broken Access Control | Deny by default. Check the owner or the role on the server for each object (not only the route). Check the target of a server-side URL fetch against an allow list (SSRF is in A01). | User B asks for the object of user A: 403 or 404, and no data. A URL to 127.0.0.1 or 169.254.169.254 is refused. | Who may do what. Name the rule; a business rule (BR-n) is best. |
| A02 Security Misconfiguration | Safe defaults in code and config: no debug mode, no default account, no stack trace to the user, strict CORS. | The error response of a bad request has no stack trace, path or version text. | Settings that live outside the repo. |
| A03 Software Supply Chain Failures | Add a dependency only when the task names it. Pin the version in the lock file. No install from a URL or a git branch. | (osv-scanner does it.) A new dependency of the task is named in the task file. | A new, unknown or misspelled package. Check the name against the task. |
| A04 Cryptographic Failures | Use the platform library (no own crypto). No MD5 or SHA-1 for security. A random token comes from a secure random source. TLS checks stay on. | A stored secret is not readable as plain text; a token from two calls is different. | Which data needs encryption. |
| A05 Injection | Parameterized queries, a list of arguments (no shell), output encoding for the target (HTML, URL, SQL, shell, LDAP). Parse input once at the boundary into a type. | Inputs: "' OR '1'='1", "; rm -rf /", "<script>alert(1)</script>", "../../etc/passwd". The result is a refusal or the text stays data. | A new sink that the rules do not know. |
| A06 Insecure Design | The Shape of the spec states the trust boundary and the limits. A type or a module boundary makes the unsafe state impossible. | A test of each limit in the spec (rate, size, count). | Everything: no tool checks design. |
| A07 Authentication Failures | No secret in code or config. A session ends at logout and after its time. Compare secrets in constant time. Limit login attempts. | Logout, then the old session is refused. Too many failed logins are slowed or refused. | A weak flow (for example a reset without proof). |
| A08 Software or Data Integrity Failures | No unsafe deserialization of outside data (pickle, yaml.load, Java object streams). Check a signature or a digest before use. Keep base image digest pins. | A changed payload or a bad signature is refused. | A build pipeline outside the repo (protected paths). |
| A09 Security Logging and Alerting Failures | Log each denied access and each failed login with who and when. Never log a secret, a token or personal data. | A denied request writes one log line; the line holds no token or password. | What must be logged. Ask: the spec names it. |
| A10 Mishandling of Exceptional Conditions | Fail closed: an error denies, it never allows. No empty catch and no bare except. Set a time limit on each outside call. | A timeout or an error of a dependency gives a safe error and no partial write. | Which state is half written after an error. |

## Done when

- factory-checks has no FAIL line in the security layer for the lines of the task.
- Each named item has a test (or "Not verified: <item>: <reason>" in the handoff or the verdict).
- No suppression comment, ignore entry or baseline row was added.
