#!/usr/bin/env python3
"""factory_setup.py: install the software factory version 4.5, or upgrade a kit of version
3.8, 4.2, 4.3 or 4.4 to 4.5 in place (in the kit folder that is installed now), or repair a 4.5 kit, with one command.
Python 3.14 or newer (version 4.5; 4.4 had 3.11, 4.3 had 3.9), standard library only.

Usage (the default mode is --dry-run; it changes nothing):
  python3 factory_setup.py --setup-file PATH/factory-setup.md [--models-file LIST] [--projects DIR ...] --dry-run
  python3 factory_setup.py --setup-file PATH/factory-setup.md [--models-file LIST] [--projects DIR ...] --apply
  python3 factory_setup.py [--projects DIR ...] --check
  python3 factory_setup.py --apply-extra      only merge extra-permissions.json of the kit into the agent files
  python3 factory_setup.py [--projects DIR ...] --prereqs
                        (4.3) only the prerequisite check: each tool that the factory and the
                        projects use. NEED (required, missing) and OPTIONAL lines give the reason and
                        the exact install command; it installs nothing. Exit 1 when a NEED line
                        exists. --dry-run, --apply and --check print the same lines. Version 4.4:
                        the security tools (gitleaks; osv-scanner and grype for dependency files;
                        semgrep for source files; bandit for Python; promptfoo OPTIONAL for an LLM SDK).
Options:
  --setup-file PATH     the factory-setup.md (version 4.5) that holds the kit files (B5)
  --models-file LIST    read available provider/model IDs from LIST instead of running
                        "opencode models" ("-" reads from stdin)
  --providers LIST      comma-separated provider groups to select without prompting
  --accept-defaults     accept recommended models for all agents without interactive prompts
  --non-interactive     alias of --accept-defaults
  --set AGENT=ID        override the model of one agent (the ID must be in the selected list)
  --reconfigure-models  run model discovery and selection even when a saved config exists
  --reset-models        alias of --reconfigure-models
  --projects DIR ...    project folders (git repositories or worktrees) to turn the factory on
                        in. Give the main or master worktree of each project. The other
                        worktrees are found with "wt list". A path that is not a git folder is skipped.
  --projects-file FILE  one project folder on each line (# starts a comment)
  --kit DIR             the kit. Default: $FACTORY_KIT, else the kit that is installed now (the saved
                        place in ~/.config/factory/kit-path, the factory-status on PATH, or the
                        OpenCode links of the factory agents), else ~/factory-kit (a fresh install).
                        An upgrade stays in the kit folder that it finds; the paths in the kit point there.
  --json                print the result as one JSON object (for agents)
Exit: 0 no FAIL, 1 one or more FAIL lines, 2 wrong usage.

Steps: detect the kit and its version (none: install; 3.8, 4.2, 4.3 or 4.4: upgrade; 4.5: repair; a folder
with no VERSION file, or another version (for example 3.6, 3.7, 4.0 or 4.1): FAIL, and nothing
changes), dry run, then with --apply: back up
each file before it changes, write the kit (your permission rules, your extra-permissions.json
rules, your compaction values and your hand-edited model lines are kept), run factory-install,
run factory-init only in a project where "factory-init --check" fails, print the contract
scan (factory-init --contracts, it installs nothing), then run the checks. A second --apply
changes nothing ("0 actions", no new backup folder).

Rules: it never commits, resets, pushes, fetches or deletes, and never runs a package manager.
Before it changes a file that exists (a kit file, or a git setting file of a project), it copies
the file into ~/factory-backup-<time>/. It edits no file of your global OpenCode, Worktrunk,
Ghostty or shell setup (PATH, the Worktrunk hook and Ghostty stay steps for you: HAND lines).
"""
import os as _os, sys as _sys
_kb = _os.path.dirname(_os.path.realpath(__file__))
if _kb not in _sys.path:
    _sys.path.insert(0, _kb)
try:
    import factory_env as _fenv
    _fenv.apply_path(__file__)
except Exception:
    pass
if _sys.version_info < (3, 14):  # version 4.5 (Dec 15, 2026): the factory needs Python 3.14 or newer
    import os as _os, shutil as _shutil, subprocess as _sp
    for _n in ("python3", "python3.14", "python3.15", "python3.16"):
        _p = _shutil.which(_n)
        if _p and _sp.run([_p, "-c", "import sys; sys.exit(sys.version_info < (3, 14))"], stdin=_sp.DEVNULL, stdout=_sp.DEVNULL,
                          stderr=_sp.DEVNULL).returncode == 0:
            _os.execv(_p, [_p] + _sys.argv)
    _sys.stderr.write("factory_setup.py: Python 3.14 or newer is necessary; this is Python %d.%d. Install it yourself: "
                      "brew install python@3.14 (or: uv python install 3.14).\n"
                      % _sys.version_info[:2])
    _sys.exit(2)

import datetime
import fnmatch
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import factory_constants  # noqa: E402
import factory_lock  # noqa: E402
import factory_git  # noqa: E402

sys.dont_write_bytecode = True  # importing factory_models.py of the kit must not write __pycache__

VERSION = "4.5"
MIN_PY = (3, 14)  # version 4.5 (Dec 15, 2026, t236u): Python 3.14 or newer
HOME = os.path.expanduser("~")
KIT_PREFIX = "~/factory-kit/"
UPGRADE_FROM = ("3.8", "4.2", "4.3", "4.4")  # a kit of these versions is upgraded; "none" is a fresh install
SUPPORTED = "This file installs 4.5 when no kit exists, upgrades only a 3.8, 4.2, 4.3 or 4.4 kit and repairs a 4.5 kit"
DEFAULT_KIT = os.path.join(HOME, "factory-kit")
# Version 4.5 (t259u): the kit folder is not fixed. A fresh install uses ~/factory-kit; an upgrade or a repair uses the
# kit that is installed now. The kit files name the kit as ~/factory-kit/; relocate() writes the real folder instead.


def kit_record_path():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "factory", "kit-path")


def _kit_root(path, up):
    """The kit folder that holds path (up levels above it), when that folder has a VERSION file."""
    d = os.path.realpath(path)
    for _ in range(up):
        d = os.path.dirname(d)
    return d if os.path.isfile(os.path.join(d, "VERSION")) else None


def detect_kit():
    """[(source, folder)] of the installed kit, first the most direct source. No folder name is assumed."""
    found = []
    try:
        with open(kit_record_path()) as f:
            v = f.read().strip()
        if v and os.path.isfile(os.path.join(os.path.expanduser(v), "VERSION")):
            found.append(("the saved kit place " + short(kit_record_path()), os.path.realpath(os.path.expanduser(v))))
    except OSError:
        pass
    w = shutil.which("factory-status")
    if w:
        k = _kit_root(w, 2)
        if k:
            found.append(("factory-status on PATH", k))
    cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "opencode")
    for sub, up in (("agents", 3), ("agent", 3), ("commands", 3), ("command", 3), ("skills", 2), ("skill", 2)):
        d = os.path.join(cfg, sub)
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            lp = os.path.join(d, n)
            if os.path.islink(lp) and (n.startswith("factory") or sub.startswith("skill")):
                k = _kit_root(lp, up)
                if k:
                    found.append(("the OpenCode link " + short(lp), k))
                    break
    return found


def relocate(files, kit):
    """The kit file bodies with the real kit folder instead of ~/factory-kit (only when the kit is somewhere else)."""
    if not files or os.path.realpath(kit) == os.path.realpath(DEFAULT_KIT):
        return files
    tilde = short(kit)
    home_form = ("$HOME" + kit[len(HOME):]) if kit.startswith(HOME + os.sep) else kit
    out = {}
    for k, body in files.items():
        if k == "bin/factory_setup.py":
            out[k] = body   # its KIT_PREFIX finds the kit files in the setup file; it is not a path to run
            continue
        b = factory_constants.KIT_PATH_TILDE_RE.sub( lambda m: tilde, body)
        b = factory_constants.KIT_PATH_HOME_RE.sub( lambda m: home_form, b)
        out[k] = b
    return out


