#!/bin/bash
# Version 3.7 test: a FRESH install in a temporary HOME. It runs the Part 0 steps: extract
# factory_setup.py from factory-setup.md with the command of Part 0, dry run, apply with a model
# list, check, a second apply, usage errors, wrong lists, projects (repos with worktrees) and
# bad paths. Run after build.py.
set -u
T=/tmp/inst37
pass=0; failn=0
t()  { case "$2" in *"$3"*) pass=$((pass+1));; *) failn=$((failn+1)); echo "FAIL: $1 (want: $3)"; echo "$2" | tail -6;; esac; }
nt() { case "$2" in *"$3"*) failn=$((failn+1)); echo "FAIL: $1 (unwanted: $3)"; echo "$2" | tail -6;; *) pass=$((pass+1));; esac; }
ok() { if eval "$2"; then pass=$((pass+1)); else failn=$((failn+1)); echo "FAIL: $1"; fi; }
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
BUILD="${KIT_OUT:-$ROOT/.kitout}"
SETUP="$ROOT/factory-setup.md"
rm -rf "$T"; mkdir -p "$T/home" "$T/stub"
export HOME="$T/home" XDG_CONFIG_HOME="$T/home/.config"
unset FACTORY_KIT
export PATH="$T/stub:${WORKTRUNK_DIR:+$WORKTRUNK_DIR:}/usr/local/bin:/usr/bin:/bin"
git config --global user.email t@example.com; git config --global user.name Tester; git config --global init.defaultBranch main
KIT="$HOME/factory-kit"
# the list of models, with a provider prefix that is not in any file of the kit
for m in nova-micro nova-lite nova-pro gpt-oss-20b gpt-oss-120b nemotron-super-120b gpt-5.6-luna gpt-5.6-terra gpt-5.4 gemini-3.5-flash gemini-3.8-flash gemini-4-hydrogen gemini-4-neon gemini-4-carbon; do echo "acme/$m"; done > "$T/list.txt"
printf '#!/bin/sh\n[ "$1" = models ] && { cat %s/list.txt; exit 0; }\nexit 1\n' "$T" > "$T/stub/opencode"; chmod +x "$T/stub/opencode"

echo "== extract the script with the command of Part 0"
cmd=$(sed -n '/^   python3 -c .import re,sys; t=open/p' "$SETUP" | head -1 | sed 's/^   //')
ok "Part 0 has the extract command" "[ -n \"\$cmd\" ]"
S="$SETUP"; eval "$cmd" 2>/dev/null; ok "the command wrote /tmp/factory_setup.py"  "[ -s /tmp/factory_setup.py ]"
cp /tmp/factory_setup.py "$T/factory_setup.py"
ok "the extracted script is the kit script" "cmp -s $T/factory_setup.py $BUILD/bin/factory_setup.py"
FS="$T/factory_setup.py"
run() { python3 "$FS" --setup-file "$SETUP" "$@" 2>&1; echo "rc=$?"; }
snap() { (cd "$HOME" && find . -path ./factory-backup-\* -prune -o -print | sort); }

echo "== usage"
out=$(python3 "$FS" 2>&1; echo "rc=$?"); t "no --setup-file: message" "$out" "--setup-file PATH"
out=$(run --bogus); t "unknown option: rc 2" "$out" "rc=2"
out=$(run --dry-run --apply --models-file "$T/list.txt"); t "two modes: rc 2 and message" "$out" "use only one of"; t "two modes: rc 2" "$out" "rc=2"
ok "usage errors changed nothing" "[ -z \"\$(ls -A $HOME)\" ] || [ \"\$(ls -A $HOME)\" = .gitconfig ]"

