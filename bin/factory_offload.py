#!/usr/bin/env python3
"""~/factory-kit/bin/factory_offload.py: deterministic Python 3.14+ helpers for Software Factory 4.6.

Subcommands (invoked via factory-python by factory-review, factory-status, and factory-run):
  review-history-digest HOMEDIR REQ ROUND BASE_SHA HEAD_SHA OUTFILE
  review-done           HOMEDIR REQ ROUND KEPT DROPPED HEAD_SHA KEPTFILE LINKBASE FORGE
  review-issues         HOMEDIR WT REQ ROUND KEPTFILE KIT_BIN
  review-repro          HOMEDIR WT REQ ROUND KEPTFILE [TASK]
  handoff-skills        WORKTREE
  retro                 HOMEDIR
  ledger                HOMEDIR TASK
  status-form           SUMMARY_FILE TABLE_FILE
  inline-context        WORKTREE TASK ROLE
  handoff-skeleton      HOMEDIR REQ TASK KIT_BIN [--force]

All subcommands strip all GIT_* environment variables before invoking git or helper scripts,
reject symlinks on every path component under the repo root, verify realpath containment,
and fail closed on invalid arguments.
"""
import sys as _sys

if _sys.version_info < (3, 14):
    _sys.stderr.write("factory_offload.py: Python 3.14 or newer is necessary.\n")
    _sys.exit(2)

import collections
import datetime
import os
import re
import subprocess
import sys
import os as _fc_os, sys as _fc_sys
_fc_kb = _fc_os.path.dirname(_fc_os.path.realpath(__file__))
if _fc_kb not in _fc_sys.path:
    _fc_sys.path.insert(0, _fc_kb)
import factory_constants  # noqa: E402
import factory_lock  # noqa: E402
import factory_git  # noqa: E402

REQ_RE = factory_constants.REQUEST_ID_RE
TASK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
SHA_RE = re.compile(r"^[0-9a-f]{7,64}$")
ROUND_RE = re.compile(r"^[1-9][0-9]*$")
SAFE_REL_RE = re.compile(r"^[A-Za-z0-9._/@+-]+$")
INLINE_LIMIT = 12000





def die(msg, rc=1):
    sys.stderr.write("factory_offload: %s\n" % msg)
    sys.exit(rc)


