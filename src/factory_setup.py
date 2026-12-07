#!/usr/bin/env python3
"""factory_setup.py: install the software factory version 3.7 with one command.
Python 3.9 or later, standard library only.

Usage (the default mode is --dry-run; it changes nothing):
  python3 factory_setup.py --setup-file PATH/factory-setup.md --models-file LIST [--projects DIR ...] --dry-run
  python3 factory_setup.py --setup-file PATH/factory-setup.md --models-file LIST [--projects DIR ...] --apply
  python3 factory_setup.py [--projects DIR ...] --check
Options:
  --setup-file PATH     the factory-setup.md (version 3.7) that holds the kit files (B5)
  --models-file LIST    the models that OpenCode can reach: one full ID (provider/model) on
                        each line, as "opencode models" prints it. "-" reads the list from the
                        input. Without it, the list that the kit saved before is used.
  --set AGENT=ID        choose the model of one agent yourself (the ID must be in the list)
  --projects DIR ...    project folders (git repositories or worktrees) to turn the factory on
                        in. Give the main or master worktree of each project, and any other
                        worktree that you use. A path that is not a git folder is skipped.
  --projects-file FILE  one project folder on each line (# starts a comment)
  --kit DIR             the kit (default $FACTORY_KIT or ~/factory-kit)
  --json                print the result as one JSON object (for agents)
Exit: 0 no FAIL, 1 one or more FAIL lines, 2 wrong usage.

Rules: it never commits, resets, pushes, fetches or deletes. Before it changes a file that
exists (a kit file, or a git setting file of a project), it copies the file into
~/factory-backup-<time>/. It edits no file of your global OpenCode, Worktrunk, Ghostty or shell
setup (PATH, the Worktrunk hook and Ghostty stay steps for you: HAND lines).
"""
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

VERSION = "3.7"
MIN_PY = (3, 9)
HOME = os.path.expanduser("~")
KIT_PREFIX = "~/factory-kit/"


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
    return run(["git", "-C", cwd] + args)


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
        with open(path, "w") as f:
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


# ---- the install ---------------------------------------------------------------------
class Install:
    def __init__(self, kit, files, fm, projects, apply, rep):
        self.kit, self.files, self.fm, self.projects, self.apply, self.rep = kit, files, fm, projects, apply, rep
        self.backup = None
        self.models = None
        self.done = []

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

    # -- the allow list --
    def models_part(self, list_text, sets):
        fm = self.fm
        ids, errors, notes = fm.parse_list(list_text)
        if errors:
            for e in errors:
                self.rep.add("FAIL", "model list: " + e)
            self.rep.add("FAIL", "model list: rejected. Nothing is changed.")
            return False
        for n in notes:
            self.rep.add("INFO", "model list: " + n)
        saved = os.path.join(self.kit, "models", "overrides.txt")
        old = fm.read_text(saved)
        ov, ov_notes = fm.parse_overrides("\n".join(sets) if sets else old, ids)
        if sets:
            prev, _ = fm.parse_overrides(old, ids)
            prev.update(ov)
            ov = prev
        for n in ov_notes:
            self.rep.add("WARN", "model list: " + n)
        listed = fm.listed_models()
        if listed is None:
            self.rep.add("WARN", 'models: "opencode models" did not run, so the IDs are not checked against it.')
        else:
            for i in ids:
                if i.split("#", 1)[0] not in listed:
                    self.rep.add("WARN", 'models: %s is not in the output of "opencode models".' % i)
        res = fm.plan(ids, ov)
        for a in fm.AGENTS:
            name = "title" if a == "title" else "factory-" + a
            self.rep.add("INFO", "model %s: main %s, fallback %s" % (
                name, res["main"].get(a) or "(ASK)", res["fallback"].get(a) or "(ASK)"))
        for n in res["notes"]:
            self.rep.add("INFO", "model " + n)
        for a in res["asks"]:
            self.rep.add("HAND", "model " + a)
        blocked = bool(res["asks"])
        for name in ("main", "fallback"):
            for r in fm.rules(dict((a, m) for a, m in res[name].items() if m)):
                kind = r.split(" ", 1)[0]
                self.rep.add("FAIL" if kind == "FAIL" else "WARN", "models (%s set): %s" % (name, r.split(" ", 1)[1]))
                blocked = blocked or kind == "FAIL"
        if res["asks"]:
            self.rep.add("FAIL", "models: %d agents have no model. Give each one with --set AGENT=ID." % len(res["asks"]))
        if blocked:
            return False
        active = (fm.read_text(os.path.join(self.kit, "models", "active-set.txt")) or "main").strip()
        active = active if active in ("main", "fallback") else "main"
        if active == "fallback":
            self.rep.add("INFO", "models: the kit uses the fallback set (models/active-set.txt). Run factory_models.py use main --apply to go back.")
        self.models = (ids, ov, res[active], active)
        return True

    # -- kit --
    def kit_part(self):
        new = changed = same = 0
        main = self.models[2] if self.models else {}
        for rel, body in sorted(self.files.items()):
            body = self.fm.render(rel, body, main) if self.fm else body
            full = os.path.join(self.kit, rel)
            if os.path.isfile(full):
                with open(full) as f:
                    if f.read() == body:
                        same += 1
                        continue
                changed += 1
            else:
                new += 1
            if self.apply:
                if os.path.isfile(full):
                    self.copy(full)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w") as f:
                    f.write(body)
                if rel.startswith(("bin/", "hooks/")):
                    os.chmod(full, 0o755)
        verb = "DONE" if self.apply else "PLAN"
        self.rep.add(verb, "kit %s: %d new files, %d changed files, %d files the same" % (short(self.kit), new, changed, same))
        if self.apply:
            with open(os.path.join(self.kit, "VERSION"), "w") as f:
                f.write(VERSION + "\n")
            if self.models:
                ids, ov, _, active = self.models
                self.fm.save_state(self.kit, ids, ov, active)
                self.rep.add("DONE", "model list saved in %s/models (%s set written into the kit files)" % (short(self.kit), active))

    def install_part(self):
        env = dict(os.environ)
        env["PATH"] = os.path.join(self.kit, "bin") + os.pathsep + os.path.join(HOME, "bin") + os.pathsep + env.get("PATH", "")
        env["FACTORY_KIT"] = self.kit
        if not self.apply:
            self.rep.add("PLAN", "run factory-install in %s (it adds links only)" % short(self.kit))
            return env
        rc, out = run([os.path.join(self.kit, "bin", "factory-install")], cwd=self.kit, env=env)
        last = out.strip().splitlines()[-1] if out.strip() else ""
        self.rep.add("DONE" if rc == 0 else "FAIL", "factory-install: %s" % last)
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
            self.rep.add("INFO", "project %s" % short(main))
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

    def hand(self):
        self.rep.add("HAND", "put %s/bin and ~/bin on PATH in ~/.zshrc (C1), add the Worktrunk pre-start hook (C2) and the Ghostty file (C6)" % short(self.kit))
        self.rep.add("HAND", "quit every OpenCode window and run: opencode service restart")