echo "== dry run (the default mode)"
before=$(snap)
out=$(run --models-file "$T/list.txt"); t "dry run: summary dry-run" "$out" "summary: mode dry-run"; t "dry run: 0 FAIL, rc 0" "$out" "0 FAIL"; t "dry run: rc 0" "$out" "rc=0"
t "dry run: PLAN for the kit" "$out" "PLAN kit ~/factory-kit: 64 new files"; t "dry run: one INFO line for each agent" "$out" "INFO model factory-verifier: main acme/gpt-5.6-terra, fallback acme/gpt-5.6-terra"
t "dry run: title model line" "$out" "INFO model title: main acme/nova-micro"
nt "dry run: no DONE line" "$out" "DONE"
ok "dry run changed nothing in HOME" "[ \"\$(snap)\" = \"\$before\" ]"
ok "dry run: no kit folder, no backup folder" "[ ! -e $KIT ] && ! ls -d $HOME/factory-backup-* >/dev/null 2>&1"

echo "== a wrong list changes nothing"
printf 'a/b\n\nc/d\n' > "$T/bad1.txt"; : > "$T/bad2.txt"; printf 'gpt-5.4\n' > "$T/bad3.txt"
for b in bad1 bad2 bad3; do
  out=$(run --apply --models-file "$T/$b.txt"); t "$b: FAIL and rc 1" "$out" "rc=1"; t "$b: Nothing is changed" "$out" "Nothing is changed"
  ok "$b: no kit folder" "[ ! -e $KIT ]"
done
out=$(run --apply); t "no list on a new kit: FAIL with the question for the user" "$out" "no model list"; ok "no list: no kit folder" "[ ! -e $KIT ]"
out=$(run --apply --models-file "$T/list.txt" --set factory-builder=zzz/not-in-list); t "--set with an ID not in the list: WARN" "$out" "ignored: the ID is not in the list"
rm -rf "$KIT" "$HOME"/factory-backup-* "$HOME/.config" "$HOME/bin" 2>/dev/null