def run_cmd(cmd, cwd=None):
    p = subprocess.run(
        cmd,
        cwd=cwd,
        env=factory_git.clean_git_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    return p.returncode, p.stdout, p.stderr


def git(args, cwd):
    p = factory_git.run_git(args, cwd=cwd, text=True)
    return p.returncode, p.stdout, p.stderr


def assert_no_symlink(path, label=None):
    if os.path.islink(path):
        die("refused symlink: %s" % (label or path), 1)


def assert_safe_factory_tree(root, *subparts):
    """PO-2: walk every component from root through .factory to leaf, rejecting symlinks and root escapes."""
    real_root = os.path.realpath(root)
    if not os.path.isdir(real_root):
        die("repo root is not a directory: %s" % root, 1)
    cur = os.path.join(real_root, ".factory")
    assert_no_symlink(cur, ".factory")
    for part in subparts:
        if not part or part in (".", "..") or "/" in part or "\\" in part:
            die("invalid path component: %r" % part, 2)
        cur = os.path.join(cur, part)
        assert_no_symlink(cur, cur)
    real_cur = os.path.realpath(cur)
    if real_cur != real_root and not real_cur.startswith(real_root + os.sep):
        die("path escapes repo root: %s" % cur, 1)
    return cur


def assert_safe_path_under(root, target):
    """PO-2: verify target lies under root with zero symlink components from root to target."""
    real_root = os.path.realpath(root)
    abs_t = os.path.abspath(target)
    try:
        rel = os.path.relpath(abs_t, real_root)
    except ValueError:
        die("path outside repo root: %s" % target, 1)
    if rel == ".." or rel.startswith(".." + os.sep) or os.path.isabs(rel):
        die("path escapes repo root: %s" % target, 1)
    cur = real_root
    if rel != ".":
        for part in rel.split(os.sep):
            cur = os.path.join(cur, part)
            assert_no_symlink(cur, cur)
    real_t = os.path.realpath(cur)
    if real_t != real_root and not real_t.startswith(real_root + os.sep):
        die("resolved path escapes repo root: %s" % target, 1)
    return cur


def safe_read_text(path):
    assert_no_symlink(path)
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def task_sort_key(tid):
    """PO-5: numeric sort key for task IDs like T-1, T-2, ..., T-9, T-10, T-100."""
    m = re.match(r"^([A-Za-z_-]*?)(\d+)$", tid or "")
    if m:
        return (m.group(1).lower(), int(m.group(2)), tid)
    return ((tid or "").lower(), -1, tid or "")


def md_cell(val):
    """PO-6: sanitize markdown table cell value (collapse newlines, escape pipes)."""
    s = re.sub(r"[\r\n]+", " ", str(val if val is not None else "")).strip()
    s = re.sub(r"(?<!\\)\|", r"\|", s)
    return s


def runs_file_for(home, req):
    """Return .factory/runs/<req>.md (preferred in 4.5+), ensuring no symlinks."""
    runs_dir = assert_safe_factory_tree(home, "runs")
    os.makedirs(runs_dir, exist_ok=True)
    return assert_safe_factory_tree(home, "runs", req + ".md")


def parse_kept_file(kept_path):
    """Parse REQ-kept-ROUND.md written by factory-review --scores."""
    assert_no_symlink(kept_path)
    if not os.path.isfile(kept_path):
        return []
    text = safe_read_text(kept_path)
    items = []
    cur = None
    hdr_re = re.compile(
        r"^-\s+(\S+)\s*\|\s*score\s+(\S+)\s*\|\s*kind\s+(.*?)\s*\|\s*severity\s+(.*?)\s*\|\s*confidence\s+(.*?)\s*\|\s*(.*?)\s+lines\s+(.*)$"
    )
    for raw in text.splitlines():
        m = hdr_re.match(raw)
        if m:
            cur = {
                "id": m.group(1).strip(),
                "score": m.group(2).strip(),
                "kind": m.group(3).strip(),
                "severity": m.group(4).strip(),
                "confidence": m.group(5).strip(),
                "file": m.group(6).strip(),
                "lines": m.group(7).strip(),
                "finding": "",
                "evidence": "",
                "scorer": "",
                "out_of_scope": False,
            }
            items.append(cur)
            continue
        if cur is None:
            continue
        s = raw.strip()
        if s.startswith("Finding:"):
            cur["finding"] = s[len("Finding:"):].strip()
        elif s.startswith("Evidence:"):
            cur["evidence"] = s[len("Evidence:"):].strip()
        elif s.startswith("Scorer:"):
            cur["scorer"] = s[len("Scorer:"):].strip()
        elif s.lower().startswith("out of scope:"):
            if s.split(":", 1)[1].strip().lower().startswith("yes"):
                cur["out_of_scope"] = True
        if "out of scope: yes" in s.lower():
            cur["out_of_scope"] = True
    return items


# ---- T1-1: review-history-digest -------------------------------------------------

def cmd_review_history_digest(argv):
    if len(argv) != 6:
        die("usage: review-history-digest HOMEDIR REQ ROUND BASE_SHA HEAD_SHA OUTFILE", 2)
    home, req, rnd, base_sha, head_sha, outfile = argv
    if not REQ_RE.match(req) or not ROUND_RE.match(rnd):
        die("invalid request or round", 2)
    if not SHA_RE.match(base_sha) or not SHA_RE.match(head_sha):
        die("invalid SHA", 2)
    assert_safe_factory_tree(home, "review")
    outfile = assert_safe_path_under(home, outfile)

    rc, out, err = git(["diff", "--no-ext-diff", "--no-textconv", "--name-only", "--no-renames", base_sha, head_sha], home)
    if rc != 0:
        die("git diff failed: %s" % err.strip(), 1)
    changed = [l.strip() for l in out.splitlines() if l.strip()]

    lines_out = [
        "# History digest for %s (round %s)" % (req, rnd),
        "Compare base: %s" % base_sha,
        "Head commit: %s" % head_sha,
        "Changed files: %d" % len(changed),
        "Note: read this digest first; run git show <commit> only to confirm a finding.",
        "",
    ]

    kw_re = re.compile(r"\b(fix|fixed|fixes|revert|reverted|bug|guard|regression)\b", re.I)

    for path in changed:
        lines_out.append("## File: %s" % path)
        rc, lout, _ = git(
            ["log", "-n", "15", "--date=short", "--format=%H\t%ad\t%s", base_sha, "--", path],
            home,
        )
        commits = [l for l in lout.splitlines() if l.strip()] if rc == 0 else []
        lines_out.append("### Recent commits before base (up to 15)")
        if commits:
            for c in commits:
                parts = c.split("\t", 2)
                if len(parts) == 3:
                    lines_out.append("- %s %s %s" % (parts[0][:12], parts[1], parts[2]))
        else:
            lines_out.append("- (new file or no commits before base)")

        rc, dout, _ = git(["diff", "--no-ext-diff", "--no-textconv", "-U0", "--no-renames", base_sha, head_sha, "--", path], home)
        ranges = []
        if rc == 0:
            for dl in dout.splitlines():
                m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+", dl)
                if m:
                    st = int(m.group(1))
                    cnt = int(m.group(2)) if m.group(2) is not None else 1
                    if cnt > 0 and st >= 1:
                        ranges.append((st, st + cnt - 1))

        blamed = collections.OrderedDict()
        for st, en in ranges[:20]:
            rc, bout, _ = git(["blame", "--no-textconv", "-s", "-l", "-L", "%d,%d" % (st, en), base_sha, "--", path], home)
            if rc != 0:
                continue
            for bl in bout.splitlines():
                parts = bl.split()
                if not parts:
                    continue
                sha = parts[0].lstrip("^")
                if not SHA_RE.match(sha):
                    continue
                blamed.setdefault(sha, []).append("%d-%d" % (st, en))

        lines_out.append("### Commits that last changed replaced lines")
        if not blamed:
            lines_out.append("- (no replaced lines at base)")
            lines_out.append("")
            continue

        for sha, rlist in list(blamed.items())[:12]:
            uniq_r = ", ".join(dict.fromkeys(rlist))
            rc, sout, _ = git(
                ["show", "--no-ext-diff", "--no-textconv", "--no-patch", "--date=short", "--format=%ad\t%s%n%b", sha],
                home,
            )
            if rc != 0:
                continue
            slines = sout.splitlines()
            hdr = slines[0].split("\t", 1) if slines else ["?", "?"]
            cdate = hdr[0]
            csubj = hdr[1] if len(hdr) > 1 else ""
            lines_out.append("- %s (%s, ranges %s): %s" % (sha[:12], cdate, uniq_r, csubj))
            body_hits = [bl.strip() for bl in slines[1:] if bl.strip() and kw_re.search(bl)]
            for bh in body_hits[:5]:
                lines_out.append("  note: %s" % bh[:180])
            rc, hout, _ = git(["show", "--no-ext-diff", "--no-textconv", "--format=", "-U1", sha, "--", path], home)
            if rc == 0 and hout.strip():
                hlines = [hl for hl in hout.splitlines() if hl.startswith(("@@", "+", "-")) and not hl.startswith(("+++", "---"))]
                for hl in hlines[:20]:
                    lines_out.append("  diff: %s" % hl[:160])
                if len(hlines) > 20:
                    lines_out.append("  diff: ... (+%d more lines)" % (len(hlines) - 20))
        lines_out.append("")

    os.makedirs(os.path.dirname(os.path.abspath(outfile)), exist_ok=True)
    with factory_lock.safe_open_write(outfile, "w", encoding="utf-8", root=home) as f:
        f.write("\n".join(lines_out) + "\n")
    print("factory-review: wrote history digest %s (%d file(s))" % (outfile, len(changed)))
    return 0


# ---- T1-2: review-done & review-issues -------------------------------------------

def make_link(home, head_sha, path, lines_str, linkbase, forge):
    if not path or not SAFE_REL_RE.match(path) or path.startswith("/") or ".." in path:
        return "%s:%s" % (path or "?", lines_str or "?")
    nums = [int(x) for x in re.findall(r"\d+", lines_str or "")]
    if not nums:
        return "%s:%s" % (path, lines_str or "?")
    s, e = min(nums), max(nums)
    if s < 1:
        return "%s:%s" % (path, lines_str)
    rc, _, _ = git(["cat-file", "-e", "%s:%s" % (head_sha, path)], home)
    if rc != 0:
        return "%s:%d-%d" % (path, s, e)
    rc, fout, _ = git(["show", "--no-ext-diff", "--no-textconv", "%s:%s" % (head_sha, path)], home)
    if rc != 0:
        return "%s:%d-%d" % (path, s, e)
    total = len(fout.splitlines())
    if s > total + 1:
        return "%s:%d-%d" % (path, s, e)
    a = max(1, s - 1)
    b = min(total, e + 1)
    if b < a:
        b = a
    if linkbase == "none":
        return "%s:%d-%d @ %s" % (path, s, e, head_sha)
    if forge == "github":
        return "%s%s#L%d-L%d" % (linkbase, path, a, b)
    return "%s%s#L%d-%d" % (linkbase, path, a, b)


def cmd_review_done(argv):
    if len(argv) != 9:
        die("usage: review-done HOMEDIR REQ ROUND KEPT DROPPED HEAD_SHA KEPTFILE LINKBASE FORGE", 2)
    home, req, rnd, kept_n, dropped_n, head_sha, keptfile, linkbase, forge = argv
    if not REQ_RE.match(req) or not ROUND_RE.match(rnd) or not SHA_RE.match(head_sha):
        die("invalid arguments", 2)
    rf = runs_file_for(home, req)
    keptfile = assert_safe_path_under(home, keptfile)
    items = parse_kept_file(keptfile) if os.path.isfile(keptfile) else []
    short_sha = head_sha[:7]
    out_lines = ["Review round %s at %s: kept %s, dropped %s" % (rnd, short_sha, kept_n, dropped_n)]
    for it in items:
        link = make_link(home, head_sha, it["file"], it["lines"], linkbase, forge)
        out_lines.append("- %s (%s) %s" % (it["finding"] or it["id"], it["kind"] or "?", link))
    with factory_lock.safe_open_write(rf, "a", encoding="utf-8", root=home) as f:
        f.write("\n" + "\n".join(out_lines) + "\n")
    for l in out_lines:
        print(l)
    return 0


def cmd_review_issues(argv):
    if len(argv) != 6:
        die("usage: review-issues HOMEDIR WT REQ ROUND KEPTFILE KIT_BIN", 2)
    home, wt, req, rnd, keptfile, kit_bin = argv
    if not REQ_RE.match(req) or not ROUND_RE.match(rnd):
        die("invalid request or round", 2)
    assert_safe_factory_tree(home, "review")
    keptfile = assert_safe_path_under(home, keptfile)
    if not os.path.isfile(keptfile):
        die("kept file missing: %s" % keptfile, 1)
    items = [it for it in parse_kept_file(keptfile) if it["out_of_scope"]]
    if not items:
        print("factory-review: round %s has 0 out-of-scope kept issues." % rnd)
        return 0
    task_file = assert_safe_factory_tree(wt, "TASK")
    task = "review"
    if os.path.isfile(task_file):
        t = safe_read_text(task_file).strip()
        if TASK_RE.match(t):
            task = t
    fpy = os.path.join(kit_bin, "factory-python")
    fissue = os.path.join(kit_bin, "factory-issue")
    if not os.path.isfile(fpy) or not os.path.isfile(fissue):
        die("missing factory-python or factory-issue in %s" % kit_bin, 1)
    rf = runs_file_for(home, req)
    existing_runs = safe_read_text(rf) if os.path.isfile(rf) else ""
    # PO-8: idempotent check for already-recorded round out-of-scope lines.
    # PO-10: key recorded items on (where, finding), never on the finding text alone.
    round_prefix = "- Out of scope (round %s):" % rnd
    issue_dirs = []
    for d in (os.path.join(home, ".factory", "issues"), os.path.join(wt, ".factory", "issues")):
        if os.path.isdir(d) and not os.path.islink(d) and d not in issue_dirs:
            issue_dirs.append(d)

    def issue_where(iid):
        for d in issue_dirs:
            p = os.path.join(d, iid + ".md")
            if os.path.isfile(p) and not os.path.islink(p):
                for il in safe_read_text(p).splitlines():
                    if il.startswith("Where: "):
                        return il[len("Where: "):].strip()
        return None

    def nkey(t):
        return re.sub(r"\s+", " ", (t or "").strip().lower()).strip(" .;:")

    recorded_keys = set()
    recorded_titles_nowwhere = set()
    recorded_ids = set()
    for line in existing_runs.splitlines():
        if line.startswith(round_prefix):
            m_t = re.search(r"(ISSUE-\d+)\s+\((.*)\)\s*$", line)
            if m_t:
                recorded_ids.add(m_t.group(1))
                w = issue_where(m_t.group(1))
                if w is None:
                    recorded_titles_nowwhere.add(nkey(m_t.group(2)))
                else:
                    recorded_keys.add((nkey(w), nkey(m_t.group(2))))

    def item_where(it):
        nums = [int(x) for x in re.findall(r"\d+", it["lines"] or "")]
        first_line = nums[0] if nums else 1
        return "%s:%d" % (it["file"] or "unknown", first_line)

    recorded = []
    skipped = 0
    for it in items:
        title = (it["finding"] or it["id"])[:120]
        where = item_where(it)
        key = (nkey(where), nkey(title))
        if key in recorded_keys or nkey(title) in recorded_titles_nowwhere:
            skipped += 1
            continue
        sev = it["severity"].lower().strip()
        if sev not in ("low", "medium", "high"):
            sev = "high" if sev in ("critical", "blocker") else "medium"
        ev = (it["evidence"] or "review round %s" % rnd)[:240]
        _tc_m = re.match(r"^\s*tool candidate:\s*(.+)$", it["finding"] or "", re.I)
        _rule_idea = _tc_m.group(1).strip()[:240] if _tc_m else ""

        def add_issue(evidence):
            cmd = [
                fpy, fissue, "add",
                "--by", "factory-review",
                "--req", req,
                "--task", task,
                "--title", title,
                "--where", where,
                "--evidence", evidence,
                "--why", "Out of scope (review round %s)" % rnd,
                "--severity", sev,
                "--action", "User decides on a separate request",
            ]
            if _rule_idea:
                cmd.extend(["--rule-idea", _rule_idea])
            return run_cmd(cmd, cwd=home)

        rc, out, err = add_issue(ev)
        if rc != 0:
            die("factory-issue add failed for %s: %s" % (it["id"], err.strip() or out.strip()), 1)
        m = re.search(r"\b(ISSUE-\d+)\b", out)
        iid = m.group(1) if m else "ISSUE-?"
        if "DUPLICATE of" in out:
            dup_where = issue_where(iid)
            if dup_where is not None and nkey(dup_where) != nkey(where):
                # PO-10: factory-issue treats same title and same evidence at another place as a duplicate.
                # This item is at a different place, so record it as its own issue.
                rc, out, err = add_issue((ev + " (at %s)" % where)[:240])
                if rc != 0:
                    die("factory-issue add failed for %s: %s" % (it["id"], err.strip() or out.strip()), 1)
                m = re.search(r"\b(ISSUE-\d+)\b", out)
                iid = m.group(1) if m else "ISSUE-?"
            if "DUPLICATE of" in out:
                if iid not in recorded_ids:
                    recorded.append((iid, title, out.strip()))
                    recorded_ids.add(iid)
                else:
                    skipped += 1
                recorded_keys.add(key)
                continue
        recorded.append((iid, title, out.strip()))
        recorded_ids.add(iid)
        recorded_keys.add(key)
    if recorded:
        with factory_lock.safe_open_write(rf, "a", encoding="utf-8", root=home) as f:
            for iid, title, _ in recorded:
                f.write("- Out of scope (round %s): %s (%s)\n" % (rnd, iid, title))
        for iid, title, raw_out in recorded:
            print("factory-review: out-of-scope recorded: %s (%s) | %s" % (iid, title, raw_out))
    if skipped and not recorded:
        print("factory-review: round %s out-of-scope issues already recorded (%d skipped)." % (rnd, skipped))
    return 0


# ---- T1-3: review-repro ----------------------------------------------------------

def cmd_review_repro(argv):
    if len(argv) not in (5, 6):
        die("usage: review-repro HOMEDIR WT REQ ROUND KEPTFILE [TASK]", 2)
    home, wt, req, rnd, keptfile = argv[:5]
    explicit_task = argv[5] if len(argv) == 6 else None
    if not REQ_RE.match(req) or not ROUND_RE.match(rnd):
        die("invalid request or round", 2)
    assert_safe_factory_tree(home, "review")
    keptfile = assert_safe_path_under(home, keptfile)
    if not os.path.isfile(keptfile):
        die("kept file missing: %s" % keptfile, 1)
    bugs = [it for it in parse_kept_file(keptfile) if it["kind"].lower().startswith("bug")]
    if not bugs:
        print("factory-review: round %s has 0 kept bug issues; no repro section written." % rnd)
        return 0
    if explicit_task:
        task = explicit_task
    else:
        tf = assert_safe_factory_tree(wt, "TASK")
        if not os.path.isfile(tf):
            die("cannot determine last task from %s (pass TASK explicitly)" % tf, 1)
        task = safe_read_text(tf).strip()
    if not TASK_RE.match(task):
        die("invalid task ID: %r" % task, 2)
    hdir = assert_safe_factory_tree(home, "handoff", task)
    os.makedirs(hdir, exist_ok=True)
    target = assert_safe_factory_tree(home, "handoff", task, "to-verifier.md")
    existing = safe_read_text(target) if os.path.isfile(target) else ""
    heading = "## Repro request (round %s)" % rnd
    sec_lines = [heading]
    for b in bugs:
        sec_lines.append("- %s | %s lines %s" % (b["id"], b["file"], b["lines"]))
        sec_lines.append("  Sentence: %s" % b["finding"])
        sec_lines.append("  Evidence: %s" % b["evidence"])
    section = "\n".join(sec_lines) + "\n"
    if heading in existing:
        pat = re.compile(r"^" + re.escape(heading) + r"\n.*?(?=^## |\Z)", re.M | re.S)
        new_text = pat.sub(section, existing, count=1)
    else:
        sep = "" if (not existing or existing.endswith("\n\n")) else ("\n" if existing.endswith("\n") else "\n\n")
        new_text = existing + sep + section
    with factory_lock.safe_open_write(target, "w", encoding="utf-8", root=home) as f:
        f.write(new_text)
    print("factory-review: wrote %s in %s (%d bug(s))" % (heading, target, len(bugs)))
    return 0


# ---- T1-4: handoff-skills (SKILL MISSING check) ----------------------------------

def parse_skill_line(text, prefix):
    """Extract normalized skill names from a line starting with prefix (case-insensitive)."""
    strip_chars = chr(96) + ".,()"
    for raw in text.splitlines():
        m = re.match(r"^\s*(?:[-*]\s*)?" + re.escape(prefix) + r"\s*:(.*)$", raw, re.I)
        if m:
            val = m.group(1).strip()
            if not val or val.lower() in ("none", "-", "n/a"):
                return []
            out = []
            for tok in re.split(r"[,;\s]+", val):
                tok = tok.strip().strip(strip_chars)
                if tok and tok.lower() not in ("none", "-", "n/a"):
                    out.append(tok)
            return out
    return None


def cmd_handoff_skills(argv):
    if len(argv) != 1:
        die("usage: handoff-skills WORKTREE", 2)
    wt = argv[0]
    assert_safe_factory_tree(wt, "handoff")
    task = "unknown"
    tf = assert_safe_factory_tree(wt, "TASK")
    if os.path.isfile(tf):
        t = safe_read_text(tf).strip()
        if t:
            task = t
    pairs = [
        ("factory-builder", "to-builder.md", "from-builder.md"),
        ("factory-verifier", "to-verifier.md", "from-verifier.md"),
    ]
    for agent, to_name, from_name in pairs:
        to_p = assert_safe_factory_tree(wt, "handoff", to_name)
        from_p = assert_safe_factory_tree(wt, "handoff", from_name)
        if not os.path.isfile(to_p) or not os.path.isfile(from_p):
            continue
        expected = parse_skill_line(safe_read_text(to_p), "Skills")
        loaded = parse_skill_line(safe_read_text(from_p), "Skills loaded")
        if not expected:
            continue
        loaded_set = set(s.lower() for s in (loaded or []))
        for sk in expected:
            if sk.lower() not in loaded_set:
                print("SKILL MISSING: %s %s %s" % (task, agent, sk))
    return 0


# ---- T1-5: retro counts ----------------------------------------------------------

def split_md_row(line):
    r"""PO-11: split a markdown table row on unescaped '|' only; '\|' becomes '|' in the cell value."""
    s = line.strip()
    cells = []
    buf = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n and s[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "|":
            cells.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf))
    # Drop the empty pieces that the leading and trailing border pipes create.
    if cells and s.startswith("|"):
        cells = cells[1:]
    if len(cells) > 0 and s.endswith("|") and cells[-1].strip() == "":
        cells = cells[:-1]
    return [c.strip() for c in cells]


