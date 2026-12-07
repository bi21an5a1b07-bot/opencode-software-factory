#!/bin/bash
# Scratch setup for factory 3.3 Linux tests. Everything lives under /tmp/t33.
set -eu
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
KIT_OUT="${KIT_OUT:-$ROOT/.kitout}"
T=/tmp/t33
rm -rf "$T"; mkdir -p "$T/home/.config/worktrunk" "$T/home/src"
export HOME="$T/home" XDG_CONFIG_HOME="$T/home/.config"
export FACTORY_KIT=$KIT_OUT
export PATH="${WORKTRUNK_DIR:+$WORKTRUNK_DIR:}$KIT_OUT/bin:$PATH"
git config --global user.email t@example.com; git config --global user.name Tester
git config --global init.defaultBranch main
cat > "$HOME/.config/worktrunk/config.toml" <<TOML
worktree-path = "{{ repo_path }}/../{{ branch | replace('factory/', '') | sanitize }}"

[pre-start]
factory = "$KIT_OUT/bin/factory-init --hook {{ worktree_path }}"
TOML
git init -q --bare "$T/remote.git"
mkdir -p "$T/proj"; git init -q "$T/proj/main"; cd "$T/proj/main"
echo "print('hi')" > app.py; printf 'stages: [test]\n' > .gitlab-ci.yml
git add .; git commit -qm init
git remote add origin "$T/remote.git"; git push -q -u origin main
git remote set-head origin main
git branch dev; git push -q -u origin dev
factory-install >/dev/null
factory-init --main . | tail -3
wt switch --create dev --no-cd >/dev/null 2>&1 || wt switch dev --no-cd
wt list --format=json | jq -r '.[]? // .items[]? | "\(.branch) \(.worktree.path // .path)"' 2>/dev/null || wt list
