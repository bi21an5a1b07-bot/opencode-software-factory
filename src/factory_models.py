#!/usr/bin/env python3
"""~/factory-kit/bin/factory_models.py: the models of the factory agents.

Version 3.7. Python 3.9 or later, standard library only (macOS system python3 is 3.9).
Called by "factory-status --models" and "factory-status --summary". You can run it alone:

  factory_models.py allow [--file LIST | --file -] [--set AGENT=ID ...] [--apply | --yes] [--json]
        Read the list of models that OpenCode can reach (one full ID on each line, as
        "opencode models" prints it: provider/model). Without --file, the saved list of the kit is
        used again. Print the table: a main and a fallback model for each agent, chosen only
        from the list. Without --apply nothing is written. With --apply (or --yes) the list and
        the main set are saved in the kit (models/) and in the kit agent files. Run it again
        after the list changes.
  factory_models.py use main|fallback [--apply]
        Write the main set or the fallback set, from the saved list, into the kit files.
  factory_models.py check [--offline] [--json]   FAIL, WARN and OK lines; exit 1 on a FAIL
  factory_models.py family MODEL...              print the family of each model ID
  factory_models.py sets [--json]                the role preferences and their family check

The list and the choices are saved in the kit (models/allowed-models.txt, overrides.txt,
active-set.txt). Nothing is written to the global OpenCode config.

Role preferences are bare model names (no provider). A preference is matched to the ID in the
list with that model name, whatever the provider prefix is. When a preferred model is not in
the list, the closest known model by tier is used (tier 1 cheap, 2 small, 3 mid, 4 strong), with
the family rules. A model that this script does not know is never chosen by itself: it is left
for you ("ASK" line). Then give it with --set AGENT=ID.

Where a model comes from, for the check: the "agents" object of the kit repo config
(opencode/factory-repo.jsonc) wins over the "model:" line of the agent file in
~/.config/opencode/agents/factory-<name>.md.

Families (version 3.7):
  gemini-4-*            -> gemini-4    (one lineage: Carbon is based on Argon)
  gemini-*flash*        -> gemini-flash
  gemini-*pro*          -> gemini-pro  (Gemini Pro and Gemini Flash are different families)
  other gemini-*        -> gemini-other, with a WARN (unknown class)
  gpt-oss-*             -> gpt-oss     (open-weight line, not the gpt-5 line)
  gpt-5.x and others    -> the name cut at the first digit, dash or dot (gpt, nova,
                                        nemotron, qwen, glm)
"""
import json
import os
import re
import subprocess
import sys

PLACEHOLDER = "PROVIDER"
AGENTS = ["orchestrator", "planner", "builder", "builder-strong", "verifier", "reviewer",
          "review-rules", "review-bugs", "review-history", "review-score", "title"]
