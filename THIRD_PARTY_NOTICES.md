# Third-party notices

Software Factory 4.7 is licensed under the MIT License. See `LICENSE`.

This file separates third-party works that this repository includes or adapts from external tools that the factory calls at runtime and does not bundle.

## A. Adapted or derived skills, prompts, and ideas

### A.1 Matt Pocock skills (copied, MIT License)

Source: https://github.com/mattpocock/skills

These skill files are copied from that repository. The skill text is not changed. Each copy has a comment at its top with the source path and the commit.

- Commit `5863806` (2026-11-12): `grill-me`, `grilling`, `handoff`, `grill-with-docs`, `domain-modeling` (with `ADR-FORMAT.md` and `GLOSSARY-FORMAT.md`), `wayfinder` (with `issue-tracker-local.md`), `to-questionnaire`, `code-review`, and `diagnosing-bugs`.
- Commit `3216582` (2026-08-19): `resolving-merge-conflicts`.

Files in this repository:

- `skills/code-review/SKILL.md`
- `skills/diagnosing-bugs/SKILL.md`
- `skills/domain-modeling/SKILL.md`
- `skills/domain-modeling/ADR-FORMAT.md`
- `skills/domain-modeling/GLOSSARY-FORMAT.md`
- `skills/grill-me/SKILL.md`
- `skills/grill-with-docs/SKILL.md`
- `skills/grilling/SKILL.md`
- `skills/handoff/SKILL.md`
- `skills/resolving-merge-conflicts/SKILL.md`
- `skills/to-questionnaire/SKILL.md`
- `skills/wayfinder/SKILL.md`
- `skills/wayfinder/issue-tracker-local.md`
- `skills/LICENSE-mattpocock-skills.txt` (the license; do not remove it)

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

### A.2 pstack (three skills adapted, ideas, MIT License)

Source: https://github.com/cursor/plugins/tree/main/pstack (commit `cdc384e`, 2026-12-08; workflow ideas from commit `ab87fbc`, 2026-12-05). Author: Lauren Tan.

- Adapted skills (text shortened and changed for the factory; each file has a comment at its top with the source path and the commit):
  - `skills/blast-radius/SKILL.md` (from `blast-radius`)
  - `skills/tdd/SKILL.md` (from `tdd`)
  - `skills/test-behavior/SKILL.md` (from `principle-test-behavior-not-implementation`)
- The license is also in `skills/LICENSE-pstack.txt`. Do not remove it.
- Ideas written again in other words: the decision log, the last-task step, the repro step, the attention list, the merge request body, and the principles "type system discipline", "migrate callers, then delete legacy APIs", and "encode lessons in structure", in the planner, builder, verifier, orchestrator, and retro prompts.
- The order of checks follows the post of Lauren Tan (poteto) of 2026-12-07, https://x.com/poteto/status/2130046873268334977, and her AI Engineer talk https://www.youtube.com/watch?v=O_zcc6Xl12g. No text of the post is copied.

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

### A.3 Karpathy guidelines (credit only)

Source: https://github.com/multica-ai/andrej-karpathy-skills. It is based on a post of Andrej Karpathy (2026-01-26): https://x.com/karpathy/status/2015883857489522876

The four working rules in the builder prompt (think before coding, simplicity first, surgical changes, goal-driven execution) follow the ideas of these guidelines. The upstream repository has no `LICENSE` file. Its README prose says MIT, and it has no copyright line and no MIT license text. For this reason the kit copies no text from it. The rules are written again in other words and extended for the factory flow. Credit is by link only.

### A.4 Code review plugin of Claude Code (idea only)

Source: https://github.com/anthropics/claude-plugins-official/tree/main/plugins/code-review (Apache-2.0).

The factory review step uses the idea of several review agents that run in parallel (rules, bugs, history) and a scorer that gives each issue a score from 0 to 100, with a threshold. The review prompts and `bin/factory-review` are written for the factory. No text, file, or code of the plugin is copied.

### A.5 OWASP Top 10 lists (category identifiers only)

- OWASP Top 10:2025: https://github.com/OWASP/Top10 (CC-BY-SA-4.0)
- OWASP Top 10 for Large Language Model Applications 2026: https://github.com/OWASP/www-project-top-10-for-large-language-model-applications (CC-BY-SA-4.0)

`skills/owasp-web/SKILL.md`, `skills/owasp-llm/SKILL.md`, and `standards/llm-abuse-cases.md` reference only the public category identifiers (`A01` to `A10`, and `LLM01` to `LLM10`) and concepts. The guidance text is original factory text. No verbatim OWASP prose is copied.

