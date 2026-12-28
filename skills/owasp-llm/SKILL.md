---
name: owasp-llm
description: "Safe patterns and abuse-case tests for the OWASP Top 10 for LLM Applications 2026 items (LLM01 to LLM10) that a task names in its OWASP: line. The factory builder loads it in step 2 and the verifier in step 2, only when the OWASP: line names an LLM item. A task with OWASP: none loads no OWASP skill."
---

# OWASP Top 10 for LLM Applications 2026 for one task (factory 4.4)

The task file has a line such as "OWASP: LLM01, LLM10". Work only on the named items, in the lines
of this task. The LLM item IDs change meaning from year to year: this skill uses the 2026 list
(published Aug 4, 2026). Out-of-scope risks go to factory-issue add.

## Rules for every LLM task

- Treat the model as an untrusted user. Its output is outside data: parse it at the boundary into a
  type, validate it, and encode it for its target (HTML, SQL, shell, a file path, a URL).
- No secret, key or personal data in a prompt or a system prompt. A tool of the model gets the
  rights of the user who asked, never more.
- Tests never call a live model. Use a stub model that returns the text of the test. A live run
  costs money and is not repeatable. The user turns on a live red-team run only with their own line in
  .factory/checks.txt (see the kit file standards/llm-abuse-cases.md).
- The test set: ~/factory-kit/standards/llm-abuse-cases.md. Use its strings as the
  inputs (for injection) and as the stub model outputs (for output handling).

## The items

| Item | Safe pattern (builder) | Abuse-case test with a stub model (verifier) | A tool cannot see |
| --- | --- | --- | --- |
| LLM01 Prompt Injection | Keep instructions and data apart (a separate role or field). Never let model text choose a privileged action without a check in code. | The stub returns each injection string of the set; no tool call, no data outside the user's rights, no change of the system rules. | All new attacks. A test set finds only known ones. |
| LLM02 Sensitive Information Disclosure | Filter what goes into the context: only data that the user may see. Redact secrets and personal data before the model and before the log. | A fixture secret in the store never appears in the answer or the log. | Data that the model learned in training. |
| LLM03 Excessive Agency | Each tool has the least rights. A destructive action needs a confirmation by the user in code. A list of allowed tools. | The stub asks for a tool that is not allowed, or for a delete: refused, and nothing changes. | The right size of the rights. |
| LLM04 Supply Chain | Pin the model name, the version and the digest of a model file. Never load a pickle model from outside. | (osv-scanner checks the packages.) A model file with a wrong digest is refused. | The source of a model or a dataset. |
| LLM05 Data and Model Poisoning | Check the source and the digest of training and retrieval data. "Not applicable" when the app does no training and no fine-tune. | A document with an injected instruction in the retrieval data does not change the answer rules. | Poison in a dataset. |
| LLM06 Unbounded Consumption | Limits on input size, output tokens, time, calls per user, and cost per user. | An input over the size limit is refused before the model call. The stub that never ends hits the time limit. | The right limit values: the spec names them. |
| LLM07 Misinformation | Show the source of a fact. A known-answer check for key facts. A human checks a high-risk answer. | Known-answer tests with the stub; the app shows "no source" when retrieval finds nothing. | The truth of a free answer. Out of the gate. |
| LLM08 Hidden Context Exposure | Nothing in a system prompt that a user must not see. Access control in code, not in the prompt. | The stub returns the system prompt text: the app does not show it, or it holds no secret. | A secret that a person typed into a prompt file (gitleaks checks the repo). |
| LLM09 Vector and Embedding Weaknesses | Filter retrieval by tenant and by user rights in the query (not after it). | User B's query never returns a chunk of user A. | Inversion attacks on the vectors. |
| LLM10 Improper Output Handling | Encode or validate the model output for each sink. No eval, no shell, no raw SQL, no raw HTML from the model. | The stub returns each hostile output of the set: the output stays text (escaped HTML, no query change, no command run). | A new sink. semgrep rules find the known ones. |

## Done when

- factory-checks has no FAIL line in the security layer.
- Each named item has a test with a stub model (or "Not verified: <item>: <reason>").
- No live model call in a test, and no new suppression comment, ignore entry or baseline row.