# Role preferences (bare model names). Based on the Dec 6, 2026 price list; install.md, section 3.
SETS = {
    "main": {
        "orchestrator": "gemini-4-hydrogen", "planner": "gemini-4-carbon",
        "builder": "gemini-4-hydrogen", "builder-strong": "gemini-4-carbon",
        "verifier": "gpt-5.6-terra", "reviewer": "gpt-5.6-luna",
        "review-rules": "gpt-5.6-luna", "review-bugs": "gpt-5.6-terra",
        "review-history": "nemotron-super-120b", "review-score": "gpt-oss-120b",
        "title": "nova-micro",
    },
    "fallback": {
        "orchestrator": "gemini-3.8-flash", "planner": "gemini-4-hydrogen",
        "builder": "gemini-3.8-flash", "builder-strong": "gemini-4-hydrogen",
        "verifier": "gpt-5.6-terra", "reviewer": "gpt-5.6-luna",
        "review-rules": "gpt-oss-120b", "review-bugs": "gpt-5.6-luna",
        "review-history": "nemotron-super-120b", "review-score": "gpt-oss-20b",
        "title": "nova-micro",
    },
}
# Known models, cheapest first (the order is the price order of the Dec 6, 2026 list), with a tier.
TIERS = [
    ("nova-micro", 1), ("nova-lite", 1), ("gpt-oss-20b", 1),
    ("gpt-oss-120b", 2), ("nemotron-super-120b", 2), ("gpt-5.6-luna", 2), ("nova-pro", 2),
    ("gemini-3.7-flash", 3), ("gemini-3.8-flash", 3), ("gemini-4-hydrogen", 3),
    ("gemini-3.5-flash", 3), ("gemini-3.1-pro-preview", 3),
    ("gemini-4-neon", 4), ("gpt-5.6-terra", 4), ("gpt-5.4", 4), ("gemini-4-argon", 4), ("gemini-4-carbon", 4),
]
TIER = dict(TIERS)
ORDER = dict((m, i) for i, (m, _) in enumerate(TIERS))
# The vendor deprecated these: never chosen by a substitution (you can still use --set).
DEPRECATED = {"gemini-4-argon", "gemini-3.7-flash"}
# On a tie, these roles take the stronger model and the others take the cheaper one.
HIGH_ROLES = {"orchestrator", "planner", "builder", "builder-strong", "verifier", "review-bugs"}
CORE = ["orchestrator", "planner", "builder", "builder-strong", "verifier"]
REVIEW = ["review-rules", "review-bugs", "review-history", "review-score", "reviewer"]
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._:@+/-]*(#[A-Za-z0-9._-]+)?$")


def strip_jsonc(text):
    """Remove // and /* */ comments outside strings, and trailing commas."""
    out, i, n, ins = [], 0, len(text), False
    while i < n:
        c = text[i]
        if ins:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                ins = False
            i += 1
            continue
        if c == '"':
            ins = True
            out.append(c)
            i += 1
            continue
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def family(model):
    m = model.split("#", 1)[0]
    if m.split("/", 1)[0] == PLACEHOLDER:
        return "placeholder"
    n = m.rsplit("/", 1)[-1].lower()
    if n.startswith(("strong_", "weak_")):
        return "placeholder"
    if "gemini" in n:
        if re.match(r"gemini-4([-.]|$)", n):
            return "gemini-4"
        if "flash" in n:
            return "gemini-flash"
        if "pro" in n:
            return "gemini-pro"
        return "gemini-other"
    if n.startswith("gpt-oss"):
        return "gpt-oss"
    c = re.sub(r"[-._0-9].*$", "", n)
    return c or n


def bare(model):
    """The model name without the provider prefix and the variant, in lower case."""
    m = model.split("#", 1)[0]
    return (m.split("/", 1)[1] if "/" in m else m).lower()


def kit_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")


def repo_agents(kit):
    path = os.path.join(kit, "opencode", "factory-repo.jsonc")
    try:
        with open(path) as f:
            data = json.loads(strip_jsonc(f.read()))
        agents = data.get("agents") or {}
        return agents if isinstance(agents, dict) else {}
    except (OSError, ValueError):
        return {}


def file_model(name):
    path = os.path.join(config_home(), "opencode", "agents", "factory-%s.md" % name)
    try:
        with open(path) as f:
            lines = f.read().split("\n")
    except OSError:
        return ""
    if not lines or lines[0].strip() != "---":
        return ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("model:"):
            return line[len("model:"):].strip().strip('"')
    return ""


def agent_model(name, agents):
    entry = agents.get("factory-" + name)
    if isinstance(entry, dict) and entry.get("model"):
        return str(entry["model"])
    return file_model(name)


def listed_models():
    try:
        p = subprocess.run(["opencode", "models"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           universal_newlines=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0 or not p.stdout.strip():
        return None
    return set(l.strip() for l in p.stdout.splitlines() if l.strip())


def models_dir(kit):
    return os.path.join(kit, "models")


def read_text(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def saved_ids(kit):
    text = read_text(os.path.join(models_dir(kit), "allowed-models.txt"))
    if text is None:
        return None
    return parse_list(text)[0]


def check(online=True):
    lines, fails, warns = [], 0, 0
    fam = {}
    listed = listed_models() if online else None
    if online and listed is None:
        lines.append('models: WARN not verified: "opencode models" did not run, so the model IDs are not checked against it.')
        warns += 1
    kit = kit_dir()
    agents = repo_agents(kit)
    saved = saved_ids(kit)
    saved_bare = set(i.split("#", 1)[0] for i in saved) if saved else None
    other = set()
    no_model = []
    hint = "Run factory_models.py allow --file LIST --apply (Part 0)."
    for a in CORE + REVIEW:
        m = agent_model(a, agents)
        if not m:
            if a in CORE:
                lines.append("models: WARN factory-%s has no model line (it uses the session model)." % a)
                warns += 1
            else:
                no_model.append(a)
            continue
        f = family(m)
        if f == "placeholder":
            lines.append("models: FAIL factory-%s still has the placeholder %s. %s" % (a, m, hint))
            fails += 1
            continue
        plain = m.split("#", 1)[0]
        if listed is not None and plain not in listed:
            lines.append('models: FAIL factory-%s uses %s, which "opencode models" does not list.' % (a, plain))
            fails += 1
        elif saved_bare is not None and plain not in saved_bare:
            lines.append("models: WARN factory-%s uses %s, which is not in the saved list of the kit. Run factory_models.py allow." % (a, plain))
            warns += 1
        if f == "gemini-other":
            other.add(m)
        fam[a] = f
    fb, fs, fv, fo = fam.get("builder"), fam.get("builder-strong"), fam.get("verifier"), fam.get("orchestrator")
    if fv and fv == fb:
        lines.append("models: FAIL the verifier family (%s) is the same as the builder family. Use another family for the verifier." % fv)
        fails += 1
    elif fv and fv == fs:
        lines.append("models: WARN the verifier family (%s) is the same as the strong builder family. An escalated task is then checked by its own family." % fv)
        warns += 1
    for a in no_model:
        if fo and fo == fb:
            lines.append("models: WARN factory-%s has no model, so it uses the session model (family %s, the same as the builder). Set another family for the reviewers (A4a)." % (a, fo))
            warns += 1
    for a in REVIEW:
        if a in fam and fam[a] == fb:
            lines.append("models: WARN factory-%s has the same family (%s) as the builder." % (a, fam[a]))
            warns += 1
    for m in sorted(other):
        lines.append("models: WARN %s is a Gemini model of unknown class. It counts as its own family (gemini-other). Check the family rules by hand." % m)
        warns += 1
    if fails == 0 and warns == 0:
        lines.append("models: OK (families: orchestrator %s, planner %s, builder %s, strong builder %s, verifier %s)" % (
            fo or "?", fam.get("planner") or "?", fb or "?", fs or "?", fv or "?"))
    return {"fail": fails, "warn": warns, "lines": lines, "families": fam}


def rules(models):
    """The family rules for one set {agent: model}. Returns a list of FAIL and WARN texts."""
    f = dict((a, family(m)) for a, m in models.items() if m)
    out = []
    if f.get("verifier") and f.get("verifier") == f.get("builder"):
        out.append("FAIL verifier and builder are both %s" % f["verifier"])
    elif f.get("verifier") and f.get("verifier") == f.get("builder-strong"):
        out.append("WARN verifier and strong builder are both %s" % f["verifier"])
    for a in REVIEW:
        if a in f and f[a] == f.get("builder"):
            out.append("WARN %s has the family of the builder (%s)" % (a, f[a]))
    for a, x in sorted(f.items()):
        if x in ("placeholder", "gemini-other"):
            out.append("WARN %s: %s is a placeholder or a Gemini model of unknown class" % (a, models[a]))
    return out


# ---- the allow list --------------------------------------------------------------------
def parse_list(text):
    """Return (ids, errors, notes). One ID on each line (provider/model, optional #variant).
    A line that starts with # is a comment. Blank lines at the start and the end are ignored;
    a blank line between two IDs is an error."""
    rows = [(n, l.strip()) for n, l in enumerate(text.splitlines(), 1)]
    live = [n for n, l in rows if l and not l.startswith("#")]
    errors, notes, ids = [], [], []
    if not live:
        return [], ["the list is empty. Write one model ID on each line, as opencode models prints it (provider/model)."], notes
    first, last = live[0], live[-1]
    for n, l in rows:
        if n < first or n > last:
            continue
        if not l:
            errors.append("line %d is blank. Remove it, or start the line with # for a comment." % n)
        elif l.startswith("#"):
            continue
        elif " " in l or "\t" in l:
            errors.append("line %d: %r is not one model ID (no spaces). Write one ID on each line." % (n, l[:60]))
        elif "/" not in l:
            errors.append("line %d: %r has no provider prefix. Write it as opencode models prints it (provider/model)." % (n, l[:60]))
        elif not ID_RE.match(l):
            errors.append("line %d: %r is not a valid model ID (provider/model, optional #variant)." % (n, l[:60]))
        elif l.split("/", 1)[0] == PLACEHOLDER:
            errors.append("line %d: %r uses the placeholder provider %s. Write the real provider prefix." % (n, l[:60], PLACEHOLDER))
        elif l in ids:
            notes.append("line %d: %s is in the list two times. The second one is ignored." % (n, l))
        else:
            ids.append(l)
    return ids, errors, notes


def find_id(name, ids):
    """The IDs of the list that are the model NAME (any provider prefix, optional variant)."""
    out = []
    for i in ids:
        b = bare(i)
        if b == name or b.rsplit("/", 1)[-1] == name:
            out.append(i)
    return out


def substitute(role, want_name, ids, chosen):
    """Pick the best known model of the list for a role whose preferred model is missing.
    Returns (id, why) or (None, why)."""
    want = TIER[want_name]
    lo, hi = max(1, want - 1), want + 1
    fb = family(chosen["builder"]) if chosen.get("builder") else None
    fs = family(chosen["builder-strong"]) if chosen.get("builder-strong") else None
    cands = []
    for i in ids:
        b = bare(i).rsplit("/", 1)[-1]
        if b not in TIER or b in DEPRECATED or not lo <= TIER[b] <= hi:
            continue
        f = family(i)
        if role == "verifier" and f == fb:
            continue
        bad = 0
        if role == "verifier" and f == fs:
            bad = 1
        if role in REVIEW and f == fb:
            bad = 1
        direction = -TIER[b] if role in HIGH_ROLES else TIER[b]
        cands.append(((abs(TIER[b] - want), bad, direction, ORDER[b]), i))
    if not cands:
        return None, "no known model of tier %d to %d in the list%s" % (
            lo, hi, " with a family other than the builder" if role == "verifier" else "")
    cands.sort()
    return cands[0][1], "tier %d, family %s" % (TIER[bare(cands[0][1]).rsplit("/", 1)[-1]], family(cands[0][1]))


def plan(ids, overrides=None):
    """Return {"main": {agent: id or None}, "fallback": {...}, "notes": [...], "asks": [...]}."""
    overrides = overrides or {}
    out = {"notes": [], "asks": []}
    for name in ("main", "fallback"):
        pref, chosen = SETS[name], {}
        for a in AGENTS:
            if a in overrides:
                chosen[a] = overrides[a]
                continue
            hits = find_id(pref[a], ids)
            if hits:
                chosen[a] = hits[0]
                if len(hits) > 1 and name == "main":
                    out["notes"].append("%s: %s is in the list %d times. The first one is used (%s)." % (a, pref[a], len(hits), hits[0]))
                continue
            pick, why = substitute(a, pref[a], ids, chosen)
            chosen[a] = pick
            if pick:
                if name == "main":
                    out["notes"].append("%s: %s is not in the list. Used %s (%s)." % (a, pref[a], pick, why))
                else:
                    out["fallback_subs"] = out.get("fallback_subs", 0) + 1
            else:
                out["asks"].append("%s (%s): %s is not in the list and %s. Choose one: factory_models.py allow --set %s=ID" % (a, name, pref[a], why, a))
        out[name] = chosen
    return out


def render(rel, body, models):
    """Put the models {agent: id} into the text of one kit file (the agent files and the repo config)."""
    m = re.match(r"opencode/agents/factory-(.+)\.md$", rel)
    if m and models.get(m.group(1)):
        return re.sub(r"(?m)^model: .*$", lambda _: 'model: "%s"' % models[m.group(1)], body, count=1)
    if rel == "opencode/factory-repo.jsonc":
        if models.get("orchestrator"):
            body = re.sub(r'(?m)^(  "model": )"[^"]*"', lambda x: x.group(1) + '"%s"' % models["orchestrator"], body, count=1)
        if models.get("title"):
            body = re.sub(r'("title": \{\s*"model": )"[^"]*"', lambda x: x.group(1) + '"%s"' % models["title"], body, count=1)
    return body


def kit_rels():
    return ["opencode/agents/factory-%s.md" % a for a in AGENTS if a != "title"] + ["opencode/factory-repo.jsonc"]


def parse_overrides(text, ids):
    out, notes = {}, []
    for l in (text or "").splitlines():
        l = l.strip()
        if not l or l.startswith("#") or "=" not in l:
            continue
        a, i = [x.strip() for x in l.split("=", 1)]
        a = a[len("factory-"):] if a.startswith("factory-") else a
        if a not in AGENTS:
            notes.append("override for %r ignored: not a factory agent" % a)
        elif i not in ids:
            notes.append("override %s=%s ignored: the ID is not in the list" % (a, i))
        else:
            out[a] = i
    return out, notes


def save_state(kit, ids, overrides, active):
    d = models_dir(kit)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "allowed-models.txt"), "w") as f:
        f.write("# Models that OpenCode can reach. One ID on each line (provider/model).\n"
                "# Run: factory_models.py allow (it reads this file again).\n" + "\n".join(ids) + "\n")
    with open(os.path.join(d, "overrides.txt"), "w") as f:
        f.write("".join("%s=%s\n" % (a, i) for a, i in sorted(overrides.items())))
    with open(os.path.join(d, "active-set.txt"), "w") as f:
        f.write(active + "\n")


def write_set(kit, models, apply):
    """Rewrite the model lines of the kit files. Returns the report lines."""
    lines = []
    for rel in kit_rels():
        path = os.path.join(kit, rel)
        text = read_text(path)
        if text is None:
            lines.append("FAIL %s is missing" % rel)
            continue
        new = render(rel, text, models)
        if new != text:
            lines.append("%s %s" % ("set" if apply else "would set", rel))
            if apply:
                with open(path, "w") as f:
                    f.write(new)
    return lines


def table(res):
    out = []
    for a in AGENTS:
        out.append("  %-22s main %-34s fallback %s" % (
            "title" if a == "title" else "factory-" + a, res["main"].get(a) or "(ASK)", res["fallback"].get(a) or "(ASK)"))
    return out


def cmd_allow(argv):
    kit, src, sets, apply, as_json = kit_dir(), None, [], False, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--file" and i + 1 < len(argv):
            i += 1
            src = argv[i]
        elif a == "--kit" and i + 1 < len(argv):
            i += 1
            kit = os.path.abspath(argv[i])
        elif a == "--set" and i + 1 < len(argv):
            i += 1
            sets.append(argv[i])
        elif a in ("--apply", "--yes"):
            apply = True
        elif a == "--json":
            as_json = True
        else:
            sys.stderr.write("factory_models.py allow: unknown option %s\n" % a)
            return 2
        i += 1
    if src == "-":
        text = sys.stdin.read()
    elif src:
        text = read_text(src)
        if text is None:
            sys.stderr.write("factory_models.py allow: cannot read %s\n" % src)
            return 2
    else:
        text = read_text(os.path.join(models_dir(kit), "allowed-models.txt"))
        if text is None:
            sys.stderr.write("factory_models.py allow: give the list with --file LIST (one provider/model on each line), or --file - to read it from the input.\n")
            return 2
    ids, errors, notes = parse_list(text)
    lines = []
    if errors:
        lines = ["FAIL %s" % e for e in errors]
        lines.append("allow: the list is rejected, nothing is written.")
        print(json.dumps({"fail": len(errors), "lines": lines}, sort_keys=True) if as_json else "\n".join(lines))
        return 1
    ov_text = "\n".join(sets) if sets else read_text(os.path.join(models_dir(kit), "overrides.txt"))
    overrides, ov_notes = parse_overrides(ov_text, ids)
    if sets:
        saved_text = read_text(os.path.join(models_dir(kit), "overrides.txt"))
        old, _ = parse_overrides(saved_text, ids)
        old.update(overrides)
        overrides = old
    notes += ov_notes
    lines.append("allow: %d model IDs in the list" % len(ids))
    listed = listed_models()
    if listed is None:
        lines.append('WARN "opencode models" did not run, so the IDs are not checked against it.')
    else:
        for i in ids:
            if i.split("#", 1)[0] not in listed:
                lines.append('WARN %s is not in the output of "opencode models".' % i)
    res = plan(ids, overrides)
    lines += ["NOTE " + n for n in notes + res["notes"]]
    if res.get("fallback_subs"):
        lines.append("NOTE fallback: %d agents use a substitute, because the preferred model is not in the list." % res["fallback_subs"])
    unknown = [i for i in ids if bare(i).rsplit("/", 1)[-1] not in TIER]
    if unknown:
        lines.append("NOTE %d IDs are not known to this script. They are never chosen by themselves; use --set AGENT=ID: %s" % (len(unknown), " ".join(unknown[:6])))
    lines += table(res)
    lines += ["ASK " + a for a in res["asks"]]
    fails = 0
    for name in ("main", "fallback"):
        for r in rules(dict((a, m) for a, m in res[name].items() if m)):
            lines.append("%s %s set: %s" % (r.split(" ", 1)[0], name, r.split(" ", 1)[1]))
            fails += r.startswith("FAIL")
    if not any(l.startswith(("FAIL", "WARN", "ASK")) for l in lines[1:]):
        lines.append("family rules OK for the main set and the fallback set")
    blocked = bool(res["asks"]) or fails
    if apply and blocked:
        lines.append("allow: nothing is written, because of the ASK or FAIL lines above.")
    elif apply:
        lines += write_set(kit, res["main"], True)
        save_state(kit, ids, overrides, "main")
        lines.append("allow: saved the list and the main set in %s. Then: quit OpenCode, run opencode service restart, and factory-status --models" % (kit.replace(os.path.expanduser("~"), "~", 1) + "/models"))
    else:
        lines.append("dry run: nothing is written. Show this table to the user. After the user says yes, run the same command with --apply.")
    if as_json:
        print(json.dumps({"fail": int(bool(blocked)), "ids": ids, "plan": dict((k, res[k]) for k in ("main", "fallback")),
                          "asks": res["asks"], "lines": lines}, sort_keys=True))
    else:
        print("\n".join(lines))
    return 1 if blocked else 0


def cmd_use(argv):
    name = argv[0]
    apply = "--apply" in argv
    kit = kit_dir()
    ids = saved_ids(kit)
    if not ids:
        sys.stderr.write("factory_models.py use: no saved list in the kit. Run factory_models.py allow --file LIST --apply first.\n")
        return 2
    ov, _ = parse_overrides(read_text(os.path.join(models_dir(kit), "overrides.txt")), ids)
    res = plan(ids, ov)
    if res["asks"] or any(r.startswith("FAIL") for r in rules(dict((a, m) for a, m in res[name].items() if m))):
        print("\n".join(["ASK " + a for a in res["asks"]] + ["use: nothing is written (see the lines above, or run allow)."]))
        return 1
    lines = write_set(kit, res[name], apply)
    if apply:
        with open(os.path.join(models_dir(kit), "active-set.txt"), "w") as f:
            f.write(name + "\n")
    lines.append("then: quit OpenCode, run opencode service restart, and factory-status --models")
    print("\n".join(lines))
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if argv[0] == "family":
        for m in argv[1:]:
            print("%s %s" % (m, family(m)))
        return 0
    if argv[0] == "allow":
        return cmd_allow(argv[1:])
    if argv[0] == "sets":
        r = dict((n, {"models": s, "rules": rules(s)}) for n, s in SETS.items())
        if "--json" in argv:
            print(json.dumps(r, sort_keys=True))
        else:
            for n in SETS:
                print("%s: %s" % (n, "; ".join(r[n]["rules"]) or "family rules OK"))
        return 1 if any(x.startswith("FAIL") for n in r for x in r[n]["rules"]) else 0
    if argv[0] == "use" and len(argv) > 1 and argv[1] in SETS:
        return cmd_use(argv[1:])
    if argv[0] == "check":
        r = check(online="--offline" not in argv)
        if "--json" in argv:
            print(json.dumps(r, sort_keys=True))
        else:
            print("\n".join(r["lines"]))
        return 1 if r["fail"] else 0
    sys.stderr.write("usage: factory_models.py allow [--file LIST] [--set AGENT=ID] [--apply] | use main|fallback [--apply] | check [--offline] [--json] | family MODEL... | sets\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