## B. External harnesses and tools invoked at runtime (not bundled)

Software Factory 4.7 does not vendor or distribute any binary, library, or source code from the tools below. Users install these tools separately under their own licenses. The factory invokes them as separate external command-line processes.

### B.1 Agent harnesses, terminals, and core command-line tools

| Tool | Official URL | SPDX license |
| --- | --- | --- |
| OpenCode | https://github.com/anomalyco/opencode | MIT |
| Pi (`@earendil-works/pi-coding-agent`) | https://github.com/earendil-works/pi | MIT |
| Worktrunk (`wt`) | https://github.com/max-sixty/worktrunk | MIT OR Apache-2.0 |
| Ghostty | https://github.com/ghostty-org/ghostty | MIT |
| Git | https://github.com/git/git | GPL-2.0-only |
| GitHub CLI (`gh`) | https://github.com/cli/cli | MIT |
| GitLab CLI (`glab`) | https://gitlab.com/gitlab-org/cli | MIT |
| jq | https://github.com/jqlang/jq | MIT |
| GNU Bash | https://www.gnu.org/software/bash/ | GPL-3.0-or-later |
| just | https://github.com/casey/just | CC0-1.0 |
| SQLite | https://sqlite.org/copyright.html | Public Domain |
| ShellCheck | https://github.com/koalaman/shellcheck | GPL-3.0-or-later |
| Google Chrome | https://www.google.com/chrome/ | Proprietary (Google Chrome Terms of Service) |
| chrome-devtools-mcp | https://github.com/ChromeDevTools/chrome-devtools-mcp | BSD-3-Clause |

### B.2 Security scanners and evaluation tools

| Tool | Official URL | SPDX license |
| --- | --- | --- |
| Gitleaks | https://github.com/gitleaks/gitleaks | MIT |
| TruffleHog | https://github.com/trufflesecurity/trufflehog | AGPL-3.0-only |
| OSV-Scanner | https://github.com/google/osv-scanner | Apache-2.0 |
| Grype | https://github.com/anchore/grype | Apache-2.0 |
| Syft | https://github.com/anchore/syft | Apache-2.0 |
| Semgrep | https://github.com/semgrep/semgrep | LGPL-2.1-only |
| Bandit | https://github.com/PyCQA/bandit | Apache-2.0 |
| Hadolint | https://github.com/hadolint/hadolint | GPL-3.0-only |
| KubeLinter | https://github.com/stackrox/kube-linter | Apache-2.0 |
| kubeconform | https://github.com/yannh/kubeconform | Apache-2.0 |
| Trivy | https://github.com/aquasecurity/trivy | Apache-2.0 |
| ClamAV (`clamscan`) | https://github.com/Cisco-Talos/clamav | GPL-2.0-only |
| OWASP ZAP (`zap-baseline.py`) | https://github.com/zaproxy/zaproxy | Apache-2.0 |
| Checkov | https://github.com/bridgecrewio/checkov | Apache-2.0 |
| Promptfoo | https://github.com/promptfoo/promptfoo | MIT |

### B.3 Language quality, container, and load tools