def parse_md_table(text):
    hdr = None
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = split_md_row(line)
        if not cells:
            continue
        if hdr is None:
            hdr = [c.lower() for c in cells]
            continue
        if set(cells[0]) <= set("-: "):
            continue
        row = {}
        for i, h in enumerate(hdr):
            row[h] = cells[i] if i < len(cells) else ""
        rows.append(row)
    return rows


def to_int(val):
    m = re.search(r"\d+", val or "")
    return int(m.group(0)) if m else 0


def cmd_retro(argv):
    if len(argv) != 1:
        die("usage: retro HOMEDIR", 2)
    home = argv[0]
    assert_safe_factory_tree(home)
    # PO-2: verify intermediate directories under .factory are not symlinks
    ledger_p = assert_safe_factory_tree(home, "ledger.md")
    findings_p = assert_safe_factory_tree(home, "findings.md")
    assert_safe_factory_tree(home, "approved")
    assert_safe_factory_tree(home, "tasks")
    old_runs = assert_safe_factory_tree(home, "runs.md")
    runs_dir = assert_safe_factory_tree(home, "runs")

    rows = parse_md_table(safe_read_text(ledger_p)) if os.path.isfile(ledger_p) else []

    total = len(rows)
    escalated = []
    v_rounds = []
    escaped_total = 0
    reverts_total = 0
    strong_types = collections.Counter()

    for r in rows:
        tid = r.get("task", "?")
        esc = r.get("escalated", "").strip().lower()
        bmod = r.get("builder model", "").strip().lower()
        if esc.startswith("yes") or "strong" in bmod:
            escalated.append(tid)
            ttype = "unknown"
            if TASK_RE.match(tid):
                for sub in ("approved", "tasks"):
                    tp = assert_safe_factory_tree(home, sub, tid + ".md")
                    if os.path.isfile(tp):
                        m = re.search(r"^Type:\s*(.+)$", safe_read_text(tp), re.M | re.I)
                        if m:
                            ttype = m.group(1).strip().lower()
                            break
            strong_types[ttype] += 1
        vr = to_int(r.get("verifier rounds", ""))
        if vr > 0:
            v_rounds.append(vr)
        escaped_total += to_int(r.get("escaped bugs", ""))
        reverts_total += to_int(r.get("reverts", ""))

    esc_rate = (100.0 * len(escalated) / total) if total else 0.0
    avg_vr = (sum(v_rounds) / len(v_rounds)) if v_rounds else 0.0

    repeat_findings = []
    if os.path.isfile(findings_p):
        f_rows = parse_md_table(safe_read_text(findings_p))
        for fr in f_rows:
            cnt = to_int(fr.get("count", fr.get("times", "")))
            if cnt >= 2:
                pid = fr.get("id", fr.get("pattern", "?"))
                desc = fr.get("pattern", fr.get("rule", fr.get("description", "")))
                repeat_findings.append((cnt, pid, desc))

    tc_counts = collections.Counter()
    tc_total = 0
    run_files = []
    if os.path.isfile(old_runs):
        run_files.append(old_runs)
    if os.path.isdir(runs_dir):
        for fn in sorted(os.listdir(runs_dir)):
            if fn.endswith(".md"):
                run_files.append(assert_safe_factory_tree(home, "runs", fn))
    for rp in run_files:
        for line in safe_read_text(rp).splitlines():
            m = re.search(r"tool candidate:\s*(.+)", line, re.I)
            if m:
                tc_total += 1
                norm_tc = re.sub(r"\s+https?://\S+.*$", "", m.group(1).strip())
                norm_tc = re.sub(r"\s*\([^)]*\)\s*$", "", norm_tc).strip().lower()
                if norm_tc:
                    tc_counts[norm_tc] += 1

    print("# Factory retro counts")
    print("Merged tasks: %d" % total)
    print("Escalation rate: %d/%d (%.1f%%)" % (len(escalated), total, esc_rate))
    print("Verifier rounds per task: avg %.2f (count %d)" % (avg_vr, len(v_rounds)))
    print("Escaped bugs: %d" % escaped_total)
    print("Reverts: %d" % reverts_total)
    if strong_types:
        parts = ", ".join("%s=%d" % (k, v) for k, v in strong_types.most_common())
        print("Strong-model task types: %s" % parts)
    else:
        print("Strong-model task types: none")
    if repeat_findings:
        print("Repeat findings (count >= 2):")
        for cnt, pid, desc in sorted(repeat_findings, reverse=True):
            print("  - %s (count %d): %s" % (pid, cnt, desc))
    else:
        print("Repeat findings (count >= 2): none")
    tc_repeats = [(v, k) for k, v in tc_counts.items() if v >= 2]
    print("Tool candidates total: %d, repeated (>= 2): %d" % (tc_total, len(tc_repeats)))
    for cnt, text in sorted(tc_repeats, reverse=True):
        print("  - (%dx) tool candidate: %s" % (cnt, text))
    return 0


