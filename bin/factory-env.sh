#!/bin/bash
# hygiene:allow-no-errexit sourced environment helper must not mutate caller errexit
# shellcheck shell=bash
# ~/factory-kit/bin/factory-env.sh: Layer 1 PATH loader for factory bash scripts.
# Sourced near the top of each kit bash script, dispatch hook, and factory launcher.
# Reads ~/.config/factory/path.sh (static file, no shell init) and builds a safe PATH.
# Rejects empty, relative, ".", "..", and repo-internal directories.
# Repo-internal is checked on the physical path (pwd -P / cd -P), so a symlink to a
# repo, or a parent symlink into a repo, cannot bypass the filter.
# When path.sh is absent, the order is: kit bin, ~/bin, the inherited PATH, then the
# known tool directories (the inherited PATH keeps its precedence).
# Saves the PATH from before this loader in _FACTORY_PATH_ORIG_PATH (only if unset).
# Works with macOS bash 3.2 and BSD tools.

if [ "${_FACTORY_PATH_APPLIED_PID:-}" != "$$" ]; then
  _FACTORY_PATH_APPLIED_PID="$$"
  _FACTORY_PATH_APPLIED=1
  if [ -z "${_FACTORY_PATH_ORIG_PATH+x}" ]; then
    _FACTORY_PATH_ORIG_PATH="${PATH:-}"
    export _FACTORY_PATH_ORIG_PATH
  fi
  _fp_cr=$(printf '\r')
  _fp_self="${BASH_SOURCE[0]:-}"
  while [ -n "$_fp_self" ] && [ -L "$_fp_self" ]; do
    _fp_ld=$(cd -P -- "$(dirname -- "$_fp_self")" 2>/dev/null && pwd -P) || break
    _fp_tg=$(readlink "$_fp_self") || break
    case "$_fp_tg" in
      /*) _fp_self="$_fp_tg" ;;
      *)  _fp_self="$_fp_ld/$_fp_tg" ;;
    esac
  done
  case "$_fp_self" in
    */*) _fp_kb="${_fp_self%/*}" ;;
    *)   _fp_kb="${KB:-${FACTORY_KIT:-${HOME:-}/factory-kit}/bin}" ;;
  esac
  case "$_fp_kb" in
    /*) ;;
    *)  _fp_kb=$(cd "$_fp_kb" 2>/dev/null && pwd || true) ;;
  esac
  _fp_kit=""
  case "$_fp_kb" in
    */bin) _fp_kit="${_fp_kb%/bin}" ;;
  esac
  _fp_kit_real=""
  [ -n "$_fp_kit" ] && _fp_kit_real=$(cd -P "$_fp_kit" 2>/dev/null && pwd -P || true)
  _fp_file="${XDG_CONFIG_HOME:-${HOME:-}/.config}/factory/path.sh"

  # Walk up from the physical PWD to detect the current project git repo without spawning git.
  _fp_repo=""
  _fp_d=$(pwd -P 2>/dev/null || true)
  while [ -n "$_fp_d" ] && [ "$_fp_d" != "/" ]; do
    if [ -e "$_fp_d/.git" ]; then
      _fp_repo="$_fp_d"
      break
    fi
    _fp_d="${_fp_d%/*}"
  done
  if [ -n "$_fp_repo" ] && [ -n "$_fp_kit_real" ] && [ "$_fp_repo" = "$_fp_kit_real" ]; then
    _fp_repo=""
  fi

  _fp_new=""
  _fp_add() {
    local _d="$1" _real="" _probe="" _tail="" _inside=0
    _d="${_d%"$_fp_cr"}"
    [ -n "$_d" ] || return 0
    case "$_d" in /*) ;; *) return 0 ;; esac
    case "/$_d/" in */./*|*/../*) return 0 ;; esac
    while [ "$_d" != "/" ] && [ "${_d%/}" != "$_d" ]; do _d="${_d%/}"; done
    if [ -n "$_fp_repo" ]; then
      case "$_d" in
        "$_fp_repo"|"$_fp_repo"/*) return 0 ;;
      esac
      # Resolve the physical path of the directory, or of its nearest existing parent.
      _probe="$_d"
      while [ ! -d "$_probe" ] && [ "$_probe" != "/" ]; do
        _tail="/${_probe##*/}$_tail"
        _probe="${_probe%/*}"
        [ -n "$_probe" ] || _probe="/"
      done
      _real=$(cd -P "$_probe" 2>/dev/null && pwd -P || true)
      if [ -n "$_real" ]; then
        [ "$_real" = "/" ] && _real=""
        _real="$_real$_tail"
        _inside=0
        case "$_real" in
          "$_fp_repo"|"$_fp_repo"/*) _inside=1 ;;
        esac
        if [ "$_inside" = 1 ] && [ -n "$_fp_kit_real" ]; then
          case "$_real" in
            "$_fp_kit_real"|"$_fp_kit_real"/*) _inside=0 ;;
          esac
        fi
        [ "$_inside" = 1 ] && return 0
      fi
    fi
    case ":$_fp_new:" in
      *":$_d:"*) ;;
      *) _fp_new="${_fp_new:+$_fp_new:}$_d" ;;
    esac
  }

  _fp_loaded=0
  if [ -r "$_fp_file" ]; then
    while IFS= read -r _fp_l || [ -n "$_fp_l" ]; do
      _fp_l="${_fp_l%"$_fp_cr"}"
      case "$_fp_l" in
        kit=/*)
          if [ -z "$_fp_kit_real" ]; then
            _fp_kit="${_fp_l#kit=}"
            _fp_kit_real=$(cd -P "$_fp_kit" 2>/dev/null && pwd -P || printf '%s' "$_fp_kit")
            [ "$_fp_repo" = "$_fp_kit_real" ] && _fp_repo=""
          fi
          ;;
        dir=/*)
          _fp_add "${_fp_l#dir=}"
          _fp_loaded=1
          ;;
      esac
    done < "$_fp_file"
  fi

  if [ "$_fp_loaded" = 0 ]; then
    [ -n "$_fp_kb" ] && _fp_add "$_fp_kb"
    [ -n "${HOME:-}" ] && [ -d "${HOME:-}/bin" ] && _fp_add "${HOME:-}/bin"
  fi

  # Append filtered inherited PATH (no IFS mutation, no globbing).
  _fp_rest="${PATH:-}"
  while [ -n "$_fp_rest" ]; do
    case "$_fp_rest" in
      *:*) _fp_seg="${_fp_rest%%:*}"; _fp_rest="${_fp_rest#*:}" ;;
      *)   _fp_seg="$_fp_rest"; _fp_rest="" ;;
    esac
    _fp_add "$_fp_seg"
  done

  # Fallback known tool directories, only when path.sh is absent, after the inherited PATH.
  if [ "$_fp_loaded" = 0 ]; then
    for _fp_kd in \
      /opt/homebrew/bin /opt/homebrew/sbin /usr/local/bin \
      "${HOME:-}/.local/bin" "${HOME:-}/.cargo/bin" "${HOME:-}/go/bin" \
      "${HOME:-}/.pyenv/shims" "${HOME:-}/.local/share/mise/shims" \
      "${HOME:-}/.asdf/shims" "${HOME:-}/.rbenv/shims" "${HOME:-}/.volta/bin" \
      "${HOME:-}/.nix-profile/bin" /nix/var/nix/profiles/default/bin \
      /run/current-system/sw/bin /home/linuxbrew/.linuxbrew/bin /snap/bin; do
      [ -d "$_fp_kd" ] && _fp_add "$_fp_kd"
    done
  fi

  for _fp_sys in /usr/bin /bin /usr/sbin /sbin; do
    [ -d "$_fp_sys" ] && _fp_add "$_fp_sys"
  done

  if [ -n "$_fp_new" ]; then
    PATH="$_fp_new"
    export PATH
  fi

  unset -f _fp_add
  unset _fp_ld _fp_tg
  unset _fp_cr _fp_self _fp_kb _fp_kit _fp_kit_real _fp_file _fp_repo _fp_d _fp_new _fp_loaded _fp_l _fp_kd _fp_rest _fp_seg _fp_sys
fi

# W-01/W-02: Sanitized Git wrapper for bash scripts (strips all GIT_* env vars,
# injects safe config options and --no-ext-diff --no-textconv on diff/show/log).
if ! declare -F factory_git_validate_ref >/dev/null 2>&1; then
  factory_git_validate_ref() {
    local ref="${1:-}"
    [ -n "$ref" ] || return 1
    case "$ref" in
      -*) return 1 ;;
      *[[:space:]]*) return 1 ;;
    esac
    return 0
  }
fi

if ! declare -F factory_git >/dev/null 2>&1; then
  factory_git() {
    local _keep="${FACTORY_GIT_KEEP_ROUTING:-0}"
    local _cmd=() _pre=() _sub="" _rest=() _a
    local _skip_next=0 _found_sub=0
    for _a in "$@"; do
      if [ "$_found_sub" = 0 ]; then
        if [ "$_skip_next" = 1 ]; then
          _pre+=("$_a")
          _skip_next=0
        else
          case "$_a" in
            -C|-c|--git-dir|--work-tree|--namespace)
              _pre+=("$_a")
              _skip_next=1
              ;;
            -*)
              _pre+=("$_a")
              ;;
            *)
              _sub="$_a"
              _found_sub=1
              ;;
          esac
        fi
      else
        _rest+=("$_a")
      fi
    done
    _cmd=(command git -c core.fsmonitor=false -c core.quotepath=false)
    [ "${#_pre[@]}" -gt 0 ] && _cmd+=("${_pre[@]}")
    if [ -n "$_sub" ]; then
      _cmd+=("$_sub")
      case "$_sub" in
        diff|show|log)
          _cmd+=(--no-ext-diff --no-textconv)
          ;;
      esac
    fi
    [ "${#_rest[@]}" -gt 0 ] && _cmd+=("${_rest[@]}")
    (
      local _v
      while IFS= read -r _v; do
        case "$_v" in
          GIT_DIR|GIT_WORK_TREE|GIT_INDEX_FILE|GIT_COMMON_DIR|GIT_OBJECT_DIRECTORY|GIT_ALTERNATE_OBJECT_DIRECTORIES)
            [ "$_keep" = 1 ] || unset "$_v"
            ;;
          GIT_*|PAGER)
            unset "$_v"
            ;;
        esac
      done <<_FG_VARS
$(compgen -e)
_FG_VARS
      "${_cmd[@]}"
    )
  }
fi