def save_kit_place(kit, rep):
    p = kit_record_path()
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        old = open(p).read().strip() if os.path.isfile(p) else ""
        if old != short(kit):
            with factory_lock.safe_open_write(p, "w", root=os.path.dirname(os.path.dirname(os.path.abspath(p)))) as f:
                f.write(short(kit) + "\n")
            rep.add("DONE", "kit place saved in %s: %s" % (short(p), short(kit)))
    except OSError as e:
        rep.add("WARN", "the kit place was not saved in %s (%s)" % (short(p), e))


class Report:
    def __init__(self):
        self.lines = []
        self.fails = 0
        self.actions = 0

    def add(self, kind, text):
        if kind == "FAIL":
            self.fails += 1
        if kind in ("PLAN", "DONE"):
            self.actions += 1
        self.lines.append("%s %s" % (kind, text))


def run(cmd, cwd=None, env=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, timeout=600)
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError) as e:
        return 127, str(e)


def git(args, cwd):
    try:
        p = factory_git.run_git(["-C", cwd] + args, stderr=subprocess.DEVNULL)
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def short(path):
    return path.replace(HOME, "~", 1) if path.startswith(HOME) else path


def exists(path):
    return os.path.lexists(path)


# ---- kit files from the setup file ---------------------------------------------------
def kit_files(setup_text):
    """Return {relative path: body} from the B5 sections of factory-setup.md."""
    pat = re.compile(r"^#### B5\.\d+ `" + re.escape(KIT_PREFIX) + r"([^`]+)`\n\n"
                     r"(?:[^`\n][^\n]*\n\n)?(`{3,4})[a-z]*\n(.*?)\n\2\n", re.M | re.S)
    files = {}
    for m in pat.finditer(setup_text):
        files[m.group(1)] = m.group(3) + "\n"
    return files


def setup_version(setup_text):
    m = re.search(r"^Version: ([0-9.]+),", setup_text, re.M)
    return m.group(1) if m else "?"


def load_models(files):
    """Import factory_models.py from the text of the setup file (it is also a kit file)."""
    src = files.get("bin/factory_models.py")
    if not src:
        return None
    d = tempfile.mkdtemp()
    try:
        path = os.path.join(d, "factory_models.py")
        with factory_lock.safe_open_write(path, "w", root=d) as f:
            f.write(src)
        spec = importlib.util.spec_from_file_location("factory_models_from_setup", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        shutil.rmtree(d, ignore_errors=True)


def kit_version(kit):
    v = os.path.join(kit, "VERSION")
    if os.path.isfile(v):
        with open(v) as f:
            return f.read().strip() or "?"
    return "none" if not os.path.isdir(kit) else "?"


def jsonc_load(text):
    """Parse the repo config (JSON with full-line // comments and trailing commas)."""
    lines = [l for l in text.splitlines() if not l.lstrip().startswith("//")]
    return json.loads(re.sub(r",(\s*[\]}])", r"\1", "\n".join(lines)))


def rule_key(r):
    return (r.get("action"), r.get("resource"), r.get("effect"))


def merge_permissions(rel, old_text, body, data):
    """Version 3.8: keep the rules of the user. A rule in the old kit file that is not in the new file
    and that no old version shipped is a rule of the user. It goes into the new list in front of the
    policy tail (the policy denies stay last, so a user rule cannot undo them). The old shipped rules
    that are not in the new list are dropped. The result is the same on a second run."""
    legacy = {tuple(x) for x in data.get("legacy", {}).get("rules", [])}
    if rel == "opencode/factory-repo.jsonc":
        try:
            old_p = jsonc_load(old_text).get("policies", [])
            new_p = jsonc_load(body).get("policies", [])
        except ValueError:
            return body, 0
        have = {rule_key(r) for r in new_p}
        old_legacy = {tuple(x) for x in data.get("legacy", {}).get("policies", [])}
        extra = [r for r in old_p if rule_key(r) not in have and rule_key(r) not in old_legacy]
        if not extra:
            return body, 0
        m = re.search(r'"policies": \[.*?\n  \]', body, re.S)
        if not m:
            return body, 0
        add = "".join(',\n    %s' % json.dumps(r) for r in extra)
        cut = m.end() - len("\n  ]")
        return body[:cut] + add + body[cut:], len(extra)
    m = re.search(r"(?m)^permissions: (.*)$", body)
    mo = re.search(r"(?m)^permissions: (.*)$", old_text)
    if not (m and mo):
        return body, 0
    try:
        new_r, old_r = json.loads(m.group(1)), json.loads(mo.group(1))
    except ValueError:
        return body, 0
    have = {rule_key(r) for r in new_r}
    legacy.update(tuple(x) for x in data.get("moved_to_repo_policies", []))
    extra = [r for r in old_r if rule_key(r) not in have and rule_key(r) not in legacy]
    if not extra:
        return body, 0
    tails = data.get("opencode_agent_tails", {})
    cut = len(new_r) - int(tails.get(os.path.basename(rel), data.get("tail", 0)))
    merged = new_r[:cut] + extra + new_r[cut:]
    line = "permissions: " + json.dumps(merged)
    return body[:m.start()] + line + body[m.end():], len(extra)


def read_file(path):
    try:
        with open(path) as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def plain_worktrees(main):
    """[{"branch": B, "worktree": {"path": P}}] read from <git common dir>/worktrees/*/ (HEAD and gitdir
    files). Read only. It runs no worktree command of git."""
    rc, common = git(["rev-parse", "--path-format=absolute", "--git-common-dir"], main)
    out = []
    base = os.path.join(common.strip(), "worktrees") if rc == 0 else ""
    for name in sorted(os.listdir(base)) if base and os.path.isdir(base) else []:
        d = os.path.join(base, name)
        gd = (read_file(os.path.join(d, "gitdir")) or "").strip()
        head = (read_file(os.path.join(d, "HEAD")) or "").strip()
        if gd.endswith("/.git"):
            br = head[len("ref: refs/heads/"):] if head.startswith("ref: refs/heads/") else ""
            out.append({"branch": br, "worktree": {"path": gd[:-len("/.git")]}})
    return out


def extra_rules(kit):
    """extra-permissions.json of the kit (the user's file): {agent file name: [rules]}."""
    cfg_dir = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "factory")
    text = read_file(os.path.join(cfg_dir, "extra-permissions.json")) or read_file(os.path.join(kit, "extra-permissions.json"))
    if not text:
        return {}, None
    try:
        data = json.loads(text)
    except ValueError as e:
        return {}, "extra-permissions.json is not valid JSON (%s); it is not used" % e
    out = {}
    for k, v in (data.items() if isinstance(data, dict) else []):
        name = k if k.startswith("factory-") else "factory-" + k
        rules = [r for r in (v if isinstance(v, list) else []) if isinstance(r, dict)
                 and r.get("action") and r.get("resource") and r.get("effect") in ("allow", "ask", "deny")]
        out[name] = rules
    return out, None


def merge_extra(rel, body, extra, tail):
    """Put the extra rules of one agent file in front of the final factory denies (tail)."""
    m = re.match(r"opencode/agents/(factory-[^/]+)\.md$", rel)
    if not m or not extra.get(m.group(1)):
        return body, 0
    mm = re.search(r"(?m)^permissions: (.*)$", body)
    if not mm:
        return body, 0
    try:
        rules = json.loads(mm.group(1))
    except ValueError:
        return body, 0
    have = {rule_key(r) for r in rules}
    add = [dict(action=r["action"], resource=r["resource"], effect=r["effect"]) for r in extra[m.group(1)] if rule_key(r) not in have]
    if not add:
        return body, 0
    cut = len(rules) - tail
    rules = rules[:cut] + add + rules[cut:]
    return body[:mm.start()] + "permissions: " + json.dumps(rules) + body[mm.end():], len(add)


