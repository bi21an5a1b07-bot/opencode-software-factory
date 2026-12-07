#!/bin/bash
# shellcheck disable=SC2164,SC2319,SC2012,SC2069,SC2181,SC2028
# Tests of the factory 3.5 pstack items on the scratch repo (local bare remote, stub glab, gh,
# ssh, opencode): factory-review --approve-fix (no click for the one review fix task),
# factory-log, factory-ship --body-file, factory-status --models, factory-run repro.
# Run after build.py. It runs setup33.sh itself (resets /tmp/t33).
set -u
bash "$(dirname "${BASH_SOURCE[0]:-$0}")/setup33.sh" >/dev/null 2>&1 || { echo "setup33 failed"; exit 1; }
. "$(dirname "${BASH_SOURCE[0]:-$0}")/env33.sh"
T=/tmp/t33; S=$T/stub; H=$T/proj/dev; mkdir -p "$S"
pass=0; failn=0
ok() { if [ "$1" = 0 ]; then pass=$((pass+1)); echo "ok   $2"; else failn=$((failn+1)); echo "FAIL $2"; fi; }
has() { printf '%s\n' "$1" | grep -qF -- "$2"; }
t() { if has "$2" "$3"; then ok 0 "$1"; else ok 1 "$1 (wanted '$3', got: $(printf '%s' "$2" | head -c 400))"; fi; }
nt() { if has "$2" "$3"; then ok 1 "$1 (found '$3')"; else ok 0 "$1"; fi; }
cd "$H"
mkreq() { # name: approved task, branch with one commit and an APPROVE note, lock released
  cp $KIT_OUT/templates/task-template.md ".factory/tasks/T-$1.md"
  c=$(factory-approve --show "T-$1" | sed -n 's/^Approval code: //p'); factory-approve "T-$1" --code "$c" >/dev/null
  factory-run --start "$1" >/dev/null 2>&1; factory-run "$1" "T-$1" build >/dev/null; cd "../$1" || return
  echo "print('$1')" >> app.py; git commit -qam "T-$1: $1" 2>&1 >/dev/null
  git notes --ref=factory add -m "Verdict: APPROVE" HEAD; cd "$H"; factory-run --release "$1" >/dev/null
}
fixtask() { # id acs-line [reviewfix-line]
  { echo "# $1: fix"; echo "Spec: S-1        Route: weak        Merge danger: two-way"; echo "ACs: $2"
    [ -z "${3:-}" ] || echo "$3"; echo "## Change"; echo "- Files: app.py"; } > ".factory/tasks/$1.md"
}
rf() { factory-review "$@" 2>&1; }
echo "== review fix without a click (factory-review --approve-fix)"
mkreq f1; mkreq f2; mkreq f3; mkreq f4
fixtask FX-1 "AC-1, AC-2" "Review-fix: round 1"
out=$(rf f1 --approve-fix FX-1); t "no review round yet: refused" "$out" "no review round is recorded"
rf f1 --done 1 2 3 >/dev/null
fixtask FX-1 "AC-1, AC-2"
out=$(rf f1 --approve-fix FX-1); t "task without the Review-fix line: refused" "$out" "no line \"Review-fix: round 1\""
[ ! -f .factory/approved/FX-1.md ]; ok $? "not approved after that refusal"
fixtask FX-1 "AC-1, AC-2, AC-3" "Review-fix: round 1"
out=$(rf f1 --approve-fix FX-1); t "more ACs than kept issues: refused" "$out" "lists 3 ACs"
fixtask FX-1 "AC-1, AC-2" "Review-fix: round 1"
out=$(rf f1 --approve-fix 'T f1'); t "bad task ID: refused" "$out" "bad task ID"
out=$(rf f1 --approve-fix T-nope); t "missing task file: refused" "$out" "not found"
out=$(rf f1 --approve-fix FX-1); t "good fix task: approved, no click" "$out" "approved as the review fix task"
cmp -s .factory/tasks/FX-1.md .factory/approved/FX-1.md; ok $? "the task is copied to .factory/approved/"
grep -q '^fix_task=FX-1 round=1' .factory/requests/f1; ok $? "fix_task= is in the request file"
out=$(rf f1 --approve-fix FX-1); t "same task again: refused" "$out" "has a fix task already"
fixtask FX-1b "AC-1" "Review-fix: round 1"
out=$(rf f1 --approve-fix FX-1b); t "a second fix task: refused" "$out" "One fix task only"
out=$(factory-run f1 FX-1 build 2>&1); t "the fix task runs (factory-run accepts it)" "$out" "AGENT: factory-builder"; factory-run --release f1 >/dev/null
rf f1 --done 2 1 0 >/dev/null
out=$(rf f1 --approve-fix FX-1b); t "after round 2: refused (no third round)" "$out" "No fix task and no third round"
out=$(rf f1 --done 3 1 0); t "round 3 cannot be recorded" "$out" "at most 2 review rounds"
# a normal task still needs the approval
cp $KIT_OUT/templates/task-template.md .factory/tasks/T-n1.md
out=$(factory-run f1 T-n1 build 2>&1); t "a normal task without approval: factory-run refuses" "$out" "not approved"
fixtask T-n1 "AC-1" "Review-fix: round 1"
out=$(rf f1 --approve-fix T-n1); t "a Review-fix line cannot approve a task outside the rules" "$out" "REFUSED"
[ ! -f .factory/approved/T-n1.md ]; ok $? "no approval file for it"
# branch moved after the review
rf f2 --done 1 1 0 >/dev/null
( cd "$T/proj/f2" && echo more >> app.py && git commit -qam "T-f2: more" )
fixtask FX-2 "AC-1" "Review-fix: round 1"
out=$(rf f2 --approve-fix FX-2); t "branch moved since the review: refused" "$out" "moved since the review"
# kept 0
rf f3 --done 1 0 4 >/dev/null; fixtask FX-3 "AC-1" "Review-fix: round 1"
out=$(rf f3 --approve-fix FX-3); t "kept 0: refused" "$out" "kept no issue"
# the orchestrator may run it, the other agents may not; the click rule stays for approvals
OA=$KIT_OUT/opencode/agents/factory-orchestrator.md
grep -q '"resource": "factory-review \*", "effect": "allow"' $OA; ok $? "orchestrator allow rule for factory-review"
grep -q '"resource": "factory-approve \* --code \*", "effect": "ask"' $OA; ok $? "factory-approve stays an ask rule for normal tasks"