def checks(kit, projects, rep, files=None):
    env = dict(os.environ)
    env["PATH"] = os.path.join(kit, "bin") + os.pathsep + env.get("PATH", "")
    env["FACTORY_KIT"] = kit
    v = kit_version(kit)
    rep.add("OK" if v == VERSION else "FAIL", "kit version %s (expected %s)" % (v, VERSION))
    if not os.path.isfile(os.path.join(kit, "models", "allowed-models.txt")):
        rep.add("FAIL", "no saved model list in the kit. Run factory_models.py allow --file LIST --apply.")
    missing = [r for r in sorted(files or {}) if not os.path.exists(os.path.join(kit, r))]
    if missing:
        rep.add("FAIL", "%d kit files are missing, for example %s. Run factory_setup.py --apply." % (len(missing), missing[0]))
    rc, out = run([os.path.join(kit, "bin", "factory-install"), "--check"], cwd=kit, env=env)
    last = out.strip().splitlines()[-1] if out.strip() else ""
    rep.add("OK" if rc == 0 else "FAIL", "factory-install --check: %s" % last)
    rc, out = run(["python3", os.path.join(kit, "bin", "factory_models.py"), "check"], cwd=kit, env=env)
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


def main(argv):
    if sys.version_info < MIN_PY:
        print("FAIL python3 %d.%d is too old. Version 3.9 or later is necessary." % sys.version_info[:2])
        return 1
    mode, setup, kit, models_file, projects, sets, as_json = "dry-run", None, None, None, [], [], False
    mode_given = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--dry-run", "--apply", "--check"):
            if mode_given and a[2:] != mode:
                sys.stderr.write("factory_setup.py: use only one of --dry-run, --apply and --check\n")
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
        elif a in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        else:
            sys.stderr.write("factory_setup.py: unknown option %s (see --help)\n" % a)
            return 2
        i += 1
    kit = os.path.abspath(os.path.expanduser(kit or os.environ.get("FACTORY_KIT") or os.path.join(HOME, "factory-kit")))
    rep = Report()
    if mode == "check":
        files = None
        if setup and os.path.isfile(setup):
            with open(setup) as f:
                files = kit_files(f.read())
        checks(kit, projects, rep, files)
    else:
        if not setup or not os.path.isfile(setup):
            sys.stderr.write("factory_setup.py: --setup-file PATH (factory-setup.md version %s) is necessary\n" % VERSION)
            return 2
        with open(setup) as f:
            text = f.read()
        sv = setup_version(text)
        files = kit_files(text)
        fm = load_models(files) if files else None
        if sv != VERSION:
            rep.add("FAIL", "the setup file is version %s, not %s" % (sv, VERSION))
        elif not files or fm is None or "opencode/factory-repo.jsonc" not in files:
            rep.add("FAIL", "the setup file is not complete (the B5 kit files are missing)")
        else:
            if models_file == "-":
                list_text = sys.stdin.read()
            elif models_file:
                try:
                    with open(models_file) as f:
                        list_text = f.read()
                except OSError:
                    list_text = None
                    rep.add("FAIL", "cannot read the model list %s" % models_file)
            else:
                list_text = fm.read_text(os.path.join(kit, "models", "allowed-models.txt"))
                if list_text is None:
                    rep.add("FAIL", "no model list. Ask the user for the models that OpenCode can reach (run opencode models), one provider/model on each line, and give the file with --models-file.")
            inst = Install(kit, files, fm, projects, mode == "apply", rep)
            if list_text is not None and inst.models_part(list_text, sets):
                inst.kit_part()
                env = inst.install_part()
                inst.project_part(env)
                if inst.backup:
                    rep.add("INFO", "backup: %s" % short(inst.backup))
                if mode == "apply":
                    checks(kit, inst.done, rep, files)
                    inst.hand()
    summary = "summary: mode %s, %d actions, %d FAIL" % (mode, rep.actions, rep.fails)
    if as_json:
        print(json.dumps({"mode": mode, "fail": rep.fails, "actions": rep.actions, "lines": rep.lines}, sort_keys=True))
    else:
        print("\n".join(rep.lines + [summary]))
    return 1 if rep.fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