def keep_repo_values(old_text, body):
    """The user's compaction values and agents.plan rules in factory-repo.jsonc are kept; the new
    defaults are added only where they have no value."""
    try:
        old, new = jsonc_load(old_text), jsonc_load(body)
    except ValueError:
        return body
    changed = False
    oc, nc = old.get("compaction"), new.get("compaction")
    if isinstance(oc, dict) and isinstance(nc, dict):
        merged = dict(nc)
        merged.update(oc)
        if merged != nc:
            new["compaction"] = merged
            changed = True
    for who in ("plan", "build"):
        op = ((old.get("agents") or {}).get(who) or {}).get("permissions")
        np_ = ((new.get("agents") or {}).get(who) or {}).get("permissions")
        if isinstance(op, list) and isinstance(np_, list):
            have = {rule_key(r) for r in np_}
            add = [r for r in op if isinstance(r, dict) and rule_key(r) not in have]
            if add:
                new["agents"][who]["permissions"] = np_ + add
                changed = True
    if not changed:
        return body
    head = "".join(l + "\n" for l in body.splitlines() if l.lstrip().startswith("//"))
    return head + json.dumps(new, indent=2) + "\n"


# ---- the install ---------------------------------------------------------------------
class Install:
    def __init__(self, kit, files, fm, projects, apply, rep, as_json=False):
        self.kit, self.files, self.fm, self.projects, self.apply, self.rep = kit, files, fm, projects, apply, rep
        self.active_hint = None
        self.changed = 0
        self.backup = None
        self.models = None
        self.model_config = None
        self.as_json = as_json
        self.done = []
        self.keep = {}

    def bk(self):
        if self.backup is None:
            ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            base, n = os.path.join(HOME, "factory-backup-" + ts), 1
            self.backup = base
            while os.path.exists(self.backup):
                n += 1
                self.backup = "%s-%d" % (base, n)
            os.makedirs(self.backup)
        return self.backup

    def copy(self, path):
        rel = os.path.relpath(path, HOME) if path.startswith(HOME + os.sep) else path.lstrip(os.sep)
        dst = os.path.join(self.bk(), rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.copytree(path, dst, symlinks=True)
        elif os.path.islink(path):
            os.symlink(os.readlink(path), dst)
        else:
            shutil.copy2(path, dst)

    # -- interactive model discovery and selection --
    def models_part(self, models_file, sets, reconfigure=False, provider_filter=None, accept_defaults=False):
        fm = self.fm
        if not reconfigure and not models_file and not provider_filter and not sets:
            existing = fm.detect_existing_config(self.kit)
            if existing is not None:
                self.model_config = existing
                self.models = dict(existing["agents"])
                self.rep.add("INFO", "models: preserving existing model configuration (run factory-models --reconfigure to change)")
                for a in fm.AGENTS:
                    name = a if a in ("title", "compaction") else "factory-" + a
                    self.rep.add("INFO", "model %s: %s" % (name, self.models.get(a, "")))
                rlist = fm.rules(self.models, allowed_ids=existing.get("selected_models"))
                for r in rlist:
                    kind = r.split(" ", 1)[0]
                    self.rep.add("FAIL" if kind == "FAIL" else "WARN", "models: " + r.split(" ", 1)[1])
                return not any(r.startswith("FAIL ") for r in rlist)

        discovered, err = fm.discover_models(models_file=models_file)
        if err:
            self.rep.add("FAIL", "models: " + err)
            return False

        config, warnings, werr = fm.run_wizard(
            discovered,
            inp=sys.stdin,
            out=sys.stderr if self.as_json else sys.stdout,
            accept_defaults=accept_defaults,
            provider_filter=provider_filter,
            agent_overrides=sets,
        )
        if werr:
            self.rep.add("FAIL", "models: " + werr)
            return False

        for a in fm.AGENTS:
            name = a if a in ("title", "compaction") else "factory-" + a
            self.rep.add("INFO", "model %s: %s [tier %s]" % (name, config["agents"][a], fm.ROLE_TIERS[a]))
        for w in warnings:
            self.rep.add("WARN", "models: " + w)
        self.model_config = config
        self.models = dict(config["agents"])
        return True

    # -- kit --
    def kit_part(self):
        new = changed = same = kept = 0
        main = dict(self.models) if self.models else {}
        main.update(self.keep)  # hand edits that are not in the list stay as they are
        try:
            data = json.loads(self.files.get("opencode/permission-merge.json", "{}"))
        except ValueError:
            data = {}
        extra, err = extra_rules(self.kit)
        if err:
            self.rep.add("WARN", err)
        n_extra = 0
        for rel, body in sorted(self.files.items()):
            body = self.fm.render(rel, body, main) if self.fm else body
            full = os.path.join(self.kit, rel)
            if os.path.isfile(full):
                with open(full) as f:
                    old = f.read()
                if rel == "opencode/factory-repo.jsonc":
                    body = keep_repo_values(old, body)
                if rel.startswith("opencode/") and data:
                    body, n = merge_permissions(rel, old, body, data)
                    kept += n
            agent_tail = int(data.get("opencode_agent_tails", {}).get(os.path.basename(rel), data.get("tail", 0)))
            body, n = merge_extra(rel, body, extra, agent_tail)
            n_extra += n
            if os.path.isfile(full):
                if old == body:
                    same += 1
                    continue
                changed += 1
            else:
                new += 1
            if self.apply:
                if os.path.isfile(full):
                    self.copy(full)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with factory_lock.safe_open_write(full, "w", root=self.kit) as f:
                    f.write(body)
                if rel.startswith(("bin/", "hooks/")):
                    os.chmod(full, 0o755)
        self.changed = new + changed
        verb = ("DONE" if self.apply else "PLAN") if new + changed else "KEEP"
        self.rep.add(verb, "kit %s: %d new files, %d changed files, %d files the same" % (short(self.kit), new, changed, same))
        if kept:
            self.rep.add("INFO", "permissions: %d rules of yours kept (rules that the factory did not ship)" % kept)
        if n_extra:
            self.rep.add("INFO", "permissions: %d rules from extra-permissions.json merged (before the final factory denies)" % n_extra)
        md = os.path.join(self.kit, "models")
        # Version 4.3: the cost command of 4.2 is removed (Dec 12, 2026; it did not return accurate numbers).
        # A 4.2 kit still has its file in bin/: back it up and delete it. The name is built from two parts, so that
        # no file of the 4.3 kit names the removed command.
        old_cost = os.path.join(self.kit, "bin", "factory-" + "cost")
        if os.path.isfile(old_cost):
            if self.apply:
                self.copy(old_cost)
                os.remove(old_cost)
                self.rep.add("DONE", "the cost command of 4.2 removed from %s/bin (version 4.5 has no cost command; a copy is in the backup folder)" % short(self.kit))
            else:
                self.rep.add("PLAN", "remove the cost command of 4.2 from %s/bin (version 4.5 has no cost command)" % short(self.kit))
        # Dec 12, 2026, 10:26 PM: there is no sandbox. A kit of an earlier 4.3 build has the sandbox command in bin/:
        # back it up and delete it. The name is built from two parts, so that no file of the kit names the removed command.
        old_sbx = os.path.join(self.kit, "bin", "factory-" + "sandbox")
        if os.path.isfile(old_sbx):
            if self.apply:
                self.copy(old_sbx)
                os.remove(old_sbx)
                self.rep.add("DONE", "the sandbox command removed from %s/bin (version 4.5 has no sandbox; tests and builds run directly; a copy is in the backup folder)" % short(self.kit))
            else:
                self.rep.add("PLAN", "remove the sandbox command from %s/bin (version 4.5 has no sandbox)" % short(self.kit))
        # Final check NF-13: the price and budget files of the 4.2 cost command. 4.3 does not read them: back them up
        # and delete them, so that no old number looks current.
        for name in ("prices.txt", "budget.txt"):
            old_file = os.path.join(md, name)
            if os.path.isfile(old_file):
                if self.apply:
                    self.copy(old_file)
                    os.remove(old_file)
                    self.rep.add("DONE", "the old cost file %s removed from %s (4.5 does not use it; a copy is in the backup folder)" % (name, short(md)))
                else:
                    self.rep.add("PLAN", "remove the old cost file %s from %s (4.5 does not use it)" % (name, short(md)))
        vfile = os.path.join(self.kit, "VERSION")
        if not self.apply:
            return
        if (read_file(vfile) or "").strip() != VERSION:
            if os.path.isfile(vfile):
                self.copy(vfile)
            with factory_lock.safe_open_write(vfile, "w", root=self.kit) as f:
                f.write(VERSION + "\n")
        if self.model_config:
            cfg_path = os.path.join(md, "models.json")
            old_cfg = self.fm.read_text(cfg_path)
            new_cfg = json.dumps(self.model_config, indent=2, sort_keys=True) + "\n"
            if old_cfg != new_cfg:
                if old_cfg is not None:
                    self.copy(cfg_path)
                self.fm.save_config(self.kit, self.model_config)
                self.rep.add("DONE", "model configuration saved in %s/models/models.json" % short(self.kit))

    def install_part(self):
        env = dict(os.environ)
        env["PATH"] = os.path.join(self.kit, "bin") + os.pathsep + os.path.join(HOME, "bin") + os.pathsep + env.get("PATH", "")
        env["FACTORY_KIT"] = self.kit
        if not self.apply:
            self.rep.add("PLAN", "run factory-install in %s (it adds links only)" % short(self.kit))
            self.rep.add("PLAN", "run factory-path --refresh to build ~/.config/factory/path.sh")
            return env
        rc, out = run([os.path.join(self.kit, "bin", "factory-install")], cwd=self.kit, env=env)
        last = out.strip().splitlines()[-1] if out.strip() else ""
        kind = "DONE" if rc == 0 else "FAIL"
        if rc == 0 and re.search(r"\b0 new links", last):
            kind, last = "KEEP", "factory-install: 0 new links"
        self.rep.add(kind, "factory-install: %s" % last)
        fp_script = os.path.join(self.kit, "bin", "factory-path")
        if os.path.isfile(fp_script):
            prc, pout = run([os.path.join(self.kit, "bin", "factory-python"), fp_script, "--refresh", "--kit", self.kit], cwd=self.kit, env=env)
            first = pout.strip().splitlines()[0] if pout.strip() else ""
            if prc != 0:
                kind = "WARN"
            elif first.startswith("factory-path: unchanged"):
                kind = "KEEP"
            else:
                kind = "DONE"
            self.rep.add(kind, "factory-path --refresh: %s" % (first or ("exit %d" % prc)))
            for pl in pout.splitlines():
                if "opencode service set env PATH" in pl:
                    self.rep.add("HAND", "optional service PATH (for PTY and local MCP servers): %s" % pl.strip())
                    break
        return env

    # -- projects --
    def project_part(self, env):
        kit_real = os.path.realpath(self.kit)
        groups, order = {}, []
        for raw in self.projects:
            path = os.path.abspath(os.path.expanduser(raw))
            if not os.path.isdir(path):
                self.rep.add("SKIP", "%s: not a folder" % raw)
                continue
            rc, top = git(["rev-parse", "--show-toplevel"], path)
            if rc != 0:
                self.rep.add("SKIP", "%s: not a git repository or worktree" % raw)
                continue
            top = top.strip()
            if os.path.realpath(top).startswith(kit_real):
                self.rep.add("SKIP", "%s: this is the factory kit, not a project" % raw)
                continue
            rc, common = git(["rev-parse", "--path-format=absolute", "--git-common-dir"], top)
            common = common.strip()
            if common not in groups:
                groups[common] = []
                order.append(common)
            if top not in groups[common]:
                groups[common].append(top)
        for common in order:
            tops = groups[common]
            rc, cfg = git(["config", "--local", "--get", "factory.main"], tops[0])
            main = cfg.strip() if rc == 0 else ""
            if not main:
                for t in tops:
                    rc, br = git(["symbolic-ref", "--quiet", "--short", "HEAD"], t)
                    if rc == 0 and br.strip() in ("main", "master"):
                        main = t
                        break
            if not main:
                for t in tops:
                    self.rep.add("SKIP", "%s: give the main or master worktree of this project too (factory-init --main runs there)" % short(t))
                continue
            # Version 4.0: the other worktrees of the project. With --apply from Worktrunk ("wt list").
            # wt list has no read-only mode: version 0.83 and 0.84 write a cache in .git/wt/ and the
            # key worktrunk.default-branch in .git/config, also with --minimal (checked Dec 10, 2026).
            # A dry run must write nothing, so it reads the folder .git/worktrees/ that git keeps.
            # It runs no git worktree command (no agent runs one, Dec 10, 2026).
            items = []
            if self.apply:
                rc, out = run(["wt", "-C", main, "list", "--format=json"], cwd=main, env=env)
                try:
                    items = (json.loads(out).get("items") or []) if rc == 0 else []
                except (ValueError, AttributeError):
                    items = []
            else:
                items = plain_worktrees(main)
            if items:
                for it in items:
                    br = str(it.get("branch") or "")
                    wp = (it.get("worktree") or {}).get("path") if isinstance(it.get("worktree"), dict) else None
                    if not wp or br.startswith("factory-reverse/") or not os.path.isdir(wp):
                        continue
                    wp = os.path.realpath(wp)
                    if wp not in [os.path.realpath(t) for t in tops]:
                        tops.append(wp)
            self.rep.add("INFO", "project %s" % short(main))
            if all(run(["factory-init", "--check"], cwd=t, env=env)[0] == 0 for t in tops):
                self.rep.add("KEEP", "%s: factory-init --check OK in %d worktrees, nothing to change" % (short(main), len(tops)))
                self.done += tops
                self.contracts(main, env)
                continue
            if not self.apply:
                self.rep.add("PLAN", "%s: factory-init --main; factory-init in %d other worktrees; factory-init --check" % (
                    short(main), len([t for t in tops if t != main])))
                continue
            saved = []
            for p in (os.path.join(common, "info", "exclude"), os.path.join(common, "config"),
                      os.path.join(common, "factory-hooks"), os.path.join(main, ".factory")):
                if exists(p):
                    self.copy(p)
                    saved.append(os.path.basename(p))
            if saved:
                self.rep.add("INFO", "%s: backed up %s" % (short(main), ", ".join(saved)))
            rc, out = run(["factory-init", "--main"], cwd=main, env=env)
            self.rep.add("DONE" if rc == 0 else "FAIL", "%s: factory-init --main (exit %d)" % (short(main), rc))
            self.done.append(main)
            for t in tops:
                if t == main:
                    continue
                rc, out = run(["factory-init"], cwd=t, env=env)
                self.rep.add("DONE" if rc == 0 else "FAIL", "%s: factory-init (exit %d)" % (short(t), rc))
                self.done.append(t)
            self.contracts(main, env)

    def contracts(self, main, env):
        """Version 4.0: the contract scan. It installs nothing and asks nothing here (no terminal)."""
        if not self.apply and kit_version(self.kit) != VERSION:
            self.rep.add("INFO", "%s: the contract scan runs with --apply (factory-init --contracts)" % short(main))
            return
        args = ["factory-init", "--contracts"] + ([] if self.apply else ["--check"])
        rc, out = run(args, cwd=main, env=env)
        line = next((l for l in out.splitlines() if l.startswith("contracts:")), "")
        if line:
            self.rep.add("INFO", "%s: %s" % (short(main), line))
        elif rc != 0:
            self.rep.add("WARN", "%s: factory-init --contracts did not run (exit %d)" % (short(main), rc))

    def hand(self, upgrade):
        if upgrade:
            self.rep.add("INFO", "the kit stays in %s: PATH, the Worktrunk hook and Ghostty of the installed kit stay the same" % short(self.kit))
            if self.changed:
                self.rep.add("HAND", "quit every OpenCode window and run: opencode service restart")
            return
        self.rep.add("HAND", "put %s/bin and ~/bin on PATH in ~/.zshrc (C1), add the Worktrunk pre-start hook (C2) and the Ghostty file (C6)" % short(self.kit))
        self.rep.add("HAND", "quit every OpenCode window and run: opencode service restart")


def apply_extra(kit, rep):
    """Merge ~/.config/factory/extra-permissions.json into rendered agent files."""
    import factory_render
    cfg = factory_render.config_dir()
    try:
        res = factory_render.render_all(kit=kit, cfg=cfg, dry_run=False, interactive=False, yes=False)
    except RuntimeError as e:
        rep.add("NEED", str(e))
        return 1
    for tag, rel, msg in res["actions"]:
        rep.add(tag, f"{rel} ({msg})")
    return 0


WEB_UI_DEPS = ("react", "vue", "svelte", "next", "nuxt", "vite", "@angular/core", "solid-js", "preact", "astro", "@sveltejs/kit")


def _which(name, env_path):
    return shutil.which(name, path=env_path) is not None


PY_NAMES = ("python3", "python3.14", "python3.15", "python3.16")


def _find_python(env_path):
    """Version 4.5: True when PATH has a Python 3.14 or newer (the same names and order as bin/factory-python)."""
    for n in PY_NAMES:
        p = shutil.which(n, path=env_path)
        if not p:
            continue
        try:
            r = subprocess.run([p, "-c", "import sys; sys.exit(sys.version_info < (3, 14))"], stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0:
            return True
    return False


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _conf(path):
    out = {}
    for line in _read(path).splitlines():
        m = re.match(r"^\s*([A-Za-z0-9_-]+)\s*:\s*(.*?)\s*$", line)
        if m and not line.lstrip().startswith("#"):
            out.setdefault(m.group(1).lower(), m.group(2))
    return out


def _node_pm(top):
    if os.path.exists(os.path.join(top, "pnpm-lock.yaml")):
        return "pnpm add -D"
    if os.path.exists(os.path.join(top, "yarn.lock")):
        return "yarn add -D"
    return "npm install --save-dev"


def _py_has(top, mod):
    text = " ".join(_read(os.path.join(top, f)) for f in ("pyproject.toml", "uv.lock", "poetry.lock", "requirements.txt",
                                                          "requirements-dev.txt", "setup.cfg", "setup.py"))
    if re.search(r"(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])" % re.escape(mod), text, re.I):
        return True
    for venv in (".venv", "venv"):
        lib = os.path.join(top, venv, "lib")
        if os.path.isdir(lib):
            for d in os.listdir(lib):
                if os.path.isdir(os.path.join(lib, d, "site-packages", mod)):
                    return True
    return False


def _py_add(top, pkgs):
    if os.path.exists(os.path.join(top, "uv.lock")):
        return "uv add --dev " + pkgs
    if "[tool.poetry" in _read(os.path.join(top, "pyproject.toml")):
        return "poetry add --group dev " + pkgs
    return "python3 -m pip install %s   (in the venv of the project)" % pkgs


# ---- Version 4.4: the security tools (OWASP layers). The same file rules as factory-security --plan. ----
SEC_DEP_FILES = factory_constants.DEP_FILES
SEC_SAST_EXT = factory_constants.SAST_EXT
SEC_LLM_JS = ("openai", "@google/genai", "@google/generative-ai", "@langchain/core",
              "@langchain/openai", "langchain", "llamaindex", "ai", "@ai-sdk/openai",
              "@ai-sdk/google", "@mistralai/mistralai", "ollama", "groq-sdk", "cohere-ai")
SEC_LLM_RE = re.compile(r"(?<![A-Za-z0-9_.@/-])(openai|google-genai|google-generativeai|google-cloud-aiplatform|"
                        r"vertexai|langchain[a-z_-]*|langgraph|llama[-_]index|litellm|mistralai|cohere|ollama|groq|"
                        r"transformers|huggingface-hub|langchain4j|spring-ai|async-openai|rig-core)(?![A-Za-z0-9_-])", re.I)
# One line each: what the tool catches, the OWASP items, the license (for the company approval).
SEC_WHY = {
    "gitleaks": "the security layer: secrets in the commits and files of a request (OWASP A07, LLM02); MIT license",
    "osv-scanner": "the security layer: known flaws in the dependencies, OSV database (OWASP A03, A08); Apache-2.0; network api.osv.dev, api.deps.dev",
    "grype": "the security layer: known flaws in packages, also JAR, wheel and binary files, Anchore database (OWASP A03, A08); Apache-2.0; network grype.anchore.io",
    "semgrep": "the security layer: static security rules on changed source files (OWASP A01, A02, A04, A05, A07, A08, A10); engine LGPL-2.1; registry rules internal use only; network semgrep.dev",
    "bandit": "the security layer: Python security checks on changed files (OWASP A04, A05, A07, A08, A10); Apache-2.0",
    "promptfoo": "optional LLM red-team test set against a live model (OWASP LLM01 to LLM10); MIT; only the user runs it",
}


def _go_rapid_in_gomod(text):
    """Version 4.6: the pgregory.net/rapid version in a go.mod text, or None.
    Only a top-level "require pgregory.net/rapid vX" line, or a line inside a "require ( ... )"
    block, counts. Lines inside exclude, replace or retract blocks do not count. Comment lines
    and trailing comments (for example "// indirect") are ignored."""
    block = None
    for raw in (text or "").splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        if block is not None:
            if line == ")":
                block = None
                continue
            if block == "require":
                m = factory_constants.GO_RAPID_LINE_RE.match( line)
                if m:
                    return m.group(1)
            continue
        m = factory_constants.GO_MOD_BLOCK_RE.match( line)
        if m:
            block = m.group(1)
            continue
        m = factory_constants.GO_RAPID_INLINE_RE.match( line)
        if m:
            return m.group(1)
    return None


def security_prereqs(top):
    """[(kind, tool, why, install)] for one project: the tools of the security layer that it needs."""
    rc, out = git(["ls-files", "-z"], top)
    files = [f for f in out.split("\0") if f] if rc == 0 else []
    base = [os.path.basename(f) for f in files]
    deps = [f for f, b in zip(files, base) if any(fnmatch.fnmatchcase(b, g) for g in SEC_DEP_FILES)]
    res = [("NEED", "gitleaks", "every git repository; " + SEC_WHY["gitleaks"], "brew install gitleaks")]
    if deps:
        res.append(("NEED", "osv-scanner", "dependency files (%s); %s" % (deps[0], SEC_WHY["osv-scanner"]), "brew install osv-scanner"))
        res.append(("NEED", "grype", "dependency files (%s); %s" % (deps[0], SEC_WHY["grype"]), "brew install grype"))
    src = [f for f in files if f.endswith(SEC_SAST_EXT)]
    if src:
        res.append(("NEED", "semgrep", "source files (%s); %s" % (src[0], SEC_WHY["semgrep"]), "brew install semgrep"))
    py = [f for f in files if f.endswith(".py")]
    if py:
        res.append(("NEED", "bandit", "Python files (%s); %s" % (py[0], SEC_WHY["bandit"]), "brew install bandit"))
    llm = ""
    for f, b in zip(files, base):
        if b == "package.json":
            try:
                pj = json.loads(_read(os.path.join(top, f)) or "{}")
            except ValueError:
                pj = {}
            names = set()
            for k in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                names.update((pj.get(k) or {}).keys() if isinstance(pj.get(k), dict) else [])
            hit = sorted(names & set(SEC_LLM_JS))
            if hit:
                llm = "%s names %s" % (f, hit[0])
                break
        elif fnmatch.fnmatchcase(b, "requirements*.txt") or b in ("pyproject.toml", "setup.cfg", "setup.py", "pom.xml",
                                                                    "build.gradle", "build.gradle.kts", "Cargo.toml", "go.mod"):
            m = SEC_LLM_RE.search(_read(os.path.join(top, f)))
            if m:
                llm = "%s names %s" % (f, m.group(1))
                break
    if llm:
        res.append(("OPTIONAL", "promptfoo", "an LLM SDK (%s); %s" % (llm, SEC_WHY["promptfoo"]), "brew install promptfoo"))
    return res


def prereq_list(projects, env_path):
    """[(kind, name, found, why, install)]: kind is NEED (required) or OPTIONAL. Found is True or False."""
    items = []

    def add(kind, name, found, why, inst):
        key = (name, inst)
        for i, it in enumerate(items):
            if (it[1], it[4]) == key:
                if kind == "NEED" and it[0] != "NEED":
                    items[i] = (kind, name, found, why, inst)
                return
        items.append((kind, name, found, why, inst))

    add("NEED", "git", _which("git", env_path), "every factory step (worktrees, commits, notes)", "brew install git")
    add("NEED", "jq", _which("jq", env_path), "factory-run, factory-ship and factory-init read the JSON of wt list", "brew install jq")
    add("NEED", "wt (Worktrunk)", _which("wt", env_path), "one worktree for each request", "brew install worktrunk && wt config shell install")
    # Version 4.5 (Dec 15, 2026, t229u): every factory helper needs Python 3.14 or newer (3.14, 3.15 and later; t236u: 3.12 and 3.13 are refused).
    # Latest release on Dec 15, 2026 (python.org): 3.14.11. Homebrew: python@3.14.
    add("NEED", "python 3.14 or newer", _find_python(env_path),
        "every factory Python helper and shell script needs Python 3.14 or newer (version 4.5, t236u; 3.12 and 3.13 are too old)",
        "brew install python@3.14   (or: uv python install 3.14)")
    add("NEED", "opencode", _which("opencode", env_path), "the factory agents run in OpenCode",
        "brew install anomalyco/tap/opencode-v2   (see https://github.com/anomalyco/opencode)")
    add("OPTIONAL", "sqlite3", _which("sqlite3", env_path), "factory-run and factory-ship look for saved \"Always allow\" approvals",
        "brew install sqlite")
    for raw in projects:
        top = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isdir(top):
            continue
        name = os.path.basename(top.rstrip(os.sep)) or top
        rules = os.path.isfile(os.path.join(top, "business-rules", "RULES.md"))
        prop = "NEED" if rules else "OPTIONAL"
        pwhy = "the rule properties of business-rules/RULES.md" if rules else "rule properties (when the project has business rules)"
        rc, url = git(["remote", "get-url", "origin"], top)
        if rc == 0 and url.strip():
            if "github.com" in url:
                add("OPTIONAL", "gh", _which("gh", env_path), "%s: factory-ship opens the pull request (GitHub)" % name, "brew install gh")
            else:
                add("OPTIONAL", "glab", _which("glab", env_path), "%s: factory-ship opens the merge request (GitLab; without it, git push options)" % name,
                    "brew install glab")
        # Python
        if any(os.path.exists(os.path.join(top, f)) for f in ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg")):
            uvlock = os.path.exists(os.path.join(top, "uv.lock"))
            add("NEED" if uvlock else "OPTIONAL", "uv", _which("uv", env_path),
                "%s: Python with uv.lock (the gate runs the tools with uv)" % name if uvlock else "%s: Python projects with uv" % name,
                "brew install uv")
            add(prop, "hypothesis (%s)" % name, _py_has(top, "hypothesis"), "%s: %s (Python)" % (name, pwhy), _py_add(top, "hypothesis pytest"))
        # JavaScript and TypeScript
        pj = _read(os.path.join(top, "package.json"))
        if pj:
            add("NEED", "node and npm", _which("node", env_path) and _which("npm", env_path), "%s: package.json (lint, types, tests)" % name, "brew install node")
            fc = '"fast-check"' in pj
            add(prop, "fast-check (%s)" % name, fc, "%s: %s (JavaScript, TypeScript)" % (name, pwhy), "%s fast-check" % _node_pm(top))
            web = any('"%s"' % d in pj for d in WEB_UI_DEPS)
            bfile = os.path.isfile(os.path.join(top, ".factory", "bombadil.txt"))
            if web or bfile:
                bkind = "NEED" if bfile else "OPTIONAL"
                bwhy = "%s: .factory/bombadil.txt (the web UI properties)" % name if bfile else "%s: web UI properties (when you write .factory/bombadil.txt)" % name
                has_b = '"@antithesishq/bombadil"' in pj or _which("bombadil", env_path)
                add(bkind, "Bombadil (%s)" % name, has_b, bwhy, "%s @antithesishq/bombadil" % _node_pm(top))
                chrome = any(_which(c, env_path) for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")) or \
                    os.path.exists("/Applications/Google Chrome.app")
                add(bkind, "Google Chrome", chrome, "%s: the browser of the web UI properties" % name, "brew install --cask google-chrome")
                if bfile and _conf(os.path.join(top, ".factory", "bombadil.txt")).get("browser", "own").lower() == "session":
                    add("NEED", "chrome-devtools-mcp", _which("chrome-devtools-mcp", env_path),
                        "%s: browser: session (the Chrome session check)" % name, "npm install -g chrome-devtools-mcp@1.16.0")
        # Java and Kotlin
        pom = _read(os.path.join(top, "pom.xml"))
        gradle = _read(os.path.join(top, "build.gradle")) + _read(os.path.join(top, "build.gradle.kts"))
        if pom or gradle:
            add("NEED", "java (JDK)", _which("java", env_path), "%s: Maven or Gradle build" % name, "brew install openjdk")
            if pom and not os.path.exists(os.path.join(top, "mvnw")):
                add("NEED", "mvn", _which("mvn", env_path), "%s: pom.xml with no mvnw" % name, "brew install maven")
            if gradle and not os.path.exists(os.path.join(top, "gradlew")):
                add("NEED", "gradle", _which("gradle", env_path), "%s: a Gradle build with no gradlew" % name, "brew install gradle")
            build = pom + gradle
            add(prop, "jetCheck (%s)" % name, "jetCheck" in build, "%s: %s (Java)" % (name, pwhy),
                "add to %s: org.jetbrains:jetCheck:0.3.0 (test scope)" % ("pom.xml" if pom else "build.gradle"))
            add("OPTIONAL", "Lincheck (%s)" % name, "lincheck" in build.lower(), "%s: concurrency properties (Java, rules about shared state)" % name,
                "add to %s: org.jetbrains.lincheck:lincheck:4.0 (test scope)" % ("pom.xml" if pom else "build.gradle"))
        # Rust
        cargo = _read(os.path.join(top, "Cargo.toml"))
        if cargo:
            add("NEED", "cargo", _which("cargo", env_path), "%s: Cargo.toml" % name, "curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh   (rustup.rs)")
            add(prop, "proptest (%s)" % name, "proptest" in cargo, "%s: %s (Rust)" % (name, pwhy), "cargo add --dev proptest")
            add("OPTIONAL", "loom (%s)" % name, "loom" in cargo, "%s: concurrency properties (Rust; or shuttle)" % name, "cargo add --dev loom")
        # Go (version 4.6): pgregory.net/rapid, the rule property library of Go.
        gomod = _read(os.path.join(top, "go.mod"))
        if gomod:
            add("NEED", "go", _which("go", env_path), "%s: go.mod" % name, "brew install go")
            has_rapid = _go_rapid_in_gomod(gomod)
            add(prop, "rapid (%s)" % name, has_rapid, "%s: %s (Go)" % (name, pwhy), "go get pgregory.net/rapid")
        # Version 4.5 (Dec 15, 2026, t254u): the complexity layer (factory-complexity). OPTIONAL lines: the layer
        # runs only when the repo configures the tool, or when required-tools.txt names it (a NEED line below).
        # JavaScript and TypeScript use biome or eslint (project dependencies); Java and Kotlin use the PMD, Checkstyle
        # or detekt plugin of the build (project dependencies, not tool installs).
        cxt = _read(os.path.join(top, ".factory", "complexity.txt"))
        if _read(os.path.join(top, "pyproject.toml")) or os.path.exists(os.path.join(top, "setup.py")):
            add("OPTIONAL", "complexipy", _which("complexipy", env_path),
                "%s: the complexity layer for Python (configure [tool.complexipy] in pyproject.toml)" % name,
                "pipx install complexipy   (or: uv tool install complexipy)")
        if os.path.exists(os.path.join(top, "go.mod")):
            add("OPTIONAL", "gocognit", _which("gocognit", env_path) or _which("golangci-lint", env_path),
                "%s: the complexity layer for Go (gocognit, or golangci-lint with gocognit on)" % name,
                "go install github.com/uudashr/gocognit/cmd/gocognit@latest")
        if cargo:
            add("OPTIONAL", "clippy", _which("cargo-clippy", env_path),
                "%s: the complexity layer for Rust (clippy::cognitive_complexity)" % name, "rustup component add clippy")
        if re.search(r"(?mi)^\s*lizard\s*:\s*(on|yes|true)", cxt):
            add("OPTIONAL", "lizard", _which("lizard", env_path), "%s: .factory/complexity.txt has lizard: on" % name,
                "pipx install lizard   (or: uv tool install lizard)")
        # Version 4.5 (Dec 16, 2026, t262u): optional coverage-guided fuzzing (off by default; opt in with
        # ".factory/fuzz.txt" with "fuzz: on", or FACTORY_FUZZ=1). OPTIONAL lines only. The factory never installs a tool.
        # Go native fuzzing is part of the go tool, so Go needs no extra tool.
        if _read(os.path.join(top, "pyproject.toml")) or os.path.exists(os.path.join(top, "setup.py")):
            try:
                import importlib.util as _ilu
                _ath = _ilu.find_spec("atheris") is not None
            except Exception:
                _ath = False
            add("OPTIONAL", "atheris", _ath, "%s: coverage-guided fuzzing for Python parsers (optional, opt-in)" % name,
                "pipx install atheris   (or: uv pip install atheris)")
        if cargo:
            add("OPTIONAL", "cargo-fuzz", _which("cargo-fuzz", env_path),
                "%s: coverage-guided fuzzing for Rust parsers (optional, opt-in)" % name, "cargo install cargo-fuzz")
        if pom or gradle:
            add("OPTIONAL", "jazzer", _which("jazzer", env_path),
                "%s: coverage-guided fuzzing for Java and Kotlin parsers (optional, opt-in)" % name,
                "download Jazzer from https://github.com/CodeIntelligenceTesting/jazzer/releases and put jazzer on PATH")
        if os.path.exists(os.path.join(top, "package.json")):
            add("OPTIONAL", "Jazzer.js", os.path.exists(os.path.join(top, "node_modules", "@jazzer.js", "core")),
                "%s: coverage-guided fuzzing for JavaScript and TypeScript parsers (optional, opt-in; a project dependency)" % name,
                "npm install --save-dev @jazzer.js/core")
        # Load (factory-load)
        lt = os.path.join(top, ".factory", "load.txt")
        if os.path.isfile(lt):
            c = _conf(lt)
            tool = c.get("tool", "")
            if tool == "locust":
                found = any(os.path.exists(os.path.join(top, v, "bin", "locust")) for v in (".venv", "venv")) or _which("locust", env_path) \
                    or _py_has(top, "locust")
                add("NEED", "locust (%s)" % name, found, "%s: .factory/load.txt tool: locust (factory-load)" % name,
                    "uv add --dev locust" if os.path.exists(os.path.join(top, "uv.lock")) else "uv tool install locust")
            elif tool == "artillery":
                found = os.path.exists(os.path.join(top, "node_modules", ".bin", "artillery")) or '"artillery"' in pj or _which("artillery", env_path)
                add("NEED", "artillery (%s)" % name, found, "%s: .factory/load.txt tool: artillery (factory-load)" % name, "%s artillery" % _node_pm(top))
            elif tool == "command" and c.get("run"):
                first = c["run"].split()[0]
                found = _which(first, env_path) or os.path.exists(os.path.join(top, first))
                add("NEED", first, found, "%s: .factory/load.txt run: (factory-load)" % name, "install %s (the load tool that the user chose)" % first)
        # Dec 12, 2026, 9:01 PM: a project with a justfile runs its recipes with just.
        # Version 4.4 (Dec 15, 2026): the security layer (factory-security). A tool that the project
        # needs is a NEED line; the factory never installs it. The same rules as factory-security --plan.
        for kind, tool, why, inst in security_prereqs(top):
            add(kind, tool, _which(tool, env_path), "%s: %s" % (name, why), inst)
        jf = [f for f in ("justfile", "Justfile", ".justfile") if os.path.isfile(os.path.join(top, f))]
        if jf:
            add("OPTIONAL", "just (%s)" % name, _which("just", env_path),
                "%s: %s (the agents run its recipes with just)" % (name, jf[0]), "brew install just")
        # required-tools.txt
        for line in _read(os.path.join(top, ".factory", "required-tools.txt")).splitlines():
            t = line.split("#", 1)[0].strip()
            if t and t not in ("bombadil",):
                add("NEED", t, _which(t, env_path), "%s: .factory/required-tools.txt names it" % name, "install %s (see coding-standards.md of the kit)" % t)
    return items


def prereqs(projects, rep, env_path=None, show_ok=False):
    """Add the NEED and OPTIONAL lines. Returns the number of required tools that are missing."""
    env_path = env_path or os.environ.get("PATH", "")
    need = 0
    for kind, name, found, why, inst in prereq_list(projects, env_path):
        if found:
            if show_ok:
                rep.add("OK", "prereq: %s found" % name)
            continue
        if kind == "NEED":
            need += 1
        rep.add(kind, "prereq: %s is missing. Why: %s. Install it yourself: %s" % (name, why, inst))
    if need:
        rep.add("HAND", "prereq: %d required %s missing. The factory never installs a tool: run each NEED command "
                "above, then run the check again." % (need, "tool is" if need == 1 else "tools are"))
    else:
        rep.add("OK", "prereq: every required tool is installed")
    return need


def checks(kit, projects, rep, files=None):
    env = dict(os.environ)
    env["PATH"] = os.path.join(kit, "bin") + os.pathsep + env.get("PATH", "")
    env["FACTORY_KIT"] = kit
    v = kit_version(kit)
    rep.add("OK" if v == VERSION else "FAIL", "kit version %s (expected %s)" % (v, VERSION))
    if shutil.which("wt", path=env["PATH"]) is None:
        rep.add("FAIL", "wt (Worktrunk) is not installed. Install it: brew install worktrunk (C2).")
    if not os.path.isfile(os.path.join(kit, "models", "models.json")) and not os.path.isfile(os.path.join(kit, "models", "allowed-models.txt")):
        rep.add("FAIL", "no saved model configuration in the kit. Run factory-models.")
    missing = [r for r in sorted(files or {}) if not os.path.exists(os.path.join(kit, r))]
    if missing:
        rep.add("FAIL", "%d kit files are missing, for example %s. Run factory_setup.py --apply." % (len(missing), missing[0]))
    rc, out = run([os.path.join(kit, "bin", "factory-install"), "--check"], cwd=kit, env=env)
    last = out.strip().splitlines()[-1] if out.strip() else ""
    rep.add("OK" if rc == 0 else "FAIL", "factory-install --check: %s" % last)
    rc, out = run([sys.executable, os.path.join(kit, "bin", "factory_models.py"), "check"], cwd=kit, env=env)
    for l in out.splitlines():
        if " FAIL " in l or " WARN " in l or "models: OK" in l:
            rep.add("FAIL" if " FAIL " in l else ("WARN" if " WARN " in l else "OK"), l)
    for raw in projects:
        path = os.path.abspath(os.path.expanduser(raw))
        rc, top = git(["rev-parse", "--show-toplevel"], path) if os.path.isdir(path) else (1, "")
        if rc != 0:
            rep.add("SKIP", "%s: not a git repository or worktree" % raw)
            continue
        top = top.strip()
        rc, out = run(["factory-init", "--check"], cwd=top, env=env)
        rep.add("OK" if rc == 0 else "FAIL", "%s: factory-init --check" % short(top))
    prereqs(projects, rep, env["PATH"])


def extra_cmd(argv):
    """factory-init --contracts helpers: --extra-has AGENT LINES (exit 0 when every rule is in the
    file) and --extra-add AGENT LINES (add them, with a backup). LINES: one JSON rule on each line.
    The kit is the folder of this script."""
    kit = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    path = os.path.join(kit, "extra-permissions.json")
    if len(argv) != 3:
        sys.stderr.write("usage: factory_setup.py --extra-has|--extra-add AGENT LINES\n")
        return 2
    agent = argv[1] if argv[1].startswith("factory-") else "factory-" + argv[1]
    try:
        want = [json.loads(l) for l in argv[2].splitlines() if l.strip()]
    except ValueError:
        sys.stderr.write("factory_setup.py: the rules are not JSON\n")
        return 2
    text = read_file(path)
    try:
        data = json.loads(text) if text else {}
    except ValueError:
        print("contracts: %s is not valid JSON; nothing written" % short(path))
        return 1
    rules = data.get(agent) if isinstance(data.get(agent), list) else []
    have = {rule_key(r) for r in rules if isinstance(r, dict)}
    add = [r for r in want if rule_key(r) not in have]
    if argv[0] == "--extra-has":
        return 0 if not add else 1
    if not add:
        print("contracts: the lines are in %s already" % short(path))
        return 0
    if text is not None:
        shutil.copy2(path, path + ".bak-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    data[agent] = rules + add
    with factory_lock.safe_open_write(path, "w", root=kit) as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print("contracts: %d lines written to %s. Now run: python3 %s --apply-extra" % (
        len(add), short(path), short(os.path.join(kit, "bin", "factory_setup.py"))))
    return 0


def main(argv):
    if argv and argv[0] in ("--extra-has", "--extra-add"):
        return extra_cmd(argv)
    if sys.version_info < MIN_PY:
        print("FAIL python %d.%d is too old. Python 3.14 or newer is necessary: brew install python@3.14 (or: uv python install 3.14)." % sys.version_info[:2])
        return 1
    mode, setup, kit, models_file, projects, sets, as_json = "dry-run", None, None, None, [], [], False
    reset_models = False
    provider_filter = None
    accept_defaults = False
    mode_given = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--dry-run", "--apply", "--check", "--apply-extra", "--prereqs"):
            if mode_given and a[2:] != mode:
                sys.stderr.write("factory_setup.py: use only one of --dry-run, --apply, --check and --prereqs\n")
                return 2
            mode, mode_given = a[2:], True
        elif a == "--setup-file" and i + 1 < len(argv):
            i += 1
            setup = argv[i]
        elif a == "--kit" and i + 1 < len(argv):
            i += 1
            kit = argv[i]
        elif a == "--models-file" and i + 1 < len(argv):
            i += 1
            models_file = argv[i]
        elif a == "--set" and i + 1 < len(argv):
            i += 1
            sets.append(argv[i])
        elif a == "--projects":
            while i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                i += 1
                projects.append(argv[i])
        elif a == "--projects-file" and i + 1 < len(argv):
            i += 1
            with open(argv[i]) as f:
                projects += [l.split("#", 1)[0].strip() for l in f if l.split("#", 1)[0].strip()]
        elif a == "--json":
            as_json = True
        elif a in ("--reset-models", "--reconfigure-models"):
            reset_models = True
        elif a == "--providers" and i + 1 < len(argv):
            i += 1
            provider_filter = argv[i]
        elif a in ("--accept-defaults", "--non-interactive"):
            accept_defaults = True
        elif a in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        else:
            sys.stderr.write("factory_setup.py: unknown option %s (see --help)\n" % a)
            return 2
        i += 1
    rep = Report()
    if mode == "prereqs":
        need = prereqs(projects, rep, show_ok=True)
        rc = finish(rep, mode, as_json)
        return 1 if need else rc
    kit = kit or os.environ.get("FACTORY_KIT")
    own = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    if not kit and mode == "apply-extra" and os.path.isfile(os.path.join(own, "VERSION")):
        kit = own
    if not kit:
        det = detect_kit()
        places = []
        for src_, k in det:
            if k not in places:
                places.append(k)
        if len(places) > 1:
            rep.add("FAIL", "detect: two kits are installed: %s. Give the one to use with --kit DIR (or FACTORY_KIT). Nothing is changed." % (
                "; ".join("%s (%s)" % (short(k), ", ".join(s_ for s_, k2 in det if k2 == k)) for k in places)))
            return finish(rep, mode, as_json)
        if places:
            kit = places[0]
            if os.path.isfile(os.path.join(DEFAULT_KIT, "VERSION")) and os.path.realpath(DEFAULT_KIT) != os.path.realpath(kit):
                rep.add("FAIL", "detect: two kits: %s (installed, found by %s) and %s. Keep one, or give it with --kit DIR. Nothing is changed." % (
                    short(kit), det[0][0], short(DEFAULT_KIT)))
                return finish(rep, mode, as_json)
            if os.path.realpath(kit) != os.path.realpath(DEFAULT_KIT):
                rep.add("INFO", "detect: the installed kit is %s (found by %s); this run keeps it there" % (short(kit), det[0][0]))
    kit = os.path.abspath(os.path.expanduser(kit or DEFAULT_KIT))
    where = shutil.which("factory-status")
    if where and not os.path.realpath(where).startswith(os.path.realpath(kit) + os.sep):
        rep.add("INFO", "note: factory-status on PATH is %s, not in the kit %s" % (short(os.path.realpath(where)), short(kit)))
    if mode == "apply-extra":
        apply_extra(kit, rep)
    elif mode == "check":
        files = None
        if setup and os.path.isfile(setup):
            with open(setup) as f:
                files = relocate(kit_files(f.read()), kit)
        checks(kit, projects, rep, files)
    else:
        if not setup or not os.path.isfile(setup):
            sys.stderr.write("factory_setup.py: --setup-file PATH (factory-setup.md version %s) is necessary\n" % VERSION)
            return 2
        with open(setup) as f:
            text = f.read()
        sv = setup_version(text)
        files = relocate(kit_files(text), kit)
        fm = load_models(files) if files else None
        kv = kit_version(kit)
        if kv == "?":
            rep.add("FAIL", "detect: %s exists but has no VERSION file. It is not a factory kit. %s. Nothing is changed." % (short(kit), SUPPORTED))
        elif kv in UPGRADE_FROM:
            rep.add("INFO", "detect: kit %s is version %s: this run upgrades it to %s" % (short(kit), kv, VERSION))
        elif kv == VERSION:
            rep.add("INFO", "detect: kit %s is already version %s: this run repairs differences only" % (short(kit), kv))
        elif kv == "none":
            rep.add("INFO", "detect: no kit in %s: this run installs version %s" % (short(kit), VERSION))
        else:
            rep.add("FAIL", "detect: kit %s is version %s. %s. Nothing is changed." % (short(kit), kv, SUPPORTED))
        if not rep.fails:
            prereqs(projects, rep)
        if rep.fails:
            pass
        elif sv != VERSION:
            rep.add("FAIL", "the setup file is version %s, not %s" % (sv, VERSION))
        elif not files or fm is None or "opencode/factory-repo.jsonc" not in files:
            rep.add("FAIL", "the setup file is not complete (the B5 kit files are missing)")
        else:
            inst = Install(kit, files, fm, projects, mode == "apply", rep, as_json=as_json)
            if reset_models:
                rep.add("INFO", "models: --reconfigure-models: running model discovery and selection")
            if inst.models_part(
                models_file=models_file,
                sets=sets,
                reconfigure=reset_models,
                provider_filter=provider_filter,
                accept_defaults=accept_defaults,
            ):
                inst.kit_part()
                env = inst.install_part()
                inst.project_part(env)
                if inst.backup:
                    rep.add("INFO", "backup: %s" % short(inst.backup))
                if mode == "apply":
                    checks(kit, inst.done, rep, files)
                    if not rep.fails:
                        save_kit_place(kit, rep)
                    inst.hand(kv != "none")
    return finish(rep, mode, as_json)


def finish(rep, mode, as_json):
    summary = "summary: mode %s, %d actions, %d FAIL" % (mode, rep.actions, rep.fails)
    if as_json:
        print(json.dumps({"mode": mode, "fail": rep.fails, "actions": rep.actions, "lines": rep.lines}, sort_keys=True))
    else:
        print("\n".join(rep.lines + [summary]))
    return 1 if rep.fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