echo "== factory-log"
out=$(factory-log f4 plan "Use shape B" "less code" "spec S-1" "approved" 2>&1); t "writes a row" "$out" "row 1 written"
F=.factory/decisions/f4.tsv
[ "$(head -n 1 $F | tr '\t' '|')" = "time|phase|decision|why|evidence|result" ]; ok $? "header row"
out=$(factory-log f4 review "=SUM(A1)" "tab	and newline
in cell" "e" "r" 2>&1); t "second row" "$out" "row 2 written"
[ "$(wc -l < $F | tr -d ' ')" = 3 ]; ok $? "append only: 3 lines"
[ "$(awk -F '\t' 'NR==3 {print NF}' $F)" = 6 ]; ok $? "tabs and line breaks cannot add cells (6 fields)"
awk -F '\t' 'NR==3 {print $3}' $F | grep -q "^'=SUM"; ok $? "a leading = gets a quote"
out=$(factory-log f4 plan "x" "glpat-abcdefghij" "e" "r" 2>&1); t "token-like text is refused" "$out" "looks like a token"
[ "$(wc -l < $F | tr -d ' ')" = 3 ]; ok $? "refused row not written"
out=$(factory-log f4 nonsense a b c d 2>&1); t "bad phase: usage" "$out" "usage"
out=$(factory-log f4 plan a b c 2>&1); t "wrong cell count: usage" "$out" "usage"
out=$(factory-log 'Bad Name' plan a b c d 2>&1); t "bad request name: usage" "$out" "usage"
out=$(cd "$T/proj/f4" && factory-log f4 plan a b c d 2>&1); t "refused in a request worktree" "$out" "request worktree"
git -C "$H" status --porcelain | grep -q decisions; [ $? -ne 0 ]; ok $? "the log is not in git status"
for a in builder builder-strong verifier planner reviewer review-bugs; do grep -q '"resource": "\*factory-log\*", "effect": "deny"' $KIT_OUT/opencode/agents/factory-$a.md; ok $? "factory-$a denies factory-log"; done
grep -q '"resource": "factory-log \*", "effect": "allow"' $OA; ok $? "orchestrator allow of factory-log"
python3 - "$OA" <<'PY'
import json,sys
l=[x for x in open(sys.argv[1]) if x.startswith('permissions:')][0][len('permissions:'):]
r=json.loads(l)
i=[k for k,x in enumerate(r) if x['resource']=='factory-log *'][0]; d=[k for k,x in enumerate(r) if x['resource']=='*factory-log*'][0]
sys.exit(0 if i>d else 1)
PY
ok $? "orchestrator allow comes after the deny (last match wins)"

echo "== factory-run repro"
mkreq rp1
out=$(factory-run rp1 T-rp1 repro 2>&1); t "repro prints the verifier call" "$out" "AGENT: factory-verifier"
t "repro description" "$out" "DESCRIPTION: rp1 T-rp1 repro"
t "repro prompt" "$out" "Repro request for the review of task T-rp1"
t "repro sets the lock" "$out" "lock set"
out=$(factory-run rp1 T-rp1 repro 2>&1); t "repro refused while the lock is set" "$out" "subagent works"
factory-run --release rp1 >/dev/null
[ -f $KIT_OUT/opencode/commands/factory-repro.md ]; ok $? "command file factory-repro.md exists"
grep -q "REPRO MODE" $KIT_OUT/opencode/agents/factory-verifier.md; ok $? "verifier prompt has REPRO MODE"

echo "== factory-ship --body-file"
cat > $T/remote.git/hooks/pre-receive <<'H2'
#!/bin/sh
i=0; c=0; while [ "$i" -lt "${GIT_PUSH_OPTION_COUNT:-0}" ]; do eval "o=\$GIT_PUSH_OPTION_$i"; printf "push option: %s\n" "$o" >&2; case "$o" in merge_request.create) c=1;; esac; i=$((i+1)); done
cat >/dev/null
[ "$c" = 1 ] && { echo "View merge request for x:" >&2; echo "  https://gitlab.example.com/acme/svc/-/merge_requests/31" >&2; }
exit 0
H2
chmod +x $T/remote.git/hooks/pre-receive; git -C $T/remote.git config receive.advertisePushOptions true
cat > $S/glab <<'G2'
#!/bin/sh
{ echo "glab-call"; for a; do echo "ARG:$a"; done; } >> /tmp/t33/stub/glab.log
case "$1 $2" in
 "mr list") echo '[]';;
 "mr create") echo "https://gitlab.example.com/acme/svc/-/merge_requests/77";;
