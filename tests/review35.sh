#!/bin/bash
# shellcheck disable=SC2164,SC2319
# Tests of factory 3.5 scripts on the scratch repo (local bare remote): factory-run --docs-seed,
# --apply-docs, UNDERSTANDING.md copy, and factory-review (prepare, --brief, --link, --done).
# Run after build.py. It runs setup33.sh itself (resets /tmp/t33).
set -u
bash "$(dirname "${BASH_SOURCE[0]:-$0}")/setup33.sh" >/dev/null 2>&1 || { echo "setup33 failed"; exit 1; }
. "$(dirname "${BASH_SOURCE[0]:-$0}")/env33.sh"
T=/tmp/t33; H=$T/proj/dev
pass=0; failn=0
ok() { if [ "$1" = 0 ]; then pass=$((pass+1)); echo "ok   $2"; else failn=$((failn+1)); echo "FAIL $2"; fi; }
has() { printf '%s\n' "$1" | grep -qF -- "$2"; }
t() { # name, command string result, expected substring
  if has "$2" "$3"; then ok 0 "$1"; else ok 1 "$1 (wanted '$3', got: $(printf '%s' "$2" | head -c 300))"; fi
}
cd "$H"
printf '# Glossary\n\n**Order**: a customer purchase.\n' > GLOSSARY.md
mkdir -p svc; printf 'Rule: every function has a docstring.\n' > svc/AGENTS.md; printf 'Rule: be nice.\n' > AGENTS.md
git add .; git commit -qm "add glossary and rules"; git push -q
# ---- docs-seed ----
out=$(factory-run --docs-seed r1 2>&1)
t "docs-seed copies GLOSSARY.md" "$out" "SEEDED GLOSSARY.md"
[ -f .factory/docs/r1/GLOSSARY.md ]; ok $? "draft file exists"
out=$(factory-run --docs-seed r1 2>&1); t "docs-seed does not overwrite" "$out" "KEPT GLOSSARY.md"
out=$(factory-run --docs-seed 'Bad Name' 2>&1); t "docs-seed refuses a bad name" "$out" "usage"
# the grill writes drafts
printf '\n**Cancellation**: the customer stops an Order before it ships.\n' >> .factory/docs/r1/GLOSSARY.md
mkdir -p .factory/docs/r1/docs/adr; printf '# Soft delete\nWe keep cancelled orders.\n' > .factory/docs/r1/docs/adr/0001-soft-delete.md
printf '# Understanding\nSuccess criteria: 1. cancel works\n' > .factory/docs/r1-understanding.md
# a request needs an approved task
cp $KIT_OUT/templates/task-template.md .factory/tasks/T-1.md
c=$(factory-approve --show T-1 | sed -n 's/^Approval code: //p'); factory-approve T-1 --code "$c" >/dev/null
out=$(factory-run --apply-docs r1 2>&1); t "apply-docs before --start is refused" "$out" "no request r1"
factory-run --start r1 >/dev/null 2>&1
WT=$T/proj/r1
head0=$(git -C "$WT" rev-parse HEAD)
out=$(factory-run --apply-docs r1 2>&1); echo "$out" | sed 's/^/     /'
t "apply-docs commits the drafts" "$out" "committed the docs on factory/r1"
t "apply-docs compares each file" "$out" "OK GLOSSARY.md"
t "apply-docs reports ADR" "$out" "OK docs/adr/0001-soft-delete.md"
t "apply-docs ends with match line" "$out" "every file matches its draft"
[ "$(git -C "$WT" log -1 --format=%s)" = "docs: agreed glossary and ADRs for r1" ]; ok $? "commit message"
git -C "$WT" show HEAD:GLOSSARY.md | grep -q Cancellation; ok $? "glossary on the request branch has the new term"
git -C "$WT" cat-file -e HEAD:docs/adr/0001-soft-delete.md; ok $? "ADR on the request branch"
! grep -q Cancellation "$H/GLOSSARY.md"; ok $? "home GLOSSARY.md (base branch folder) is unchanged"
[ -z "$(git -C "$H" status --porcelain)" ]; ok $? "home stays clean (git status empty)"
[ "$(git -C "$H" rev-parse dev)" = "$(git -C "$H" rev-parse origin/dev)" ]; ok $? "base branch dev unchanged (same as origin/dev)"
[ "$(git -C "$WT" rev-parse HEAD~1)" = "$head0" ]; ok $? "docs commit sits on top of the branch start"
out=$(factory-run --apply-docs r1 2>&1); t "second apply: no new commit" "$out" "already has these docs"
printf '\n**Refund**: money returned.\n' >> .factory/docs/r1/GLOSSARY.md
out=$(factory-run --apply-docs r1 2>&1); t "changed draft: new commit" "$out" "committed the docs"
# path checks
mkdir -p .factory/docs/r1/src; echo x > .factory/docs/r1/src/evil.py
n0=$(git -C "$WT" rev-list --count HEAD)
out=$(factory-run --apply-docs r1 2>&1); t "path not allowed is refused" "$out" "path that is not allowed"
[ "$n0" = "$(git -C "$WT" rev-list --count HEAD)" ] && [ ! -e "$WT/src/evil.py" ]; ok $? "nothing committed or copied for a bad path"
rm -rf .factory/docs/r1/src
# lock and dirty
echo "T-1 build now" > "$WT/.factory/ACTIVE"
out=$(factory-run --apply-docs r1 2>&1); t "apply-docs refused while a lock is set" "$out" "subagent works"
rm -f "$WT/.factory/ACTIVE"
echo dirty >> "$WT/app.py"; out=$(factory-run --apply-docs r1 2>&1); t "apply-docs refused when the tree is dirty" "$out" "not committed"; git -C "$WT" checkout -q -- app.py
# a failing pre-commit hook (gate) must leave no half applied docs
# understanding copy
factory-run r1 T-1 build >/dev/null 2>&1
[ -f "$WT/.factory/UNDERSTANDING.md" ] && grep -q "cancel works" "$WT/.factory/UNDERSTANDING.md"; ok $? "UNDERSTANDING.md copied into the request worktree"
factory-run --release r1 >/dev/null
# ---- factory-review ----
git -C "$WT" notes --ref=factory add -m "Verdict: APPROVE" HEAD
out=$(factory-review r1 2>&1); t "review of a docs-only branch is skipped" "$out" "SKIP: trivial change (only documentation files)"
mkdir -p "$WT/svc"
cat > "$WT/svc/calc.py" <<'PY'
def add(a, b):
    """Add."""
    return a + b