# ---- T1-6: ledger row facts ------------------------------------------------------

def cmd_ledger(argv):
    if len(argv) != 2:
        die("usage: ledger HOMEDIR TASK", 2)
    home, task = argv
    if not TASK_RE.match(task):
        die("invalid task ID: %r" % task, 2)
    assert_safe_factory_tree(home)
    # PO-2: verify intermediate dirs under .factory are not symlinks
    assert_safe_factory_tree(home, "approved")
    assert_safe_factory_tree(home, "tasks")
    old_runs = assert_safe_factory_tree(home, "runs.md")
    runs_dir = assert_safe_factory_tree(home, "runs")

    spec = "-"
    for sub in ("approved", "tasks"):
        tp = assert_safe_factory_tree(home, sub, task + ".md")
        if os.path.isfile(tp):
            m = re.search(r"^Spec:\s*(.+)$", safe_read_text(tp), re.M | re.I)
            if m:
                spec = m.group(1).strip()
            break

    rc, log_out, _ = git(
        ["log", "-n", "100", "--notes=factory", "--date=short", "--format=%H%x1f%h%x1f%ad%x1f%s%x1f%N%x1e"],
        home,
    )
    approved_sha = "?"
    date_str = "?"
    builder_model = "?"
    escalated = "no"
    verifier_rounds = 0
    gate_fails = 0

    if rc == 0:
        for rec in log_out.split("\x1e"):
            rec = rec.strip()
            if not rec:
                continue
            parts = rec.split("\x1f")
            if len(parts) < 5:
                continue
            full_sha, short_sha, cdate, subj, note = parts[0], parts[1], parts[2], parts[3], parts[4]
            if not (subj.startswith(task + ":") or subj.startswith(task + " ") or (" " + task + ":") in subj):
                continue
            if "Verdict:" in note:
                verifier_rounds += len(re.findall(r"^Verdict:", note, re.M))
            if "Verdict: APPROVE" in note and approved_sha == "?":
                approved_sha = short_sha
                date_str = cdate
            elif approved_sha == "?":
                approved_sha = short_sha
                date_str = cdate
            m = re.search(r"^Builder-model:\s*(.+)$", note, re.M | re.I)
            if m and builder_model == "?":
                builder_model = m.group(1).strip()
            if "factory-builder-strong" in note.lower():
                escalated = "yes"
            gate_fails += len(re.findall(r"gate.*FAIL", note, re.I))

    run_files = []
    if os.path.isfile(old_runs):
        run_files.append(old_runs)
    if os.path.isdir(runs_dir):
        for fn in sorted(os.listdir(runs_dir)):
            if fn.endswith(".md"):
                run_files.append(assert_safe_factory_tree(home, "runs", fn))
    for rp in run_files:
        for r in parse_md_table(safe_read_text(rp)):
            if r.get("task", "").strip() != task:
                continue
            if r.get("tier", "").strip().lower() == "strong":
                escalated = "yes"
            if r.get("builder", "").strip() and builder_model == "?":
                builder_model = r["builder"].strip()
            if r.get("head", "").strip() and approved_sha == "?":
                approved_sha = r["head"].strip()
            rr = to_int(r.get("rounds", ""))
            if rr > verifier_rounds:
                verifier_rounds = rr
            rw = to_int(r.get("reworks", ""))
            if rw > 0 and verifier_rounds == 0:
                verifier_rounds = rw + 1

    if verifier_rounds == 0 and approved_sha != "?":
        verifier_rounds = 1

    # PO-6: sanitize every markdown table cell (escape pipes, strip newlines)
    row = "| %s | %s | %s | %s | %s | %s | %s | %s | <verifier bugs> | <escaped bugs> | <reverts> | - |" % (
        md_cell(date_str), md_cell(task), md_cell(spec), md_cell(approved_sha),
        md_cell(builder_model), md_cell(escalated), md_cell(verifier_rounds), md_cell(gate_fails),
    )
    print("# Ledger row draft for %s" % md_cell(task))
    print(row)
    print("Fill only: <verifier bugs>, <escaped bugs>, <reverts>.")
    return 0