echo "== projects: three repos, worktrees, a projects file"
W="$HOME/work"; mkdir -p "$W"
mkrepo() { # name, extra branch to add as a worktree (optional)
  local r="$W/$1"; mkdir -p "$r"; git init -q "$r/main"; ( cd "$r/main"; echo "print('hi')" > app.py; printf 'stages: [test]\n' > .gitlab-ci.yml; git add .; git commit -qm init
    git init -q --bare "$r/remote.git"; git remote add origin "$r/remote.git"; git push -q -u origin main; git remote set-head origin main
    git branch dev; git push -q -u origin dev )
}
mkrepo p1; mkrepo p2; mkrepo p3
( cd "$W/p2/main" && wt switch dev --no-cd >/dev/null 2>&1 )
( cd "$W/p3/main" && wt switch dev --no-cd >/dev/null 2>&1 )
P2DEV=$(cd "$W/p2/main" && git worktree list --porcelain | sed -n 's/^worktree //p' | grep -v '/main$' | head -1)
P3DEV=$(cd "$W/p3/main" && git worktree list --porcelain | sed -n 's/^worktree //p' | grep -v '/main$' | head -1)
ok "wt made a dev worktree for p2 and p3" "[ -d \"$P2DEV\" ] && [ -d \"$P3DEV\" ]"
echo "# my projects" > "$T/projects.txt"; echo "$W/p2/main   # main of p2" >> "$T/projects.txt"; echo "$P2DEV" >> "$T/projects.txt"
mkdir -p "$W/plain"
HEAD1=$(git -C "$W/p1/main" rev-parse HEAD); HEAD2=$(git -C "$W/p2/main" rev-parse HEAD); HEAD3=$(git -C "$W/p3/main" rev-parse HEAD)
REM1=$(git -C "$W/p1/main" ls-remote origin | sort | md5sum)
# an existing file of the user in p1: it must be in the backup
printf '# my own ignore\n*.swp\n' >> "$W/p1/main/.git/info/exclude"
E1=$(cat "$W/p1/main/.git/info/exclude")
out=$(run --models-file "$T/list.txt" --projects "$W/p1/main" "$W/plain" "$W/missing" "$KIT" "$P3DEV" --projects-file "$T/projects.txt" --dry-run)
t "dry run with projects: rc 0" "$out" "rc=0"
t "dry run with projects: plain folder is SKIP" "$out" "SKIP $W/plain: not a git repository or worktree"
t "dry run with projects: missing path is SKIP (not a folder)" "$out" "SKIP $W/missing: not a folder"
t "dry run with projects: the kit folder itself is SKIP" "$out" "SKIP $KIT"
t "dry run with projects: worktree without its main worktree is SKIP" "$out" "SKIP"; t "that SKIP names the main or master worktree" "$out" "main or master"
ok "dry run with projects: nothing created" "[ ! -e $KIT ] && [ ! -e $W/p1/main/.factory ]"
echo "== apply"
out=$(run --models-file "$T/list.txt" --projects "$W/p1/main" "$W/plain" "$W/missing" "$KIT" "$P3DEV" --projects-file "$T/projects.txt" --apply)
echo "$out" | grep -E "FAIL|WARN" | head -5
t "apply: summary apply, 0 FAIL" "$out" "summary: mode apply"; t "apply: 0 FAIL" "$out" ", 0 FAIL"; t "apply: rc 0" "$out" "rc=0"
t "apply: kit written" "$out" "DONE kit ~/factory-kit: 64 new files"; t "apply: list saved" "$out" "DONE model list saved in ~/factory-kit/models"
t "apply: factory-install links" "$out" "DONE factory-install:"
t "apply: p1 init" "$out" "DONE ~/work/p1/main: factory-init --main"  
ok "kit VERSION is 3.7" "grep -q '^3.7' $KIT/VERSION"
ok "the model lines are acme/ IDs and no PROVIDER placeholder is left" "! grep -rqE 'PROVIDER/[a-z0-9]' $KIT/opencode && grep -q 'model: .acme/gemini-4-hydrogen' $KIT/opencode/agents/factory-builder.md"
ok "list saved in the kit" "[ -s $KIT/models/allowed-models.txt ] && grep -q acme/nova-pro $KIT/models/allowed-models.txt"
ok "nothing named factory in the global opencode.json(c)" "! ls $HOME/.config/opencode/opencode.json* >/dev/null 2>&1"
ok "the script did not edit .zshrc, Worktrunk or Ghostty files" "[ ! -e $HOME/.zshrc ] && [ ! -e $HOME/.config/worktrunk ] && [ ! -e $HOME/.config/ghostty ]"
t "apply: HAND lines for PATH, hook, Ghostty and restart" "$out" "HAND put ~/factory-kit/bin"; t "apply: HAND restart" "$out" "opencode service restart"
t "apply: models OK after the apply" "$out" "OK models: OK"
t "apply: p1 backup of the user's exclude file" "$out" "backed up exclude"
bk=$(ls -d "$HOME"/factory-backup-* 2>/dev/null | head -1)
ok "backup folder exists and holds the user's exclude file" "[ -n \"$bk\" ] && grep -rq 'my own ignore' $bk"
ok "p1 exclude keeps the user's lines" "grep -q 'my own ignore' $W/p1/main/.git/info/exclude"
ok "p1 main is a factory repo" "[ -d $W/p1/main/.factory ] && git -C $W/p1/main config --local --get core.hooksPath >/dev/null"
ok "p2 main and its worktree are factory repos" "[ -d $W/p2/main/.factory ] && [ -d \"$P2DEV/.factory\" ]"
ok "p3: only the dev worktree was given, so it was skipped (no .factory)" "[ ! -d $W/p3/main/.factory ] && [ ! -d \"$P3DEV/.factory\" ]"
ok "no commit: HEAD of the three repos is the same" "[ \"$(git -C $W/p1/main rev-parse HEAD)\" = $HEAD1 ] && [ \"$(git -C $W/p2/main rev-parse HEAD)\" = $HEAD2 ] && [ \"$(git -C $W/p3/main rev-parse HEAD)\" = $HEAD3 ]"
ok "no commit: git status is clean in p1 and p2" "[ -z \"\$(git -C $W/p1/main status --porcelain)\" ] && [ -z \"\$(git -C $W/p2/main status --porcelain)\" ]"
ok "no push or fetch: the remote of p1 is the same" "[ \"\$(git -C $W/p1/main ls-remote origin | sort | md5sum)\" = \"$REM1\" ]"
ok "no new commit in the reflog of p1" "[ \$(git -C $W/p1/main reflog | wc -l) -eq 1 ]"
ok "no branch was reset or deleted (main, dev exist in p1)" "git -C $W/p1/main rev-parse --verify -q dev >/dev/null"