def sub(a, b):
    """Subtract."""
    return a - b


def mul(a, b):
    return a * b
PY
git -C "$WT" add svc/calc.py; git -C "$WT" commit -qm "T-1: add calc"
out=$(factory-review r1 2>&1); t "no APPROVE note: refused" "$out" "no APPROVE verdict"
git -C "$WT" notes --ref=factory add -m "Verdict: APPROVE" HEAD
echo "T-1 verify" > "$WT/.factory/ACTIVE"; out=$(factory-review r1 2>&1); t "lock set: refused" "$out" "subagent lock is set"; rm -f "$WT/.factory/ACTIVE"
echo dirty >> "$WT/app.py"; out=$(factory-review r1 2>&1); t "dirty tree: refused" "$out" "not committed"; git -C "$WT" checkout -q -- app.py
out=$(cd "$WT" && factory-review r1 2>&1); t "run in a request worktree: refused" "$out" "request worktree"
out=$(factory-review r1 2>&1); echo "$out" | head -14 | sed 's/^/     /'
t "review prepares" "$out" "factory-review: REVIEW"
HEAD_SHA=$(git -C "$H" rev-parse refs/heads/factory/r1); BASE_SHA=$(git -C "$H" merge-base origin/dev "$HEAD_SHA")
t "prints the full head SHA" "$out" "HEAD_SHA $HEAD_SHA"
t "prints the full base SHA" "$out" "BASE_SHA $BASE_SHA"
t "rules A lists the AGENTS.md files" "$out" "RULES_A: AGENTS.md svc/AGENTS.md"
t "rules B lists coding standards" "$out" "coding-standards.md"
t "target is origin/dev" "$out" "TARGET origin/dev"
for role in rules-a rules-b bugs history; do
  b=$(factory-review r1 --brief $role 2>&1)
  t "brief $role names an agent" "$b" "AGENT: factory-review-"
  t "brief $role pins the SHAs" "$b" "$HEAD_SHA"
  t "brief $role forbids pre-existing and nitpicks" "$b" "exists before the change"
  t "brief $role has the answer format" "$b" "ISSUE | <path>"
  t "brief $role mentions the understanding file" "$b" "r1-understanding.md"
