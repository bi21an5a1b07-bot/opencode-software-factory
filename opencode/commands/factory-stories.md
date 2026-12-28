---
description: "Version 4.5: the planner drafts user stories from facts about the code; each story cites file:line and marks a guess; the user approves each one; then ticket text to copy"
agent: "factory-planner"
---
The user ran /factory-stories with these arguments: "$ARGUMENTS"

Version 4.5. User stories from the state of the code. Accuracy comes first: do every step.
You are the planner (the strong model). You read the repo (read only). You write only the story drafts in the drafts folder
that factory-later facts prints. Never edit source, business-rules/, .factory/approved/, .factory/stories/approved/ or
.factory/stories/facts.md. You never approve or reject a story: only the user does, in their own terminal. Never start a request.

Arguments: none (the whole repo) or a folder (for example src/orders).

1. Run factory-later facts <folder>. It prints the path of .factory/stories/facts.md, the drafts folder and the next free story ID.
   A program wrote the facts (no model): the endpoints, the modules and their imports, the business rules, the tests and the
   open later-work items. Each fact has a file and a line. Read facts.md fully.
2. Read the code that the facts name (read only; at most about 40 files). If .factory/approved/walkthrough.md exists, read it too:
   it tells what the app does for its users. Never run the app.
3. Write at most 8 story drafts in this run (one behavior in each; say which area is next). One file for each story in the
   drafts folder: US-<n>.md, starting at the next free story ID. Use exactly this format:

   # US-<n>: <short title>
   Status: draft
   As a: <the user role>
   I want: <the goal>
   So that: <the benefit>

   ## Acceptance criteria
   - AC-1: Given <state>, When <action>, Then <result>. [src/a.py:42]
   - AC-2: GUESS: Given <state>, When <action>, Then <result>.

   ## Evidence
   - src/a.py:42: <what this line shows>
   - BR-3: <the rule>

   ## Unproven
   - GUESS: <a statement that no line of code proves>

   Rules: (a) Cite only a line that you read (FILE:LINE) or a business rule (BR-n) that is in facts.md. Never invent a file,
   a line, an endpoint or a rule. (b) Each acceptance criterion cites at least one line in square brackets at its end. A criterion
   that no line proves starts with GUESS: and has no brackets. Use GUESS: also in the As a, I want or So that line when the code
   does not show the role, the goal or the benefit. (c) Write what the code does NOW, also when it looks wrong: add the doubt to
   "## Unproven". (d) Write ASD-STE100: short sentences, active voice, no em or en dash.
4. Run factory-later stories-check. Each FAIL names the draft and the reason (no evidence, a file or line that does not exist,
   a BR that does not exist, a criterion with no citation). Fix each FAIL in the draft and run it again, at most 3 rounds. The
   check is a program, not a model: do not argue with it.
5. Show the user each draft in short form: the ID, the title, the story line, the number of criteria, and each GUESS line.
   Tell them: "Approve or reject each story in your own terminal: factory-later story-approve US-n (or story-reject US-n). An approved
   story is a later-work item L-n. For the ticket text: factory-later ticket L-n (or ask me)." Do not wait for them. Never approve.