# ---- T1-8: status-form -----------------------------------------------------------

def cmd_status_form(argv):
    if len(argv) != 2:
        die("usage: status-form SUMMARY_FILE TABLE_FILE", 2)
    summary = safe_read_text(argv[0])
    table = safe_read_text(argv[1]).strip()
    model = "?"
    repo = "?"
    main_ck = "?"
    def_br = "?"
    this_dir = "?"
    factory_state = None

    for line in summary.splitlines():
        if line.startswith("factory:") and factory_state is None:
            factory_state = line.split(":", 1)[1].strip()
        elif line.startswith("repo:"):
            repo = line.split(":", 1)[1].strip()
        elif line.startswith("main checkout:"):
            m = re.match(r"^main checkout:\s*(.*?)\s+default branch:\s*(.*)$", line)
            if m:
                main_ck, def_br = m.group(1).strip(), m.group(2).strip()
        elif line.startswith("this folder:"):
            this_dir = line.split(":", 1)[1].strip()
        elif line.startswith("agent factory-orchestrator:"):
            m = re.search(r"configured model\s+(.+)$", line)
            if m:
                model = m.group(1).strip()

    print("- Active agent: factory-orchestrator (this command always runs on it)")
    print("- Configured model: %s (the model in use is in the prompt footer; they must match)" % model)
    print("- Repo: %s, main checkout %s, default branch %s" % (repo, main_ck, def_br))
    print("- This folder: %s" % this_dir)
    print("- Factory: %s" % (factory_state or "on"))
    print("- Requests:")
    if table:
        print(table)
    else:
        print("(none)")
    return 0