done
b=$(factory-review r1 --brief rules-b 2>&1); t "rules-b has the surgical changes check" "$b" "surgical changes"
b=$(factory-review r1 --brief rules-a 2>&1); t "rules-a lists svc/AGENTS.md" "$b" "svc/AGENTS.md"
out=$(factory-review r1 --brief score 2>&1); t "score brief needs the candidate file" "$out" "no candidate file"
mkdir -p "$H/.factory/review"; printf 'C1 | svc/calc.py | 10-11 | rule | no docstring\n' > "$H/.factory/review/r1-candidates.md"
b=$(factory-review r1 --brief score 2>&1); t "score brief" "$b" "SCORE | <id>"; t "score brief has threshold 80" "$b" "score of 80 or more"
b=$(factory-review r1 --brief bogus 2>&1); t "unknown role: usage" "$b" "usage"
# links: local remote
l=$(factory-review r1 --link svc/calc.py 10 11 2>&1); t "link on a local remote" "$l" "svc/calc.py:10-11 @ $HEAD_SHA"
# links: GitLab and GitHub style URLs (the push URL is set only for the test)
git -C "$H" remote set-url --push origin git@gitlab.example.com:acme/svc.git
l=$(factory-review r1 --link svc/calc.py 10 11 2>&1); t "gitlab link" "$l" "https://gitlab.example.com/acme/svc/-/blob/$HEAD_SHA/svc/calc.py#L9-12"
git -C "$H" remote set-url --push origin https://git.corp.example/acme/svc.git
l=$(factory-review r1 --link svc/calc.py 10 11 2>&1); t "host with no gitlab in the name is GitLab" "$l" "https://git.corp.example/acme/svc/-/blob/$HEAD_SHA/"
git -C "$H" remote set-url --push origin git@github.com:acme/svc.git
l=$(factory-review r1 --link svc/calc.py 10 11 2>&1); t "github link" "$l" "https://github.com/acme/svc/blob/$HEAD_SHA/svc/calc.py#L9-L12"
git -C "$H" remote set-url --push origin "$T/remote.git"
l=$(factory-review r1 --link ../x 1 2>&1); t "link refuses a bad path" "$l" "does not link"
l=$(factory-review r1 --link svc/nope.py 1 2>&1); t "link refuses a file that is not at the SHA" "$l" "not a file at"
l=$(factory-review r1 --link svc/calc.py 99 100 2>&1); t "link refuses lines outside the file" "$l" "outside the file"
# the review agents' git commands work on the pinned SHAs from the home folder
cd "$H"
git diff "$BASE_SHA" "$HEAD_SHA" --stat >/dev/null; ok $? "git diff on SHAs works from the home"
git show "$HEAD_SHA:svc/calc.py" >/dev/null; ok $? "git show SHA:path works from the home"
git blame -s "$BASE_SHA..$HEAD_SHA" -- svc/calc.py | head -3 | grep -q .; ok $? "git blame -s BASE..HEAD works from the home"
git log -n 5 "$BASE_SHA" -- AGENTS.md >/dev/null; ok $? "git log -n BASE -- path works"
# record
out=$(factory-review r1 --done 2 1 1 2>&1); t "round 2 before round 1 is refused" "$out" "not the next round"
out=$(factory-review r1 --done 1 2 3 2>&1); t "record round 1" "$out" "recorded round 1"
grep -q "^review=$HEAD_SHA round=1 kept=2 dropped=3" "$H/.factory/requests/r1"; ok $? "request file has the review line"
out=$(factory-review r1 2>&1); t "same commit again: skipped" "$out" "already reviewed"
# a fix commit: round 2
echo "x = 1" >> "$WT/svc/calc.py"; for i in 1 2 3 4 5 6; do echo "y$i = $i" >> "$WT/svc/calc.py"; done
git -C "$WT" commit -qam "T-2: fix"; git -C "$WT" notes --ref=factory add -m "Verdict: APPROVE" HEAD
out=$(factory-review r1 2>&1); t "round 2 is prepared after a new commit" "$out" "ROUND 2 of 2"
out=$(factory-review r1 --done 2 0 1 2>&1); t "record round 2" "$out" "recorded round 2"
echo "z = 1" >> "$WT/svc/calc.py"; git -C "$WT" commit -qam "T-3: more"; git -C "$WT" notes --ref=factory add -m "Verdict: APPROVE" HEAD
out=$(factory-review r1 2>&1); t "round 3 is refused" "$out" "do not start another round"
out=$(factory-review r1 --done 3 0 0 2>&1); t "recording round 3 is refused" "$out" "at most 2"
# trivial change skip
cd "$H"; cp $KIT_OUT/templates/task-template.md .factory/tasks/T-9.md; c=$(factory-approve --show T-9 | sed -n 's/^Approval code: //p'); factory-approve T-9 --code "$c" >/dev/null
factory-run --start r2 >/dev/null 2>&1; W2=$T/proj/r2; echo "# c" >> "$W2/app.py"; git -C "$W2" commit -qam "T-9: tiny"; git -C "$W2" notes --ref=factory add -m "Verdict: APPROVE" HEAD
out=$(factory-review r2 2>&1); t "tiny change (fewer than 6 lines) is skipped" "$out" "SKIP: trivial change (1 changed lines"
# the helper never pushes or posts
! grep -nE 'git push|glab |gh |curl|wget' $KIT_OUT/bin/factory-review | grep -v '^[0-9]*:#' | grep -q .; ok $? "factory-review has no push, gh, glab or network command"
echo; echo "$pass passed, $failn failed"; [ "$failn" = 0 ]
