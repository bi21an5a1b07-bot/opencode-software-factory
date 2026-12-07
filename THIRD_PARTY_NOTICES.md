# Third-party notices

This repository is licensed under the MIT License (see `LICENSE`). It contains or
follows the work of other authors. This file lists each source, the license, and what
this repository took from it.

## 1. Matt Pocock skills (copied, MIT License)

Source: https://github.com/mattpocock/skills

These skill files are copied from that repository. The skill text is not changed.
Each copy has a comment at its top with the source path and the commit.

- Commit 5863806 (Nov 12, 2026): `grill-me`, `grilling`, `handoff`, `grill-with-docs`,
  `domain-modeling` (with `ADR-FORMAT.md` and `GLOSSARY-FORMAT.md`), `wayfinder`
  (with `issue-tracker-local.md`), `to-questionnaire`, `code-review`, and
  `diagnosing-bugs`.
- Commit 3216582 (Aug 19, 2026): `resolving-merge-conflicts`. This is the last version
  before the author archived the skill.

Where the files are in this repository:

- `parts/mp/`: the original files, with the original `LICENSE`.
- `parts/skill_*.md`: the same files with the attribution comment added at the top.
- `factory-setup.md`: the generated setup file. It holds the same skill text.
- When the factory is installed, the kit has `skills/LICENSE-mattpocock-skills.txt`
  next to the skills. Do not remove it.

The license of these files is below. It is the text of the `LICENSE` file of the
source, with the original copyright line.

```text
MIT License

Copyright (c) 2026 Matt Pocock

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 2. pstack (ideas only, MIT License)

Source: https://github.com/cursor/plugins/tree/main/pstack (checked at commit
ab87fbc, Dec 5, 2026). Author: Lauren Tan.

Some rules of the factory follow ideas of this plugin: the decision log, the last-task
step, the repro step of the verifier, the attention list, and the merge request body.
The text of the factory is written again in other words. The test `tests/pstack35.py`
checks that no run of 8 words in the factory prompts is the same as a run in the pstack
sources. Because of the credit and because the idea is the same, the MIT notice of
pstack is given here:

```text
MIT License

Copyright (c) 2026 Lauren Tan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

(The license text above is the text of the `LICENSE` file in the pstack folder at
that commit.)

## 3. Karpathy guidelines (credit only)

Source: https://github.com/multica-ai/andrej-karpathy-skills. It is based on a post of
Andrej Karpathy (Jan 26, 2026): https://x.com/karpathy/status/2015883857489522876

The four working rules in `parts/builder.md` (think before coding, simplicity first,
surgical changes, goal-driven execution) follow the ideas of these guidelines. The
repository of the guidelines has no license file (its `SKILL.md` only has the front
matter line `license: MIT`, with no license text and no copyright line). For this
reason this repository copies no text from it. The rules are written again in other
words and extended for the factory flow. A word-run check against the source files
found no common run of 5 words, except the link to the source.

## 4. Code review plugin of Claude Code (idea only)

Source: https://github.com/anthropics/claude-plugins-official/tree/main/plugins/code-review
(Apache License 2.0, see the `LICENSE` file in that folder).

The factory review step uses the idea of several review agents that run in parallel
(rules, bugs, history) and a scorer that gives each issue a score from 0 to 100, with
a threshold. The prompts of this repository (`parts/review_*.md`, `src/factory-review`)
are written for this repository. No text, file or code of the plugin is copied, so this
repository does not need to include the Apache License. A word-run check against the
plugin files found no common run of 5 words (one short phrase of 6 words was found
and was written again).

## 5. Tools that the factory calls (not included)

The factory calls these tools but does not include them: OpenCode, Worktrunk (`wt`),
Ghostty, git, jq, glab, gh. Each has its own license and terms. Install them from their
own sources.
