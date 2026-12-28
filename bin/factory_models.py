#!/usr/bin/env python3
"""~/factory-kit/bin/factory_models.py: interactive model discovery and assignment for factory agents.

Python 3.14 or newer, standard library only.

Commands:
  factory_models.py setup [--kit DIR] [--reconfigure] [--models-file PATH] [--providers LIST]
                          [--accept-defaults] [--non-interactive] [--set AGENT=ID ...]
                          [--apply | --yes] [--json]
        Discover available models from "opencode models" (or --models-file), guide the user through
        provider-group selection, model filtering, strength-tier classification (strong, regular, light),
        and per-agent assignment, then write the chosen models into the kit config.
        Preserves existing saved model choices unless --reconfigure is passed.

  factory_models.py check [--kit DIR] [--offline] [--json]
        Validate configured models in the kit against placeholders, saved config, and "opencode models".
        Exits 1 on any FAIL line.

  factory_models.py discover [--models-file PATH] [--json]
        Run "opencode models" (or read --models-file) and print discovered models grouped by provider.

  factory_models.py family MODEL...
        Print the provider-agnostic model family of each model ID.

  factory_models.py tier MODEL...
        Print the heuristic strength tier (strong, regular, light, or unknown) of each model ID.

  factory_models.py show [--kit DIR] [--json]
        Print the currently configured model for each factory agent.

Saved configuration lives in ~/.config/factory/models.json and ~/.config/factory/allowed-models.txt.
Nothing is written to the global OpenCode config.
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
if _sys.version_info < (3, 14):
    import os as _os, shutil as _shutil, subprocess as _sp
    for _n in ("python3", "python3.14", "python3.15", "python3.16"):
        _p = _shutil.which(_n)
        if _p and _sp.run(
            [_p, "-c", "import sys; sys.exit(sys.version_info < (3, 14))"],
            stdin=_sp.DEVNULL, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL,
        ).returncode == 0:
            _os.execv(_p, [_p] + _sys.argv)
    _sys.stderr.write(
        "factory_models.py: Python 3.14 or newer is necessary; this is Python %d.%d. "
        "Install it yourself: brew install python@3.14 (or: uv python install 3.14).\n"
        % _sys.version_info[:2]
    )
    _sys.exit(2)

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import factory_constants  # noqa: E402
import factory_lock  # noqa: E402

PLACEHOLDER = "PROVIDER"
UNCONFIGURED = "PROVIDER/UNCONFIGURED"
AGENTS = [
    "orchestrator",
    "planner",
    "builder",
    "builder-strong",
    "verifier",
    "reviewer",
    "review-rules",
    "review-bugs",
    "review-history",
    "review-score",
    "title",
    "compaction",
]
CONFIG_ONLY = ("title", "compaction")
CROSS_FAMILY_ROLES = ("verifier", "reviewer", "review-rules", "review-bugs", "review-history", "review-score")
VALID_TIERS = ("strong", "regular", "light")

# Role strength-tier recommendations (provider-agnostic).
ROLE_TIERS = {
    "orchestrator": "regular",
    "planner": "strong",
    "builder": "regular",
    "builder-strong": "strong",
    "verifier": "regular",
    "reviewer": "regular",
    "review-rules": "regular",
    "review-bugs": "strong",
    "review-history": "light",
    "review-score": "regular",
    "title": "light",
    "compaction": "regular",
}

ROLE_DESC = {
    "orchestrator": "coordinates requests, tasks, and workflow",
    "planner": "writes specs, tasks, and architecture plans",
    "builder": "implements standard code tasks",
    "builder-strong": "handles escalations and merge conflicts",
    "verifier": "verifies changes and checks acceptance criteria",
    "reviewer": "reviews diffs against specs",
    "review-rules": "checks changed lines against project rules",
    "review-bugs": "finds logic bugs and challenges rules",
    "review-history": "checks git log and blame history",
    "review-score": "scores candidate review findings",
    "title": "writes short session titles",
    "compaction": "summarizes long sessions",
}

# Provider-agnostic heuristic keywords for classifying models into strength tiers.
LIGHT_TOKENS = {
    "micro", "nano", "mini", "lite", "light", "small", "tiny", "fast",
    "haiku", "instant", "swift", "spark", "lightning", "air",
    "1b", "2b", "3b", "4b", "7b", "8b", "9b", "14b", "20b",
}
STRONG_TOKENS = {
    "opus", "max", "ultra", "pro", "heavy", "frontier", "reason", "reasoner",
    "reasoning", "think", "thinking", "o1", "o3", "o4", "r1", "deep", "super",
    "large", "flagship", "high", "xhigh", "405b", "235b", "120b",
}
REGULAR_TOKENS = {
    "sonnet", "standard", "regular", "balanced", "medium", "med", "base",
    "core", "chat", "coder", "code", "instruct", "default", "plus", "general",
    "27b", "32b", "70b", "72b",
}


def kit_dir():
    return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "factory")


def models_dir(kit=None):
    return config_dir()


def rendered_dir():
    return os.path.join(config_dir(), "rendered")


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def provider_of(model_id):
    s = (model_id or "").strip().split("#", 1)[0]
    if "/" not in s:
        return ""
    return s.split("/", 1)[0].strip()


def bare(model_id):
    s = (model_id or "").strip().split("#", 1)[0]
    if "/" in s:
        return s.split("/", 1)[1].strip()
    return s


def is_placeholder(model_id):
    s = (model_id or "").strip()
    return not s or s.startswith(PLACEHOLDER + "/") or s == UNCONFIGURED


def family(model_id):
    """Provider-agnostic model family identifier.

    The family comes from the final model segment (the text after the last "/"), so a nested
    gateway path names the same family as the direct ID: openai/gpt-5 and
    openrouter/openai/gpt-5 are both "gpt"; gateway/vendor/model-name gives "model".
    """
    s = (model_id or "").strip().split("#", 1)[0]
    if not s or "/" not in s:
        return "placeholder"
    parts = [x.strip() for x in s.split("/")]
    if parts[0] == PLACEHOLDER:
        return "placeholder"
    name = parts[-1].lower()
    m = re.match(r"([a-z]+)", name)
    if m:
        return m.group(1)
    for seg in reversed(parts[:-1]):
        if seg:
            return seg.lower()
    return "unknown"


def classify_tier(model_id):
    """Classify a model into strong, regular, light, or unknown using provider-agnostic keywords."""
    if is_placeholder(model_id):
        return "unknown"
    name = bare(model_id).lower()
    tokens = [t for t in re.split(r"[-_./:@\s]+", name) if t]
    tset = set(tokens)
    # Light indicators take precedence over strong/regular when explicitly small/fast.
    if tset & LIGHT_TOKENS:
        return "light"
    if "flash" in tset and "pro" not in tset:
        return "light"
    if tset & STRONG_TOKENS:
        return "strong"
    if tset & REGULAR_TOKENS:
        return "regular"
    return "unknown"


ANSI_RE = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"  # OSC: ESC ] ... BEL or ESC backslash
    r"|\x1b\[[0-?]*[ -/]*[@-~]"  # CSI: ESC [ parameters intermediate final byte
    r"|\x1b[@-Z\\-_]"  # other two-byte ESC sequences
)


def strip_ansi(text):
    """Remove ANSI escape sequences (colors, cursor moves, OSC titles) from text."""
    return ANSI_RE.sub("", text or "")


def parse_model_lines(text):
    """Parse provider/model IDs from opencode models output or a text file."""
    ids = []
    seen = set()
    for raw in strip_ansi(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if " " in line or "\t" in line:
            continue
        if "/" not in line:
            continue
        prov, rest = line.split("/", 1)
        if not prov or not rest or prov == PLACEHOLDER:
            continue
        if line not in seen:
            seen.add(line)
            ids.append(line)
    return ids


_PI_PROV_RE = factory_constants.SAFE_IDENT_RE
_PI_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]*$")
_PI_SIZE_RE = re.compile(r"^(?:\d+(?:\.\d+)?[kKmMgG]?|-|n/a|unknown)$", re.I)
_PI_BOOL_VALS = frozenset(("yes", "no", "true", "false", "-"))


def parse_pi_models_table(text):
    """Parse provider/model IDs from 'pi --list-models' 6-column table output.

    Expected row format: provider  model  context  max-out  thinking  images.
    Preserves provider prefix on slash-models (e.g. openrouter + anthropic/claude-3.5
    -> openrouter/anthropic/claude-3.5) and ignores headers, separators, footers, and noise.
    """
    ids = []
    seen = set()
    for raw in strip_ansi(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cols = line.split()
        if len(cols) != 6:
            continue
        prov, model, ctx_col, max_col, think_col, img_col = cols
        if prov.lower() == "provider" and model.lower() == "model":
            continue
        if prov.startswith("-") or prov == PLACEHOLDER:
            continue
        if not _PI_PROV_RE.match(prov) or not _PI_MODEL_RE.match(model):
            continue
        if not _PI_SIZE_RE.match(ctx_col) or not _PI_SIZE_RE.match(max_col):
            continue
        if think_col.lower() not in _PI_BOOL_VALS or img_col.lower() not in _PI_BOOL_VALS:
            continue
        mid = model if model.startswith(f"{prov}/") else f"{prov}/{model}"
        if mid not in seen:
            seen.add(mid)
            ids.append(mid)
    return ids


def _default_runtime_from_config():
    """Read default runtime from ~/.config/factory/runtime.json if present."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    p = os.path.join(base, "factory", "runtime.json")
    raw = read_text(p)
    if not raw:
        return None
    try:
        data = json.loads(raw)
        d = data.get("default")
        if d in ("opencode", "pi"):
            return d
    except ValueError:
        pass
    return None