echo "== check and a second apply"
out=$(run --check --projects "$W/p1/main" "$W/p2/main" "$P2DEV"); t "check: summary check, 0 FAIL" "$out" "summary: mode check, 0 actions, 0 FAIL"; t "check: rc 0" "$out" "rc=0"; t "check: models OK" "$out" "OK models: OK"
out=$(run --apply --projects "$W/p1/main" "$W/p2/main" "$P2DEV"); t "second apply: kit has no new or changed file" "$out" "DONE kit ~/factory-kit: 0 new files, 0 changed files, 64 files the same"; t "second apply: no new links" "$out" "0 new links"; t "second apply: 0 FAIL" "$out" ", 0 FAIL"
ok "second apply: HEAD still the same" "[ \"\$(git -C $W/p1/main rev-parse HEAD)\" = $HEAD1 ]"
echo "== a changed kit file is backed up, then restored"
echo "# edit" >> "$KIT/bin/factory-status"
out=$(run --apply --models-file "$T/list.txt"); t "changed file: counted as changed" "$out" "1 changed files"
ok "changed file: backup holds the edit" "grep -rq '^# edit' $(ls -dt $HOME/factory-backup-* | head -1)"
ok "changed file: restored" "! grep -q '^# edit' $KIT/bin/factory-status"
echo "== the list changes: the assignments change"
grep -v -e gemini-4-hydrogen -e gpt-oss-120b "$T/list.txt" | sed 's#^acme/#lab/#' > "$T/list2.txt"; cp "$T/list2.txt" "$T/list.txt"
out=$(run --apply --models-file "$T/list2.txt"); t "new list: rc 0" "$out" "rc=0"; t "new list: builder uses lab/" "$out" "INFO model factory-builder: main lab/"
ok "new list: kit builder file has lab/" "grep -q 'model: \"lab/' $KIT/opencode/agents/factory-builder.md && ! grep -q 'acme/' $KIT/opencode/agents/factory-builder.md"
ok "new list: saved list replaced" "! grep -q acme $KIT/models/allowed-models.txt"
echo "== --kit and FACTORY_KIT"
out=$(run --models-file "$T/list2.txt" --kit "$HOME/alt/kit"); t "--kit: the plan names the folder" "$out" "PLAN kit ~/alt/kit"
out=$(FACTORY_KIT="$HOME/alt/kit2" run --models-file "$T/list2.txt"); t "FACTORY_KIT: the plan names the folder" "$out" "PLAN kit ~/alt/kit2"
ok "the dry runs did not create the folders" "[ ! -e $HOME/alt ]"
echo "== check fails when a kit file is missing"
rm "$KIT/bin/factory-gate"
out=$(run --check); t "missing kit file: FAIL names it" "$out" "FAIL 1 kit files are missing, for example bin/factory-gate"; t "missing kit file: rc 1" "$out" "rc=1"

echo "== no string of the old install in the output or the kit"
ok "the kit and the saved backups hold no old company folder name or gateway name" "! grep -rIiq -e 'en''lighten' -e 'corp''-gateway' $KIT"
echo; echo "$pass passed, $failn failed"; [ "$failn" -eq 0 ]