| Tool | Official URL | SPDX license |
| --- | --- | --- |
| Python (CPython) | https://github.com/python/cpython | PSF-2.0 |
| uv | https://github.com/astral-sh/uv | MIT OR Apache-2.0 |
| pip | https://github.com/pypa/pip | MIT |
| Poetry | https://github.com/python-poetry/poetry | MIT |
| Ruff | https://github.com/astral-sh/ruff | MIT |
| Pyright | https://github.com/microsoft/pyright | MIT |
| ty | https://github.com/astral-sh/ty | MIT |
| mypy | https://github.com/python/mypy | MIT |
| pytest | https://github.com/pytest-dev/pytest | MIT |
| Hypothesis | https://github.com/HypothesisWorks/hypothesis | MPL-2.0 |
| mutmut | https://github.com/boxed/mutmut | BSD-3-Clause |
| complexipy | https://github.com/rohaquinlop/complexipy | MIT |
| vulture | https://github.com/jendrikseipp/vulture | MIT |
| lizard | https://github.com/terryyin/lizard | MIT |
| Atheris | https://github.com/google/atheris | Apache-2.0 |
| Locust | https://github.com/locustio/locust | MIT |
| Node.js | https://github.com/nodejs/node | MIT |
| npm CLI | https://github.com/npm/cli | Artistic-2.0 |
| pnpm | https://github.com/pnpm/pnpm | MIT |
| Yarn | https://github.com/yarnpkg/berry | BSD-2-Clause |
| Bun | https://github.com/oven-sh/bun | MIT (with statically linked LGPL-2.0-or-later WebKit) |
| TypeScript (`tsc`) | https://github.com/microsoft/TypeScript | Apache-2.0 |
| Biome | https://github.com/biomejs/biome | MIT OR Apache-2.0 |
| ESLint | https://github.com/eslint/eslint | MIT |
| Prettier | https://github.com/prettier/prettier | MIT |
| Vitest | https://github.com/vitest-dev/vitest | MIT |
| Jest | https://github.com/jestjs/jest | MIT |
| Playwright | https://github.com/microsoft/playwright | Apache-2.0 |
| Knip | https://github.com/webpro-nl/knip | ISC |
| dependency-cruiser | https://github.com/sverweij/dependency-cruiser | MIT |
| fast-check | https://github.com/dubzzz/fast-check | MIT |
| StrykerJS | https://github.com/stryker-mutator/stryker-js | Apache-2.0 |
| Artillery | https://github.com/artilleryio/artillery | MPL-2.0 |
| Jazzer.js | https://github.com/CodeIntelligenceTesting/jazzer.js | Apache-2.0 |
| Rust toolchain (`cargo`, `rustc`, `clippy`, `rustfmt`) | https://github.com/rust-lang/rust | MIT OR Apache-2.0 |
| cargo-nextest | https://github.com/nextest-rs/nextest | MIT OR Apache-2.0 |
| cargo-deny | https://github.com/EmbarkStudios/cargo-deny | MIT OR Apache-2.0 |
| cargo-mutants | https://github.com/sourcefrog/cargo-mutants | MIT |
| cargo-fuzz | https://github.com/rust-fuzz/cargo-fuzz | MIT OR Apache-2.0 |
| proptest | https://github.com/proptest-rs/proptest | MIT OR Apache-2.0 |
| Go (`go`, `gofmt`) | https://github.com/golang/go | BSD-3-Clause |
| golangci-lint | https://github.com/golangci/golangci-lint | GPL-3.0-only |
| staticcheck | https://github.com/dominikh/go-tools | MIT |
| rapid (`pgregory.net/rapid`) | https://github.com/flyingmutant/rapid | MPL-2.0 |
| gocognit | https://github.com/uudashr/gocognit | MIT |
| OpenJDK | https://github.com/openjdk/jdk | GPL-2.0-only WITH Classpath-exception-2.0 |
| Kotlin | https://github.com/JetBrains/kotlin | Apache-2.0 |
| Apache Maven | https://github.com/apache/maven | Apache-2.0 |
| Gradle | https://github.com/gradle/gradle | Apache-2.0 |
| PMD | https://github.com/pmd/pmd | BSD-4-Clause |
| Checkstyle | https://github.com/checkstyle/checkstyle | LGPL-2.1-or-later |
| ArchUnit | https://github.com/TNG/ArchUnit | Apache-2.0 |
| jqwik | https://github.com/jqwik-team/jqwik | EPL-2.0 |
| PITest | https://github.com/hcoles/pitest | Apache-2.0 |
| Spotless | https://github.com/diffplug/spotless | Apache-2.0 |
| Jazzer | https://github.com/CodeIntelligenceTesting/jazzer | Apache-2.0 |
| Docker CLI | https://github.com/docker/cli | Apache-2.0 |
| Podman | https://github.com/podman-container-tools/podman | Apache-2.0 |
| Helm | https://github.com/helm/helm | Apache-2.0 |
| kubectl | https://github.com/kubernetes/kubectl | Apache-2.0 |

### B.4 Optional API and schema contract tools

| Tool | Official URL | SPDX license |
| --- | --- | --- |
| oasdiff | https://github.com/oasdiff/oasdiff | Apache-2.0 |
| buf | https://github.com/bufbuild/buf | Apache-2.0 |
| graphql-inspector | https://github.com/graphql-hive/graphql-inspector | MIT |
| squawk | https://github.com/sbdchd/squawk | Apache-2.0 |
| Atlas | https://github.com/ariga/atlas | Apache-2.0 |
| griffe | https://github.com/mkdocstrings/griffe | ISC |
| cargo-semver-checks | https://github.com/obi1kenobi/cargo-semver-checks | Apache-2.0 OR MIT |
| apidiff (`golang.org/x/exp/cmd/apidiff`) | https://github.com/golang/exp | BSD-3-Clause |
| japicmp | https://github.com/siom79/japicmp | Apache-2.0 |
| api-extractor | https://github.com/microsoft/rushstack | MIT |
