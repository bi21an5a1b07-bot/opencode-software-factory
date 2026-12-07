# Shared test environment. Sourced by the shell tests.
# ROOT: the repository root. KIT_OUT: the build output of build.py (default: .kitout).
# WORKTRUNK_DIR (optional): a folder that holds the `wt` binary, when `wt` is not on PATH.
T=/tmp/t33
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
KIT_OUT="${KIT_OUT:-$ROOT/.kitout}"
export HOME="$T/home" XDG_CONFIG_HOME="$T/home/.config" FACTORY_KIT="$KIT_OUT"
export PATH="${WORKTRUNK_DIR:+$WORKTRUNK_DIR:}$KIT_OUT/bin:$PATH"
