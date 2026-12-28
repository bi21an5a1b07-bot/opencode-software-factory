# CI Pipeline Change Confirmation (CIC)

CI pipeline files stay protected by default. Factory agents must not edit CI pipeline files directly. To change a CI pipeline file in a request, use the same user-confirmed process that business rule changes (BRC) use.

## Protected CI pipeline files

`bin/factory-ci` recognizes these CI pipeline paths:

- `.gitlab-ci.yml` and `.gitlab-ci.yaml`
- `.gitlab/ci/*`, `.gitlab/*.yml`, and `.gitlab/*.yaml`
- Local YAML files included by `.gitlab-ci.yml` (to depth 3)
- `.github/workflows/*.yml` and `.github/workflows/*.yaml`
- `.github/actions/*`
- `Jenkinsfile` and `Jenkinsfile.*` (at the repo root or in a subfolder)
- `azure-pipelines*.yml` and `azure-pipelines*.yaml`
- `.circleci/*`
- `.buildkite/*`
- `.travis.yml`
- `bitbucket-pipelines.yml`
- `.drone.yml`
- `.woodpecker.yml`, `.woodpecker.yaml`, `.woodpecker/*.yml`, and `.woodpecker/*.yaml`
- `.cirrus.yml`

Non-CI files stay blocked even under `.gitlab/` or `.github/`. Examples: `.gitlab/CODEOWNERS`, `.github/CODEOWNERS`, `.gitlab/issue_templates/*`, `.github/dependabot.yml`, git hook configs, and agent config files.

## Confirmation steps

1. **Draft the change** (planner or the user):
   Write `.factory/cic/CIC-<n>.md` in the home worktree:

   ```markdown
   # CIC-1
   path: .gitlab-ci.yml
   action: replace
   reason: Run Python 3.14 tests in the test stage
   --- new content ---
   stages:
     - test
   ```

   Valid actions are `replace`, `create`, and `delete`. For `delete`, leave the content after `--- new content ---` empty.

2. **Show the draft and diff** (orchestrator):
   ```sh
   factory-approve --cic CIC-1 --show
   ```
   This command validates the CI path, prints the draft and the unified diff, and prints the 12-character approval code.

3. **Confirm the change** (the user):
   - In OpenCode, the orchestrator runs:
     ```sh
     factory-approve --cic CIC-1 --code <code>
     ```
     OpenCode asks the user to confirm. The user click is the approval. `factory-approve` refuses if OpenCode has a saved "Always allow" rule for `factory-approve`.
   - Or the user runs `factory-approve --cic CIC-1` in their own terminal and types `yes`.

   Approval saves `.factory/approved/CIC-1.md` and `.factory/approved/CIC-1.json` (with the exact target path, base file SHA-256 hash or `absent`, new SHA-256 hash, Git blob OID, and draft SHA-256 hash) in the home worktree.

4. **Apply to the request branch** (orchestrator, after `factory-run --start <request>`):
   ```sh
   factory-run --apply-cic <request> CIC-1
   ```
   `factory-run` verifies that the draft matches the approved record, checks that the target base file matches the approved base hash (or is absent for `create`), binds the record to `<request>` in `.factory/approved/CIC-1.request` so no other request can replay it, writes or deletes the exact approved file in the request worktree, verifies the SHA-256 hash, and commits `ci pipeline change CIC-1`.

## Deterministic enforcement

- **Permissions**: Non-builder agents are denied editing CI pipeline files. Builders get an `ask` prompt on CI pipeline edits. Only the orchestrator can run `factory-approve --cic CIC-<n> --show`, `factory-approve --cic CIC-<n> --code <code>` (with `ask`), and `factory-run --apply-cic <req> CIC-<n>`. All factory agents are denied running `factory-ci` directly.
- **Pre-commit, pre-push, and integrity checks**: `hooks/dispatch`, `bin/factory-protected`, and `bin/factory-integrity` verify every changed CI pipeline file against `.factory/approved/CIC-*.json`. Any unapproved CI edit, out-of-scope path, or modified byte fails the check.
