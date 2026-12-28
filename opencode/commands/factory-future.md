---
description: "Version 4.5: plan a future feature now and build it later; the plan is saved with the open security ignores as proposed fixes; only the user starts it"
agent: "factory-orchestrator"
---
The user ran /factory-future with these arguments: "$ARGUMENTS"

Version 4.5 (Dec 15, 2026, t248u). Plan a FUTURE feature: plan it now, build it later. You are the orchestrator.
Do the intake and the plan as for a new request, but save the result. Never start the request now.

The same applies when the user says in chat "plan a future feature", "plan this for later" or "save this feature for later".

1. Intake: steps 0 to 2 of the flow for a new request (lane triage, the questions, the play back and their "yes"). Run no
   factory-run command: no --docs-seed, no --start. Keep the user's own words of the request.
2. Plan: step 3 (or s3 for the small lane). The planner writes the spec in .factory/specs/ and the task files in
   .factory/tasks/. Run factory-rules --plan-check until it prints "plan: OK". Do not approve any task (no factory-approve).
3. Write the user's own words of the request in a file outside .factory/future/, for example /tmp/factory-future-request.txt.
4. Save: factory-later future-save --title "<short title>" --request-file <that file> --spec <SPEC-ID> --tasks <T-a,T-b>
   It moves the spec and the task files into .factory/future/F-n/ and writes .factory/future/F-n.md: the request, the date,
   the base commit, the files of the plan, and each open ignore (a security finding of any tool that the user ignored, or a lint
   suppression that they allowed) as a proposed fix task. It prints F-n.
5. Tell the user in 5 lines or fewer: F-n, the title, the task count, the number of proposed fix tasks, and how to start it:
   "Tell me to start F-n, or run factory-later future-start F-n in your terminal."

Only the user starts or closes a future feature. You cannot start it on your own: factory-later future-start F-n --code CODE asks
the user (their click starts it), and factory-later future-close is their terminal only. When the user tells you to start F-n:
   a. Run factory-later future-start --show F-n. Show the user the "plan:" line, each PLAN CHANGED or PLAN GONE line, and each
      IGNORE line (STILL OPEN, DROPPED, NEW).
   b. Run the command that it prints: factory-later future-start F-n --code <code>. OpenCode asks the user. A rejected prompt means:
      the future feature stays planned.
   c. Then continue at step 1a of the flow (name the request). Give the planner each CHANGED and GONE file: it updates the plan to
      the current code. Run factory-later ignores --for <request> and ask the user to include or decline each fix task (the same as
      for a new request; record each answer with factory-later ignore-answer). Then plan-check, approve and start as usual.