# ---- T2-1: inline-context --------------------------------------------------------

def cmd_inline_context(argv):
    if len(argv) != 3:
        die("usage: inline-context WORKTREE TASK ROLE", 2)
    wt, task, role = argv
    if not TASK_RE.match(task):
        die("invalid task ID: %r" % task, 2)
    # PO-2: check every intermediate component (.factory, tasks, handoff, files) for symlinks
    task_path = assert_safe_factory_tree(wt, "tasks", task + ".md")
    handoff_name = "to-builder.md" if role in ("build", "rework", "escalate", "resolve") else "to-verifier.md"
    handoff_path = assert_safe_factory_tree(wt, "handoff", handoff_name)
    notes_path = assert_safe_factory_tree(wt, "notes.md")
    und_path = assert_safe_factory_tree(wt, "UNDERSTANDING.md")

    parts = []
    total_bytes = 0
    for label, p in (("Task file (.factory/tasks/%s.md)" % task, task_path),
                     ("Handoff (.factory/handoff/%s)" % handoff_name, handoff_path)):
        if os.path.isfile(p):
            txt = safe_read_text(p)
            total_bytes += len(txt.encode("utf-8"))
            parts.append((label, txt))

    other_paths = []
    for rel, full in ((".factory/notes.md", notes_path), (".factory/UNDERSTANDING.md", und_path)):
        if os.path.isfile(full):
            other_paths.append(rel)

    print("")
    print("Inlined start context (the task file is the scope; the handoff is context only):")
    if total_bytes <= INLINE_LIMIT and parts:
        print("Do not re-read the inlined files below; read only remaining files if needed.")
        for label, txt in parts:
            print("--- BEGIN %s ---" % label)
            print(txt.rstrip("\n"))
            print("--- END %s ---" % label)
    else:
        print("Inlined text omitted (size %d bytes exceeds %d-byte limit, or files missing). Read directly:" % (total_bytes, INLINE_LIMIT))
        print("- .factory/tasks/%s.md" % task)
        print("- .factory/handoff/%s" % handoff_name)
    if other_paths:
        print("Other context file paths (read only if needed): %s" % ", ".join(other_paths))
    return 0


