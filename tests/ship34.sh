#!/bin/bash
# Tests of factory-ship 3.4 (glab path, fallback, forge detection). Needs setup33.sh first.
. "$(dirname "${BASH_SOURCE[0]:-$0}")/env33.sh"
T=/tmp/t33; S=$T/stub; mkdir -p $S
H=$T/proj/dev
# bare remote hook: print push options and a GitLab style link when merge_request.create is set
cat > $T/remote.git/hooks/pre-receive <<'H2'
#!/bin/sh
i=0; c=0; while [ "$i" -lt "${GIT_PUSH_OPTION_COUNT:-0}" ]; do eval "o=\$GIT_PUSH_OPTION_$i"; echo "push option: $o" >&2; case "$o" in merge_request.create) c=1;; esac; i=$((i+1)); done
cat >/dev/null
[ "$c" = 1 ] && { echo "View merge request for x:" >&2; echo "  https://gitlab.example.com/acme/svc/-/merge_requests/31" >&2; }
exit 0
H2
chmod +x $T/remote.git/hooks/pre-receive
git -C $T/remote.git config receive.advertisePushOptions true
# glab stub: GLAB_MODE = ok | listfail | createfail | exists
cat > $S/glab <<'G2'
#!/bin/sh
echo "glab $*" >> /tmp/t33/stub/glab.log
case "$1 $2" in
 "mr list") case "$GLAB_MODE" in listfail) echo "401 Unauthorized" >&2; exit 1;; exists) echo '[{"web_url":"https://gitlab.example.com/acme/svc/-/merge_requests/5","state":"opened"}]';; *) echo '[]';; esac ;;
 "mr create") case "$GLAB_MODE" in createfail) echo "GraphQL: boom" >&2; exit 1;; *) echo "!77 Add feature (factory/x -> dev)"; echo "https://gitlab.example.com/acme/svc/-/merge_requests/77";; esac ;;
esac
G2
chmod +x $S/glab
mkreq() { # name
  cd $H; cp $KIT_OUT/templates/task-template.md .factory/tasks/T-$1.md
  c=$(factory-approve --show T-$1 | sed -n 's/^Approval code: //p'); factory-approve T-$1 --code "$c" >/dev/null
  factory-run --start $1 >/dev/null 2>&1; factory-run $1 T-$1 build >/dev/null; cd ../$1
  echo "print('$1')" >> app.py; git commit -qam "T-$1: $1" 2>&1 >/dev/null
  git notes --ref=factory add -m "Verdict: APPROVE" HEAD; cd $H; factory-run --release $1 >/dev/null
}
# stub-only PATH: no real glab/gh on this box; PATH keeps system tools
run() { PATH="$1:$PATH" GLAB_MODE="$2" factory-ship "$3" --title "Add feature" 2>&1; echo "rc=$?"; }
git -C $H config --local --unset factory.forge 2>/dev/null
cd $H; git pull -q --ff-only 2>/dev/null
rm -f $S/glab.log
for r in g1 g2 g3 g4 g5 g6; do mkreq $r; done
echo "=== 1 glab ok (host is a local path, no 'gitlab' in it => GitLab)"; run $S ok g1 | grep -v '^\(To\|Done\|\*\)'
echo "--- glab calls:"; cat $S/glab.log | cut -c1-230; rm -f $S/glab.log
echo "--- request file:"; tail -4 $H/.factory/requests/g1
echo "=== 2 glab missing => push options"; mkdir -p $T/empty; run $T/empty ok g2 | grep -v '^\(To\|Done\|\*\)'
echo "=== 3 glab list fails => push options"; run $S listfail g3 | grep -v '^\(To\|Done\|\*\)'
echo "=== 4 glab create fails => exit 5, no push options possible"; run $S createfail g4 | grep -v '^\(To\|Done\|\*\)'
echo "=== 5 open MR exists => reuse, no create"; rm -f $S/glab.log; run $S exists g5 | grep -v '^\(To\|Done\|\*\)'; cut -c1-60 $S/glab.log
# ssh stub: any host is the local bare remote
cat > $S/ssh <<'S2'
#!/bin/sh
for last; do :; done
case "$last" in *upload-pack*) exec git-upload-pack /tmp/t33/remote.git;; *receive-pack*) exec git-receive-pack /tmp/t33/remote.git;; esac
exit 1
S2
chmod +x $S/ssh
cat > $S/gh <<'G3'
#!/bin/sh
echo "gh $*" >> /tmp/t33/stub/gh.log
case "$1 $2" in "pr view") exit 1;; "pr create") echo "https://github.com/acme/svc/pull/9";; esac
G3
chmod +x $S/gh
seturl() { git -C $H remote set-url origin "$1"; }
export GIT_SSH_COMMAND=$S/ssh
echo "=== 6 github.com URL => GitHub, gh stub"; seturl git@github.com:acme/svc.git; rm -f $S/gh.log
run $S ok g6 | grep -v '^\(To\|Done\|\*\)'; cat $S/gh.log | cut -c1-90
echo "=== 7 github.com URL, no gh => exit 5 with compare link"; mkreq g7; seturl git@github.com:acme/svc.git
run $T/empty ok g7 | grep -v '^\(To\|Done\|\*\)'
echo "=== 8 host git.corp.example (no gitlab in name) => GitLab path glab"; mkreq g8; seturl git@git.corp.example:acme/svc.git
run $S ok g8 | grep -v '^\(To\|Done\|\*\)'
echo "=== 9 factory.forge=github overrides a non-github host"; mkreq g9; seturl git@git.corp.example:acme/svc.git; git -C $H config --local factory.forge github
run $S ok g9 | grep -v '^\(To\|Done\|\*\)'; git -C $H config --local --unset factory.forge
echo "=== 10 bad factory.forge value"; mkreq g10; git -C $H config --local factory.forge bitbucket; run $S ok g10 | tail -2; git -C $H config --local --unset factory.forge
seturl "$T/remote.git"