esac
G2
cat > $S/gh <<'G3'
#!/bin/sh
{ echo "gh-call"; for a; do echo "ARG:$a"; done; } >> /tmp/t33/stub/gh.log
case "$1 $2" in "pr view") exit 1;; "pr create") echo "https://github.com/acme/svc/pull/9";; esac
G3
cat > $S/ssh <<'S2'
#!/bin/sh
for last; do :; done
case "$last" in *upload-pack*) exec git-upload-pack /tmp/t33/remote.git;; *receive-pack*) exec git-receive-pack /tmp/t33/remote.git;; esac
exit 1
S2
chmod +x $S/glab $S/gh $S/ssh; mkdir -p $T/empty
good_body() { mkdir -p .factory/review; cat > ".factory/review/$1-mr.md" <<'B'
## Why
Orders need a cancel button.

## What changed
- app.py: cancel handler.

## Scope
Only app.py. Not in scope: refunds.

## Blast Radius
No other caller. Level 3: read the code.

## Verification
- Ran: pytest. Not verified: live service.
B
}
run() { PATH="$1:$PATH" factory-ship "$2" --title "feat(app): add cancel" "${@:3}" 2>&1; echo "rc=$?"; }
git -C $H config --local --unset factory.forge 2>/dev/null; git pull -q --ff-only 2>/dev/null
for r in b1 b2 b3 b4 b5 b6 b7 b8 b9 b10 b11 b12 b13 b14 b15; do mkreq $r; done
good_body b1; rm -f $S/glab.log
out=$(run $S b1 --body-file .factory/review/b1-mr.md); t "glab path with a body: rc 0" "$out" "rc=0"; t "path glab" "$out" "path: glab"
t "glab got the body: Why" "$(cat $S/glab.log)" "ARG:## Why"; t "glab got the body: Verification" "$(cat $S/glab.log)" "## Verification"
t "glab got the factory line after the body" "$(cat $S/glab.log)" "Factory request b1. Verified and reviewed by the factory at"
t "glab got the title" "$(cat $S/glab.log)" "ARG:feat(app): add cancel"
nt "no push option description on the glab path" "$out" "merge_request.description"
# no body: today's text only
rm -f $S/glab.log; out=$(run $S b8); t "no --body-file: rc 0" "$out" "rc=0"
[ "$(grep -c '^ARG:## ' $S/glab.log)" = 0 ]; ok $? "no body: no heading in the description (3.4 text)"
t "no body: the factory line" "$(cat $S/glab.log)" "ARG:Factory request b8. Verified and reviewed by the factory at"
# relative path and the optional Tradeoffs section
good_body b9; sed -i.x 's/^## Blast Radius/## Tradeoffs\nSimple, not fast.\n\n## Blast Radius/' .factory/review/b9-mr.md; rm -f .factory/review/b9-mr.md.x
out=$(run $S b9 --body-file .factory/review/b9-mr.md); t "optional Tradeoffs section accepted" "$out" "rc=0"
# fallback: glab missing, body goes into the push option with \n
good_body b3
out=$(run $T/empty b3 --body-file .factory/review/b3-mr.md); t "fallback with a body: rc 0" "$out" "rc=0"; t "fallback path named" "$out" "path: push options (fallback: glab is not installed)"
t "push option carries the description" "$out" 'push option: merge_request.description=## Why\nOrders need a cancel button.\n\n## What changed'
t "fallback description ends with the factory line" "$out" 'Accepted by the user.'
nt "fallback: no raw line break inside the option" "$(printf '%s' "$out" | grep 'merge_request.description=' | head -n 1 | grep -c 'Why$')" "1"
# fallback with a backslash in the body
good_body b4; echo 'Path C:\temp\new' >> .factory/review/b4-mr.md; sed -i.x 's/^- Ran: pytest\./- Ran: pytest./' .factory/review/b4-mr.md; rm -f .factory/review/b4-mr.md.x
out=$(run $T/empty b4 --body-file .factory/review/b4-mr.md); t "backslash on the push option path: warned" "$out" "the body has a backslash"
t "backslash: push still happens (rc 0)" "$out" "rc=0"
nt "backslash: no description option" "$out" "merge_request.description"
# glab path accepts a backslash
out=$(run $S b4 --body-file .factory/review/b4-mr.md); t "backslash on the glab path is fine" "$out" "rc=0" 2>/dev/null || true
# refusals before any push
rs() { git -C $T/remote.git rev-parse --verify -q "refs/heads/factory/$1" >/dev/null 2>&1; }
good_body b5; for i in $(seq 1 35); do echo "line $i" >> .factory/review/b5-mr.md; done
out=$(run $S b5 --body-file .factory/review/b5-mr.md); t "over 40 lines: refused" "$out" "longer than 40 lines"; t "over 40 lines: rc 1" "$out" "rc=1"
rs b5; [ $? -ne 0 ]; ok $? "over 40 lines: nothing pushed"
good_body b6; grep -v '^## Scope' .factory/review/b6-mr.md > $T/x && mv $T/x .factory/review/b6-mr.md
out=$(run $S b6 --body-file .factory/review/b6-mr.md); t "missing section: refused" "$out" "headings are wrong"; rs b6; [ $? -ne 0 ]; ok $? "missing section: nothing pushed"
good_body b7; printf '## Why\nx\n## Verification\ny\n## What changed\nz\n## Scope\ns\n## Blast Radius\nb\n' > .factory/review/b7-mr.md
out=$(run $S b7 --body-file .factory/review/b7-mr.md); t "wrong order: refused" "$out" "headings are wrong"
good_body b10; echo '## Extra' >> .factory/review/b10-mr.md
out=$(run $S b10 --body-file .factory/review/b10-mr.md); t "extra heading: refused" "$out" "headings are wrong"
good_body b11; echo 'token glpat-abcdefghijklmnop' >> .factory/review/b11-mr.md
out=$(run $S b11 --body-file .factory/review/b11-mr.md); t "token-like text: refused" "$out" "token-like text"; rs b11; [ $? -ne 0 ]; ok $? "token: nothing pushed"
good_body b12; cp .factory/review/b12-mr.md /tmp/b12-mr.md
out=$(run $S b12 --body-file /tmp/b12-mr.md); t "file outside .factory/review: refused" "$out" "must be in"
good_body b13; ln -sf b13-mr.md .factory/review/link-mr.md
out=$(run $S b13 --body-file .factory/review/link-mr.md); t "symlink: refused" "$out" "not a plain file"
out=$(run $S b13 --body-file .factory/review/nope.md); t "missing file: refused" "$out" "not a plain file"
good_body b14; head -c 7000 /dev/zero | tr '\0' 'a' >> .factory/review/b14-mr.md
out=$(run $S b14 --body-file .factory/review/b14-mr.md); t "over 6000 bytes: refused" "$out" "6000 bytes"
out=$(PATH="$S:$PATH" factory-ship b15 --body-file 2>&1; echo "rc=$?"); t "--body-file without a value: usage rc 2" "$out" "rc=2"
# GitHub path with a body
good_body b2; seturl() { git -C $H remote set-url origin "$1"; }
export GIT_SSH_COMMAND=$S/ssh; seturl git@github.com:acme/svc.git; rm -f $S/gh.log
out=$(run $S b2 --body-file .factory/review/b2-mr.md); t "github path with a body: rc 0" "$out" "rc=0"
t "gh got the body" "$(cat $S/gh.log)" "## What changed"; t "gh got the factory line" "$(cat $S/gh.log)" "Factory request b2. Verified and reviewed by the factory at"
seturl "$T/remote.git"; unset GIT_SSH_COMMAND
# exit 5 path still works with a body (glab create fails)
cat > $S/glabfail <<'G4'
#!/bin/sh
case "$1 $2" in "mr list") echo '[]';; "mr create") echo boom >&2; exit 1;; esac
G4
mkdir -p $T/gf; cp $S/glabfail $T/gf/glab; chmod +x $T/gf/glab
mkreq b16; good_body b16
out=$(run $T/gf b16 --body-file .factory/review/b16-mr.md); t "glab create fails with a body: exit 5 kept" "$out" "rc=5"
t "exit 5 prints the glab command" "$out" "glab mr create --source-branch factory/b16"