# ---- T2-2: handoff-skeleton ------------------------------------------------------

# Load only the skill selection function when Git cannot identify a work tree.
HANDOFF_SKILLS_FALLBACK = """import importlib.machinery
import importlib.util
import os
import sys

sys.dont_write_bytecode = True
path = sys.argv[1]
loader = importlib.machinery.SourceFileLoader("factory_rules_handoff", path)
spec = importlib.util.spec_from_loader(loader.name, loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
os.chdir(os.path.realpath(os.getcwd()))
sys.exit(mod.cmd_skills(sys.argv[2:]))
"""


def handoff_git(args, cwd):
    try:
        p = factory_git.run_git(args, cwd=os.path.realpath(cwd), text=True, errors="replace", timeout=10)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.SubprocessError, ValueError):
        return 1, ""


def handoff_head(home, req_txt):
    """Return the short HEAD of the request worktree, or of home when no worktree is recorded."""
    target = home
    recorded = None
    for line in req_txt.splitlines():
        if line.startswith("worktree="):
            recorded = line.split("=", 1)[1].strip()
            break
    if recorded is not None:
        if not recorded or "\x00" in recorded or not os.path.isabs(recorded) or not os.path.isdir(recorded):
            return "unknown"
        target = recorded
        if os.path.realpath(target) != os.path.realpath(home):
            common = []
            for path in (home, target):
                rc, value = handoff_git(["rev-parse", "--git-common-dir"], path)
                if rc != 0 or not value:
                    return "unknown"
                common.append(os.path.realpath(os.path.join(os.path.realpath(path), value)))
            rc, top = handoff_git(["rev-parse", "--show-toplevel"], target)
            if common[0] != common[1] or rc != 0 or os.path.realpath(top) != os.path.realpath(target):
                return "unknown"
    rc, head = handoff_git(["rev-parse", "--short", "HEAD"], target)
    if rc != 0 or not re.fullmatch(r"[0-9a-f]{4,64}", head):
        return "unknown"
    return head