def _discover_pi_models():
    pi_bin = shutil.which("pi")
    if not pi_bin:
        return [], (
            "pi was not found on PATH. Install Pi yourself (curl -fsSL https://pi.dev/install.sh | sh), "
            "configure at least one provider, verify 'pi --list-models' lists models, and run again."
        )
    try:
        r = subprocess.run(
            [pi_bin, "--list-models"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except OSError as e:
        return [], "Failed to run pi --list-models: %s" % e
    except subprocess.TimeoutExpired:
        return [], "Timed out running pi --list-models."
    if r.returncode != 0:
        err = (r.stderr or r.stdout or "").strip()
        return [], "pi --list-models failed (exit %d): %s" % (r.returncode, err[:240])
    ids = parse_pi_models_table(r.stdout)
    if not ids:
        return [], "pi --list-models returned no provider/model entries."
    return ids, None


_CLI_RUNTIME = None


def discover_models(models_file=None, cmd_override=None, runtime=None):
    """Discover available models from a file, FACTORY_MODELS_CMD, or 'opencode models'.
    Returns (ids, error_message_or_None)."""
    if models_file is not None:
        if models_file == "-":
            text = sys.stdin.read()
        else:
            text = read_text(models_file)
            if text is None:
                return [], "Cannot read models file: %s" % models_file
        ids = parse_model_lines(text)
        if not ids:
            return [], "No valid provider/model IDs found in %s." % models_file
        return ids, None

    rt = (runtime or _CLI_RUNTIME or "").strip().lower()
    if not rt and not cmd_override:
        rt = _default_runtime_from_config() or ""
    if not rt and not cmd_override and not shutil.which("opencode") and shutil.which("pi"):
        rt = "pi"
    if rt == "pi" and not cmd_override:
        return _discover_pi_models()
    if rt == "both" and not cmd_override:
        oc_ids, oc_err = discover_models(runtime="opencode")
        pi_ids, pi_err = _discover_pi_models()
        merged = []
        seen = set()
        for mid in (oc_ids + pi_ids):
            if mid not in seen:
                seen.add(mid)
                merged.append(mid)
        if not merged:
            return [], "; ".join(e for e in (oc_err, pi_err) if e) or "No models discovered."
        return merged, None

    # SF46-H5: never execute FACTORY_MODELS_CMD from the environment; use cmd_override or 'opencode models'.
    cmd_str = (cmd_override or "").strip()
    if cmd_str:
        cmd = shlex.split(cmd_str)
    else:
        oc = shutil.which("opencode")
        if not oc:
            return [], (
                "opencode was not found on PATH. Install OpenCode yourself, configure at least one "
                "provider, verify 'opencode models' lists provider/model IDs, and run again."
            )
        cmd = [oc, "models", "--standalone"]

    try:
        r = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except OSError as e:
        return [], "Failed to run %s: %s" % (" ".join(cmd), e)
    except subprocess.TimeoutExpired:
        return [], "Timed out running %s." % " ".join(cmd)

    if r.returncode != 0 and not cmd_str and "--standalone" in cmd:
        err_txt = (r.stderr or r.stdout or "").lower()
        if any(k in err_txt for k in (
            "standalone", "unexpected argument", "flag provided but not defined",
            "unknown", "unrecognized", "invalid",
        )):
            try:
                r = subprocess.run(
                    [cmd[0], "models"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip().splitlines()
        msg = detail[0] if detail else "no output"
        return [], (
            "'%s' failed (exit %d): %s. Check your OpenCode provider configuration and try again."
            % (" ".join(cmd), r.returncode, msg)
        )

    ids = parse_model_lines(r.stdout)
    if not ids:
        return [], (
            "'%s' returned 0 available models. Configure at least one provider in OpenCode, "
            "verify 'opencode models' prints provider/model IDs, and run again."
            % " ".join(cmd)
        )
    return ids, None


def listed_models():
    """Return set of model IDs from 'opencode models' (or FACTORY_MODELS_CMD), or None if unavailable."""
    ids, err = discover_models()
    if err is not None:
        return None
    return set(i.split("#", 1)[0] for i in ids)


def group_by_provider(ids):
    """Return ordered list of (provider, [model_ids])."""
    groups = {}
    order = []
    for mid in ids:
        p = provider_of(mid)
        if p not in groups:
            groups[p] = []
            order.append(p)
        groups[p].append(mid)
    return [(p, groups[p]) for p in order]


def parse_selection(raw, total, names=None, allow_exclude=False):
    """Parse user selection like 'all', '1,3-5', 'exclude 2', or provider names.
    Returns (selected_zero_based_indices, error_or_None)."""
    s = (raw or "").strip()
    if not s:
        return [], "Empty selection. Enter 'all' or one or more numbers (for example 1,2)."
    low = s.lower()
    if low in ("all", "*", "a"):
        return list(range(total)), None

    exclude_mode = False
    if allow_exclude and (low.startswith("exclude ") or low.startswith("except ")):
        exclude_mode = True
        s = s.split(None, 1)[1].strip()
        if not s:
            return [], "Specify which numbers to exclude (for example: exclude 2)."

    name_map = {}
    if names:
        for idx, nm in enumerate(names):
            name_map[nm.lower()] = idx

    parts = [p for p in re.split(r"[,\s]+", s) if p]
    if not parts:
        return [], "No selection given."

    picked = set()
    excluded = set()
    for p in parts:
        is_neg = False
        tok = p
        if allow_exclude and tok.startswith("-") and len(tok) > 1 and tok[1].isdigit():
            is_neg = True
            tok = tok[1:]
        if tok.lower() in name_map:
            idx = name_map[tok.lower()]
            (excluded if (exclude_mode or is_neg) else picked).add(idx)
            continue
        m = re.match(r"^(\d+)-(\d+)$", tok)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a < 1 or b < 1 or a > total or b > total or a > b:
                return [], "Range %r is out of bounds (valid: 1-%d)." % (tok, total)
            for k in range(a - 1, b):
                (excluded if (exclude_mode or is_neg) else picked).add(k)
            continue
        if tok.isdigit():
            v = int(tok)
            if v < 1 or v > total:
                return [], "Number %d is out of bounds (valid: 1-%d)." % (v, total)
            (excluded if (exclude_mode or is_neg) else picked).add(v - 1)
            continue
        return [], "Invalid choice %r. Enter 'all' or numbers between 1 and %d." % (p, total)

    if exclude_mode or (excluded and not picked):
        res = [i for i in range(total) if i not in excluded]
    else:
        res = sorted(picked - excluded)
    if not res:
        return [], "Selection is empty. Choose at least one item."
    return res, None


def _tier_fallback_order(want_tier):
    if want_tier == "strong":
        return ("strong", "regular", "light", "unknown")
    if want_tier == "light":
        return ("light", "regular", "strong", "unknown")
    return ("regular", "strong", "light", "unknown")


def recommend_agents(selected_models, tier_map=None):
    """Recommend one model for each factory agent from selected_models.
    Returns (agents_dict, warnings_list)."""
    if not selected_models:
        return {}, ["No models selected."]
    tmap = {}
    for m in selected_models:
        t = (tier_map or {}).get(m) or classify_tier(m)
        tmap[m] = t if t in VALID_TIERS else "unknown"

    def pick_for(want_tier, avoid_family=None, avoid_provider=None):
        order = _tier_fallback_order(want_tier)
        if avoid_family:
            for tier in order:
                cands = [m for m in selected_models if tmap[m] == tier and family(m) != avoid_family]
                if cands:
                    return cands[0]
        if avoid_provider:
            for tier in order:
                cands = [m for m in selected_models if tmap[m] == tier and provider_of(m) != avoid_provider]
                if cands:
                    return cands[0]
        for tier in order:
            cands = [m for m in selected_models if tmap[m] == tier]
            if cands:
                return cands[0]
        return selected_models[0]

    chosen = {}
    chosen["builder"] = pick_for(ROLE_TIERS["builder"])
    chosen["builder-strong"] = pick_for(ROLE_TIERS["builder-strong"])
    chosen["orchestrator"] = pick_for(ROLE_TIERS["orchestrator"])
    chosen["planner"] = pick_for(ROLE_TIERS["planner"])
    chosen["title"] = pick_for(ROLE_TIERS["title"])
    chosen["compaction"] = pick_for(ROLE_TIERS["compaction"])

    bfam = family(chosen["builder"])
    bprov = provider_of(chosen["builder"])
    for role in CROSS_FAMILY_ROLES:
        chosen[role] = pick_for(ROLE_TIERS[role], avoid_family=bfam, avoid_provider=bprov)

    warnings = []
    fams = sorted(set(family(m) for m in selected_models))
    if family(chosen["verifier"]) == bfam:
        if len(fams) <= 1:
            warnings.append(
                "Only one model family (%s) is in your selected models; "
                "factory-verifier and factory-builder will share family %s." % (bfam, bfam)
            )
        else:
            warnings.append(
                "factory-verifier and factory-builder share family %s." % bfam
            )
    return {a: chosen[a] for a in AGENTS}, warnings


def render(rel, body, models):
    """Write the configured models {agent: id} into one kit file (agent files and repo config)."""
    m = factory_constants.AGENT_REL_RE.match( rel)
    if m and models.get(m.group(1)):
        return re.sub(
            r"(?m)^model: .*$",
            lambda _: 'model: "%s"' % models[m.group(1)],
            body,
            count=1,
        )
    if rel == "opencode/factory-repo.jsonc":
        if models.get("orchestrator"):
            body = factory_constants.JSON_MODEL_LINE_RE.sub(
                lambda x: x.group(1) + '"%s"' % models["orchestrator"],
                body,
                count=1,
            )
        for a in CONFIG_ONLY:
            if models.get(a):
                body = re.sub(
                    r'("%s": \{\s*"model": )"[^"]*"' % a,
                    lambda x, a=a: x.group(1) + '"%s"' % models[a],
                    body,
                    count=1,
                )
    return body


def read_kit_models(kit):
    """Read currently configured {agent: model_id} from rendered files (or legacy kit files)."""
    found = {}
    rdir = rendered_dir()
    base = rdir if os.path.isfile(os.path.join(rdir, "opencode", "factory-repo.jsonc")) else kit
    repo = read_text(os.path.join(base, "opencode", "factory-repo.jsonc")) or ""
    for a in AGENTS:
        if a in CONFIG_ONLY:
            m = re.search(r'"%s": \{\s*"model": "([^"]+)"' % a, repo)
        else:
            text = read_text(os.path.join(base, "opencode", "agents", "factory-%s.md" % a)) or ""
            m = factory_constants.MODEL_LINE_RE.search( text)
        if m:
            found[a] = m.group(1).strip()
    return found

def load_saved_config(kit):
    """Load saved model config from ~/.config/factory/models.json, or None if missing/invalid."""
    path = os.path.join(models_dir(kit), "models.json")
    raw = read_text(path)
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    agents = data.get("agents")
    if not isinstance(agents, dict):
        return None
    if not all(a in agents and isinstance(agents[a], str) and not is_placeholder(agents[a]) for a in AGENTS):
        return None
    return data


def detect_existing_config(kit):
    """Return existing valid config from models.json or from configured kit files (upgrade path)."""
    cfg = load_saved_config(kit)
    if cfg is not None:
        return cfg
    found = read_kit_models(kit)
    if len(found) == len(AGENTS) and all(not is_placeholder(found[a]) for a in AGENTS):
        selected = sorted(set(found.values()))
        providers = sorted(set(provider_of(m) for m in selected if provider_of(m)))
        tiers = {m: (classify_tier(m) if classify_tier(m) in VALID_TIERS else "regular") for m in selected}
        return {
            "version": 1,
            "providers": providers,
            "selected_models": selected,
            "tiers": tiers,
            "agents": {a: found[a] for a in AGENTS},
        }
    return None


def save_config(kit, config):
    """Write ~/.config/factory/models.json and ~/.config/factory/allowed-models.txt."""
    d = models_dir(kit)
    os.makedirs(d, exist_ok=True)
    with factory_lock.safe_open_write(os.path.join(d, "models.json"), "w", encoding="utf-8", root=d) as f:
        json.dump(config, f, indent=2, sort_keys=True)
        f.write("\n")
    selected = config.get("selected_models") or sorted(set((config.get("agents") or {}).values()))
    with factory_lock.safe_open_write(os.path.join(d, "allowed-models.txt"), "w", encoding="utf-8", root=d) as f:
        f.write(
            "# Models selected for the factory. One provider/model ID on each line.\n"
            "# Run: factory-models --reconfigure to change these choices.\n"
            + "\n".join(selected)
            + "\n"
        )


def write_kit_models(kit, models, apply=True):
    """Render agent files and repo config into machine-local state (never writes into the repo)."""
    import factory_render
    res = factory_render.render_all(
        kit=kit,
        cfg=config_dir(),
        models=models,
        dry_run=not apply,
        interactive=False,
        yes=False,
    )
    lines = []
    for tag, rel, msg in res["actions"]:
        if tag in ("DONE", "PLAN"):
            lines.append("%s %s" % ("set" if apply else "would set", rel))
        elif tag == "HAND":
            lines.append("HAND %s (%s)" % (rel, msg))
    return lines

def rules(models, allowed_ids=None):
    """Validate configured {agent: model_id}. Returns list of FAIL/WARN lines."""
    out = []
    fams = {}
    for a in AGENTS:
        m = models.get(a, "")
        if is_placeholder(m):
            out.append("FAIL %s: model is not configured (%s). Run factory-models." % (a, m or "missing"))
            continue
        fams[a] = family(m)
    if fams.get("verifier") and fams.get("builder") and fams["verifier"] == fams["builder"]:
        pool = allowed_ids or list(models.values())
        all_fams = set(family(x) for x in pool if not is_placeholder(x))
        if len(all_fams) <= 1:
            out.append(
                "WARN only one model family (%s) is available; verifier and builder share family %s"
                % (fams["verifier"], fams["verifier"])
            )
        else:
            out.append(
                "WARN verifier and builder share family %s (another family is available)"
                % fams["verifier"]
            )
    return out


def parse_overrides(sets, valid_ids=None):
    """Parse --set AGENT=ID arguments. Returns (overrides_dict, errors_list)."""
    out, errs = {}, []
    for item in sets or []:
        if "=" not in item:
            errs.append("Invalid --set value %r (expected AGENT=provider/model)." % item)
            continue
        a, mid = [x.strip() for x in item.split("=", 1)]
        if a.startswith("factory-"):
            a = a[len("factory-"):]
        if a not in AGENTS:
            errs.append("Unknown agent %r in --set." % a)
            continue
        if "/" not in mid or is_placeholder(mid):
            errs.append("Invalid model ID %r for %s (expected provider/model)." % (mid, a))
            continue
        if valid_ids is not None and mid not in valid_ids:
            errs.append("Model %r for %s is not in the selected model list." % (mid, a))
            continue
        out[a] = mid
    return out, errs


def _prompt(inp, out, msg):
    out.write(msg)
    out.flush()
    line = inp.readline()
    if line == "":
        return None
    return line.rstrip("\r\n")


def run_wizard(
    discovered_ids,
    inp=None,
    out=None,
    accept_defaults=False,
    provider_filter=None,
    tier_overrides=None,
    agent_overrides=None,
):
    """Run the 4-step model selection flow (interactive or non-interactive).
    Returns (config_dict, warnings_list, error_message_or_None)."""
    inp = inp if inp is not None else sys.stdin
    out = out if out is not None else sys.stdout

    if not discovered_ids:
        return None, [], "No models available to select."

    groups = group_by_provider(discovered_ids)
    provider_names = [p for p, _ in groups]

    # Step 1: Provider group selection
    if provider_filter:
        idxs, err = parse_selection(provider_filter, len(groups), names=provider_names)
        if err:
            return None, [], "Provider selection error: %s" % err
        sel_groups = [groups[i] for i in idxs]
    elif accept_defaults:
        sel_groups = groups
    else:
        out.write("\nStep 1 of 4: Select provider group(s)\n")
        for idx, (prov, mids) in enumerate(groups, 1):
            out.write("  %2d. %-24s (%d model%s)\n" % (idx, prov, len(mids), "" if len(mids) == 1 else "s"))
        while True:
            ans = _prompt(inp, out, "Select provider group(s) [all, or numbers like 1,2]: ")
            if ans is None:
                return None, [], "Input ended before provider selection completed."
            if ans.strip() == "":
                ans = "all"
            idxs, err = parse_selection(ans, len(groups), names=provider_names)
            if err:
                out.write("  Error: %s\n" % err)
                continue
            sel_groups = [groups[i] for i in idxs]
            break

    selected_providers = [p for p, _ in sel_groups]
    pool = []
    for _, mids in sel_groups:
        pool.extend(mids)

    # Step 2: Specific model selection
    if accept_defaults:
        selected_models = list(pool)
    else:
        out.write("\nStep 2 of 4: Select models for the factory\n")
        for idx, mid in enumerate(pool, 1):
            t = classify_tier(mid)
            out.write("  %2d. %-42s [%s]\n" % (idx, mid, t))
        while True:
            ans = _prompt(inp, out, "Select models [all, numbers like 1,3-5, or exclude 2]: ")
            if ans is None:
                return None, [], "Input ended before model selection completed."
            if ans.strip() == "":
                ans = "all"
            idxs, err = parse_selection(ans, len(pool), names=pool, allow_exclude=True)
            if err:
                out.write("  Error: %s\n" % err)
                continue
            selected_models = [pool[i] for i in idxs]
            break

    # Step 3: Strength-tier classification and unknown-model fallback
    tier_map = {}
    unknowns = []
    for mid in selected_models:
        if tier_overrides and mid in tier_overrides and tier_overrides[mid] in VALID_TIERS:
            tier_map[mid] = tier_overrides[mid]
        else:
            t = classify_tier(mid)
            if t == "unknown":
                unknowns.append(mid)
            else:
                tier_map[mid] = t

    if unknowns:
        if accept_defaults:
            for mid in unknowns:
                tier_map[mid] = "regular"
        else:
            out.write("\nStep 3 of 4: Assign strength tier for custom or unknown model(s)\n")
            out.write("  Tiers: strong (planning, escalations, bug review), regular (building, verification), light (titles, history)\n")
            for mid in unknowns:
                while True:
                    ans = _prompt(inp, out, "  Tier for %s [strong/regular/light/skip] (default: regular): " % mid)
                    if ans is None:
                        return None, [], "Input ended during unknown-model tier assignment."
                    val = ans.strip().lower()
                    if val in ("", "r", "regular"):
                        tier_map[mid] = "regular"
                        break
                    if val in ("s", "strong"):
                        tier_map[mid] = "strong"
                        break
                    if val in ("l", "light", "weak"):
                        tier_map[mid] = "light"
                        break
                    if val == "skip":
                        tier_map[mid] = "unknown"
                        break
                    out.write("  Error: enter strong, regular, light, or skip.\n")

    # Step 4: Per-agent recommendations and optional overrides
    rec, warnings = recommend_agents(selected_models, tier_map)
    if agent_overrides:
        ov, errs = parse_overrides(agent_overrides, valid_ids=set(selected_models))
        if errs:
            return None, warnings, "; ".join(errs)
        rec.update(ov)

    if not accept_defaults:
        out.write("\nStep 4 of 4: Agent model assignments\n")
        for idx, a in enumerate(AGENTS, 1):
            label = a if a in CONFIG_ONLY else "factory-" + a
            out.write(
                "  %2d. %-22s [%-7s] -> %-36s (%s)\n"
                % (idx, label, ROLE_TIERS[a], rec[a], ROLE_DESC[a])
            )
        for w in warnings:
            out.write("  WARN: %s\n" % w)

        while True:
            ans = _prompt(inp, out, "Accept all recommended models? [Y/n, or agent numbers to override]: ")
            if ans is None:
                return None, warnings, "Input ended before agent assignment completed."
            val = ans.strip().lower()
            if val in ("", "y", "yes"):
                to_edit = []
                break
            if val in ("n", "no"):
                to_edit = list(range(len(AGENTS)))
                break
            idxs, err = parse_selection(val, len(AGENTS), names=AGENTS)
            if err:
                out.write("  Error: %s\n" % err)
                continue
            to_edit = idxs
            break

        if to_edit:
            out.write("\nAvailable selected models:\n")
            for midx, mid in enumerate(selected_models, 1):
                out.write("  %2d. %-42s [%s]\n" % (midx, mid, tier_map.get(mid, "unknown")))
            for aidx in to_edit:
                a = AGENTS[aidx]
                label = a if a in CONFIG_ONLY else "factory-" + a
                while True:
                    ans = _prompt(
                        inp,
                        out,
                        "  %s [tier: %s] (Enter for %s, or 1-%d / model ID): "
                        % (label, ROLE_TIERS[a], rec[a], len(selected_models)),
                    )
                    if ans is None:
                        return None, warnings, "Input ended during per-agent override."
                    val = ans.strip()
                    if not val:
                        break
                    if val.isdigit():
                        n = int(val)
                        if 1 <= n <= len(selected_models):
                            rec[a] = selected_models[n - 1]
                            break
                        out.write("  Error: enter a number between 1 and %d.\n" % len(selected_models))
                        continue
                    if val in selected_models:
                        rec[a] = val
                        break
                    out.write("  Error: %r is not in the selected models.\n" % val)

    # Recompute cross-family warnings on final choices.
    final_warnings = []
    for r in rules(rec, allowed_ids=selected_models):
        if r.startswith("WARN "):
            final_warnings.append(r[5:])

    config = {
        "version": 1,
        "providers": selected_providers,
        "selected_models": selected_models,
        "tiers": {m: tier_map.get(m, "regular") for m in selected_models},
        "agents": {a: rec[a] for a in AGENTS},
    }
    return config, final_warnings, None


def cmd_setup(argv):
    kit = kit_dir()
    reconfigure = False
    models_file = None
    provider_filter = None
    accept_defaults = False
    apply = True
    dry_run = False
    as_json = False
    sets = []
    tier_overrides = {}

    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--kit" and i + 1 < len(argv):
            i += 1
            kit = os.path.abspath(argv[i])
        elif a == "--reconfigure":
            reconfigure = True
        elif a == "--models-file" and i + 1 < len(argv):
            i += 1
            models_file = argv[i]
        elif a == "--providers" and i + 1 < len(argv):
            i += 1
            provider_filter = argv[i]
        elif a in ("--accept-defaults", "--non-interactive"):
            accept_defaults = True
        elif a == "--yes":
            # Version 4.6: --yes accepts the wizard defaults (all providers, all models,
            # recommended tiers, recommended agent models) and never reads standard input.
            apply = True
            dry_run = False
            accept_defaults = True
        elif a == "--apply":
            apply = True
            dry_run = False
        elif a == "--dry-run":
            dry_run = True
            apply = False
        elif a == "--set" and i + 1 < len(argv):
            i += 1
            sets.append(argv[i])
        elif a == "--tier" and i + 1 < len(argv):
            i += 1
            if "=" in argv[i]:
                k, v = argv[i].split("=", 1)
                tier_overrides[k.strip()] = v.strip().lower()
        elif a == "--json":
            as_json = True
        else:
            sys.stderr.write("factory_models.py setup: unknown option %s\n" % a)
            return 2
        i += 1

    # Upgrade preservation: keep existing valid config unless --reconfigure or explicit overrides.
    if not reconfigure and not models_file and not provider_filter and not sets:
        existing = detect_existing_config(kit)
        if existing is not None:
            if apply and not dry_run:
                save_config(kit, existing)
                report = write_kit_models(kit, existing["agents"], apply=True)
            else:
                report = write_kit_models(kit, existing["agents"], apply=False)
            if as_json:
                print(json.dumps({"preserved": True, "config": existing, "written": report}, sort_keys=True))
            else:
                print("models: preserving existing configuration (%s). Run factory-models --reconfigure to change." % os.path.join(models_dir(kit), "models.json"))
                for line in report:
                    print("  " + line)
            return 0

    discovered, err = discover_models(models_file=models_file)
    if err:
        if as_json:
            print(json.dumps({"error": err}, sort_keys=True))
        else:
            sys.stderr.write("FAIL %s\n" % err)
        return 1

    config, warnings, werr = run_wizard(
        discovered,
        inp=sys.stdin,
        out=sys.stderr if as_json else sys.stdout,
        accept_defaults=accept_defaults,
        provider_filter=provider_filter,
        tier_overrides=tier_overrides,
        agent_overrides=sets,
    )
    if werr:
        if as_json:
            print(json.dumps({"error": werr}, sort_keys=True))
        else:
            sys.stderr.write("FAIL %s\n" % werr)
        return 1

    if apply and not dry_run:
        save_config(kit, config)
        written = write_kit_models(kit, config["agents"], apply=True)
    else:
        written = write_kit_models(kit, config["agents"], apply=False)

    if as_json:
        print(json.dumps({"preserved": False, "config": config, "warnings": warnings, "written": written}, sort_keys=True))
    else:
        if apply and not dry_run:
            print("\nSaved model configuration to %s" % os.path.join(models_dir(kit), "models.json"))
        for w in warnings:
            print("WARN " + w)
        for line in written:
            print("  " + line)
    return 0


def cmd_check(argv):
    kit, offline, as_json = kit_dir(), False, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--kit" and i + 1 < len(argv):
            i += 1
            kit = os.path.abspath(argv[i])
        elif a == "--offline":
            offline = True
        elif a == "--json":
            as_json = True
        else:
            sys.stderr.write("factory_models.py check: unknown option %s\n" % a)
            return 2
        i += 1

    found = read_kit_models(kit)
    cfg = load_saved_config(kit)
    allowed_ids = (cfg or {}).get("selected_models")
    if allowed_ids is None:
        raw_list = read_text(os.path.join(models_dir(kit), "allowed-models.txt"))
        if raw_list:
            allowed_ids = parse_model_lines(raw_list)

    lines = []
    fails = 0
    for a in AGENTS:
        m = found.get(a, "")
        label = a if a in CONFIG_ONLY else "factory-" + a
        if is_placeholder(m):
            lines.append("models: FAIL %s has placeholder model %s. Run factory-models." % (label, m or "(missing)"))
            fails += 1

    for r in rules(found, allowed_ids=allowed_ids):
        if r.startswith("FAIL "):
            if not any(r[5:] in x for x in lines):
                lines.append("models: " + r)
                fails += 1
        else:
            lines.append("models: " + r)

    if not offline and fails == 0:
        listed = listed_models()
        if listed is None:
            lines.append('models: WARN "opencode models" did not run, so configured IDs were not checked live.')
        else:
            for a in AGENTS:
                m = found.get(a, "").split("#", 1)[0]
                label = a if a in CONFIG_ONLY else "factory-" + a
                if m and m not in listed:
                    lines.append('models: FAIL %s uses %s, which is not in "opencode models".' % (label, m))
                    fails += 1

    if fails == 0 and not lines:
        lines.append("models: OK (%d agents configured)" % len(AGENTS))
    elif fails == 0:
        lines.append("models: OK (%d agents configured, with warnings)" % len(AGENTS))

    if as_json:
        print(json.dumps({"fail": fails, "lines": lines, "models": found}, sort_keys=True))
    else:
        print("\n".join(lines))
    return 1 if fails else 0


def cmd_discover(argv):
    models_file, as_json = None, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--models-file" and i + 1 < len(argv):
            i += 1
            models_file = argv[i]
        elif a == "--json":
            as_json = True
        else:
            sys.stderr.write("factory_models.py discover: unknown option %s\n" % a)
            return 2
        i += 1
    ids, err = discover_models(models_file=models_file)
    if err:
        if as_json:
            print(json.dumps({"error": err}, sort_keys=True))
        else:
            sys.stderr.write("FAIL %s\n" % err)
        return 1
    groups = group_by_provider(ids)
    if as_json:
        print(json.dumps({
            "count": len(ids),
            "providers": {p: [{"id": m, "tier": classify_tier(m), "family": family(m)} for m in ms] for p, ms in groups},
        }, sort_keys=True))
    else:
        for p, ms in groups:
            print("%s (%d):" % (p, len(ms)))
            for m in ms:
                print("  %-42s [%s]" % (m, classify_tier(m)))
    return 0


def cmd_show(argv):
    kit, as_json = kit_dir(), False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--kit" and i + 1 < len(argv):
            i += 1
            kit = os.path.abspath(argv[i])
        elif a == "--json":
            as_json = True
        else:
            sys.stderr.write("factory_models.py show: unknown option %s\n" % a)
            return 2
        i += 1
    found = read_kit_models(kit)
    if as_json:
        print(json.dumps({"agents": found}, sort_keys=True))
    else:
        for a in AGENTS:
            label = a if a in CONFIG_ONLY else "factory-" + a
            print("  %-22s [%-7s] %s" % (label, ROLE_TIERS[a], found.get(a, "(missing)")))
    return 0


def main(argv):
    global _CLI_RUNTIME
    _CLI_RUNTIME = None
    cleaned = []
    i = 0
    while i < len(argv):
        if argv[i] == "--runtime" and i + 1 < len(argv):
            rt = argv[i + 1].strip().lower()
            if rt not in ("opencode", "pi", "both"):
                sys.stderr.write("factory_models.py: --runtime must be opencode, pi, or both.\n")
                return 2
            _CLI_RUNTIME = rt
            i += 2
            continue
        if argv[i].startswith("--runtime="):
            rt = argv[i].split("=", 1)[1].strip().lower()
            if rt not in ("opencode", "pi", "both"):
                sys.stderr.write("factory_models.py: --runtime must be opencode, pi, or both.\n")
                return 2
            _CLI_RUNTIME = rt
            i += 1
            continue
        cleaned.append(argv[i])
        i += 1
    argv = cleaned
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd in ("setup", "configure", "reconfigure"):
        if cmd == "reconfigure":
            rest = ["--reconfigure"] + rest
        return cmd_setup(rest)
    if cmd == "check":
        return cmd_check(rest)
    if cmd == "discover":
        return cmd_discover(rest)
    if cmd == "show":
        return cmd_show(rest)
    if cmd == "family":
        for m in rest:
            print("%s\t%s" % (m, family(m)))
        return 0
    if cmd == "tier":
        for m in rest:
            print("%s\t%s" % (m, classify_tier(m)))
        return 0
    sys.stderr.write(
        "usage: factory_models.py setup [--reconfigure] [--models-file PATH] [--accept-defaults] | "
        "check [--offline] [--json] | discover | show | family MODEL... | tier MODEL...\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