echo "== factory-status --models"
A=/tmp/mt/cfg/opencode/agents; mkdir -p $A /tmp/mt/bin /tmp/mt/stub; rm -f $A/*
cp $KIT_OUT/bin/factory-status $KIT_OUT/bin/factory_models.py /tmp/mt/bin/
cat > /tmp/mt/stub/opencode <<'O2'
#!/bin/sh
[ "$1" = models ] && { printf 'google/gemini-3-pro\ngoogle/gemini-3-flash\nopenai/gpt-5\nacme/other-1\n'; exit 0; }
exit 1
O2
chmod +x /tmp/mt/stub/opencode
w() { printf -- '---\ndescription: "x"\nmode: "all"\nmodel: "%s"\n---\nx\n' "$2" > "$A/factory-$1.md"; }
setm() { w orchestrator "$1"; w planner "$1"; w builder "$2"; w builder-strong "$3"; w verifier "$4"; }
ms() { XDG_CONFIG_HOME=/tmp/mt/cfg PATH="/tmp/mt/stub:$PATH" /tmp/mt/bin/factory-status --models 2>&1; echo "rc=$?"; }
cd $H
setm google/gemini-3-pro google/gemini-3-flash google/gemini-3-pro#high openai/gpt-5
out=$(ms); t "Pro builder... Flash builder, GPT verifier: OK" "$out" "models: OK"; t "OK exit 0" "$out" "rc=0"
setm google/gemini-3-pro google/gemini-3-flash google/gemini-3-pro#high google/gemini-3-pro
out=$(ms); t "Gemini Pro verifier and Flash builder are different families: no FAIL" "$out" "rc=0"; nt "no FAIL line" "$out" "FAIL"
t "verifier = strong builder family: WARN" "$out" "WARN the verifier family (gemini-pro) is the same as the strong builder"
setm google/gemini-3-pro google/gemini-3-flash openai/gpt-5 google/gemini-3-flash
out=$(ms); t "Flash verifier = Flash builder: FAIL" "$out" "FAIL the verifier family (gemini-flash) is the same as the builder"; t "FAIL exit 1" "$out" "rc=1"
setm google/gemini-3-pro google/gemini-3-pro google/gemini-3-pro openai/gpt-5
out=$(ms); t "reviewers inherit the family of the builder: WARN" "$out" "factory-review-bugs has no model"; t "that WARN is not a FAIL" "$out" "rc=0"
setm google/gemini-3-pro google/gemini-3-flash openai/gpt-5 acme/missing-9
out=$(ms); t "model not in opencode models: FAIL" "$out" "acme/missing-9, which \"opencode models\" does not list"; t "missing model exit 1" "$out" "rc=1"
setm STRONG_A_PROVIDER/STRONG_A_MODEL#high WEAK_PROVIDER/WEAK_MODEL STRONG_A_PROVIDER/STRONG_A_MODEL#high STRONG_B_PROVIDER/STRONG_B_MODEL#high
out=$(ms); t "placeholders: FAIL" "$out" "still has the placeholder"; t "placeholder exit 1" "$out" "rc=1"
setm google/gemini-3-pro google/gemini-3-flash openai/gpt-5 acme/missing-9
out=$(XDG_CONFIG_HOME=/tmp/mt/cfg /tmp/mt/bin/factory-status --models 2>&1; echo "rc=$?"); t "no opencode: not verified WARN, no FAIL" "$out" "not verified"; nt "no opencode: no list FAIL" "$out" "does not list"
# the agents object of the kit repo config wins over the agent file
mkdir -p /tmp/mt/opencode; cat > /tmp/mt/opencode/factory-repo.jsonc <<'J'
{
  // comment line
  "agents": {
    "title": { "model": "x/y" },
    "factory-verifier": { "model": "openai/gpt-5" },
    // "factory-review-bugs": { "model": "ignored/ignored" }
    "factory-review-bugs": { "model": "acme/other-1" }
  }
}
J
setm google/gemini-3-pro google/gemini-3-flash openai/gpt-5 google/gemini-3-flash
out=$(ms); t "repo config entry for the verifier wins (no FAIL)" "$out" "rc=0"; nt "no verifier FAIL after the override" "$out" "FAIL"
rm -rf /tmp/mt/opencode
out=$(XDG_CONFIG_HOME=/tmp/mt/cfg /tmp/mt/bin/factory-status --summary 2>&1); t "--summary ends the agent lines with models:" "$out" "models:"
cp "$ROOT/src/factory-status" /tmp/mt/bin/factory-status.src
echo; echo "$pass passed, $failn failed"; [ "$failn" = 0 ]