def cmd_handoff_skeleton(argv):
    force = "--force" in argv
    args = [a for a in argv if a != "--force"]
    if len(args) != 4:
        die("usage: handoff-skeleton HOMEDIR REQ TASK KIT_BIN [--force]", 2)
    home, req, task, kit_bin = args
    if not REQ_RE.match(req) or not TASK_RE.match(task):
        die("invalid request or task ID", 2)
    # PO-2: check all intermediate components under .factory
    req_file = assert_safe_factory_tree(home, "requests", req)
    if not os.path.isfile(req_file):
        die("request file missing: %s" % req_file, 1)
    approved_dir = assert_safe_factory_tree(home, "approved")
    assert_safe_factory_tree(home, "tasks")
    load_file = assert_safe_factory_tree(home, "load.txt")

    task_path = None
    for sub in ("approved", "tasks"):
        p = assert_safe_factory_tree(home, sub, task + ".md")
        if os.path.isfile(p):
            task_path = p
            break
    if not task_path:
        die("task file %s.md not found in .factory/approved/ or .factory/tasks/" % task, 1)

    task_txt = safe_read_text(task_path)
    m_spec = re.search(r"^Spec:\s*(.+)$", task_txt, re.M | re.I)
    spec_path = m_spec.group(1).strip() if m_spec else "(see .factory/specs/)"
    is_review_fix = bool(re.search(r"^Review-fix:", task_txt, re.M | re.I))

    approved_tasks = []
    if os.path.isdir(approved_dir):
        approved_tasks = sorted(
            (fn[:-3] for fn in os.listdir(approved_dir) if fn.endswith(".md") and not fn.startswith("BRC-")),
            key=task_sort_key,
        )
    last_task = "yes" if (is_review_fix or not approved_tasks or approved_tasks[-1] == task) else "no"

    fpy = os.path.join(kit_bin, "factory-python")
    frules = os.path.join(kit_bin, "factory-rules")
    if not os.path.isfile(fpy) or not os.path.isfile(frules):
        die("missing factory-python or factory-rules in %s" % kit_bin, 1)

    def get_skills(role):
        rc, out, err = run_cmd([fpy, frules, "--skills", task_path, "--role", role], cwd=home)
        if rc != 0 and handoff_git(["rev-parse", "--show-toplevel"], home)[0] != 0:
            rc, out, err = run_cmd(
                [fpy, "-c", HANDOFF_SKILLS_FALLBACK, frules, task_path, "--role", role],
                cwd=home,
            )
        if rc != 0:
            die("factory-rules --skills (%s) failed: %s" % (role, err.strip() or out.strip()), 1)
        sk, jd = "", "none"
        for line in out.splitlines():
            if line.startswith("skills:"):
                sk = line.split(":", 1)[1].strip()
            elif line.startswith("judge:"):
                jd = line.split(":", 1)[1].strip()
        return sk or "none", jd

    b_skills, b_judge = get_skills("builder")
    v_skills, _ = get_skills("verifier")

    load_req = os.path.isfile(load_file)
    req_txt = safe_read_text(req_file)
    if "LOAD needed" in req_txt:
        load_req = True

    hdir = assert_safe_factory_tree(home, "handoff", task)
    os.makedirs(hdir, exist_ok=True)
    tb = assert_safe_factory_tree(home, "handoff", task, "to-builder.md")
    tv = assert_safe_factory_tree(home, "handoff", task, "to-verifier.md")

    b_content = (
        "# Handoff to builder (%s / %s)\n"
        "Spec: %s\n"
        "Task: .factory/tasks/%s.md\n"
        "Understanding: .factory/UNDERSTANDING.md\n"
        "Skills: %s\n"
        "%s"
        "\n"
        "## Live thread\n"
        "- (orchestrator adds decisions and user answers not in the task file)\n"
    ) % (
        req, task, spec_path, task, b_skills,
        ("Judge skills (add to Skills: above if applicable): %s\n" % b_judge) if b_judge != "none" else "",
    )

    v_content = (
        "# Handoff to verifier (%s / %s)\n"
        "Spec: %s\n"
        "Task: .factory/tasks/%s.md\n"
        "Understanding: .factory/UNDERSTANDING.md\n"
        "Skills: %s\n"
        "Last task: %s\n"
        "%s"
        "\n"
        "## Live thread\n"
        "- (orchestrator adds decisions and user answers not in the task file)\n"
    ) % (
        req, task, spec_path, task, v_skills, last_task,
        "Load: required\n" if load_req else "",
    )

    created = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    freshness = (
        "Created (UTC): %s\n"
        "HEAD: %s\n"
        "Freshness: If HEAD differs, verify the current repository state.\n"
    ) % (created, handoff_head(home, req_txt))
    b_content = b_content.replace("\n## Live thread\n", freshness + "\n## Live thread\n", 1)
    v_content = v_content.replace("\n## Live thread\n", freshness + "\n## Live thread\n", 1)

    for label, path, content in (("to-builder.md", tb, b_content), ("to-verifier.md", tv, v_content)):
        if os.path.exists(path) and not force:
            print("factory-run: kept existing %s (never overwrites rework edits)" % path)
        else:
            with factory_lock.safe_open_write(path, "w", encoding="utf-8", root=home) as f:
                f.write(content)
            print("factory-run: wrote handoff skeleton %s" % path)
    return 0


COMMANDS = {
    "review-history-digest": cmd_review_history_digest,
    "review-done": cmd_review_done,
    "review-issues": cmd_review_issues,
    "review-repro": cmd_review_repro,
    "handoff-skills": cmd_handoff_skills,
    "retro": cmd_retro,
    "ledger": cmd_ledger,
    "status-form": cmd_status_form,
    "inline-context": cmd_inline_context,
    "handoff-skeleton": cmd_handoff_skeleton,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        die("unknown subcommand (expected one of: %s)" % ", ".join(sorted(COMMANDS)), 2)
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
